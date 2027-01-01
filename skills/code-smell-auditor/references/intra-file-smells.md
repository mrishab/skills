# Intra-File Code Smells Reference (Phases 1 to 3)

Covers the 12 [Refactoring.Guru](https://refactoring.guru/refactoring/smells) code smells detectable primarily within individual files or local AST scopes.

> **Section coverage note:** Every smell entry includes **Signs and Symptoms**, **Reasons for the Problem**, **Treatment**, **Payoff**, **Performance**, **When to Ignore**, and **Deterministic Check**. On Refactoring.Guru, only **Long Method** has a dedicated **Performance** section (all other 22 smells are explicitly marked `Not listed on Refactoring.Guru.`), and **When to Ignore** appears on 13 of 23 pages (entries absent upstream are labeled `Skill heuristic`).

## Phase 1: Shrink

### 1. Dead Code (`dead-code`, Dispensables)
- **Source:** [refactoring.guru/smells/dead-code](https://refactoring.guru/smells/dead-code)
- **Signs and Symptoms:** A variable, parameter, field, method, or class is no longer used (usually because it is obsolete) or lies in an unreachable branch.
- **Reasons for the Problem:** Requirements changed or fixes landed without cleaning up the old code; complex conditionals can also leave a branch unreachable due to errors or changed assumptions.
- **Treatment:** Use an IDE or static analyzer to locate dead code, then delete unused code and unneeded files. Use **Inline Class** or **Collapse Hierarchy** for an obsolete class (when its subclass or superclass is still used), and **Remove Parameter** for unused parameters.
- **Payoff:** Reduced code size; simpler support.
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** _(Skill heuristic — omitted on Refactoring.Guru.)_ Dynamic reflection entrypoints, framework lifecycle hooks, or exported public library APIs.
- **Deterministic Check:** Language-native unused analyzers (`knip` for JS/TS, `vulture` for Python, `deadcode` for Go) plus AST unreachable-statement checks.

### 2. Duplicate Code (`duplicate-code`, Dispensables)
- **Source:** [refactoring.guru/smells/duplicate-code](https://refactoring.guru/smells/duplicate-code)
- **Signs and Symptoms:** Two or more code fragments look almost identical.
- **Reasons for the Problem:** Multiple developers unknowingly write similar code in parallel; subtle duplication occurs when fragments look different but perform the same job; or rushing under deadline pressure tempts copy-pasting "almost right" code instead of de-cluttering.
- **Treatment:**
  - Same class (2+ methods): **Extract Method** and call it from each site.
  - Sibling subclasses: **Extract Method** + **Pull Up Field**; **Pull Up Constructor Body** for constructors; **Form Template Method** for similar-but-not-identical logic; **Substitute Algorithm** when different algorithms achieve the same result.
  - Different classes: **Extract Superclass** if unrelated classes share behavior, or **Extract Class** in one class and reuse the new component in the other.
  - Conditionals: **Consolidate Conditional Expression** + **Extract Method** when multiple conditions run the same code; **Consolidate Duplicate Conditional Fragments** when identical code runs in every branch.
- **Payoff:** Simplifies structure and shortens the codebase, making it easier to simplify further and cheaper to support.
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** In very rare cases, merging two identical fragments makes code less intuitive and obvious (or couples unrelated domains).
- **Deterministic Check:** `jscpd` or rolling normalized line/token-window hashing (`>= 6` non-trivial lines and `>= 120` normalized characters, keyed by content-hash fingerprints so waivers survive line shifts).

## Phase 2: Bloaters

### 3. Long Method (`long-method`, Bloaters)
- **Source:** [refactoring.guru/smells/long-method](https://refactoring.guru/smells/long-method)
- **Signs and Symptoms:** A method contains too many lines of code (Refactoring.Guru suggests questioning any method longer than 10 lines; practical CLI default threshold is `> 40` executable lines).
- **Reasons for the Problem:** Like the Hotel California, code is always added to a method and rarely removed. Writing is easier than reading, and creating a new method feels mentally heavier than adding "just two lines", which compounds into spaghetti code.
- **Treatment:** Rule of thumb: whenever code needs a comment, extract it (even a single line) into a descriptively named method. Start with **Extract Method**; if local variables or parameters interfere, apply **Replace Temp with Query**, **Introduce Parameter Object**, or **Preserve Whole Object**; if those are not enough, use **Replace Method with Method Object**. Use **Decompose Conditional** for conditionals and **Extract Method** around loops.
- **Payoff:** Classes with short methods live longest and stay easiest to understand and maintain; long methods also hide unwanted duplicate code.
- **Performance:** Having more methods has a negligible performance impact in almost all cases. Clearer, better-structured code also makes it easier to find real performance bottlenecks and optimizations when needed.
- **When to Ignore:** _(Skill heuristic — omitted on Refactoring.Guru.)_ Generated code or flat declarative dispatch tables.
- **Deterministic Check:** `lizard -L 40` or AST function body non-blank, non-comment, non-docstring line count (`> 40`).

### 4. Large Class (`large-class`, Bloaters)
- **Source:** [refactoring.guru/smells/large-class](https://refactoring.guru/smells/large-class)
- **Signs and Symptoms:** A class accumulates too many fields, methods, or lines of code (CLI default: `> 300` LOC, `> 15` methods, or `> 10` fields).
- **Reasons for the Problem:** Classes start small and bloat as the program grows because adding a feature to an existing class feels less taxing than creating a new class for it.
- **Treatment:** **Extract Class** to spin off cohesive behavior into a separate component; **Extract Subclass** for variant or rarely used behavior; **Extract Interface** to expose client-facing subsets; and **Duplicate Observed Data** to separate domain data/behavior from GUI classes.
- **Payoff:** Spares developers from remembering a huge set of attributes; splitting large classes often avoids code and functionality duplication.
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** _(Skill heuristic — omitted on Refactoring.Guru.)_ Auto-generated schema/protocol classes.
- **Deterministic Check:** AST class LOC, method count, and field count.

### 5. Long Parameter List (`long-parameter-list`, Bloaters)
- **Source:** [refactoring.guru/smells/long-parameter-list](https://refactoring.guru/smells/long-parameter-list)
- **Signs and Symptoms:** A method accepts more than 3 or 4 parameters.
- **Reasons for the Problem:** Merging several algorithms into one method adds control parameters, or moving object construction from a method to its caller reduces coupling at the cost of passing each created object in as a parameter. Long lists become hard to read and contradictory; methods should query their own object or a passed collaborator where possible.
- **Treatment:** Use **Replace Parameter with Method Call** when an argument is just a call result on another accessible object; **Preserve Whole Object** when passing several values taken from the same object; or **Introduce Parameter Object** when parameters come from different sources.
- **Payoff:** More readable, shorter code; refactoring may reveal previously unnoticed duplicate code.
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** Do not remove parameters if doing so would create an unwanted dependency between classes.
- **Deterministic Check:** `lizard -a 4` or AST formal parameter count (`> 4`).

### 6. Data Clumps (`data-clumps`, Bloaters)
- **Source:** [refactoring.guru/smells/data-clumps](https://refactoring.guru/smells/data-clumps)
- **Signs and Symptoms:** Identical groups of variables (for example, database connection parameters or coordinates) appear repeatedly across classes or parameter lists (CLI check: `>= 3` shared parameters).
- **Reasons for the Problem:** Poor program structure or copy-paste programming. Litmus test: delete one value from the group — if the remaining values no longer make sense, the group belongs in its own object.
- **Treatment:** Use **Extract Class** when repeating data forms class fields; **Introduce Parameter Object** when it repeats across method parameters; **Preserve Whole Object** when forwarding fields to other methods; and look for behavior using those fields to move into the new class.
- **Payoff:** Improves understanding and organization by gathering operations with their data in one place; reduces code size.
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** When passing a whole object instead of primitive values would introduce an undesirable dependency between two classes.
- **Deterministic Check:** Frequent co-occurrence mining on normalized parameter names across signatures (`>= 3` shared params in `>= 3` functions).

### 7. Primitive Obsession (`primitive-obsession`, Bloaters)
- **Source:** [refactoring.guru/smells/primitive-obsession](https://refactoring.guru/smells/primitive-obsession)
- **Signs and Symptoms:** Using primitives instead of small objects for simple tasks (currency, ranges, phone numbers), constants for type codes (for example, `USER_ADMIN_ROLE = 1`), or string constants as field keys in data arrays/dicts.
- **Reasons for the Problem:** Adding "just a field" feels faster than defining a small class, so classes grow unwieldy. Primitives also get used to simulate types via scattered magic constants and to simulate object fields via diverse arrays indexed by string keys.
- **Treatment:** Group related primitive fields and their behavior via **Replace Data Value with Object**; pass grouped primitives with **Introduce Parameter Object** or **Preserve Whole Object**; replace encoded type variables with **Replace Type Code with Class**, **Replace Type Code with Subclasses**, or **Replace Type Code with State/Strategy**; and convert field-simulating arrays via **Replace Array with Object**.
- **Payoff:** Greater flexibility from objects instead of primitives; clearer organization with operations co-located instead of scattered constants; easier detection of duplicate code.
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** _(Skill heuristic — omitted on Refactoring.Guru.)_ Simple internal values with no validation rules, units, or formatting behavior.
- **Deterministic Check:** AST scan for `>= 3` primitive fields/params sharing a domain prefix or repeated magic-constant type codes (LLM/manual review in `smell_cli.py`).

## Phase 3: OO Abusers and Dispensables

### 8. Switch Statements (`switch-statements`, Object-Orientation Abusers)
- **Source:** [refactoring.guru/smells/switch-statements](https://refactoring.guru/smells/switch-statements)
- **Signs and Symptoms:** A complex `switch`/`match` statement or long sequence of `if`/`elif`/`else` statements.
- **Reasons for the Problem:** Infrequent use of `switch`/`case` is a hallmark of OO code. Logic for a single switch often gets scattered across the program, so adding a new condition requires hunting down and editing every copy. Rule of thumb: when you see `switch`, think polymorphism.
- **Treatment:** Isolate and place the switch in the right class using **Extract Method** + **Move Method**. For type-code branching, apply **Replace Type Code with Subclasses** or **Replace Type Code with State/Strategy**, then **Replace Conditional with Polymorphism**. If there are few conditions calling the same method with different arguments, use **Replace Parameter with Explicit Methods**; for a `null` branch, use **Introduce Null Object**.
- **Payoff:** Improved code organization.
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** When a `switch` performs simple actions, or inside **Factory Method** / **Abstract Factory** where it selects which class to instantiate.
- **Deterministic Check:** AST `switch`/`match` case count (`>= 4`) or `if/elif` branch depth (`>= 4`).

### 9. Temporary Field (`temporary-field`, Object-Orientation Abusers)
- **Source:** [refactoring.guru/smells/temporary-field](https://refactoring.guru/smells/temporary-field)
- **Signs and Symptoms:** Instance fields receive values only under specific circumstances and stay empty (`null`/`None`) the rest of the time.
- **Reasons for the Problem:** Fields are created as scratch storage for an algorithm requiring many inputs to avoid a long parameter list. Readers expect object fields to hold valid state, making almost-always-empty fields confusing.
- **Treatment:** Move temporary fields and the code operating on them into a separate class via **Extract Class** (equivalently **Replace Method with Method Object**); use **Introduce Null Object** to replace conditional existence checks.
- **Payoff:** Better code clarity and organization.
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** _(Skill heuristic — omitted on Refactoring.Guru.)_ Lazy-initialized caches legitimately populated on first access and valid thereafter.
- **Deterministic Check:** AST field tracking: fields absent from `__init__`/constructor, assigned in only 1 non-init method, or null-checked repeatedly (LLM/manual review in `smell_cli.py`).

### 10. Data Class (`data-class`, Dispensables)
- **Source:** [refactoring.guru/smells/data-class](https://refactoring.guru/smells/data-class)
- **Signs and Symptoms:** A class contains only fields and crude getters/setters — a passive data container used by other classes that cannot operate independently on its own data.
- **Reasons for the Problem:** Starting with a few public fields and getters/setters is normal for a new class, but the power of objects lies in bundling behavior and operations with their data.
- **Treatment:** Hide public fields with **Encapsulate Field** and wrap arrays/collections with **Encapsulate Collection**. Review clients and migrate fitting behavior inward using **Move Method** and **Extract Method**. Once behavior lives on the class, restrict overly broad accessors with **Remove Setting Method** and **Hide Method**.
- **Payoff:** Improves understanding and organization by gathering operations on data in one place; helps spot duplicate client code.
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** _(Skill heuristic — omitted on Refactoring.Guru.)_ Wire-format DTOs, API request/response schemas, ORM entities, or immutable value records intentionally separated from I/O services.
- **Deterministic Check:** AST ratio of trivial getters/setters `>= 80%` of methods with 0 non-trivial behavior methods (LLM/manual review in `smell_cli.py`).

### 11. Lazy Class (`lazy-class`, Dispensables)
- **Source:** [refactoring.guru/smells/lazy-class](https://refactoring.guru/smells/lazy-class)
- **Signs and Symptoms:** A class does too little to justify the time and cost of understanding and maintaining it (CLI default: `<= 1` trivial method and `< 15` LOC).
- **Reasons for the Problem:** A class shrank after refactoring, or was created for future development work that never materialized.
- **Treatment:** Apply **Inline Class** to near-useless components, and **Collapse Hierarchy** for subclasses with few functions.
- **Payoff:** Reduced code size; easier maintenance.
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** When created intentionally to delineate future development — balance clarity against simplicity. _(Skill heuristic: also ignore custom exception or marker types and active architectural seams.)_
- **Deterministic Check:** AST concrete classes with `<= 1` method and `< 15` LOC (excluding exceptions, interfaces, and dataclasses/DTOs).

### 12. Comments (`comments`, Dispensables)
- **Source:** [refactoring.guru/smells/comments](https://refactoring.guru/smells/comments)
- **Signs and Symptoms:** A method is filled with explanatory inline comments.
- **Reasons for the Problem:** Well-intentioned comments act as a "deodorant" masking unintuitive, fishy code. The best comment is a good method or class name — if code needs comments to be understood, restructure it so comments become unnecessary.
- **Treatment:** Split complex expressions with **Extract Variable**; turn commented code sections into methods via **Extract Method** (often naming them after the comment); clarify already-extracted methods with **Rename Method**; and encode required system-state rules with **Introduce Assertion**.
- **Payoff:** Code becomes more intuitive and obvious.
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** Comments explaining *why* something is implemented a particular way, or explaining genuinely complex algorithms after all simplification options have been exhausted.
- **Deterministic Check:** Inline comment-to-code ratio `> 0.25` (or `>= 5` inline comments) inside a single method body, excluding docstrings and license headers.
