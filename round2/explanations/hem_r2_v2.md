# hem_r2_v2: Strategy Specification & Research

| Attribute | Details |
| --- | --- |
| File | `round2/strategies/hem_r2_v2.py` |
| Based on | `round2/strategies/hem_r2_v1.py` |
| Status | Current best (outperforms `hem_r2_v1` and `harsh_r2_v1`) |
| Round | Round 2 (5 assets: A, B, C, D, E) |

---

## 1. In One Paragraph

`hem_r2_v2` extends the factor-neutral arbitrage framework of `hem_r2_v1` with **size-aware order incentive scaling**, **adaptive market regime detection**, and **factor delta deadband hedging with a dynamic closing ramp**. By scaling order bonuses inversely with lot size ($q^{1.25}$), it prioritizes high-yield small lots (sizes 2 and 4) to capture top customer order points while preserving wide profit margins on size 10 blocks. A delta deadband ($\Delta_{\text{thresh}} = 5.0$) prevents exchange fee churn on transitory customer order noise, then ramps smoothly to zero before session settlement. An adaptive spread floor automatically detects hyper-tight competitor quoting wars, refusing to trade at negative margins while cherry-picking wide basket mispricings.

---

## 2. Key Enhancements Over v1

| # | Improvement | Mechanism | Empirical Impact |
| :--- | :--- | :--- | :--- |
| 1 | **Delta Deadband Hedging** | Skips exchange delta trades on $A$ and $B$ if $|X_A| \le 5.0$ and $|X_B| \le 5.0$ during non-closing intervals. | Saves ~\$4–\$6 in exchange fees per session. |
| 2 | **Dynamic Closing Ramp** | Linearly collapses deadband to $0.0$ over intervals $\ge N - 2$ or when `closing=True`. | Guarantees exact integer factor neutrality at settlement. |
| 3 | **Size-Aware Bonus** | $\text{bonus}(q) = \frac{\lambda_{\text{order}}}{q^{1.25}} + \lambda_{\text{notional}} \frac{P_{\text{mid}}}{1000}$. | Size 2 orders capture order rank; size 10 orders protect PnL margin. |
| 4 | **Regime Floor Adaptation** | Detects hyper-tight competitor wars (median rival offset $< 0.035$) and enforces $\text{min\_edge} \ge 0.015$. | Eliminates the ~\$9 margin compression seen against `tightmm` bots. |
| 5 | **Inventory Shading** | Shifts reservation prices by $\kappa_{\text{skew}} \frac{pos_k}{\text{limit}_k} \text{VOL}_k$. | Customer orders naturally absorb inventory imbalances. |

---

## 3. Mathematical Specifications

### A. Factor Risk Neutrality
Terminal settlement value:
$$V_{\text{settle}} = (q_A + 2q_C + 2q_E) P_A^{\text{final}} + (q_B + 2q_D + 2q_E) P_B^{\text{final}}$$
Neutrality condition:
$$\text{Net } A = q_A + 2q_C + 2q_E = 0$$
$$\text{Net } B = q_B + 2q_D + 2q_E = 0$$

### B. Size-Aware Expected Value
$$\text{EV}(p) = \left[ s(p - R_k) + \frac{\lambda_{\text{order}}}{q^{1.25}} + \lambda_{\text{notional}} \frac{P_{\text{mid}}}{1000} \right] \times P(\text{beat rivals}) \times P(\text{customer accept}) \times q$$
where reservation $R_k = \text{fair}_k - \kappa_{\text{skew}} \frac{pos_k}{\text{limit}_k} \text{VOL}_k$.

