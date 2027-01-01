# Cross-File and Structural Code Smells Reference (Phases 3 to 5)

Covers the 11 [Refactoring.Guru](https://refactoring.guru/refactoring/smells) code smells that span class hierarchies, object coupling, external libraries, or git change history.

> **Section coverage note:** Every smell entry includes **Signs and Symptoms**, **Reasons for the Problem**, **Treatment**, **Payoff**, **Performance**, **When to Ignore**, and **Deterministic Check**. On Refactoring.Guru, none of the 11 smells below have a dedicated **Performance** section (only **Long Method** in [intra-file-smells.md](./intra-file-smells.md) does), and **When to Ignore** entries omitted upstream are labeled `Skill heuristic`.

## Hierarchy and Generality Smells (Phase 3)

### 13. Refused Bequest (`refused-bequest`, Object-Orientation Abusers)
- **Source:** [refactoring.guru/smells/refused-bequest](https://refactoring.guru/smells/refused-bequest)
- **Signs and Symptoms:** A subclass uses only some inherited methods and properties; unneeded members go unused or are overridden to throw exceptions (for example, `NotImplementedError` / `UnsupportedOperationException`).
- **Reasons for the Problem:** Inheritance was introduced solely to reuse superclass code even though the superclass and subclass are conceptually unrelated.
- **Treatment:** If inheritance makes no sense, apply **Replace Inheritance with Delegation**. If inheritance is appropriate, remove unneeded fields and methods from the subclass, extract the truly shared subset from the parent into a new superclass via **Extract Superclass**, and inherit both classes from it.
- **Payoff:** Improves code clarity and organization (no longer wondering why `Dog` inherits from `Chair` just because both have four legs).
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** _(Skill heuristic — omitted on Refactoring.Guru.)_ Intentional adapter/null-object base classes where no-op defaults are part of the documented contract.
- **Deterministic Check:** AST scan for subclass overrides whose body is empty, `pass`, or raises `NotImplementedError`/`UnsupportedOperationException`.

### 14. Speculative Generality (`speculative-generality`, Dispensables)
- **Source:** [refactoring.guru/smells/speculative-generality](https://refactoring.guru/smells/speculative-generality)
- **Signs and Symptoms:** An unused class, method, field, parameter, or interface with `<= 1` concrete implementation.
- **Reasons for the Problem:** Code built "just in case" for anticipated future features that never get implemented, making the codebase harder to understand and support.
- **Treatment:** **Collapse Hierarchy** for unused abstract classes; **Inline Class** for unnecessary delegation; **Inline Method** for unused methods; **Remove Parameter** for unused parameters; and simply delete unused fields.
- **Payoff:** Slimmer code; easier support.
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** Framework functionality unused inside the framework itself when required by framework users, and elements used by unit tests to inspect internal state or run test-only hooks.
- **Deterministic Check:** Repo-wide inheritance/interface graph flagging abstract classes or interfaces (`ABC`, `Protocol`, `ABCMeta`, `@abstractmethod`, or `Abstract*`/`Base*` names) with `<= 1` concrete non-test subclass (recording test subclasses in evidence).

## Couplers (Phase 4)

### 15. Feature Envy (`feature-envy`, Couplers)
- **Source:** [refactoring.guru/smells/feature-envy](https://refactoring.guru/smells/feature-envy)
- **Signs and Symptoms:** A method accesses the data of another object more often than its own data.
- **Reasons for the Problem:** Commonly appears after fields are moved into a data class without moving the operations on that data along with them.
- **Treatment:** Basic rule: keep things that change together in the same place. Use **Move Method** when the whole method belongs elsewhere, or **Extract Method** to move only the envious fragment. When a method calls several other classes, move it to the class owning most of the used data — or split it with **Extract Method** so each piece moves to its data owner.
- **Payoff:** Less code duplication (data handling is centralized); better code organization (methods live next to the data they use).
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** When behavior is purposefully kept separate from data to support dynamic swapping, such as **Strategy**, **Visitor**, and similar patterns.
- **Deterministic Check:** AST Access to Foreign Data (`ATFD`): foreign object attribute/method accesses exceed `self`/`this` accesses and total `>= 4`.

### 16. Inappropriate Intimacy (`inappropriate-intimacy`, Couplers)
- **Source:** [refactoring.guru/smells/inappropriate-intimacy](https://refactoring.guru/smells/inappropriate-intimacy)
- **Signs and Symptoms:** One class uses the internal/private fields and methods of another class, or two classes hold tight bidirectional dependencies.
- **Reasons for the Problem:** Classes know too much about each other; good classes should know as little about each other as possible so they remain easier to maintain and reuse.
- **Treatment:** Use **Move Method** and **Move Field** if the first class does not actually need those parts; **Extract Class** and **Hide Delegate** to formalize relations; **Change Bidirectional Association to Unidirectional** for mutually interdependent classes; or **Replace Delegation with Inheritance** when intimacy occurs between subclass and superclass.
- **Payoff:** Improves code organization; simplifies support and code reuse.
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** _(Skill heuristic — omitted on Refactoring.Guru.)_ White-box unit tests inspecting internal state when necessary.
- **Deterministic Check:** Direct access to private/protected members (`obj._private`) outside owning class (automated in `smell_cli.py`). Bidirectional import cycles between modules are reviewed manually/by the LLM.

### 17. Message Chains (`message-chains`, Couplers)
- **Source:** [refactoring.guru/smells/message-chains](https://refactoring.guru/smells/message-chains)
- **Signs and Symptoms:** A series of chained navigation calls such as `$a->b()->c()->d()` or `a.getB().getC().getD()`.
- **Reasons for the Problem:** A client requests an object, which requests another, and so on — coupling the client to navigation across the class structure so any relationship change forces client modifications.
- **Treatment:** Apply **Hide Delegate** to remove the chain, or consider why the end object is used and push that operation to the start of the chain using **Extract Method** and **Move Method**.
- **Payoff:** Reduces dependencies between classes in the chain; reduces bloated code.
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** Overly aggressive delegate hiding obscures where work actually happens and introduces the **Middle Man** smell. _(Skill heuristic: also ignore fluent builders, query builders, and functional stream pipelines.)_
- **Deterministic Check:** AST call/attribute chain depth `>= 3` (excluding known fluent/stream method names).

### 18. Middle Man (`middle-man`, Couplers)
- **Source:** [refactoring.guru/smells/middle-man](https://refactoring.guru/smells/middle-man)
- **Signs and Symptoms:** A class exists mostly or solely to delegate work directly to another class (`return this.delegate.foo(x)`).
- **Reasons for the Problem:** Overzealous elimination of **Message Chains**, or real work gradually moving elsewhere and leaving behind an empty delegating shell.
- **Treatment:** Apply **Remove Middle Man** when most methods of a class delegate directly to another class.
- **Payoff:** Less bulky code.
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** When a middle man was added intentionally to avoid interclass dependencies, or by design patterns such as **Proxy** or **Decorator** _(skill heuristic: also **Facade** and anti-corruption layers)_.
- **Deterministic Check:** AST check where `>= 50%` of a class's methods (with `>= 3` methods) are single-statement pass-through calls to one delegate field.

### 19. Alternative Classes with Different Interfaces (`alternative-classes-with-different-interfaces`, Object-Orientation Abusers)
- **Source:** [refactoring.guru/smells/alternative-classes-with-different-interfaces](https://refactoring.guru/smells/alternative-classes-with-different-interfaces)
- **Signs and Symptoms:** Two classes perform identical functions but expose different method names.
- **Reasons for the Problem:** The author of one class likely did not know a functionally equivalent class already existed.
- **Treatment:** Align the interfaces to a common denominator: **Rename Method** to unify names; **Move Method**, **Add Parameter**, and **Parameterize Method** to align signatures and implementations; **Extract Superclass** when only part of the functionality overlaps; then delete one of the classes when possible.
- **Payoff:** Eliminates unnecessary duplicate code so the codebase is less bulky; improves readability and understandability (no guessing why two equivalent classes exist).
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** When merging classes is impossible or pointless — for example, classes living in separate third-party libraries that each maintain their own version.
- **Deterministic Check:** Class method-body structural fingerprint comparison flagging distinct class pairs with high token/AST similarity (`>= 0.7`, LLM/manual review in `smell_cli.py`).

### 20. Incomplete Library Class (`incomplete-library-class`, Couplers / Other Smells)
- **Source:** [refactoring.guru/smells/incomplete-library-class](https://refactoring.guru/smells/incomplete-library-class)
- **Signs and Symptoms:** A library no longer meets user needs, yet changing it directly is impossible because it is read-only.
- **Reasons for the Problem:** The library author has not provided the required features or refused to implement them.
- **Treatment:** Use **Introduce Foreign Method** to add a small number of missing methods, or **Introduce Local Extension** for larger additions.
- **Payoff:** Reduces code duplication by continuing to build on the existing library instead of reimplementing one from scratch.
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** When extending the library creates disproportionate maintenance work as future library versions change underneath.
- **Deterministic Check:** Scan for `>= 3` standalone helper functions across different modules taking the same imported third-party type as their primary argument (LLM/manual review in `smell_cli.py`).

## Change Preventers (Phase 5: Git-History One-Shot)

### 21. Divergent Change (`divergent-change`, Change Preventers)
- **Source:** [refactoring.guru/smells/divergent-change](https://refactoring.guru/smells/divergent-change)
- **Signs and Symptoms:** Changing a class repeatedly forces edits to many unrelated methods (for example, adding a new product type requires editing finding, displaying, and ordering methods).
- **Reasons for the Problem:** Poor program structure or copy-paste programming (multiple unrelated responsibilities accumulated in one class).
- **Treatment:** Split the class's behavior via **Extract Class**; if different classes share the same behavior, unify them with **Extract Superclass** or **Extract Subclass**.
- **Payoff:** Improves code organization; reduces code duplication; simplifies support.
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** _(Skill heuristic — omitted on Refactoring.Guru.)_ High-churn routing registries or generated index files.
- **Deterministic Check:** `git log --name-only` churn over the last 6 months flagging files modified in `>= 15` commits across `>= 3` distinct commit scopes/topics (extracted from conventional-commit scopes or the first non-generic subject word).

### 22. Shotgun Surgery (`shotgun-surgery`, Change Preventers)
- **Source:** [refactoring.guru/smells/shotgun-surgery](https://refactoring.guru/smells/shotgun-surgery)
- **Signs and Symptoms:** Making a single modification requires many small changes across many different classes (the inverse of **Divergent Change**).
- **Reasons for the Problem:** One responsibility was split across too many classes (often after overzealous splitting for **Divergent Change**).
- **Treatment:** Consolidate related behavior into one existing (or newly created) class with **Move Method** and **Move Field**, then remove nearly empty leftover classes with **Inline Class**.
- **Payoff:** Better organization; less code duplication; easier maintenance.
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** _(Skill heuristic — omitted on Refactoring.Guru.)_ Mechanical cross-cutting migrations (for example, formatter upgrades or mass renames).
- **Deterministic Check:** `git log --name-only` co-change matrix flagging file groups (`>= 4` files) that change together in `>= 50%` of commits touching the anchor file (excluding bulk commits `> 20` files).

### 23. Parallel Inheritance Hierarchies (`parallel-inheritance-hierarchies`, Change Preventers)
- **Source:** [refactoring.guru/smells/parallel-inheritance-hierarchies](https://refactoring.guru/smells/parallel-inheritance-hierarchies)
- **Signs and Symptoms:** Whenever you create a subclass in one hierarchy, you must also create a matching subclass in another hierarchy.
- **Reasons for the Problem:** Acceptable while both hierarchies stay small, but increasingly hard to change as more classes are added.
- **Treatment:** Deduplicate in two steps: first make instances of one hierarchy reference instances of the other, then collapse the referred hierarchy using **Move Method** and **Move Field**.
- **Payoff:** Reduces code duplication; can improve code organization.
- **Performance:** Not listed on Refactoring.Guru.
- **When to Ignore:** Sometimes parallel hierarchies avoid an even bigger architectural mess — if deduplicating produces uglier code, revert the attempt and keep the separation.
- **Deterministic Check:** Repo inheritance graph flagging pairs of separate base classes whose subclasses share `>= 3` matching name prefixes (for example, `OrderModel`/`OrderView`, `UserModel`/`UserView`; LLM/manual review in `smell_cli.py`).
