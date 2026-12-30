# FIR: the fort intermediate representation

This document specifies FIR, the representation that stands between the checker and the LLVM IR
text of `toolchain.md` 6. D19.8 is the decision that owns it. Where this document and
`decisions.md` disagree, `decisions.md` wins (D1.2).

Status: implemented. Written 2026-09-28 as a design (T-209); T-213 to T-255 implemented it, and
since T-255 (2026-09-30) the translator writes every function of a build. Section 16 gives the
migration, which T-255 ended, and section 17 gives the open questions and their rulings.

**Static analysis contract (D19.8).** Sections 3 and 11 describe the target of migration.
The compiler checks verified FIR in `--check`, checked and `--release` modes before mode changes.
The build-mode pass replaces proved `bounds`, `span` and `null` checks with `goto`.
It keeps unknown cases (D10.6). D10.9 remains in force until a separate change after migration
and regression testing. The translator zeroes locals at `live` and emptied places at
`move`/`del` (section 12.2, D10.1), and uses `llvm.memmove` for aggregate stores (section 12.1,
D6.3, D19.3). No other part of the FIR core changes.

## 1. Why FIR exists

FIR has two jobs.

**One derivation of each fact.** The compiler has two passes that read a function body: the
checker and the emitter. Each pass derives the facts it needs from the syntax tree. When two
passes derive one fact, the two answers can differ, and no test compares them. The project has met
this four times:

- **The parameter types of a runtime entry.** The declaration in `std/rt.ft` gives them, and each
  call site that the emitter writes gives them again. In T-072, a call passed `i32` where the
  callee takes `i64`, and `opt` accepted it.
- **Whether an expression is an lvalue.** The checker derives it (D6.7), and `is_place_expr` in
  the emitter derived it again until T-193 removed the second rule: the checker now writes
  `ANN_LVALUE`, and the emitter reads it.
- **Whether a body can fall off its end.** `check_terminates` derives it (D8.4), and the emitter's
  `terminated` flag derives it again. The emitter writes `unreachable` because `check_terminates`
  says that the body terminates, so a disagreement is a defect of the compiler that no pass
  reports: the program runs an `unreachable` of LLVM IR.
- **Which deferred statements run at an exit.** The emitter's scope stack derives it (D7.8), and
  the frames and joins of a linear ownership analysis on the tree would derive it again. Such an
  analysis can call a path clean that the emitted code leaks on.

**A fixed core that new language features lower into.** A feature then touches two places: the
checker, which says what the feature means, and one lowering rule, which says what the feature is
made of. The translation to LLVM and every analysis read only the core, so they do not change for
a new feature. Section 15 measures this against the features that D15 defers.

FIR follows the shape of Rust's MIR: a control-flow graph of basic blocks for each function, whose
statements read and write places, whose operands say whether they copy or move, and whose runtime
checks are explicit terminators. Its name is FIR, the fort IR.

FIR is not these things:
- It is not an optimizer. LLVM optimizes (D19.4). FIR is not in SSA form and has no `phi`.
- It is not a serialized format. It lives in memory for one analysis (D20.5). The textual form of
  section 13 exists for tests, for `--fir`, and for a reader.
- It does not replace the checker. Type errors, name resolution and constant folding stay in the
  checker (`notes/compiler.md` 4).

## 2. Terms

Each term has one meaning in this document.

- **Lowering**: the pass that makes the FIR function of one fort function from its checked tree.
- **Verifier**: the pass that tests the rules of section 10 on one FIR function.
- **Pass**: a function that reads one FIR function and either reports about it or rewrites it.
  The verifier, the build-mode pass and each flow analysis are passes.
- **Translator**: the pass that writes the LLVM IR text of one FIR function.
- **Direct path**: the emitter of today, which writes LLVM text from the tree. It exists until the
  migration ends (section 16).
- **Function**: one FIR function.
- **Local**: one storage location of a function: the return place, a parameter, a named local of
  the source, or a temporary that the lowering made.
- **Block**: a list of statements that ends in exactly one terminator.
- **Terminator**: the last operation of a block. It names the blocks that control goes to next.
- **Place**: a local or a global, followed by zero or more projections. A place designates
  storage.
- **Operand**: what an rvalue reads: `copy` of a place, `move` of a place, or a constant.
- **Rvalue**: the right side of an assignment: an operand, an operation on operands, or an
  aggregate.
- **Check**: the terminator `check` of section 8, and nothing else. Every runtime check of D10.6,
  D11.1 and D11.3 is one. The overwrite check of D17.11 is one too, but the ownership pass proves
  it at compile time and no build keeps it (section 11). The checker is the pass that resolves
  names and types. The verifier tests rules.
- **Failure block**: an LLVM block that the translator writes for a `check` or for a `fail`
  (item 14). FIR has no block kind for it.
- **Owning type**: an `own` reference (`T* own`, `void* own`, `T@ own`, `string own`; D17.1) or an
  owning aggregate (D17.7). A value of an owning type is an owning value.
- **Writer**: a `call`, an `alloc`, a `regrow`, a `move` operand, or a `del`. A writer can change
  memory that a place designates.
- **Abort block**: a block whose terminator is `fail`, `trap` or `unreachable`. Control never
  leaves an abort block.
- **Exit**: a `return` terminator. An abort block is not an exit.

## 3. The pipeline

Process the unit in module order (D9.10, D9.11) and each module in source order.

1. The checker has checked the whole closure (`toolchain.md` 2, step 3), including front-end unused
   level-0 `mut` and constant index/span checks (D5.1, D6.8, D6.9).
2. Lower each checked body of the unit to FIR (section 9). Read validated summaries for imports
   without bodies (D9.11).
3. Verify each function (section 10). A violation is an internal error. The compiler calls
   `panic` with the rule, function and block (D13.3).
4. Solve the call graph for the unit. Use stable summaries for ownership, borrow, null and
   bounds checks (sections 11 and 14). Check program return for an executable (D17.20).
   Report errors and mark proved checks before any mode rewrite. With those proofs and
   the selected mode, validate the runtime entries for retained checks and failures
   (section 9.8). Stop here for `--check`.
5. The build-mode pass rewrites the function for the selected mode and replaces proved `overwrite`
   checks and `proved_safe` `bounds`, `span`, and `null` checks with `goto` (section 11). The
   verifier runs again.
6. The translator writes its LLVM text into the module (section 12).

The module-level parts of the module stay where `toolchain.md` 6 puts them: the header, the named
types, the globals, the private data, the declarations and the attribute groups. The translator
writes them. The FIR module holds the list of functions and the list of module-level declarations
with their folded values, so the translator reads FIR and the symbol table and never the tree.

FIR belongs to the analysis that made it. The compiler frees it with the analysis, before
`check_free` (`notes/compiler.md` 5), because its types and symbols point into the checker (D20.5).

## 4. Principles

Each principle states a rule and its reason.

1. **Fort types, not LLVM types.** Every local, place and operand carries a `types.node*` from
   the checker's table. The translator maps a fort type to an LLVM type by `toolchain.md` 6
   item 2. The reason: an analysis needs `own` and `mut`, which LLVM does not have (item 18).
2. **Memory is places.** Every read and write of storage names a place: a local or a global with
   projections for a field, an element or a dereference (section 5.5). A new kind of aggregate
   adds one projection, not new statements. The reason: an analysis of ownership or of definite
   assignment is a dataflow over places, with no pattern match over loads and stores.
3. **An operand says whether it copies or moves.** `move place` reads an owning value and empties
   the place (D17.6). `copy place` reads and leaves the place as it is. The reason: the ownership
   rules of D17 become rules about `move`, and an analysis follows them without a model of the
   source.
4. **A place is read when D6.3 reads it.** A place operand is read when its statement runs. The
   lowering holds the value in a temporary when a writer or later argument setup would otherwise
   precede that read (section 9.4). This preserves the order of reads, moves, and checks.
5. **The core is small, and features lower into it.** FIR has the rvalues of section 6, the
   statements of section 7 and the terminators of section 8, and nothing else. A construct of the
   language that is not in the core lowers into it (section 9). The reason: the translator and
   the analyses stop growing when the language grows.
6. **Runtime checks are terminators.** Every runtime check is a `check` that names its kind and
   branches to the block that continues (section 8). Its condition is an ordinary `bool` operand
   that earlier statements compute. The reason: an analysis sees the checks as edges, and a pass
   can remove or prove one without touching the translator.
7. **The build mode is a pass.** The lowering emits every check. The build-mode pass of section
   11 removes the ones the mode drops and rewrites the operations the mode changes. The flow
   analyses run before it. The reason: an analysis gives one answer in every mode, and the
   translator never reads the mode.
8. **Not SSA.** A local is storage that many statements may write. The translator gives a local
   an `alloca` (D19.4), or a register when the local is written once (12.1), and LLVM builds the
   SSA form. The reason: the lowering needs no `phi` and no dominance, and `&&`, `||` and `?:`
   are ordinary control flow over a temporary.
9. **No lowering rule depends on the target.** FIR depends on the target only through the source
   that `$if` selects and the values that `$cfg` gives (D21). The checker resolved both, so two
   targets can give two FIRs for one file, as they give two programs. An analysis gives one answer
   for one selected source.
10. **Statement order is evaluation order.** The lowering emits statements in the order that
    D6.3 gives, and no pass reorders them.
11. **Exits are edges.** `break`, `continue` and `return` are terminators. The deferred
    statements that an exit runs are statements on the path to its target (D7.8, section 9.5).
12. **Every statement has a location and a statement index.** Every statement and terminator
    carries the `diag.loc` of the source construct that produced it, and the index of the source
    statement whose lowering produced it (section 9.7). A statement that an expansion of a
    deferred statement produced also carries the location of the exit that expanded it. The
    reason: the translator groups the statements of one source statement without the tree.
13. **Order is creation order.** Every number in FIR (local, block) is assigned in creation order
    (D19.5). No FIR order comes from a hash table.

## 5. The data model

### 5.1 The module

A FIR module holds:
- the functions, in the order that D9.10 and source order give;
- the module-level constants and globals, each with its symbol, its fort type and its folded
  value from the checker (D7.10);
- the entry module's `main` symbol, from which the translator writes the compiler-emitted
  `main` (item 22);
- the `extern fn` symbols that the calls name, in first-use order (item 8): the functions in
  module order, and the statements of each in block order. The translator writes the `declare`
  lines from this list (12.5).

### 5.2 The function

A function holds its symbol, its fort function type, its locals (5.3) and its blocks (5.4).

### 5.3 Locals

A local has a number, a fort type, a kind, a location, and, for a parameter or a named local,
its symbol. The numbers stand in this order:

- `_0` is the return place. Its type is the result type of the function. A `void` or `noreturn`
  function has `_0` of type `void`, and nothing reads or writes it.
- `_1` to `_n` are the `n` parameters, in declaration order.
- Then the named locals of the body, in declaration order. The lowering numbers them in a
  pre-scan, the walk of `collect_locals`, which follows the selected branch of each `$if`. That
  is the order of their `alloca`s (item 10, D19.4).
- Then the temporaries of the lowering, each numbered when the lowering makes it.

A named local carries its name for the textual form and for diagnostics; the number is its
identity. A local of an aggregate type is a place. Nothing holds an aggregate as a value (D19.3).

### 5.4 Blocks

A block has a number from 0 in creation order, its statements and one terminator. `bb0` is the
entry block, and no terminator names it. A block whose only operation is `fail` is where the
translator writes a failure block (12.4). A `fail(panic, ...)` may also follow statements in an
ordinary block (item 19).

### 5.5 Places and projections

A place is a base followed by zero or more projections:

| base | spelling | meaning |
|---|---|---|
| local | `_n` | the storage of local `n` |
| global | `global m.NAME` | the storage of a module-level constant or global (D7.10) |

| projection | spelling | applies to | meaning |
|---|---|---|---|
| deref | `(*p)` | a place of pointer type | the storage the pointer designates (D6.10) |
| field | `p.k` | a place of struct, span or `string` type | field `k`, by declaration index |
| index | `p[_i]` | a place of fixed-array, span or `string` type | element `_i`; `_i` is a local |

For a span `E@` or a `string`, field 0 is the pointer, of type `E*` or `char*`, and field 1 is the
length, of type `u64`. `mut` and `own` of the span carry over to field 0, so that an `aggregate`
builds an owning span from an owning pointer. A `copy` of field 0 reads the `.ptr` of the source,
which is a view (D17.3). The copy lends, and no `cast` makes it own again, because a cast never adds
`own` (D3.14, rule V6). The `.ptr` and `.len` of the source are these fields (D6.10). An index is a
local of type `u64` and never an expression: the lowering copies an index expression into a
temporary first, so that a place holds no computation and an analysis can compare two places by
their parts. The comparison has three answers, not two:
- two places are **equal** when they have the same base and the same projections, index locals
  included, no statement assigns an index local between the two uses, and neither place contains
  a `deref` or an index on a span or a `string`. A place that reads memory to find its storage is
  never equal to another use of it: the pointer it reads can change between the two uses;
- two places are **disjoint** when they have different local bases, or the same base and a field
  projection with different field numbers at the same position, and neither place contains a
  `deref` or an index on a span or a `string`;
- in every other case two places **may overlap**. `a[_i]` and `a[_j]` may overlap, because `_i`
  and `_j` can hold one value. A place that contains a `deref`, or an index on a span or a
  `string`, may overlap every place whose storage an address reaches (section 14).

A place designates fixed storage when its base is a local, no projection is a `deref`, and no
`index` projection applies to a span or a `string`. An index on a span or a `string` reads the
pointer field first, as a `deref` does. Every other place is reached through memory that a writer
can change (principle 4). The type of a place
follows from its base and its projections. The address of a place is the rvalue `addr` (section
6). A place that names a global constant is read-only (D7.10).

### 5.6 Operands and constants

| operand | spelling | meaning |
|---|---|---|
| copy | `copy p` | the value at `p`; `p` keeps it |
| move | `move p` | the value at `p`; it empties `p`, which then holds its zero value (D17.6) |
| constant | `const c` | a constant (below) |

`move` is legal on a place of an owning type. `copy` is legal on any place. An assignment into a
place of an owning type takes a `move` operand, the constant `null T` or `zero T`, or an rvalue
that produces an owning value (D17.5, rule V6). A `string` or `bytes` constant is a view of
private data and owns nothing, so it fills no owning place (D17.3, D17.9). A `copy` of an owning
place lends it (D17.4).

| constant | spelling | type |
|---|---|---|
| integer | `i32 -1`, `u8 255`, `u64 0x10` | the fort integer type, `char` or an enum |
| boolean | `true`, `false` | `bool` |
| float | `f64 0x3FF8000000000000` | the bit pattern of its `double` (D19.5) |
| null | `null T` | the pointer type `T` |
| zero | `zero T` | the zero value of any type `T` (`{}`, D6.5) |
| string | `"..."` | `string`; the translator makes the `@.str.N` and the header (item 5) |
| bytes | `bytes "..."` | `char*`: the address of a private NUL-terminated copy (item 5) |
| enum table | `enum_table m.E` | `std.rt.enum_member*`: the member table of the enum (item 21) |
| function | `fn m.f` | the function type of a fort function |

## 6. Rvalues

`T` is a fort type. `a`, `b` and `n` are operands. `p` is a place.

- `a`: the operand itself; the type of `a` (item 3).
- `add(a, b)`, `sub`, `mul`: wrapping integer arithmetic; the type of `a` (item 15).
- `add_overflows(a, b)`, `sub_overflows`, `mul_overflows`: whether the operation overflows the
  type of `a`; `bool` (item 15).
- `div(a, b)`, `rem`: division and remainder, signed or unsigned by the type; the type of `a`
  (item 15).
- `and(a, b)`, `or`, `xor`, `not(a)`: bitwise operations; `not` of a `bool` is `!`; the type of
  `a` (item 15).
- `shl(a, n)`, `shr`: shifts; `shr` is arithmetic for a signed type; the type of `a` (item 15).
- `fadd(a, b)`, `fsub`, `fmul`, `fdiv`, `fneg(a)`: IEEE float arithmetic with no
  fast-math flag; the type of `a` (item 15).
- `eq(a, b)`, `ne`, `lt`, `le`, `gt`, `ge`: comparison, signed, unsigned or float by the type;
  `bool` (item 15).
