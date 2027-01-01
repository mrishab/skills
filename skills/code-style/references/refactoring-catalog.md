# Martin Fowler's Refactoring Catalog (66 Rules)

Canonical reference scraped from `https://refactoring.com/catalog/` (*Refactoring, 2nd Edition*), grouped into 7 chapters for systematic file-by-file application.

## 1. Basic Refactorings (`basic`)

1. **Change Function Declaration** *(Aliases: Add Parameter, Change Signature, Remove Parameter, Rename Function, Rename Method)*: Rename functions to express intent clearly and adjust parameters to minimize coupling.
2. **Combine Functions into Class**: Group functions that repeatedly operate on the same data structure into one cohesive class.
3. **Combine Functions into Transform**: Feed shared source data into one enrichment function that computes all derived fields together.
4. **Extract Function** *(Alias: Extract Method)*: Pull a cohesive block into a named function expressing *what* it does. Inverse: *Inline Function*.
5. **Extract Variable** *(Alias: Introduce Explaining Variable)*: Name a complex sub-expression with a local variable to make logic self-documenting. Inverse: *Inline Variable*.
6. **Inline Function** *(Alias: Inline Method)*: Replace calls to a trivial or unhelpful wrapper with its body. Inverse: *Extract Function*.
7. **Inline Variable** *(Alias: Inline Temp)*: Replace a redundant local variable with its underlying expression. Inverse: *Extract Variable*.
8. **Introduce Parameter Object**: Group data clumps passed together across multiple functions into one structured object.
9. **Rename Variable**: Give variables descriptive names that match their scope and domain meaning.
10. **Split Phase**: Separate a routine doing two distinct jobs (such as parsing then pricing) into sequential stages connected by an intermediate data structure.

## 2. Encapsulation (`encapsulation`)

11. **Encapsulate Collection**: Return a read-only view or defensive copy of a collection and mutate it only through explicit add/remove methods.
12. **Encapsulate Record** *(Alias: Replace Record with Data Class)*: Wrap raw maps/records in a class with explicit accessors to hide internal layout.
13. **Encapsulate Variable** *(Aliases: Encapsulate Field, Self-Encapsulate Field)*: Funnel access to widely shared mutable data through getter/setter functions.
14. **Extract Class**: Split a class carrying multiple responsibilities into two focused classes. Inverse: *Inline Class*.
15. **Hide Delegate**: Expose a delegating method on a server object so callers do not traverse message chains. Inverse: *Remove Middle Man*.
16. **Inline Class**: Merge an under-used class back into its main collaborator. Inverse: *Extract Class*.
17. **Remove Middle Man**: Let callers talk directly to the delegate when a wrapper class becomes mostly pass-throughs. Inverse: *Hide Delegate*.
18. **Replace Primitive with Object** *(Aliases: Replace Data Value with Object, Replace Type Code with Class)*: Promote primitives that carry domain rules (currency, phone, status) into Value Objects.
19. **Replace Temp with Query**: Extract a temporary variable's calculation into a reusable query function.
20. **Substitute Algorithm**: Replace a convoluted function body with a clearer, simpler equivalent algorithm.

## 3. Moving Features (`moving-features`)

21. **Move Field**: Move a field to the class or record that uses it alongside related data.
22. **Move Function** *(Alias: Move Method)*: Relocate a function to the module or class whose data it references most.
23. **Move Statements into Function**: Pull code always executed right before or after a function call inside that function. Inverse: *Move Statements to Callers*.
24. **Move Statements to Callers**: Push varying behavior out of a shared function back to its call sites. Inverse: *Move Statements into Function*.
25. **Remove Dead Code**: Delete unused or unreachable code instead of leaving it commented out.
26. **Replace Inline Code with Function Call**: Replace hand-rolled inline logic with an existing library or helper function.
27. **Replace Loop with Pipeline**: Express collection transformations as composable `filter` / `map` / `reduce` pipelines instead of imperative loops.
28. **Slide Statements** *(Alias: Consolidate Duplicate Conditional Fragments)*: Move related statements next to each other (or out of identical conditional branches) to clarify scope and prep extraction.
29. **Split Loop**: Break a single loop performing two unrelated tasks into two focused loops so each can be extracted or pipelined.

## 4. Organizing Data (`organizing-data`)

30. **Change Reference to Value**: Treat an inner object as an immutable value replaced as a whole. Inverse: *Change Value to Reference*.
31. **Change Value to Reference**: Share one canonical mutable instance via a repository/lookup when updates must propagate. Inverse: *Change Reference to Value*.
32. **Rename Field**: Rename a class or record field (via encapsulation when widely used) to clarify domain intent.
33. **Replace Derived Variable with Query**: Remove mutable fields that can be computed on demand from source data to prevent stale state.
34. **Replace Magic Literal** *(Alias: Replace Magic Number with Symbolic Constant)*: Replace unexplained numeric or string literals with descriptive constants.
35. **Split Variable** *(Aliases: Remove Assignments to Parameters, Split Temp)*: Give each distinct role its own single-assignment variable instead of reusing a temp or mutating a parameter.

