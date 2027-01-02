---
name: code-smell-auditor
description: >-
  Audits and refactors all 23 Refactoring.Guru code smells across pull requests
  and whole codebases using a deterministic Top-N drain loop, SARIF 2.1.0
  output, and hash-keyed waivers. Use when reviewing PRs for code quality,
  reducing technical debt, scanning a repository for code smells, or running an
  iterative refactoring workflow.
version: 1.0.0
author: Rishab Manocha
tags: [refactoring, code-smells, static-analysis, sarif, clean-code]
---

# Code Smell Auditor

Detects, triages, and refactors all 23 Refactoring.Guru code smells across pull requests and whole repositories using a deterministic pre-scan, staged Top-N drain loops, and hash-keyed waivers.

## Trigger Criteria

Activate this skill when the user asks to:

- Audit a PR diff or entire codebase for code smells, bloaters, coupling, or technical debt.
- Run an iterative or goal-loop refactoring pass across a repository.
- Identify and fix specific Refactoring.Guru smells (for example, Long Method, Large Class, Feature Envy, Shotgun Surgery, Duplicate Code, or Message Chains).

Do not activate this skill when:

- Fixing SonarQube-specific Java/Spring rule IDs (use `fix-sonarqube` instead).
- Enforcing a single React component LOC cap (use `loc-fitness` instead).
- Writing greenfield features where no refactoring or review was requested.

## Architecture and Reference Loading

Keep context clean by loading only the reference file needed for the active phase:

- Load [intra-file-smells.md](./references/intra-file-smells.md) for Phases 1 to 3 local smells (Bloaters, Dispensables, and intra-file OO Abusers).
- Load [cross-file-smells.md](./references/cross-file-smells.md) for Phase 3 hierarchy/generality smells (`refused-bequest`, `speculative-generality`) plus Phases 4 and 5 (coupling and git-history smells).
- Load [refactoring-catalog.md](./references/refactoring-catalog.md) for all 66 Martin Fowler refactoring rules from `https://refactoring.com/catalog/` (with URLs, aliases, inverses, tags, and book editions) when choosing treatments during remediation.

Each reference entry covers all Refactoring.Guru sections: **Signs and Symptoms**, **Reasons for the Problem**, **Treatment**, **Payoff**, **Performance** (only `long-method` has one upstream; all others are explicitly marked `Not listed on Refactoring.Guru.`), and **When to Ignore** (13 upstream, 10 labeled as skill heuristics), plus **Deterministic Check**.

Never load the entire repository into context. Always run `<skill-dir>/scripts/smell_cli.py` (resolved relative to this installed skill directory) first to pinpoint exact file paths, line ranges, fingerprints, and metrics.

### Static vs. LLM-Reviewed Coverage

- **Automated in `smell_cli.py`:** Python files get 17 smells (`long-method`, `large-class`, `long-parameter-list`, `data-clumps`, `switch-statements`, `refused-bequest`, `lazy-class`, `speculative-generality`, `comments`, `feature-envy`, `inappropriate-intimacy` private-member access only, `message-chains`, `middle-man`, `duplicate-code`, `dead-code` via `vulture` when installed, `divergent-change`, and `shotgun-surgery`). Non-Python files get `message-chains`, `switch-statements`, `long-parameter-list` (including arrow functions), `duplicate-code`, `divergent-change`, and `shotgun-surgery`.
- **LLM/manual review required:** Six semantic smells (`primitive-obsession`, `temporary-field`, `data-class`, `alternative-classes-with-different-interfaces`, `incomplete-library-class`, and `parallel-inheritance-hierarchies`) plus bidirectional import cycles for `inappropriate-intimacy` are reviewed directly by the agent using the reference checklists.

## Execution Modes

### Mode A: PR Mode (Default for Pull Requests)

Scan the full contents of all tracked files changed against `--base` (`git diff <base>...HEAD`) so reviews finish in seconds (resolving paths from the git top-level even when `--root` is a subdirectory). For `duplicate-code` and `speculative-generality`, the full repository is used as the comparison corpus while findings stay anchored to changed files. Fails loudly with exit code 2 on invalid `--root`, unresolvable `--base`, negative `--top`, or malformed waiver JSON:

```bash
python3 <skill-dir>/scripts/smell_cli.py --mode pr --base main --top 10 --format summary
```

Generate SARIF 2.1.0 for CI or inline annotations (SARIF defaults to all findings without truncation):

```bash
python3 <skill-dir>/scripts/smell_cli.py --mode pr --base main --format sarif --out .smell-audit/pr-findings.sarif
```

### Mode B: Whole-Codebase Top-N Drain Loop

Run phases strictly in order so earlier phases shrink the codebase and prevent inverse-smell oscillation (such as Message Chains vs. Middle Man, or Large Class vs. Lazy Class):

1. **Phase 1 (Shrink):** `dead-code`, `duplicate-code`
2. **Phase 2 (Bloaters):** `long-method`, `large-class`, `long-parameter-list`, `data-clumps`, `primitive-obsession`
3. **Phase 3 (OO Abusers and Dispensables):** `switch-statements`, `temporary-field`, `refused-bequest`, `data-class`, `lazy-class`, `speculative-generality`, `comments`
4. **Phase 4 (Couplers):** `feature-envy`, `inappropriate-intimacy`, `message-chains`, `middle-man`, `alternative-classes-with-different-interfaces`, `incomplete-library-class`
5. **Phase 5 (Git-History One-Shot):** `divergent-change`, `shotgun-surgery`, `parallel-inheritance-hierarchies`

Run one phase at a time with `--top N` (default `N=5` for auto-refactoring, `N=10` for audit):

