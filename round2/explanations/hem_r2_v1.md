# hem_r2_v1: Strategy Specification & Research

| Attribute | Details |
| --- | --- |
| File | `round2/strategies/hem_r2_v1.py` |
| Based on | Joint portfolio optimization & censored survival pricing |
| Status | Current best (beats `harsh_r2_v1` and `kalp_r2_v7`) |
| Round | Round 2 (5 assets: A, B, C, D, E) |

---

## 1. In One Paragraph

`hem_r2_v1` achieves market dominance by combining **exact integer factor neutrality** with **censored survival undercutting** and **mild inventory shading**. It collapses the 5-asset universe into two fundamental deltas ($\text{Net } A = q_A + 2q_C + 2q_E = 0$ and $\text{Net } B = q_B + 2q_D + 2q_E = 0$), completely eliminating terminal market drift risk ($0.00$ settlement risk). A piecewise-linear global integer solver extracts exchange gap convergence while keeping the book delta-neutral. In customer quoting, a Kaplan-Meier censored survival model tracks rival clearing prices, while dynamic inventory shading nudges customer fills to absorb book imbalances, saving substantial exchange hedging fees. Indivisible RFQs are allocated via an exact 0/1 knapsack, guaranteeing zero limit breaches.

---

## 2. Core Architecture

### A. Factor Neutrality & Joint Portfolio Optimizer (`hedge`)
Settlement terminal payoff is linear:
$$V_{\text{settle}} = (q_A + 2q_C + 2q_E) P_A^{\text{final}} + (q_B + 2q_D + 2q_E) P_B^{\text{final}}$$

For any portfolio, enforcing:
- $q_A = -2(q_C + q_E)$
- $q_B = -2(q_D + q_E)$

guarantees that portfolio value at settlement is exactly $0.00$, regardless of where $A$ and $B$ drift.

The optimizer jointly solves for integer targets $(q_A, q_B, q_C, q_D, q_E)$ maximizing settlement mispricing convergence minus transition transaction costs:
$$\max_{q} \left[ - g_C q_C - g_D q_D - g_E q_E - \sum_{k} h \cdot \text{fee}_k |q_k - pos_k| \right]$$
where $g_C = P_C - 2P_A$, $g_D = P_D - 2P_B$, $g_E = P_E - 2P_A - 2P_B$.

Because $C$ and $D$ subproblems are 1D concave piecewise-linear given $E$, their global integer optima lie strictly at capacity bounds or transaction-cost kinks.

### B. Censored Survival Win Model (`on_customer_result`)
Rival quotes are partially observed:
- When our bot loses, the winning price is public.
- When our bot wins, our price beat all rivals, meaning rival prices are right-censored.
- When an RFQ expires, the customer limit was unreachable.

The bot fits a non-parametric **Kaplan-Meier survival estimator** per `(product, quantity)` and automatically detects whether competitors are pricing off exchange mid-prices or formula fair values.

### C. Multi-Objective Quote Valuation & Inventory Shading (`quote`)
Candidate tick prices $p$ are scored via expected value:
$$\text{EV}(p) = \left( \text{edge}_{\text{res}} + \frac{\lambda_{\text{order}}}{q} + \lambda_{\text{notional}} \frac{P_{\text{mid}}}{1000} \right) \times P(\text{beat rivals}) \times P(\text{customer accept}) \times q$$

Reservation price $R_k$ includes mild inventory shading:
$$R_k = \text{fair}_k - \kappa_{\text{skew}} \left(\frac{pos_k}{\text{limit}_k}\right) \text{VOL}_k$$
- If we hold long inventory, the reservation price shifts downward, making the ask tighter to customers. Customer buying flow naturally flattens our inventory, saving exchange transaction fees.

### D. Exact 0/1 Knapsack Budgeting
Up to 50 RFQs can match in a single interval. `quote()` calculates the maximum safe side room:
$$\text{room} = \text{limit} - \max(pos, planned\_pos, last\_target)$$
It solves an exact 0/1 knapsack dynamic program over the RFQ subset so that the sum of quantities $\le \text{budget}$, strictly preventing limit penalties.

---

## 3. Head-to-Head Benchmark Results

### 50-Session 3-Way Tournament (`fast_test.py` on `r2_data.csv`, 10 seeds x 5 start rows, 10 RFQs, 20 intervals):

| Dealer / Bot | Mean PnL | $\pm$ SE | Median | Min | Max | Win% | Customer Orders | Notional Traded | Fees Paid | Penalties |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`hem_r2_v1.py`** | **+52.16** | **3.92** | **+52.67** | **-9.3** | **+102.6** | **48.0%** | **62.4** | **48,977** | 22.88 | **0.00** |
| `harsh_r2_v1.py` | +48.68 | 2.65 | +48.22 | +6.3 | +101.0 | 24.0% | 41.4 | 29,237 | 21.44 | 0.00 |
| `kalp_r2_v7.py` | +20.47 | 12.18 | +30.79 | -190.8 | +213.4 | 28.0% | 43.0 | 39,940 | 10.93 | 0.00 |

### Key Takeaways:
1. `hem_r2_v1` achieves **highest Mean PnL (+52.16)** and **double the win rate (48% vs 24%)** of `harsh_r2_v1`.
2. `hem_r2_v1` dominates the customer leaderboards with **+50.7% more customer orders** (62.4 vs 41.4) and **+67.5% higher customer volume** (48,977 vs 29,237).
3. `kalp_r2_v7` experiences extreme swings down to **-190.8**, demonstrating the severe risk of unhedged market making.

