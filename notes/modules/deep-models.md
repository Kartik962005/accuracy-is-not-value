# Study note — Foundation models, decision-focused models (SPO+), NHITS

Files: `src/ainv/models/{foundation,dfl,nhits,registry}.py`, `src/ainv/pipeline/tune_dfl.py`,
`configs/dfl.yaml` · Tests: `tests/test_dfl.py`, `tests/test_deep_models.py`

## Foundation models (models 8–10, wave 1)
| Model | Input | Output | Notes |
|---|---|---|---|
| `chronos2` | last 28 days of slot prices (2,688 values) | median of 96 slots | Amazon Chronos-2, rev `915ec43…` |
| `chronos2_cov` | same + load and wind+solar forecasts (past 28 days and target day) | median | uses Chronos-2's `past_covariates` / `future_covariates` |
| `timesfm25` | last 28 days | point forecast | Google TimesFM 2.5 200M, rev `1d95242…`; `infer_is_positive=False` because prices go negative |

Zero-shot: nothing is trained. Weights are pinned to exact Hugging Face commits, so the "same model"
means the same bytes every day. **H4 caveat:** these models may have seen 2025–26 prices in
pre-training, so only the sealed live days are clean evidence.

## Anchored SPO+ (models 12–13, wave 2)
**Loss.** For forecast p̂, actual p, oracle schedule z* = (c*, d*), oracle profit Π*(p):

ℓ(p̂, p) = Π*(2p̂ − p) − 2 J(p̂, z*) + Π*(p),  J(x, z) = Δ Σ xₜ(dₜ − cₜ) − costs(z)

**Why ℓ ≥ 0.** J is linear in prices: J(2p̂ − p, z*) = 2J(p̂, z*) − J(p, z*). Π*(2p̂ − p) is the best
profit at those prices, so it is ≥ J(2p̂ − p, z*). Substituting: ℓ ≥ −J(p, z*) + Π*(p) = 0.
At p̂ = p: ℓ = Π*(p) − 2Π*(p) + Π*(p) = 0.

**Subgradient.** ∂/∂p̂ of Π*(2p̂ − p) is 2Δ q(z̃) (envelope theorem; z̃ = best schedule at 2p̂ − p),
and of −2J(p̂, z*) is −2Δ q(z*). So g = 2Δ (q(z̃) − q(z*)), q = d − c. `test_spo_grad` checks
ℓ(p̂ + δ) ≥ ℓ(p̂) + g·δ for random δ, the defining property of a subgradient of a convex function.

**Anchoring + projection.** The network outputs u (96 slots, scaled back to €/MWh);
ũ = u − mean(u) + L̂ (OLS level), p̂ = clip(ũ, −600, 4000). Done with PyTorch ops, so autograd
zeroes gradient on clipped slots and subtracts the mean (the model can only change the day's
*shape*). Worked example in `test_projection_anchor_keeps_level_and_masks_clipped`:
u = [0, 0, 0, 9000], L̂ = 2250 → slot 3 is clipped; gradient of Σp̂ = [¼, ¼, ¼, −¾].

**Total loss.** SPO+ + (λ/H)·‖p̂ − p‖². V3 = linear; V4 = 32-unit MLP pre-trained on squared error.
Features: same-slot prices of t−1, t−2, t−7 (standardised) + weekday. Adam, 16-day batches,
150 steps, refit every 28 days, mean of 3 seeds. λ ∈ {0.1, 1} and lr ∈ {3e-4, 1e-3, 3e-3} are
chosen on the validation window only (`tune_dfl`, results in `configs/dfl.yaml`).

Training uses the pure LP (no MILP fallback), because SPO+'s guarantees rely on the convex LP.

## NHITS (model 11, wave 2)
Three stacks see the last 7 days (672 values, standardised per window) through max-pooling of 8, 4
and 1 and predict 4, 8 and 96 "knots" that are linearly interpolated to 96 slots — roughly the
daily level, the intra-day shape and the quarter-hour detail. Each stack removes what it explained
(backcast) before the next one looks. MAE loss, Adam, 800 steps, refit every 28 days.
Implemented in PyTorch instead of `neuralforecast` (which requires Ray): documented deviation.

## Refit schedule (`registry.Ensemble`)
Statistical models: every 7 days (latest Sunday). NHITS and DFL: every 28 days from 28 Dec 2025.
The daily job retrains them from scratch each morning on data up to the anchor — fast enough
(DFL ≈ 1 min per model, NHITS ≈ 10 s) and deterministic, so no model files need storing.

## Windows note
Smart App Control blocks brand-new compiled packages on this laptop, so torch is pinned to 2.9.1,
chronos-forecasting to 2.2.2 and transformers to 4.57.6. GitHub (Ubuntu) uses the same pins with
CPU-only torch.
