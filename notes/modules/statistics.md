# Study note — Statistics (`src/ainv/eval/stats.py`, `tests/test_stats.py`)

| Function | Answers | How |
|---|---|---|
| `dm_test(a, b, lags=7)` | Is model A's daily loss reliably lower than B's? | d = a − b; stat = mean(d) / √(HAC var / n); two-sided normal p-value |
| `newey_west_var(x, L)` | Variance allowing for autocorrelated days | γ₀ + 2 Σₖ (1 − k/(L+1)) γₖ (Bartlett weights) |
| `block_indices`, `bootstrap_ci` | Confidence intervals that respect weather spells | resample whole 7-day blocks (circular), 4,000 times |
| `h1_tau` | **H1**: do accuracy and value rank models alike? | Kendall's τ of mean MAE vs mean regret across models; bootstrap CI; supported if τ < 0.6 and upper bound < 1 |
| `h2_within_day` | **H2**: does shape explain value better than MAE? | per day, correlation across models of regret with MAE and with the shape metric; mean |shape| − |MAE|; supported if CI excludes 0 |
| `holm` | Many pairwise DM tests at once | p₍ᵢ₎ × (m − i + 1), made monotone |

**Worked DM example (`test_dm_by_hand_without_lags`).** Losses A = 3,4,5,4 and B = 2,2,2,2 → d = 1,2,3,2,
mean 2, variance 0.5, n = 4 → stat = 2 / √(0.5/4) = 5.66, p < 0.001: A is reliably worse.

**Why τ = 0.6?** τ = (agreeing pairs − disagreeing pairs) / all pairs; τ = 0.6 means 80% of model
pairs are ordered the same way by accuracy and by value. It was chosen before any result.
