# Independent Verification Guide

Generic protocols for verifying application correctness, state synchronization, and UI-to-data integrity across any interactive application. For domain-specific formulas and worked test cases (such as ML metrics and decision-boundary geometry), load the matching pack under `references/domains/` (for example, [ml-playground.md](./domains/ml-playground.md)).

---

## 1. Six-Step Verification Protocol

1. **Identify the Claim**: Pinpoint the exact metric, total, filter result, chart, badge, or state invariant shown in the UI.
2. **Determine Ground Truth**: Write down the canonical formula, specification, API contract, or business rule.
3. **Isolate a Minimal Case**: Construct the smallest input set (typically 2–10 records or steps) that exercises the behavior without noise.
4. **Compute Independently**: Derive expected output outside the app (script, calculator, pen-and-paper, or reference query).
5. **Compare Objectively**:
   - **Numeric Tolerance**: Set tolerance upfront (e.g., `±1e-3` or `±0.5` of the last displayed decimal place) so rounding differences are not misclassified as defects.
   - **Determinism First**: Pin a random seed or select a deterministic baseline before treating stochastic variance as a bug.
   - **Evidence Bundle**: Record exact inputs, active settings/filters, seed (if applicable), expected value, and observed value.
6. **Check Silent Failure Modes**: Look for bugs that do not throw visible errors (table below).

---

## 2. Common Silent Failure Modes

| Failure Mode | What It Looks Like | How to Detect |
| :--- | :--- | :--- |
| **Stale Results** | Inputs/filters/parameters change, but displayed output still reflects an earlier run with no warning. | Follow the State Staleness Protocol in Section 3. |
| **Scope / Label Mismatch** | UI card displays a value computed on a different subset (e.g., unfiltered total labeled as filtered count, or cached vs. live). | Change scope/filter drastically and verify the labeled value tracks the stated subset. |
| **Rounding / Formatting Errors** | Percentages do not sum to 100%, `NaN`/`Infinity`/`undefined` leaks into cards, or rounding hides meaningful deltas. | Test boundary ratios (`0/0`, `1/3`, `0`, `1`) and check cross-card consistency. |
| **Unit / Scale Distortion** | Axes, charts, or comparative bars use mismatched scales, truncated origins, or non-uniform units without disclosure. | Compare visual proportions directly against raw data values and axis labels. |
| **Copy / Behavior Drift** | Output is mathematically correct, but the tooltip, explanation, or helper text describes the opposite behavior. | Read displayed explanations alongside minimal test outputs. |
| **Partial Reset / State Leak** | Clicking Reset or switching items leaves residual state from the prior session in hidden inputs or downstream views. | Configure non-default state, switch/reset, and verify every dependent panel updates. |

---

## 3. State Staleness Verification Protocol

Run this sequence on any stateful screen that computes, filters, previews, or transforms output:

1. **Step 1 (Baseline)**: Configure input/state `A`, trigger computation/save/run, and record the displayed output and timestamp/summary.
2. **Step 2 (Modify Without Re-Running)**: Change a primary input or setting to `B` *without* clicking Run/Apply/Save.
   - **Expected**: Output either recomputes automatically, clears, or displays an unmistakable "Stale / Unsaved / Out of date" indicator.
   - **Defect**: UI displays old output alongside new input `B` with no staleness signal.
3. **Step 3 (Mutate Underlying Data)**: Add, edit, or delete records while old results remain visible.
   - **Expected**: Dependent metrics, counts, and visualizations update or invalidate immediately.
   - **Defect**: Item list reflects the edit while summary cards, charts, or badges retain pre-edit values.
4. **Step 4 (Async Race Check)**: Trigger a slow action with input `A`, then quickly switch to `B` before `A` resolves.
   - **Expected**: Response for `A` is cancelled or ignored; final UI matches `B`.
   - **Defect**: Slower response for `A` overwrites results for `B`.

---

## 4. Internal Invariant Checks

When no external oracle exists, still verify internal consistency:

- **Conservation**: Filtered subsets sum to total where mutually exclusive; item counts in badges match actual rendered rows/pages.
- **Idempotence**: Re-applying the same filter, save, or sort produces the same state without duplicating records or drifting values.
- **Symmetry / Reversibility**: Apply an action and undo/revert it (e.g., sort asc → desc → asc, toggle option on → off); verify exact return to prior state.
- **Monotonicity**: Tightening a filter never increases result count; widening date range never drops previously matching records.