## 5. Simplifying Conditional Logic (`simplify-conditional-logic`)

36. **Consolidate Conditional Expression**: Combine separate checks that produce the same result into one expression and extract a named predicate.
37. **Decompose Conditional**: Extract complex condition, `then`, and `else` blocks into clearly named functions.
38. **Introduce Assertion**: Document required assumptions explicitly with runtime assertions.
39. **Introduce Special Case** *(Alias: Introduce Null Object)*: Replace repeated checks for a special value (`null`, `"unknown"`) with a dedicated special-case object.
40. **Replace Conditional with Polymorphism**: Replace type-based `switch`/`if` dispatch with polymorphic methods on subclasses or strategy objects.
41. **Replace Control Flag with Break** *(Alias: Remove Control Flag)*: Replace boolean loop-control flags with `break`, `continue`, or early `return`.
42. **Replace Nested Conditional with Guard Clauses**: Return early for edge/exceptional cases so the primary path stays flat and unindented.

## 6. Refactoring APIs (`refactoring-apis`)

43. **Parameterize Function** *(Alias: Parameterize Method)*: Merge similar functions differing only by literal values into one parameterized function.
44. **Preserve Whole Object**: Pass the whole object instead of unpacking several of its values into separate parameters.
45. **Remove Flag Argument** *(Alias: Replace Parameter with Explicit Methods)*: Replace boolean/enum mode flags with separate, explicitly named functions.
46. **Remove Setting Method**: Remove a setter to communicate that a field is immutable after construction.
47. **Replace Command with Function**: Convert an overly simple command object back into a plain function. Inverse: *Replace Function with Command*.
48. **Replace Constructor with Factory Function** *(Alias: Replace Constructor with Factory Method)*: Wrap construction in a factory function to decouple callers from concrete types and constructor limits.
49. **Replace Error Code with Exception**: Throw exceptions for exceptional failures instead of returning sentinel error codes.
50. **Replace Exception with Precheck** *(Alias: Replace Exception with Test)*: Guard expected conditions up front with an `if` check instead of using exceptions for normal control flow.
51. **Replace Function with Command** *(Alias: Replace Method with Method Object)*: Turn a complex function into its own command class so local state becomes fields and steps decompose cleanly. Inverse: *Replace Command with Function*.
52. **Replace Parameter with Query** *(Alias: Replace Parameter with Method)*: Let the callee derive a value itself instead of requiring callers to pass it. Inverse: *Replace Query with Parameter*.
53. **Replace Query with Parameter**: Pass a value or dependency explicitly to remove hidden/global coupling. Inverse: *Replace Parameter with Query*.
54. **Return Modified Value**: Explicitly return updated values instead of mutating shared outer state silently.
55. **Separate Query from Modifier**: Split any function that both returns a value and causes observable side effects into two distinct functions.

## 7. Dealing with Inheritance (`dealing-with-inheritance`)

56. **Collapse Hierarchy**: Merge a subclass and superclass when they no longer differ enough to justify separate classes.
57. **Extract Superclass**: Move shared fields and methods from similar classes into a common parent class.
58. **Pull Up Constructor Body**: Consolidate shared subclass initialization into a superclass constructor invoked via `super(...)`.
59. **Pull Up Field**: Move identical fields from multiple subclasses into their superclass. Inverse: *Push Down Field*.
60. **Pull Up Method**: Move identical methods from subclasses into their superclass. Inverse: *Push Down Method*.
61. **Push Down Field**: Move a superclass field used by only one or a few subclasses down into them. Inverse: *Pull Up Field*.
62. **Push Down Method**: Move a superclass method relevant only to specific subclasses down into them. Inverse: *Pull Up Method*.
63. **Remove Subclass** *(Alias: Replace Subclass with Fields)*: Replace trivial subclasses differing only in constant data with a field on the superclass. Inverse: *Replace Type Code with Subclasses*.
64. **Replace Subclass with Delegate**: Swap single-axis inheritance for composition when subclasses need runtime flexibility or multiple axes of variation.
65. **Replace Superclass with Delegate** *(Alias: Replace Inheritance with Delegation)*: Replace an ill-fitting parent class with a delegated field when the subclass refuses most of the parent's interface.
66. **Replace Type Code with Subclasses** *(Aliases: Extract Subclass, Replace Type Code with State/Strategy)*: Replace a type-code field with subclasses (direct or indirect) to enable polymorphic behavior. Inverse: *Remove Subclass*.
