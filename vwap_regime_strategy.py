"""
VWAP Regime-Filtered Intraday Strategy for GC (COMEX Gold Futures)
==================================================================
Adapted from: Bhatti, "A Regime-Filtered Intraday Trading Framework for Gold:
Integrating VWAP Microstructure and EMA-Based Dynamic Exit Mechanisms"
(SSRN 6650958). Paper uses XAU/USD spot 15-min; here applied to GC=F.

Rules (as formalized in the paper):
  Regime filter : price above 200-EMA -> longs only; below -> shorts only
  Entry (long)  : price above session VWAP, pullback to 50-EMA, rejection
                  candle closing back above the 50-EMA
  Initial stop  : entry - ATR(14) * ATR_MULT
  Trailing stop : 50-EMA, evaluated on candle CLOSES only (wicks ignored)
  Sizing        : fixed risk fraction per trade (default 1%), ATR-adjusted
  Daily loss cap: stop trading for the day after DAILY_LOSS_CAP_R losses

Data: yfinance 15m bars (GC=F). yfinance limits 15m history to ~60 days.
"""

import numpy as np
import pandas as pd
import yfinance as yf

# ---------------- parameters ----------------
SYMBOL = "GC=F"
INTERVAL = "15m"
PERIOD = "60d"          # yfinance max for 15m
EMA_FAST = 50
EMA_REGIME = 200
ATR_LEN = 14
ATR_MULT = 1.5
RISK_PCT = 0.01         # 1% of equity per trade
START_EQUITY = 100_000
DAILY_LOSS_CAP_R = 3    # stop for the day after -3R


def load_data() -> pd.DataFrame:
    df = yf.download(SYMBOL, period=PERIOD, interval=INTERVAL, auto_adjust=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.dropna()
    return df


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["ema50"] = df["Close"].ewm(span=EMA_FAST, adjust=False).mean()
    df["ema200"] = df["Close"].ewm(span=EMA_REGIME, adjust=False).mean()

    # ATR
    tr = np.maximum(df["High"] - df["Low"],
                    np.maximum((df["High"] - df["Close"].shift()).abs(),
                               (df["Low"] - df["Close"].shift()).abs()))
    df["atr"] = tr.rolling(ATR_LEN).mean()

    # Session VWAP (reset each trading date)
    date = df.index.date
    tp = (df["High"] + df["Low"] + df["Close"]) / 3
    pv = tp * df["Volume"]
    df["cum_pv"] = pv.groupby(date).cumsum()
    df["cum_v"] = df["Volume"].groupby(date).cumsum()
    df["vwap"] = df["cum_pv"] / df["cum_v"].replace(0, np.nan)
    return df.dropna()


def backtest(df: pd.DataFrame) -> pd.DataFrame:
    equity = START_EQUITY
    trades = []
    pos = None  # dict(side, entry, stop, size, risk)
    day_r = {}

    for i in range(2, len(df)):
        bar = df.iloc[i]
        prev = df.iloc[i - 1]
        d = df.index[i].date()
        day_r.setdefault(d, 0.0)

        # ---- manage open position (close-based trailing on 50-EMA) ----
        if pos is not None:
            hit = False
            if pos["side"] == "long":
                if bar["Low"] <= pos["stop"]:                      # hard stop (intrabar)
                    exit_px, hit = pos["stop"], True
                elif bar["Close"] < bar["ema50"]:                  # trail: close only
                    exit_px, hit = bar["Close"], True
            else:
                if bar["High"] >= pos["stop"]:
                    exit_px, hit = pos["stop"], True
                elif bar["Close"] > bar["ema50"]:
                    exit_px, hit = bar["Close"], True
            if hit:
                pnl = (exit_px - pos["entry"]) * pos["size"] * (1 if pos["side"] == "long" else -1)
                r = pnl / pos["risk"]
                equity += pnl
                day_r[d] += r
                trades.append({"exit_time": df.index[i], "side": pos["side"],
                               "entry": pos["entry"], "exit": exit_px,
                               "r": r, "pnl": pnl, "equity": equity})
                pos = None

        # ---- entries ----
        if pos is not None or day_r[d] <= -DAILY_LOSS_CAP_R:
            continue

        long_regime = bar["Close"] > bar["ema200"] and bar["Close"] > bar["vwap"]
        short_regime = bar["Close"] < bar["ema200"] and bar["Close"] < bar["vwap"]

        # pullback & rejection at 50-EMA
        long_signal = (long_regime and prev["Low"] <= prev["ema50"]
                       and bar["Close"] > bar["ema50"] and bar["Close"] > bar["Open"])
        short_signal = (short_regime and prev["High"] >= prev["ema50"]
                        and bar["Close"] < bar["ema50"] and bar["Close"] < bar["Open"])

        if long_signal or short_signal:
            side = "long" if long_signal else "short"
            entry = bar["Close"]
            stop = entry - ATR_MULT * bar["atr"] if side == "long" else entry + ATR_MULT * bar["atr"]
            risk_dollars = equity * RISK_PCT
            per_unit_risk = abs(entry - stop)
            if per_unit_risk <= 0:
                continue
            size = risk_dollars / per_unit_risk
            pos = {"side": side, "entry": entry, "stop": stop,
                   "size": size, "risk": risk_dollars}

    return pd.DataFrame(trades)


def report(trades: pd.DataFrame):
    if trades.empty:
        print("No trades generated.")
        return
    wins = trades[trades.r > 0]
    gross_win = trades.loc[trades.pnl > 0, "pnl"].sum()
    gross_loss = -trades.loc[trades.pnl < 0, "pnl"].sum()
    eq = trades["equity"]
    dd = ((eq.cummax() - eq) / eq.cummax()).max()
    print(f"Trades          : {len(trades)}")
    print(f"Win rate        : {len(wins) / len(trades):.1%}")
    print(f"Expectancy      : {trades.r.mean():+.3f} R")
    print(f"Profit factor   : {gross_win / gross_loss if gross_loss else float('inf'):.2f}")
    print(f"Max drawdown    : {dd:.1%}")
    print(f"Final equity    : ${eq.iloc[-1]:,.0f} (start ${START_EQUITY:,})")


if __name__ == "__main__":
    data = add_indicators(load_data())
    print(f"Loaded {len(data)} bars of {SYMBOL} {INTERVAL}")
    report(backtest(data))
