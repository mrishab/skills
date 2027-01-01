# Intra-File Code Smells Reference (Phases 1 to 3)

Covers the 12 Refactoring.Guru code smells detectable primarily within individual files or local AST scopes.

## Phase 1: Shrink

### 1. Dead Code (`dead-code`, Dispensables)
- **Signs and Symptoms:** A variable, parameter, field, method, or class is never referenced or lies in an unreachable branch.
- **Root Cause:** Leftover code after requirement changes or fixes, or unreachable conditional branches.
- **Treatment:** Delete unused code and files; apply **Inline Class** or **Collapse Hierarchy** for obsolete classes, and **Remove Parameter** for unused parameters.
- **When to Ignore:** Dynamic reflection entrypoints, framework lifecycle hooks, or exported public library APIs.
- **Deterministic Check:** Language-native unused analyzers (`knip` for JS/TS, `vulture` for Python, `deadcode` for Go) plus AST unreachable-statement checks.

### 2. Duplicate Code (`duplicate-code`, Dispensables)
- **Signs and Symptoms:** Two or more code fragments look almost identical.
- **Root Cause:** Copy-pasting "almost right" code under deadline pressure.
- **Treatment:** Same class: **Extract Method**; sibling subclasses: **Extract Method** + **Pull Up Field**, **Pull Up Constructor Body**, **Form Template Method**, or **Substitute Algorithm**; unrelated classes: **Extract Superclass** or **Extract Class**; conditionals: **Consolidate Conditional Expression** or **Consolidate Duplicate Conditional Fragments**.
- **When to Ignore:** Rare cases where merging two superficially similar fragments couples unrelated domains or makes code less obvious.
- **Deterministic Check:** `jscpd` or rolling normalized line/token-window hashing (`>= 6` non-trivial lines and `>= 120` normalized characters, keyed by content-hash fingerprints so waivers survive line shifts).

## Phase 2: Bloaters

### 3. Long Method (`long-method`, Bloaters)
- **Signs and Symptoms:** A method contains too many lines of code (Refactoring.Guru flags >10 lines for scrutiny; practical default threshold is >40 executable lines).
- **Root Cause:** Incremental additions ("just two more lines") feel easier than extracting a new method.
- **Treatment:** **Extract Method** (especially around loops), **Decompose Conditional**, or **Replace Method with Method Object** when local variables block extraction.
- **When to Ignore:** Rarely ignored; method-call overhead is negligible in almost all runtimes. Ignore only in generated code or flat declarative dispatch tables.
- **Deterministic Check:** `lizard -L 40` or AST function body non-blank, non-comment, non-docstring line count (`> 40`).

### 4. Large Class (`large-class`, Bloaters)
- **Signs and Symptoms:** A class accumulates too many fields, methods, or lines of code (default: >300 LOC, >15 methods, or >10 fields).
- **Root Cause:** Adding new features to an existing class instead of creating a cohesive collaborator.
- **Treatment:** **Extract Class** for separable components, **Extract Subclass** for variant behavior, **Extract Interface** for client-facing subsets, and **Duplicate Observed Data** to separate UI from domain logic.
- **When to Ignore:** Auto-generated schema/protocol classes.
- **Deterministic Check:** AST class LOC, method count, and field count.

### 5. Long Parameter List (`long-parameter-list`, Bloaters)
- **Signs and Symptoms:** A method accepts more than 3 or 4 parameters.
- **Root Cause:** Passing scattered primitives instead of querying an object or passing a cohesive parameter object.
- **Treatment:** **Replace Parameter with Method Call**, **Preserve Whole Object**, or **Introduce Parameter Object**.
- **When to Ignore:** Do not remove parameters if doing so would introduce an unwanted dependency between classes.
- **Deterministic Check:** `lizard -a 4` or AST formal parameter count (>4).

### 6. Data Clumps (`data-clumps`, Bloaters)
- **Signs and Symptoms:** Identical groups of 3+ variables (such as host, port, user, password or x, y, z) appear repeatedly across parameter lists or classes.
- **Root Cause:** Related values never promoted into a dedicated domain object. Test: delete one value; if the remaining values lose meaning, they belong in a class.
- **Treatment:** Group fields into a class, pass it via **Preserve Whole Object** or **Introduce Parameter Object**, and move related behavior into the new class.
- **When to Ignore:** When passing a whole object would create an undesirable coupling between otherwise independent modules.
- **Deterministic Check:** Frequent co-occurrence mining on normalized parameter names across signatures (`>= 3` shared params in `>= 3` functions).