- `cast<T>(a)`: the conversion of D3.14, or the FIR-only row from `u64` to a pointer or a `void*`;
  `T` (item 12).
- `addr(p)`: the address of `p`, which is `&lv`; a pointer to the type of `p` (item 3).
  `addr mut(p)` gives a `mut` pointer, as the checker typed the `&`.
- `slice(p, lo, hi)`: the span `p[lo..hi]` of a fixed array, a span or a `string` at `p`, a view
  of the elements (D6.9, D17.3); the span type of `p`, or `string` (item 16). `slice mut(p, lo,
  hi)` of a fixed array gives a `mut` span. `mut` appears only on a slice of a fixed-array
  place. A slice of a span place or a `string` place keeps the `mut` of that place, and a
  `string` place gives a `string`.
- `slice_ptr(a, lo, hi)`: the span `a[lo..hi]` of the pointer `a`, with no check of the bounds
  (D6.9). The `check` of the kind `null` of `a` stands before it (section 8).
- `alloc<T>(n)`: `std.rt.alloc` of `n` elements of `T`, where `n` has type `u64`; `T mut* own`
  (item 17). `T` is neither `void` nor a span (D10.2).
- `regrow<T>(s, n)`: new storage of `n` elements of `T` that takes the elements of the span `s`
  (D12.2); `T mut* own`. `s` is a `move` operand of the type `T mut@ own`, and `n` has the type
  `i64` or `u64`. `T` is a type that `alloc` takes.
- `aggregate T(a, ...)`: a struct literal with every field in declaration order, an array
  literal with every element, or a span or `string` header with its pointer and its length; `T`
  (item 3). `aggregate zeroed T(a, ...)` is a designated struct literal, whose omitted fields are
  `const zero`: the translator zeroes the whole destination, padding included, after it reads
  the operands, as the direct path did until T-255 deleted it (D6.5, T-253 review round 2).
- `call C(a, ...)`: a call, where `C` is `fn m.f`, `extern name`, or an operand of function
  type; the result type of `C` (items 7, 8).

Rules:
- The two operands of an arithmetic, bitwise or comparison rvalue have one type after `mut` and
  `own` are removed. The count of a shift has the type of `a`.
- `cast<T>(a)` covers every conversion of D3.14, including the ones that print nothing and the
  casts between aggregate types. It covers one row more, which D3.14 refuses in fort source: a
  `u64` to a pointer or a `void*`, which hand-written FIR text uses to forge a pointer on purpose
  and which V4 admits. No fort source produces it, because the checker refuses each cast from an
  integer to a pointer (D3.14). The translator chooses the instruction from the two types
  (item 12).
- A `cast` carries `own` or drops it, and never adds it (D3.14). `T` marks a level `own` only
  where the type of `a` marks that level `own` too. When `T` owns, `a` is a `move`, which carries
  the owner (D17.5): a `copy` of an owning place lends it (D17.4), and a constant owns nothing,
  as a literal gives a view (D17.3). Rule V6 tests this.
- `alloc` gives a pointer. For `new(T, n)` into a span, the lowering builds the header with
  `aggregate` (section 9.4). `std.rt.alloc` takes a file, a line and a column after the count;
  the translator adds them from the location of the statement.
- `regrow` gives a pointer, as `alloc` does, and the lowering builds the span with `aggregate`
  (section 9.4). The statement makes the five tests of D12.2 in their order, and it runs no
  `check`: the entry `std.rt.regrow` makes each test (D19.6). A count of the type `i64` is a signed
  count, whose sign the entry tests. A count of the type `u64` is never negative. The statement
  then moves the first `s.len` elements byte for byte into the new storage, stores the zero value
  into each owner slot of each old element, releases the old storage, and leaves the zero value in
  the place of `s`, as a `move` does. Its result is the new storage. The new span has `n`
  elements, so the `aggregate` takes the count as its length.
- The lowering writes `const zero` for a field that a designated literal leaves out (D6.5).
- `call`: an operand of aggregate type is a place, and the translator makes the caller's copy of
  item 7. A `noreturn` callee has the result type `void`, and the block ends in `trap` right after
  the call (rule V8).
- An rvalue of aggregate type can stand only on the right of an assignment whose left side is a
  place of that type. These are the rvalues of aggregate type: `aggregate`, `slice`, `slice_ptr`,
  a `call` with an aggregate result, a `cast` to an aggregate type, `copy` or `move` of an
  aggregate place, `const zero` of an aggregate type, and a string constant.
- The translator reads every operand of an rvalue before it writes the destination, in operand
  order, and each `move` empties its place at that point. An `aggregate` whose member reads the
  place it writes therefore sees the old value: `s = pair{s.b, s.a}` swaps (open question 5).
- A store of a `copy` or a `move` of an aggregate place reads the whole source before it changes
  the destination (D6.3). The two places can overlap in part, because two `cast`s of one pointer
  can name them (D3.14). The destination then holds the bytes that the source held before the
  store. The interpreter and the translator give this result (section 12.1).
- A store of an rvalue of aggregate type writes each byte of its destination, padding included.
  One rvalue is the exception: `aggregate T(a, ...)` with no `zeroed` writes its members and leaves
  each padding byte of the destination as it was.
- A `move` operand and a `del(move p)` empty the place `p` (section 7). The emptying leaves 0 in
  each byte of `p`, and the padding bytes of an owning aggregate are among them (D10.1, D17.6).
  The emptying is no assignment for the owner rules (D17.6): it is no store of D17.11, and the
  place needs no `mut` binding for it.
- Each byte of the storage of a global and of a module-level constant holds 0, padding included,
  before its folded value goes in (D7.10, D10.1). The folded value writes no padding byte, so each
  padding byte holds 0 when the run starts.
- With the zero bytes of D10.1 (section 7), each byte of the storage of a local, of a global, of a
  module-level constant and of an allocation holds 0, the byte that a store, an emptying or C
  wrote last, or the byte that `regrow` copied from an old element (D12.2). So a load of a
  padding byte through a view has one result.

## 7. Statements

- `p = rvalue` writes the rvalue into `p` (items 3, 10).
- `del(move p)` frees the allocation that the owning value at `p` holds and empties `p` (D17.9,
  item 17).
- `live(_n)` says that the scope of the named local `n` begins here.
- `dead(_n)` says that the scope of the named local `n` ends here. An analysis reports an owning
  local that still holds a value.

Rules:
- `del` takes a `move` operand and nothing else. `del(e)` of an rvalue lowers to a temporary and
  `del(move _t)` (section 9.4). The translator frees and zeroes as item 17 says.
- `live` and `dead` mark the scope of a named local. For a local that no `&` names they do not
  allocate: such a local has storage for the whole function (D19.4). In the end state, a local
  that an `&` names is in frame storage (D10.1, D10.9): each `live` of it starts new storage, and
  its `dead` makes that storage dead. An `&` names a local when an `addr` or a `slice` of a fixed
  array has a place whose base is the local. Each `live` also gives each byte of the storage of
  its local the value 0, padding included (D10.1): the translator writes the zero value at the
  `live` (12.2), and the interpreter clears the bytes. In the end state the same holds in frame
  storage. Rule V14 checks the life of a named local at a read or an address (section 10).
  Each byte of the storage of a parameter holds 0 when its run starts, before the argument goes in.
  Each byte of a temporary holds 0 before the first store of the statement that makes it.
  No statement can read that 0 through a pointer to live storage, so no instruction writes it.
  A pointer that the program kept to a parameter or local of a returned call points at dead
  storage (D10.9).
  Until frame storage of D10.9 is in the compiler, a read through such a pointer can reach the
  storage of a parameter, of a temporary or of an aggregate `_0` before its first store, and it gets
  the bytes that the storage held before. The argument is a whole store, which writes each byte of
  the parameter (section 6). Rule V13 lets no statement read a temporary before an assignment of the
  whole temporary, and rule V4 lets that assignment leave no padding byte as it was. Rule V4 holds
  the same for the whole of `_0`.
  The translator stores the zero value into `%result`, the storage of a scalar
  `_0`, in the entry block (12.1), and the interpreter gives each byte of `_0` the value 0 when
  the call starts. Thus a `return` on a path with no assignment of `_0` gives the zero value of
  a scalar result type in the two. The storage of an aggregate `_0` is the destination of the
  caller (item 7), which an argument of the call can point to: `s = f(&s)` lets `f` read `s`
  before the store of its result. Thus the translator writes no zero bytes into that storage,
  also not for the read through a kept pointer to dead storage that the text above names.
  Rule V15 requires a whole assignment of an aggregate `_0` on each path to a `return`.
  The lowering writes `dead` for each local at each exit of its scope, after the deferred
  statements of that scope (section 9.5).
- The lowering puts each store of D17.11, a write into a place of an `own` reference type that
  an lvalue of the source names, right after a `check(overwrite: p)` before the build-mode pass
  (D17.11, section 9.3). The ownership pass proves each store that needs a proof, with a check or
  with none (section 11).
- Every statement and terminator carries its location and its statement index (principle 12).
  A statement that a pass makes takes the index of the statement it replaces.
- A statement or a terminator **reads** a place when it loads the storage of that place. It
  reads the place of each `copy` and `move` operand and the place of a `del`. It reads the index
  local of each `index` projection of every place that it names. The destination of an
  assignment, the place of `addr` and the place of a `slice` of a fixed array are no reads of
  their value: the item reads the pointer that each `deref` of such a place loads, and the span
  or `string` header before each index on a span or a `string`. A `slice` of a span or a
  `string` reads its place, and `check(overwrite: p)` reads `p` to test it (section 8); section 14
  counts that test as no use of `p`. Before that test, the check reads what the address of `p`
  loads: the pointer of each `deref` and the header before each index on a span or a `string`.
  Those reads are uses. A `return` reads `_0` unless `_0` is `void`. The reads come
  in evaluation order, each index local before its place, and the pointers of a destination come
  after the right side, where the translator computes that address (12.5). A `move` and a `del`
  empty the place after the read (section 6). Rules V12 to V15 test these reads.

## 8. Terminators

- `goto bb` goes to `bb` (item 10).
- `switch(a) -> [c1: bb1, ..., otherwise: bb]` goes to the block of the constant that equals
  `a`, and else to `bb`. `a` is a `bool`, an integer, a `char` or an enum (item 10).
- `return` returns the value at `_0` (D7.11, items 7, 10).
- `check(f, kind, args) -> bb` continues at `bb` when the `bool` `f` is false, and else aborts
  with the runtime entry of `kind`: `f` is true on failure (D19.6, item 14). The kind `user` is
  the exception: its operand is the argument of the source `assert`, and it is true on success
  (D12.2).
- `check(overwrite: p) -> bb` says that the owning value at `p` is null, and it continues at `bb`
  (D17.11, item 18). It is a compile-time check: the FIR ownership pass proves it or reports the
  error of D17.11, and the build-mode pass replaces it by `goto` in every mode (section 11). It has
  no runtime entry. It names the place, because its condition is the null test of the place itself.
- `fail(kind, args)` aborts with the runtime entry of `kind` (items 14, 19).
- `trap` is the trap of D8.5 (item 20).
- `unreachable` ends a body that the checker proved cannot fall off its end (D8.4, item 10).

The table gives the runtime entry, reported operands and mode rule for each kind
(D10.6, D11.1). Static proof can also remove a check as specified below.

| kind | entry | operands reported | removed by |
|---|---|---|---|
| `overflow` | `fail_overflow` | none | release |
| `shift` | `fail_shift` | the count as `i64`, the type name as `bytes` | release, which masks it |
| `div_zero` | `fail_div_zero` | none | nothing |
| `div_overflow` | `fail_div_overflow` | none | nothing |
| `bounds` | `fail_bounds` | the index as `i64`, the length as `u64` | nothing |
| `span` | `fail_span` | `lo` and `hi` as `i64`, the length as `u64` | nothing |
| `null` | `fail_null` | the operation as `bool`: true for a call | nothing |
| `alloc_count` | `fail_alloc_count` | the count as `i64` | nothing |
| `overwrite` | none | none | every mode, after the FIR ownership pass proves it |
| `enum` | `fail_enum` | the value as `i64`, the enum name as `bytes` | nothing |
| `user` | `assert_fail` | the source text of the argument as `bytes` | nothing |
| `panic` | `panic` | the message, a place of type `string` | nothing |

Every runtime entry of the table also takes a file, a line and a column, which the translator
adds from the location of the terminator (D11.4). The lowering computes the condition of a
`check` with ordinary rvalues: `ge` against the length for `bounds`, `add_overflows` for
`overflow`, `eq` against zero for `div_zero`.

A `check` of the kind `null` stands before each evaluation of a place that goes through a pointer,
and before each call through a function value (D10.5, D10.6). An `addr` and a `slice` of such a
place take it too, also when they read no storage. A `slice_ptr` takes it on its pointer, for an
empty range too, because its span names the storage behind the pointer (D10.6). Its condition is
`eq` of the pointer against `null`. The entry `fail_null` writes `null dereference` for a place and
`null call` for a call (D11.4). An `index` on a span or a `string` takes no `check` of this kind: a
header whose pointer is `null` is the zero value, whose length is 0, so its `bounds` check fails. A
`del` of `null` takes none, because it has no effect (D17.9). A `del` of a place that goes through
a pointer takes the check of that pointer, as each evaluation of such a place does.

The lowering emits one form for the test and its check. The last statement of the block is
`_f = eq(copy p, const null T)`, where `_f` is a temporary and `p` is the place of the pointer or
of the function value, of type `T`. The terminator of the block is
`check(copy _f, null, const false) -> bb` for a pointer and `check(copy _f, null, const true) -> bb`
for a function value. Both stand at one location: the `*` or the `->` of a dereference, the `[` of
a span of a pointer, and the `(` of a call. Rule V17 checks this form (section 10). The interpreter
uses it to detect `use after move`. The lowering first stores a constant pointer or function value
in a temporary. Thus `p` is always a place.

Each `check` terminator carries a `proved_safe` flag (default false). The FIR ownership pass sets
`proved_safe` on `null` checks proved `NonNull` (D10.5), and the FIR bounds pass sets `proved_safe`
on `bounds` and `span` checks proved safe (D6.8, D6.9). The build-mode pass elides every check
marked `proved_safe` to `goto` in both build modes (section 11, D19.8). No command-line option
removes an unproved `bounds`, `span` or `null` check (D10.6).

A `switch` on an enum without a `default` clause names as `otherwise` a block that holds only
`fail(enum, ...)` (D7.7). `fail(panic, ...)` is the lowering of the builtin `panic`. Every other
`fail` stands alone in a block that a `switch` names.

## 9. Lowering

The lowering reads the checked tree of one function and the checker's annotations. It runs inside
the window of `notes/compiler.md` 5. It emits statements in evaluation order (D6.3) and numbers
locals and blocks as section 5 says.

### 9.1 What the lowering reads

From the checker:
- `node.ty`: the fort type of every expression.
- `node.sym`: the symbol of every name: a local, global, function, extern, field or enum member.
- `ANN_CONST` and `check_node_value`: a folded constant becomes a `const` operand.
- The `is_noreturn` mark of a callee's fort function type (D8.5).
- `ANN_MOVE`: the implicit move of `return x` (D17.5), and a call of the builtin `move`.
- `ANN_LVALUE`: whether an expression designates a place (D6.7). T-193 added it.
- `FLAG_SELECT_THEN`: the selected branch of a statement `$if` (D21.2).

From the parser: the kind of each node, its children, its `op` and its `name`; `FLAG_DEFAULT`,
`FLAG_DESIGNATED` and `FLAG_VARIADIC`; and the source text of the argument of `assert`.

The lowering reads no other fact. A fact that it needs and that neither the parser nor the
checker records becomes a new annotation, not a second derivation.

### 9.2 The entry block

1. For each named local of `own` reference type, write `_n = const zero T`.
   Each `live` starts a separate instance. A prior instance must pass O-end (section 11.1).
2. The body, lowered as a scope of kind `fn` (section 9.5).

A parameter needs no statement. The translator stores each scalar parameter into its `alloca`
(item 10) and gives an aggregate parameter the caller's copy as its storage (item 7).

### 9.3 Statements

