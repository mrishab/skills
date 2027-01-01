# Cross-File and Structural Code Smells Reference (Phases 3 to 5)

Covers the 11 Refactoring.Guru code smells that span class hierarchies, object coupling, external libraries, or git change history.

## Hierarchy and Generality Smells (Phase 3)

### 13. Refused Bequest (`refused-bequest`, Object-Orientation Abusers)
- **Signs and Symptoms:** A subclass uses only a fraction of inherited methods/fields, leaves overrides empty, or throws `NotImplementedError` / `UnsupportedOperationException`.
- **Root Cause:** Inheritance used purely for code reuse between conceptually unrelated classes.
- **Treatment:** **Replace Inheritance with Delegation** when the hierarchy is wrong; otherwise strip unused members and use **Extract Superclass** for the truly shared subset.
- **When to Ignore:** Intentional adapter/null-object base classes where no-op defaults are part of the documented contract.
- **Deterministic Check:** AST scan for subclass overrides whose body is empty, `pass`, or raises `NotImplementedError`/`UnsupportedOperationException`.

### 14. Speculative Generality (`speculative-generality`, Dispensables)
- **Signs and Symptoms:** Unused abstract classes, interfaces with only one concrete implementation, unused parameters, or dead extension hooks built "just in case".
- **Root Cause:** Premature abstraction for anticipated future requirements that never arrived.
- **Treatment:** **Collapse Hierarchy**, **Inline Class**, **Inline Method**, **Remove Parameter**, and delete unused fields.
- **When to Ignore:** Do not delete hooks, interfaces, or fields used by unit tests (for example, dependency injection seams for mocking) or public SDK extension points.
- **Deterministic Check:** Repo-wide inheritance/interface graph flagging abstract classes or interfaces (`ABC`, `Protocol`, `ABCMeta`, `@abstractmethod`, or `Abstract*`/`Base*` names) with `<= 1` concrete non-test subclass (recording test subclasses in evidence).

## Couplers (Phase 4)

### 15. Feature Envy (`feature-envy`, Couplers)
- **Signs and Symptoms:** A method accesses the fields or methods of another object more often than its own data.
- **Root Cause:** Data was moved to another class (often a Data Class) without moving the operations that use that data.
- **Treatment:** **Move Method** to the class owning the data, or split with **Extract Method** first so each part moves to its data owner.
- **When to Ignore:** Behavior intentionally separated from data to support dynamic swapping, such as **Strategy** or **Visitor** patterns.
- **Deterministic Check:** AST Access to Foreign Data (`ATFD`): foreign object attribute/method accesses exceed `self`/`this` accesses and total `>= 4`.

### 16. Inappropriate Intimacy (`inappropriate-intimacy`, Couplers)
- **Signs and Symptoms:** One class directly accesses internal/private fields or methods of another class, or two classes have tight bidirectional dependencies.
- **Root Cause:** Weak encapsulation and blurred module boundaries.
- **Treatment:** **Move Method** and **Move Field**, **Extract Class** and **Hide Delegate**, **Change Bidirectional Association to Unidirectional**, or **Replace Delegation with Inheritance** for subclass-superclass intimacy.
- **When to Ignore:** White-box unit tests inspecting internal state when necessary.
- **Deterministic Check:** Direct access to private/protected members (`obj._private`) outside owning class (automated in `smell_cli.py`). Bidirectional import cycles between modules are reviewed manually/by the LLM.

### 17. Message Chains (`message-chains`, Couplers)
- **Signs and Symptoms:** Chained navigation calls such as `a.getB().getC().getD()` or `$a->b()->c()->d()`.
- **Root Cause:** Client code navigates through intermediate object structures, coupling itself to every link in the chain.
- **Treatment:** **Hide Delegate**, or **Extract Method** + **Move Method** to push the operation closer to the target object.
- **When to Ignore:** Fluent builder APIs, query builders, or functional stream pipelines (`items.filter(...).map(...).join(...)`). Also avoid over-hiding delegates if it creates a **Middle Man**.
- **Deterministic Check:** AST call/attribute chain depth `>= 3` (excluding known fluent/stream method names).

