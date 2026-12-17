# Study note — Battery simulator

Files: `src/ainv/battery/lp.py`, `src/ainv/battery/simulate.py` · Tests: `tests/test_battery.py`

## Purpose
Turn a price forecast into money. For each forecast: find the best charge/discharge schedule for
those prices, then pay that schedule at the **actual** prices. Compare with the best possible
schedule (the oracle, which knew the actual prices).

## The LP (H = 92/96/100 quarter-hours, Δ = 0.25 h)
maximise  Δ Σ πₜ(dₜ − cₜ) − Δ Σ (ωs dₜ + ωb cₜ)
s.t. xₜ = xₜ₋₁ + Δ(ηc cₜ − dₜ/ηd), x₀ = x_H = 0, 0 ≤ cₜ,dₜ ≤ P, 0 ≤ xₜ ≤ B

Primary battery: P = 1 MW, B = 4 MWh, ηc = ηd = √0.85 ≈ 0.922,
ωb = ωs = (0.5 × 1062.5 + 20) ₹ / 98.5785 ₹/€ ≈ **5.59 €/MWh** (provisional rate).

## How it is coded
Variables stacked as [c (H), d (H), x (H)]. `linprog` minimises, so cost = Δ(π + ωb) for c and
−Δ(π − ωs) for d. One equality row per quarter-hour: −Δηc·cₜ + (Δ/ηd)·dₜ + xₜ − xₜ₋₁ = 0 (x₀ = 0 is
simply absent from row 1). The last state of charge has bounds [0, 0]. Solver: HiGHS.

## Worked example (`test_lp_toy`)
Prices 10, 50, 10, 50 €/MWh; no costs. Charge 1 MW for 15 min at 10 € → pays 2.50 €, stores
0.25 × 0.922 = 0.2305 MWh. Discharge 0.85 MW for 15 min at 50 € (0.85 × 0.25 / 0.922 = 0.2305 MWh
taken from storage) → earns 10.625 €. One cycle = 8.125 €; two cycles = **16.25 €**.

## Simultaneous charge and discharge
The LP allows cₜ and dₜ both > 0. That can pay only when prices are deeply negative: running
c = P and d = ηP together keeps storage constant and earns ΔP[π(η − 1) − ωb − ηωs], positive only
if π < −(ωb + ηωs)/(1 − η) ≈ **−69 €/MWh** here (`lp_threshold`). If the LP does both in any
quarter-hour, the day is re-solved as a **MILP** with a binary uₜ (cₜ ≤ P·uₜ, dₜ ≤ P(1 − uₜ)).

## Value numbers
- realised = J(actual, schedule from forecast); oracle = J(actual, schedule from actual)
- regret = oracle − realised ≥ 0
- capture = Σ realised ÷ Σ oracle (ratio of sums; daily ratios explode on flat days)
- annualised regret = mean daily regret × 365 ÷ P (€/MW-year)

## Tests → bugs
| Test | Bug caught |
|---|---|
| `test_lp_toy` | wrong efficiency placement or sign in the objective |
| `test_lp_flat` | trading when there is nothing to gain (costs ignored) |
| `test_limits_and_oracle_bound` | power/SoC limits broken; day not ending empty; regret < 0 |
| `test_lp_vs_milp_agree_without_simultaneous` | MILP formulation differing from LP |
| `test_milp_fallback_on_deep_negative_prices` | "burning" energy on negative-price days |
| `test_clock_change_lengths` | hard-coded 96 |
