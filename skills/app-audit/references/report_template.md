# App Audit Report Template

Use this skeleton for the final consolidated deliverable. Every section from A through H must be populated. If a domain pack under `references/domains/` was active, include its domain-specific findings cleanly under Sections B–D and record uncovered domain scope in Section H.

---

```markdown
# Deep Product, UX, and Functional Audit: <Application Name>

- **Date of Audit**: YYYY-MM-DD
- **Target Application**: <URL or Local Path>
- **Auditing Framework**: `app-audit`
- **Active Domain Pack(s)**: <None | ml-playground | ...>
- **Personas Executed**: <Count and mode: parallel subagents or sequential fallback>
- **Audit Verdict**: [Production Ready | Needs Critical Remediation | Exploratory Alpha]

---

## A. Executive Summary

### 1. Overall Product Quality Assessment
<Concise 2–3 paragraph assessment of whether the application fulfills its core value proposition reliably and intuitively.>

### 2. Core Strengths
- **Strength 1**: <Description>
- **Strength 2**: <Description>

### 3. Biggest Weaknesses & Liabilities
- **Liability 1**: <Description>
- **Liability 2**: <Description>

### 4. Most Concerning Functional & Correctness Defects
- <Bullet summary of P0/P1 functional, calculation, or state defects>

### 5. Most Urgent UX Friction Points
- <Bullet summary of primary cognitive friction or workflow breaks>

### 6. High-Leverage Strategic Opportunities
- <Top capabilities that resolve observed user pain points>

---

## B. Critical Findings (P0 & P1)

### [CRIT-01] <Title>
- **Classification**: Observed Defect | Verified Correctness Defect | Observed UX Friction
- **Category**: Functional | UX & Interaction | Correctness | Visualization | Accessibility
- **Severity**: P0 | P1
- **Location**: <Screen / Route / Control>
- **Confidence**: High | Medium | Low
- **User Perspective**: <User intent>
- **Observation**: <What actually happened>
- **Why It Matters**: <Impact>
- **Independent Verification**: <Ground-truth check, formula/spec, or N/A>
- **Recommendation**: <Concrete UI or code fix>
- **Reproducibility & Steps**:
  1. Step 1...
  2. Step 2...
- **Evidence**: <Exact inputs, values, logs, or screenshots>

---

## C. UX and Product Findings

### 1. Onboarding & First-Time Experience
- **[UX-01] <Title>**: <Observation, impact, recommendation>

### 2. Configuration, Forms & Control Ergonomics
- **[UX-02] <Title>**: <Observation, impact, recommendation>

### 3. Interaction, Visual Feedback & Accessibility
- **[UX-03] <Title>**: <Observation, impact, recommendation>

### 4. Workflow Continuity & State Transitions
- **[UX-04] <Title>**: <Observation, impact, recommendation>

---

## D. Functional and Correctness Findings

### 1. Independently Verified Correctness Defects
| Finding ID | Feature / Metric | Displayed Value | Ground Truth | Discrepancy & Proof |
| :--- | :--- | :--- | :--- | :--- |
| **[CORR-01]** | <Feature or metric> | `<observed>` | `<expected>` | <Proof or rule violated> |

### 2. Visualization & Layout Integrity Issues
- **[VIZ-01] <Title>**: <Scale, axis, alignment, or visual mismatch and fix>

### 3. State Synchronization & Staleness Issues
- **[STALE-01] <Title>**: <Trigger condition, observed mismatch, fix>

### 4. Unverified Suspicions
- **[SUSP-01] <Title>**: <Observation, suspected cause, recommended verification method>

---

## E. Product Opportunities (P4)

### 1. [OPP-01] <Title>
- **Observed User Friction**: <Friction observed during testing>
- **Proposed Capability**: <Concrete proposal>
- **Expected Impact**: <User value and workflow improvement>
- **Implementation Complexity**: Low | Medium | High

---

## F. Prioritized Action Plan

### 1. Fix Immediately (P0 & Critical P1)
| Priority | Issue / Defect | Recommended Action | Impact | Complexity |
| :--- | :--- | :--- | :--- | :--- |
| **P0** | | | | Low / Medium / High |

### 2. Fix Next (P1 & Severe P2)
| Priority | Issue / Defect | Recommended Action | Impact | Complexity |
| :--- | :--- | :--- | :--- | :--- |
| **P1** | | | | Low / Medium / High |

### 3. Improve When Practical (P2 & P3)
| Priority | Issue / Defect | Recommended Action | Impact | Complexity |
| :--- | :--- | :--- | :--- | :--- |
| **P2** | | | | Low / Medium / High |

### 4. Strategic Product Opportunities (P4)
| Opportunity | Description | Value Proposition | Complexity |
| :--- | :--- | :--- | :--- |
| | | | Low / Medium / High |

---

## G. Detailed Findings Appendix

*Consolidated catalog of all deduplicated findings matching the finding schema.*

### [ALL-01] ...

---

## H. Areas Not Fully Tested

- **Uncovered Workflows / Modules**: <Features, modes, or domain scenarios not tested>
- **Unchecked Boundary Inputs**: <Edge cases or stress conditions omitted>
- **Browser / Platform Matrix**: <Unverified browsers, OSes, or viewport sizes>
- **Runtime Constraints**: <Subagent or browser automation limits encountered>
```
