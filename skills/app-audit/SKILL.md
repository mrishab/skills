---
name: app-audit
description: >-
  Conduct a deep product, UX, and functional audit of any interactive web or
  desktop application. Orchestrates multi-perspective subagents, prioritizes
  real UI interaction over DOM inspection, independently verifies outputs and
  calculations, and generates prioritized, evidence-backed audit reports.
  Supports pluggable domain packs (such as ML playgrounds). Use when auditing,
  reviewing, or performing exploratory QA on an interactive application.
version: 1.0.0
author: Rishab Manocha
tags: [audit, ux, product, qa, testing, exploratory-testing, subagents]
---

# App Audit

Conduct a thorough product, usability, interaction, and functional correctness audit of an interactive application using multi-perspective exploration, independent verification, and prioritized reporting.

## Trigger Criteria

- **Activate when**:
  - Auditing, reviewing, or performing deep exploratory testing on an interactive web, frontend, or desktop application.
  - Evaluating end-to-end user journeys, UX friction, state synchronization, edge-case resilience, or output correctness.
  - Running a pre-release product review or UX teardown of an app (including specialized tools via optional domain packs).
- **Do NOT activate when**:
  - Writing or running simple backend unit/integration tests.
  - Running headless smoke checks with no real UI interaction.
  - Performing static code quality, refactoring, or lint audits (use `code-smell-auditor`, `code-style`, `fix-sonarqube`, or `loc-fitness` instead).

## Optional Domain Packs

Load a domain pack only when auditing a matching application type:

- **ML Playgrounds / Interactive Model Explorers**: Load [ml-playground.md](./references/domains/ml-playground.md) for pedagogy/ML-practitioner/visualization personas, classification/regression/clustering metric proofs, decision-boundary geometry checks, and ML-specific edge cases.

To extend this skill to another domain (for example, RL sandboxes, financial calculators, or editors), add a new file under `references/domains/<domain>.md` defining extra personas, ground-truth verification rules, end-to-end journeys, and adversarial inputs.

## Core Philosophy

1. **Substance Over Checklist**: Checking that buttons click and DOM nodes render is not an audit. Use real workflows, test mental models, and probe edge cases.
2. **Quality Over Quantity**: 12 reproducible, high-impact findings beat 100 generic observations.
3. **Real Interaction Over DOM Inspection**: Interact through visible UI, screenshots, mouse/keyboard events, and user flows. Use DOM and source-code inspection only *after* observing an issue visually to confirm root cause.
4. **Independent Verification**: Successful execution is not proof of correctness. Independently verify displayed metrics, totals, charts, and derived state against ground truth.
5. **Zero Hallucinations**: Ground every finding in observed behavior or verified math. Quarantine unconfirmed concerns as *Unverified Suspicion*.

## Primary Testing Loop

```text
[1. Observe Screen] -> [2. Anticipate Expectation] -> [3. Formulate Action]
         -> [4. Execute UI Interaction] -> [5. Observe Actual Response]
         -> [6. Compare Expected vs Actual] -> [7. Probe Stale State & Verify]
         -> [8. Capture Evidence & Document Finding]
```

## Audit Workflow

### Phase 1: Product Discovery & Mental Mapping

1. **Orientation**: Open the application and explore layout, navigation, core controls, data inputs, views, and output displays.
2. **Mental Map**: Record primary user jobs-to-be-done, configurable inputs/settings, state transitions, persistence/export features, and error surfaces.
3. **Target Audience**: Identify who the app serves (novice, practitioner, internal operator, student) and assess how well the default state serves them.
4. **Domain Pack Check**: Load any matching file from `references/domains/`.

### Phase 2: Multi-Perspective Exploration

Divide coverage across the 7 core personas in [subagent_roles.md](./references/subagent_roles.md), plus any extra personas from an active domain pack:

| # | Persona | Primary Focus |
| :--- | :--- | :--- |
| 1 | **First-Time User & Onboarding** | Initial clarity, affordances, terminology, safe first run. |
| 2 | **UX & Interaction Designer** | Information hierarchy, density, feedback, accessibility, empty/error states. |
| 3 | **Functional & Calculation Validator** | Independent verification of displayed values, totals, constraints, and state. |
| 4 | **Exploratory & Non-Linear Tester** | Stale state, rapid interactions, out-of-order steps, reset/undo behavior. |
| 5 | **Product Gap & Value Analyst** | Workflow bottlenecks, missing expected capabilities, retention friction. |
| 6 | **Workflow & Task Completion Auditor** | End-to-end real user journeys, backtracking, accidental context loss. |
| 7 | **Adversarial & Edge-Case Specialist** | Boundary/empty/extreme inputs, invalid states, error recovery. |

> **Runtime Fallback**: If parallel subagent spawning is unavailable, run all personas sequentially in deterministic order, grouping closely related lenses (e.g., Onboarding + Workflow, Validator + Adversarial). If browser or DevTools automation is unavailable, perform guided interactive checks where possible and record untested visual/interaction areas in **Section H (Areas Not Fully Tested)** rather than reporting them as defects.

### Phase 3: End-to-End Workflows & Non-Happy Paths