### 18. Middle Man (`middle-man`, Couplers)
- **Signs and Symptoms:** Most methods of a class do nothing except delegate directly to another class (`return this.delegate.foo(x)`).
- **Root Cause:** Overzealous removal of **Message Chains** or gradual migration of real work elsewhere.
- **Treatment:** **Remove Middle Man** when delegation dominates and adds no value.
- **When to Ignore:** Intentional **Proxy**, **Decorator**, **Facade**, or anti-corruption layers decoupling subsystems.
- **Deterministic Check:** AST check where `>= 50%` of a class's methods (with `>= 3` methods) are single-statement pass-through calls to one delegate field.

### 19. Alternative Classes with Different Interfaces (`alternative-classes-with-different-interfaces`, Object-Orientation Abusers)
- **Signs and Symptoms:** Two classes perform identical work under different method names or parameter orders.
- **Root Cause:** A developer built a new class unaware that a functionally equivalent class already existed.
- **Treatment:** Align interfaces via **Rename Method**, **Move Method**, **Add Parameter**, **Parameterize Method**, or **Extract Superclass**, then remove the duplicate class.
- **When to Ignore:** Classes living in separate third-party libraries that you cannot merge.
- **Deterministic Check:** Class method-body structural fingerprint comparison flagging distinct class pairs with high token/AST similarity (`>= 0.7`).

### 20. Incomplete Library Class (`incomplete-library-class`, Couplers / Other Smells)
- **Signs and Symptoms:** A third-party library lacks needed helpers, causing scattered utility wrappers around the same external type across the codebase.
- **Root Cause:** Read-only external dependencies cannot be modified directly.
- **Treatment:** **Introduce Foreign Method** for a small number of missing operations, or **Introduce Local Extension** (subclass or wrapper) for larger additions.
- **When to Ignore:** When wrapping the library creates disproportionate maintenance burden across future library upgrades.
- **Deterministic Check:** Scan for `>= 3` standalone helper functions across different modules taking the same imported third-party type as their primary argument.

## Change Preventers (Phase 5: Git-History One-Shot)

### 21. Divergent Change (`divergent-change`, Change Preventers)
- **Signs and Symptoms:** Making different kinds of changes repeatedly forces edits to many unrelated methods inside the same class/file.
- **Root Cause:** One class accumulated multiple unrelated responsibilities (violating Single Responsibility Principle).
- **Treatment:** **Extract Class** to split along axes of change, or **Extract Superclass** / **Extract Subclass** to unify shared behavior.
- **When to Ignore:** High-churn routing registries or generated index files.
- **Deterministic Check:** `git log --name-only` churn over the last 6 months flagging files modified in `>= 15` commits across `>= 3` distinct commit scopes/topics (extracted from conventional-commit scopes or the first non-generic subject word).

### 22. Shotgun Surgery (`shotgun-surgery`, Change Preventers)
- **Signs and Symptoms:** A single logical modification requires small edits across many different files/classes (the inverse of Divergent Change).
- **Root Cause:** One responsibility has been fragmented across too many files.
- **Treatment:** Consolidate related logic with **Move Method** and **Move Field**, then remove nearly empty shells with **Inline Class**.
- **When to Ignore:** Mechanical cross-cutting migrations (for example, formatter upgrades or mass renames).
- **Deterministic Check:** `git log --name-only` co-change matrix flagging file groups (`>= 4` files) that change together in `>= 50%` of commits touching the anchor file (excluding bulk commits >20 files).

### 23. Parallel Inheritance Hierarchies (`parallel-inheritance-hierarchies`, Change Preventers)
- **Signs and Symptoms:** Adding a subclass in one hierarchy consistently requires adding a matching subclass in a second hierarchy.
- **Root Cause:** Two class hierarchies mirror each other in lockstep.
- **Treatment:** Have instances of one hierarchy reference instances of the other, then collapse the secondary hierarchy using **Move Method** and **Move Field**.
- **When to Ignore:** When decoupling them produces a worse architectural mess (for example, clean separation of domain models and platform renderers).
- **Deterministic Check:** Repo inheritance graph flagging pairs of separate base classes whose subclasses share `>= 3` matching name prefixes (e.g., `OrderModel`/`OrderView`, `UserModel`/`UserView`).
