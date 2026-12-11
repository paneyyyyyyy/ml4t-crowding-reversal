# v2 protocol: low-turnover crowding strategy (frozen 2026-11-03, before any v2 return was computed)

## Why v2
v1 (daily long3/short3, LightGBM score) had a real but small signal (val IC +0.059) that costs ate:
net Sharpe -0.27 (2021-24), 2025 -1.96. v2 keeps the economic idea, makes "crowding" explicit,
fixes the coin-selection rule, and trades far less often.

## 1. Definition of crowding (known at decision time d 00:00 UTC)
- F7  = mean daily funding paid by longs over the last 7 days (actual settlements). Funding is the
        price longs pay to keep a leveraged long open; high F7 = longs crowded, negative = shorts crowded.
- P7  = mean perp-minus-index premium over the last 7 days. The market maker who sells us the perp hedges
        in spot and earns this basis; it widens toward the crowded side.
- Crowding score C (the declared default; replaced by the Step-0 winner) = average of the cross-sectional ranks of F7 and P7 among eligible coins (-0.5 .. +0.5).
  Most crowded long = highest C; most crowded short = lowest C.
- Extreme crowding (C3 only): spread = mean F7 of the 3 highest-score coins minus mean F7 of the 3 lowest;
  "extreme" = spread above the 70th percentile of its own history up to d-1 (expanding, >= 180 days).

## 1b. Step 0: which market signal measures crowding? (decided by data, 2021-24 only)
Each candidate signal is a different hypothesis of "who is crowded". Tested by weekly Spearman IC against the
next 7-day funding-adjusted return (Monday decisions, non-overlapping), Newey-West 95% CI, sign so that
positive IC = reversal works (crowded side underperforms).
- S1 funding level F7          (leveraged longs paying to stay in)
- S2 premium level P7          (perp bid above spot: futures-side demand)
- S3 funding shock: F7 z-score vs own 90d history (crowding that is unusual for that coin)
- S4 volume surge: log(7d / 30d quote volume) x sign(F7) (fresh money piling into the funded side)
- S5 price run-up: 7d return (price crowding / chasing)
- S6 composite C = mean rank of F7 and P7 (default in section 1)
Rule: the strategy uses the signal with the highest IC among those whose CI lower bound > 0; if none qualifies it
uses S6 (declared default) and the write-up says so. The 6 signals add 6 trials to the ledger (N = 29 + 6 + 8 = 43).
Open interest and liquidations would be natural extra signals, but they are not in the downloaded archive and
Binance was unreachable from this session, so they are listed as future work.

## 2. Coin selection (fixed rule, not tuned)
Start from the 19 Binance USDT-M perps already downloaded (known survivorship bias). A coin is eligible on d if
1. listing age >= 90 days (new listings have unstable funding and thin books);
2. 30-day average daily quote volume >= 100M USDT (cost/impact; illiquid coins are expensive to trade);
3. funding settled on >= 5 of the last 7 days and premium available (crowding must be measurable);
4. tradable open at 01:00 on d and d+1.
Cost tier by liquidity: ADV >= 300M -> 7 bp per side (5 fee + 2 half-spread); 100-300M -> 10 bp per side.

## 3. Portfolio construction
Dollar-neutral, gross 1.0 (0.5 per side), equal weight, 3 names per side, weights drift between rebalances.
Funding actually paid/received is in the return. Execution: open of the 01:00 UTC bar.

## 4. Pre-declared candidate set (K = 8 = 4 designs x 2 directions)
Direction: R = reversal (short most crowded long, long most crowded short); F = follow the crowd (opposite sign).
- C1 weekly: every Monday, rebalance fully to top/bottom 3 by C, hold 7 days.
- C2 weekly + band: every Monday, keep a held name while it is still in its side's top 5; refill to 3.
- C3 extreme-only: C2, but a Monday position is opened/kept only when the crowding spread is extreme; else flat.
- C4 high-vol regime: C2, but hold only when BTC 30d vol tercile (expanding, known at t) is high; else flat.

## 5. Selection (2021-01-01 .. 2024-12-31 only)
- Primary: highest net Sharpe over 2021-24 among the 8.
- Robustness check reported: net Sharpe in 2021-22 and 2023-24 separately; walk-forward selection
  (for Y = 2022, 2023, 2024 pick the best candidate on data before Y, record Y) = honest estimate of the
  selection procedure.
- Multiple testing: Deflated Sharpe with N = 29 (v1 ledger) + 6 signals + 8 designs = 43 trials.
- Go rule for v2: chosen net Sharpe > 0 AND DSR > 0.5 AND both halves > 0. Otherwise report "No-Go".

## 6. Out-of-sample
- 2025: already opened for v1 => NOT a clean holdout. Run the frozen choice once and label it "re-used".
- 2026: Binance archive not reachable from this session at freeze time; to be run once when downloaded,
  with no change to the rules.