1. Execute complete multi-step user journeys from initial load through configuration, primary action, result inspection, switching views/modes, and export/reset.
2. Test beyond the happy path:
   - Empty, single-item, duplicate, extreme, and invalid inputs.
   - Modifying inputs *after* a run to verify stale-state indicators or automatic recomputation.
   - Rapidly toggling tabs, controls, or submissions while async work is in flight.
   - Resetting state to check for leaked residual values.

### Phase 4: Independent Verification

Follow the 6-step protocol in [verification_guide.md](./references/verification_guide.md) (plus domain checks from an active domain pack):

1. Identify the claimed output, metric, formula, or invariant.
2. Determine ground truth from specification, contract, or canonical math.
3. Isolate a minimal reproducible test case.
4. Independently compute expected output (Python, pen-and-paper, or reference tool).
5. Compare using objective criteria:
   - **Numeric Tolerance**: Define tolerance upfront (e.g., `±1e-3` or `±0.5` of the last displayed decimal place) so rounding noise is not misclassified as a defect.
   - **Determinism First**: Pin a seed or pick a deterministic baseline before reporting nondeterministic variance as a bug.
   - **Reproducible Evidence**: Attach exact inputs, configuration state, seed (if any), and expected vs. observed values.
6. Check silent failure modes: stale cached outputs, unit/scale mismatches, `NaN`/divide-by-zero handling, UI-vs-state drift, and correct numbers paired with misleading copy.

### Phase 5: Synthesis & Report Generation

1. Deduplicate overlapping persona findings into single, high-impact items.
2. Classify each finding:
   - **Observed Defect**: Demonstrable functional failure or broken UI state.
   - **Verified Correctness Defect**: Output, invariant, or visualization proven wrong against ground truth.
   - **Observed UX Friction**: Interaction, cognitive load, or workflow breakdown experienced firsthand.
   - **Product Opportunity**: Capability or simplification directly addressing observed friction.
   - **Unverified Suspicion**: Anomalous concern that could not be fully confirmed (always segregated).
3. Prioritize with the P0–P4 matrix below and write the final report using [report_template.md](./references/report_template.md) (Sections A–H).

## Severity Matrix

| Severity | Level | Definition | Generic App Examples |
| :--- | :--- | :--- | :--- |
| **P0** | **Critical** | App crashes, hangs, corrupts data, or produces catastrophically wrong core results. | Unrecoverable crash/freeze; silent data loss; primary calculation completely inverted. |
| **P1** | **High** | Major workflow, core output, or state integrity is broken or severely misleading. | Stale results displayed after input edit with no indicator; wrong subset shown under metric label; blocked primary flow. |
| **P2** | **Medium** | Meaningful UX friction, secondary bug, or missing essential context. | No loading feedback on slow action; missing chart/table labels; destructive reset without warning. |
| **P3** | **Low** | Minor usability, layout, typography, or cosmetic inconsistency. | Tooltip alignment glitch; slight contrast issue on secondary control; inconsistent rounding. |
| **P4** | **Opportunity** | High-value capability or simplification resolving observed user friction. | Side-by-side comparison; shareable state URL; bulk edit or undo. |

## Finding Schema

```markdown
### [FINDING-ID] <Concise, Descriptive Title>

- **Classification**: Observed Defect | Verified Correctness Defect | Observed UX Friction | Product Opportunity | Unverified Suspicion
- **Category**: Functional | UX & Interaction | Correctness | Visualization | Accessibility | Product Gap
- **Severity**: P0 | P1 | P2 | P3 | P4
- **Location**: <Screen, Route, Tab, or Control>
- **Confidence**: High | Medium | Low
- **User Perspective**: <What the user was trying to accomplish>
- **Observation**: <What actually happened during interaction>
- **Why It Matters**: <Impact on usability, trust, or correctness>
- **Independent Verification**: <Ground-truth check, formula/spec, or N/A>
- **Recommendation**: <Concrete UI or code remediation>
- **Reproducibility & Steps**:
  1. Go to ...
  2. Configure ...
  3. Trigger ...
  4. Observe ...
- **Evidence**: <Exact values, inputs, logs, or screenshots>
```

## Hard Rules & Anti-Patterns

- **No source-only defects**: Never file an `Observed Defect` solely from reading source code without reproducing it through the UI (quarantine unexecuted concerns as `Unverified Suspicion`).
- **No unverified math claims**: Never call a displayed metric or chart wrong without attaching an independent calculation, tolerance check, and deterministic inputs.
- **No mixed suspicions**: Never place `Unverified Suspicion` items into P0–P3 defect tables; keep them segregated in Section D.4.
- **No vague recommendations**: Never write generic advice like "improve UX" or "add validation" without naming the exact control, copy, state, or behavior change.
- **No fabricated evidence**: Record untested flows or unavailable tooling honestly in Section H instead of guessing outcomes.

## Verification Checklist

- [ ] Reported defects were observed via real UI/interactive workflows, not solely from reading source code.
- [ ] Every correctness claim attaches an independent derivation, spec citation, or minimal reproduction.
- [ ] Duplicate observations across personas are merged and prioritized.
- [ ] Every recommendation specifies concrete UI or code changes (no vague "improve UX").
- [ ] Every P4 opportunity traces directly to observed user friction.
- [ ] Unverified suspicions are segregated from verified defects.
- [ ] Final report includes all Sections A–H from [report_template.md](./references/report_template.md).