- **A block**: a scope of kind `block` (9.5). After a terminator, each later statement starts a
  new block that nothing names (item 10).
- **`T x = e;`**: `live(_x)`, then `e` into `_x`. For an `own` reference type: `e` into a
  temporary `_t`, `check(overwrite: _x) -> bb` at the declared name, and `_x = move _t` in `bb`
  (item 18).
- **`lv = e;`**: the place `p` of `lv` first, with its index temporaries and their checks
  (D6.3). When `e` contains a writer and `p` does not designate fixed storage (5.5), the lowering
  holds `_a = addr mut(p)` before `e` and writes `(*_a)` in place of `p`; the ownership pass
  checks the saved target, even when `e` changes the path to `p` (section 11.1).
  Then `e` into `p`. For an
  `own` reference type: `e` into a temporary, `check(overwrite: p)`, then `p = move _t`. The check
  and the store stand at the `=` (D17.11). The store of a scalar `e` stands at the `=` too, as
  section 13 stores `*p = 7`. An aggregate `e` writes into `p` at its own node.
- **`lv op= e;`**: the place `p` as above, then `_old = copy p`, then the operand `a` of `e`,
  then `p = op(copy _old, a)` with the checks of `op` before it (9.4). The old value is read
  before `e` (D6.3).
- **`lv++;` and `lv--;`**: as `lv += 1` and `lv -= 1`.
- **A call statement**: `_t = call ...` into a temporary that nothing reads; a `void` result needs
  no place.
- **`if`**: the condition into an operand, `switch(a) -> [true: then, otherwise: else]`, the
  two arms, and `goto done` from each arm that does not end in a terminator. Without `else`,
  `otherwise` is `done`.
- **`while`**: the blocks head, body and done; `goto head`; the condition in head; the body as a
  scope of kind `loop` whose `break` goes to done and whose `continue` goes to head.
- **`do ... while`**: the blocks body, test and done; `break` goes to done, `continue` to test.
- **`for`**: init in the current block; the blocks head, body, step and done; an empty condition
  is `goto body`; `continue` goes to step. A scope of kind `block` holds the whole `for`, so the
  local that init declares lives once for the loop and its `dead` stands in done (9.5).
- **A range `for`**: the collection into a place before the loop (D7.5, D17.10).
  An owning fixed array stays in its place. Another fixed array goes into a value copy.
  A span or string header goes into a temporary with its outermost `own` removed.
  That header copy holds the pointer and length once, and lends the collection storage.
  The checker refuses operations that invalidate that storage inside the body (D17.10).
  A counter `_i: u64 = const u64 0`; the
  blocks head, body, step and done; `_c = lt(copy _i, len)` and `switch(copy _c)` in head, where
  `len` is the constant length of an array or `copy c.1` of a span or `string`; `live(_x)` and
  `_x = copy c[_i]` in body; the body as a scope of kind `loop`; `_i = add(copy _i, const u64 1)`
  in step. The counter never passes the length, so its `add` needs no check. `live(_x)` stands
  inside the scope of kind `loop` of the body, so each exit of the body ends `x` (9.5).
- **`switch`**: the operand into an operand; for an enum `switch` without a `default` clause,
  first a block holding `fail(enum, _v, const bytes "<name>")`, where `_v = cast<i64>(a)`
  stands before the `switch`; then one block for each clause in clause order, then done;
  `switch(a) -> [labels: blocks, otherwise: default, the fail block, or done]`. The fail block
  takes the smallest number, so the translator writes it before the failure blocks of the
  clauses (item 14). Each clause is a scope of kind `case` whose `break` goes to done.
- **`break` and `continue`**: the unwind of 9.5, then `goto` the target.
- **`return`**: section 9.6.
- **`defer s`**: no statement. The lowering records `s` in the innermost scope (9.5).
- **A statement `$if`**: the selected branch as a scope of kind `block`, and nothing for a
  branch that the checker did not select (D21.2).
- **An error node**: the lowering never meets one. The compiler emits no module for a file with
  a syntax error (D14.2).

A construct makes its blocks when control reaches it, in the order that this section names them:
after the condition of an `if`, the init of a `for`, the collection and the counter of a range
`for` and the operand of a `switch`, and before the condition of a `while` and the body of a
`do`; so the blocks that a condition or a body makes take later numbers. The statements and the
terminators that an `if`, a loop or a `switch` makes for itself stand at its keyword with its
index (9.7), `break` and `continue` stand at their keyword with their own index, and in a range
`for` `live(_x)` stands at the name and `_x = copy c[_i]` at the collection.

### 9.4 Expressions

The lowering of an expression gives an operand, a place, or writes into a place. A scalar expression
gives an operand: a `const` for a folded constant, `copy p` for a place, and a temporary
`_t = rvalue` for an operation. An aggregate expression writes into the place that waits for it. A
place expression gives a place. The rules below write a nested rvalue, such as `not(and(...))`, as
shorthand for one temporary for each inner rvalue, and a bare `"..."` as shorthand for
`const bytes "..."`. An owning value in a temporary enters an owning place, parameter, field,
element or cast as `move _t` (D17.5). Every temporary that holds a `copy` of an owning place takes
the lent type of that place (D17.4, rule V6). The lent type is the type of the place with `own`
removed at the top level. It also drops `own` at each level that the place stores inline: the
elements of a fixed array, at every rank. `own` behind a pointer or a span stays, because the copy
lends the reference and not what the reference owns. So `u8 mut* own[2]` gives `u8 mut*[2]`, and
`u8 mut* own* own` gives `u8 mut* own*`. A struct type has no form without the `own` of its
fields. So the checker lends no struct that owns by value, and no fixed array of such structs
(D17.4). It refuses a copy of either and asks for `move`, so no temporary holds such a copy. The
one exception to the lent type is the temporary of `return` in 9.6 step 1, which takes the type
of `_0`.

**The materialization rule** (principle 4). The lowering lowers the operands of one rvalue or call
left to right. When an operand is `copy p` or `move p` and a later operand of the same rvalue or
call contains a writer, the lowering writes `_t = copy p` or `_t = move p` at that point and passes
`copy _t` or `move _t` instead. For `_t = copy p`, `_t` takes the lent type of `p` as above,
for a parameter and for an operand of an rvalue alike. The same holds for the callee operand of
an indirect call. A place of fixed storage whose base is a temporary is never held, because the
lowering takes the address of no temporary's own storage (5.5, D6.3). Example:
`G + bump()` lowers to `_1 = copy global G`, `_2 = call fn m.bump()`, `_3 = add(copy _1, copy _2)`,
so `G` is read before `bump` runs.

If a later call argument emits setup before the call, hold the pending callee operand and
earlier arguments before that setup. Hold copies and moves in source order. A constant
assignment to a fixed temporary does not require an earlier operand to be held.

A literal finishes each pending move before it evaluates the next member (D6.3).
A later member can check the moved place or read its zero value during evaluation.
For example, `pair{move(n->xs), n->xs[0]}` checks the length after the move.
For a designated literal, evaluate the members in source order before arranging the
result operands in field order. A move from a fixed temporary already has its value.

An indirect call finishes pending argument moves before checking the saved callee.
This includes a move in the final argument. In `f(move(n->next))` the source is
empty when the callee check runs, even if the call fails (D6.3, D17.6).

A check can lose its fact before the item that uses its place (V17, section 10).
For example, string equality calls the runtime. After lowering a function,
`fir_verify.null_sites_of` finds the uses with missing null facts. The walk assumes
a check at each such use. `repair_null_checks` inserts checks before the affected
items, starting with the last item to keep earlier item positions valid.
The checks for one item follow the order of its uses. Each dereference projection
retains the flag local of its own check for the location of a repeated check.
The flag has no effect on place identity.

An index on a span or string needs a fact about the header and the index.
Hold the element or its destination address before a call can end this fact.
This includes an implicit call for string equality. A new null check cannot
restore a bounds fact.

A move that can invalidate a later check now runs in an earlier statement.
A call, an allocation and a `regrow` end facts after their operands. The lowering
holds the destination address before a right side with a writer. Thus a fact at
the start of an item holds at each use that needs the fact in that item.

- **A folded constant**: `const`.
- **A name**: the place `_n` or `global m.NAME`; a function name is `const fn m.f`.
- **`a.f`, `p->f`, `s.len`, `s.ptr`**: the projections `.k` and `(*p).k`. The checker folds
  `.len` of a fixed array.
- **`*p`**: `_f = eq(copy _p, const null T)` and `check(copy _f, null, const false) -> bb`, then
  the place `(*_p)` in `bb`, where `_p` holds the value of `p` (section 8, D10.6). `_p` is the
  place of `p` when `p` designates storage, and a temporary when `p` is an operation or a folded
  constant. The check stands at the `*`, and the check of `p->f` at the `->`. Each dereference of a
  place takes its own check, so `**pp` takes two. The check stands where D6.3 evaluates the
  place: for the target of an assignment before the right side, and for `a` of `a[i]` before `i`. A
  compound assignment evaluates its place once and takes one check (D6.3).
- **`&lv`**: `addr(p)`.
- **`a[i]`**: `_i = cast<u64>(i)`, where the cast sign-extends a signed index, so that a negative
  index fails the one unsigned compare (D6.8); `_f = ge(copy _i, len)`; `check(copy _f, bounds,
  cast<i64>(copy _i), len) -> bb`; then the place `a[_i]` in `bb` (item 16). D6.3 evaluates `a`
  to its address before `i`. When `i` contains a writer and the place `p` of `a` reads memory to
  find its storage (5.5), `_a = addr(p)` holds that address first (D6.3). It is `addr mut(p)`
  when that storage is mutable. The place is then `(*_a)[_i]`. The header of a span or a `string`
  and the element are read after `i`, where they are used, with or without a deref (D6.3).
- **`a[lo..hi]`** on an array, a span or a `string`: `_lo = cast<u64>(lo)` and `_hi =
  cast<u64>(hi)` as for an index, with `0` and the length for an absent bound; `_f = or(gt(copy
  _lo, copy _hi), gt(copy _hi, len))`; `check(copy _f, span, cast<i64>(copy _lo), cast<i64>(copy
  _hi), len)`; then `slice(a, copy _lo, copy _hi)` into the destination (item 16). When a bound
  contains a writer, the place of `a` is held as for an index (D6.3). On a pointer: the value of
  `a` goes into a temporary `_a`, the bounds follow, then `_f = eq(copy _a, const null T)` and
  `check(copy _f, null, const false) -> bb` at the `[`, then `slice_ptr(copy _a, lo, hi)` in `bb`,
  with no check of the bounds (D6.9, D10.6). A stored span or `string` header is read after
  the explicit bounds. An absent upper bound uses the length from that read (D6.3).
- **`-x`**: `sub(const 0, x)` with the overflow check for an integer; `fneg(x)` for a float.
  `!x` and `~x`: `not`.
- **`x + y`, `x - y`, `x * y`** on integers: `_f = add_overflows(a, b)`, `check(copy _f,
  overflow) -> bb`, then `_t = add(a, b)` in `bb`. `+%`, `-%` and `*%` are `add`, `sub` and `mul`
  with no check (D11.1). On floats: `fadd`, `fsub`, `fmul`.
- **`x / y`, `x % y`** on integers: `_z = eq(b, const 0)`, `check(copy _z, div_zero) -> bb1`; for
  a signed type, `_o = and(eq(b, const -1), eq(a, const MIN))`, `check(copy _o, div_overflow)
  -> bb2`; then `div(a, b)` or `rem(a, b)` (D6.13). On floats: `fdiv`; `%` is an error on a float
  (D6.12).
- **`x & y`, `x | y`, `x ^ y`**: `and`, `or`, `xor`.
- **`x << n`, `x >> n`**: `_n = cast<i64>(n)` by its signedness, `_u = cast<u64>(copy _n)`,
  `_f = ge(copy _u, const u64 W)`, `check(copy _f, shift, copy _n, "<type>")`, then
  `shl(a, cast<T>(copy _n))` or `shr` (item 15).
- **Comparison**: `eq` to `ge`. A `string` equality is `call fn std.rt.str_eq(copy a.0, copy
  a.1, copy b.0, copy b.1)`, and `!=` is `not` of it. A string constant operand goes into a
  temporary `_t = const "..."` first, since `str_eq` reads the fields of a place (D19.3).
- **`&&` and `||`**: a temporary `_t: bool`; `_t = a`; `switch(copy _t) -> [true: rhs,
  otherwise: done]` for `&&` and the reverse for `||`; `_t = b` in rhs; `goto done`.
- **`c ? a : b`**: the condition; `switch`; each arm into the destination, a temporary for a
  scalar; `goto done` from each arm.
- **`cast(e, T)`**: `cast<T>(a)`, where `a` is the operand of `e`: `move p` when `e` is
  `move(lv)`, `move _t` when `e` is an owning rvalue in a temporary, and `copy p` or a constant
  otherwise. A cast between aggregate types goes into the destination. A cast of a place to a
  type that does not own lends the place (D3.14, D17.4, D17.12). A cast never adds `own`
  (D3.14), so a cast to a type that owns takes a `move` operand. The checker lets such a cast
  take only `move(lv)` or an owning rvalue. A constant of an owning type, the `const zero T` of
  `T{}`, goes into a temporary first: `_t = const zero T`, then `cast<T>(move _t)`.
- **`sizeof(T)`**: a folded constant.
- **`new(T)`**: `alloc<T>(const u64 1)`.
- **`new(T, n)`**: `_n = cast<i64>(n)` by its signedness; for a signed count `_f = lt(copy _n,
  const i64 0)` and `check(copy _f, alloc_count, copy _n)`; then `_u = cast<u64>(copy _n)`,
  `_p = alloc<T>(copy _u)` and `dst = aggregate T mut@ own(move _p, copy _u)`.
- **`regrow(s, n)`** (D12.2): first the span, as `_s = move p` for `move(lv)` or as the temporary
  of an owning rvalue. Then the count, so that a count that reads `lv` reads the emptied place:
  `_c = cast<i64>(n)` for a count of a signed type, and `_c = cast<u64>(n)` for a count of an
  unsigned type. Then `_p = regrow<T>(move _s, copy _c)`, `_u = cast<u64>(copy _c)` for a signed
  count, and `dst = aggregate T mut@ own(move _p, copy _u)`. The lowering adds no `check`. Each
  statement carries the location of the name `regrow`, which a runtime error reports (D11.4).
- **A call**: the callee first when it is a value (D6.3), then each argument left to right into an
  operand under the materialization rule, then `call`. A callee that is a value takes `_f =
  eq(copy c, const null T)` and `check(copy _f, null, const true) -> bb` at the `(`, after the
  arguments and right before the `call` (section 8, D10.5). So each argument runs before the error
  `null call`. A module constant that holds a function is `global m.NAME`, a value, and takes the
  check. A callee that the lowering holds in a temporary is tested there. An owning value in a
  temporary enters an `own` parameter as `move _t`; an owning place enters a parameter that does
  not own as `copy p` (D17.4, D17.5). An argument of an aggregate type is always a place: a string
  constant or a literal goes into a temporary first (D19.3, rule V7). A `noreturn` callee ends the
  block with `trap` after the call. The lowerer records source argument locations for proof
  diagnostics.
- **`move(lv)`**: the operand `move p`.
- **`del(e)`**: `del(move p)` for a place (`ANN_LVALUE`); for an rvalue, `_t = e` then
  `del(move _t)`. When the lowering of `e` already put the owning value in a temporary, that
  temporary is `_t`. The `del` stands at the name `del`, as section 13 shows.
- **`del(s, d)`** (D17.9): the place `p` of `s` with its index checks first, then `_t = move p`;
  for an rvalue, the temporary `_t` of `del(e)`. Then the counter `_i: u64 = const u64 0`, `goto
  head`; in head `_c = lt(copy _i, copy _t.1)` and `switch(copy _c) -> [true: body, otherwise:
  done]`; in body `_r = call fn d(move _t[_i])`, `_i = add(copy _i, const u64 1)` and `goto
  head`; in done `del(move _t)`. The counter never passes the length, so neither the index nor the
  `add` needs a check. The call stands at `d`, and each other statement and terminator at the name
  `del`. This loop implements a drain. Check the drop and the final release as one drain,
  distinct from a source `del(s)` with one operand (D17.9). Use the release-only facts
  of the unit (`src/fort/fir/release.ft`) and validated imported bits (section 11).