```bash
python3 <skill-dir>/scripts/smell_cli.py --mode repo --root . --phase 2 --top 5 --format summary
```

Phase 5 relies on `git log` history, which does not clear when working-tree files change. Run Phase 5 as a single-pass architectural review and record resolved or accepted items in `.smell-waivers.json`.

## Step-by-Step Remediation Loop

For each batch returned by `smell_cli.py`:

1. **Verify green baseline:** Run the repository's linter, typechecker, and unit tests before editing. If a target file has zero test coverage, add a characterization test first or report it as audit-only.
2. **Check the When to Ignore gate:** Read the smell's entry in `references/`. If the occurrence is an intentional pattern (for example, Factory `switch`, Proxy/Decorator `middle-man`, Strategy/Visitor `feature-envy`, or a *why* comment), record a hash-keyed waiver instead of refactoring:

```bash
python3 <skill-dir>/scripts/smell_cli.py --add-waiver \
  --rule-id smell/middle-man \
  --fingerprint <partialFingerprint> \
  --file <path> \
  --reason "Intentional Proxy pattern decoupling payment gateway"
```

3. **Apply minimal idiomatic refactoring:** Use the recommended treatment from `references/` (for example, Extract Method, Extract Class, Introduce Parameter Object, Move Method, Hide Delegate).
4. **Re-scan and test:** Re-run `smell_cli.py` on the modified files to confirm the finding cleared and no inverse smell was introduced. Run the project's formatter, linter, typecheck, and targeted tests.
5. **Commit or roll back:** Make one atomic commit per fixed smell or cohesive module (`refactor(scope): <treatment> [<smell-id>]`). If tests or lint fail twice on the same symbol, run `git checkout -- <files>` to roll back and log the item for human review.
6. **Repeat until drained:** Continue running the phase command until it returns 0 findings, hits the PR diff cap (maximum 10 files or 400 changed LOC per PR), or repeats the same `progress_hash` twice in a row.

## Hard Rules and Anti-Patterns

- **No metric gaming:** Never cram statements onto one line, strip blank lines, or delete assertions just to drop LOC below a threshold.
- **No blind suppressions:** Never insert broad linter disables (`eslint-disable`, `# noqa`, `@SuppressWarnings`) to silence findings. Every waiver in `.smell-waivers.json` requires a concrete technical reason tied to the smell's When to Ignore criteria.
- **No mega-PRs:** Cap each autonomous refactoring PR to a single phase, at most 10 files, and at most 400 LOC diff so reviewers can verify safety.
- **Keep runtime artifacts untracked:** Add `.smell-audit/` to `.gitignore` so temporary SARIF reports are never committed; commit `.smell-waivers.json` only when waivers are intentionally shared with the team.
- **Circuit breaker:** Stop the loop immediately if `progress_hash` does not change between two consecutive runs, preventing infinite loops on unfixable items.

### Always-True Audit & Preservation Hard Rules (PR #165 review)

1. **Never delete tests or mappers** — Do not delete unit tests or mapping classes/registrations (e.g., MapStruct `uses = { ... }`) during an audit; if removal appears warranted, leave them in place, defer, and flag for human review (PR #165 review).
2. **Do not convert normal control flow into exceptions** — Never replace normal branching/return paths with gratuitous `throw` statements when refactoring (PR #165 review).
3. **Preserve `final` declarations** — Never remove `final` from local variables, fields, parameters, or catch clauses that are not reassigned; SonarQube and similar analyzers flag the removal (PR #165 review). *(Note: respect project-specific rules that prohibit `final class` when mocking requires subclassing.)*
4. **Preserve `required` and validation annotations** — Never strip `required = true` or boundary validation annotations (e.g., on `@PathVariable`/`@RequestParam`), because higher-layer validation detection fails fast (PR #165 review).
5. **Prefer Immutable collections** — Never downgrade immutable collections (e.g., Guava `ImmutableMap`/`ImmutableList`/`ImmutableSet`) to mutable or weaker alternatives where immutable collections are mandated by static analysis (PR #165 review).
6. **Flag hardcoded attribute names in search arrays** — Search for `String[][] SEARCH_FIELDS` (and similar arrays) containing raw string literals like `"name"`; require `<Entity>.ATTR_<FIELD_NAME>` constants from the entity interface, defining missing constants there first (PR #165 review).
7. **Flag hardcoded parameter/path keys** — Search for hardcoded `"id"` (and similar keys) in `@PathVariable`/`@RequestParam` mappings; require `PROPNAME_ID` / sibling `PROPNAME_*` constants, defining missing ones in the base controller (PR #165 review).
8. **Flag direct vendor/env/URL coupling** — Never read environment variables, depend on a specific AI/service vendor, or define API endpoints/base URLs/domains outside dedicated global configuration beans (PR #165 review).
9. **Never instantiate `ObjectMapper` locally** — Locate the project's shared `ObjectMapper` singleton/bean (check `AGENT.md` / `AGENTS.md` for its documented location first), name that singleton explicitly in every finding, and replace `new ObjectMapper()` calls with reuse of the shared instance without mutating it (PR #165 review).

## Verification

Before concluding any audit or refactoring pass, confirm:

```bash
# 1. Confirm remaining findings in the active phase decreased (or reached 0)
python3 <skill-dir>/scripts/smell_cli.py --mode repo --root . --phase <active-phase> --top 10 --format summary

# 2. Confirm SARIF output validates cleanly when requested
python3 <skill-dir>/scripts/smell_cli.py --mode pr --base main --format sarif --out .smell-audit/findings.sarif
```

Also run the target repository's own test suite, typechecker, and linter and confirm all checks exit 0.
