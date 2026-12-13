# Group 7 final presentation: speaker script

10 minutes, 12 slides, about 50 seconds per slide. Same text as the speaker notes in the PPTX.

## Slide 1: Crowding reversal in crypto perpetuals: one honest holdout

Good morning. We are Group 7, and our topic is crowding reversal in crypto perpetual futures. At the midterm we found a real signal, but trading it every day cost more than it earned. For the final, we tested the teacher's five suggestions, made every choice on 2021 to 2024 data only, froze the design, and then ran it once on new data from November 2 to December 6, 2026. The short answer: we fixed the cost problem, but the holdout does not confirm the signal, so by our pre-written rules the verdict is No-Go.

*95 words, about 38 seconds*

## Slide 2: Five suggestions from the teacher, five experiments

The teacher gave us five suggestions, and each one became a pre-registered experiment on 2021 to 2024 data. Fewer coins: the ten largest coins by volume, two per side, worked best. Direction: long-short was the most stable, while short-only lost money. Holding period: daily rebalancing lost money and weekly was best. Models: we added an LSTM and compared four models on the same folds. The final design, v3, ranks coins by their seven-day average funding rate, goes long the two least crowded and short the two most crowded of the top ten, and rebalances every Monday.

*96 words, about 38 seconds*

## Slide 3: Rules written first, holdout opened once

We split the data into four periods. 2020 is for training only. 2021 to 2024 is validation, where every choice was made. 2025 and January to October 2026 were already seen at the midterm, so we only report them. November 2 to December 6, 2026 is the only clean holdout. The order was: write the rules and commit them, run the experiments, freeze the setup with a git tag, and only then download the holdout data and run it once. Two disclosures. Our first run crashed while building the data panel, before any number was computed; we fixed the bug and ran once. And a teammate's separate version, with a different design, evaluated the same window two days after us; we do not use any of its results.

*128 words, about 51 seconds*

## Slide 4: Every input was knowable at 00:00 UTC

All data comes from Binance's public archive: hourly prices, the premium index, and actual funding settlements. Every feature records the time of the last data point it used, and not a single row uses information after the decision time at midnight UTC. Both the label and the backtest trade at the 1 a.m. open, and the volume filter only uses the 30 days before each decision. We also correct something we said at the midterm: LUNA and FTT were not excluded, they were never in our data. That is survivorship bias, and it makes our results look better than they would have been.

*103 words, about 41 seconds*

## Slide 5: At 7 days, no ML model beats the simple funding rule

We compared a simple rule, Ridge, LightGBM and LSTM on two label lengths, using the same 16 walk-forward folds and the same twelve features. A more complex model only replaces a simpler one if the confidence interval of its IC gain is above zero. With a one-day label LightGBM wins, as at the midterm, but a daily signal means daily trading, and costs eat it. With a seven-day label Ridge and LightGBM are only slightly ahead of the rule, well inside the noise, so we keep the rule. LSTM is the weakest on both labels; we simply have too little data. After the holdout we also dropped the two features the midterm screening had rejected: in five of six comparisons the IC did not change.

*125 words, about 50 seconds*

## Slide 6: Fewer coins and weekly rebalancing win; daily trading loses

The portfolio experiments changed one factor at a time: direction, coin universe, holding period, then weighting. At each step we picked the best net Sharpe among the candidates that were positive in both 2021 to 2022 and 2023 to 2024. Orange marks the winner of each step. Short-only lost heavily during the 2023 to 2024 altcoin rally, so long-short stays. The top ten coins with two per side beat larger universes, which supports the teacher's idea of dropping small altcoins. Daily rebalancing turned the book over about 330 times a year and lost money; a full weekly rebalance was best. Inverse-volatility weights did not help.

*105 words, about 42 seconds*

## Slide 7: Costs are no longer the bottleneck

Costs were our main midterm problem, and they are now solved. Annual turnover fell from 387 times to 55 times. The break-even cost rose from 3.5 basis points per side to 115, while we pay only about 8. The chart on the right raises costs up to four times. The validation Sharpe stays above one, and the two already-seen periods only reach zero at three to four times our cost. So if this strategy fails, costs will not be the reason.

*81 words, about 32 seconds*

## Slide 8: Market-neutral, but weekly holding has a tail risk

All risk numbers are computed on the daily returns of the whole portfolio, as the teacher asked. The strategy's beta to Bitcoin is close to zero, and its maximum drawdown is minus 33 percent, against about minus 80 percent for the passive benchmarks. A volatility target with a drawdown stop cuts the drawdown to minus 26 percent but also lowers the Sharpe ratio, so we report it and do not deploy it. On the right is the tail risk of weekly holding: in April 2021 the ML challenger was short Dogecoin when it rallied for three days, and with no stop during the week it lost 82 percent in two weeks. That is real, not a data error.

*118 words, about 47 seconds*

## Slide 9: Positive P&L, but the signal is not confirmed

This is the headline table. On the left is validation, in the middle the holdout, and on the right the benchmarks: the ML model LightGBM under the same trading rules, and two passive portfolios. Our deployed signal is the non-ML rule, so the main strategy and the rule baseline are the same. In the holdout the net Sharpe was 1.77 and we made 2.4 percent, while Bitcoin fell 41 percent. But the IC was minus 0.004, with a confidence interval of plus or minus 0.21: no evidence of a signal. The Deflated Sharpe Ratio is 0.19 with our 61 trials, 0.17 after a later feature check, and only 0.07 if we also count the 94 trials of our teammate's parallel version. Five weeks is too short, so these numbers are descriptive only.

*132 words, about 53 seconds*

## Slide 10: Steady in validation, smaller since 2025, flat in the crash

On the left are the equity curves after costs, on a log scale. The strategy rose steadily from 2021 to 2024; in 2025 and 2026 it was still positive but much weaker, with a Sharpe ratio of about 0.6 to 0.7. The ML challenger, in orange, was almost wiped out in the Dogecoin episode of April 2021. On the right is the holdout: Bitcoin and the equal-weight portfolio fell about 40 percent, while our strategy stayed flat and ended slightly up. That is what a dollar-neutral long-short book is designed to do.

*92 words, about 37 seconds*

## Slide 11: Value was lost at the signal; the hedge structure saved the P&L

So where was value lost? First, at the signal: the IC fell from 0.059 to almost zero, and only two of the five weeks were positive. Second, the portfolio actually gained: shorting the highest-funding coins, such as Bitcoin and NEAR, earned 4.6 percent a week in the crash, while the long side lost 4.1 percent. Third, costs were fine. Fourth, inference fails: the Deflated Sharpe stays below 0.5 however we count the trials. The chart below matters most: in validation the long side made the money, but since 2025 the short side earns and the long side loses. Only one of the three pre-registered conditions passed, so the verdict is No-Go, and the outcome is never resolves.

*117 words, about 47 seconds*

## Slide 12: Costs fixed, signal unconfirmed

To conclude. The cost problem from the midterm is fixed. We tested all five of the teacher's suggestions, and the answer is: fewer coins, weekly trading, long-short, and a simple rule is enough; the LSTM was the weakest. The holdout was only five weeks, with a positive net Sharpe but an IC of zero, and the multiple-testing check fails, so the verdict is No-Go. We propose only one next step: keep the rules exactly as they are, paper-trade them for 26 more weeks until June 2027, evaluate once, and report the long and short sides separately. Thank you, we are happy to take questions.

*104 words, about 42 seconds*