- **The print family**: `fd` into an operand once, then one `call fn std.rt.print_*` for each
  argument, left to right, with the conversions of item 19: an enum as `cast<i32>(a)` and
  `_t = aggregate enum_member@(const enum_table m.E, const u64 n)` of its `n` members; a
  `string` as one place (D6.9). `println` ends with `print_char` of `const char 10`. A `string`
  place gives `copy p`, and a folded string constant goes into a temporary first, `_t = const
  "..."`, as each argument of an aggregate type does (rule V7). The translator passes each
  aggregate argument as the address of the caller-made copy (toolchain.md 6 item 7).
- **`assert(c)`**: the operand of `c`, then `check(a, user, "<text>") -> bb`.
- **`panic(m)`**: the place of `m`, as the print family takes a `string`, then `fail(panic, m)`
  (D6.9, D12.2). The `check` of `assert` and the `fail` of `panic` stand at the name of the
  builtin, which the runtime reports (D11.4).
- **`T{...}`, `T[N]{...}` and `{...}`**: `const zero T` for `{}`, else `aggregate T(...)` with
  each member as an operand, in declaration or index order, and `const zero` for a field a
  designated literal leaves out (D6.5). A designated literal is `aggregate zeroed T(...)`. So is
  a literal of a type with padding whose destination is the whole storage of a temporary or of
  `_0`, because each byte of that storage holds 0 before the literal goes in (D10.1, rule V4). A
  member that is an operation goes into a temporary first. A member for a field or element of
  an owning type enters the aggregate as `move`: `move _t` for a temporary that holds an owning
  value, `move p` for a final member written `move(lv)`. An earlier move uses a temporary
  before the next member runs. A string constant member stands as `const "..."`, and an empty literal `{}` or `T{}` as `const
  zero T` (D6.5). Any other member of an aggregate type is a place (D19.3). Every other member
  enters as `copy` or as a constant. A member that goes into a new temporary of a type with
  padding, such as a call or a `?:`, is built in a temporary that
  `_t = const zero T` zeroes first; so is the operand of a cast between aggregate types. The
  direct path built such a value in its destination and left the padding of the destination
  as it was. That padding is zero in a designated literal (D6.5), and in the field that a
  designated literal passes as the `sret` pointer of a call. So the translator leaves zero
  padding wherever the direct path did. A literal and a cast write every byte of their
  temporary, so they take no zero first. The argument of a call takes none: a literal writes
  every byte of it, and the translator makes the storage of every other argument (12.3).

### 9.5 Scopes and deferred statements

The lowering keeps a stack of scopes. A scope has a kind (`fn`, `loop`, `case` or `block`), the
named locals declared in it, and the deferred statements that the walk met in it, in text order.

- A block pushes a scope when it starts and pops the scope when it ends.
- `defer s` appends `s` to the innermost scope. It emits nothing (D7.8).
- `live(_x)` appends `x` to the named locals of the innermost scope. So an exit ends no local
  that is declared after it (D7.9), and the `dead` markers of one scope follow the order of the
  declarations.
- When control falls off the end of a block, the lowering lowers the deferred statements of that
  block's own scope, the last one first, then a `dead` for each local of the scope.
- An exit walks the stack from the innermost scope outward. For each scope, it lowers the deferred
  statements of that scope, the last one first, then a `dead` for each of its locals. It stops
  after the scope that the exit leaves: `return` after the `fn` scope, `continue` after the
  innermost `loop` scope, and `break` after the innermost `loop` or `case` scope. It then writes
  its terminator.
- While it lowers a deferred statement, the lowering raises a floor to the current depth. An exit
  inside the deferred statement never walks below the floor. The checker refuses `return` there,
  and a `break` or `continue` with no target inside the deferred statement (D7.8). So an exit that
  reaches the floor is an internal error.
- A deferred statement that ends its block (a call of a `noreturn` function) stops the expansion.

Each expansion is a new lowering of the deferred statement. Its statements carry the location of
the deferred statement and the location of the exit that expanded it (principle 12). A fall-off
stands at the last character of its block: the closing brace, or the last token of a clause. The
`dead` markers of a fall-off stand there, and the statements of its expansion carry that location
as the location of their exit. The scope around a `for` falls off at the closing brace of the
body. When an expansion holds an expansion of its own, the inner statements carry the location
of the inner exit.

### 9.6 Return and the end of a body

`return e`:

1. `e` into `_0`, except for an aggregate result when a deferred statement is open at this
   `return`: then `e` into a temporary `_t` of the type of `_0`, because `_0` of an aggregate
   type is the caller's storage (item 7) and the deferred code must not change the result
   (D7.8). A scalar `_0` is private to the function. For `ANN_MOVE`, the operand is `move _x`
   (D17.5), so the deferred code sees the zero value (D7.8).
2. The unwind of 9.5.
3. `_0 = move _t` when `_0` owns, and `_0 = copy _t` when it does not, at the `return`.
4. `return`.

At the end of the body, when the last block has no terminator, the fall-off rule of 9.5 first
lowers the deferred statements and the `dead` markers of the `fn` scope. Then a `void` function
ends with `return`, a `noreturn` function ends with `trap` (D8.5, item 20), and any other
function ends with `unreachable`, which rule V9 tests.

### 9.7 The statement index

The index of principle 12 comes from one counter for each function. The counter starts at 1.
It advances when the walk meets a node of one of these kinds of `src/fort/ast.ft`, and it gives
that node the new value: `k_var_decl`, `k_assign`, `k_incdec`, `k_call_stmt`, `k_if`, `k_while`,
`k_do_while`, `k_for`, `k_range_for`, `k_switch`, `k_defer`, `k_return`, `k_break` and
`k_continue`. `k_block` and `k_compile_if` only group other statements and advance nothing. The
tree decides, not the grammar: each `else if` is a `k_if` node of its own and takes its own
index, and the init and the step of a `for` are nodes of their own and take their own indices.
The walk meets the step of a `for` after the body, where the step block stands, so the step takes
its index after the statements of the body. A nested statement advances the counter when the walk
meets it, so an `if` takes an index and each statement of its arms takes a later one.
An expansion of a deferred statement lowers the
deferred statement again and advances the counter at each expansion, once for each statement
node inside it, so `defer { a(); b(); }` takes two new indices at each exit, and its inner
statements take none at the `defer` itself, which has its own index as a `k_defer` node. A
statement that a pass makes takes the index of the statement it replaces.

Two kinds of statement have no source statement of their own:
- A `dead` marker takes the index of the exit that produced it. At a fall-off, it takes the index
  of the innermost enclosing node that has one: the `if`, the loop or the `switch` whose block
  ends, or, for a bare block and a `$if` branch, the statement around them. In the block of a
  deferred statement, that is the exit that expands it. A bare block directly in the body has no
  such node, and its `dead` markers take index 0.
- Index 0 marks what the lowering emits outside the walk of the body: the zeroing of the entry
  block (9.2), and the `dead` markers and the terminator at the fall-off of the body (9.6).

### 9.8 What the lowering cannot lower

When a function holds a construct that the lowering does not support, the lowering stops for
that function and reports "not supported". The report names the kind of the tree node and the
location of the node: the token where the parser starts it, which is the operator of a binary,
unary or field node and the `(` of a call. `--fir` prints the report as the comment
`// not supported: <kind> at <line>:<col>` in place of the function. During the migration, the
direct path then wrote that function (section 16). Since the migration ended (16.6), a build
reports a compile error at that location and writes no module (exit 1, `toolchain.md` 1). The
error names the function and the kind: ``cannot lower `<f>` to FIR: the lowering does not
support the node `<kind>` ``. When the construct is a print or a string equality whose `std.rt`
function the closure lacks or declares with another signature, the error names that function
instead. A function that the closure lacks gives ``the runtime `std.rt` has no entry `<name>`,
which `<f>` needs``. A function with another signature gives ``the runtime `std.rt` has no entry
`<name>` with the parameters that `<f>` needs``. A print function or `str_eq` has another
signature in each of these cases:
- its parameters differ from those of `toolchain.md` 5.1 in count or in type;
- a pointer parameter has a `mut` or `own` mark that `toolchain.md` 5.1 does not give it;
- it is `noreturn`;
- it is `str_eq`, and its result is not `bool`.

The result of a print function that returns does not count.

After the static passes, determine which checks the build-mode pass will keep (section 11).
Require a matching runtime entry for each such check and each `fail`, including in `--check`.
A `check(overwrite: p)` has no entry. A check that proof or mode selection removes needs
none. Compare each required declaration in the closure with the parameters of section 8,
including the location. Report a missing or mismatched entry at the function name with
``the runtime `std.rt` has no entry `<name>` with the parameters that `<f>` needs``.
These errors can occur with a test stub of `std.rt` or an old `--std-dir`. The compiler
checks the print functions, `str_eq` and the required failure entries. It assumes the
other `std.rt` functions that the translator calls, such as `alloc`, `free`, `regrow`,
`regrow_move`, `args_init`, `args` and `shutdown`.

## 10. The verifier

The verifier runs on every function after the lowering and after every rewriting pass. It stops
at the first violation with `panic`. The panic names the rule, the function, the block and the
statement index.

- **V1**: every block ends in exactly one terminator, and no statement follows it (D19.5).
- **V2**: every block that a terminator names is a block of the function other than `bb0`
  (item 10).
- **V3**: every place is well formed: a `deref` projection applies to a pointer type, a `field`
  projection to a struct, span or `string` with that field, an `index` projection to a fixed
  array, a span or a `string`, and the index of an `index` projection is a local of type `u64`
  (5.5). No statement writes a place that names a global constant and reaches no memory through
  an address: the place of an assignment, of a `del` or of a `move` operand (5.5, D7.10, D5.9,
  D17.6).
  No statement writes `_0` of type `void` (5.3).
- **V4**: the two sides of an assignment agree in type, where two fort types agree when they are
  equal after `mut` and `own` are removed (D5.4, D17.4), except that a `cast` to an aggregate
  type agrees with its destination by the rule of D3.14; the operands of each rvalue have the
  types section 6 requires; the operand of `switch` and of `check` has the type section 8
  requires. No two arms of one `switch` have one value, because an LLVM `switch` takes each case
  value once (12.4). A `check` of the kind `overwrite` has the place form `check(overwrite: p)`
  and not the operand form (section 8). `addr` takes a place whose type is not `void`, which has
  no storage (5.3). `alloc` takes a type that is neither `void` nor a span (D10.2). `regrow<T>`
  takes such a type too, a first operand of the type `T mut@ own`, and a count of the type `i64`
  or `u64` (D12.2). An `aggregate` with no `zeroed` whose type has padding does not go into the
  whole storage of a temporary or of `_0`. That rvalue leaves each padding byte as it was
  (section 6). No instruction writes the zero bytes of a temporary (section 7), so the first
  store into a temporary must write each padding byte (D10.1). The storage of `_0` of an
  aggregate type is the destination of the caller in the translation and new storage in the
  interpreter, so the two would differ. The rule reads the one statement and no path: it also
  refuses the form after a store that wrote the whole storage. The lowering never writes that
  sequence.
- **V5**: `move` applies only to a place of an owning type (5.6); `del` takes a `move` operand
  whose type is an `own` reference (D17.9).
- **V6**: an assignment into a place of an owning type takes a `move` operand, `null T`, `zero T`,
  an `alloc` or a `regrow` (D17.5, D12.2). The first operand of a `regrow` is a `move`: the
  `regrow` releases the storage of its span, so no place keeps it. An assignment into a place of an
  owning type also takes an `aggregate`, `cast` or `call` rvalue whose type owns. An
  argument for a parameter of an owning type takes a `move` operand, `null T` or `zero T`. So does a
  member of an `aggregate` for a field or element of an owning type. A `string` or `bytes` constant
  is a view and fills none of these (D17.3, D17.9). A `copy` of an owning place never flows into a
  place, a parameter, a field or an element of an owning type (D17.4). No `copy` and no `move`
  adds `own` at any level. The position that the operand fills is a place, a parameter, a field
  or an element. Its type marks a level `own` only where the type of the operand marks that level
  `own` too (D3.14, D17.4). This holds whether the position owns or not. A `copy` lends and a
  `move` carries what its place owns. So `copy _4` of a `u8 mut**` fills no `u8 mut* own*`. A
  constant is no place, and its kind decides where it stands. A `cast` never adds `own`
  (D3.14), whatever place it fills. Its target marks a level `own` only where the type of its
  operand marks that level `own` too. A target that owns takes a `move` operand, which carries
  the owner (D17.5). A `copy` of an owning place lends it, field 0 of a span or a `string`
  included (5.5), and a constant owns nothing, so a `cast` of either to a type that owns adds
  `own`. An owning value lands only where something owns it (D17.8). These positions own: a
  place, a parameter, a field or an element of an owning type. The operand of a `cast` to an
  owning type owns too, and so does a `del`. An rvalue that produces an owning value fills no
  place that does not own. A `move` operand stands in no other position. Examples are an operand
  of `eq`, an argument for a parameter that does not own, and an operand of a terminator.
- **V7**: every `call` has the argument count of its callee's fort type, or at least that count
  for a variadic extern, and every argument agrees with its parameter as V4 defines agreement
  (items 7, 8). Verify the count and types of reported operands of each `check` and `fail`
  against section 8, excluding location parameters. This first verification requires no
  runtime declaration for these operations. Section 9.8 checks the required declarations
  after proof. After the rewrite, verify each remaining check and failure against its
  checked declaration. No `check(overwrite: p)` remains.
- **V8**: a `call` of a `noreturn` function is the last statement of its block, and the block
  ends in `trap` (D8.5).
- **V9**: no path from `bb0` reaches a block that ends in `unreachable` (D8.4). On a `switch`
  whose operand is a constant, the path takes only the edge that the constant selects.
- **V10**: `live(_n)` and `dead(_n)` name a named local.
- **V11**: the continuation block of a `check` has exactly one predecessor, the `check`.
- **V12**: no statement or terminator reads a temporary after a `move` of it with no assignment
  of it in between, on any path. An item reads a temporary when it reads a place whose base is
  that temporary (section 7). A `move` or a `del` of a place that designates fixed storage and
  whose base is the temporary is a move of it. An assignment of it writes the whole temporary.
- **V13**: each path from `bb0` to a read of a temporary includes an earlier assignment of the
  whole temporary. A read of a temporary in an `alloca` (12.1) could otherwise load bytes that
  no store wrote. LLVM's verifier does not report that read.
- **V14**: each path from `bb0` to a read of a named local or its address includes an earlier
  `live` of that local. No `dead` of the local can stand between that `live` and the use.
  An assignment cannot start a life. Parameters have their values at entry (12.1).
- **V15**: each path from `bb0` to a read of an aggregate `_0` or its address includes an earlier
  assignment of the whole `_0`. A field or element store cannot establish this fact.
  A `return` reads the result. A scalar `_0` has its zero value at entry (12.1).

V14 and V15 test the base of each place that a statement or terminator reads (section 7).
They also test the base when an `addr` or a fixed array `slice` takes the address of that storage
or a part of it. These rules do not follow aliases. A read through a pointer parameter has that
parameter as its base, even when the caller passes the address of the result destination (12.1).

V13 to V15 share a forward dataflow. It intersects the sets of assigned temporaries, live named
locals and assigned aggregate results at each join. The entry starts empty. Other blocks start
full. A block with no path from the entry cannot remove a fact. The dataflow follows all edges,
including those that V9 prunes on a constant `switch`.

For V12 to V15, the verifier needs a bit at block entry only for a local that some block
reads before it sets or clears that bit. The verifier checks other reads from the effects
in the same block.

V9 closes the termination gap of section 1. The direct path wrote `unreachable` at the end of a
body because `check_terminates` said that the body terminates, and the translator writes the
`unreachable` that the lowering puts there for the same reason. With V9, a disagreement is an
internal error at compile time, and no program runs that `unreachable`. The constant clause exists
because `while (true)` lowers to `switch(const true)`, and D8.4 counts that loop as terminating.
`check_terminates` accepts a literal `true` in a `while`, a `for` with no condition, and a
`switch` that has a `default` clause or names every member of its enum, whose clauses all end
in a terminating statement, and that no `break` targets. T-210 added the last condition: before
it, a `break` inside such a clause left the `switch`, the body fell off its end, and V9 reported
it. The implementation must measure V9 over the corpus before it trusts the rule (section 16).

