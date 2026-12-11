# Speaking script (Group7 final, daily LightGBM, with system slide)

## Slide 1

[0:25] Hello everyone. Our project is a crowding-reversal strategy in crypto perpetual futures. Every day we use LightGBM to rank nineteen Binance perpetuals, then short the most crowded coins and buy the least crowded. We follow the course's research loop: framework, features, model and strategy. The short answer: the signal is real, but this daily portfolio does not make money after costs.

## Slide 2

[0:50] A perpetual future has no expiry, so the exchange uses funding to keep it close to spot. When many traders are long with leverage, funding and the premium rise, and longs pay shorts every eight hours. That crowd is fragile: holding is expensive, and a small pullback can trigger forced liquidations that feed on themselves. So our hypothesis is that the most crowded coins underperform the rest the next day. The trade: short the three most crowded, buy the three least crowded, hold for twenty-four hours. The label is the next-day return including the funding actually paid or received, minus that day's average across coins, so we only predict relative performance.

## Slide 3

[0:50] These rules were frozen on October twenty-sixth, before we looked at any returns. The universe is nineteen Binance USDT-margined perpetuals, listed at least sixty days, with at least twenty million dollars of daily volume. The data run from 2020 to 2025: hourly bars, the premium index and actual funding settlements. At midnight UTC we build twelve features from closed bars only. LightGBM scores every eligible coin, and at the one a.m. open we short the three lowest scores and buy the three highest, one sixth of the book each. We hold for a day and repeat. Costs are seven basis points per side. The universe only contains coins that still exist, so results are biased upward.

## Slide 4

[0:50] The validation protocol has three parts. Training starts in 2020 with an expanding window. 2021 to 2024 is split into sixteen quarterly folds: the model is refit every quarter, tuned only on the last twenty percent of the training window, with a one-day purge so labels cannot leak. 2025 was sealed and opened only once. The model ladder goes from a simple rule to Ridge to LightGBM, and we move up only if the gain in IC is statistically above zero. We also wrote two stop conditions in advance: stop if the IC interval contains zero, or if net Sharpe at seven basis points is not positive. Every look is logged: twenty-nine trials.

## Slide 5

[0:50] Before modeling we ran the Chapter 2 point-in-time checks at three levels. Values pass: every feature is built from bars that closed before midnight UTC and from funding that had already settled, with no negative knowledge delays. The PIT Validator's leakage test, on the right, correlates each feature with the next return; all twelve are at or below 0.13, far under the 0.30 flag, while a planted control that uses tomorrow's return is caught at 1.0, so the test works. A timing placebo also kills the funding signal when we shift it 21 days. The universe level fails, and we disclose it: eligibility uses only past data, but the dataset only has coins that still trade, so LUNA and FTT are missing and results are biased upward. Identifiers are not an issue: nineteen original symbols, no renames.

## Slide 6

[0:55] The model sees twelve features in three groups. Five measure crowding: the funding z-score, the last funding rate, the funding streak, and the level and change of the premium. Three describe price and volume, and four describe the market state. On their own, the crowding features point the right way: more crowded means a worse next day, and their IC barely changes after removing Bitcoin beta. But the SHAP summary on the right tells a different story. The two features LightGBM relies on most are thirty-day correlation with Bitcoin and seven-day volatility. These are slow traits. The model mostly learned long Bitcoin and Ether, short volatile altcoins, not the crowding mechanism itself.

## Slide 7

[1:10] This is the headline table the guideline asks for, validation next to the 2025 holdout, which we opened once. Signal: daily IC is 0.059 in validation, positive in all sixteen folds, and 0.031 in 2025; both intervals exclude zero. Portfolio: the long-three, short-three daily book has a gross Sharpe of only 0.27 in validation, and in 2025 it flips to minus 0.83. It turns over about 387 times a year. For comparison, simply holding all coins in equal weight had a Sharpe of 1.08 in validation and minus 0.53 in 2025. Costs: at seven basis points per side, net Sharpe is minus 0.27 and minus 1.96; break-even is 3.5 basis points, half of our assumed cost. The stop-ladder overlay cuts drawdown to fourteen percent, but only because the stop fired in April 2021 and the book then sat flat. The book is market-neutral, with a beta of 0.04, and it even gained 12.6 percent during LUNA, so the losses come from coin selection and costs, not market direction. After twenty-nine logged trials the deflated Sharpe is 0.01. In Chapter 20's terms this is decay with a sign flip: the signal holds, the portfolio does not. Ridge looked better in validation, but the protocol chose LightGBM, so we did not switch.

## Slide 8

[0:35] Here is the ranking result. Mean daily Spearman IC in validation: the one-feature rule scores 0.027, Ridge 0.038, and LightGBM 0.059, with an interval from 0.045 to 0.074, positive in all sixteen folds. Each step up the ladder passed the escalation rule, so LightGBM is the chosen model. In the 2025 holdout, shown in orange, the IC falls to 0.031 but stays significant. So the first stop condition is not triggered: the signal is real.

## Slide 9

[0:35] Why? Turnover. The predictions change every day, so the book turns over 387 times a year. The chart shows what that does to the Sharpe ratio: 0.27 before costs, minus 0.27 at seven basis points per side, and minus 0.58 when spreads are three times wider. At seven basis points, trading costs about twenty-seven percent a year, double the 13.6 percent gross profit. Break-even is only 3.5 basis points per side, half of our assumed cost.

## Slide 10

[0:55] We see three reasons why a high IC still loses money. First, most of the IC comes from slow traits. Long-three, short-three only trades the extremes, so the short leg sits in the most volatile altcoins, and a few rally days erase the edge. Second, turnover is too high for the size of the edge: 387 times a year against a break-even of 3.5 basis points. Third, crowding seems to reverse only when Bitcoin is volatile. We split the days by Bitcoin volatility tercile and thirty-day trend. Only the two high-volatility regimes are positive: net Sharpe 1.47 when Bitcoin is rising and 2.22 when it is falling, over 329 days. All four low- and mid-volatility regimes are negative. That fits the mechanism, because reversals need liquidation cascades. But we found it after looking at the validation data, so it is a hypothesis, not a result.

## Slide 11

[0:30] We also turned the research into a tool: Crowding Terminal, a Streamlit web app in English and Chinese. On the left, the market overview shows funding, premium and a crowding rank for every coin. On the right, the backtest lab: its default settings reproduce this report, net Sharpe minus 0.27, break-even 3.5 basis points, turnover 387 times a year, and you can change the model, names per side, costs and stops. The app only reads saved results and never retrains the model, so it cannot touch the holdout.

## Slide 12

[0:45] To conclude. The signal passed: IC 0.059 in validation and 0.031 in 2025, both significant. The portfolio failed: net Sharpe minus 0.27 and minus 1.96, with breakeven at only 3.5 basis points. So stop condition two is triggered, and per our protocol we stop: this design is not recommended for live trading. Our one next step changes one thing only: trade only when Bitcoin's thirty-day volatility is in its top tercile, and stay flat otherwise. It is logged as trial thirty and will be tested once, only on new data from 2026 onward. Thank you; we welcome your questions.

Total: 9:10