# fort core language

## 1. Introduction and notation

This document is the reference for the core of fort v1: lexical structure, declarations and
mutability, expressions, statements, functions and builtins. `spec/decisions.md` is the decision
log and `spec/grammar.md` is the grammar; both are normative, and where this document disagrees
with either, this document has the bug. Rules cite decisions as `(D5.3)`. Types are summarized
in section 4 and specified in `type-system.md`; ownership (`own`, `move`) is introduced in 3.9
and its memory rules are in `memory-model.md`, as are the runtime checks; modules, imports and
`extern` are in `module-system.md`. In examples, a
trailing `// error: ...` comment marks a compile error; runtime errors say so explicitly.

**The state since 2026-11-11.** The user ruled on 2026-11-11: "I don't want anything undefined." A
fort program has no undefined behavior (D10.7). This document states the end state of that ruling at
five points: a dereference of `null` and a call of a null function pointer are runtime errors (5.5,
5.8, D10.6), no option removes a check (5.7, D10.6), a pointer that outlives its storage points at
dead storage (5.5, D10.9), `regrow` is a universe function (8.2, D12.2), and a store of an aggregate
reads the whole source before it changes the destination (5.4, D6.3). The compiler and the runtime
implement the five in later changes.

## 2. Lexical structure

### 2.1 Source text and comments (D2.1, D2.2)

Source files are UTF-8 with the extension `.ft`; an optional leading byte-order mark is skipped.
Whitespace is space, tab, `\n` and `\r`; it separates tokens and is otherwise ignored. Non-ASCII
bytes are permitted only inside string literals and comments. The bytes there are well-formed
UTF-8 sequences. A byte sequence that is no well-formed UTF-8 sequence is a lexical error in each
place of the file: in code, in a comment and in a string literal. Such a sequence is an overlong
form, a surrogate, a code point above U+10FFFF, a continuation byte with no first byte, or a
sequence that the end of the file or another byte cuts. The compiler rejects the file. It
reports the first byte of the sequence, with 2 exceptions (D14.2): an earlier lexical error of
the same line is the one error of that line, and a file gives 20 diagnostics at most. A byte
order mark at the start is no text and takes no column; U+FEFF after the start is text. The
escape `\xHH` is ASCII text in the file, so it puts each byte into a string value (2.4, D3.7).
`//` starts a comment that ends at
the end of the line, and it is the only comment form: fort has no block comments, so a region is
commented out one line at a time. The adjacent pair `/*` is a lexical error rather than a
division by a dereference, which catches the habit brought from C; separate the operators to
write the division.

```fort
i32 a = x /* stale */ + 1;    // error: block comments are not supported, use '//'
i32 b = x / *p;               // ok: divide by the pointee
```

### 2.2 Identifiers, keywords and reserved words (D2.3, D2.4)

An identifier matches `[A-Za-z_][A-Za-z0-9_]*`, is case-sensitive and has no length limit. `_`
is an ordinary identifier. Keywords and reserved words cannot be identifiers. The keywords are
`as bool break case cast char continue default defer do else enum extern f32 f64 false fn for
i8 i16 i32 i64 if import mut new noreturn null own return sizeof string struct switch true u8
u16 u32 u64 void while`. Reserved for future use, usable nowhere: `async await const match pub
priv trait type union yield`. `del`, `move`, `regrow`, `assert`, `panic` and the print family are
universe-scope functions (section 8), not keywords.

```fort
i32 const = 1;            // error: 'const' is a reserved word
```

### 2.3 Integer and float literals (D2.5, D2.6, D4.4)

Integer literals are decimal `123`, hex `0x7F` (digits `0`-`9`, `a`-`f`, `A`-`F`), octal `0o17`
and binary `0b1010`; the prefixes are lowercase. `_` may appear between two digits and nowhere
else (`1_000_000`, `0xFF_FF`). A decimal literal other than `0` may not start with `0`; there
is no C-style octal. There are no suffixes. A literal is an untyped constant (5.3) whose value
must lie in `[-2^63, 2^64 - 1]`. Float literals are digits, `.`, digits, with an optional
exponent (`1.0`, `2.5e-3`, `6.02E23`), or digits with an exponent (`1e10`); `_` follows the
integer rule in each digit group. `1.` and `.5` are not literals, and `1..5` lexes as `1`, `..`,
`5`. There are no suffixes: a literal becomes `f32` or `f64` from context (5.3).

```fort
i32 b = 017;              // error: decimal literal may not start with '0'
i32 c = 1__0;             // error: '_' must stand between two digits
i32 d = 10u;              // error: integer literals have no suffix
f64 x = 1.;               // error: '1.' is not a float literal
f32 y = 1.0f;             // error: float literals have no suffix
```

### 2.4 Char and string literals (D2.7, D2.8, D2.9, D3.7)