Use the checked declaration in `std/rt.ft` as the source of the fort type of each
runtime call (open question 2).

**V17: the null rule.** A null check comes before each use of a pointer or of a function value
that needs one, on each path from `bb0` (section 8, D10.5, D10.6).

- **The uses.** Three forms need a null fact. Each `deref` projection of a place that an item
  evaluates needs the fact of the place before that projection: the pointer that it reads. An
  item evaluates the place of each `copy` and `move` operand, of an `addr`, of a `slice`, of the
  destination of an assignment, of a `del` and of `check(overwrite: p)`. The callee of a `call`
  through a value needs the fact of its place. The first operand of `slice_ptr` needs the fact of
  its place. A `field` projection reads no pointer. An `index` projection on a span or a `string`
  needs a bounds fact for that header and index. A null header has length 0, so the
  bounds check fails (section 8). A `regrow` needs no null check for its span.
  The entry `std.rt.regrow` takes a null header as no storage (D12.2).
- **The fact.** A block gives the fact of the place `p` at its end when its last statement is
  `_f = eq(copy p, const null T)`, where `_f` is a whole local, and its terminator is
  `check(copy _f, null, c)`. The continuation of a `check` has one predecessor (V11).
  The fact holds there if the flag write preserves it. For a function type,
  `c` is `const true`. For each other type, `c` is `const false`. A different
  value violates the rule because it reports the wrong operation. A use needs
  the fact of the same place with the same base and projections.
- **The bounds fact.** The comparison `_f = ge(copy _i, copy p.1)` and a `bounds` check
  of `_f` with length `p.1` prove `p[_i]` in the continuation. Only the reporting cast
  `_j = cast<i64>(copy _i)` can come between the comparison and the check.
  A loop can also end a block with `_f = lt(copy _i, copy p.1)` and a switch on `_f`.
  Its true arm gives the same fact if only that edge reaches the arm. The fact needs
  the same header place and the same index local. A write to that local ends the fact.
  When the mode pass removes a proved check, keep the fact at its original position
  between statements. Adjust the position when merging blocks.
- **The end of a fact.** A write to fixed storage of a local, a part of the local included, ends
  each fact whose place reads that local as its base or as an index. A `move` operand and a `del`
  write their place. A `live` writes zeros to the local (section 12.2). A `dead` ends each
  fact that reads the local. A fact is loose if its place designates no fixed storage
  or if it reads an escaped local. V17 treats the aggregate result and each local whose
  address an `addr` or a `slice` of a fixed array takes as escaped from entry (section 14).
  A call, an `alloc`, a `regrow` or a `del` ends each loose fact. A write to an escaped local
  or to a place that designates no fixed storage also ends each loose fact.
  The comparison reads its operands before it writes the flag. If the flag or
  the optional reporting cast writes to an escaped local, the comparison gives
  no loose fact. This also applies to the true edge of a loop and to a retained proof.
- **The values that are never null.** Two values need no fact. The first is a temporary whose
  address no statement takes and whose each assignment is `_n = addr(p)`: the address of a place
  is not null, and the evaluation of `p` took its own checks. The second is a callee `const fn
  m.f`. The list has no other member: a parameter, a named local, a global and the result of an
  `alloc` take the check. A constant `null T` or `zero T` as the callee of a call through a
  value or as the pointer of `slice_ptr` is a violation.
- **The dataflow.** The verifier tests V17 with a forward dataflow over the blocks: the set of
  facts, joined by intersection. `bb0` starts with the empty set and every other block with the
  set of all facts, so a block that no edge reaches passes, as in V13. V17 follows every edge.
- **The texts that the rule skips.** The rule holds for each function that the lowering made, in
  each build, before and after each rewriting pass. A FIR text that a module test of the
  compiler parses skips it when the test says so (`runtime.null_exempt`): those texts test
  another rule and carry no null checks. A FIR test of `test/fir` with the pass `verify` takes
  the rule.

The verifier reports `a deref with no null check of its pointer before it`, `a call of a value
with no null check of it before it`, `a slice_ptr with no null check of its pointer before it`,
`an index with no bounds check of this header and index before it` or
`a null check that reports the other operation`. V17 checks the lowering before any proof can
remove a check. If a pass replaces a proved check with `goto`, verification after that pass needs
the proof of the same fact. An unproved check must stay in both build modes (D10.6).

## 11. Passes

A pass reads one FIR function (or one SCC of functions for modular summaries). A reporting pass
writes diagnostics or marks checks `proved_safe`. A rewriting pass changes the function, and the
verifier runs after it. The passes run in this order:

1. **The verifier** (section 10).
2. **Static analysis** (D17.11, D19.8). Use verified FIR in `--check`, checked, `--release` and
   `--fir`. These modes have the same verdict for the same input and entry. There are no lifetime
   annotations, report-only flags or heuristic work limits. On a source error, emit no module.
   - **Summaries** (`src/fort/fir/summary.ft`). Solve the call graph with the ownership transfer
     rules below. Do not emit diagnostics or mark checks from intermediate rounds.
   - **Ownership, origin and null checks** (`src/fort/fir/owner.ft`). Use stable summaries and
     stable block inputs for the six obligations of D17.11. This includes program return,
     range loans, foreign releases and the order of deferred statements. Reject reachable
     definite null uses and mark a `null` check `proved_safe` only for `NonNull` (D10.5).
   - **Sparse relational OOB and constant-trap pass (`src/fort/fir/bounds.ft`, D6.8, D6.9, D10.6,
     D19.8).** Combines non-relational `i128` intervals for all integer locals (`O(V)`) with a
     sparse tracked-length difference domain (`x - y <= c`) capped at `K <= 64` index/control
     variables and `L <= 16` lengths, using 1-hop propagation and 2-step widening. Worst-case time
     is `O(B * (S_b + K * L))` with zero `O(V^3)` closure and zero heuristic work cutoffs.
     - Refines on `switch` edges and non-removable checks (`bounds`, `span`, `alloc_count`,
       `div_zero`; never `overflow` or `shift`).
     - **Two-rule definite-OOB separation (zero false rejects).** *Rule C1 (Dominated OOB)* rejects
       a reachable `bounds` or `span` check only when the block state entails failure on 100% of
       reaching paths. *Rule C2 (Unguarded `i <= len` loop)* runs one abstract body trace at
       `i == len` on canonical counted loops (`0 <= i_0 <= len`, `i += 1`, guard `i <= len`,
       invariant `len`) and rejects only when no prior-iteration early exit (`break`, `return`, or
       abort) can bypass `s[i]` and `i == len` unconditionally reaches the check.
     - Sets `proved_safe` on proved-safe `bounds` and `span` checks, checks constant `lo <= hi` on
       `slice_ptr`, and rejects path-constant `div_zero`, `div_overflow`, `shift`, `overflow`, and
       `enum` traps identically in checked and `--release` modes.
     - Use the same call effects to discard facts about indices and lengths that can change.
       Check the actual header read in D6.3 order. Keep the runtime check on unknown bounds.
       Loss of precision, including a domain limit, proves neither safety nor failure.

   `--fir-verify-report` and the pass `build-mode` of a FIR test run the static passes for their
   proofs and `proved_safe` flags without printing source diagnostics.
   For a source build or `--check`, validate the runtime entries now (section 9.8).
   A missing required entry is a source error. It does not trigger a verifier panic.
3. **The build-mode pass** (`src/fort/fir_passes.ft`), which rewrites for the selected mode
   (D11.1, D10.6, D17.11, D19.8):
   - In every mode, replaces each proved `check(overwrite: p)` and each `bounds`, `span`, or `null`
     check marked `proved_safe` by `goto`. An unproved `check(overwrite: p)` stays; no build
     reaches the pass with one (step 2), and the translator refuses one (12.4).
   - Under `--release`, replaces `check(_, overflow)` by `goto`, and replaces
     `check(_, shift, _n, ...) -> bb` by `_m = and(copy _n, const i64 W - 1)` and `goto bb` (item
     15). `_m` takes the statement index of the check. When the count `_n` is a whole temporary,
     the pass replaces each read of `_n` that the mask reaches by `copy _m` (when on every path
     from `bb0` to the read, the mask stands after the last assignment of `_n`). The mask keeps its
     own read of `_n`, and a second mask of the same count ends the first. A count that is no whole
     temporary keeps every read, and its mask goes as dead.
   - Keeps every unproved `bounds`, `span` and `null` check in every mode (D10.6).
   - Removes each assignment `_t = rvalue` where `_t` is a temporary of the lowering, the rvalue is
     an operand, arithmetic, overflow, bitwise, shift, comparison, `cast`, or `addr` with no `move`
     operand, and nothing reads `_t`. Repeats until fixpoint so dead overflow computations go too.
     Never removes `call`, `alloc`, `regrow`, `del`, or assignments to named locals or projected
     places. Keeps every `let`, and the translator gives unreferenced temporaries no storage
     (12.1).
   - Where a removed `check(overwrite: p)` stood between `_t = rvalue` and `p = move _t`, and
     nothing else reads `_t`, folds the two statements to `p = rvalue` in every mode.
   - Merges the continuation block of each removed check into the block of the check (rule V11
     gives that block one predecessor), renumbers blocks in ascending order, and rewrites targets.
   - Never removes `div_zero`, `div_overflow`, `alloc_count`, `enum`, `user`, or `panic`.
4. **The verifier again.**
5. **The translator** (section 12).

FIR changes at two points of this order, and `--fir-after=<pass>` (D14.1) names them: `lower` is
the output of the lowering (section 9), and `build-mode` is the output of step 3.

### 11.1 Storage, slots and views (D5.9, D17.11, D17.21)

Use a finite domain over `fir_flow`. Unreachable input contributes no facts. Iterate loops to
a fixed point. At joins take the union of possible values, origins, histories and effects.
Keep a must fact only when each reachable input proves it. For a conditional fact, check
each input on which its condition can hold.

| Fact                     | Alternatives and join                                               |
|--------------------------|---------------------------------------------------------------------|
| Owner slot occupancy     | `Empty` or `Occupied`. Their join is `MaybeOccupied`.                 |
| Owner slot history       | A subset of `Ready`, `Moved`, `Deleted`. Keep all possibilities.      |
| Allocation lifetime      | `Live` or `Freed`. Their join is `MaybeFreed`.                       |
| Local storage lifetime   | `Live` or `Ended`. Their join is `MaybeEnded`.                        |
| Pointer or call target   | `Null` or `NonNull`. Their join is `MaybeNull`.                      |

A path starts at storage or an input. Its steps select a field, an element or a dereference.
Track origins for references at each path, including those inside aggregates and spans.
Roots include `Static`, `Global(sym)`, `Param(k)`, `ParamField(k, path)`, local instances,
allocation sites, `Foreign` and `Forged`. An input path denotes its entry value. Preserve
that value across a later write to the path. Zero has no allocation origin. Unknown origins
cover all compatible sources. They cannot establish liveness, freshness or separation.

Keep distinct fields and proved distinct indices separate. Bound the path set with the
finite projections of the unit and its imported summaries. Include their prefixes. Merge
other suffixes at a wildcard that covers all deeper compatible paths. Merge unknown indices
with all possible elements. A wildcard can overlap a named path, including through cycles.
A dereference follows the stored origins. Distinct fields can contain aliases.

- On `live`, start a new local instance. Zero initialization means `Empty` and `Ready`.
  Check O-end before `dead` or return, after deferred work (section 9.5). End that instance.
  Reject an escaping local address or local-array span, including one in a nested result,
  a global or a surviving out-parameter. Do not confuse a local header with its allocation.
  Check a returned view again after deferred statements. They can release its target.
- A move transfers the occupancy and origins to the result. Empty the source and record `Moved`.
  A `del` releases the nonzero operand and leaves an lvalue empty with history `Deleted`.
  The FIR `move` operand of a `del` implements this emptying. A second `del` of zero is
  harmless. A second release of an allocation is an error. Apply D17.21 to each read,
  including access paths. Preserve its exceptions for zero observations.
- Prove O-store after right-hand effects. A definite store sets the covered slots to
  `Ready` with the supplied occupancy and origins. A zero store also needs O-store.
  A null test can refine the tested value while it stays unchanged. Only the non-null
  edge excludes vacated histories. A zero length permits a live allocation (D10.2).
- A strong update replaces facts only for a definite single destination with full coverage.
  Otherwise join new and old facts for each possible target. Discard invalid refinements,
  including those reached through aliases. Retain facts for disjoint storage. An exact
  address held across a move and refill identifies the same slot while its storage lives
  (D17.11, form 1). This fact does not clear other slots in a summary.
- A view obtained by `&` names slot storage. Lending an owner gives a view of the allocation.
  Reading the slot again observes its new value. A saved view keeps its original target.
  Require each possible target live at the use, including a store through an address
  computed before evaluation of the right side (D6.3). Null and bounds checks still apply.
  Track escapes separately. An unused alias alone does not block transfer or release.

**Lifetime of the current value.** For each tracked reference path `p` and each possible
nonzero origin `o` of its current value, record whether the following guarantee holds.
If `p` names an object of `o`, that object is live. This covers each concrete referent
the pair can represent.
It does not require every object of `o` to be live. This finite relation also covers
temporaries, nested values and views. Zero has no pair. Keep the null and bounds rules.

- Establish the guarantee from a live target or an input requirement. A copy, loan or
  transfer carries the guarantee to the new value. Track a saved value on its own path.
  A possible release or scope end invalidates each pair that can designate the affected
  object. Keep a pair only with proof that its referent survives whenever the pair holds.
- At a join, include each possible pair. Keep its guarantee only if each input that can
  supply that pair proves it. An absent pair on one input supplies no counterexample.
  Apply this rule to loop inputs until stable. When paths or origins merge, require the
  guarantee for each contributing pair. An unknown source cannot supply the guarantee.
- A full store to a single destination installs the facts of the stored value. For a
  weak update, join the alternatives that write and those that leave the path unchanged.
  Include the releases and scope ends of each alternative before this join. Do not take
  an unchanged value from before a possible release without proof of survival.
- At a use, prove liveness for each possible nonzero referent of the value at that path.
  A pair guarantee suffices even if the origin alone has state `MaybeFreed` or
  `MaybeEnded`. It proves nothing about another path with the same origin. An unproved
  lifetime is an error.

**Recency.** At each allocation site `a`, `Current(a)` represents at most one object per
execution state. `Prior(a)` summarizes older instances. Before creating a new current object,
rename the old current to prior throughout the state. Include pointer copies, saved
temporaries, nested fields, aliases in globals, outstanding loans and call results. Join
its facts into prior. Rename the pairs too and join the guarantees for coincident pairs.
Never rebind an old alias to the new object. Only then create a live singleton.
Apply the same rule at a fresh result of `regrow`, at calls (section 11.2) and at
each new instance of `Local(x)`, including loop entries and recursive calls.

A possible release in a summary preserves possible death (`MaybeFreed`). A possible scope
end preserves `MaybeEnded`. Neither a new instance nor a weak store clears this possibility.
Reject an unproved later use. A loop can allocate and release its current object each time.
It cannot carry an old view across the release and use it after the next allocation.

A transfer preserves allocation identity. Thus a list can hold a non-owning `prev` link to a
live node while its owner moves. A `regrow` transfers the old elements and their origins into
fresh storage. It ends the old element storage, even for the same length (D12.2). A view of
an old element slot then fails. A view of a separately allocated child remains valid if the
operation transferred that child and the child still lives. A range loan also requires the
collection and containing storage to remain in place throughout the loan (D17.10).

### 11.2 Function summaries and calls (D9.11, D17.9 to D17.11, D19.8)

Derive a summary for each concrete fort function from its verified body and callee summaries.
Use symbolic input paths for parameters, reachable memory and globals. Do not assume that
distinct parameters name distinct objects or that a global has its initial value on entry.
Include the following information in the summary.

- **Requirements.** Record which input slots must be empty, which origins must live and
  which paths must be separate for a use, store, transfer, release or escape to be safe.
  Infer requirements only on inputs. Reject a local violation in the body. A precondition
  cannot replace a dynamic null or bounds check.
