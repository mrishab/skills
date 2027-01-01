---
name: code-style
description: >-
  Applies Martin Fowler's 66 Refactoring Catalog rules file by file across a
  target module, PR diff, or entire codebase using a resumable queue loop. Use
  when refactoring a module or repository for code style, applying Fowler's
  refactoring catalog, cleaning up code incrementally file by file, or running
  a continuous refactoring loop until all files are processed.
version: 1.0.0
author: Rishab Manocha
tags: [refactoring, code-style, martin-fowler, clean-code, automation]
---

# Code Style: File-by-File Refactoring Loop

Applies Martin Fowler's 66 Refactoring Catalog rules systematically across a module, pull request, or entire codebase by processing one file at a time through a deterministic, disk-backed queue until every file is reviewed and refactored.

## Trigger Criteria

Activate this skill when the user asks to:

- Apply `mrishab/code-style` or Martin Fowler's refactoring catalog to a module, directory, or whole repository.
- Run a file-by-file refactoring loop until all code-style improvements are completed.
- Clean up readability, encapsulation, conditional logic, data organization, or API clarity across multiple files.

Do not activate this skill when:

- Running a metric-only static smell audit without file-by-file catalog review (use `code-smell-auditor` instead).
- Fixing SonarQube-specific Java rules (use `fix-sonarqube`) or a single React LOC cap (use `loc-fitness`).

## Reference Catalog

Load [refactoring-catalog.md](./references/refactoring-catalog.md) as the rulebook for all 66 refactorings across 7 chapters:

1. Basic Refactorings (`basic`)
2. Encapsulation (`encapsulation`)
3. Moving Features (`moving-features`)
4. Organizing Data (`organizing-data`)
5. Simplifying Conditional Logic (`simplify-conditional-logic`)
6. Refactoring APIs (`refactoring-apis`)
7. Dealing with Inheritance (`dealing-with-inheritance`)

## Step-by-Step File-by-File Loop

Resolve `<skill-dir>` to this installed skill directory when invoking `queue_cli.py` from a target repository.

### Step 1: Initialize the File Queue

Scope the queue to a specific module, the entire repository, or a PR diff:

```bash
# Single module or directory
python3 <skill-dir>/scripts/queue_cli.py init --target src/billing

# Entire repository
python3 <skill-dir>/scripts/queue_cli.py init --target .

# PR diff only
python3 <skill-dir>/scripts/queue_cli.py init --mode pr --base main
```

`init` validates `--root` and `--target`, discovers all non-generated source files (resolving git paths from the repository top-level when `--root` is a subdirectory in PR mode), records each file's full SHA-256 hash in `.code-style-state.json`, drops out-of-scope pending entries and deleted paths, and preserves completed entries for existing files whose content hash has not changed. Invalid paths, `--batch < 1`, or malformed state JSON exit with code 2.

### Step 2: Pop the Next File

Fetch one file at a time to keep context focused and prevent context pollution:

```bash
python3 <skill-dir>/scripts/queue_cli.py next
```

When `remaining=0`, the loop is complete. Stop and report the summary from `python3 <skill-dir>/scripts/queue_cli.py status`.

### Step 3: Read and Refactor the Current File

1. Read the target file in full (and direct type/interface definitions only if needed to preserve signatures).
2. Evaluate the file against the 7 chapters in [refactoring-catalog.md](./references/refactoring-catalog.md), prioritizing high-leverage readability and structural improvements:
   - Simplify nested conditionals with Guard Clauses, Decompose Conditional, or Replace Conditional with Polymorphism.
   - Replace imperative loops with Pipelines or Split Loop; replace magic literals and temp variables.
   - Extract cohesive functions/variables, introduce parameter objects, remove dead code and flag arguments.
   - Encapsulate collections/records and separate queries from modifiers.
3. Preserve external behavior strictly. Do not change public APIs without updating all callers in the same step.

### Step 4: Verify Before Advancing

Run the repository's formatter, linter, typechecker, and targeted tests on the modified file:

- If all checks pass, create an atomic commit (`style(<module>): apply <rules> to <file>`) when git commits are requested, then mark the file complete:

```bash
python3 <skill-dir>/scripts/queue_cli.py complete \
  --file <path> \
  --status refactored \
  --rules "Replace Nested Conditional with Guard Clauses,Extract Function" \
  --note "Flattened validation flow and extracted price calculation"
```

- If the file already conforms cleanly with no worthwhile refactorings, mark it clean:

```bash
python3 <skill-dir>/scripts/queue_cli.py complete --file <path> --status clean --note "No refactoring needed"
```

- If tests fail twice after attempting a fix, revert the file with `git checkout -- <path>` and record it as skipped so the loop never stalls:

```bash
python3 <skill-dir>/scripts/queue_cli.py complete --file <path> --status skipped --note "Reverted after test failure; needs manual review"
```

### Step 5: Repeat Until Queue Drains

Return to Step 2 and continue popping files until `remaining=0` or the session PR budget (recommended max 10 refactored files per PR) is reached.

## Hard Rules and Anti-Patterns

- **One file per context turn:** Never load dozens of source files into context at once. Always process one file (or one tightly coupled file + its direct test) per loop iteration.
- **No behavior drift:** Every refactoring must be behavior-preserving. Never change business logic, error semantics, or edge-case handling while refactoring style.
- **No churn for churn's sake:** If a file is already clear and idiomatic, mark it `clean` and move on. Do not apply inverse refactorings back and forth (for example, Extract Function vs. Inline Function).
- **Skip generated and vendor files:** Never edit lockfiles, build outputs, migrations, or auto-generated API clients.
- **Keep queue state untracked:** Add `.code-style-state.json` to `.gitignore` (or delete it after finishing) so local queue state is never committed to the repository.
- **Circuit breaker:** If `progress_hash` from `queue_cli.py next` does not change between consecutive iterations, halt immediately and inspect why the file was not marked complete.

## Verification

Before finishing a run, check queue completion and repository health:

```bash
python3 <skill-dir>/scripts/queue_cli.py status
```

Confirm all modified files pass the project's formatter, linter, typechecker, and test suite with exit code 0.