A char literal is `'x'` where `x` is one printable ASCII character (0x20 to 0x7E) other than `'`
or `\`, or one escape. A string literal is `"..."` holding bytes other than `"`, `\` and a raw
newline, plus escapes. Those bytes are well-formed UTF-8 text (2.1). The escape `\xHH` gives any
byte, so only that escape puts a byte that is no UTF-8 text into the value (D3.7).
The escapes, valid in both, are `\n` (0x0A), `\t` (0x09), `\r` (0x0D),
`\0` (0x00), `\\`, `\'`, `\"` and `\xHH` with exactly two hex digits; anything else after `\` is
an error. A string literal has type `string` and is stored in read-only memory with a trailing
NUL that `.len` does not count. A raw newline inside a string is an error, adjacent literals do
not concatenate, and there are no raw strings.

```fort
char a = 'é';             // error: non-ASCII byte in char literal; use a string
char b = 'ab';            // error: char literal holds exactly one character
char c = '\q';            // error: unknown escape '\q'
char d = '\x4';           // error: '\x' needs exactly two hex digits
string s = "a" "b";       // error: expected ';' (literals do not concatenate)
```

### 2.5 Operators, punctuation and nesting (D2.10, D2.11)

The tokens are `+ - * / % +% -% *% = += -= *= /= %= +%= -%= *%= &= |= ^= <<= >>= == != < <= > >=
&& || ! & | ^ ~ << >> ++ -- ? : . -> .. ... ( ) [ ] { } , ; @`, the last of them the span suffix
of a type (D3.5, section 4). The lexer takes the longest match (`+%=` before `+%` before `+`).
It takes `...` before `..` before `.`. Only a C extern declaration uses `...` (D9.8).
`%` is never a prefix operator, so `a+%b` is unambiguously `a +% b`. `<<` and `>>` are single
tokens. Nesting of blocks, parentheses, brackets, braces and type suffixes deeper than 256 is a
compile error, so a recursive-descent compiler written in fort never needs an unbounded stack.
A function type is one nesting level, and its parameter list and its return type are inside that
level. One written type has one suffix count. Every suffix of the written type adds to it: the
suffixes in its groups and in the parameter and return types of each function type in it.
Sibling types add up, so a function type whose two parameter types carry 200 and 57 suffixes is
an error. A type in an array length is a written type of its own, with its own count (D2.11).

## 3. Declarations and mutability

### 3.1 Variable declarations (D7.1)

`Type name = init;` declares an immutable binding and `Type mut name = init;` a mutable one: the
marker before the name is always the binding's own storage (3.3). One declarator per declaration.
The initializer is mandatory; there is no definite-assignment analysis, and `= {}`
zero-initializes any aggregate, span, string or enum (5.11). A declaration is recognized as a
type-looking prefix followed by an identifier (`grammar.md`, Disambiguation). A name is in scope
from the end of its declaration to the end of the enclosing block.

```fort
i32 x;                    // error: declaration requires an initializer
i32 a = 1, b = 2;         // error: one declarator per declaration
i32 y = y;                // error: unknown name 'y'
```

### 3.2 Storage levels (D5.1, D5.2)

Everything is immutable unless marked `mut`: variables, parameters, the targets of pointers and
the elements of spans (D5.1). To say exactly what a `mut` covers, a declared type is read as a
chain of storage levels (D5.2). Level 0 is the binding's own storage. Each `*` and each `@`
suffix introduces one more level, the storage reached through that indirection, numbered from
the binding inward: level 1 is reached through the outermost indirection, level 2 through the
next, and so on. Because reference suffixes read inside-out (D3.6, section 4), the outermost
indirection is always the last reference suffix: of `node**` the last `*` (level 1 holds a
`node*`, level 2 a `node`), of `node*@` the `@` (level 1 holds `node*` elements, level 2 the
nodes), of `i32@@` the last `@`, and of `u8@*` the trailing `*` (level 1 holds the span header,
level 2 the bytes). Fixed arrays and structs add no level: their elements and fields share the
storage of the value that contains them. `string` has a single level, its characters never being
mutable, and so does `void*`. Every level has its own mutability bit; the type of `*p`, `p->f`
and `s[i]` is `p`'s or `s`'s chain from level 1 inward (D5.7). Each `*` and `@` also introduces a
*reference*, the pointer or span header stored at the level just outside the one the suffix
reaches; the outermost reference is stored in the binding. References, not levels, carry the
`own` mark of 3.9.

### 3.3 Placement of `mut` (D5.3)

A `mut` marks the storage of the type element it follows. After the base type it marks values of
that type (`node mut*` points to writable nodes, `u8 mut@` is a span of writable bytes); after a
`*` it marks the pointer that suffix introduces, that is, the storage holding it (`node* mut p`
is rebindable); after an `@` it marks the span header (`u8@ mut s`); after a fixed-array suffix
it marks the array, whose elements share its storage, so `i32[4] mut a` marks both and
`i32 mut[4]` is an error ("mark the array after its length"). Nothing precedes the base type: a
leading marker is an error ("write `node mut* p` or `node* mut p`"). Each storage level has
exactly one position, so a doubled marker does not parse. Parentheses group a complete type and
keep these positions (D3.6). `(i32) mut x` and `(i32 mut) x` both mark the binding, and
`((i32) mut) mut x` is a doubled marker. The
outermost position is the binding's own storage, so the `mut` in that position says
the binding is assignable, for `i32 mut x`, `node* mut p` and `u8@ mut s` alike.

| Declaration          | rebind `p = ...`  | write through `*p`, `p->f`, `p[i]` |
|----------------------|-------------------|------------------------------------|
| `i32 mut x`          | yes               | not applicable                     |
| `point mut q`        | yes (and fields)  | not applicable                     |
| `i32[4] mut a`       | yes (and elements)| not applicable                     |
| `node* p`            | no                | no                                 |
| `node* mut p`        | yes               | no                                 |
| `node mut* p`        | no                | yes                                |
| `node mut* mut p`    | yes               | yes                                |
| `i32@ s`             | no                | elements: no                       |
| `i32@ mut s`         | yes               | elements: no                       |
| `i32 mut@ s`         | no                | elements: yes                      |
| `node* mut@ t`       | no                | slots: yes, pointees: no           |
| `node mut*@ t`       | no                | slots: no, pointees: yes           |
| `node* mut* pp`      | no                | `*pp`: yes, `**pp`: no             |
| `node mut** pp`      | no                | `*pp`: no, `**pp`: yes             |
| `u8 mut@ mut* out`   | no                | `*out`: yes, bytes: yes            |
| `u8@ mut* out`       | no                | `*out`: yes, bytes: no             |
| `node*[4] mut t`     | yes (and slots)   | pointees: no                       |
| `string mut s`       | yes               | never                              |

This is C's east-const (`int const x`, `node const* p`, `node* const p`) with the default
inverted, and the same rule places `own` (3.9). Because reference suffixes read inside-out, the
binding's marker occupies the outermost type position in every declaration. Without parentheses
that position is next to the name. No combination is unspellable:
"writable target, fixed binding" is `node mut* p`, and "fixed target, rebindable binding" is
`node* mut p`.

```fort
node mut m = {};
node n = {};
node* p = &n;
node* mut q = &n;
node mut* mut r = &m;
p = &m;                   // error: cannot assign to immutable 'p'
q = &m;                   // ok
q->value = 1;             // error: cannot write through immutable pointer 'q'
r->value = 1;             // ok; the common cursor 'node mut* mut cur' can do both
mut node* bad = &m;       // error: nothing precedes the base type
fn read_file(string path, u8 mut@ own mut* out) bool { ... }  // the own slot *out and its bytes
fn peek(string path, u8@ mut* out) bool { ... }        // *out rebindable, bytes immutable
```

### 3.4 Dropping mutability (D5.4, D3.14)

Dropping mutability is one of the two implicit conversions, the other being the drop of `own`
in 3.9, and the two combine. It applies wherever a value meets an expected type: initialization,
assignment, argument passing and `return`. Level 0 of the receiving binding is unconstrained.
For a level `k >= 1`, mutability may be dropped only if every level from 1 to `k - 1` is
immutable in the target type. Adding mutability at any level requires `cast` (5.9).

```fort
node mut* mut@ own a = new(node mut*, 1);   // slots (level 1) and pointees (level 2) mutable
node*@ b = a;                       // ok: lends 'a', dropping own, level 1 and level 2
node* mut@ c = a;                   // error: cannot drop level 2 behind mutable level 1
```

The third line is refused because `c[0]` would be a mutable slot holding a `node*`, so
`node k = {}; c[0] = &k;` would store the address of the immutable `k`, and `a[0]->value = 1`
would then write to `k` through `a`, which still sees a mutable node. The check is a short
recursion over the two type chains and closes the C hole of converting `T**` to `const T**`.

### 3.5 Struct fields, parameters and return types (D5.5, D5.6)

A field's own storage is exactly as mutable as the struct value that contains it: level 0 of a
field comes from the access path, not from the field type. The outermost position of a field
type therefore never carries `mut`; the markers it does carry describe the levels behind the
field's indirections. A return type has no binding either, so its outermost position never
carries `mut` (D5.5). Parameters follow 3.3; in the outermost position `mut` makes the callee's
local copy assignable and is not part of the function's type (7.2). A field or a return type may
be an `own` reference, whose outermost position `own` may occupy even though `mut` may not
(`u8 mut@ own data;`, `fn alloc() node mut* own`); a struct with such a field is an owning
aggregate (D17.7, 3.9).

```fort
struct node {
    i32 value;
    node mut* next;       // ok: the node reached through 'next' is mutable
    node* mut prev;       // error: 'mut' on a field's own storage
    i32 mut count;        // error: 'mut' on a field's own storage
}
fn find() node mut* { ... }                 // ok: the caller may write through the result
fn find2() node* mut { ... }                // error: 'mut' on a return type's own storage
fn f() i32 mut { return 1; }                // error: 'mut' on a return type's own storage
fn h(node* p) void { p = p->next; }         // error: cannot assign to immutable parameter 'p'
fn k(node* mut p) void { p = p->next; }     // ok: level 0 of 'p' is mutable
```

### 3.6 Mutability of lvalues (D5.7, D6.7, D5.8, D5.9)

A variable or parameter is mutable when declared with a level-0 `mut`; `*p` and `p->f` when
level 1 of `p`'s type is `mut`; `e.f` and `e[i]` on a fixed array when `e` is mutable; `s[i]` on
a span when level 1 of `s`'s type is `mut`; `str[i]` on a string never; `.len` and `.ptr` are
never lvalues. Assignment, compound assignment, `++`, `--` and `&e` producing a `T mut*` require
a mutable lvalue; `move` and `del` do not (3.9). `&e` has type `T*` whose level 1 is the
mutability of `e` and whose deeper levels come from `e`'s type (D5.8); the pointer it yields is
never `own` (D17.3). `new(T)` returns `T mut* own` and `new(T, n)` returns `T mut@ own`
(D17.3). The model is shallow (D5.9): immutability of a variable never propagates through a
pointer or span it contains; the levels behind an indirection are fixed by the type.

```fort
node n = {};              // 'next' has type node mut* (struct above)
n.value = 1;              // error: cannot assign to field of immutable 'n'
n.next->value = 1;        // ok: level 1 of 'next' is mutable
i32 mut* p = &n.value;    // error: '&n.value' has type i32*, not i32 mut*
s[0] = 'x';               // error: string characters are immutable
s.len = 0;                // error: '.len' is not an lvalue
```

### 3.7 Module-level constants and globals (D7.10, D4.6)

At module level, `Type NAME = init;` is a compile-time constant: it lives in read-only memory, is
addressable, and is usable in array lengths and `case` labels. `Type mut g = init;` is a global
in writable memory. Both initializers must be constant expressions (D4.6) extended with `null`,
function names, `&` of a module-level declaration from any module, and struct or array literals
of those. No calls and no reads of `mut` globals are allowed, so there is no initialization
order. Top-level declarations are order-independent within a module: there are no forward
declarations; struct sizes and constant values are resolved lazily with cycle detection. Local
immutable variables are not constants. A constant lives in read-only memory, so `move` and `del`
of one are errors; an owning global, whose level 0 is `mut`, is emptied like a local (3.9).

```fort
i32 MAX = 64;
i32[MAX] table = {};              // ok: MAX is a constant
i32 mut counter = 0;
i32 START = counter;              // error: initializer reads mutable global 'counter'
i32 SIZE = compute();             // error: initializer calls a function
i32 A = B;                        // error: constant initializer cycle A -> B -> A
i32 B = A;
i32* PTR = &MAX;                  // ok
node* own ROOT = null;            // a constant: only the zero value is possible
node mut* own mut head = null;    // a global
fn f() void {
    i32 n = 3;
    i32[n] a = {};                // error: array length is not a constant expression
    del(ROOT);                    // error: cannot empty module-level constant 'ROOT'
    del(head);                    // ok
}
```

### 3.8 Scoping and shadowing (D7.9)

One namespace per module holds functions, structs, enums, constants, globals, externs and import
bindings; any collision is an error. Lookup goes from the innermost block outward, then the
module namespace, then the universe (section 8). A local or parameter may not reuse the name of
an enclosing local or parameter. It may shadow a module-level name (including an import binding)
or a universe name, which then becomes inaccessible in that scope; a module-level declaration
may shadow a universe name. Enum members live in their enum (`color.red`), not in the module
namespace. Sibling scopes may reuse names.

```fort
import std.io;
struct point { i32 x; i32 y; }
fn point() void { }               // error: 'point' is already declared in this module
fn f(i32 n) void {
    i32 n = 1;                    // error: 'n' shadows a parameter
    { i32 k = 1; }
    { i32 k = 2; }                // ok: sibling scopes
    i32 io = 0;                   // ok: the import binding 'io' is inaccessible below
    io.close(1);                  // error: 'io' is an i32, not a module
    i32 print = 0;                // ok: shadows the universe function in this scope
}
```

### 3.9 Ownership (D17.1-D17.8, D17.11, D17.14, D17.20)

A pointer, `void*`, span or `string` type may be qualified `own`. An `own` reference designates the
start of a live heap allocation, obtained from `new` (5.10) or `regrow` (8.2) or answered by an
`extern` whose signature says `own` (D17.13). `del` (8.2) frees an allocation of `new` or of
`regrow`, and a C function that takes the owner as `own` frees an allocation that C gave (D10.3).
`own` is part of the type, so `node* own`
and `node*` are different types (`type-system.md` section 8), and it is erased at run time. `own` on
a non-reference type or on a function-pointer type is an error; a struct or fixed array that
contains an `own` reference by value is an owning aggregate (below). Ownership is a typing
discipline, not a linear check: whether every allocation is freed exactly once is not tracked
(D17.14, D15), and the idiom is `defer del(x);` (6.6). The leak rule of D17.20 is the one
exception. It covers a named local of `own` reference type or of an owning aggregate type at the
end of its scope, or such a parameter or temporary at a `return`, that can hold an allocation in
itself or in an owner of its fixed storage. It also covers a `del` or an
`own` cast that frees an object whose owners can hold allocations (`memory-model.md` 2.5). A span
whose elements hold owners ends through `del(s, d)`, which moves each element into a drop
first (8.2, D17.9). An exit
of such a local, parameter or temporary that the compiler cannot prove is a compile error. The
compiler first reports each such `del` and `cast` that it cannot prove and accepts the program; a
later change makes each of them a compile error.

**Placement (D17.2).** An `own` follows a `*` or an `@` and marks the reference that suffix
introduces as owning its target; `string`, a reference without a suffix, takes it directly
(`string own name`). It precedes the `mut` of the same position (`node* own mut p`), never
follows a non-reference base type or a fixed-array suffix (`node own*` and `node*[4] own` are
errors, while `node* own[4] t` is four owning pointers), and nothing precedes the base type. An
`own` can also follow a grouped pointer, span or string: `(node*) own p` is `node* own p` (D3.6).
Each reference accepts at most one `own`, including across parentheses, so a doubled marker does
not parse. Inside `new(...)` an `own` follows only a `*`, at every group depth (D10.2). The
outermost reference is the
one the binding holds, so the `own` before the name says the binding owns what it refers to:
`node* own p` and `u8@ own buf` are what `del(p)` and `del(buf)` require. Each `own` marks one
reference only: in `node* mut@ own items` the span is owned and the pointers in it are borrowed,
so `del(items[i])` does not compile, which is the safe failure when the nodes belong to an arena.
The mutability of each level is spelled as in 3.3; `own` does not change it, and `del` or `move`
through an indirection needs that level mutable.

| Declaration                    | `del(x)` | `del(x[i])`, `del(*x)` | Reads as                    |
|--------------------------------|----------|------------------------|-----------------------------|
| `u8 mut@ own buf`              | yes      | no: not references     | owned, writable bytes       |
| `u8@ own data`                 | yes      | no                     | owned bytes, read-only here |
| `node mut* own n`              | yes      | no                     | owned writable node         |
| `node* own mut n`              | yes      | no                     | owned node, rebindable      |
| `node* mut@ own items`         | yes      | no: borrowed pointers  | owned span, borrowed nodes  |
| `node mut* own mut@ own kids`  | yes      | yes                    | owned span of owned nodes   |
| `node* own@ view`              | no       | no: slots immutable    | view of owned nodes         |
| `node* own mut@ v`             | no       | yes                    | mutable view of owned nodes |
| `u8 mut@ own mut* out`         | no       | `del(*out)`: yes       | pointer to an owned slot    |
| `string own name`              | yes      | no                     | owned characters            |


**Lending (D17.4).** `own X` converts implicitly to `X` wherever a value meets an expected type,
the same places as the drop of 3.4, and the two drops combine (`u8 mut@ own` to `u8@`). The
operands of `==`, `!=` and `?:` are lent as well, so `own` never blocks a comparison (5.2, 5.12).
The drop is monotone with the shape of 3.4: `own` may be dropped from a reference only if, in
the target type, no reference outside it is `own` and every level between the binding and the
storage holding that reference is immutable. `node mut* own mut@ own` converts to
`node mut* own mut@` (a view of the owned slots) and to `node*@`, but not to
`node mut* mut@ own`, whose nodes would belong to nobody once the span is freed, and not to
`node mut* mut@`, through which a borrowed pointer could be stored into a slot the source still
sees as owned. Adding
`own` requires `cast`. Lending never empties the source. The compiler does not track a lent value
that outlives the allocation: such a value points at dead storage, and each access through it has a
result of D10.9 (D17.14).

**Transfer (D17.5, D17.6).** Copying an `own` lvalue into an `own` place, that is a declaration's
initializer, an assignment target, an `own` parameter, an `own` field or element of a literal,
or a `return` operand that is not a bare local, requires `move(lv)`. `move` is a universe
function (8.2): it yields the operand's value and leaves the zero value (`null`, `{null, 0}`)
behind. An `own` rvalue, which is `new(...)`, a call result, `move(...)` or a `cast` to an `own`
type, flows into an `own` place directly. Emptying is not an assignment: the operand need not be
`mut`, and an immutable binding is still not assignable after the move. When the operand is
reached through an indirection (`*p`, `p->f`, `s[i]`), the level holding it must be mutable,
because the move changes storage that others can see; the fields and elements of a local value
count as the local. Moving a zero value yields a zero value. `del` empties its operand the same
way (8.2), and a store over an `own` value that the compiler cannot prove empty is a compile
error (6.1, D17.11).

**Temporaries must land (D17.8).** An `own` rvalue may only be bound to an `own` place, passed to an
`own` parameter, or `del`ed. Anything else is an error ("owning temporary would leak"), because
nothing could ever `del` it: converting or casting it to a non-`own` type
(`node mut* n = new(node);`, `println(str.dup(x))`, `cast(new(node), node*)`), taking a span of it
or taking its `.ptr` (`new(u8, 8)[..4]`, 5.6, 5.7), accessing a field of an owning aggregate rvalue
(`make_vec().data`), and discarding it as an expression statement (`move(x);`, `str.dup(s);`, 6.2).

**Returning and `defer` (D17.5, D7.8).** `return x` where `x` is a local variable or parameter
of `own` type is an implicit `move(x)`, performed before deferred code runs (6.6, 6.7). A
`defer del(x);` written right after the allocation therefore frees `x` on every path except the
one that hands it to the caller.

```fort
struct node { i32 value; node mut* next; }
fn take(node mut* own n) void { del(n); }     // takes ownership
fn look(node* n) void { println(n->value); }  // borrows
fn build() node mut* own {                    // fn fill(node mut* n) bool borrows too
    node mut* own n = new(node);
    defer del(n);                 // frees n on every path but the one that returns it
    if (!fill(n)) {
        return null;              // the deferred del(n) frees the node
    }
    return n;                     // implicit move: n is null when del(n) runs
}
fn demo() void {
    node mut* own a = build();    // ok: an own rvalue lands in an own place
    node mut* own b = a;          // error: copying own lvalue 'a' needs move(a)
    node mut* own c = move(a);    // ok: 'a' is now null
    node* v = c;                  // ok: lends; 'c' still owns the node
    look(c);                      // ok: lends
    take(c);                      // error: 'take' takes ownership; write move(c)
    take(move(c));                // ok: 'c' is null afterwards
    take(build());                // ok: the temporary lands in the own parameter
    node mut* d = build();        // error: owning temporary would leak; declare node mut* own
    look(build());                // error: owning temporary would leak
    node* own own e = null;       // error: a doubled marker does not parse
    own node* f = null;           // error: nothing precedes the base type
    i32 own g = 1;                // error: 'own' on a non-reference type
    point own h = {};             // error: 'own' on a struct; qualify a field instead
    fn (node*) void own i = look;  // error: 'own' on a function-pointer type
}
```

**Owning aggregates (D17.7).** A struct or fixed array that contains an `own` reference by
value, directly or through nested aggregates, is owning (`type-system.md` section 8). Copying
an owning lvalue into an owning place (initialization, assignment, a by-value parameter, a
literal element) requires `move`, which empties the whole value; returning a local owning value
is an implicit move; `del` of an aggregate is an error, because `del` is shallow. Functions
therefore take `vec*` or `vec mut*`, and a struct frees its own fields.

```fort
struct vec { i32 mut@ own data; u64 len; }
fn steal(node* own@ view, node mut* own mut@ slots, vec* v, vec mut* w) void {
    node* own a = move(view[0]);         // error: cannot move out of immutable slot 'view[0]'
    node mut* own b = move(slots[0]);    // ok: level 1 of 'slots' is mutable
    i32 mut@ own c = move(v->data);      // error: cannot move through immutable pointer 'v'
    i32 mut@ own d = move(w->data);      // ok
    vec local = {};
    i32 mut@ own e = move(local.data);   // ok: a field of a local counts as the local
    vec copy = local;                    // error: copying owning value 'local' needs move(local)
    vec taken = move(local);             // ok: 'local' is now all zero
    del(taken);                          // error: 'del' takes a reference, not an aggregate
    del(taken.data);                     // ok
}
```

## 4. Types, briefly

| Form        | Example             | Size     | Zero value  | `==`     | Decisions   |
|-------------|---------------------|----------|-------------|----------|-------------|
| integers    | `i8 i16 i32 i64`    | 1 2 4 8  | `0`         | yes      | D3.1        |
|             | `u8 u16 u32 u64`    | 1 2 4 8  | `0`         | yes      | D3.1        |
| floats      | `f32 f64`           | 4 8      | `0.0`       | IEEE     | D3.1, D6.12 |
| `bool`      | `true`, `false`     | 1        | `false`     | yes      | D3.3        |
| `char`      | `'a'`               | 1        | `'\0'`      | yes      | D3.2        |
| `void`      | return type, `void*`| -        | -           | -        | D3.1, D3.11 |
| fixed array | `i32[4]`            | N * elem | all zero    | no       | D3.4        |
| span       | `i32@`              | 16       | `{null, 0}` | no       | D3.5        |
| `string`    | `"abc"`             | 16       | `""`        | contents | D3.7        |
| struct      | `point`             | C layout | all zero    | no       | D3.8        |
| enum        | `color`             | 4        | `0`         | yes      | D3.9        |
| pointer     | `node*`, `void*`    | 8        | `null`      | identity | D3.11-D3.13 |
| function    | `fn (i32, i32) i32`  | 8        | `null`      | identity | D3.10       |

Alignment equals size for primitives; pointers, function pointers, spans and strings align to
8, arrays to their element and structs to their most-aligned field, with selected-target C layout
(D3.1, D3.8). `void` is not a value type (`void v = f();` is an error). Type suffixes (D3.6)
read as follows: a reference suffix, `*` or `@`, applies to everything to its left, so a sequence
of them reads inside-out (`node*@` is a span of pointers, `u8@*` a pointer to a span); fixed-
array suffixes form one group that reads outside-in like C (`i32[3][4]` is indexed `a[i][j]` with
`i < 3`, `j < 4`); reference suffixes before the group make arrays of references (`node*[16]` is
sixteen pointers, `node@[4]` four spans) and after it references to the whole array (`i32[4]*`
points to an `i32[4]`, `i32[4]@` is a span of `i32[4]`); and no array suffix may follow a
trailing reference suffix within one group (`i32[4]*[2]` does not parse). Parentheses group a
complete type, and the markers and suffixes after the `)` apply to it: `(i32[4]*)[2]` is two
pointers to arrays of four (D3.6). A struct field is the other spelling. Suffixes after an
unparenthesized function type apply to its return type (D3.10). Any pointer, `void*`, span or
`string` type may be
qualified `own` (3.9); the qualified type has the size, zero value and equality of the
unqualified one and is a distinct type (D17.1). Identity, layout, conversions and the full
constant rules are in `type-system.md`.

## 5. Expressions

### 5.1 Precedence (D6.1)

| Level | Operators                                                            | Assoc |
|-------|----------------------------------------------------------------------|-------|
| 1     | primary: `()` `[]` `.` `->` call, span, `cast`, `sizeof`, `new`, `$cfg`, literals | -  |
| 2     | unary `! ~ - * &`                                                    | right |
| 3     | `* / % *%`                                                           | left  |
| 4     | `+ - +% -%`                                                          | left  |
| 5     | `<< >>`                                                              | left  |
| 6     | `< <= > >=`                                                          | left  |
| 7     | `== !=`                                                              | left  |
| 8     | `&`                                                                  | left  |
| 9     | `^`                                                                  | left  |
| 10    | `\|`                                                                 | left  |
| 11    | `&&`                                                                 | left  |
| 12    | `\|\|`                                                               | left  |
| 13    | `?:`                                                                 | right |

Postfix binds tighter than prefix: `*p->f` is `*(p->f)` and `&a[i]` is `&(a[i])`. Assignment is
a statement (6.1). There is no comma operator and no unary `+`. Comparisons do not chain:
`a < b < c` parses but is a type error (`bool < T`).

### 5.2 Operand rules (D6.2, D3.2, D3.3, D3.9, D3.13, D6.12, D6.13, D11.1-D11.3)

| Operators        | Operands                                               | Result       |
|------------------|--------------------------------------------------------|--------------|
| `+ - * /`        | both the same integer type, or the same float type     | operand type |
| `% +% -% *%`     | both the same integer type                             | operand type |
| unary `-`        | a signed integer or a float                            | operand type |
| `& \| ^ ~`       | integers, same type                                    | operand type |
| `<< >>`          | left: any integer; right: any integer or untyped const | left type    |
| `< <= > >=`      | same type: integers, floats or `char`                  | `bool`       |
| `== !=`          | same type, from the equality list below                | `bool`       |
| `! && \|\|`      | `bool`                                                 | `bool`       |

Every mixed-type operation is an error: there is no promotion, not even for `u8` or `i8`. "Same
type" for comparison and `?:` operands means identical, mutability levels included (D3.12): the
implicit drop of 3.4 applies only to initialization, assignment, argument passing and `return`.
The `own` mark is the exception: the operands of `==`, `!=` and `?:` are lent first (D17.4), so
`n == m` compares a `node* own` with a `node*`, while an `own` rvalue operand is an error
(D17.8). Equality is defined on integers, floats, `bool`, `char`, enums, pointers (identity),
function pointers (identity) and `string` (contents: `len` then bytes, so the zero string equals
`""`); it is an error on structs, fixed arrays and spans. `>>` is arithmetic for signed and
logical for unsigned types; `<<` discards the bits shifted out and never checks for overflow,
so `1 << 31` on `i32` is `-2147483648` in both build modes; only the count is checked (below).
`char` supports only comparisons (ordered by unsigned byte value), `switch` and `cast`; `bool`
only `== != ! && ||` and `cast` to integers; enums only `== !=`, `switch` and `cast`, with no
ordering.

Integer overflow (D11.1): in checked builds, the default, `+ - *`, unary `-`, `++ --` and the
compound assignments trap on overflow for signed and unsigned types, and a shift count that is
negative or at least the operand width traps; in release builds (`fort --release`) overflow
wraps in two's complement and the count is taken modulo the width. Programs must not rely on
either behavior. `+% -% *%` wrap in both modes (5.12). Integer division (D6.13, D11.3): `/`
truncates toward zero and `%` takes the sign of the dividend, as on x86-64 and in C; division by
zero, `MIN / -1` and `MIN % -1` are runtime errors in every build mode, checked at every width.
Floats (D6.12) follow IEEE 754: `NaN != NaN`, `-0.0 == 0.0`, division by zero yields an infinity
or NaN and never traps; there are no infinity or NaN literals (`std.math` provides bit casts);
`% ++ -- ~ & | ^ << >>` are errors on floats.

```fort
// a: i32, b: i64, c: u32, d: f64, ch: char, t: bool
i64 s = a + b;            // error: mismatched operand types i32 and i64
u32 n = -c;               // error: unary '-' on unsigned type u32
f64 r = d % 2.0;          // error: '%' on float type f64
char nx = ch + 1;         // error: no arithmetic on char
bool lt = t < false;      // error: no ordering on bool
i32 q = 7 / 0;            // error: constant division by zero
i32 w = a / (a - 1);      // runtime error when a == 1: division by zero
i32 sh = a << b;          // ok: the count may have any integer type; the result is i32
bool same = n == m;       // ok: node* own n is lent for the comparison with node* m
bool nu = new(node) == null;  // error: owning temporary would leak
```

### 5.3 Untyped constants in context (D4.1-D4.5)

Integer, float and char literals, and constant expressions built from them, are untyped
constants. An untyped constant takes its type from context: the declared type of the variable
being initialized or assigned, the other operand of a binary operator, the parameter type, the
return type, the `case` operand type, or an index, span-bound or `new` count position, where
any integer type is accepted and a negative constant is a compile error. `cast` is not a
context: an untyped operand of `cast` first takes its default type, then converts (5.9). The
count operand of a shift is not a context for the left operand: in `u64 m = 1 << n;` the untyped
`1` takes `u64` from the declaration whatever the type of `n`. The conversion is checked at
compile time: an untyped integer may become any integer type it fits in or any float type; an
untyped float may become only a float type, even when integral; a char literal defaults to
`char` and may become any integer type; an integer literal never becomes `char`. Arithmetic
among untyped constants folds exactly (integers in `[-2^63, 2^64 - 1]`, floats as `f64`);
integer with integer stays an untyped integer, integer with float becomes an untyped float, and
`~c` is `-c - 1`. With no context at all, an untyped integer becomes `i32` if it fits, else
`i64`, else it is an error; an untyped float becomes `f64`; a char literal becomes `char`
(D4.5). The full rules are in `type-system.md`, section 10.

```fort
u8 b = 256;                       // error: constant 256 does not fit u8
u32 c = -1;                       // error: constant -1 does not fit u32
i32 d = 2.0;                      // error: untyped float in integer context
f64 e = 1 / 2;                    // 0.0: integer folding happens first
u8 g = 'a';                       // 97
char h = 65;                      // error: integer constant in char context; use cast
u32 m = ~0;                       // error: constant -1 does not fit u32 (write 0xFFFFFFFF)
i32 n = 1 << 40;                  // error: constant 1099511627776 does not fit i32
i32 o = cast(0x80000000, i32);    // -2147483648: default type i64, then cast
u64 w = 1 << sh;                  // ok: '1' takes u64 from the declaration, not from 'sh'
print(1 << sh);                   // ok: no context, so '1' is i32 and the result is i32
```

### 5.4 Evaluation order (D6.3)

Operands, call arguments, and struct and array literal fields are evaluated left to right; in a
call the callee expression is evaluated before its arguments. `&&`, `||` and `?:` evaluate only
what they need. For an assignment the target's address, including any index and its bounds
check, is computed before the right-hand side; a compound assignment computes the target once.
Temporaries live until the end of the enclosing statement. An aggregate literal reads every member
before the destination changes, so `s = pair{s.b, s.a}` swaps the two fields (D6.3, amended
2026-09-28). A store of an aggregate reads the whole source before it changes the destination
(D6.3, amended 2026-11-11). Two places can overlap in part, because two view casts of one pointer
can name them (D3.14). The destination then gets the bytes that the source held before the store:
for an `i32[4]` that holds `{1, 2, 3, 4}`, a copy of its elements 0 to 2 onto its elements 1 to 3
gives `{1, 1, 2, 3}`.
An index evaluates its base to determine its value or storage, then its index. A span or `string`
index reads a stored base header after the index. A span expression evaluates its base, then
evaluates its explicit lower and upper bounds in that order. It reads a stored span or
`string` base header after those bounds. An absent upper bound uses the length from that read.
A base rvalue keeps the header produced during base evaluation. The span or `string` operation
checks bounds after it reads the header (D6.3).

### 5.5 Lvalues, `&`, `*` and `null` (D6.7, D5.8, D3.10, D3.11, D10.4, D10.5)

Lvalues are: variables and parameters; module-level constants and globals (a constant is an
immutable lvalue: addressable and the operand of a span expression, never assignable); `*p`; `p->f`;
`e.f` where `e` is an lvalue; `e[i]` where `e` is an lvalue fixed array or any span or string
expression; and parenthesized lvalues. `.len` and `.ptr` are never lvalues. Field access and
indexing on an rvalue struct or array yield rvalues copied through a temporary. `&e` requires an
lvalue and yields `T*` with the mutability of 3.6, never `own` at its outermost reference (D17.3):
`&buf` for a `u8 mut@ own buf` is `u8 mut@ own mut*`, a borrowed pointer to an owned slot. `&f` for
a function `f` is an error, because a function name is already a value. `*p` requires a pointer type
other than `void*` or a function pointer and yields the pointee. There is no pointer arithmetic:
`p + 1`, `p++` and `p[i]` are errors (D10.4); the only ways to obtain a pointer are `null`, `&`,
`new`, `.ptr`, `cast`, a function name and calls, and only `new`, a `cast` to an `own` type and
calls yield `own` pointers (3.9). `null` is the zero pointer and function-pointer value (D10.5); it
has no type of its own: it takes its type from context and is an error where no pointer, `void*` or
function-pointer type is expected. `== null` and `!= null` are allowed on pointers, `void*` and
function pointers only; spans and strings compare `.len` or `.ptr`. Dereferencing `null` is the
runtime error `null dereference` in both build modes (D10.5, D10.6). It covers each place that goes
through a null pointer, `&p->f` included. A function can return the address of a local or a span of
a local array, and the compiler does not diagnose it: the local is in frame storage, and the result
points at dead storage after the return (D10.9, `memory-model.md` 8.2).

```fort
i32* a = &(x + 1);        // error: '&' requires an lvalue
i32* b = &point{1, 2}.x;  // error: '&' requires an lvalue
fn (i32) i32 c = &inc;     // error: '&' on a function; write 'inc'
i32 d = *vp;              // error: cannot dereference 'void*'
i32* e = p + 1;           // error: no pointer arithmetic
bool f = s == null;       // error: 'null' compared with a span; use 's.ptr == null'
print(null);              // error: 'null' needs a pointer-typed context
bool g = null == null;    // error: 'null' has no type of its own
node* own h = &n;         // error: '&' yields a borrowed pointer; cannot add own
```

### 5.6 Field access, `->`, `.len` and `.ptr` (D6.10, D3.4, D3.5, D3.7, D9.4)

`e.f` accesses a field of a struct value. `p->f` is `(*p).f` and is required for pointers: `.`
on a pointer is an error with a hint, and `->` on a non-pointer is an error; when `*p` is itself
a pointer, write `(*p)->f`. Through a pointer to a span or string, `->` also reaches the `.len`
and `.ptr` pseudo-fields (`out->len`); indexing through a pointer to an array or span is
written `(*p)[i]` (5.7). Qualified names also use `.`: `io.read_file(path)`,
`geom.point{1, 2}`, `color.red`, `m.color.red`. Read-only pseudo-fields: a fixed array has
`.len`, an untyped integer constant; a span has `.len` (`u64`) and `.ptr`, a pointer to the
element type carrying the element level's mutability (`i32*` for `i32@`, `i32 mut*` for
`i32 mut@`, `node* mut*` for `node* mut@`) and never `own` at its outermost reference
(`u8 mut*` for `u8 mut@ own`, `node mut* own mut*` for `node mut* own mut@ own`, D17.3); a
string has `.len` (`u64`) and `.ptr` (`char*`). A `.ptr` is legal only as it stands: as an
argument of an `extern fn`, which only a trusted module calls (D9.8), and as an operand of `==`
or `!=` (D3.5). No cast takes it, and `str.from_cstr` takes none: the `.ptr` of an empty span
names the byte after its object. `&s[0]` names the first element, with a check, and
`cast(&s[0], void*)` gives its address to a `void*`.
Fixed arrays have no `.ptr`. `.len` of any expression of fixed-array type is a constant
expression and its operand is not evaluated (`m[i].len` is `4` for `i32[3][4] m`); `.len` of
a span or string is not a constant expression.

```fort
i32 x = p.value;          // error: '.' on pointer 'p'; use '->'
i32 y = n->value;         // error: '->' on non-pointer 'n'; use '.'
i32* q = arr.ptr;         // error: fixed arrays have no '.ptr'
i32[s.len] b = {};        // error: '.len' of a span is not a constant expression
i32[arr.len] c = {};      // ok: '.len' of a fixed array is a constant
u8 mut* own d = buf.ptr;  // error: '.ptr' is a view; cannot add own
u8 mut* e = new(u8, 8).ptr;  // error: owning temporary would leak (D17.8)
```

### 5.7 Indexing and span expressions (D6.8, D6.9, D10.6, D10.7)

`e[i]`: `e` is a fixed array, span or string; `i` is any integer type or an untyped constant,
and a negative constant is a compile error (D4.1). Signed indices are sign-extended and unsigned
ones zero-extended, and one unsigned comparison against the length catches negatives. Every
index is bounds-checked in every build mode, and the compiler has no option that removes the check
(D10.6). Out of range is a runtime error
(`index 5 out of range for length 3`, `memory-model.md` section 6); a constant index out of
range for a fixed array is a compile error. Indexing a string yields `char`. Pointers cannot be
indexed, not even pointers to arrays: write `(*p)[i]`.

`e[lo..hi]`, `e[lo..]`, `e[..hi]`, `e[..]`: `e` is a fixed array (lvalue only), a span or a
string; the bounds are any integer type or untyped constants (a negative constant is a compile
error); a missing `lo` is 0 and a missing `hi` is the length. The result is a span, or a
`string` for a string operand, whose element mutability is that of `e`'s elements. It is always
a view: never `own` at its outermost reference, while `own` marks inside the element type stay
(`kids[1..]` on a `node mut* own mut@ own kids` is `node mut* own mut@`) (D17.3). The runtime
check is `0 <= lo <= hi <= len` relative to the operand, not the original allocation; the result
may be empty. `p[lo..hi]` on a `T*` or `T mut*` gives a `T@` or `T mut@` with no check.
Only `std.str.from_cstr`, `std.rt.args_init` and the standard-root definition of
`std.sys.copy_environment` can use this form (D6.9).
A range beyond the object is a case of the trusted premise (D10.7). Only the
two-bound form exists for pointers: `p[lo..]`, `p[..hi]` and `p[..]`
are errors because a pointer has no length (D10.4). No span can be taken of a `void*`.

```fort
i32[4] a = {1, 2, 3, 4};
i32 x = a[4];             // error: index 4 out of range for i32[4]
i32 w = a[-1];            // error: negative constant index
i32 y = a[i];             // runtime error when i >= 4
i32 mut@ s = a[1..3];     // error: cannot add mutability; 'a' is immutable
i32@ t = a[1..3];         // {2, 3}
i32@ u = t[1..2];         // {3}: bounds are relative to t
i32@ own o = t[..];       // error: taking a span yields a view; cannot add own
u8 mut@ k = new(u8, 8)[..4];  // error: owning temporary would leak (D17.8)
i32@ v = t[2..1];         // runtime error: span bounds 2..1 out of range for length 2
i32 z = p[0];             // error: pointers cannot be indexed
i32@ f = p[0..n];         // ok: unchecked view of n elements at p
i32@ h = p[0..];          // error: a pointer has no length
i32@ g = vp[0..n];        // error: cannot take a span of a 'void*'
```

### 5.8 Calls (D6.11, D8.2)

Arguments are matched by position and must convert to the parameter types (only the drops of
3.4 and 3.9 and the untyped-constant conversion of 5.3 apply). An `own` parameter takes
ownership of its argument (D6.11, D17.5): an `own` lvalue argument is written `move(x)` and an
`own` rvalue passes as it is; an `own` argument to a non-`own` parameter is lent, unless it is
an rvalue, which would leak (D17.8). Fort functions have no defaults, named arguments,
overloading or variable tails. A C extern with `...` accepts arguments after its fixed prefix
(D9.8). A function name, a function-pointer-typed expression and a
qualified name `mod.f` are callable; a call of a null function pointer is the runtime error
`null call` in both build modes (D3.10, D10.6). A
call statement to a `noreturn` function is a terminating statement (7.3). Arguments and results
are passed by value (7.1).

```fort
add(1);                   // error: 'add' takes 2 arguments, 1 given
add(1, 2.0);              // error: untyped float for parameter 'b' of type i32
i32 t = table[i](3);      // ok: index, then call
// fn take(node mut* own n) void; fn look(node* n) void; node mut* own n
take(n);                  // error: 'take' takes ownership of 'n'; write move(n)
take(move(n));            // ok: 'n' is null afterwards
take(new(node));          // ok: the temporary lands in the own parameter
look(n);                  // ok: lends 'n'
look(new(node));          // error: owning temporary would leak
```

### 5.9 `cast` (D6.4, D3.14, D4.4, D10.7, D17.3, D17.12)

`cast(expr, Type)` is the only explicit conversion; it is a keyword form so the parser never has
to guess whether a parenthesized name is a type, and it never traps. Allowed:

- integer to integer: widening sign- or zero-extends by the source's signedness, narrowing
  truncates, a same-width sign change reinterprets the bits;
- integer to float: round to nearest; float to integer: truncate toward zero, saturate at the
  target's range, NaN becomes 0; float to float;
- `bool` to integer (0 or 1); `char` to and from any integer type; enum to and from any integer
  type (integer to enum is unchecked);
- a typed pointer to a typed pointer whose pointee is no larger; any pointer to `void*`; a
  `void*` to `void*`; a pointer or a `void*` to `u64`; a function pointer to `void*`. No cast
  takes an integer to a pointer or a `void*`, no cast takes a `void*` to a typed pointer or a
  function pointer type, and no cast makes the pointee larger (D3.14), so `cast(a, i32*)` for a
  `u64 a` and `cast(v, holder*)` for a `void* v` are errors. A cast never adds `mut`, so the
  storage a pointer reaches is writable through the result only where the source says so. In any
  view, each marked pointer place of the target sits where the source holds a pointer place of the
  same type, and each other pointer place of the target sits where the source holds one of the
  same type or of a type with more marks (D3.14). A place carries a mark when it is a function
  pointer or marks a reference `mut` or `own`. A type that it reaches can carry the mark too. An
  argument of an `extern fn` follows each of these rules;
- among `string`, `char@`, `u8@`, `char mut@` and `u8 mut@`, and their `own` forms, where
  the result is `own` exactly when the target spells it: `cast(move(buf), string own)` for a
  `u8 mut@ own buf`, and `cast(buf, string)` lends a view (D17.12); `T mut@` to `T@`;
  identity. The bytes of a `string` are immutable, so `cast(s, u8 mut@)` is an error like every
  other cast that adds `mut`. A `mut` in the outermost position of a cast target is an error, a
  cast result having no binding (`cast(s, u8@ mut)`); the markers a target does carry name the
  levels behind its indirections;
- carrying `own` to a target that says `own` at the same levels as the source: a cast never
  adds `own`, from any source (D3.14). `cast(p, u8 mut* own)` for a `u8 mut* p` is an error,
  and so is `cast(line[0..n], char mut@ own)`, because a span expression is a view. C memory is
  owned only where its `extern` says `own` (D17.13);
- dropping `own` at any level: a no-op wherever 3.9 already converts, and the escape where the
  monotone rule of 3.9 refuses the implicit form, behind read-only levels. At the first level that
  its result marks `mut`, a cast must keep each pointer place of its source with its exact type,
  as an argument of an `extern fn` too (D3.14). So `node mut* own mut@ own` to
  `node mut* mut@` is an error, as its implicit form is. In a read-only view the cast keeps each
  pointer place that carries a mark with its exact type too, so `node mut* own mut@ own` to
  `node mut*@` is an error, although its implicit form lends.

Forbidden: integer to `bool`; any other span-to-span cast (the element type of a span never changes,
because `len` counts elements); pointer to span; struct or array casts. An untyped constant operand
first takes its default type (D4.5) and then converts with the semantics above, so
`cast(0x80000000, i32)` is `-2147483648` and `cast(-1, u32)` is `4294967295`. `null` is not a valid
operand, because it has no type of its own (D10.5). There is no strict aliasing: reading an object
through a pointer of another type, as in `*cast(&x, u64*)` for an `f64 x`, is defined. A pointer
that a cast makes reaches only the storage of an address that its operand derives from, inside
that object, because no cast makes a pointer from an integer, gives a type to a `void*` or makes
the pointee larger (D3.14, D10.7). The result of
a cast is `own` exactly when its target type says `own` (D3.14): an `own` source cast to a non-`own`
target lends, so the result is a view; a non-`own` source cast to an `own` target is an error,
because a cast never adds `own`; and an `own` lvalue cast to an `own` target is a copy into an `own`
place, which must be written `cast(move(x), ...)` (D17.5), so that the bytes keep one owner. A
`cast` to an `own` type yields an `own` rvalue, which must land (3.9), and a cast that drops `own`
from an `own` rvalue is refused (D17.8).

```fort
import extern;  // a trusted module (D9.8); rows omitted
bool b = cast(1, bool);            // error: cannot cast integer to bool; write '1 != 0'
u32@ u = cast(s, u32@);          // error: cannot cast i32@ to u32@
i32@ v = cast(p, i32@);          // error: cannot cast pointer to span; use 'p[0..n]'
point q = cast(r, point);          // error: cannot cast to struct type point
i32 mut* w = cast(cp, i32 mut*);   // error unless cp is a mut pointer: no cast adds mut
i32 c = cast('a', i32) - '0';      // 49
u8 t = cast(300, u8);              // 44: 300 is i32, then truncated
u8 mut* own m = cast(move(o), u8 mut* own);   // ok for a u8 mut* own o: own to own, o is null
u8 mut* own a2 = cast(c_alloc(64), u8 mut* own);      // ok: extern fn c_alloc(u64) void mut* own
u8 mut* own a3 = cast(c_view(64), u8 mut* own);       // error: extern fn c_view(u64) void mut*
string own s1 = cast(move(buf), string own);          // ok: the target says own; 'buf' is emptied
string own s2 = cast(buf, string own);                // error: copying own lvalue 'buf' needs move
string s5 = cast(buf, string);                        // ok: lends a view; 'buf' still owns it
string s3 = cast(new(u8, 4), string);                 // error: owning temporary would leak
string own s4 = cast("abc", string own);              // error: a cast never adds own (D3.14)
```

### 5.10 `sizeof` and `new` (D3.15, D10.2, D17.3, D17.8)

`sizeof(Type)` takes a type only and yields an untyped integer constant: 1 for `bool`, `char`,
`i8` and `u8`; the declared width for the other primitives; 8 for pointers and function
pointers; 16 for spans and `string`; 4 for enums; `N * sizeof(T)` for `T[N]`; the padded size
for structs. `sizeof(void)` and `sizeof(expr)` are errors, and there is no `alignof`.

`new(T)` returns `T mut* own` to one zero-initialized `T`, for every `T` including an array
(`new(i32[4])` is an `i32[4] mut* own`). `new(T, n)` returns `T mut@ own` of `n` zero-initialized
elements, where `n` is any integer type or an untyped constant, so the count is an argument and
never part of the type; the brackets inside `new(...)` are fixed-array dimensions of the element
(`new(i32[4], n)` is an `i32[4] mut@ own` of `n` rows) (D10.2, D17.3). A negative constant `n` is
a compile error (D4.1); a negative `n` at run time, a size that overflows, or allocation failure
is a runtime error; `n == 0` is allowed and yields a span with a non-null pointer. An `own` is
written inside `new(...)` only after a `*` of the element type, and a `mut` in every position of
the element type but the outermost one, which `new` fills with the storage it allocates: the
result is owned and writable there, and it is the written type below it, so the element type of
the result is the element type written. `new(node*)` allocates one pointer slot and yields
`node* mut* own`, `new(node mut*, n)` yields `node mut* mut@ own`, and `new(node mut* own, n)`
yields `node mut* own mut@ own`, an owned span of owned pointers whose slots are all `null`
(D10.2, D17.3); nothing precedes the base type
there either (`grammar.md` section 6). `new(T{...})`, `new(T@)` and `new(void)` are errors. The
result is an `own` rvalue and must land in an `own` place (3.9): `point* q = new(point);` is an
error, not a conversion. Heap storage is freed only by `del` and by `regrow`, which releases the
old storage of its span (8.2).

```fort
u64 a = sizeof(x);                     // error: 'sizeof' takes a type
u64 b = sizeof(void);                  // error: 'sizeof(void)'
point mut* own p = new(point{1, 2});   // error: 'new' takes a type; assign after allocation
i32 mut@ own s = new(i32@, 4);         // error: a span header is not an element type
i32 mut@ own t = new(i32, n);          // ok; runtime error if n < 0
i32 mut@ own u = new(i32, -1);         // error: negative constant count
i32[4] mut* own r4 = new(i32[4]);      // ok: one array object, not a span
node* mut* own pp = new(node*);        // ok: one zeroed pointer slot (D10.2)
node mut* mut* own pm = new(node mut*); // ok: the slot reaches a writable node
node mut* mut* own pn = new(node* mut);   // error: the outermost position is 'new''s
node mut* own mut@ own k = new(node mut* own, 4);  // ok: four null slots, each an owned node*
node mut* own mut@ own k2 = new(own node*, 4);  // error: nothing precedes the base type
point mut* own q = new(point);         // ok
point* r = new(point);                 // error: owning temporary would leak; write point mut* own
point* own w = new(point);             // ok: drops mut, keeps own
w->x = 1;                              // error: cannot write through immutable pointer 'w'
```

### 5.11 Struct and array literals (D6.5, D17.5)

`point{1, 2}` is positional: every field, in declaration order. `point{.x = 1, .y = 2}` is
designated: any order, omitted fields zeroed, no mixing with positional, no duplicates;
designators apply to structs only. `point{}` is all-zero; qualified names work
(`geom.point{1, 2}`). Typed array literals `i32[3]{1, 2, 3}` have exactly `N` elements or are
`{}`; further dimensions nest braces (`i32[2][2]{{1, 2}, {3, 4}}`). A bare `{...}` is allowed
only as the initializer of a declaration (local, module-level or `for` init) whose type is a
struct or fixed array, and nested inside another literal; `= {}` zero-initializes any aggregate,
span, string or enum. Bare braces are not expressions: they cannot follow `=` in an assignment or
appear as an argument or `return` operand. Trailing commas are allowed in brace lists and enum
bodies, not in parameter or argument lists. Literals are rvalues; a literal whose leaves are
constant expressions is a constant expression. `IDENT {` is never a block, because every
control-flow condition is parenthesized and every body is braced. An `own` field or element of a
literal is an `own` place (D17.5): an `own` lvalue leaf must be written `move(x)`, and an `own`
rvalue leaf flows in directly. A literal is never itself `own`: `string own s = "";` is an error,
because a string literal is borrowed, and the empty owned string or span is `{}`.

```fort
point a = {1, 2};                 // ok
point b = point{.y = 2};          // ok: x is 0
point c = point{1};               // error: positional literal needs every field (2)
point d = point{.x = 1, 2};       // error: cannot mix designated and positional
point e = point{.x = 1, .x = 2};  // error: duplicate field 'x'
i32[3] f = {1, 2};                // error: array literal for i32[3] needs 3 elements
i32 h = {};                       // error: '{}' initializes aggregates, spans, strings, enums
i32@ s = {};                     // ok: the zero span
color m = {};                     // ok: holds 0, even if no member has that value
node* k = {};                     // error: '{}' does not initialize a pointer; use null
line l = {{0, 0}, {1, 1}};        // ok: nested bare literals
n = {3, 4};                       // error: bare braces are not an expression; write point{3, 4}
draw({1, 2});                     // error: bare braces are not an expression
// struct vec { i32 mut@ own data; u64 len; }   i32 mut@ own buf
vec v = vec{.data = buf, .len = 0};           // error: copying own lvalue 'buf' needs move(buf)
vec w = vec{.data = move(buf), .len = 0};     // ok
vec u = vec{.data = new(i32, 8), .len = 0};   // ok: an own rvalue lands in the own field
u8 mut@ own z = {};              // ok: the zero span, owned and empty
string own e = "";                // error: a literal is not owned; write {}
```

### 5.12 Conditional and wrapping operators (D6.6, D11.2, D16, D17.4)

`c ? a : b` requires a `bool` condition and two operands of one type, identical down to the
mutability levels (the implicit drop of 3.4 does not apply, D6.2); an untyped constant operand
adopts the other operand's type. The operands are lent (D17.4): an `own` lvalue operand
contributes its type without `own`, and the result is `own` only when both operands are `own`
rvalues or `null` (D6.2), so that the chosen temporary lands; an `own` rvalue paired with a lent
operand would leak and is an error (D17.8). It is right-associative and evaluates only the
chosen operand. `+% -% *%` and `+%= -%= *%=` are integer-only and wrap in two's complement in both
build modes, so hashes, checksums and counters can be written once and behave identically in
checked and release builds; `/`, `%` and the shifts have no wrapping form. Unsigned subtraction
traps in checked mode (`s.len - 1` on an empty span): test first, or use `-%` when wrapping is
intended.

```fort
i32 y = n ? 1 : 2;                // error: condition must be bool
f64 z = flag ? x : 2.5;           // error: 2.5 cannot take the type i32 of 'x'
node* w = flag ? p : q;           // error: node mut* and node* differ (cast or copy first)
node* v = flag ? a : b;           // ok: node* own a and node* own b are lent
node mut* own n = flag ? new(node) : null;   // ok: both operands are own rvalues or null
node mut* own m = flag ? new(node) : a;      // error: owning temporary would leak; 'a' is lent
u32 mut h = 2166136261;
h = h *% 16777619;                // ok in both modes
u32 t = h *% 1.5;                 // error: wrapping operators are integer-only
```

### 5.13 Compile-time configuration (D21.1)

`$cfg(name)` returns the string value for one configuration key. The key is not a declaration.
An absent key is a compile error. An empty configured value returns `""`.

```fort
string TARGET_OS = $cfg(target_os);
string MODE = $cfg(mode);
```

### 5.14 Compile-time selection (D21.2)

`$if` selects declarations at module level and statements inside a function. Its condition uses
the ordinary expression grammar. The condition must be a selection constant expression of type
`bool`. `else $if` selects the first true branch. A final `else` supplies the last branch.
One chain can contain at most 256 conditions. The compiler reports the 257th `$if`.

A condition can use literals, `$cfg`, fixed-array `.len`, and unconditional immutable declarations
from the same module. Such a declaration must have an unqualified primitive type or plain
`string`. It can depend only on the same inputs and on other such declarations. Operators use
their ordinary constant rules. Pointer, reference, array, and enum values are not available.
Imported declarations, conditional declarations, and run-time values are also not available. The
selector resolves only declarations that a condition reaches. It resolves them lazily and does not
use source order. A reached cycle reports once, at the reference that closes the cycle. `&&`, `||`,
and `?:` do not evaluate an operand that the result does not select.

`sizeof` is not available in a condition, and the rule is syntactic. The selector reads each
condition of a chain before it evaluates the chain. It reports `'sizeof' is not available in a
$if condition` at the first `sizeof` of a condition, also in an operand that `&&`, `||`, or `?:`
does not select. It reports the same text at the first `sizeof` of a reached declaration's
initializer, and of an array length that a fixed-array `.len` evaluates. Use the target keys of
`$cfg` (5.13) for the facts about the target.

```fort
$if (true || sizeof(i32) == 4) {      // error: 'sizeof' is not available in a $if condition
    i32 WORD = 4;
}
```

```fort
string OS = $cfg(target_os);

$if (OS == "macos") {
    fn platform_value() i32 { return 1; }
} else {
    fn platform_value() i32 { return 2; }
}
```

The parser reads all branches. Later passes inspect only the selected branch. The selector does
not evaluate a nested `$if` in an inactive branch. An inactive branch adds no name, semantic
diagnostic, index item, data, function, or instruction.

## 6. Statements

A block is `{ statement* }`; every `if`, loop and `switch` body is a block.

### 6.1 Assignment (D7.2, D5.7, D6.3, D17.5, D17.11)

The assignment statements are `lv = e;`, the compound forms `lv op= e;` for `op` among
`+ - * / % +% -% *% & | ^ << >>`, and `lv++;` and `lv--;`. `lv` must be a mutable lvalue (3.6).
In `lv = e;` the value `e` converts to the type of `lv`. `lv op= e` has the operand rules and
overflow behavior of `lv op e` and evaluates `lv` once. `++` and `--` add or subtract 1 with the
checks of `+` and `-` and are allowed on integer types only: they are errors on floats, `char`
and pointers. Assignment is a statement, not an expression: `a = b = c;` and `if (x = 5)` do not
parse. This removes the "assignment where a comparison was meant" bug class, and no rule is
needed for the value of an assignment.

When `lv` has an `own` reference type, `e` must be an `own` rvalue or `move(x)` (3.9). The store
is legal only when the compiler proves, inside the function, that `lv` holds the zero value at
the store, because the old allocation would leak (D17.11). Otherwise it is a compile error at the
`=` token, `overwriting owned value: cannot prove '<place>' is empty here`, in every build mode.
The compiler tests the store after it evaluates `e`. `del` and `move` leave zero behind, so for
locals `v`, `a` and `b`, `del(v.data); v.data = new(...)` and `a = move(b)` after `move(a)` pass.
When `lv` has an owning aggregate type, the store needs each `own` reference in the fixed storage
of `lv` empty (D17.11). The compiler reports such a store that it cannot prove, and a later change
makes it a compile error.

```fort
i32 x = 1;
x = 2;                    // error: cannot assign to immutable 'x'
i32 mut y = 1;
y = y++ + 1;              // error: '++' is a statement, not an expression
if (y = 5) { }            // error: assignment is not an expression
a[i] = f();               // a[i] is addressed and bounds-checked before f() runs
d++;                      // error: '++' on float type f64
node mut* own mut h = null;
h = new(node);            // ok: 'h' was null
h = new(node);            // error: overwriting owned value
h = k;                    // error: copying own lvalue 'k' needs move(k)
del(h);
h = move(k);              // ok: 'h' was emptied by del
```

### 6.2 Expression statements, blocks, `if`, `while`, `do` (D7.3, D7.4, D7.5, D17.8)

An expression statement is a call whose result, if any, is discarded, unless the result has an
owning type, which nothing could then free (D17.8); any other expression as a statement is an
error, as is the empty statement `;`. A bare block `{ ... }` is a statement and
a scope. `if (cond) { } else if (cond) { } else { }` takes parenthesized `bool` conditions, and
braces are mandatory on every branch, which removes the dangling-`else` and "goto fail" bug
classes. `while (cond) { }` and `do { } while (cond);` take a `bool` condition; in `do`,
variables declared in the body are not visible in the condition.

```fort
compute(x);               // ok: result discarded
str.dup(s);               // error: owning temporary would leak; bind it or del it
a * b;                    // error: expression statement must be a call
point{1, 2};              // error: expression statement must be a call
;                         // error: empty statement
if (n) { }                // error: condition must be bool; write n != 0
if (ok) return;           // error: expected '{'
do {
    i32 c = next();
} while (c != 0);         // error: unknown name 'c'
```

### 6.3 `for` (D7.5, D16)

`for (init; cond; step) { }`: `init` is one declaration, an assignment, a call, or empty;
`cond` is `bool` or empty, which means `true`; `step` is an assignment, `++`, `--`, a call, or
empty. `for (;;)` is legal. A variable declared in `init` is scoped to the loop and must be
declared `mut` to be stepped, like any other variable; there is no exception for induction
variables. `continue` runs `step`. Span and string lengths are `u64` and nothing converts
implicitly, so a loop over a span declares a `u64` counter.

```fort
for (i32 mut i = 0; i < n; i++) { }        // ok
for (i32 i = 0; i < n; i++) { }            // error: cannot modify immutable 'i'
for (u64 mut i = 0; i < s.len; i++) { }    // ok
for (i32 mut i = 0; i < s.len; i++) { }    // error: mismatched types i32 and u64
for (i = 0; i < n; i += 2) { }             // ok when 'i' is an enclosing mutable variable
for (;;) { break; }                        // ok
```

### 6.4 Range `for` (D7.5, D17.10)

`for (T x : coll) { }` and `for (T mut x : coll) { }`: `coll` is a fixed array, span or string
expression, evaluated once before the first iteration. The loop reads a span or string header
once at entry, including its pointer and length. A fixed array that owns nothing is
evaluated as a value, so the loop iterates over a copy. `x` is a fresh copy of each element in
order, taken at the start of its iteration. `T` is the element type (`char` for a string); `mut`
makes the copy assignable without affecting the collection. The loop lends its collection
(D17.10): an owning span, owning string, or owning fixed array lends its storage
and never moves its storage. A span or string lends through a header copy without its outermost
`own`. The checker refuses `del`, assignment, and `move` of the collection or containing storage
inside the body, including operations through aliases. The checker permits a fort call or another
ownership operation only when it proves that the operation preserves the collection storage.
Element writes remain legal if they do not invalidate the collection storage.
A loop that changes its collection storage uses `while`.
`T` is the element type without its outermost `own`, and an `own` range variable is an error.
Moving an element out is explicit,
`move(kids[i])` in an index loop. A range over elements that are owning aggregates (3.9) is an
error, since the copy could not be made without `move`; iterate by index and take `&a[i]`.
`break` and `continue` work as in other loops.

```fort
i32[3] a = {1, 2, 3};
for (i32 v : a) { print(v); }          // 123
for (char c : "hi") { print(c); }      // hi
for (i64 v : a) { }                    // error: element type is i32, not i64
for (i32 mut v : a) { v = 0; }         // ok: modifies the copy only
for (i32 v : p) { }                    // error: cannot iterate a pointer; span it first
// node mut* own mut@ own kids; vec[4] vecs (struct vec has an own field)
for (node mut* c : kids) { c->value = 0; }     // ok: lends each node
for (node mut* own c : kids) { }               // error: a range variable cannot be own
for (u64 mut i = 0; i < kids.len; i++) {
    take(move(kids[i]));                       // ok: moving out is explicit
}
for (vec v : vecs) { }                         // error: elements are owning; iterate by index
```

### 6.5 `switch`, `break` and `continue` (D7.6, D7.7, D15, D16)

`switch (e) { case a, b: ... default: ... }`:

- `e` has an integer, `char` or enum type; not `bool`, `string` or a pointer. An untyped
  constant operand takes its default type (D4.5).
- Each label is a constant expression convertible to `e`'s type; duplicate values after
  evaluation are an error. At most one `default`, in any position.
- Each case body is an implicit block scope with an implicit `break` at its end; there is no
  fallthrough. An empty case body does nothing; `case a, b:` shares one body.
- `break` inside a case exits the `switch`. Inside a loop, `break` in a `switch` therefore exits
  the `switch`, not the loop (C semantics). `continue` targets the enclosing loop.
- A `switch` over an enum with no `default` must list every member (D7.7), so that adding a
  member finds every `switch` that needs updating. Listing every member is not covering every
  value: a zeroed enum holds 0 whether or not 0 is a member and an integer casts to an enum
  unchecked (D3.9), so the compiler gives such a `switch` a `default` of its own that reports a
  runtime error, `enum value 0 is not a member of level`, and aborts (D7.7, D11.4). No build mode
  and no option of the compiler removes it (D10.6).

`break;` exits the innermost enclosing loop or `switch`; `continue;` continues the innermost
enclosing loop, running `step` in a `for`. Outside a loop or `switch` they are errors. There is
no labeled `break`; use a flag or a helper function.

```fort
enum color { red, green, blue }
switch (c) {
    case color.red:
        handle_red();
}                                   // error: switch over color does not handle green, blue
switch (n) {
    case 1:
        i32 k = 2;                  // scoped to this case
    case 1 + 0:                     // error: duplicate case value 1
    case 'a':                       // ok: 97 (char literal in integer context)
    case k:                         // error: unknown name 'k'
    default:
}
switch (ch) {
    case 65:                        // error: integer constant in char context; write 'A'
}
switch (s) { }                      // error: cannot switch on string
switch (flag) { }                   // error: cannot switch on bool
fn f() void {
    break;                          // error: 'break' outside a loop or switch
}
```

### 6.6 `defer` (D7.8, D11.4, D16, D17.5)

`defer` is followed by an assignment, a `++`/`--` statement, a call statement, or a block.

- The deferred code runs when the enclosing block is exited by any path: falling off the end,
  `return`, `break` or `continue`. A loop body is a block, so a `defer` in it runs at the end of
  every iteration, before `step`; a `case` body is a block too.
- The set of deferred statements that run at an exit is static: those textually before the exit
  in each exited block, innermost block first, in reverse textual order within a block.
- Nothing is captured at `defer` time; the statement is ordinary code executed at exit, so after
  `defer del(p);` a later `del(p); p = move(q);` makes the exit free `q`.
- `return e` evaluates `e` before deferred code runs, so deferred code cannot change the returned
  value. `return x` of an `own` local or parameter is an implicit move that empties `x` first
  (6.7), so `defer del(x);` frees `x` on every path except the one that hands it to the caller
  (D17.5); the `build` function in 3.9 is the pattern.
- `return` may not appear inside deferred code, and `defer` may not appear at module level.
- `break` and `continue` may appear inside deferred code, and bind to the innermost loop or
  `switch` written inside that deferred code (6.5): the loop or `switch` around the `defer`
  is out of reach, since the deferred code is the expansion of an exit of it. With no such
  construct inside it, a `break` or a `continue` there is the same error it is anywhere else.
- Runtime errors, including `panic` and a failed `assert`, abort without running deferred code
  (D11.4). A `noreturn` call never exits the block, so nothing deferred runs.

```fort
fn demo() void {
    defer println("A");
    {
        defer println("B");
        println("C");
    }
    for (i32 mut i = 0; i < 2; i++) {
        defer println("D", i);
        if (i == 1) {
            break;
        }
        println("E", i);
    }
    defer println("F");
    println("G");
}
// prints, one per line: C B E0 D0 D1 G F A
```

The inner block exits after `C` and runs `B`. Each loop iteration exits its body block and runs
that iteration's `D`; in the second iteration `break` exits the body before `E1`, and `D1` still
runs because the `defer` is textually before the `break`. Falling off the end of the function
runs the function block's deferred statements in reverse order: `F`, then `A`.

```fort
fn g() i32 {
    i32 mut x = 1;
    defer x = 2;
    return x;                 // returns 1: 'x' is read before the deferred assignment
}
fn h(i32 mut* p) void {
    defer return;             // error: 'return' inside deferred code
    defer i32 t = 1;          // error: 'defer' takes an assignment, ++/--, call or block
    defer { *p = 0; }         // ok
}
fn k() void {
    while (true) {
        defer { break; }      // error: 'break' outside a loop or switch
    }
    for (i32 mut i = 0; i < 2; i++) {
        defer {
            for (i32 mut n = 0; n < 3; n++) {
                if (n == 1) {
                    break;    // ok: leaves the `for` written inside the deferred block
                }
            }
        }
    }
}
fn slurp(i32 fd) u8 mut@ own {
    u8 mut@ own buf = new(u8, 4096);
    defer del(buf);           // a no-op on the returning path, a free on every other
    if (io.read(fd, buf) < 0) {
        panic("read failed"); // aborts: deferred code does not run
    }
    return buf;               // implicit move: buf is {null, 0} when del(buf) runs
}
defer cleanup();              // error: 'defer' at module level
```

### 6.7 `return` (D7.11, D8.4, D17.5, D17.7)

`return e;` returns `e` converted to the function's return type; `return;` returns from a `void`
function. `return e;` in a `void` function and `return;` in a non-`void` function are errors. A
non-`void` function must end in a terminating statement (7.3). `return x;` where `x` is a local
variable or parameter of `own` type, or a local owning aggregate, is an implicit `move(x)`
(D17.5, D17.7): `x` is emptied before deferred code runs (6.6). Any other `own` lvalue operand,
a field, an element or a global, needs an explicit `move`, and an `own` rvalue flows as it is.
Because the implicit move yields an `own` rvalue, returning an `own` local from a function whose
return type is not `own` is refused as a leaking temporary (D17.8).

```fort
fn f() void { return 1; }     // error: 'return' with a value in a void function
fn g() i32 { return; }        // error: 'return' without a value in a function returning i32
fn pop(list mut* l) node mut* own {
    return l->head;           // error: 'l->head' is not a local; write move(l->head)
}
fn leak() node* {
    node mut* own n = new(node);
    return n;                 // error: owning temporary would leak; return node mut* own
}
```

## 7. Functions

### 7.1 Declaration, parameters and results (D8.1, D8.2, D8.3, D5.6, D7.10, D17.5, D17.7)

```fort
fn add(i32 a, i32 b) i32 {
    return a + b;
}
```

`fn name(Type p1, Type p2) ReturnType { ... }`, with `void` for no result: `fn main() void { }`.
The keyword makes top-level and statement-level parsing unambiguous while the declaration still
reads like C. Parameter names are required, also in `extern` declarations. Functions are
declared at module level only, are visible throughout the module regardless of order, and enter
the module namespace (3.8); recursion is allowed and its depth is bounded only by the OS stack.
Fort definitions have no nested functions, closures, overloading, default arguments, variable
tails or methods. A C extern declaration may mark a variable tail (D9.8).
Parameters and results are passed by value: primitives, pointers, spans and strings by copying
the scalar or the fat pointer; structs and fixed arrays by copying the whole value. There are no
reference parameters; pass a `T mut*` (or `T mut@ mut*`) to let the callee write the caller's
object. A parameter is a local of the callee: a `mut` in the outermost position makes the copy
assignable, and the markers at deeper levels follow 3.3. A `mut` in the outermost position of a
return type is an error (3.5).

An `own` parameter takes ownership of its argument (D6.11, D17.5): the callee frees it or stores
it in an `own` place, and since a parameter is a local, `del(p)` is allowed on an immutable `p`
and `return p` is an implicit move (3.9). A parameter of owning aggregate type receives its
argument only through `move`, which is why functions take `vec*` or `vec mut*` (D17.7). A
return type may be `own` (`fn read_all(i32 fd) u8 mut@ own`), and its value must land in the
caller (D17.8).

```fort
fn f(i32) i32 { return 0; }             // error: parameter needs a name
fn g() void {
    fn inner() void { }                 // error: functions are top-level only
}
fn bump(i32 n) void { n += 1; }         // error: cannot assign to immutable parameter 'n'
fn bump2(i32 mut n) void { n += 1; }    // ok: modifies the local copy
fn copy(i32[4] a) i32[4] { return a; }  // the array is copied in and copied out
fn take(node mut* own n) void { del(n); }         // ok: 'n' need not be mut
fn eat(vec v) void { del(v.data); }               // callers must write eat(move(x))
fn reset(vec mut* v) void { del(v->data); v->len = 0; }   // the usual shape
```

### 7.2 Function types and values (D3.10, D3.6, D17.1)

A function type is written `fn (P1, P2) R` with parameter types only. Identity is structural over
the parameter types (including pointee mutability), the return type and `noreturn`; level-0
`mut` on parameters is ignored. `own` at any reference of a parameter or return type is part of
the identity (D17.1): `fn (node* own) void` and `fn (node*) void` are different types, and so are
`fn () node mut* own` and `fn () node mut*`. `own` on a function-pointer type itself is an error.
A function name, or a qualified name `m.f`, used as a value has its function type; `&f` and `*f`
are errors. `null` is a valid value, and a call of it is the runtime error `null call` (D3.10,
D10.6). `==` and `!=` compare
identity. An unparenthesized function type ends at its return type, so every marker and every
suffix written after it belongs to that return type: `fn (i32) i32[4]` returns an `i32[4]` and
`fn (i32) i32*` returns an `i32*`. To mark or to suffix the complete function type, put it in
parentheses (D3.6, D3.10). `(fn (i32) i32)[2]` is an array of two function pointers, and
`(fn (i32) i32) mut op` is an assignable function-pointer binding. A struct field is the other
spelling. Grouping changes no identity, layout or calling convention. At statement level `fn`
always begins a declaration whose type is a function type.

```fort
fn inc(i32 x) i32 { return x + 1; }
fn dec(i32 mut x) i32 { return x - 1; }
fn (i32) i32 op = inc;            // ok
op = dec;                         // error: cannot assign to immutable 'op'
(fn (i32) i32) mut op2 = inc;     // the group takes the binding's mut
op2 = dec;                        // ok
(fn (i32) i32)[2] table = {inc, dec};
i32 r = table[1](5);              // 4
struct slot { fn (i32) i32 f; }   // a field holds one function pointer too
slot mut op3 = {inc};
op3.f = dec;                      // ok: the field's storage is the struct's (D5.5)
fn (i32) i32 w = &inc;            // error: '&' on a function; write 'inc'
fn (i32) i64 v = inc;             // error: mismatched function types
fn (node*) void t = take;         // error: fn (node mut* own) void is not fn (node*) void
fn (i32) i32 own o = inc;         // error: an own marks a reference
(fn (i32) i32) own g = inc;       // error: an own marks a reference
fn (i32) i32 mut m = inc;         // error: a return type has no binding
fn (i32) i32[2] p = inc;          // error: expects fn (i32) i32[2], not fn (i32) i32
```

### 7.3 `noreturn` and terminating statements (D8.5, D8.4, D6.11)

`noreturn` is a return type: `fn fatal(string msg) noreturn { ... }`. Such a function may not
contain `return` and must end in a terminating statement; the compiler emits a trap after its
body and after every call to it. `panic` and `sys.exit` are `noreturn`. Without it, every
error-reporting helper would force a dead `return` after each call.

A terminating statement is one of: `return`; a call statement to a `noreturn` function,
including `panic`; an `if` with an `else` whose branches all terminate; `while (true)`,
`for (;;)`, or any `for` with an empty condition, with no `break` targeting it; a `switch` all
of whose cases terminate and that no `break` targets, when it has a `default` or is an
exhaustive enum `switch` (D7.7), which terminates through the default the compiler gives it; a
block whose last statement terminates. A `break` inside a loop or a `switch` that stands in a
case targets that inner construct, and a `continue` targets no `switch`. A non-`void` function
body must end in a terminating statement, or it is a compile error ("missing return", reported at
the body's closing brace).
The rule is structural, not a data-flow analysis: a loop that may run zero times does not
terminate, however obvious its `return`. Catching this at compile time is a core "better than
C" promise.

```fort
fn sign(i32 x) i32 {
    if (x < 0) {
        return -1;
    } else if (x > 0) {
        return 1;
    }
}                                 // error: missing return (add an else branch)
fn code(color c) i32 {
    switch (c) {
        case color.red:
            return 1;
        case color.green, color.blue:
            return 2;
    }
}                                 // ok: exhaustive enum switch, every case returns
fn die(string msg) noreturn {
    eprintln(msg);
    return;                       // error: 'return' in a noreturn function
}
fn checked(i32 x) i32 {
    if (x < 0) {
        panic("negative");        // terminating: no dead return needed
    } else {
        return x;
    }
}                                 // ok
```

### 7.4 Entry point (D8.6, D11.6)

The module given to `fort` must define `fn main() i32` or `fn main(string@ args) i32`.
`args[0]` is the program name, and every element is NUL-terminated because it comes from `argv`.
The return value is the exit status; the process exits with `status & 0xFF`. A `main` returning
`void` is an error. A `main` in any other module is an ordinary function. The compiler emits the
process entry: a `main(argc, argv)` that asks the runtime for `args`, calls the program, flushes
output and returns the status (D11.6, D13.1).

```fort
fn main(string@ args) i32 {
    for (string a : args) {
        println(a);
    }
    del(args);                    // error: 'args' is a borrowed string@, not own (D17.3)
    return 0;
}
fn main() void { }                // error: 'main' must return i32
```

## 8. Builtins

### 8.1 Keyword forms (D12.1)

`new(T)`, `new(T, n)`, `sizeof(T)` and `cast(e, T)` are keywords that take type operands; they
are specified in 5.9 and 5.10.

### 8.2 Universe functions (D12.2, D10.3, D11.4, D17.6, D17.9, D17.20)

`del(x)`, `move(lv)`, `regrow(s, n)`, `assert(cond)`, `panic(msg)`, `print(...)`, `println(...)`,
`eprint(...)`, `eprintln(...)`, `fprint(fd, ...)` and `fprintln(fd, ...)` live in the universe
scope, use
ordinary call syntax and have special typing. They may be shadowed by a module-level or local
declaration (3.8) and cannot be used as values. `move` and `regrow` yield a value; the others
produce none
and appear only as call statements, `defer` operands and `for` init or step.

`del(x)` frees the allocation designated by `x`, which must have an `own` type of any
mutability: an `own` pointer, `void* own`, `own` span or `string own`, as an lvalue or an
rvalue (D17.9, D10.3). On an lvalue, `del` empties the operand as `move` does (3.9), so the
binding need not be `mut` but a level reached through `*p`, `p->f` or `s[i]` must be; on an
rvalue it only frees. `del(null)` (the literal adopts `void* own`) and `del` of a zero span or
string are no-ops, so `del(buf); del(buf);` frees once. A use of a local owner after its `del` is
a compile error (D17.21). A use of an owner that is no local owner after its `del` reads the zero
value, so a dereference of it is the runtime error `null dereference` (D10.6). `del` is shallow:
`del(kids)` on a `node mut* own mut@ own` frees the slots, not the nodes, and `del` of a struct
or
array is an error. So `del(p)` of a `T* own` whose `T` holds owners needs each owner of `*p`
proved empty first (D17.20, `memory-model.md` 2.5). A view, a sub-span, a `.ptr`, a stack
address, a literal and a `string` that is not `own` are compile errors, because none of them has
an `own` type. After the `del`, the storage of the allocation is dead: the runtime never gives it
to another object, and a view that still points at it reads or writes only dead storage (D10.9).
The runtime has its own allocator, so `new`/`del` and C `malloc`/`free` are not interchangeable
(D10.3). C memory is owned when its `extern` says `own` (D17.13), and a C function that takes the
owner as `own`, such as `free`, releases it. A `del` of a pointer that is not `null` and starts no
live allocation of the runtime is the runtime error `invalid release` (D10.9): an owner that C
gave, an interior pointer and a pointer to dead storage are such pointers. `regrow` makes the same
test of the `.ptr` of its operand (D12.2).

`del(s, d)` frees a span of owners: an `own` span whose element type `E` holds an `own` place in
its fixed storage, such as `node mut* own mut@ own kids` or a span of structs with an `own` field
(D17.9). It moves the span out of `s`, which leaves the zero value there as `move` does, calls
`d(move(e))` for each element `e` from index 0 to the last, and then frees the storage. `d` is
the name of a fort function, `drop` or `m.drop`, of type `fn (E) void`; a function value, an
`extern fn` and a function of another type are errors. A slot that holds the zero value goes
into `d` too, so a drop accepts the zero value. `d` must be release-only: it stores no owner
through memory, it calls no `extern fn` and no function value, and each fort function that it
calls is release-only too. Otherwise `del(s, d)` is a compile error at `d`, whose notes name the
statement that breaks the rule. `del(s, d)` of an operand that is no span of owners is an error.

```fort
struct set {
    u64 mut@ own words;
}

fn set_drop(set mut s) void {
    del(s.words);
}

fn free_sets(set mut@ own sets) void {
    del(sets, set_drop);             // set_drop(move(sets[i])) for each i, then the storage
}
```

`del(s)` with one operand of a span of owners frees only the storage. The compiler lists each such
`del` under `--span-del-report` and accepts it for now; a later change makes it an error (D17.9).
A `cast` that carries `own` from a span of owners to another element type is an error (D17.9,
D3.14).

`move(lv)` takes an lvalue of owning type, an `own` reference or an owning aggregate, yields its
value and leaves the zero value behind (D17.6); the mutability rules are those of `del`. `move`
and `regrow` are the two universe functions with a value, and that value is an `own` rvalue which
must land (3.9):
`move(x);` as a statement is an error. Moving a zero value yields a zero value.

`regrow(s, n)` takes an expression `s` of type `T mut@ own` and a count `n` of any integer type, and
it yields a `T mut@ own` of `n` elements in new storage (D12.2). An lvalue takes `move`, as each
owner does, so the usual form is `v = regrow(move(v), n);`. The first `s.len` elements of the result
are the elements of `s`, moved: each keeps its value, and an element that holds an owner still holds
it. Each other element holds the zero value. The result is in new storage also when `n` equals
`s.len`. After it moves the elements, `regrow` stores the zero value into each owner slot in the
fixed storage of each old element, and then it releases the old storage. Each other byte of the old
storage keeps its value. The old storage is dead (D10.9), so a `move` through a view of an old
element gives the zero value or a memory fault, and no second owner. The operand `s` is the zero
span, or its `.ptr` is the start of a live allocation of the runtime. When `s` is the zero span, the
result is that of `new(T, n)`: a new span of `n` zero elements. A `.ptr` that is not `null` and is
no start of a live allocation of the runtime is the runtime error `invalid release` (D10.9). An
operand of another type is a compile error: `T@ own` and `string own` are such types. A count below
`s.len` is a runtime error in both build modes. A negative count, a size that overflows and `out of
memory` are the errors of `new` (5.10). The runtime tests in this order: a negative count, a count
below `s.len`, the size, the operand, the storage. The operands are evaluated left to right (D6.3),
so in `regrow(move(v), v.len * 2)` the count reads the emptied `v`. That count is 0, so the call is
the runtime error of a count below the length when the span has an element. A count that reads the
span goes into a local before the call, so the form of doubling has two statements. The ownership
analysis reads `regrow` as a `move` of `s` and a fresh allocation, with no call (D17.11).

```fort
// i32 mut@ own mut v of 3 elements; u64 cap
v = regrow(move(v), cap);         // ok for cap >= 3: v[0], v[1], v[2] keep their values
regrow(move(v), cap);             // error: owning temporary would leak
v = regrow(move(v), 2);           // runtime error: regrow count 2 below length 3
v = regrow(move(v), v.len * 2);   // runtime error: regrow count 0 below length 3
u64 n = v.len * 2;                // the form of doubling: the count goes into a local first
v = regrow(move(v), n);           // ok: 6 elements, and v[3], v[4], v[5] hold 0
```

`assert(cond)` takes a `bool`; on failure it reports `<file>:<line>:<col>: assertion failed:
<expression text>` and aborts, and it is active in every build mode. `panic(msg)` takes a
`string`, reports `<file>:<line>:<col>: panic: <message>` and aborts; it is `noreturn`, so a
`panic(...)` statement is terminating (7.3). Runtime error contract (D11.4): the runtime flushes
buffered output, writes one line to stderr (`<file>:<line>:<col>: runtime error: <message>` for
the bounds, `null`, overflow, shift, division, allocation and release checks, with the fixed
message texts of
`memory-model.md` section 6) and calls `abort()`, so the process dies with SIGABRT, status 134
under a shell. `<file>` is the path the compiler opened; the column is that of the operator
token, or of the builtin's name for `new`, `regrow`, `del`, `assert` and `panic`; the `assert` text
is the
source text of the expression, verbatim. Deferred code does not run. A memory fault (D10.9) is no
runtime error of this contract: the system ends the process, and the runtime writes no line
(D11.4).

```fort
// u8 mut@ own buf; node mut* own n; node* v = n; node* own@ view; vec w; string s; i32 k
del(s);                       // error: 's' is a string, not a string own
del(buf[1..]);                // error: a sub-span is a view, not an own span
del(buf.ptr);                 // error: '.ptr' is a view
del(&k);                      // error: a stack address is not owned
del("abc");                   // error: a literal is not owned
del(v);                       // error: 'v' is a borrowed node*, not own
del(w);                       // error: 'del' takes a reference, not an aggregate
del(view[0]);                 // error: cannot empty immutable slot 'view[0]'
del(new(node));               // ok: frees the temporary
del(n); del(n);               // ok: the second call is del(null)
i32 r = del(n);               // error: 'del' has no value
fn (node mut* own) void f = del;   // error: 'del' cannot be used as a value
move(n);                      // error: owning temporary would leak
node mut* own m = move(k);    // error: 'move' needs an owning operand; 'k' is an i32
node mut* own o = move(v);    // error: 'move' needs an owning operand; 'v' is a borrowed node*
node mut* own q = move(view[0]);  // error: cannot move out of immutable slot 'view[0]'
assert(k);                    // error: 'assert' requires a bool
panic(1);                     // error: 'panic' requires a string
assert(s.len > 0);            // runtime error when s is empty
```

### 8.3 The print family (D12.2, D11.7, D11.5)

`print` and `println` accept zero or more arguments of integer, float, `bool`, `char`, enum,
pointer, function pointer or `string` type and write them to stdout with no separators;
`println` appends `\n`. `eprint` and `eprintln` do the same to stderr, `fprint` and `fprintln`
to the `i32` descriptor `fd`. Each argument compiles to one per-type runtime call and is
evaluated and written in turn, left to right; an untyped constant argument takes its default
type (D4.5). Structs, arrays and spans are not printable. An `own` pointer or string argument
is lent; an `own` rvalue argument is an error (D17.8).

| Type      | Text                                                            |
|-----------|-----------------------------------------------------------------|
| integers  | decimal; `u8` is a number                                       |
| `bool`    | `true` or `false`                                               |
| `char`    | its byte                                                        |
| enum      | the member name, or the number if no member matches             |
| pointers  | `0x` + lowercase hex; `0x0` for null; also `void*`, fn pointers   |
| `string`  | its bytes                                                       |
| floats    | shortest round-trip decimal in the argument's type, `%g`-style  |

Floats print as the shortest decimal that round-trips in the argument's own type (`f32` or
`f64`), in exponent form below 1e-4 or at 1e17 and above, the exponent written as `e`, a sign
and at least two digits (`1e+21`, `1.5e-07`); `.0` is appended when the text has neither `.`
nor `e`; `inf`, `-inf` and `nan` print as such. Output buffering (D11.5): `print` and `println`
write to a runtime buffer for stdout, which `fprint(1, ...)` shares; `eprint` and `eprintln` are
unbuffered; `fprint` and `fprintln` use one buffer per descriptor. An `extern` write to a
descriptor bypasses the buffers. Buffers flush when full, at exit and before any runtime error,
and a buffer whose descriptor is a terminal flushes at every newline as well, so a program run
interactively shows each `println` as it happens and one redirected to a file or a pipe does not;
the runtime exports `std.rt.flush(i32 fd)` and `std.rt.flush_all()`, `io.flush` calls the
former, and `io.close` and `io.dup2` call `std.rt.reset_buffer(i32 fd)`, which flushes the
buffer and makes it ask `isatty` again at its next output (`memory-model.md` section 7).

```fort
println("x = ", 42, ", ok = ", true);       // x = 42, ok = true
print('a');                                 // a
print(cast('a', u8));                       // 97
println(1.0, " ", 0.5, " ", 1e20);          // 1.0 0.5 1e+20
println(cast(0.1, f32), " ", 0.00001);      // 0.1 1e-05
println(color.green, " ", cast(7, color));  // green 7
void* v = null;
println(v);                                 // 0x0
println(pt);                                // error: cannot print a value of struct type point
println(str.dup("x"));                      // error: owning temporary would leak
```

## 9. Not in v1

A number of familiar features are deliberately absent from v1: generics, unions, methods,
closures, variadic fort function definitions, variadic function-pointer types, overloading,
visibility modifiers, type aliases, labeled `break`, string
`switch`, linear ownership (compile-time detection of leaks outside D17.20 and of use after
`move`, D17.14) and others. D15 in `decisions.md` is the authoritative list; it names each
feature with the idiom to use instead, and this document does not repeat it.