### 7. Primitive Obsession (`primitive-obsession`, Bloaters)
- **Signs and Symptoms:** Using primitives instead of small Value Objects (money, phone, coordinates), numeric/string type codes (`USER_ADMIN_ROLE = 1`), or string keys in maps/dicts to simulate objects.
- **Root Cause:** Adding a quick primitive field feels cheaper than creating a small class.
- **Treatment:** **Replace Data Value with Object**, **Introduce Parameter Object**, **Replace Type Code with Class / Subclasses / State-Strategy**, and **Replace Array with Object**.
- **When to Ignore:** Simple internal values with no validation rules, units, or formatting behavior.
- **Deterministic Check:** AST scan for `>= 3` primitive fields/params sharing a domain prefix or repeated magic-constant type codes.

## Phase 3: OO Abusers and Dispensables

### 8. Switch Statements (`switch-statements`, Object-Orientation Abusers)
- **Signs and Symptoms:** A complex `switch`/`match` statement or long `if/elif/else` chain branching on type codes.
- **Root Cause:** Procedural type-checking scattered across the codebase instead of polymorphism.
- **Treatment:** **Replace Type Code with Subclasses** or **State/Strategy** combined with **Replace Conditional with Polymorphism**; use **Replace Parameter with Explicit Methods** or **Introduce Null Object** for null checks.
- **When to Ignore:** Simple switches performing trivial actions, or switches inside **Factory Method** / **Abstract Factory** choosing which class to instantiate.
- **Deterministic Check:** AST `switch`/`match` case count (`>= 4`) or `if/elif` branch depth (`>= 4`).

### 9. Temporary Field (`temporary-field`, Object-Orientation Abusers)
- **Signs and Symptoms:** Instance fields only receive values under specific circumstances and stay `null`/`None`/empty the rest of the time.
- **Root Cause:** Using object fields as scratch variables to pass data inside a single algorithm.
- **Treatment:** Move temporary fields and their algorithm into a dedicated class via **Extract Class** (or **Replace Method with Method Object**), and use **Introduce Null Object** to remove null checks.
- **When to Ignore:** Lazy-initialized caches that are legitimately populated on first access and valid thereafter.
- **Deterministic Check:** AST field tracking: fields absent from `__init__`/constructor, assigned in only 1 non-init method, or null-checked repeatedly.

### 10. Data Class (`data-class`, Dispensables)
- **Signs and Symptoms:** A class contains only fields and trivial getters/setters with no domain behavior operating on its own data.
- **Root Cause:** Classes created as passive structs while behavior lives in external service/helper classes.
- **Treatment:** **Encapsulate Collection**, migrate external logic inward with **Move Method** and **Extract Method**, and tighten mutability with **Remove Setting Method** and **Hide Method**.
- **When to Ignore:** Wire-format DTOs, API request/response schemas, ORM entities, or immutable value records intentionally separated from I/O services.
- **Deterministic Check:** AST ratio of trivial getters/setters >= 80% of methods with 0 non-trivial behavior methods.

### 11. Lazy Class (`lazy-class`, Dispensables)
- **Signs and Symptoms:** A class does too little (e.g., 0 to 1 trivial methods and <15 LOC) to justify its maintenance overhead.
- **Root Cause:** A class shrank after refactoring or was created for planned features that never materialized.
- **Treatment:** **Inline Class** or **Collapse Hierarchy**.
- **When to Ignore:** Intentional thin abstractions marking an active architectural seam or custom exception/marker types.
- **Deterministic Check:** AST concrete classes with `<= 1` method and `< 15` LOC (excluding exceptions, interfaces, and dataclasses/DTOs).

### 12. Comments (`comments`, Dispensables)
- **Signs and Symptoms:** Method bodies filled with explanatory inline comments describing what the code does.
- **Root Cause:** Comments used as "deodorant" to explain convoluted logic instead of simplifying the code.
- **Treatment:** **Extract Method** with self-explanatory names, **Rename Method**, and **Introduce Assertion** for required invariants.
- **When to Ignore:** Comments explaining *why* a non-obvious decision was made, regulatory/business constraints, or genuinely complex algorithms after simplification.
- **Deterministic Check:** Inline comment-to-code ratio `> 0.25` (or `>= 5` inline comments) inside a single method body, excluding docstrings and license headers.
