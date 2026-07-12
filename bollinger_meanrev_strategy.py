"""
Bollinger Band Mean-Reversion Strategy for GC (COMEX Gold Futures)
==================================================================
Inspired by: Bell, "Arbitrage Trading Strategy in Gold Futures" (SSRN 6077836),
which shows overnight long-gold returns (between London fixes, 2000-2010)
resembling a Bollinger Band strategy extracting mean-reversion profits.

Implementation: classic Bollinger(20, 2) mean reversion on daily GC=F.
  Long  : close crosses below lower band -> enter next open;
          exit when close crosses back above the middle band (SMA20)
  Short : symmetric at the upper band (optional, on by default)
  Stop  : BAND_STOP_MULT * band width beyond entry band

Data: yfinance daily bars.
"""

import numpy as np
import pandas as pd
import yfinance as yf

# ---------------- parameters ----------------
SYMBOL = "GC=F"
START = "2005-01-01"
BB_LEN = 20
BB_STD = 2.0
ALLOW_SHORTS = True
BAND_STOP_MULT = 1.0     # stop = 1x band width beyond the entry band
START_EQUITY = 100_000
RISK_PCT = 0.01


def load_data() -> pd.DataFrame:
    df = yf.download(SYMBOL, start=START, auto_adjust=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df.dropna()


def add_bands(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["mid"] = df["Close"].rolling(BB_LEN).mean()
    sd = df["Close"].rolling(BB_LEN).std(ddof=0)
    df["upper"] = df["mid"] + BB_STD * sd
    df["lower"] = df["mid"] - BB_STD * sd
    df["width"] = df["upper"] - df["lower"]
    return df.dropna()


def backtest(df: pd.DataFrame) -> pd.DataFrame:
    equity = START_EQUITY
    trades = []
    pos = None

    for i in range(1, len(df) - 1):
        bar = df.iloc[i]
        nxt = df.iloc[i + 1]          # execute signals at next open

        # ---- exits ----
        if pos is not None:
            exit_px = None
            if pos["side"] == "long":
                if bar["Low"] <= pos["stop"]:
                    exit_px = pos["stop"]
                elif bar["Close"] >= bar["mid"]:
                    exit_px = nxt["Open"]
            else:
                if bar["High"] >= pos["stop"]:
                    exit_px = pos["stop"]
                elif bar["Close"] <= bar["mid"]:
                    exit_px = nxt["Open"]
            if exit_px is not None:
                pnl = (exit_px - pos["entry"]) * pos["size"] * (1 if pos["side"] == "long" else -1)
                equity += pnl
                trades.append({"exit_time": df.index[i + 1], "side": pos["side"],
                               "entry": pos["entry"], "exit": exit_px,
                               "pnl": pnl, "r": pnl / pos["risk"], "equity": equity})
                pos = None

        # ---- entries ----
        if pos is not None:
            continue
        side = None
        if bar["Close"] < bar["lower"]:
            side = "long"
        elif ALLOW_SHORTS and bar["Close"] > bar["upper"]:
            side = "short"
        if side:
            entry = nxt["Open"]
            stop = (entry - BAND_STOP_MULT * bar["width"] if side == "long"
                    else entry + BAND_STOP_MULT * bar["width"])
            risk_dollars = equity * RISK_PCT
            per_unit = abs(entry - stop)
            if per_unit <= 0:
                continue
            pos = {"side": side, "entry": entry, "stop": stop,
                   "size": risk_dollars / per_unit, "risk": risk_dollars}

    return pd.DataFrame(trades)


def report(trades: pd.DataFrame):
    if trades.empty:
        print("No trades generated.")
        return
    wins = trades[trades.pnl > 0]
    gross_win = wins.pnl.sum()
    gross_loss = -trades.loc[trades.pnl < 0, "pnl"].sum()
    eq = trades["equity"]
    dd = ((eq.cummax() - eq) / eq.cummax()).max()
    yrs = (trades.exit_time.iloc[-1] - trades.exit_time.iloc[0]).days / 365.25
    cagr = (eq.iloc[-1] / START_EQUITY) ** (1 / yrs) - 1 if yrs > 0 else np.nan
    print(f"Trades          : {len(trades)}")
    print(f"Win rate        : {len(wins) / len(trades):.1%}")
    print(f"Expectancy      : {trades.r.mean():+.3f} R")
    print(f"Profit factor   : {gross_win / gross_loss if gross_loss else float('inf'):.2f}")
    print(f"Max drawdown    : {dd:.1%}")
    print(f"CAGR            : {cagr:.2%}")
    print(f"Final equity    : ${eq.iloc[-1]:,.0f} (start ${START_EQUITY:,})")


if __name__ == "__main__":
    data = add_bands(load_data())
    print(f"Loaded {len(data)} daily bars of {SYMBOL}")
    report(backtest(data))