- **Effects.** May effects cover any path. Must effects hold on all normal returns.
  Record possible reads, writes, moves, releases, replacements and escapes,
  including transient effects before return or abort. Include effects on parameter paths
  (`param_field_effects`) and globals (`global_effects`). Record definite postconditions on
  normal returns, including occupancy, history, preservation and nullability. A possible
  write does not prove initialization. A possible release does not prove emptiness.
- **Outputs.** For each nested reference path of a result (`ret_origins`), out-parameter
  (`out_param_origins`) or global, give its possible sources. Include aliases of entry values,
  fresh objects, zero and foreign storage. Record where an input can escape, including
  through another argument. Distinguish a returned owner from a view. Keep shared origins
  for outputs that refer to the same object. Include the case of an unchanged output.
  Record the lifetime guarantee of section 11.1 for each output path and nonzero origin
  on normal return. Include the input requirements on which that proof depends.
  If a retained view can outlive its target, reject the escape (D6.7, D17.11).
- **Control.** Distinguish possible normal return, abort and divergence. Only proof of no
  normal return removes the continuation. Compute the release-only bit by D17.9.

**Order.** Build a call graph with direct calls and all possible indirect targets (D3.10).
Use Tarjan's algorithm to find strongly connected components. Solve callees before callers.
Use validated imports as fixed inputs. Within a recursive component, iterate the transfer
of all members until their summaries stop changing. Include loops and recursive calls to
the same function. Use finite symbolic site and path sets. Start possible effects and
requirements at the empty set and grow them by union. Include a possible normal return as
soon as a finite return path exists. Intersect guarantees over possible normal returns.
For each conditional guarantee, intersect over returns that can supply the pair (11.1).
A path that never returns supplies no guarantee for a caller that continues.
A recursive cycle alone proves neither preservation nor cleanup.
Check the fixed point against each body. When
precision is insufficient, include possible effects and drop unproved guarantees. Use no
iteration cutoff. Recheck obligations with the stable facts before diagnostics or elision.

**Application.** Evaluate the callee and arguments in D6.3 order. Substitute actual origins
and paths for the symbolic inputs, including aliases between arguments, results and globals.
Meet the requirements of each possible target. Propagate a requirement to the enclosing
summary only if it concerns its inputs. Discharge all reachable requirements at program
entry. Reject an unproved obligation. Combine possible effects by union and guarantees by
intersection over returning targets and paths. A possible abort still contributes effects
and requirements before it aborts. Never infer preservation from a lack of a definite write.

Apply effects to the same storage for overlapping paths. Use a strong postcondition only
when it holds under that overlap. If order matters, prove the required order or require
separation. For example, reject `strbuf.append(&b, strbuf.view(&b))` when growth can release
the bytes before their use. No such conflict follows from two writable aliases alone.
Invalidate affected null and length facts. Keep an old view only with proof that the call
preserves its storage. A possible release invalidates even a copy outside the argument list.

Instantiate each distinct fresh output with a site in the caller, qualified by call site
and symbolic source. Reuse the same instance for its aliases. Apply recency before reuse,
including in loops. Never expand a recursive call chain into unbounded site names. Merge
repeated or indistinguishable instances into a summary unless uniqueness is proved.
A call that can return either its input or fresh storage retains both alternatives.

Use the entry values to substitute actual paths and origins in the output pairs. Discharge
their requirements with the caller's input facts. Apply possible releases to saved values.
Then install the proved facts for each output after the call. These facts include releases
within the call. Join pairs that coincide after substitution, including those from different
targets. For a weak update include all unchanged alternatives under section 11.1. An
unknown effect or unresolved overlap that can break the relation removes the guarantee.
Never mark an entry origin live solely because an output pair has that guarantee.

For example, `strbuf.reserve` can keep allocation A in `b->data` or free A and install B.
On the first return, the pair for `b->data` and A designates live storage. On the second
return, only B is possible there and B is live. Both pairs keep their guarantee at the
join. A view saved before the call can still name A on the second return. Its pair for A
loses the guarantee. A new view of `b->data` is valid on either return. The same proof
applies after each reserve in the loop of `std.io.read_all` (`memory-model.md` 2.6).

**Callback inputs.** A callback can come from a parameter or a field of an input object.
Keep such a call symbolic when the body has no closed set of targets. Infer the requirements
that make the surrounding body safe. Record the callback path, signature, actual argument
paths, possible invocation order and repetition, and dependencies on results and effects.
Use a finite graph. Identify an invocation by the concrete function, its FIR call site
and the mapping over the finite paths, origins and targets. Include entry and exit nodes.
Edges give possible control flow between nodes, including paths that skip a call. Keep
effects and result dependencies in execution order. Use cycles for loops and recursive
calls. Reuse nodes for equal mappings. Merge unresolved mappings conservatively. Never
enumerate invocation histories or extend a site name with an unbounded call chain.
Iterate facts on cyclic edges to the same conservative fixed point as for direct calls.
Preserve the distinction between paths in the caller and storage local to the invocation.
For example, a sort comparator can receive two element addresses. It must preserve the array
for later accesses and cannot retain an address beyond its lifetime. A lookup callback
can fill a result through a local slot. Track the origins of the value it writes and require
that it cannot keep the slot past scope end. A transfer callback can modify a local set
through a temporary writable address.

Carry the symbolic call and its constraints through forwarding functions and imported
summaries (D9.11). At a caller substitute the actual targets and argument paths, including
context fields. Apply the same requirements, alias checks and may and must rules as for
direct calls. Compose effects at the invocation point, including effects on globals,
output paths and escapes. A callback can reenter its caller. Include those edges in the
fixed point before using any result. Keep symbolic paths finite as in section 11.1.
A library body must be safe under its inferred requirements. It cannot remove a runtime
check on the assumption that an unknown callback has a particular target.

At a use that must discharge the requirements, include all compatible targets if necessary.
For a still open set, assume all compatible effects, aliases and escapes. Grant no unproved
guarantee. Reject a call if it cannot meet an obligation. No annotation is necessary.

**Foreign calls.** An extern has no fort body. Use only the trusted contract
of D9.8, D10.7 and D17.13. Include callback effects. Treat an owning C result as `Foreign`.
No assumption about a trusted call exempts the fort body of its wrapper.

**Program return.** Compose initial global facts, startup, the entry function with its
deferred work and shutdown in D11.6 order. Check O-end after shutdown on every normal
return (D17.20). Include runtime and imported globals. A library exports its effects
between calls. It has no program return of its own.

### 11.3 Interpreter

The **interpreter** `fir.interpreter` (`src/fort/fir/interpreter.ft`) runs FIR and changes none
of it. It observes one run for tests (D14.1). Sections 11.1 and 11.2 specify the static proof.
The interpreter runs verified FIR before static analysis and the build-mode pass. It runs
checked-mode tests and continues through `check(overwrite: p)`. It starts a program in the
order of `toolchain.md` 6 item 22.
- Each global, data constant, function, frame and allocation takes a new range of a 64-bit
  address space, and no address comes twice. A pointer is an address, so `cast<u64>` keeps it.
  A place has the layout and the little-endian bytes of the target.
- The operands of an rvalue are read in order, a `move` zeroes its place after its read, and the
  address of the destination comes after the right side (sections 6 and 7, 12.5).
- A failed check calls the runtime entry of its kind with its reported operands and the file, the
  line and the column of the check (12.4). The message of `panic` goes as the address of its
  place. `alloc` calls `std.rt.alloc`, and `del` calls `std.rt.release` with its pointer and the
  file, the line and the column of its statement (12.2). `regrow` calls `std.rt.regrow`, which
  makes the five tests of D12.2 in their order; its test of the operand calls `std.heap.is_start`,
  which the run models. When the first three tests pass and the operand starts no live allocation,
  the shadow reports the release that the entry then refuses with `invalid release`. The run then
  moves the elements and their owners itself, stores the zero value into each owner slot of each
  old element and into the place of the span, and calls `std.rt.release` with the old pointer and
  the position of the statement. It does not run `std.rt.regrow_move`.
- The interpreter models these externs for the runtime and the program.
  It models `exit`, `abort`, `write`, `calloc`, `free`, `isatty`, `strlen`, `memcpy`,
  `memmove`, `memcmp`, `__errno_location`, `__error`, `strtod` and `strtof` with a null end
  pointer, and `snprintf` only with the arguments of `std.libc.snprintf_float`. Three model
  externs serve the tests: `oracle_keep(void* p) void` keeps `p` in a slot of the run,
  `oracle_pass(void* p) void*` returns `p`, and `oracle_call(f, a...)` calls `f` with the other
  arguments, up to the parameters of `f`, and returns its result. A call of any other extern, a
  call of a listed extern in another form, and a call of a function with no body end the run as
  `outside`. When the run keeps the output of the program, a `write` to a descriptor other than
  1 and 2 also ends the run as `outside`.
- The run does not run the allocator of the runtime. It models five functions of `std.heap`
  (`stdlib.md` 2.16), which `std.rt.alloc`, `std.rt.release` and a trusted module call. `take` gives
  a new range of zero bytes, or null for a size above `std.heap.LIMIT_BYTES` or a size that the
  interpreter has no storage for. `drop` makes the live allocation of `take` that starts at its
  argument dead storage and returns `true`; for each other address it changes nothing and returns
  `false`, so `std.rt.release` reports `invalid release` (D10.9 rule 4). `is_start` makes the same
  test and changes nothing. `can_take` reports whether `take` gives the size, and `live_bytes` gives
  the count of `std.heap`. A released allocation keeps its range and its bytes while the run lasts.
  So no later allocation takes its range (D10.9 rule 1), and a load or a store in it reads or
  changes the value that the storage held last, which is the first result of D10.9 rule 2. The run
  never gives the second result, the memory fault. A `calloc` gives an allocation of C: only `free`
  releases it, and its range and its bytes end there. A `free` of an address that is not null and
  starts no live allocation of `calloc` is a fault, because C defines no result for it.
- A run ends with the return of the function that it runs, an `exit`, an `abort`, a `trap`, an
  `outside`, or a fault: an operation for which the interpreter has no storage, such as a load
  through null or outside each range that the run holds. A load through null in a function that
  the lowering made fails its `check` of the kind `null` first (section 8): the run writes the line
  of `fail_null` and ends with `abort`, as the compiled program does. A load through null in a FIR
  text with no such check is still a fault. In the end state a load or a store in the storage of a
  frame that ended has a result of D10.9. A later change of the interpreter implements that.
- The shadow state `fir.shadow` (`src/fort/fir/shadow.ft`) observes each run and changes none of its
  outcome. It tracks owner slots and the source of each view. The event kinds are
  `overwrite`, `leak`, `leak at exit`, `double release`, `invalid release`, `use after release`,
  `use after move`, `use after scope`, `duplicate owner` and `forged`.
  For each event it writes `event <kind> in <function> at <line>:<col>` once.
  The location is that of the statement or
  terminator that runs. An `overwrite` at a statement that the expansion of a deferred statement
  made adds ` exit <line>:<col>`, the location of the exit that expanded it (9.5), so the expansions
  of one deferred store at two exits give two events. The line ends with the tags of the value of
  the access or of the `del` that name a local `_<n>`: ` through owner <function> _<n>`, then `
  through frame <function> _<n>` or ` through moved <function> _<n>`. A frame tag that a callee kept
  adds ` kept`, and a vacated slot that a callee read adds ` by a callee`. An extern reaches memory
  through the tags of an argument whose value starts the access: of such arguments, the one with the
  lowest index that has a tag. A holder of an allocation that leaks at exit is an owner slot
  of such an allocation that holds it. The line of a `leak at exit` has its plain form when its
  allocation has no holder. It has the plain form too when each holder stands in an allocation with
  the plain form. Each other line ends with ` of a cycle`: a cycle of owners holds the allocation,
  in the cycle or below it. One holder in or below a cycle gives that end, also when a second holder
  stands in an allocation with the plain form. A run gives each of the two lines once at most, the
  line of a cycle last. A `leak` stands at the item where the owner count became 0, and an
  event inside the `std.rt.release` of a `del` stands at the `del`. A `use after scope` of a frame
  that returned stands before the fault that ends the run. A `use after move` stands at the `check`
  of the kind `null` that fails on the null that a vacated slot gave, before the line `null
  dereference` or `null call` of the runtime entry. The run reads the tag of the pointer at the
  test of the check. It reports the event only when the check reads the flag of
  `eq(copy p, const null T)` in the last statement of its block (section 8).
  An unchecked load through such a null reports the event before its fault.
  A `double release` and an `invalid release` stand
  before the runtime error `invalid release`, which ends the run with `abort`. A `use after
  release` ends no run.

`fort --fir-run` runs a program with it, and the pass `run` of a FIR test runs a function or a
program (`toolchain.md` 1, 16.3). `fort --fir-run --fir-events` writes the events to stderr after
the run, each line after `fort: `, and the pass `run` writes them in its report.

## 12. Translation to LLVM

The translator writes one FIR function as LLVM IR text. It keeps every item of `toolchain.md` 6;
12.5 records where its text deviated from the text of the direct path, which T-255 deleted. It
does not read the tree and it does not read the build mode.

### 12.1 Locals and places

- A named local or a parameter `_n` is an `alloca` in the entry block, in local order, named
  `%<ident>.<n - 1>`, so that the numbers count parameters and locals from 0 (item 10). An aggregate
  parameter has no `alloca`: its storage is the incoming pointer (item 7). A scalar parameter
  arrives as `%<ident>.in` and is stored first (item 10).
- `_0` of an aggregate type is `%ret.sret` (item 7). `_0` of a scalar type is the `alloca`
  `%result`, which `return` loads. The name has no dot, so no local collides with it (D19.5).
  The entry block stores the zero value into `%result` after the last `alloca` and before the
  store of the first parameter: `i8 0` for a `bool`, `ptr null` for a pointer, and the zero
  constant for each other scalar type (D10.1). `%ret.sret` takes no such store (section 7).
- A temporary of scalar type that exactly one statement assigns, and that only statements and
  terminators with the same statement index read, the failure blocks of that statement included,
  is a register `%t<N>` and has no `alloca` (item 11). The lowering of section 9 reads such a
  temporary only in statements that it emits after the definition and on the same path, never
  after a join that the definition does not precede, so the definition dominates every read; each
  expansion of a deferred statement has its own index and its own temporaries. Every other
  temporary that a statement or a terminator names is an `alloca` named `%tmp<K>` (D19.5): the
  `&&` slot, which two statements assign, and the counter of a range `for`. A scalar temporary
  whose storage an `addr` takes is an `alloca` too, because a register has no address. So is a
  scalar temporary that an item reads before its assignment, in the order of the blocks and of
  the items in each block, because a register has no value before its assignment. The lowering
  writes neither case (V13, section 9). The next rule gives a temporary that nothing names no
  storage. The translator classifies the locals in one scan before it writes text, as the direct
  path collected the locals before it emitted. The direct path kept its scalar intermediates in
  registers and its aggregate temporaries in `%tmp<K>` slots, so this rule gave the same shape.
- A temporary that no statement and no terminator names gets no storage: no register and no
  `alloca`. A statement or a terminator names a local when the local is the base of one of its
  places or the index of one of its projections. The build-mode pass leaves such temporaries,
  because it removes assignments and keeps the `let` of every local (section 11).
- A place is its base address, then one `getelementptr inbounds` for each projection in the
  three shapes of item 3, then a `load` or a `store`. A `bool` loads as `i8` and `trunc` and
  stores as `zext` and `i8` (item 2).
- `copy` or `move` of an aggregate place is `llvm.memmove`; `const zero` of an aggregate is
  `llvm.memset` (item 3). Each copy of an aggregate that the translator writes is `llvm.memmove`,
  and the translator writes no `llvm.memcpy` (D6.3, D19.3, section 6). The copy into a `%tmp`
  slot and the copy out of it are `llvm.memmove` too. For an `aggregate`, the translator reads
  every operand before its first store: it loads each scalar operand into a register and copies
  each aggregate operand into a `%tmp` slot (section 6).
