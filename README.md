# gc-strategies

Backtests for COMEX Gold futures (GC) based on two SSRN papers.

## Strategies

### 1. `vwap_regime_strategy.py` — VWAP regime-filtered intraday
Based on Bhatti, *A Regime-Filtered Intraday Trading Framework for Gold* ([SSRN 6650958](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6650958)).
200-EMA regime filter, entries on 50-EMA pullback/rejection relative to session VWAP,
50-EMA close-based trailing stop, ATR-based initial stop, 1% risk per trade, daily loss cap.
Runs on 15-minute GC=F bars (yfinance, ~60 days max).

### 2. `bollinger_meanrev_strategy.py` — Bollinger Band mean reversion
Inspired by Bell, *Arbitrage Trading Strategy in Gold Futures* ([SSRN 6077836](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6077836)).
Bollinger(20, 2) on daily GC=F: enter at band breach, exit at middle band,
band-width stop, optional shorts.

### 3. `overnight_gold_position_tools.pine` — TradingView strategy + position tool
Pine Script v6 port of the overnight London-fix idea (arm long 14:00–15:00 London,
exit into the 09:00–10:00 AM fix), with a 200-EMA regime gate, ATR disaster stop and
1%-equity-at-risk sizing. Draws an on-chart **position tool** per trade: entry line,
red risk zone / green reward zone box, BUY/EXIT arrows, and an exit label showing
realized P&L and R. Apply it to an XAU/USD (or GC) 1H chart in TradingView.

## Usage

```bash
pip install -r requirements.txt
python vwap_regime_strategy.py
python bollinger_meanrev_strategy.py
```

## Notes
- Data via yfinance (`GC=F`). No fees/slippage modeled — add before drawing conclusions.
- Educational/research use only. Not financial advice.