- `move p` reads the value into a register or a `%tmp` slot and zeroes `p` with `store ptr null`
  or `llvm.memset`. The translator writes a destination that can overlap `p` after the zeroing
  (item 18, `notes/compiler.md` 6). A whole argument temporary can hold a move from disjoint
  storage.
  An argument slot can serve more than one call. Each parameter's storage ends at its return
  (section 7).
  The translator writes a reused slot early only when it proves both conditions.
  The source cannot overlap the slot. The remaining argument evaluation cannot observe the slot.
  A whole move from distinct fixed local storage gives the first proof.
  An indirect move can also give that proof from a local address and a chain of pointer copies.
  The translator can follow that chain back across a null check of section 8. The check writes
  only its Boolean flag. Its continuation has one predecessor (V11).
  The translator checks the setup and call operands for reads through aliases.
  Pure scalar operations use the same check on their operands.
  It can follow a forward check when V11 gives its continuation one predecessor.
  The failure report can use scalar values or immutable bytes.
  Each place read by the setup belongs to fixed local storage distinct from the argument slot.
  Without both proofs, the move keeps its value in a separate slot and clears its source.
  The translator fills the ABI slot after the remaining argument reads and before the call.
  This delay applies only to a whole argument temporary with one definition and one read in the
  same statement. The read moves the temporary into a call. No assignment writes a part of the
  temporary. No `addr` or fixed-array slice exposes its storage (5.5).
  A `move` or a `del` of a temporary prints no zeroing.
  Nothing reads a temporary after a `move` of it (rule V12).

### 12.2 Rvalues and statements

- `add`, `sub`, `mul`, `div`, `rem`, the bitwise operations and the shifts are the LLVM
  instruction that the fort type selects: `sdiv` or `udiv`, `ashr` or `lshr` (item 15). The
  translator never writes `nsw`, `nuw` or `exact` (D16).
- `add_overflows` and its two siblings print the `llvm.*.with.overflow` intrinsic of the type,
  then `extractvalue 0`, then `extractvalue 1`, in the order of item 15. The `add` of the same
  two operands in the continuation block prints nothing and takes the name of `extractvalue 0`
  when three conditions hold: no assignment, no `del` and no `live` follows the intrinsic in its
  block, the `check` that ends that block tests the result of the intrinsic, and the `add` is the
  first assignment, `del` or `live` of the continuation. Nothing then writes an operand between
  the two: a `live` writes its local, as an assignment does. The lowering of section 9.4 writes
  each checked `add` so. The same holds for `sub` and `mul`. Every other `add` prints a plain
  `add`.
- `eq` to `ge` are `icmp` with the predicate the type selects, or `fcmp` for a float (item 15).
- `cast<T>` is the instruction of item 12, or nothing when the LLVM value types are equal, in
  which case the result takes the name of its operand. A `cast` between aggregate types is a
  copy of the header or the value, as `copy` and `move` are.
- `addr(p)` is the address of `p` with no load.
- `slice` and `slice_ptr` write the two header fields of the destination (item 16).
- `alloc<T>(n)` is a call of `std.rt.alloc` with the size of `T`, `n`, and the file, line and
  column of the statement (item 17).
- `regrow<T>(move s, n)` is three calls (D12.2). `std.rt.regrow` takes the pointer and the length
  of `s`, the size of `T`, `n` as an `i64`, an `i1` that says whether the type of `n` is signed,
  and the file, line and column of the statement. It gives the new storage. `std.rt.regrow_move`
  takes the bytes of the new storage, the bytes of the old elements, the size of `T`, and the
  span of a constant table of `i64`: the byte offset of each word of each owner slot in one `T`.
  The table is the private constant `@.words.N` of the module, one for each `regrow` statement
  that the translator writes (`spec/toolchain.md` 6, item 5), so the site stores no offset.
  Each span argument is the address of a `%fort.span` copy (item 7). `std.rt.release` takes the
  old pointer and the file, line and column of the statement. The translator then writes
  `llvm.memset` over the place of `s`, as for a `move`, unless the place is a temporary (item 18).
  No block starts at a `regrow`.
- `aggregate` writes each member into its field or element through a `getelementptr` (item 3).
  `aggregate zeroed` first writes `llvm.memset` of the whole destination and then each member
  that is no `const zero`. The word `zeroed` is the mark only when a type follows it, so a
  struct named `zeroed` stays a type.
- `call` is `call` with the signature of 12.3; an extern call carries `#3` (item 8).
- `del(move p)` loads the pointer (field 0 for a span or `string`), calls `std.rt.release` with
  the pointer and the file, the line and the column of the statement, and zeroes `p` (item 17).
- `live(_n)` writes the zero value into the storage of `_n` (section 7, D10.1): `llvm.memset` of
  the whole `alloca` for an aggregate type, padding included, and a `store` of the zero constant
  for a scalar type. A `bool` stores `i8 0`, with no `zext`. `dead` prints nothing.

### 12.3 Signatures

One function maps a fort function type to its LLVM signature: the result type and its extension
attribute, the `sret` parameter, and each parameter with its extension attribute (item 7). The
translator writes every `define`, every extern `declare` and every `call` from that one map. For
an extern, the same function applies the target's ABI form (item 8). The reason: the definition
and every call of it then have one source. The call site of T-021 had a second source, and it
lost a `zeroext`.

### 12.4 Terminators and failure blocks

- `goto` is `br`. `switch` on a `bool` is `br i1`; on an integer, `char` or enum it is an LLVM
  `switch` with one case for each constant and the `otherwise` block as its default (item 10).
- `return` is `ret void`, or a load of `%result` and `ret` (item 7).
- `check(f, kind, args) -> bb` is `br i1 %f, label %fail, label %bb`, the failure label first
  (D19.6). The kind `user` branches to the continuation first, `br i1 %c, label %bb, label
  %fail` (item 14). No `check(overwrite: p)` reaches the translator in a build: the build-mode
  pass replaced each one, which the ownership pass proved, by `goto` (section 11, item 18). A
  check that reaches it is an internal error (D13.3).
- The translator makes one failure block for each `check`: one call of the runtime entry of
  `kind` with `args`, the `@.file.N`, the line and the column, then `unreachable`. A FIR block
  other than `bb0` that holds only `fail` is a failure block too, written the same way, and its
  own number is not a label. The translator writes every failure block after the normal blocks
  of the function, in the order of the numbers of the FIR blocks that hold their `check` or
  `fail` (D19.6, item 14).
- A `check` loads its condition and its reported operands in its own block, before its `br`, so
  that each dominates the failure block. A block that holds only `fail` has no statement to hold
  those loads, and more than one block can branch to it. So it loads its reported operands
  inside its failure block, before the call, and that failure block holds more than the call
  and `unreachable`. The translator writes such a failure block when it reaches its FIR block in
  number order, so the `%t` numbers of its loads follow the block order and not the text, in
  which the failure block stands after the normal blocks (T-251).
- `bb0` is the entry block even when it holds only `fail`: its call and `unreachable` stand in
  place in `entry`, as a `fail` after statements does. LLVM needs an entry block, and no
  terminator names `bb0` (V2), so no label could reach a moved `bb0` (T-251).
- `fail(panic, ...)` after statements in an ordinary block is the call and `unreachable` in
  place (item 19). Its message is a place of type `string`: the translator copies it into a new
  `%tmp` slot unless it is a temporary, and the call passes the address (item 7), as `call`
  passes an aggregate argument.
- `trap` is `call void @llvm.trap()` and `unreachable` (item 20). `unreachable` is
  `unreachable`.

### 12.5 Names, data and deviations

- The translator numbers `%t<N>` from 0 for each function in the order it writes the LLVM
  results. It names `bb0` `entry` and a normal block `n` `%L<n>`. It names the `k`-th failure
  block `%L<B + k>`, where `B` is the number of FIR blocks, so that every label is `%L<N>` and
  the failure labels are the largest (D19.5). The number of a FIR block that holds only `fail`
  is not a label.
- It assigns `@.str.<N>` and `@.file.<N>` at first use, walking the modules in the order of
  D9.10, the global initializers of a module before its functions, and the blocks of a function
  in ascending number, with the data of a failure block at the `check` that makes it (D19.5).
  Intrinsics and attribute groups stand in the fixed order of items 8 and 14.
- Extern declarations stand in the order of the first call of each in the text of the function
  definitions, the definitions in module order (item 8). The extern list of a FIR function
  follows its blocks in number order, and the translator writes the blocks in that order, so the
  list follows the text (5.1). During the migration (16.1) the same rule held in a module that
  both paths wrote: the direct path recorded an extern where it wrote the call, after the calls
  of the arguments. The `declare` lines of the two paths differed only where the texts of their
  functions differed: for a `while` whose body breaks after an `if`, FIR numbers the block after
  the loop before the rest of the body, so a call after the loop can precede a call in the body.
- The translator gives `#8` to the definitions of the `noreturn` runtime entries that
  `toolchain.md` 5.1 lists, and to no other function (item 14).

The translation deviated from the text of the direct path in these ways, and in no other that
the design knew; T-255 deleted the direct path, and the list stays as the record of what the
migration changed and as the rules of `tools/fir_diff.py` (16.2). Each is a difference in text:
- Block numbers differ, because FIR creates its blocks in another order than the direct path
  allocated its labels, failure blocks take the last numbers, and the number of a `fail`-only
  block is not a label.
- A scalar `_0` is an `alloca` `%result` that each `return` loads; the direct path returned a
  register. The `&&`, `||` and `?:` slots and `%tmp` numbers can differ in order.
- `@.str.<N>` and `@.file.<N>` follow the block numbers, and the direct path followed its tree
  walk, so a string in a nested block can take a later number.
- The address of an assignment target that the lowering does not hold with `addr` (9.3) is
  computed at the store, after the right side, and twice for `lv op= e`; the direct path
  computed it once, before the right side. Nothing writes memory in between, so the address is
  the same.
- A place operand is loaded once for each rvalue that names it, so `x / a[i]` loads `a[i]` for
  the zero test, the overflow test and the division; the direct path loaded it once. So
  `fprint(fd, a, b)` loads `fd` again for each print, after the print of the argument before.
  The print entries of `std.rt` write no global of another module, so the value is the same.
- The failure blocks of nested constructs stand in another order, because they follow the
  numbers of the blocks that hold their checks; the labels still ascend (D19.6).
- The index of an index projection loads before the pointer that its base reads: `h->arr[i + 1]`
  computes and checks `i + 1` before it loads `h`. The direct path loaded `h` first.
- An operand that no temporary holds loads where the rvalue that reads it stands, after the
  temporaries of the other operands: `push_byte(b, cast(ch, u8))` loads `ch` before `b`. The
  direct path loaded the operands in order. The lowering holds an operand in a temporary before a
  later writer (9.4), so no write stands between the two loads.
- An aggregate reads every member before its first store (section 6): `pair{p.b, p.a}` loads
  both fields and then stores both, and `pair{f(), a + 1}` stores both members after the call
  and after the overflow check. An aggregate member of an aggregate goes into a `%tmp` slot
  first and then into its field with `llvm.memmove`. The direct path wrote each member into its
  field as it read it, before the calls and the checks of the members after it.
- A designated literal zeroes the whole value with `llvm.memset` after it reads its members,
  and the direct path did before; both then store the named fields. A member of a literal that FIR
  builds in a temporary of a type with padding is built in a zeroed temporary, which one
  `llvm.memset` more zeroes, and then copied into its field (9.4). The direct path built it in
  the field, so the padding of that field is zero on the FIR path where the direct path left
  it as it was.
- An aggregate rvalue goes through a `%tmp` slot: the result of a call, a `slice` and a `cast`
  between aggregate types is a temporary, and an `llvm.memmove` copies it into the place that
  reads it. `return t` of a local of an owning aggregate type copies `t` into one more `%tmp`
  slot before it copies it into `%ret.sret`. The direct path wrote such a value into its
  destination.
- `eat(move(s))` copies `s` with one `llvm.memmove` into the `%tmp` slot of the argument and then
  zeroes `s`. The direct path wrote two: into an intermediate, and from it into the argument
  copy (T-251).
- An aggregate argument that is a place other than the storage of a temporary is copied into
  its `%tmp` slot at the call, after the other arguments and their checks (T-251, open question
  4 of that ticket). The direct path copied each argument where it evaluated it, so
  `mem.copy(buf, s[0..n])` copies `buf` before the span check of `s[0..n]`.
- A `switch` on a `&&`, `||` or `?:` slot loads the slot again, a `load i8` and a `trunc`, in
  the block that has just stored it. The direct path branched on the value that it stored.
- A string constant operand of `==` or `!=` on strings goes into a `%tmp` span, and the call of
  `std.rt.str_eq` loads the two fields of that span. The direct path passed the pointer and the
  length of the constant.
- A span check of `s[lo..hi]` tests `lo > hi` before `hi > len`, and `or` joins them in that
  order. The direct path tested `hi > len` first.
One difference is in behavior: an aggregate literal that reads its destination (section 6). The
user ruled on it on 2026-09-28 (open question 5), and D6.3 says so. The test
`test/lang/run/structs/014_literal_reads_old_value.ft` holds the behavior of FIR, and the oracle
of 16.2 leaves its function unclassified. The migration ticket that meets a further difference
lists it here or removes it (16.2).

## 13. The textual form

The textual form is what `--fir` prints (open question 1) and what a FIR test reads. One parser
reads it, so a test can write a function by hand, run one pass, and compare the result with an
expected text. A comment starts with `//` and ends at the line. A location `#line:col` is
optional after a `let`, a statement or a terminator. A `let`, a statement or a terminator
without a location has the empty location, and the printer writes no location for the empty
location, so a printed function reads back as it was. A statement index `s<N>` may follow the
location of a statement or a terminator; a missing statement index is index 0, so a test of the
translator writes the indices. A `let` may carry the name of a named local in parentheses, and a
parameter may carry its name in the same way.

```ebnf
function    = "fn" name "(" [ param { "," param } ] ")" "->" ( type | "noreturn" ) "{" { local }
              block { block } "}" ;
param       = local_ref [ "(" identifier ")" ] ":" type ;
local       = "let" local_ref [ "(" identifier ")" ] ":" type [ position ] ";" ;
block       = block_ref ":" "{" { statement } terminator "}" ;
statement   = ( assign | "del" "(" "move" place ")" | "live" "(" local_ref ")"
              | "dead" "(" local_ref ")" ) [ location ] ";" ;
assign      = place "=" rvalue ;
terminator  = ( "goto" block_ref | switch | "return" | check | fail | "trap" | "unreachable" )
              [ location ] ";" ;
switch      = "switch" "(" operand ")" "->" "[" { constant ":" block_ref "," }
              "otherwise" ":" block_ref "]" ;
check       = "check" "(" ( operand "," kind { "," operand } | "overwrite" ":" place ) ")"
              "->" block_ref ;
fail        = "fail" "(" kind { "," operand } ")" ;
rvalue      = operand
            | opname "(" [ operand { "," operand } ] ")"
            | "cast" "<" type ">" "(" operand ")"
            | "addr" [ "mut" ] "(" place ")"
            | "slice" [ "mut" ] "(" place "," operand "," operand ")"
            | "slice_ptr" "(" operand "," operand "," operand ")"
            | "alloc" "<" type ">" "(" operand ")"
            | "regrow" "<" type ">" "(" operand "," operand ")"
            | "aggregate" [ "zeroed" ] type "(" [ operand { "," operand } ] ")"
            | "call" callee "(" [ operand { "," operand } ] ")" ;
callee      = "fn" name | "extern" name | operand ;
operand     = "copy" place | "move" place | "const" constant ;
place       = ( local_ref | "global" name | "(" "*" place ")" ) { projection } ;
projection  = "." integer | "[" local_ref "]" ;
constant    = type integer | "true" | "false" | "null" type | "zero" type | string
            | "bytes" string | "enum_table" name | "fn" name ;
location    = position [ "exit" line_col ] [ "s" dec_digit { dec_digit } ] ;
position    = "#" line_col ;
line_col    = dec_digit { dec_digit } ":" dec_digit { dec_digit } ;
integer     = [ "-" ] ( dec_digit { dec_digit } | "0x" hex_digit { hex_digit } ) ;
local_ref   = "_" dec_digit { dec_digit } ;
block_ref   = "bb" dec_digit { dec_digit } ;
```

`type` is a fort type in the spelling of `type_to_str`. The parser resolves a type spelling in
the scope of the prelude module of a FIR test alone, because `type_to_str` writes the bare name
of a struct or an enum: a FIR test declares its named types in its prelude, and the parser does
not read back the `--fir` text of a program whose modules reuse a name. `opname` is one of the
rvalue names of section 6. A `mut` after `addr` gives the result a `mut` pointer, and a `mut`
after `slice`, which appears only on a slice of a fixed-array place, gives a `mut` span (section
6). `kind` is one of the kinds of section 8. `name` is a dotted symbol name of D9.7. `identifier`,
`string`, `dec_digit` and `hex_digit` are those of `grammar.md` 1.

This program:

```fort
fn f(bool c) i32 {
    i32 mut* own p = new(i32);
    defer del(p);
    if (c) {
        return 1;
    }
    *p = 7;
    return *p;
}
```

has this FIR after the lowering, before the build-mode pass:

```fir
fn main.f(_1 (c): bool) -> i32 {
    let _0: i32;
    let _2 (p): i32 mut* own #2:18;
    let _3: i32 mut* own #2:22;           // the value of new(i32)
    let _4: bool #7:5;                    // the null test of *p = 7
    let _5: bool #8:12;                   // the null test of return *p

    bb0: {
        _2 = const zero i32 mut* own #2:18 s0;
        live(_2) #2:18 s1;
        _3 = alloc<i32>(const u64 1) #2:22 s1;
        check(overwrite: _2) -> bb1 #2:18 s1;
    }
    bb1: {
        _2 = move _3 #2:18 s1;
        switch(copy _1) -> [true: bb2, otherwise: bb3] #4:5 s3;
    }
    bb2: {
        _0 = const i32 1 #5:16 s4;
        del(move _2) #3:11 exit 5:9 s5;
        dead(_2) #5:9 s4;
        return #5:9 s4;
    }
    bb3: {
        _4 = eq(copy _2, const null i32 mut* own) #7:5 s6;
        check(copy _4, null, const false) -> bb4 #7:5 s6;
    }
    bb4: {
        (*_2) = const i32 7 #7:8 s6;
        _5 = eq(copy _2, const null i32 mut* own) #8:12 s7;
        check(copy _5, null, const false) -> bb5 #8:12 s7;
    }
    bb5: {
        _0 = copy (*_2) #8:12 s7;
        del(move _2) #3:11 exit 8:5 s8;
        dead(_2) #8:5 s7;
        return #8:5 s7;
    }
}
```

The deferred `del(p)` appears twice, once on each path to an exit, and nowhere else. An analysis
reads each path and finds the `del` on it without a model of D7.8. The statement indices count
the six statements of the body and the two expansions (9.7): `s2` is the `defer`, which emits
nothing, `s5` and `s8` are its expansions, and `s0` is the zeroing of the entry block. `_3` is
read only by `s1`. In every build mode, the ownership pass proves the check: the entry block
zeroes `_2`, and no operation changes `_2` before the check. The
build-mode pass then turns the `check` into `goto bb1` (section 11). It folds `_3 =
alloc<i32>(const u64 1)` and `_2 = move _3` into `_2 = alloc<i32>(const u64 1)`, at the location
of the `alloc`, and merges `bb1` into `bb0`, so `bb2` to `bb5` become `bb1` to `bb4`. After the
fold no statement names `_3`, so `_3` gets no storage (12.1). Each `*p` takes its own `check` of
the kind `null` at the `*` (section 8). The ownership pass can prove both from the allocation.
The build-mode pass removes each proved check in both modes (section 11).

## 14. Flow analyses on FIR

A flow analysis reads a verified function before the build-mode pass. It may assume these facts:

- a path from `bb0` can return, abort or run forever;
- an abort block is a sink: runtime errors do not run deferred code (D7.8, D11.4), and no rule
  about the state at an exit applies to it;
- a `switch` whose operand is a constant has one edge only, the edge that the constant selects,
  as in rule V9. `while (true) { }` lowers to such a `switch`, and its false edge reaches a
  `return` that never runs;
- every deferred statement is on each path that runs it, and on no other path;
- `own` is on the fort type of every local and place;
- for a place that is not escaped (below), a value leaves it only through `move`, `del` or an
  assignment over it, and a value enters it only through an assignment; `alloc`, `regrow`,
  `aggregate`, `cast` and `call` are the rvalues that produce an owning value (D17.3, D12.2), and
  a `call` transfers an owning argument by the rule of D17.5 for its parameter type. A `cast`
  never adds `own`
  (D3.14): a `cast` that produces an owning value takes it from its `move` operand, so the
  value leaves the place of that operand and enters the destination, as a `move` does;
- `check(overwrite: p)` reads `p` only to test it, and counts as no use of `p`. It exists to
  detect the state the analysis tracks (D17.11). The pointers that the address of `p` loads are
  uses, as section 7 says;
- `dead(_n)` is where an owning local goes out of scope, and where a leak is reported;
- every statement has a location, and a deferred copy has the location of its exit.

**Escape.** Storage that an address can reach can change without a statement that names its
place. A place is **escaped** at a point of the function when one of these is true:
- its base is a global. Use the effects of section 11.2 to determine which calls change it;
- an `addr` or a `slice` of the place, of a place that contains it, or of a place that it
  contains, stands on some path from `bb0` to that point, whether the result is stored, passed to
  a call or dropped. A `slice` counts because the span it makes points into the place;
- it is `_0` of an aggregate type: `_0` is then the caller's storage (item 7), and the caller can
  pass a pointer to that same storage as an argument (`s = f(&s)`) or name it as a global
  (`G = f()`), so `_0` is escaped from `bb0`;
- it contains a `deref`, or an index on a span or a `string`: it is storage that a pointer reaches.

At a `call`, at every assignment or `del` whose place may overlap an escaped place, and at every
`move` operand whose place may overlap an escaped place (5.5), a conservative analysis treats
overlapping escaped places according to its origin sets and callee summaries. A `del` or `regrow`
ends the allocation it releases. A transfer keeps that allocation live (D5.9, D17.11, D17.14).
A place that is not escaped changes only
through the statements that name it, which makes intraprocedural tracking of non-escaped locals
exact.

An analysis must not derive a fact from the continuation edge of a `check` that a build mode
removes (`overflow`, `shift`): the fact holds only in the modes that keep that check. Both modes
keep `bounds`, `span`, `null`, `alloc_count`, `div_zero`, `div_overflow`, and `enum` (D10.6,
D11.1). The continuation edge of those checks, and every edge of a `switch`, carries a fact that
holds in every mode.

The unified modular FIR static analysis (`src/fort/fir/owner.ft`, `src/fort/fir/bounds.ft`, and
`src/fort/fir/summary.ft`, section 11) implements ownership, borrow-origin, nullability, sparse
relational bounds, constant-trap detection, and Tarjan SCC summaries over `fir_flow` on concrete
FIR before the build-mode pass (D19.8).

## 15. Extending the language

Each feature that D15 defers, where it goes with FIR, and what changes in the core, the
translator and the analyses:

- **Linear ownership and definite assignment**: an analysis over `move`, `dead` and the
  places. No change to the core.
- **Compile-time function evaluation**: the interpreter of section 11.3, which lowers a function
  when it first calls it. The checker must then run a function while it checks another one, so
  the pipeline of section 3 changes to lower on demand. No change to the core.
- **Tagged unions and `Result`**: the checker, and a lowering to `switch` on the tag. One
  projection: the variant.
- **Closures and nested functions**: a lowering to a struct of captures and a function pointer.
  No change.
- **Generics**: the checker, and one pass that lowers a copy for each instantiation. No change.
- **String `switch`, struct and array equality**: a lowering to `call std.rt.str_eq` and to
  field compares. No change.
- **Integer-range `for` and labeled `break`**: a lowering to blocks and `goto`. No change.
- **Methods, overloading, default and named arguments, type aliases, visibility**: the checker
  only. No change.
- **A second back end, such as C or WebAssembly**: a new translator over FIR. No change.

Today each feature of this list touches the checker, the emitter's expression and statement code,
and the linear ownership analysis, each in its own way.

## 16. The migration

The compiler moved to FIR one function at a time. T-255 ended the migration (item 6); the items
below are the record of how it ran.

1. **Two paths in one module.** For each function, the compiler tried the lowering. When the
   lowering supported every construct of the function, the verifier, the passes and the
   translator wrote it. Otherwise, the direct path wrote it. The module-level parts did not
   change. Each ticket measured the share of functions that the lowering supports, over the
   corpus and over `src/fort`.
2. **The oracle.** The translator's text differed from the direct path's in the ways 12.5 lists,
   so the oracle is `llvm-diff` between the two, function by function, over the run corpus in
   both modes, which `tools/ir_snapshot.sh` (T-192) writes. Both hosts have `llvm-diff`:
   `llvm-diff-18` in the VM and Homebrew's `llvm@18` on the Mac. `llvm-diff` reports a changed
   `add` against `extractvalue` and an added `alloca` (measured 2026-09-28), so the first
   migration ticket must state which reports count as agreement: the differences of 12.5 and no
   other. Before the project relies on it, that ticket must also show that `llvm-diff` reports a
   dropped `zeroext`, a changed `align` and a changed `sret`, because the run corpus cannot see
   any of the three (`notes/compiler.md` 6). T-253 measured that `llvm-diff-18` reports none of
   the three, at a call or on a definition, and that its report names instructions that did not
   change. So `llvm-diff` alone is no oracle. `tools/fir_diff.py` runs it and then compares the
   text of each definition that differs. It reads each block, labeled by its place in a walk
   from `entry`, as its writes and its terminator in order. An operand stands as the expression
   that defines it, with its types, alignments and attributes, and a load carries the writes that
   can reach it. It counts each difference under an item of 12.5 whose rule accepts it, and a
   difference that no rule accepts is unclassified. Every definition that one of five mutants of
   the translator (a dropped `zeroext`, a doubled `align`, a dropped `sret`, and two swapped
   branch targets) or three edits by hand changed is unclassified (`notes/testing.md` 6). The
   rules accept a difference in text, and some rest on facts about `std.rt`, so the run corpus
   and the `fixpoint` ctest stay the witnesses of behavior.
3. **FIR tests.** A test under `test/fir/` holds a function in the textual form of section 13,
   the pass to run, and the expected text after it. An optional prelude of fort declarations
   gives the types and the symbols that the text names; `fort --fir-test` checks it as the
   module `main` (D14.1). The harness parses the input, runs the pass,
   prints the result and compares. The verifier's rules, the build-mode pass and each analysis
   get their tests in this form, one file for each rule or each rewrite. The pass `run` runs the
   module with the interpreter of section 11.3 and writes a report in place of the module: a line
   `stdout "..."` and a line `stderr "..."` for the bytes that the run wrote to the descriptors 1
   and 2, quoted as section 13 quotes a string, then a line for each ownership event of the run
   (section 11.3), then one line for its end: `return` with the type and the value of a scalar
   result (`true` or `false`, a decimal integer or address, or the binary64 pattern of a float),
   `exit <status>`, `abort`, `trap at <line>:<col>`, `outside <name>`, or `fault <what> at
   <line>:<col>`.
4. **The gen suites.** The suites `test/fort/gen_*_test.ft` hold emitted text. A suite that tests
   one construct moves to FIR when the lowering supports that construct. Its assertions then read
   the FIR text for meaning and the translated text for the ABI.
5. **V9 on the corpus.** Before V9 stops the compiler, a ticket runs it in report mode over the
   corpus and records each function that it flags. Each flag is a bug in the checker or in the
   emitter, or a gap in rule V9. T-210 was the first known flag, and the checker now refuses
   its program. `fort --fir-verify-report` (D14.1) is that report mode. T-253 ran it over
   `test/lang`, `src/fort`, `src/lsp` and `std` in the three modes, and it flagged no function
   there. No known source program breaks V9, so the tests of V9 on the paths of the compiler
   take a FIR function built by hand.
6. **The end.** The direct path was to go when the lowering supported every function of the corpus
   and of `src/fort`. The ticket that deleted it was to amend these texts: the sentence of D19.1
   that names the direct path, `toolchain.md` 6 item 1 ("built by appending text in one forward
   pass"), `toolchain.md` 6 item 10 ("the tree walk never has to know its predecessors"), the
   sentence of the rule of D19.3 that says "one tree walk with a destination place per expression",
   and `toolchain.md` 8. T-255 deleted the direct path on 2026-09-30, when `--fir-stats` gave
   `lowered N of N` over `test/lang`, `src/fort`, `src/lsp` and `std` in the three modes, and
   amended these texts and the block names of D19.5.

The self-hosting fixpoint (D19.5, `notes/testing.md` 5) must hold after every ticket. The FIR
modules must use only the language that the last pin of `tools/bootstrap.ref` accepts.

## 17. Open questions

The user ruled on questions 1, 2, 3 and 5 on 2026-09-28 ("all 5 except for 4"); each keeps its
default. The user then resolved question 4 by removing its subject: `fort_entry` goes (T-212).

1. **A `--fir` flag.** `fort --fir` prints the textual form of section 13, as `--ast` prints
   the tree, and `--fir-after=<pass>` prints the function after a named pass. The ticket that
   adds the flag amends D14.1. Ruled: yes.
2. **Runtime signatures.** The lowering takes the fort type of a runtime entry from the checked
   declaration in `std/rt.ft`, and `src/fort/runtime_sig.ft` goes. The gen suites emit with no
   runtime in the closure (`notes/testing.md` 6), so they then need a runtime stub. The C suites
   write one with `emit_with_runtime` in `bootstrap0/test/common/gen_helpers.h`, which the fort
   helpers can copy. Ruled: yes.
3. **The oracle.** `llvm-diff` with the agreed differences of 12.5, plus the run corpus and
   `fixpoint`, is the oracle of the migration, after the ticket of 16.2 proves what `llvm-diff`
   sees. Ruled: yes. T-253 measured what it sees, and the oracle compares the text beside it
   (16.2).
4. **`fort_entry` and `main`.** The translator wrote two entry functions from the signature of
   `main` (item 22). Should they be FIR functions? Ruled: no. `fort_entry` had no job left after
   T-088 moved the runtime into fort, and T-212 removed it, so the compiler-emitted `main` calls
   the program's `main` directly and is the one function the translator writes as fixed text.
5. **Aggregate literals that read their destination.** The direct path wrote a literal member
   by member, so `s = pair{s.b, s.a}` gave `s.b, s.b`. Section 6 reads every operand first, so
   the same statement swaps. Ruled: the swap. D6.3 gains the sentence "an aggregate literal
   reads every member before the destination changes", and the direct path's behavior was a
   known difference until T-255 deleted the direct path.

## 18. Coverage of the contract

Each item of `toolchain.md` 6 that describes a function body, and the part of FIR that keeps it:

- **Item 2, type mapping**: the translator (12.1).
- **Item 3, aggregates in memory**: places (5.5), `aggregate`, `addr`, and the translator (12.1).
- **Item 7, the fort calling convention**: `call` (6) and the signatures (12.3).
- **Item 8, extern declarations**: `call extern` and the signatures (12.3).
- **Item 9, normalization**: the extension attributes of 12.3, and `bool` in 12.1.
- **Item 10, locals and control flow**: locals (5.3), blocks (5.4), terminators (8), and the
  lowering of statements (9.3).
- **Item 11, SSA discipline**: principle 8; a local is an `alloca` or a register written once.
- **Item 12, casts**: `cast` (6, 12.2).
- **Item 14, checks and failure blocks**: `check`, `fail`, and the failure blocks of 12.4.
- **Item 15, integer checks**: `add_overflows` and its siblings, and the kinds `overflow`,
  `shift`, `div_zero` and `div_overflow`.
- **Item 16, bounds checks**: the kinds `bounds` and `span`; the index projection; `slice` and
  `slice_ptr`.
- **Item 17, `new`, `regrow` and `del`**: `alloc`, `regrow`, `del`, and the kind `alloc_count`.
- **Item 18, ownership**: `move`, the kind `overwrite`, and the zeroing of the entry block (9.2).
- **Item 19, builtins**: the lowering of the print family, `assert` and `panic` (9.4).
- **Item 20, `noreturn`**: `trap`, rule V8, and the end of a body (9.6).

Items 1, 4, 5, 6, 13, 21, 22 and 23 describe the module and its data. The translator keeps them
as the direct path did.
