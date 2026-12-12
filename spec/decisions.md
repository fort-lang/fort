# fort design decisions

This is the decision log for the fort language, v1. It is the source of truth: when another
document in `spec/` or `notes/` disagrees with this file, this file wins and the other document
has a bug.
Each decision has an identifier (`D3.4`) that the specification documents cite. Rationale is kept
short; the specification documents carry the full prose, examples and edge cases.

Sections:

- D1 Naming and files
- D2 Lexical structure
- D3 Types
- D4 Untyped constants and constant expressions
- D5 Mutability
- D6 Expressions and evaluation
- D7 Statements
- D8 Functions
- D9 Modules, namespaces and FFI
- D10 Memory and runtime checks
- D11 Build modes and the runtime contract
- D12 Builtins
- D13 Standard library scope
- D14 Toolchain and test conventions
- D15 Not in v1
- D16 Hazards not to re-litigate
- D17 Ownership
- D18 Float printing in the runtime
- D19 Target: LLVM IR
- D20 Editor support
- D21 Compile-time selection
- Ready-to-implement checklist

## D1 Naming and files

### D1.1 The name of the language and its files
- owner: this file; section D1 names no specification document.
- rule: The language is `fort`. Source files use the extension `.ft`. The compiler binary is `fort`.
  The documents' earlier `.lang` and `langc` are gone.

### D1.2 Where the specification lives
- owner: this file; section D1 names no specification document.
- rule: The design lives in `spec/`. `decisions.md` (this file) and `grammar.md` are normative;
  `core-language.md`, `type-system.md`, `memory-model.md`, `module-system.md`, `stdlib.md` and
  `toolchain.md` are the specification proper, each owning one topic. `project-overview.md` is the
  entry point. `notes/` holds the engineering knowledge, in `environment.md` (the VM, the build),
  `testing.md` (the tests), `compiler.md` (the passes) and `style.md` (the conventions).
  `notes/README.md` indexes both directories. Those five files describe the implementation, not the
  language. Every specification file above wins over them, and the routing rule of `AGENTS.md` says
  which one takes a new fact.
- history: Amended 2026-09-12 (T-098): the engineering knowledge joined this rule. Until then the
  rule named the specification files alone. Amended 2026-09-12 (T-100): T-099 moved the nine
  specification files from `notes/` to `spec/`, and this rule still said "The design lives in
  `notes/`". The rule now names `spec/` for the specification and `notes/` for the engineering
  knowledge. The T-098 text called `notes/` the home of both.

### D1.3 Markdown line width
- owner: this file; section D1 names no specification document.
- rule: Markdown wraps at 100 columns (`notes/style.md` 4).
- history: Amended 2026-09-12 (T-105): the rule cited `AGENTS.md`. T-099 moved the markdown width
  out of that file, and the rule now names `notes/style.md` 4, which holds it.

### D1.4 Identifier conventions
- owner: this file; section D1 names no specification document.
- rule: Identifier conventions (not enforced by the compiler): modules, functions, variables,
  fields, struct and enum type names, and enum members are lower_case with underscores (`struct
  str_buf`, `enum color { red, green }`, `color.red`, `fn parse_i64(...) i32`); module-level
  constants are UPPER_CASE (`i32 MAX = 64;`); a variable never takes its type's name (`point p`,
  never `point point`), because a local may shadow a module-level name (D7.9); a struct field may
  (`node* node;`), since fields live in no namespace a type could occupy.
- rationale: user decision, matching C's `struct point` and the function and variable style.

## D2 Lexical structure

### D2.1 Source encoding and whitespace
- owner: `core-language.md` (Lexical structure), `grammar.md` (Lexical grammar).
- rule: Source is UTF-8. Whitespace is space, tab, `\n`, `\r`. An optional leading BOM is skipped.
  Non-ASCII bytes are allowed only inside string literals and comments.

### D2.2 Comments
- owner: `core-language.md` (Lexical structure), `grammar.md` (Lexical grammar).
- rule: Comments: `//` to the end of the line, and nothing else. There are no block comments, so
  there is no nesting question, no unterminated-comment failure mode, and no `a /*p` ambiguity;
  commenting out a region is a line-oriented operation every editor does. The adjacent two-byte
  sequence `/*` is a lexical error ("block comments are not supported, use `//`") rather than a
  division followed by a dereference, so the C habit fails loudly instead of parsing as something
  else; `a / *p`, with the operators separated, is that division and is legal.
- rationale: user decision, and the same rule holds for the project's C sources (`notes/style.md`
  2).
- history: Amended 2026-09-12 (T-105): the rationale cited `AGENTS.md` for the C sources. T-099
  moved that rule out of that file, and the rationale now names `notes/style.md` 2, which holds it.

### D2.3 Identifiers
- owner: `core-language.md` (Lexical structure), `grammar.md` (Lexical grammar).
- rule: Identifiers: `[A-Za-z_][A-Za-z0-9_]*`, case-sensitive, no length limit. `_` is an ordinary
  identifier. Keywords cannot be identifiers.

### D2.4 Keywords and reserved words
- owner: `core-language.md` (Lexical structure), `grammar.md` (Lexical grammar).
- rule: Keywords: `as bool break case cast char continue default defer do else enum extern f32 f64
  false fn for i8 i16 i32 i64 if import mut new noreturn null own return sizeof string struct switch
  true u8 u16 u32 u64 void while`. Reserved for future use, not usable as identifiers: `async await
  const match pub priv trait type union yield`.

### D2.5 Integer literals
- owner: `core-language.md` (Lexical structure), `grammar.md` (Lexical grammar).
- rule: Integer literals: decimal `123`, hex `0x7F`, octal `0o17`, binary `0b1010`. `_` may appear
  between two digits (`1_000_000`, `0xFF_FF`), nowhere else. A decimal literal other than `0` may
  not start with `0` (no C-style octal). No suffixes.

### D2.6 Float literals
- owner: `core-language.md` (Lexical structure), `grammar.md` (Lexical grammar).
- rule: Float literals: digits `.` digits with optional exponent (`1.0`, `2.5e-3`), or digits with
  an exponent (`1e10`). `1.` and `.5` are not literals, and the integer part follows D2.5's
  leading-zero rule (`0.5` and `0e1` are fine, `09.5` is an error). No suffixes; `f32` values come
  from context (D4).

### D2.7 Char literals
- owner: `core-language.md` (Lexical structure), `grammar.md` (Lexical grammar).
- rule: Char literals: `'x'` where `x` is one printable ASCII character other than `'` or `\`, or
  one escape. A non-ASCII byte in a char literal is an error ("use a string").

### D2.8 Escapes
- owner: `core-language.md` (Lexical structure), `grammar.md` (Lexical grammar).
- rule: Escapes, in char and string literals: `\n \t \r \0 \\ \' \" \xHH` (exactly two hex digits).
  Anything else after `\` is an error.

### D2.9 String literals
- owner: `core-language.md` (Lexical structure), `grammar.md` (Lexical grammar).
- rule: String literals: `"..."` with escapes; a raw newline inside is an error; no adjacent-literal
  concatenation; no raw strings.

### D2.10 Operators and punctuation
- owner: `core-language.md` (Lexical structure), `grammar.md` (Lexical grammar).
- rule: Operators and punctuation: `+ - * / % +% -% *% = += -= *= /= %= +%= -%= *%= &= |= ^= <<= >>=
  == != < <= > >= && || ! & | ^ ~ << >> ++ -- ? : . -> .. ... ( ) [ ] { } , ; @`.
  Longest match wins (`...` before `..` before `.`, and `+%=` before `+%` before `+`).
  `%` is never a prefix operator, so `+%` is unambiguous. `>>` and `<<` are single tokens.
- history: Amended 2026-09-11: the list held `::`, the module path separator of D9.1; that separator
  became `.`, so `::` is no longer a token and a source holding one lexes two colons.
  Amended 2026-09-15 (T-140): `...` marks the variable tail of a C extern (D9.8).

### D2.11 The nesting limit
- owner: `core-language.md` (Lexical structure), `grammar.md` (Lexical grammar).
- rule: Nesting of blocks, parentheses, brackets, braces and type suffixes deeper than 256 is a
  compile error, so a recursive-descent compiler written in fort never needs an unbounded stack.
  A function type is one nesting level, and its parameter list and its return type are inside
  that level. One written type has one suffix count. Every suffix of the written type adds to
  it: the suffixes in its groups and in the parameter and return types of each function type in
  it. Sibling types add up, so a function type whose two parameter types carry 200 and 57
  suffixes is an error. A type in an array length is a written type of its own, with its own
  count.
- history: Amended 2026-10-06: the rule did not say whether the suffix count continues through a
  function type. The user ruled that it does. The coordinator ratified the three readings that
  the implementation needed: a function type is one level, the count adds every suffix, and a
  type in an array length has its own count.

## D3 Types

### D3.1 Primitive types, sizes and alignment
- owner: `type-system.md`.
- rule: Primitive types: `i8 i16 i32 i64 u8 u16 u32 u64 f32 f64 bool char void`. Sizes: 1, 2, 4, 8
  bytes for the integers, 4 and 8 for the floats, 1 for `bool` and `char`; alignment equals size.
  Pointers, function pointers, spans and strings align to 8; arrays to their element; structs to
  their most-aligned field. `void` is only a return type or the base of `void*`. There is no `byte`
  type.

### D3.2 The char type
- owner: `type-system.md`.
- rule: `char` is a distinct one-byte character type. It supports `== != < <= > >=` (ordered by
  unsigned byte value), `switch`, `cast` to and from integer types, and nothing else (no arithmetic,
  no bitwise operators). Char literals default to `char` (D4.3).
- rationale: the user chose a distinct text type over `u8`.

### D3.3 The bool type
- owner: `type-system.md`.
- rule: `bool` has exactly the values `true` and `false`. Conditions must be `bool`; there is no
  truthiness for integers or pointers (`p != null`, `x != 0`). `bool` supports `== != ! && ||` and
  `cast` to integer types (0 or 1). `cast` from an integer to `bool` is an error.
  A `bool` place is one byte. A store of `true` writes the byte 1, and a store of `false` writes
  the byte 0. A load of a `bool` place gives `true` when the low bit of its byte is 1, and `false`
  when that bit is 0 (D19.2). So each load gives one of the two values, also when the byte holds a
  value other than 0 and 1. A byte holds such a value in three cases. A view gives one byte two
  types, `bool` and another type (D3.14), and a store of the other type writes it. C writes the
  byte. Or an operation copies a byte that holds such a value: a copy of an aggregate, or a
  `regrow`. A copy of a struct or of a fixed array copies the bytes of its source (D19.3), and
  `regrow` copies each byte of each element that it moves (D12.2). Such a copy makes no load of
  a `bool` place and no store of `true` or `false`, so each byte of a `bool` field or element
  stays as it is. So `pairb c = *p` for a `struct pairb { bool a; bool b; }` whose first byte
  holds 2 gives a `c.a` whose byte holds 2, and a load of `c.a` gives `false`.
- history: Amended 2026-11-11: the rule said "`bool` has exactly the values `true` and `false`", and
  it gave no result for a load of a `bool` place whose byte is neither 0 nor 1. The user ruled on
  2026-11-11: "I don't want anything undefined." A load now gives the low bit of the byte, which is
  the `load i8` and the `trunc` of D19.2. Probed for a `u8` that a `bool*` view reads: the byte 2
  gave `false` and the byte 3 gave `true`, in builds with `-Xcc -O0`, `-Xcc -O1` and `-Xcc -O2`
  and with `--fir-run`. The four runs agree with the rule.
  Amended 2026-11-12: the rule named two causes of a `bool` byte that holds a value other than 0
  and 1: a store through a view, and C. A copy of the byte is a third cause. Probed: for a
  `u8[2] raw` that holds 2 and 4 and a `pairb mut* p` view of it, a `u8[2]*` view of
  `pairb copy = *p` printed 2 for its first byte, and `copy.a == false` printed `true`, in builds
  with `-Xcc -O0` and `-Xcc -O2`, in a build with `--release -Xcc -O2` and with `--fir-run`. The
  rule now names the three cases. The result of a load does not change.

### D3.4 Fixed arrays
- owner: `type-system.md`.
- rule: Fixed arrays `T[N]`: `N` is a constant expression (D4.6) greater than 0. Value type:
  assignment, parameter passing and return copy all elements. Different `N` are different types.
  `a.len` is an untyped integer constant. Fixed arrays have no `.ptr`. Sizes are computed exactly: a
  type whose size would exceed `2^63 - 1` bytes (the range of an `i64` index) is a compile error,
  "type is too large", at the declaration that introduces it, reported like the infinite-size error
  of D3.8 rather than as an out-of-memory failure of the compiler.
- history: Amended 2026-09-10 (T-011 review): the limit was unstated.

### D3.5 Spans
- owner: `type-system.md`.
- rule: Spans `T@` (the reference suffix `@`, D3.6; until 2026-09-10 spelled `T[]`) replace the
  earlier "dynamic array". A span is a fat pointer `{T* ptr; u64 len}`; whether it owns its elements
  is part of its type (`own`, D17); all spans of the same element type, element mutability (D5) and
  ownership are one type; the zero value is `{null, 0}`. `.len` (type `u64`) and `.ptr` (a pointer
  to the element type, carrying the element level's mutability: `node* mut@` gives `node* mut*`) are
  read-only pseudo-fields. Spans are produced by `new(T, n)` (D10.2, as `T mut@ own`), by taking a
  span (D6.9, always a view) and by the zero initializer `{}`. A span literal `{1, 2, 3}` does not
  exist.
  **`.ptr` is no element pointer.** The `.ptr` of a span or of a string (D3.7) is legal in two
  positions only, each as the `.ptr` stands: an argument of a call of an `extern fn`, and an
  operand of `==` or `!=`. No cast takes a `.ptr`, so
  `cast(s.ptr, void*)` and `cast(s.ptr, u64)` are errors too: write `cast(&s[0], void*)`.
  `str.from_cstr` takes no `.ptr` either. A buffer that C wrote a C string into goes to
  `str.from_cbuf(u8@ b)`, which reads only the `b.len` bytes of `b` and panics when none of them is
  a NUL (`stdlib.md` 2.5). Each other use is the error
  `'.ptr' can name the byte after the last element: write '&s[0]'`. The reason: the `.ptr` of an
  empty span names the byte after its object, and no check reads it. For an `i32[2] a`,
  `*a[2..].ptr` read the next local, and for an `i64 mut@ own a = new(i64, 3)`, `*a[3..].ptr = 0`
  wrote the size word of the next chunk of the allocator. `&s[0]` checks its index (D10.6), so a
  pointer to an element of a span stays inside the span. A C function that gets the `.ptr` and the
  `.len` of an empty span reads no element (A7 of `ownership-design.md` 5.1). As an argument of an
  `extern fn`, a `.ptr` is legal for each parameter. Such a call stands only in a trusted module,
  and its call row says where the bound of the `.ptr` comes from (D9.8). C can give that argument
  back, so the row of the declaration gives the point `gives:` of A7: the whole pointee of a
  pointer that C gives back lies inside the storage of the argument, also for the `.ptr` of an
  empty span. So the declaration of a C function that gives back such an argument has a `void*`
  result or no result. With `memcpy` declared with a `u8 mut*` result,
  `libc.memcpy(a[24..].ptr, a.ptr, 0)` gave back the byte after the 24 bytes of `a`, and a store
  through it wrote the size word of the next chunk, so `std.libc` declares `memcpy` with no result
  (`stdlib.md` 2.2). So `s.ptr == t.ptr` and `str.from_cbuf(cast(buf[..], u8@))` stay legal in
  each module; `libc.write(1, s.ptr, s.len)` for a `u8@ s`, `libc.memcpy(d.ptr, s.ptr, n)` and
  `libc.getenv(c.ptr)` stay legal in a trusted module; `i32* p = s.ptr` is an error, and so is
  `str.from_cstr(c.ptr)`: write `str.from_cbuf(cast(c[..], u8@))`.
- history: Amended 2026-09-10: the type was called a slice until then, and the operation slicing.
  Amended 2026-10-31: `.ptr` was legal in each position, so the `.ptr` of an empty span at the end
  of its object gave fort code a pointer to the next object, with no extern and no cast. The user
  ruled "No undefined behavior. Fix with compile time guarantees" (user, 2026-10-31), and the
  coordinator ratified this rule on 2026-11-01. A count at 855b512f over `src`, `std`,
  `test/fort`, `test/lsp`, `test/lang` and `test/library` (by text) found 64 uses that it refuses:
  15 in `test/lang/run`, 6 in `test/lang/fail`, and 43 arguments of `std.rt` functions whose
  parameter stays a `char*` (`alloc`, the `fail_*` entries, `assert_fail` and `str_eq`). The 58
  other arguments of `std.rt` functions go to a `string` (D6.9). A review of 2026-11-01 added the
  rule of an extern argument: the `.ptr` of an empty span went to `memcpy`, which gave it back. A
  review of the same day made it compare C types. It refuses 11 more arguments (by text): 1 in
  `src`, 6 in `std` (`getenv`, `realpath`, the `qsort` of `std.sort`) and 4 in `test/lang`, 3 of
  them `qsort` calls, which go with the `qsort` of `std.libc` (`stdlib.md` 2.2).
  Amended 2026-11-01: a `.ptr` was legal as the operand of a cast to `u64` or to a `void*`, and
  as the operand of the casts that formed an extern argument. A `.ptr` in a `void*` or a `u64`
  then reached an extern parameter as no `.ptr`, and the rule of the extern argument did not read
  it. The user ruled "No .ptr escape" (user, 2026-11-01): a `.ptr` stands only in the three
  positions, and no cast takes it. A count over the trees of 858e2eb8 with the checker of this
  rule (`fort --check` of each file, `std` by an entry that imports each module) found 79 uses
  that it refuses: 1 in `src`, 2 in `std` (`std/sort.ft`), 24 in `test/fort`, 30 in
  `test/lang/run` and 22 in `test/lang/fail`. 4 more stood in the sources that `test/fort`
  embeds (by text). Each became `&s[0]`, a cast of a span, or a `.ptr` in one of the positions.
  Amended 2026-11-01: an extern argument was legal for a parameter whose C type was no C type of a
  pointer that C gave in that declaration, compared at the top level of each type, and the argument
  of `str.from_cstr` was a position. C gave the `.ptr` back one level down, through a field of a
  struct, as a sign variant and as a narrower array, and `str.from_cstr(a[24..].ptr)` read the
  bytes after `a` up to a NUL. The user ruled "Refuse if any pointer" and "Bounded scan" (user,
  2026-11-01): a `.ptr` argument is an error when the declaration can give any pointer that does
  not say `own`, and `str.from_cbuf` reads a buffer with a bound. The checker of this rule over
  the trees of edfe363d (`fort --check` of each file, `std` by an entry that imports each module,
  with the Linux and the Darwin root) refused 12 more uses: 10 arguments of `str.from_cstr`, 1 in
  `src`, 4 in `std` and 5 in `test/lang/run`, and 2 forms that a fail test held as legal. The
  rule refused no other extern argument there, because the earlier rules had moved each one.
  Amended 2026-11-02: a `.ptr` argument of an `extern fn` was an error when the declaration could
  give a pointer that does not say `own`, and the checker walked the types of the declaration to
  find one. C does more than the types say: a review found the `.ptr` given to a fort callback
  that C kept from an earlier call, found in a `void*` context, or got as a `u64`. The user
  directed: "Rework the design at the correct, i.e. vaguest/weakest link and course correct"
  (user, 2026-11-02). Only a trusted module declares or calls an extern now (D9.8). The row of
  each declaration says where each pointer that C gives back lies, and the call row of each call
  says where the bound of its `.ptr` comes from (A7). The walk went, and the two positions stay.
  A count at c04d6836 (by text) found 196 `.ptr` arguments of an extern outside `std` and outside
  the modules that declare an extern: 26 in `src`, 125 in `test/fort` and 45 in `test/lang/run`.
  Those of `src` and `test/fort` go behind functions of `std` that take spans, and those of
  `test/lang` get call rows.

### D3.6 How type suffixes read
- owner: `type-system.md`.
- rule: Type suffixes read as follows. A reference suffix, `*` (pointer) or `@` (span, D3.5),
  applies to everything to its left, so a sequence of them reads inside-out: `node**` is a pointer
  to a pointer, `node*@` a span of pointers, `u8@*` a pointer to a span, `u8@@` a span of spans.
  Fixed-array suffixes form one group that reads outside-in like C declarators: `i32[3][4]` is three
  arrays of four, indexed `a[i][j]` with `i < 3`, `j < 4`. Reference suffixes may precede the array
  group, making arrays of references (`node*[16]` is sixteen pointers, `node@[4]` four spans), or
  follow it, making references to the whole array (`i32[4]*` points to an `i32[4]`, `i32[4]@` is a
  span of `i32[4]`, and `new(i32[4], n)` returns `i32[4] mut@ own`); no array suffix may follow a
  trailing reference suffix (`i32[4]*[2]` does not parse; group the inner type or use a struct).
  Parentheses group a complete type. Outer markers and suffixes apply to that type.
  Each group keeps the suffix order above: `(i32[4]*)[2]` is two pointers to arrays of four.
  Grouping preserves type identity and storage positions. It does not permit duplicate markers.
  An outer `own` marks a grouped pointer, span, or string. It cannot mark a function or array.
  A group does not supply the `*` that `void` needs (D3.11). `(void*)` is the opaque pointer.
  `(void)*` is an error. A group of a bare `void` is legal only as a complete return type.
  `u8@*` is the usual
  shape of an out-parameter (`fn read_file(string path, u8 mut@ own mut* out) bool`, D17.2).
  A suffix after an unparenthesized function type belongs to its return type, which is the last
  element of it: `fn (i32) i32[4]` returns an `i32[4]` (D3.10).
- history: Amended 2026-09-10: spans were called slices and spelled `T[]`, read with the array
  group, so `i32[][4]` was the span of `i32[4]`. Amended 2026-09-14 (T-136): a suffix after a
  function type applied to the function type, so `fn i32(i32)[4]` was an array of four function
  pointers and `fn i32[4](i32)` a function returning an `i32[4]`; with the result last the two
  spellings are one and only the second reading is available.
  Amended 2026-10-05: parentheses now group a complete type and permit outer markers and suffixes.
  The unparenthesized function-return reading stays unchanged.
  Amended 2026-10-06: the rule did not say whether a group supplies the `*` of `void`.
  Both compilers accepted `(void)*` and refused `(void mut)*`. Both now refuse each of them.

### D3.7 The string type
- owner: `type-system.md`.
- rule: `string` is a distinct type: an immutable span of `char` (`{char* ptr; u64 len}`). Literals
  have type `string` and are stored in read-only memory with a trailing NUL that is not counted in
  `len`. Sub-strings are not NUL-terminated. Indexing yields `char`; a span of a `string` is a
  `string`; `.len` and `.ptr` (`char*`) exist; `==`/`!=` compare `len` then bytes, so the zero
  string equals `""`. Bytes are UTF-8 by convention and never validated. There is no `+`; the
  standard library concatenates and returns `string own`, the owned form (D17.12).
- history: Amended 2026-09-10: spans were called slices (D3.5).

### D3.8 Structs and value containment
- owner: `type-system.md`.
- rule: Structs: `struct name { T1 f1; T2 f2; }` with no trailing semicolon, nominal typing,
  selected-target C layout (fields in order, natural alignment, size rounded to alignment).
  No methods, no inheritance, no per-field `mut` at the field's own level (D5.5).
  An empty struct is an error. A
  struct may contain itself only through a pointer or span; value-containment cycles are "infinite
  size" errors. A struct B is contained by value in a struct A when a field of A is written `B`, or
  a fixed array of any rank over it (D3.4), and in no other case: a `*` or `@` anywhere in the
  written type ends the containment (D3.11, D5.8, the reference is a word or two whatever it refers
  to), and so does a `fn` signature, since a function pointer is an ordinary pointer whose identity
  is structural over its signature (D3.10), nothing stores the signature, and an aggregate crosses a
  call through a hidden pointer (D9.9), so even a call through such a pointer needs the layout only
  at the call site. An infinite size is therefore a cycle of value-containment edges alone, and a
  compiler that makes a struct's layout wait for one it does not contain by value reports an
  infinite size for a finite struct.
- history: Amended 2026-09-11 (T-082): "value containment" is stated positively, because it decides
  which declarations a struct's layout may wait for and two declaration orders of one pair must be
  one program (D7.10).
  Amended 2026-09-15 (T-140): layout now follows the selected C target.

### D3.9 Enums
- owner: `type-system.md`.
- rule: Enums: `enum color { red, green = 5, blue }`. Underlying type `i32`, size 4, and `i32` is
  the signed type of D3.1: a member may be negative, a widening `cast` sign-extends, and the enum
  table of `toolchain.md` 6 prints the member signed. Members are scoped: `color.red` everywhere,
  including `case` labels; `m.color.red` across modules. Values start at 0 and increment; an
  explicit value is a constant expression that may not refer to the enum itself; duplicate values
  are errors. Enums support `== !=`, `switch` (D7.7) and `cast` to and from any integer type
  (int-to-enum is unchecked). No ordering operators. A zeroed enum holds 0 even if 0 is not a
  member.

### D3.10 Function types and function pointers
- owner: `type-system.md`.
- rule: Function types are written `fn (P1, P2) R` with parameter types only, the result last as in
  a declaration (D8.1). An unparenthesized function type ends at its return type.
  Each marker and suffix after it belongs to that return type.
  `fn (i32) i32[4]` returns `i32[4]`. `fn (i32) i32*` returns `i32*`.
  To mark or suffix the complete function type, put it in parentheses (D3.6).
  `(fn (i32) i32)[2]` is an array of two function pointers.
  `(fn (i32) i32) mut` permits assignment to the function-pointer binding.
  Grouping does not change function identity, ownership, or the calling convention.
  Identity is structural
  over parameter types (including pointee mutability), return type and `noreturn`; binding-level
  `mut` on parameters is ignored. A function name used as a value, including a qualified `m.f`, has
  its function type; `&f` and `*f` are errors. The name must be a fort function.
  An `extern fn` in value position is an error: the direct call takes its target ABI form from
  the extern declaration (D9.8), and a function-pointer type has no C variable tail (D8.3).
  Wrap a C call in a fort function when C needs a function pointer.
  `null` is a valid function-pointer value; a call of it is the runtime error `null call` in
  both build modes (D10.6). `==`/`!=` compare identity. Function pointers are in the C bootstrap's
  subset
  (`toolchain.md` 7.3): a function pointer is an ordinary `ptr` value and a call through one an
  ordinary `call` in LLVM IR (D19.2), so the bootstrap implements them.
- history: Amended 2026-09-10: an `extern` name was a value like any other, which emitted a
  non-variadic indirect call site against a symbol declared variadic -- no `al` set, no diagnostic,
  and no test that could see it (T-017's review). Amended 2026-09-14 (T-136): a function type was
  written `fn R(P1, P2)` and took markers and suffixes of its own, so `fn i32(i32)[4]` was an array
  of four function pointers and `fn i32(i32) mut f` a function-pointer binding that could be
  assigned to. With the result last there is no token between the return type and the suffix, so
  the suffix can only belong to the return type and both forms lose their spelling; the struct
  wrapper replaces them.
  Amended 2026-09-15 (T-140): direct C extern calls now use the selected target ABI form.
  Function-pointer types stay fixed, and C extern names stay outside value position.
  Amended 2026-10-05: parentheses now permit function types to take outer markers and suffixes.
  The former rule required a struct wrapper for these types.
  Amended 2026-11-11: the rule said that a call of a null function pointer was undefined behavior.
  The user ruled on 2026-11-11: "I don't want anything undefined." The call is now the runtime
  error `null call` (D10.6). The compiler implements this rule in a later change.

### D3.11 The void pointer
- owner: `type-system.md`.
- rule: `void*` is an opaque pointer with no pointee type: no `*`, `->`, indexing or span
  expression. It reaches one storage level all the same, which no expression names and which
  `void mut*` marks writable; `void* mut p` marks the binding instead, so the two are distinct
  and both legal (D5.2, D5.3). A conversion from any pointer or function pointer to `void*`, and
  from `void*` to `u64`, requires `cast`. No cast takes a `void*` to a typed pointer or to a
  function pointer type, and no cast takes an integer to a `void*` (D3.14). So a `void*` goes to C,
  compares with `null` and with another `void*`, and gives its address as a `u64`, and fort code
  reads no storage through it.
- rationale: mutability is a property of storage, not of the type of that storage. A `void*`
  reaches storage whose type is unknown, and whether a callee may write that storage is what a C
  signature states with `const`: `fread(void*)` against `fwrite(const void*)`. Without
  `void mut*` a program marks the pointer's own storage and not the storage behind it, and
  `std.libc` cannot declare `malloc` as an allocation the caller may write.
- history: Amended 2026-09-14 (T-086): until then `void*` had no pointee level at all and
  `void mut*` was the error "'void' is only a return type or the base of 'void*'". The `mut`
  costs no run-time representation, since every pointer is one machine word.
  Amended 2026-10-31: a cast took a `void*` to a typed pointer and a `u64` to a `void*`. The user
  ruled "(A) Close R1-R7" (user, 2026-10-31), and D3.14 now refuses the cast from an integer and
  the cast from a `void*` to a typed pointer. A cast from a `void*` to `u64` stays legal, and a
  cast from a `void*` to a function pointer type was an error before this date.

### D3.12 Type identity
- owner: `type-system.md`.
- rule: Type identity: primitives by name; structs and enums nominally; arrays by element type and
  length; spans, pointers and function types structurally, including mutability levels behind
  indirections (D5.2).

### D3.13 Where equality is defined
- owner: `type-system.md`.
- rule: Equality `==`/`!=` is defined on integers, floats, `bool`, `char`, enums, pointers
  (identity), function pointers (identity) and `string` (contents). It is a compile error on
  structs, fixed arrays and spans. This narrows type-system.md's earlier "all types support ==".

### D3.14 Conversions and casts
- owner: `type-system.md`.
- rule: Conversions. The only implicit conversion is dropping mutability (D5.4). Everything else is
  `cast(expr, Type)` (D6.4). The allowed casts follow. Integer to integer: widening sign- or
  zero-extends by the source's signedness, narrowing truncates, and a same-width sign change
  reinterprets. Integer to float rounds to nearest. Float to integer truncates toward zero and
  saturates at the target's range, and NaN becomes 0. Float to float, `bool` to integer, `char`
  to and from integer, and enum to and from integer are allowed too. So are a typed pointer to a
  typed pointer whose pointee is no larger and no more aligned, any pointer to `void*`, a `void*` to
  `void*`, a pointer or a `void*` to `u64`, and a function pointer to `void*` (the rules of the
  pointers
  below). Casts among
  `string`, `char@`, `u8@`, `char mut@` and `u8 mut@` are allowed. A `mut` in the outermost
  position of a cast target is an error, because a cast result has no binding. A span casts to a
  span of the same element type whose marks differ only in mutability, dropped at any level. The
  drop reaches every level, which the implicit conversion does not, and the rule below refuses an
  addition. Any cast that only drops mutability or ownership, at any level, is allowed, except a
  drop that the rule of the pointer places below refuses. Such a cast is **not** a no-op. D5.4
  and D17.4 cover the drop at a level `k` only when every level between 1 and `k - 1` is
  immutable in the target. The cast alone reaches the rest, where the levels above are read-only.
  `void mut* mut@` converts to `void*@` and to `void mut*@`. No cast takes it to `void* mut@`,
  which would change the type of a pointer place behind the `mut` level 1. Identity is a cast
  too. The result of a cast is `own` exactly
  when its target type says `own`: an `own` source cast to a non-`own` target lends (the result is
  a view), and an
  `own` lvalue cast to an `own` target is a copy that must be written `cast(move(x), ...)`
  (D17.5). The rule below refuses a non-`own` source cast to an `own` target. Forbidden:
  integer to `bool`, any other span-to-span cast (the element type of a span never changes, because
  `len` counts elements), pointer to span, struct or array casts. Casts never trap: float to integer
  is emitted as `llvm.fptosi.sat` or `llvm.fptoui.sat`, whose saturating result is this rule (plain
  `fptosi` would be poison out of range, D19.2).
  **A cast never adds `mut`, from any source.** The target marks a level `mut` only where the
  source marks the level at the same depth `mut` too. Where the source has no such level -- an
  integer, the `void` behind a `void*`, a `string`, or a pointee type the cast reinterprets -- the
  target marks no level below that point. So `cast(cast(p, void*), u8 mut*)` is an error at the
  second cast, and so are `cast(bits, u8 mut*)` from a `u64` and `cast(s, u8 mut@)` from a
  `string`. There is no cast-away-const escape. With `void mut*` in an `extern` (D17.13) this
  leaves `mut` on a reference with no cast escape at all: the one way to a writable reference over
  foreign storage is a declaration that says `void mut*`, which a trusted module writes (D9.8), as
  `std.libc`'s `malloc` does. The audit row of the declaration says why C gives that `mut` (A7 of
  `ownership-design.md` 5.1). No compile rule reaches an `extern` that lies about a C function:
  only a trusted module declares one, and its row states the C function beside it. The library
  holds no `void*` slots: `std.sort` sorts typed elements, and a vector of
  pointers is a typed copy of the pattern of `std.vec` (`stdlib.md` 2.7, 2.10).
  **A cast never adds `own`, from any source.** The target marks a level `own` only where the
  source marks the level at the same depth `own` too. Where the source has no reference at that
  depth -- an integer, the `void` behind a `void*`, or a pointee type the cast reinterprets -- the
  target marks no `own` at that depth or below it. So `cast(p, i32* own)` from an `i32*` is an
  error, and so are `cast(bits, void* own)` from a `u64`, `cast(s, string own)` from a `string`
  and `cast(q, node* own*)` from a `node**`. A fixed-array suffix on one side only ends the
  correspondence of levels, as it does for `mut`: `cast(&arr, node* own*)` from a
  `node* own[2] mut arr` is an error, although a fixed array adds no level (D5.2). This is the
  conservative reading, and a later amendment may relax the `mut` and the `own` walk together. A
  cast carries `own` or drops it, and it never adds it. Ownership enters a program only through
  `new`, through `regrow` and through an `extern` signature that says `own` (D12.2, D17.3, D17.13).
  **No cast makes a pointer from an integer.** No cast takes an integer, a `char`, a `bool`, an
  enum or a float to a pointer, a `void*` or a function pointer type. `null` is the one pointer
  constant (D10.5). A pointer and a `void*` cast to `u64`, and no cast takes the `u64` back. So
  `u64 a = cast(p, u64)` is legal, and `cast(a, i32*)` is the error
  `cannot cast u64 to i32*: a cast never makes a pointer from an integer`.
  **No cast gives a type to a `void*`.** No cast takes a `void*`, with any marks, to a typed
  pointer. A `void*` holds no type and no size, so a cast back could give a larger type than the
  storage has. A cast from a `void*` to a `void*` that keeps or drops marks stays legal, and so
  does a cast to `u64`. So `cast(cast(&x, void*), i64*)` is the error
  `cannot cast void* to i64*: a cast never gives a type to a void*`. A cast from a `void*` to a
  function pointer type keeps the error of the rule of the function pointers below.
  **No cast makes the pointee larger or more aligned.** A cast from a typed pointer to a typed
  pointer, with any marks, needs a target pointee no larger and no more aligned than the source
  pointee. The pointees are the types that level 1 of the source and of the target reach.
  `sizeof` gives their sizes (D3.15), a fixed array `T[N]` as `N` times the size of `T`, and the
  alignment of a type is that of D3.1, a fixed array `T[N]` that of `T`. So
  `cast(&x, i64*)` for an `i32 x` is the error
  `cannot cast i32* to i64*: a cast never makes the pointee larger (4 to 8 bytes)`, and
  `cast(&a, i64*)` for an `i32[2] a` is the error
  `cannot cast i32[2]* to i64*: a cast never makes the alignment larger (4 to 8 bytes)`. A
  pointer to the pointee with the smaller alignment can hold an address that the larger
  alignment does not allow, and a load or a store through it then has an alignment that the
  emitted code assumes and the address does not have. A cast to a pointee of the same size or
  smaller, with the same alignment or a smaller one, stays legal: `cast(&f, u64*)` for an `f64 f`,
  and `cast(&x, u8*)` for an `i64 x`. A cast to a smaller pointee and back to the first type is an
  error at the second cast. The size is read first, so a cast that breaks both rules reports the
  size.
  The reason of the three rules: each such cast gave fort code a pointer to storage whose address
  it did not hold, or a pointer with an alignment that its address does not have. For an `i32[2]
  pair`, `*cast(cast(&pair, u64) + 8, i32*)` read the bytes after `pair`, and for a `struct two {
  i32 x; i32 y; }`, `*cast(&t.x, i64 mut*) = 0` wrote `t.y`. With these rules, the rules of the
  pointer places below, D3.5, D6.9 and the trusted declarations of D9.8, fort code holds a pointer
  only to the storage of an address that it derives from, inside that object (D10.7).
  **The order of the errors.** A cast reports one error: that of the first rule in this order
  that it breaks. First the allowed pairs above, with the pointer from an integer and the type
  for a `void*`; then a `mut` that the cast adds; then an `own` that it adds; then an `own`
  lvalue with no `move`; then the size and then the alignment of the pointee; then a function
  pointer type that the cast changes; then the pointer places of a `mut` cast; and last the
  pointer places of a view. An error of the operand comes before each error of the cast: so
  `cast(s.ptr, i64*)` for an `i32@ s` reports the `.ptr` of D3.5, which no cast takes. So
  `cast(bits, i32 mut*)` for a `u64 bits` reports the pointer from an integer, and
  `cast(&x, i64 mut*)` for an `i32 mut x` reports the size.
  **A `mut` cast keeps the pointer places that its result can change.** The result of a cast can
  change level `k` (D5.2) when its type marks a level from 1 to `k` `mut`: by a store when it
  marks level `k` `mut`, and by a store of another pointer when it marks a level above `k` `mut`.
  At the first level that the result marks `mut`, the storage of the target and the storage of the
  source must hold the same pointer places: the same pointer types at the same bytes, with none
  hidden, none added and none changed. A pointer place is a reference -- a pointer, a `void*`, a
  span or a `string`, `own` or not -- or a function pointer, in the fixed storage of the level: a
  field or an element of a fixed array, at any depth of fields and elements, or the storage itself
  when it is one. An owner place is a pointer place. Two pointer places are the same when their
  types are identical (`type-system.md` 6, D6.2), with the `mut` and `own` marks and the type that
  they reach. So each deeper level, and each storage that a pointer field reaches, has the same
  type on both sides, and the comparison reads no deeper level. Above that first level the result
  is read-only. There the levels of the two types correspond through each reference, and through a
  fixed array only where both types have one; where one chain ends there, the result marks no
  deeper level `mut`. The storage of a span is one element, because each element holds the same
  places. The storage of a `void*` holds no pointer place, and a `string` and an integer reach no
  level. No byte past the end of the storage type of one side holds a pointer place of that side.
  A place that holds no pointer stays free to pun: the bits of a float as an integer, two `u32` as
  one `u64`, an integer as bytes. The error is
  `cannot cast S to T: a 'mut' cast hides the pointer P at byte N` for a place of the source that
  the target does not hold, and `cannot cast S to T: a 'mut' cast adds the pointer P at byte N`
  for a place of the target that the source does not hold, at the cast. ` of level K` follows when
  `K` is 2 or more. A hidden place is named before an added one, each the first in the order of
  the fields and the elements. `N` counts from the start of the storage of the level. A result
  that can change no level, a read-only view, may hide a pointer place, and it adds or changes
  none (the rule of the pointer places of a view below). The reason: through a level that the
  result can change, a store writes any bits into a pointer slot of the source, or the source
  reads bits that no pointer wrote, and an owner that holds such bits frees what is no
  allocation.
  `*cast(&slot, u64 mut*) = cast(&o, u64)` for a `u64 mut* mut slot` makes the next store through
  `slot` write the owner slot `o`; `*cast(&po, u64 mut*) = cast(&fake, u64)` gives `*po` a slot
  that holds no owner; and `del(cast(&x, wrap mut*)->p)` frees the bits of a `u64 mut x`. D17.4
  refuses the implicit form, a dropped mark behind a `mut` level, for the same reason, and this
  rule refuses it to a cast too: `cast(kids, node mut* mut@)` is an error for a
  `node mut* own mut@ own kids`, and so is `cast(slots, void* mut@)` for a `void mut* mut@ slots`.
  **The work limit:** the check takes at most 65536 steps, each a comparison of a run of copies
  with a part of the other side. Past it the check proves nothing, and the cast is an error,
  `cannot cast S to T: the check of a 'mut' cast passes its work limit of 65536 steps`, or
  `the check of a cast` for the walk of the marked places below, with the
  note `the check cannot prove that the cast keeps its pointer places`, as D17.11 treats its limit
  ("Unknown is an error"). The casts of `src`, `std`, `test/fort`, `test/lsp` and `test/lang` take
  10 steps or fewer, but for `fail/casts/027`, which passes the limit on purpose. **No
  exemption:** a cast that is itself an argument of a call of an `extern fn` (D9.8) follows each
  rule of this decision, as each other cast does. C sees no `own` (D17.13), and the audit row of
  a trusted declaration states the C side (D9.8, A7 of `ownership-design.md` 5.1). But an
  argument that hides or adds a pointer place lets C write bits that no pointer wrote into a
  pointer place. For an
  `i32 mut* mut p`, `libc.memcpy(cast(&p, u8 mut*), cast(&bits, u8*), 8)` gave `p` the bits of
  the integer `bits`, and `*p = 9` then wrote an immutable local. An extern whose parameter takes
  storage with pointer places names the type of that storage in the parameter.
  **A cast adds and changes no pointer place, in any view.** A pointer place carries
  a mark in three cases. Its type marks a reference `mut` or `own`, it is a function pointer, or
  a type that it reaches does one of the two. A
  reference reaches its pointee or its element, a fixed array its element, and a struct the type
  of each field, at any depth; the walk enters each struct once, because a struct can reach
  itself, and a struct keeps its answer for the rest of the check. Each struct that the walk
  enters is a step of the work limit, as each comparison is. So at the limit, the verdict of a
  cast can depend on the casts that the checker read before it. It can also depend on the build:
  a build with `--use` checks the modules in another order. A `string`, a `void*` and a function
  pointer reach no type. The walk reads no parameter and no result of a function pointer, so no
  cycle passes through a function type. A function pointer place carries a mark always, whatever
  its parameters and its result. A call through it runs the function that its bits name, and a
  call is no read. At
  level 1 of the result, in a read-only view as in a `mut` one, each pointer place of the target
  that carries a mark must sit at a byte where the source holds a pointer place of the same type
  (`type-system.md` 6, D6.2), the marks included. Each pointer place of the target that carries
  no mark must sit at a byte where the source holds a pointer place of the same type, or of a type
  that differs from it only by `mut` and `own` marks that the target drops. A pointer place of
  the same type reaches the same types, and a drop of marks keeps the types that it reaches, so
  level 1 answers for each deeper level. The storage of a `void*` holds no pointer place, and an
  integer reaches no level, so a view of either that holds a pointer place is an error. So
  `cast(&bits, i32**)` for a `u64 bits` is an error, and `cast(&p, u64**)` for a
  `u64 mut* mut p` drops a mark and stays legal. The error is
  `cannot cast S to T: a cast adds the pointer P at byte N`, for a place that the source does not
  hold and for a place whose type the target changes. Where the
  rule of a `mut` cast refuses the cast too, its error comes first. A struct with no layout
  carries no mark: a struct in error has reported, and a layout waits only in a module-level
  initializer, which D4.6 refuses. The reason: through a pointer place that carries a mark, a
  view that changes no level still writes or frees the storage that the place reaches, and no
  pointer of that type wrote the place. `holder2* g = cast(&bits, holder2*)`, for a `u64 bits`
  that holds the address of a `struct wrapper { u64* own x; }` and a
  `struct holder2 { u64 mut* q; }`, makes `*g->q = 1234` write the owner slot `x`. Through a
  pointer place with no mark, a view reads storage whose address the program does not hold:
  `**cast(&bits, i32**)` reads the local whose address the integer `bits` holds. The type of
  a place must be the same, and a drop of a mark that the implicit conversion makes is no
  exception: `node mut*@ seen = kids` lends, and `cast(kids, node mut*@)` is an error for a
  `node mut* own mut@ own kids`. A fort callback takes a context of a named type and not a
  `void*`, because no cast gives a type to a `void*`: `diag.set_lookup` takes the source store
  that `diag` declares. A comparator of `std.sort` takes typed pointers to two elements
  (`stdlib.md` 2.10).
  **A cast to a function pointer type keeps the type of the function.** A `void*` is its one
  source other than the same type. A `void*` reaches no type, so a cast from a `void*` to a
  function pointer type adds a function pointer, and it is an error:
  `cannot cast void* to fn (u64) void: a cast adds the function pointer fn (u64) void`. The error
  names no byte, because a function pointer value has no storage level. An argument of an
  `extern fn` follows this rule too. No cast takes an integer to a `void*` or to a function
  pointer type (above). A view that adds a function pointer place meets the rule of the pointer
  places of a view above. So a function pointer holds `null`, a fort function of its type (D3.10),
  or a value that C gave (A7). A cast of a function pointer to `void*` stays legal. A read-only
  view may hide a pointer place, and no cast gives the bits a function pointer type again. The
  reason: a call through another function type gives the function arguments that its parameter
  types do not describe. For a `fn take(u64* own p) void`, a call through
  `cast(cast(take, void*), fn (u64) void)` frees the address of a local. C calls a function
  pointer argument the same way. With no mark on
  either side, the call still writes or jumps. A struct parameter or result goes through a hidden
  pointer (`type-system.md` 11.2). So `fn () pair` called as `fn (u64) void` writes its result at
  the address that the integer holds. Bits that no function name gave jump to any code.
  The rules of the pointer places hold for each form. An argument of an
  `extern fn` follows them, and C gives back only storage that C gave or an argument, with no
  `mut` that the argument lacked (A7 of `ownership-design.md` 5.1, D9.8). The examples use these
  structs. `two` holds two `i32`. `holder` holds a
  `u64 count` and a `u64* own data`, and `mirror` a `u64` and a `u64* own`. `wrap` holds one
  `u64* own`. `owner_cb` and `same_cb` hold one `fn (u64* own) void`, and `view_cb` one
  `fn (u64*) void`. `oh` holds one `owner_cb*`, and `vh` one `view_cb*`:

  | Operand                | Cast                              | Result                            |
  |------------------------|-----------------------------------|-----------------------------------|
  | `holder mut h`         | `cast(&h, void mut*)`             | error: hides `u64* own` at byte 8 |
  | `holder mut h`         | `cast(&h, u64*)`                  | ok: `u64` holds no pointer place  |
  | `holder mut h`         | `cast(&h, mirror mut*)`           | ok: the same pointer at byte 8    |
  | `u64* own mut o`       | `cast(&o, u64 mut*)`              | error: hides `u64* own` at byte 0 |
  | `u64 mut* mut s`       | `cast(&s, u64 mut*)`              | error: hides `u64 mut*` at byte 0 |
  | `u64 mut* mut s`       | `cast(&s, u64* mut*)`             | error: the mark changes the type  |
  | `f64 mut f`            | `cast(&f, u64 mut*)`              | ok: no pointer place              |
  | `u64 mut x`            | `cast(&x, wrap mut*)`             | error: adds `u64* own` at byte 0  |
  | `void mut* v`          | `cast(v, holder mut*)`            | error: a type for a `void*`       |
  | `u64* own mut* mut@ k` | `cast(k, u64* mut*@)`             | error: hides at byte 0 of level 2 |
  | `holder mut* own p`    | `cast(move(p), void mut* own)`    | error: hides `u64* own` at byte 8 |
  | `holder[2] mut a`      | `memset(cast(&a, u8 mut*), ...)`  | error: hides `u64* own` at byte 8 |
  | `void* v`              | `cast(v, holder*)`                | error: a type for a `void*`       |
  | `u64 x`                | `cast(&x, wrap*)`                 | error: adds `u64* own` at byte 0  |
  | `u64 bits`             | `cast(bits, wrap*)`               | error: a pointer from an integer  |
  | `u64 bits`             | `cast(bits, void*)`               | error: a pointer from an integer  |
  | `i32* p`               | `cast(p, u64)`                    | ok: a pointer to `u64`            |
  | `two mut t`            | `cast(&t.x, i64 mut*)`            | error: the pointee grows to 8     |
  | `i64 x`                | `cast(&x, u8*)`                   | ok: the pointee is smaller        |
  | `u64 x`                | `cast(&x, u64**)`                 | error: adds `u64*` at byte 0      |
  | `u64 mut* mut p`       | `cast(&p, u64**)`                 | ok: drops the mark of the place   |
  | `u64 mut* mut p`       | `cast(&p, wrap**)`                | error: adds `wrap*` at byte 0     |
  | `holder mut* mut ph`   | `cast(&ph, mirror mut**)`         | error: adds `mirror mut*` at 0    |
  | `holder h`             | `cast(&h, mirror*)`               | ok: the same pointer at byte 8    |
  | `void* v`              | `cast(v, u64**)`                  | error: a type for a `void*`       |
  | `owner_cb o`           | `cast(&o, view_cb*)`              | error: adds `fn (u64*) void` at 0 |
  | `owner_cb o`           | `cast(&o, same_cb*)`              | ok: the same type at byte 0       |
  | `owner_cb o`           | `cast(&o, u64*)`                  | ok: a read-only view hides it     |
  | `oh h`                 | `cast(&h, vh*)`                   | error: adds `view_cb*` at byte 0  |
  | `u64 x`                | `cast(&x, view_cb*)`              | error: adds `fn (u64*) void` at 0 |
  | `void* v`              | `cast(v, fn (u64) void)`          | error: adds the function pointer  |
  | `fn (u64* own) void f` | `cast(f, void*)`                  | ok: a `void*` holds no place      |

- history: Amended 2026-09-14 (T-085): a cast could add `mut` -- to a pointer at any level, to a
  span at any level, from a `void*`, from a `u64` and from a `string` -- which left `mut` on a
  reference a suggestion. The user withdrew the escape on 2026-09-11, `void*` included. The cost,
  measured on the branch: `test/lang/run/casts/005_span_mutability.ft` was rewritten, because its
  subject was the escape; `run/casts/003_pointer_forms.ft` and
  `run/pointers/012_void_mut_pointer.ft` route through `void mut*` instead; and 10 sites of
  `src/fort/check.ft` cast a `const` away as the C bootstrap does, which five field declarations
  now carry instead (`ast.node.sym`, `ast.sym.node`, `ast.sym.owner`, `scope.binding.node` and
  `types.node.decl`).
  Amended 2026-09-14 (T-135): the dropping-cast clause called such a cast "a no-op, since
  the implicit conversions of D5.4 and D17.4 cover it". They do not cover a drop at a level behind a
  mutable level, which is the drop D5.4's own example refuses; `test/fort/types_convert_test.ft:173`
  asserts that `void mut* mut@` does not convert to `void* mut@`, and until T-135 three sites of
  `src/fort` (`gen.ft` twice and `types.ft` once) wrote that cast to perform exactly that drop on
  the result of a `new`. Amended 2026-09-10: spans were called slices (D3.5).
  Amended 2026-09-29 (T-257): a cast could add `own` to a pointer or span. The allowed list held
  "adding `own` to a pointer or span (adoption, D17.3)", and "a non-`own` source cast to an `own`
  target adopts". Adoption existed for memory from C. An `extern` that says `own` (D17.13) already
  covers that memory, and every allocating `extern` in `std` says `own`. The cast was then the one
  way a view of fort memory got a second owner, which D17.14 listed as untracked and no analysis
  can close. The user withdrew adoption on 2026-09-29, as T-085 withdrew the added `mut`.
  Amended 2026-10-26: the rule of a `mut` cast that hides an owner. The user said, on a forged
  `own` through a `mut` view of another type: "We can always retain own for extern callbacks. It
  doesn't affect C-interop." (2026-10-26). The coordinator read it as this static rule, in place
  of an undefined behavior for a `del` of a forged owner. Before, a cast to a `mut` target could
  hide an owner place, and `*cast(&o, u64 mut*) = cast(&y, u64)` compiled; the dropping-cast
  clause allowed each drop of `own`. A count at b30fe51d over `src`, `std`, `test/fort`,
  `test/lsp` and `test/lang` found 4 such casts: `src/fort/session.ft:113`, the context of
  `diag.set_lookup`, and 3 in `test/fort/session_test.ft`. They now cast a
  `session.session_ref`. The same count reads 0 such casts but the 7 arguments of `extern fn`
  calls in `test/lang/run/casts/014_mut_cast_as_an_extern_argument.ft`, which are exempt. The
  count reads no program that a suite holds as text, and two such programs had the cast: hand case
  k1 of `test/fort/owner/oracle_test.ft` now reaches the slot through `memmove`, and the case
  `cast_view` of `test/fort/owner/prover_test.ft` is gone.
  Amended 2026-10-26, a second time: the rule covered level 1 and the owners of the source only,
  and three forms still forged an owner slot: a target that adds an owner, a dropped `own` behind
  a `mut` level 2, and a store of another pointer through a `mut` level 1. The user ruled
  "Generalize" (2026-10-26), and the rule became the rule of the owner places of each level that
  the result can change. The verdicts over the same trees read 0 more casts that break. A review
  of the same day found that the comparison stopped where the chain of the target ended:
  `*cast(&po, u64 mut*) = cast(&fake, u64); del(*po)` compiled and freed a local. Each owner
  place of a deeper level of the source now counts as hidden.
  Amended 2026-10-27: the rule kept the owner places only, so a `mut` view that saw a pointer as
  an integer wrote an owner slot with no owner hidden: `*cast(&slot, u64 mut*) = cast(&o, u64)`
  for a `u64 mut* mut slot`. The user ruled "Full static: no mut punning of pointers"
  (2026-10-27). The rule now keeps every pointer place with its exact type at the first level
  that the result marks `mut`, which also covers a pointer in a field of a struct and the end of
  a chain. The check has a work limit, past which the cast is an error, as D17.11 does. The
  wider rule broke 5 casts of `src` and `std`: `check.nominal_sym` and the two casts that give a
  type its declaration (the declaration is now a `void*`), the context of `diag.set_lookup`
  (now a `void*`), and `std.sort.sort_ptr` (its slots go to `libc.qsort` as an exempt argument).
  The dropping cast to `void* mut@` that a caller of `sort_ptr` made is refused now, and the
  callers hold slots of `void*`.
  Amended 2026-10-30: a read-only view could add or change a pointer place that carries `mut` or
  `own`, and a cast from a `void*` or from an integer could give one, so
  `holder2* g = cast(&bits, holder2*)` and then `*g->q = 1234` wrote an owner slot. The user ruled
  "Forbid it; typed handles" (2026-10-27). Inside that ruling and "Full static: no mut punning of
  pointers", the coordinator ratified four readings (2026-10-30): a mark counts in each type that
  a place reaches; the type of the place is exact, with no exception for a drop that the
  implicit conversion makes; an integer source fails as a `void*` source does; and the exemption
  of an argument of an `extern fn` covers the rule. A count at a3003a00 over `src`, `std`,
  `test/fort`, `test/lsp` and `test/lang` found 18 such casts outside `test/lang/fail`: 7 in
  `src/fort`, 1 in `test/fort` and 10 in `test/lang/run`. The 7 read two back-references and a
  callback context through `void*`: `types.node.decl` as `ast.sym*`, `scope.binding.module` as
  `modules.module*`, and the context of `diag.set_lookup`. They are now an index into the
  symbols of the checker, an index into the module set and the source store that `diag`
  declares, and the layout of a struct keeps its fields, so a reader of the fields needs no
  declaration. The same count reads 0 casts outside `test/lang/fail`.
  Reviews of 2026-10-30 and 2026-10-31 named a third form outside the guarantee. It was a
  read-only view that added or changed a function pointer place, at level 1 or at level 2. A
  struct keeps the answer of the walk of the marks, and each struct entered is a step of the work
  limit. So at the limit, the verdict of a cast can depend on the casts before it and on the build.
  Amended 2026-10-31: a function pointer carried no mark, and a cast from a `void*` to a function
  pointer type was legal. So `cast(cast(take, void*), fn (u64) void)` and a read-only view such
  as `cast(&o, view_cb*)` gave a function another type, and a call through it freed a local. With
  no mark on either side, a call through bits that no function name gave jumped to any code. A
  struct result went through its hidden pointer to the address that an integer held. The user
  ruled "A: always marked" (2026-10-31). A function pointer place carries a mark, and a cast from
  a `void*` to a function pointer type is an error. A count at 924d133e over `src`, `std`,
  `test/fort`, `test/lsp` and `test/lang` found 3 such casts, each in `test/lang/run`.
  `casts/003_pointer_forms.ft` and `pointers/007` cast a `void*` back to a function pointer type,
  and `casts/016` read a struct with a function pointer field from an integer. They now keep the
  function pointer in its own type. A rule that read only the marks of the parameters and of the
  result found 0 casts. It kept the jump and the write through the hidden result. A review
  of the same day gave `qsort` an exempt `cast(code, fn (void*, void*) i32)` for a `void* code`
  that held a function that frees its first argument. The run freed a local, so the exemption
  does not cover a cast to a function pointer type. An exempt view that added a function pointer
  place over an integer compiled too, and C could call it. So the exemption now covers no
  function pointer place. The exemption of a place that carries `mut` or `own` and reaches no
  function pointer stays. The five trees hold 3 such casts, and they stay legal.
  Amended 2026-10-31: a cast took a `u64` to a pointer or a `void*`, a `void*` to a typed
  pointer, and a typed pointer to a larger pointee. A read-only view added or changed a pointer
  place that carries no mark, and an argument of an `extern fn` was exempt from the rules of the
  pointer places. Each gave fort code a pointer to storage whose address it did not hold, and
  D10.7 made an access to a local through such a value undefined. The user ruled "No undefined
  behavior. Fix with compile time guarantees" and "(A) Close R1-R7" (user, 2026-10-31). A count
  at 855b512f over `src`, `std`, `test/fort`, `test/lsp`, `test/lang` and `test/library`, with a
  checker that marked each site, found 14 casts from an integer, 104 casts from a `void*`, 0 casts
  to a larger pointee, 4 views that add or change a pointer place when the types are compared
  exactly (2 of them only drop marks and stay legal), and 19 exempt arguments of an `extern fn`, 1
  of them in `std.sort.sort_ptr`.
  Amended 2026-11-02: the rule cited the compile rule of D17.13 for the `mut` of a pointer that C
  gives, and said that no rule reaches an `extern` that lies. The user directed: "Rework the
  design at the correct, i.e. vaguest/weakest link and course correct" (user, 2026-11-02). Only a
  trusted module declares an extern now, and its audit row states the `mut` that C gives (D9.8,
  A7). The casts of this decision do not change, and an argument of an `extern fn` keeps no
  exemption from them.
  Amended 2026-11-11: the rule said "No form stays outside the guarantee of the rules of the
  pointer places." The user ruled on 2026-11-11: "I don't want anything undefined." D10.7 now
  keeps the words "outside the guarantee" for the trusted premise only, so the sentence says that
  the rules hold for each form. The meaning of that sentence did not change. The rule also named
  `new` and an `extern` signature as the two sources of ownership. `regrow` is a third source
  (D12.2), and the compiler implements it in a later change.

### D3.15 sizeof
- owner: `type-system.md`.
- rule: `sizeof(Type)` takes a type only, yields an untyped integer constant (D4). `sizeof` of
  `void` is an error. `sizeof(T@)` and `sizeof(string)` are 16; function pointers are 8; `bool` and
  `char` are 1; enums are 4. There is no `alignof` in v1.

### D3.16 No type inference and no type aliases
- owner: `type-system.md`.
- rule: No type inference (`var`/`auto`) and no type aliases in v1.

## D4 Untyped constants and constant expressions

### D4.1 Untyped constants take their type from context
- owner: `type-system.md` (Constants), `core-language.md` (Literals).
- rule: Integer, float and char literals are untyped constants. An untyped constant takes its type
  from context: the declared type of the variable being initialized or assigned, the other operand
  of a binary operator, the parameter type, the return type, the `case` operand type, or an index,
  span-bound or `new` count position (any integer type is fine there; a negative constant in such a
  position is a compile error). This is the Go model. A `cast` is not a context: in `cast(c, T)` an
  untyped `c` first takes its default type (D4.5) and is then converted to `T` with runtime
  semantics (D4.4). The count operand of a shift is not a context either: in `u64 m = 1 << n;` the
  untyped `1` takes `u64` from the declaration, whatever the type of `n`; with no enclosing context
  it takes its default type.

### D4.2 Contextual conversion
- owner: `type-system.md` (Constants), `core-language.md` (Literals).
- rule: Contextual conversion is checked at compile time. An untyped integer may become any integer
  type it fits in, or any float type. An untyped float may become only a float type, never an
  integer type even when integral (`i32 x = 2.0;` is an error). `u32 x = -1;` and `u8 b = 256;` are
  errors.

### D4.3 Char literals in an integer context
- owner: `type-system.md` (Constants), `core-language.md` (Literals).
- rule: A char literal is an untyped constant whose default type is `char`; in an integer context it
  takes that integer type (`cast(c, i32) - '0'` and `u8 b = 'a';` are fine). An integer literal
  never becomes `char` implicitly (`char c = 65;` is an error; use `cast`).

### D4.4 Constant folding
- owner: `type-system.md` (Constants), `core-language.md` (Literals).
- rule: Arithmetic among untyped constants folds at compile time: integer with integer stays an
  untyped integer (`1 / 2` is `0`, so `f64 d = 1 / 2;` is `0.0`); integer with float becomes an
  untyped float; `~c` on an untyped integer is `-c - 1`, so `u32 m = ~0;` is an error (write
  `0xFFFFFFFF`); constant `/` and `%` truncate toward zero exactly as at runtime (D6.13); `& | ^` on
  untyped integers operate on the infinite two's-complement extension of the values (Go's rule; `-1
  & 0xFFFFFFFFFFFFFFFF` is `18446744073709551615`), and only `^` can leave the range; shifts among
  untyped constants fold exactly too, with a count in `0..63`, `<<` an exact multiplication and `>>`
  a floor division (`-3 >> 1` is `-2`), so `i32 x = 1 << 31;` is an error (2147483648 does not fit
  `i32`) while `cast(1 << 31, i32)` is `-2147483648` and `one << 31` on an `i32` variable `one` is
  `-2147483648` (D6.2). Untyped integers are evaluated exactly in the range `[-2^63, 2^64 - 1]`; any
  intermediate outside it, a shift count outside `0..63`, and constant division by zero, are compile
  errors. Untyped floats are evaluated as `f64`. `cast` on a constant has runtime semantics
  (`cast(0x80000000, i32)` is `-2147483648`, `cast(-1, u32)` is `4294967295`). A float constant that
  is not finite in the target type is an error.
- history: Note 2026-09-12 (T-041, the first implementation of floats): "evaluated as `f64`" is two
  roundings for an `f32` context, and the text is read as written. A literal is rounded to binary64,
  and the constant then takes `f32` from its context (D4.2), which rounds again. The two differ from
  one rounding exactly when the literal lands on a binary64 value midway between two binary32
  values, where the second rounding is a tie and goes to the even mantissa: `f32 x =
  1.000000059604644776257986737988403547205962240695953369140625;` is `1.0` in fort and `1.0000001`
  in C, whose `strtof` rounds the decimal straight to binary32
  (`run/constants/011_float_two_roundings.ft`). No other class of literal can tell the two apart.
  The rule stands as written: one evaluation type for every untyped float keeps the folding of this
  decision in one format, and a second reading would need a rule for every mixed expression.

### D4.5 Default types with no context
- owner: `type-system.md` (Constants), `core-language.md` (Literals).
- rule: With no context at all (for example an argument to `print`), an untyped integer becomes
  `i32` if it fits, otherwise `i64`, otherwise it is an error; an untyped float becomes `f64`; a
  char literal becomes `char`.
- history: Note 2026-09-13 (T-117): "if it fits" reads on an untyped expression that folded to no
  value as well as on a folded constant. The authority is D4.1's last sentence, quoted here as it
  stood on 2026-09-13: "The count operand of a shift is not a context either: in `u64 m = 1 << n;`
  the untyped `1` takes `u64` from the declaration, whatever the type of `n`; with no enclosing
  context it takes its default type." That sentence routes the shifted **constant** of
  `4294967296 << n` to this rule, and the count of the shift changes nothing. So this rule answers
  for a constant that stands inside an expression with no folded value.
  The expression takes `i32` when every constant that meets the type fits `i32`, and `i64` when
  one of them does not. A constant that fits neither is the error. The constants that meet the
  type are the ones D4.1 sends the context to. One type covers the whole expression, which D6.2
  settles and this rule does not: with no promotion between two integer types, two types inside
  one untyped expression would make `1 + (4294967296 << n)` an error.
  A node that folded stands for its whole subtree, because D4.4 folds exactly and `2147483648 - 1`
  is the constant 2147483647: `(2147483648 - 1) << n` takes `i32` and `(2147483647 + 1) << n`
  takes `i64`.
  The other reading gives "otherwise `i64`" to a folded constant alone. D4.1's last sentence
  refuses it: it sends the shifted constant of `3000000000 << n` to this rule exactly as
  `print(3000000000)` reaches it, and no decision gives the two a different answer. Both compilers
  refused the wide case until this note.
  `run/constants/012_untyped_constant_wider_than_i32.ft` and
  `run/errors/033_shift_of_a_wide_default_typed_constant.ft` hold the rule.
  Note 2026-09-14 (T-124): the note above answers for one clause of the three, and the same walk
  answers for all three. One type covers an expression that folded to no value, which D6.2
  forces, so its constants settle on one clause of this rule. **The clause that wins is the
  strongest any constant of the expression asks for, in this order: the float clause, then the
  char clause, then the integer clause.** A fold comes first and is not this rule: `print(1 +
  2.5)` is the untyped float 3.5 by D4.4, so no default type is chosen for the `1` at all.
  The integer clause wins over the char clause because a char literal takes an integer type in an
  integer context while an integer constant never becomes `char` (D4.3), so `c ? 'a' : 98` is an
  `i32` in which the char literal is its code point. The char clause and the integer clause win
  over the float clause because no decision requires an untyped integer or a char literal to take
  a float type. D4.2 permits an untyped integer to take one in a float **context**; with no
  context this rule answers, and the answer it keeps for one untyped expression is the one the
  integer clause gave.
  Unary `-` and `~` are not one untyped expression with what stands beside them, and they answer
  differently. Each gives an operand that folded to no value its default type at once and alone,
  so `-(c ? 1.5 : 2.5)` is a **typed** `f64` by the float clause. A constant beside it then takes
  `f64` from a typed operand, as it takes a type from any typed operand (D4.1), so
  `-(c ? 1.5 : 2.5) + 1` is `-0.5` while `(c ? 1.5 : 2.5) + 1` is the error above. That is the
  float clause working, followed by an ordinary context; it is not two clauses meeting inside one
  expression. Unary `!` takes a `bool` operand and gives the constant that context instead, so
  `!(c ? 1.5 : 2.5)` reports "a float constant does not become bool".
  The type this rule chooses is not always a type every constant of the expression can take. D4.2
  and D4.3 decide that, one constant at a time, and a constant that cannot take it is the error.
  So `c ? 1 : 2.5` is an `i32` and reports "a float constant does not become i32", `c ? 'a' : 1.5`
  is a `char` and reports "a float constant does not become char", and
  `c ? 9223372036854775808 : 1.5` reports the integer against `i64`, which is this rule's own
  tail. `c ? 1.5 : 2.5` is an `f64`, because every constant in it is a float.
  The type this rule chooses then meets the operand rules of D6.2, at the point a context fixes
  it. The operands of an expression that folded to no value carry no value, so the operand rules
  cannot read their kind where the operator stands and are applied again where the type is known:
  `'a' << n` and `(c ? 1.5 : 2.5) & (c ? 2.5 : 3.5)` are errors. A constant that does not fit the
  type is reported first, so `char c = 1 << n;` names the integer constant and not the operand
  rule: the left operand there is the `1`.
  Two expressions fold to no value: a shift whose count is a variable, and a `?:` whose condition
  is a run-time value. A shift takes an integer left operand, so a `?:` is the only expression
  that shows the char clause or the float clause of this rule at run time. `'a' << n` printed 97
  and exited 0 in both compilers until this note.
  `run/constants/013_default_type_of_a_char_and_a_float.ft`,
  `fail/operators/018_char_left_operand_of_a_shift.ft` and
  `fail/constants/010_float_in_integer_context.ft` hold the three.

### D4.6 Constant expressions
- owner: `type-system.md` (Constants), `core-language.md` (Literals).
- rule: Constant expressions (required for array lengths, `case` labels, enum values and
  module-level initializers): literals, `true`, `false`, `null`, module-level immutable declarations
  with constant initializers (from any module), enum members, `sizeof`, `.len` of any expression of
  fixed-array type (the operand is not evaluated, so `m[i].len` is constant for `i32[3][4] m`),
  `$cfg` values (D21.1), unary `- ! ~`, the binary arithmetic, wrapping, bitwise, shift,
  comparison and logical operators,
  `?:`, `cast` among numeric types, `char` and enums (so `cast(color.blue, i32) + 1` may size an
  array), parentheses, and struct or array literals whose leaves are constant expressions. Not
  constant: calls, `&` (except `&global` in module-level initializers, D7.10), field access,
  indexing, span expressions, `.len` of spans or strings, reads of `mut` globals, `null` in a
  `cast`. Typed constant folding respects the declared type and applies every checked-mode rule at
  compile time (overflow, shift count, division by zero, `MIN / -1` and `MIN % -1` are all compile
  errors in a typed constant): `i32 A = 2147483647;` then `A + 1` is a compile error, not a runtime
  trap. Constant references are evaluated lazily with cycle detection; `i32 A = B; i32 B = A;` is an
  error.
- history: Amended 2026-09-16 (T-156): `$cfg` values were not constant expressions.

## D5 Mutability

### D5.1 Immutable by default
- owner: `core-language.md` (Declarations and mutability), `type-system.md` (Mutability levels).
- rule: Everything is immutable unless marked `mut`. This applies to variables, parameters, the
  targets of pointers and the elements of spans.

### D5.2 Storage levels
- owner: `core-language.md` (Declarations and mutability), `type-system.md` (Mutability levels).
- rule: Storage levels. A declared type is a chain of storage levels numbered from the binding
  inward: level 0 is the binding's own storage; level 1 is the storage reached through the outermost
  indirection (the `*` or `@` whose value the binding holds); level 2 the storage reached through
  the next indirection, and so on. With the suffix-reading rules of D3.6, the outermost indirection
  is always the last reference suffix: of `node**` the last `*` (level 1 holds a `node*`, level 2 a
  `node`), of `node*@` the `@` (level 1 holds `node*` elements, level 2 the nodes), of `i32@@` the
  last `@`, and of `u8@*` the trailing `*` (level 1 holds the span header, level 2 the bytes). Fixed
  arrays and structs do not add a level: their elements and fields share the storage of the value
  that contains them. `string` has a single level (its characters are never mutable). `void*` has
  two: the binding and the storage it reaches, whose type is unknown and whose mutability
  `void mut*` marks (D3.11).
- history: Amended 2026-09-14 (T-086): a `void*` had a single level, like a `string`. Amended
  2026-09-10: spans were called slices (D3.5).

### D5.3 Where a mut marker goes
- owner: `core-language.md` (Declarations and mutability), `type-system.md` (Mutability levels).
- rule: Placement rule. A `mut` marks the storage of the type element it follows: after the base
  type, values of that type (`node mut*` points to writable nodes, `u8 mut@` is a span of writable
  bytes); after a `*`, the pointer that suffix introduces, that is, the storage holding it (`node*
  mut p` is rebindable); after an `@`, the span header (`u8@ mut s`); after a fixed-array suffix,
  the array, whose elements share its storage (D5.2), so `i32[4] mut a` marks both and `i32 mut[4]`
  is an error ("mark the array after its length"). Nothing precedes the base type: `mut node* p` is
  an error ("write `node mut* p` or `node* mut p`"). Each storage level has exactly one position, so
  a doubled marker does not parse. Parentheses preserve these storage positions (D3.6).
  The outermost position is the
  binding's own storage, so the `mut` immediately before the name says the binding is assignable,
  for `i32 mut x`, `node* mut p` and `u8@ mut s` alike; `string mut s` is rebindable and `string`
  has no element position (D5.2); `void* mut p` marks the binding and `void mut* p` the storage
  the pointer reaches, and both are legal (D3.11).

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
  | `void* mut vp`       | yes               | no expression reaches it           |
  | `void mut* vp`       | no                | no expression reaches it           |
  | `string mut s`       | yes               | never                              |

- rationale: one rule with no exceptions, C's east-const (`int const x`, `node const* p`, `node*
  const p`) with the default inverted, and the same rule places `own` (D17.2); because reference
  suffixes read inside-out (D3.6), the binding's marker occupies the outermost type position,
  and no combination is unspellable.
- history: Amended 2026-09-14 (T-086): the rule said "`void* mut p` is legal and `void mut*` is
  not", and the table held neither row. Amended 2026-09-10: until then a `mut` before the base type
  marked every level including
  the binding and a postfix `mut` marked the storage holding that pointer or header, which made the
  front `mut` mean the variable for scalars and the data for pointers, swapped C's positions, and
  left "writable target, fixed binding" unspellable. Amended 2026-09-10: spans were called slices
  (D3.5).

  Amended 2026-10-05: parentheses permit multiple spellings of one type.
  Each storage position still accepts at most one `mut`.

### D5.4 Dropping mutability
- owner: `core-language.md` (Declarations and mutability), `type-system.md` (Mutability levels).
- rule: Dropping mutability is the one implicit conversion. Level 0 (the receiving binding) is
  unconstrained. For a level `k >= 1`, mutability may be dropped only if every level between 1 and
  `k - 1` is immutable in the target type. So `node mut* mut@` converts to `node*@` and to `node
  mut*@`, and converting it to `node* mut@` is refused (a mutable slot could then hold a pointer to
  what the source still sees as a mutable node). This closes the C `T** -> const T**` hole with a
  short recursive check. Nothing adds mutability: no implicit conversion and no cast (D3.14).
  Dropping `own` (D17.4) is the
  other implicit conversion and follows the same monotone shape. The drop applies to initialization,
  assignment, argument passing and `return` only: comparison and `?:` require identical types,
  mutability levels included (D6.2).
- history: Amended 2026-09-14 (T-085): "adding mutability requires `cast`" named an escape the
  cast no longer has. Amended 2026-09-11: the last sentence is a signpost added after T-027 read
  this decision to ask whether `char*` compares with `char mut*` and found no answer here.

### D5.5 Struct fields and return types
- owner: `core-language.md` (Declarations and mutability), `type-system.md` (Mutability levels).
- rule: Struct fields. A field's own storage is as mutable as the struct value that contains it
  (level 0 of the field is inherited from the access path), so the outermost position of a field
  type never carries `mut`: `i32 mut count` and `node* mut next` are errors ("a field's own storage
  follows its struct"), while `node mut* next` marks the node behind the field. A return type has no
  binding, so its outermost position never carries `mut` either: `fn find() node mut*` is fine,
  `fn find() node* mut` and `fn f() i32 mut` are errors.

### D5.6 Parameters
- owner: `core-language.md` (Declarations and mutability), `type-system.md` (Mutability levels).
- rule: Parameters. `mut` on a parameter follows D5.3; in the outermost position (`i32 mut n`,
  `node* mut p`) it makes the callee's local copy assignable. Function-type identity ignores that
  position (D3.10).

### D5.7 The mutability of an lvalue
- owner: `core-language.md` (Declarations and mutability), `type-system.md` (Mutability levels).
- rule: Mutability of an lvalue (D6.7): a variable has its level-0 bit; `*p` and `p->f` have level 1
  of `p`'s type; `e.f` and `e[i]` on a fixed array have the mutability of `e`; `s[i]` on a span has
  level 1 of `s`'s type; `str[i]` is immutable. Assignment, compound assignment, `++`, `--` and `&`
  producing a `T mut*` all require a mutable lvalue.

### D5.8 The types of & and new
- owner: `core-language.md` (Declarations and mutability), `type-system.md` (Mutability levels).
- rule: `&e` has type `T*` where the level-1 bit is the mutability of `e` and deeper levels come
  from `e`'s type. `new` returns the storage it allocates writable and the reference it creates
  `own`, with no outermost `mut` (an rvalue has no binding): `new(T)` returns `T mut* own`,
  `new(T, n)` returns `T mut@ own` (D17.3). The `mut` that `new` supplies is the outermost position
  of `T`, which is the storage it allocates; every position below it is the one the program wrote,
  so the element type of the result is the element type written (D10.2).
- history: Amended 2026-09-14 (T-135): `new` returned the storage writable "at every level", which
  marked positions it does not allocate, and no `mut` parsed inside `new(...)` to say otherwise.

### D5.9 The shallow model
- owner: `core-language.md` (Declarations and mutability), `type-system.md` (Mutability levels).
- rule: Shallow model. Immutability of a variable never propagates through a pointer or span it
  contains; the levels behind an indirection are fixed by the type. `node n` with a field `node mut*
  next`: `n.value = 1` is an error, `n.next->value = 1` is allowed.

## D6 Expressions and evaluation

### D6.1 Operator precedence
- owner: `core-language.md` (Expressions).
- rule: Precedence, highest first: primary (`()` `[]` `.` `->` calls, span expressions, `cast`,
  `sizeof`, `new`, struct and array literals); unary (`! ~ - * &`); `* / % *%`; `+ - +% -%`; `<<
  >>`; `< <= > >=`; `== !=`; `&`; `^`; `|`; `&&`; `||`; `?:` (right-associative). Assignment is a
  statement, not an expression (D7.2). There is no comma operator and no unary `+`.

### D6.2 Operand rules
- owner: `core-language.md` (Expressions).
- rule: Operand rules. Arithmetic `+ - * / %` and wrapping `+% -% *%`: both operands the same
  integer type, or the same float type (`%` and the wrapping forms are integer-only). Unary `-`:
  signed integers and floats only. Bitwise `& | ^ ~`: integers only, same type. Shifts `<< >>`: left
  operand any integer type, right operand any integer type or untyped constant; the result has the
  left operand's type; a constant count that is negative or at least the width of the left operand's
  type is a compile error; `>>` is arithmetic for signed and logical for unsigned types; `<<`
  discards the bits shifted out and never checks for overflow (`1 << 31` on `i32` is `-2147483648`
  in both build modes). Comparisons: same type, ordering only on integers, floats and `char`. `! &&
  ||`: `bool` only. Every mixed-type operation is an error; there is no promotion, not even for
  `u8`/`i8`. "Same type" for comparison and `?:` operands means identical, mutability levels
  included; the implicit drop of D5.4 applies only to initialization, assignment, argument passing
  and `return`. Ownership is the exception: `==`, `!=` and `?:` operands lend, so an `own` and a
  non-`own` operand of the same underlying type compare, and `?:` yields an `own` value only when
  both operands are `own` rvalues or `null` (D17.4).

### D6.3 Evaluation order
- owner: `core-language.md` (Expressions).
- rule: Evaluation order is left to right for operands, arguments, and struct and array literal
  fields. `&&`, `||` and `?:` evaluate only what they need. For an assignment the target's address,
  including any index and its bounds check, is computed before the right-hand side; compound
  assignment computes the target once. Temporaries live until the end of the enclosing statement.
  An aggregate literal reads every member before the destination changes, so `s = pair{s.b, s.a}`
  swaps the two fields. A store of an aggregate reads the whole source before it changes the
  destination. Two places can overlap in part, because two view casts of one pointer can name them
  (D3.14). The destination then gets the bytes that the source held before the store: for an
  `i32[4]` that holds `{1, 2, 3, 4}`, a copy of its elements 0 to 2 onto its elements 1 to 3 gives
  `{1, 1, 2, 3}`. An index evaluates its base to determine its value or storage, then its
  index.
  A span or `string` index reads a stored base header after the index. A span expression evaluates
  its base, then evaluates its explicit lower and upper bounds in that order.
  It reads a stored span or `string` base header after those bounds. An absent upper bound uses
  the length from that read. A base rvalue keeps the header produced during base evaluation.
  The span or `string` operation checks bounds after it reads the header.
- history: Amended 2026-09-28 (T-209): the rule said nothing about a literal that reads its own
  destination, and the emitter wrote such a literal member by member, so `s = pair{s.b, s.a}`
  gave `s.b, s.b`. The user ruled for the swap. The emitter keeps the old behavior until the FIR
  migration replaces it (`fir.md` 12.5). Amended 2026-10-02: the user selected the
  existing order for a stored span or `string` header after the index or explicit bounds.
  History 2026-10-06: the direct path is gone (`fir.md` 16), and the FIR translator reads every
  member of a literal before its first store. The rule text did not change.
  `run/structs/015_literal_reads_destination.ft` holds the swap.
  Amended 2026-11-11: the rule gave no result for a store of an aggregate whose source and
  destination overlap in part, and D19.3 named `llvm.memcpy`, which has no defined result for such
  an overlap. The user ruled on 2026-11-11: "I don't want anything undefined." Probed for the copy
  of the rule: a build with `-Xcc -O0` printed `1 1 2 2`, and a build with `-Xcc -O1`, a build
  with `-Xcc -O2` and `--fir-run` printed `1 1 2 3`. The compiler implements this rule in a later
  change.

### D6.4 The cast form
- owner: `core-language.md` (Expressions).
- rule: Casts are `cast(expr, Type)`, a keyword form so the parser never has to guess whether a
  parenthesized name is a type. Semantics in D3.14.
- rationale: user decision.

### D6.5 Struct and array literals
- owner: `core-language.md` (Expressions).
- rule: Struct literals `point{1, 2}` (positional, every field, in order) and `point{.x = 1, .y =
  2}` (designated, any order, omitted fields zeroed, no mixing with positional, no duplicates;
  designated form for structs only) are expressions. `point{}` is all-zero. Typed array literals
  `i32[3]{1, 2, 3}` must have exactly `N` elements or be `{}`. A bare `{...}` is allowed only as the
  initializer of a declaration (local, global, `for` init) whose type is a struct or array, and
  nested inside another literal; `= {}` zero-initializes any aggregate, span, string or enum; `i32 x
  = {};` is an error. Trailing commas are allowed in brace lists and enum bodies, not in parameter
  or argument lists. `IDENT {` is never a block because every control-flow condition is
  parenthesized and every body is braced.

### D6.6 The conditional operator
- owner: `core-language.md` (Expressions).
- rule: `?:` requires a `bool` condition and two operands of one type; untyped constants adopt the
  other operand's type.

### D6.7 Lvalues
- owner: `core-language.md` (Expressions).
- rule: Lvalues: variables and parameters, module-level constants and globals, `*p`, `p->f`, `e.f`
  where `e` is an lvalue, `e[i]` where `e` is an lvalue fixed array or any span or string
  expression, and parenthesized lvalues (a constant is an immutable lvalue: addressable and the
  operand of a span expression, never assignable). `.len` and `.ptr` are never lvalues. Field access
  and indexing on an rvalue struct or array are allowed and yield rvalues (copied through a
  temporary). `&e` requires an lvalue. Returning the address of a local or a span of a local array
  is not diagnosed. The local is in frame storage, and the result points at dead storage after the
  return (D10.9): the behavior is defined.
- history: Amended 2026-11-11: the rule said that a return of the address of a local, or of a span
  of a local array, was "documented undefined behavior, as in C". The user ruled on 2026-11-11:
  "I don't want anything undefined." The result now points at dead storage (D10.9). The compiler
  implements this rule in a later change.

### D6.8 Indexing
- owner: `core-language.md` (Expressions).
- rule: Indexing `e[i]`: `e` is a fixed array, span or string; `i` is any integer type or an untyped
  constant. Signed indices are sign-extended, unsigned zero-extended, and one unsigned comparison
  against the length catches negatives. Out of range is a runtime error (D10.6); a constant index
  out of range for a fixed array is a compile error. Pointers cannot be indexed.

### D6.9 Span expressions
- owner: `core-language.md` (Expressions).
- rule: Span expressions `e[lo..hi]`, `e[lo..]`, `e[..hi]`, `e[..]`: `e` is a fixed array (lvalue
  only), a span, or a string; bounds are any integer type or untyped constants; the result is a span
  (or string) whose mutability is that of `e`'s elements. The runtime check is `0 <= lo <= hi <=
  len`, relative to the operand, not the original allocation. No span can be taken of a `void*`.
  **Spans of raw pointers in the standard library.** Each span expression of a `T*` or a
  `T mut*` is the error `cannot take a span of T*: a pointer has no length`, except in the
  bodies below. A pointer holds no length, so the bounds can reach past the object.
  `str.from_cstr(char* p) string` makes
  `p[0..libc.strlen(p)]` of a C string that C gave, or of the address of an element of a buffer
  that C wrote a C string into, as `getcwd` does, and it trusts that a NUL ends `p` inside its
  storage; it takes no `.ptr` (D3.5); and `rt.args_init(i32
  argc, char* mut* argv)` makes `argv[0..argc]` from the values that C passes to `main`.
  The body of `std.sys.copy_environment` in a standard source root can take a span
  of a `char**`. It reads one vector slot at a time through the first null slot (D9.8).
  In these bodies, `p[lo..hi]` on an allowed pointer type produces a span with no bounds check.
  The forms `p[lo..]`, `p[..hi]` and `p[..]` stay errors. All other bodies reject a span of a
  raw pointer. So the functions of `std.rt` that made
  a span of a pointer and a length take a span or a string: `rt.print_str` and `rt.panic` take a
  `string`, `rt.print_enum` takes an `enum_member@`, and `rt.scan` takes the span of its buffer.
  `rt.emit_cstr` and `rt.message_cstr` do not exist: a caller gives `str.from_cstr(p)` to
  `rt.emit_str` or to `rt.message_str`. `rt.str_eq` makes no span: it gives its
  pointers and lengths to `memcmp` (A7). A `char*` that the compiler gives as a C string,
  the file of a position or the name of an enum member, keeps its type, and `std.rt` reads it
  through `str.from_cstr`.
  `rt.args_init` gets each argument string through `str.from_cstr`. Only the `main` that the
  compiler emits calls `rt.args_init` (`toolchain.md` 6 item 22): each name of it in source, a
  call or a function value, is the error
  `'std.rt.args_init' belongs to the start of the program`, in `std.rt` too. Only a trusted module
  names `str.from_cstr`, because it takes a `char*`: it is a boundary function (D9.8). Another
  module gets the text of a C string from a function of `std` that gives a `string`, and the C
  string in a buffer through `str.from_cbuf(u8@ b)`, which makes no span of a raw pointer: it reads
  only the `b.len` bytes of `b` and panics when none of them is a NUL (D3.5). A span of a fixed
  array, of a span and
  of a string stays legal everywhere,
  with its check. So `i32 mut@ s = px[0..2]` for an `i32 mut* px` is an error, and in a trusted
  module `string v = str.from_cstr(libc.getenv(&name[0]))` gives the value of a variable of the
  environment; another module calls `sys.env`.
- history: Amended 2026-09-10: the operation was called slicing and its result a slice (D3.5).
  Amended 2026-10-31: `p[lo..hi]` on a raw pointer was legal in each module, with no check, as the
  escape for foreign memory. For a `struct two { i32 x; i32 y; }`, `(&t.x)[0..2]` wrote `t.y`.
  The user ruled "(A) Close R1-R7" (user, 2026-10-31). A count at 855b512f found 24 such spans:
  3 in `src`, 9 in `std` and 12 in `test/lang`. Of the 9 in `std`, 7 can take a span or a string
  that the compiler passes; `str.from_cstr` and `rt.args_init` get a bare pointer from C. The
  coordinator ratified on 2026-10-31 the exception of these two functions, in place of each
  module of `std`.
  Amended 2026-11-01: the rule said that `rt.emit_cstr` and `rt.message_cstr` take a `string`.
  With a `string` each would do what `rt.emit_str` and `rt.message_str` do, so `std.rt` removed
  both, and their callers give `str.from_cstr(p)` to the `_str` entries. The coordinator ratified
  the removal on 2026-11-01.
  Amended 2026-11-01: the rule named `str.from_cstr` as the one way to wrap a C string that C
  wrote into a buffer of fort code, and its argument could be the `.ptr` of the buffer, so strlen
  read past an empty span or past a buffer with no NUL. The user ruled "Bounded scan" (user,
  2026-11-01): `str.from_cstr` takes no `.ptr`, and `str.from_cbuf` wraps such a buffer with a
  bound.
  Amended 2026-11-02: each module could call `str.from_cstr`, so `str.from_cstr(&buf[0])` read
  past a buffer of fort storage that held no NUL. The user ruled "Mark C-given pointers" (user,
  2026-11-01): a mark on each pointer that C gives, and only such a pointer for `str.from_cstr`.
  The user then directed: "Rework the design at the correct, i.e. vaguest/weakest link and course
  correct" (user, 2026-11-02), and the coordinator ruled that only a trusted module calls an
  extern or `str.from_cstr` (D9.8). The C-given mark goes, because `str.from_cstr` becomes
  trusted-only; the effect of the user ruling "Mark C-given pointers" (no unbounded scan of fort
  storage outside audited code) holds. A count at c04d6836 (by text) found 45 calls of
  `str.from_cstr` outside `std`: 25 in `src`, 10 in `test/fort`, 3 in `test/lang/run` and 7 in
  `test/lang/fail`. On 2026-11-03 the coordinator ruled that each boundary function is
  trusted-only (D9.8); `str.from_cstr` is one, because its parameter is a `char*`.
  Amended 2026-12-08: The Linux environment copy reads one slot of the current vector at a time.
  The exception applies to `char**` in the body of `std.sys.copy_environment` only.
  Amended 2026-12-12: Darwin uses the same bounded copy with its platform environment slot.

### D6.10 The arrow operator
- owner: `core-language.md` (Expressions).
- rule: `->` is `(*p).f` and is required for pointers; `.` on a pointer is an error with a hint.
  Through a pointer to a span or string, `->` also reaches the `.len` and `.ptr` pseudo-fields
  (`out->len`). Indexing through a pointer to an array or span is written `(*p)[i]`, never `p[i]`
  (D10.4).
- rationale: C familiarity and an explicit dereference.

### D6.11 Calls
- owner: `core-language.md` (Expressions).
- rule: Calls: arguments are matched by position; no defaults, no named arguments, no overloading,
  and no variable tails in fort function definitions or function-pointer types.
  A C extern with `...` accepts a variable tail under D9.8.
  An `own` parameter takes ownership of its argument (D17.5): an `own` lvalue argument
  must be written `move(x)`, an `own` rvalue passes as it is. A function name, a
  function-pointer-typed expression and a qualified name `mod.f` are callable. A `noreturn` call is
  a terminating statement (D8.4).
- history: Amended 2026-09-15 (T-140): C extern calls may supply a declared variable tail.

### D6.12 Float semantics
- owner: `core-language.md` (Expressions).
- rule: Floats follow IEEE 754: `NaN != NaN`, `-0.0 == 0.0`, division by zero yields infinities or
  NaN and never traps. There are no infinity or NaN literals; the standard library provides bit
  casts. `% ++ -- ~ & | ^ << >>` are errors on floats.

### D6.13 Integer division and remainder
- owner: `core-language.md` (Expressions).
- rule: Integer division truncates toward zero and `%` takes the sign of the dividend, as on x86-64
  and in C. Division by zero, and `MIN / -1` and `MIN % -1`, are runtime errors in every build mode,
  checked explicitly at every width.

## D7 Statements

### D7.1 Local declarations
- owner: `core-language.md` (Statements).
- rule: Declarations: `Type name = init;` and `Type mut name = init;`, the marker before the name
  being the binding's own storage (D5.3), one declarator per declaration, initializer mandatory (no
  definite-assignment analysis). A declaration is recognized as a type-looking prefix followed by an
  identifier (`grammar.md`, Disambiguation).

### D7.2 Assignment statements
- owner: `core-language.md` (Statements).
- rule: Assignment `lv = e;`, compound assignment `lv op= e;` for `+ - * / % +% -% *% & | ^ << >>`,
  and postfix `lv++;` `lv--;` (integer types only) are statements. They are not expressions: `a = b
  = c;` and `if (x = 5)` do not parse.

### D7.3 Expression statements and blocks
- owner: `core-language.md` (Statements).
- rule: Expression statements are calls only. `a * b;`, `x;` and `point{1, 2};` are errors. A call's
  result may be discarded. The empty statement `;` is an error. A bare block `{ ... }` is a
  statement and a scope.

### D7.4 The if statement
- owner: `core-language.md` (Statements).
- rule: `if (cond) { } else if (cond) { } else { }`: parenthesized `bool` condition, mandatory
  braces on every branch.
- rationale: mandatory braces remove the dangling-else and "goto fail" bug classes.

### D7.5 Loops
- owner: `core-language.md` (Statements).
- rule: Loops. `while (cond) { }`; `do { } while (cond);` (variables declared in the body are not
  visible in the condition); `for (init; cond; step) { }` where `init` is one declaration, an
  assignment statement, a call, or empty, `cond` is `bool` or empty (true), `step` is an assignment,
  `++`, `--`, a call, or empty; `for (;;)` is legal. The induction variable must be declared `mut`
  like any other (`for (i32 mut i = 0; i < n; i++)`); there is no exception. Range loop `for (T x :
  coll) { }` and `for (T mut x : coll) { }` where `coll` is a fixed array, span or string expression
  evaluated once before the loop. A span or string header is read once at entry, including its
  pointer and length. A fixed array that owns nothing is copied as a value. An owning fixed array
  lends its storage (D17.10). `x` is a fresh copy of each element at the start of its iteration.
  `break` and `continue` target the innermost enclosing loop (`continue` in a `for` runs `step`).
  There is no labeled `break`.
- history: Amended 2026-10-01 (T-263): A span or string header is read once before the loop.
  The previous lowering read an owning header again at each iteration.

### D7.6 The switch statement
- owner: `core-language.md` (Statements).
- rule: `switch (e) { case a, b: ... default: ... }`: `e` is an integer, `char` or enum type (not
  `bool`, not `string`, not a pointer); an untyped constant operand takes its default type (D4.5).
  Labels are constant expressions convertible to `e`'s type, no duplicates after evaluation; at most
  one `default`, in any position. Each case body is an implicit block scope with an implicit `break`
  at its end; there is no fallthrough; an empty case body does nothing (use `case a, b:` to share a
  body). `break` inside a case exits the switch (C semantics; the "break inside switch inside loop"
  trap is documented); `continue` targets the enclosing loop.

### D7.7 An exhaustive enum switch
- owner: `core-language.md` (Statements).
- rule: A `switch` over an enum with no `default` must list every member; otherwise it is a compile
  error. Listing every member is not covering every value: D3.9 zeroes an enum to 0 whether or not 0
  is a member and leaves int-to-enum unchecked, so a value outside the member set is reachable in a
  program with no error in it. The compiler therefore gives such a switch a `default` of its own
  that reports a runtime error naming the enum and the value, and does not return. D10.7 leaves no
  third option: a fort program has no undefined behavior, so the case is defined or diagnosed,
  and it cannot be diagnosed at compile time. No option of the compiler removes the check (D10.6).
- rationale: adding a member then finds every switch that needs updating.
- history: Amended 2026-09-11: the rule said which switches compile and not what the ones it admits
  do with a value no clause names; T-020's review found the emitter naming the continuation as the
  LLVM default, where the epilogue had written `unreachable`, so a legal program became UB that
  `-O1` then folded on.
  Amended 2026-11-11: the rule said that the case was not in the list of undefined behavior of
  D10.7, and that `--no-bounds-check` did not remove the check. The user ruled on 2026-11-11:
  "I don't want anything undefined." D10.7 has no such list now, and the compiler has no option
  that removes a check (D10.6).

### D7.8 The defer statement
- owner: `core-language.md` (Statements).
- rule: `defer` followed by an assignment, a `++`/`--` statement, a call statement, or a block
  (`grammar.md`, `defer_stmt`). The deferred code runs when the enclosing block is exited by any
  path: falling off the end, `return`, `break`, `continue`. The set of deferred statements that run
  at an exit is static: those textually before the exit in each exited block, innermost block first,
  in reverse order within a block. Nothing is captured at `defer` time; the statement is ordinary
  code executed at exit: after `defer del(p);`, a later `del(p); p = move(q);` makes the deferred
  statement free `q`. `return e` evaluates `e` before deferred code runs, so deferred code cannot
  change the returned value. `return` inside deferred code, and `defer` at module level, are
  errors. `break` and `continue` inside deferred code bind to the innermost loop or `switch`
  written inside that deferred code (D7.5, D7.6); the constructs around the `defer` are out of
  reach. With no such construct inside it, a `break` or a `continue` there is an error, the same
  error it is anywhere else. Runtime errors (D11.4) do not run deferred code. Because `return x` of
  an `own` local empties `x` before the deferred code runs (D17.5, D17.6), `defer del(buf);`
  followed later by `return buf;` frees `buf` on every path except the one that hands it to the
  caller.
- rationale: fixes the multi-return cleanup pitfall from memory-model.md with a purely static
  expansion, no runtime list.
- history: Amended 2026-09-14 by T-075: the rule banned `break` and `continue` inside deferred
  code outright, which is broader than its own reason. The reason is that deferred code is the
  expansion of an exit, so an exit that leaves the block the expansion unwinds has nowhere to go.
  A `break` that leaves a loop written wholly inside the deferred code leaves nothing the unwind
  expands, and `defer { while (true) { break; } }` was refused for no reason the decision
  gave. The ban now covers `return` alone, which would leave the function in the middle of an
  unwind. The user chose the narrow rule on uniformity: every other construct binds `break` to the
  innermost enclosing loop, and a reader had to learn that deferred code alone did not.

### D7.9 Scoping and shadowing
- owner: `core-language.md` (Statements).
- rule: Scoping and shadowing. One namespace per module holds functions, structs, enums, constants,
  globals, externs and import bindings; any collision is an error. Lookup goes from the innermost
  block outward, then the module namespace, then the universe (D12). A local or parameter may not
  reuse the name of any enclosing local or parameter. It may shadow a module-level name (including
  an import binding) or a universe name, which is then inaccessible within its scope; a module-level
  declaration may likewise shadow a universe name. Enum members are not in the module namespace
  (D3.9). Sibling scopes may reuse names. A local's scope starts after its own declaration (`i32 x =
  x;` is an error).
- rationale: otherwise `import std.io;` would forbid a parameter named `io` anywhere in the module.

### D7.10 Module-level declarations
- owner: `core-language.md` (Statements).
- rule: Module-level declarations. `Type NAME = init;` is a compile-time constant: it lives in
  read-only memory, is addressable, and is usable in array lengths and `case` labels. `Type mut g =
  init;` is a global in writable memory. Initializers must be constant expressions (D4.6) extended
  with `null`, function names, `&` of a module-level declaration from any module, and struct or
  array literals of those. No calls and no reads of `mut` globals, so there is no initialization
  order. Top-level declarations are order-independent within a module (no forward declarations);
  struct sizes and constant values are resolved lazily with cycle detection.

### D7.11 The return statement
- owner: `core-language.md` (Statements).
- rule: `return e;` in a `void` function and `return;` in a non-`void` function are errors. A
  non-`void` function must end in a terminating statement (D8.4).

## D8 Functions

### D8.1 Function declaration syntax
- owner: `core-language.md` (Functions).
- rule: Declaration syntax: `fn name(Type p1, Type p2) ReturnType { ... }`, with `void` for no
  result: `fn main() void { }`. The return type is never omitted. Function-pointer types read the
  same way, with the result last: `fn (i32, i32) i32`. A parameter and a local keep `Type name`.
- rationale: the name is the second token of every declaration, at a fixed column, so
  `grep 'fn take('` finds the definition and nothing else; the keyword makes top-level and
  statement-level parsing unambiguous.
- history: Amended 2026-09-14 (T-136): the return type stood between `fn` and the name
  (`fn ReturnType name(params)`, and `fn R(P)` for a function type), so the name began at a column
  the return type's width decided and `fn strbuf.str_buf mut* own take(` buried it. The user
  ratified the reversal on 2026-09-14. One commit moved both parsers, the corpus and this log, so
  the old form parses nowhere after it.

### D8.2 Parameters and results pass by value
- owner: `core-language.md` (Functions).
- rule: Parameters are passed by value: primitives, pointers, spans and strings by copying the
  scalar or the fat pointer; structs and fixed arrays by copying the whole value. Results are
  returned by value likewise. There are no reference parameters; use `T mut*`.

### D8.3 What functions do not have
- owner: `core-language.md` (Functions).
- rule: Fort function definitions and function-pointer types have no variable tails.
  Functions have no nested definitions, closures, overloading, default arguments or methods.
  Recursion is allowed; depth is bounded only by the OS stack.
  A C extern declaration may mark a variable tail under D9.8.
- history: Amended 2026-09-15 (T-140): C extern declarations may mark C variadics.

### D8.4 Terminating statements
- owner: `core-language.md` (Functions).
- rule: Terminating statements: `return`; a call to a `noreturn` function or to `panic`; an `if`
  with an `else` whose branches both terminate; `while (true)`, `for (;;)` or a `for` with an empty
  condition, with no `break` targeting it; a `switch` all of whose cases terminate, that no `break`
  targets, and that either has a `default` or is an exhaustive enum switch (D7.7), which terminates
  through the default the compiler gives it; a block whose last statement terminates. A `break`
  inside a loop or a `switch` that stands in a case targets that inner construct (D7.5, D7.6), and
  a `continue` targets no `switch`. A non-`void` function body must end in a terminating statement
  or it is a compile error ("missing return", reported at the body's closing brace).
- rationale: catching this at compile time is a core "better than C" promise, and the structural
  rule is a few dozen lines to implement.
- history: Amended 2026-09-30 (T-210): the rule for a `switch` did not name a `break`. A `break` in
  a case leaves the `switch`, so control fell off the end of a function that the checker accepted,
  and the emitted code reached `unreachable`. The rule for a `switch` now has the words that the
  rule for a loop already had.

### D8.5 The noreturn result type
- owner: `core-language.md` (Functions).
- rule: `noreturn` is a return type: `fn fatal(string msg) noreturn { ... }`. Such a function may
  not contain `return` and must end in a terminating statement; the compiler emits a trap after its
  body and after every call to it. `panic` and `sys.exit` are `noreturn`.
- rationale: without it every error-reporting helper forces a dead `return` after each call.

### D8.6 The entry point
- owner: `core-language.md` (Functions).
- rule: Entry point: the module given to `fort` must define `fn main() i32` or `fn main(string@
  args) i32`. `args[0]` is the program name; each element is NUL-terminated because it comes from
  `argv`. The return value is the exit status. A `main` returning `void` is an error. A `main` in
  any other module is an ordinary function.
- history: Amended 2026-09-10 with D20: `fort --check` inspects a module rather than building a
  program, so it does not apply this rule (D20.1).

## D9 Modules, namespaces and FFI

### D9.1 Module paths
- owner: `module-system.md`.
- rule: One module per file; the module path is the file path relative to a search root, with `.`
  separating segments and `.ft` dropped: `std.io` is `<std>/io.ft`, `util.strings` is
  `<root>/util/strings.ft`. Every segment must be an identifier that is not a keyword, so the
  earlier `std.string` is `std.str`. The entry file is the exception: it is named on the command
  line rather than reached by an import path, so its base name need not be an identifier, and a name
  that is not one simply cannot be imported by anything (`007_case.ft` is the module `007_case`,
  whose name reaches the generated module only inside a quoted symbol, D9.7). It may not contain a
  `.`, the one character a module path is spelled with and so the one that breaks the injectivity
  D9.7 rests on: an entry `my.app.ft` is the module `my.app` and emits `my.app.main`, already the
  symbol of a `main` in the module `my.app` that is `my/app.ft`. Nothing else is barred: the mangler
  is the identity on a module path (D9.7), so every other character reaches the symbol verbatim, and
  a name holding one cannot spell a path, whose every segment is an identifier.
- history: Amended 2026-09-10: module-system.md required the entry base name to be a segment, which
  would have rejected every test file D14.4 names `NNN_name.ft`. Amended 2026-09-10, separately:
  that exception admitted a dotted base name, which the compiler accepted and then emitted two
  definitions of one symbol for -- invalid IR, exit 0, caught only by `opt`. Amended 2026-09-10, a
  third time: barring `.` alone was incomplete, since the mangler also transforms `:`; T-070's
  review found `my:app.ft` still colliding with a module `myapp`, by the same silent route. Amended
  2026-09-11 by T-080, which made the separator `.` where it had been `::`: a `:` was barred because
  the mangler wrote a `::` as `.` and dropped a `:` it could not pair, so `my:app.ft` emitted
  `myapp.main` and collided with a module `myapp`. The mangler now translates nothing, `my:app.ft`
  emits `my:app.main`, and no module path can spell that, since every segment of one is an
  identifier and an identifier holds no `:`. The bar on `:` is therefore dropped and only the bar on
  `.` is re-derived. A `:` reaches the ELF symbol through a quoted LLVM name (D9.7) and through the
  assembler, which quotes it in turn; `bootstrap0/test/gen_symbols_test.c` holds the IR name (the
  hand-written end-to-end witness `test/ir/colons.ll` was retired 2026-09-25).

### D9.2 Search roots
- owner: `module-system.md`.
- rule: Search roots, in order: the directory containing the entry file; each `-I` directory; the
  standard library directory. The first segment `std` is reserved for the standard library
  directory. The current working directory is never searched. Import paths are root-relative (a file
  in `util/` imports its sibling as `util.other`). A module's identity is the real path of its file;
  reaching one file through two different paths is an error. In a library build (D9.11), a path
  whose first segment names a used library resolves in that library and in no root. A library
  build has no standard library directory. The identity of a module of a used library is the name
  of the library and the module path.
- history: Amended 2026-10-22: the three roots were the only places where a path resolved. D9.11
  adds libraries, which own the paths that start with their names.

### D9.3 Import forms
- owner: `module-system.md`.
- rule: Import forms, only at the top of a file before any declaration: `import a.b;` binds the
  short name `b` to the module; `import a.b as c;` renames it; `import a.b.sym;` binds the symbol
  `sym` from module `a.b`; `import a.b.sym as alias;`; `import a.b.{s1, s2 as t};` is sugar for
  independent symbol imports of `s1` and `s2` from module `a.b` (the prefix must be a module; the
  braces never name modules). Resolution of a path `p.last`: the module reading (`p/last.ft` exists)
  and the symbol reading (`p.ft` exists and declares `last`) are both tried; exactly one must
  succeed, otherwise the import is an error: "not found" when neither reading succeeds, "has no
  declaration named" when only `p.ft` exists but lacks `last`, "ambiguous" when both succeed. No
  wildcard imports. A duplicate binding is an error; importing the same module under two names is
  allowed; import bindings are not re-exported. `import extern;` imports no module and binds no
  name: it makes the module trusted, so the module may declare an `extern fn` (D9.8). It is the
  first item of the module, before each other import, and it stands in no `$if`.
- history: Amended 2026-09-11: every form was spelled with `::`, `import a::b::{s1, s2 as t};`
  included; T-080 made the separator `.` throughout, so the grouped form is `import a.b.{s1, s2 as
  t};` and `::` ceases to be a token with no exception (D2.10).
  Amended 2026-11-02: the form `import extern;` marks a trusted module of D9.8. The user
  directed: "Rework the design at the correct, i.e. vaguest/weakest link and course correct"
  (user, 2026-11-02). Both words are keywords, so the form adds no keyword (D2.4), and `extern`
  can be no segment of an import path. The first item of the module shows a reviewer that the
  module declares C functions.

### D9.4 Qualified access
- owner: `module-system.md`.
- rule: Qualified access uses a dot in expressions and in type positions: `io.read_file(p)`,
  `math.vector v = ...;`, `m.color.red`.
- rationale: consistent with field access, and the resolver knows which identifiers are modules.

### D9.5 Circular imports
- owner: `module-system.md`.
- rule: Circular imports are a compile error even though whole-program compilation would permit
  them. Consequence, documented: mutually referential types must live in one module.

### D9.6 Everything is exported
- owner: `module-system.md`.
- rule: Everything at module level is exported in v1. Visibility modifiers are deferred.

### D9.7 Symbol names
- owner: `module-system.md`.
- rule: Symbol names in the generated code are the module path, a dot and the declaration name:
  `std.io.read_file`, `main.main`. The path is dot-separated already (D9.1), so the mangler is the
  identity on it and copies it across. Dots are legal in ELF and Mach-O symbols and cannot appear in
  identifiers, so splitting a symbol on its dots recovers the segments it was built from, the last
  being the declaration name and the rest the module path, and the scheme is injective. That
  argument needs every segment of a module path to hold no dot, which is why the entry file's base
  name, the one segment that need not be an identifier, may hold none either (D9.1). The runtime is
  ordinary fort and its symbols are mangled like every other module's (`std.rt.print_i64`, D13.1).
  The compiler emits one unmangled definition, in the entry module: `main` (D11.6). `extern` names
  are unmangled. A name is quoted in LLVM IR when LLVM's unquoted identifier
  syntax does not admit it (`@"std.io.read_file"`), and a `"`, a `\` or any byte outside the
  printable range within it is written `\XX`; that is spelling only, since LLVM reads `\XX` back to
  the byte, so the IR name keeps its identity unchanged.
  Mach-O adds one leading `_` to each external object symbol; the IR name does not contain it.
  `main` is reserved: the compiler emits its definition (D11.6), so an `extern` declaring the name
  is an error and not a second declaration of it -- nothing can check a declared signature against a
  definition the compiler writes itself, and a mismatch is otherwise a silent call through the wrong
  type. The reserved `main` is the C entry point and not the entry module's `fn i32 main`, whose
  symbol is `<entry>.main` (D8.6) and which collides with nothing. Fort functions, constants and
  globals are `dso_local` with the default external linkage (D9.6), so fort-to-fort calls are direct
  and fort data is addressed PC-relative; `extern` symbols are not `dso_local`.
  Linux reaches them through procedure linkage and global offset tables.
  Mac reaches them through Mach-O stubs and global offset tables.
  The runtime is fort, so a call into it is a direct fort-to-fort call like any other.
- history: Amended 2026-09-10 with D19: the assembler directives that spelled this became IR linkage
  words. Amended 2026-09-11: quoting was said to cover dotted names and to keep the emitter free of
  per-name analysis, which left a legal entry base name holding a `"` emitting invalid IR that clang
  rejected, and made `extern fn fort_entry` a `declare` beside a `define` -- caught by `opt` until
  T-018 dropped the declaration, and a silent SIGSEGV after (T-018's review). Amended 2026-09-11: a
  module path was spelled with `::` (D9.1) and the mangler wrote each `::` as a `.` and dropped a
  `:` it could not pair; T-080 made the separator `.`, so there is nothing left to translate and the
  injectivity argument is the splitting one above. Amended 2026-09-11 (T-088): runtime symbols were
  C names in a reserved `fort_rt_` space, that reservation is withdrawn with the C runtime (D13.1 as
  amended), and `main` joined `fort_entry` as a name the compiler emits and an `extern` may not
  declare (D11.6).
  Amended 2026-09-15 (T-140): Mac uses Mach-O stubs and the same fort symbol names.
  Amended 2026-09-28 (T-212): the compiler also emitted `fort_entry` in the entry module, and that
  name was reserved as well. The emitted `main` now calls the entry module's `main` itself
  (D11.6), so the compiler emits one unmangled definition and `fort_entry` is an ordinary C name.

### D9.8 Extern declarations
- owner: `module-system.md`.
- rule: `extern fn write(i32 fd, u8* buf, u64 n) i64;` declares a C function.
  **Only a trusted module meets C.** A module is trusted in four cases. Three are modules of the
  standard library: a module that the compiler loads from its standard library directory (D9.2), a
  module of `<root>` in `fort --lib std <root>`, the build of the library `std` (D9.11), and a
  section of the interface file of a used library `std` (D9.11). The fourth is a module whose first
  item is `import extern;` (D9.3). That form imports no module. The name does not make a module
  trusted: an entry file `std.ft` is trusted only as each other module is. A **boundary function**
  is a fort function of a trusted module with a parameter whose type reaches a pointer to `char`,
  `u8` or `void`, with any marks: as the type of the parameter, as a pointee, as an element of a
  span or of a fixed array, as a field of a struct, or as a parameter or the result of a function
  pointer type, at any depth. So `str.from_cstr(char* p)` and
  `rt.args_init(i32 argc, char* mut* argv)` are boundary functions, and so is `rt.print_enum`,
  whose parameter `enum_member@ table` holds a `char* name`.
  So is a trusted `drain(fn (u8* mut*, u64 mut*) void fill)`, because the parameter types of `fill`
  reach `u8*`: through `fill`, C can get a pointer and a length from fort code. Reach reads the
  types alone. A `string` and a span of `u8` reach no such pointer, because each brings its length.
  A boundary function trusts a length or a NUL that its caller gives, and no check covers it. Three
  things are legal only in a trusted module, and each is an error in another module:
  - an `extern fn` declaration: `extern 'write' needs a trusted module: add 'import extern;'`;
  - a call of an `extern fn`: `a call of extern 'write' needs a trusted module: call a function of
    std that takes a span or a string`;
  - a name of a boundary function, as a call or as a function value, a symbol import included:
    `'std.str.from_cstr' is a boundary function: only a trusted module names it`. A name of
    `rt.args_init` gets the error of D6.9 alone, because D6.9 refuses it in each module.

  The compiler emits calls of the boundary functions of `std.rt` in each module (`toolchain.md`
  5.1, and 6 items 14 to 22). Those calls name nothing in source, and the compiler makes their
  arguments (A8 of `ownership-design.md` 5.1). So a module that is not trusted reaches C only
  through functions of trusted modules that are no boundary functions, and a span or a string
  brings each length, which the checker checks (D10.6).

  **The rows.** The rows of a declaration stand in its `//` lines directly above it, below its `///`
  text when it has one (`notes/style.md` 1.2). Each `extern fn` of a trusted module has a
  declaration row. Its first line is `// C: <the symbol>, <the source of its contract>.`, and it
  gives the five points of A7 of `ownership-design.md` 5.1, each once and after its word: `gives:`,
  `writes:`, `keeps:`, `calls:` and `frees:`. A function of a trusted module that calls an
  `extern fn`, a boundary function or a function value has a call row for each such call:
  `// C call <the callee>: ...`. A function value is a function pointer that C gave or one of fort
  code, and its row says which it is. A row for a value that a caller gives can hold for both kinds:
  then it gives the sources of C for the call, and the call gives no boundary function, as
  `std.sort` gives each comparator the addresses of two elements. The callee is the call as the body
  spells it, with its module path: `libc.write`, `str.from_cstr`, `cmp`, or the place of a function
  pointer that C gave, as `z->introspect->enumerator` or `table[0]`. One row
  `// C call <the callee> x<N>: ...` covers N calls of one callee that hold for one reason. The row
  names one source for each pointer and each length that C reads or writes in the call, at any
  depth: in an argument, in storage that C reads through an argument, in a callback result, or in a
  value that a callback stores. It names the NUL of each C string that C reads. It says why each
  length fits, in bytes: a length that C reads or writes with a pointer fits the bound of the source
  of that pointer, and a length that C uses with more than one pointer, as `memmove` uses `n` with
  `dst` and with `src`, fits the bound of each. A bound of `n` elements of a type `T` is
  `n * sizeof(T)` bytes (D3.15). So `mem.copy` checks `src.len <= dst.len` before it calls
  `memmove(dst.ptr, src.ptr, src.len)`.
  A rule reads a value where it is made: in the function, or in a fort function of the same module
  that the function calls and that gives the value in its result or in storage that it fills. The
  storage that the value names lives until the call, and no store changes it before the call: a
  local of the fort function that makes it ends when that function returns, and a `del` ends an
  allocation. So `sys.run` gives `execvp` the pointers that `c_strings_of` makes as
  `&c.bytes[at]`, with the bound of rule 2, and `run` dels `c.bytes` after the call. The first
  rule in this order that fits gives the source:
  1. A parameter source: a value that comes from a parameter of the function, from a place that
     the function reaches through a parameter (a field, an element or a pointee), from a function
     that a parameter gives (its result, or a value that it stores), or from a `mut` global, when
     it is a pointer to `char`, `u8` or `void` there, a length or a NUL. A span and a string from
     there, with their `.ptr` and their `.len`, and a typed pointer to another type from there,
     also through a cast to a pointer to `char`, `u8` or `void`, keep their own bound by rule 2,
     and they are no parameter source: `io.write(i32 fd, u8@ buf)` gives `write` the pointer
     `buf.ptr` with the bound `buf.len`. A call row names a parameter source only in a boundary
     function, whose callers are trusted.
  2. An own bound, for a value that no call of C in the function gave: a span or a string, `.len`
     elements from its `.ptr`; the address `&e[i]` of an element of a fixed array, a span or a
     string `e`, the elements from `i` to the end, `e.len - i`; the address `&e[i]...[k]` of an
     element, where `e` is a fixed array or a span whose elements are fixed arrays and each index
     after the first selects an element of a fixed array, the elements from that element to the
     end of the whole storage of `e`, because the elements of a fixed array lie one after the
     other (`type-system.md` 3.1, `memory-model.md` 5): `&m[0][0]` of an `i32[2][3] m` keeps 6
     `i32`. A span that an index selects keeps its own `.len`, and not the storage of the array
     that holds it: `&g[0][1][0]` of a `char@[1][2] g` keeps `g[0][1].len` chars, by the form
     `&e[i]` with `e` the span `g[0][1]`. The address `&x` of another place keeps one object of
     the type of `x`, and a typed pointer to a type other than `char`, `u8` or `void` keeps one
     object of its pointee type. A pointer keeps the bound of the value that it comes from
     through each cast, as A8 follows a value through a cast (D3.14): `cast(&bits, u8 mut*)` for a
     `u64 bits` keeps 8 bytes. A span, a string and a typed pointer can point at dead storage
     (D10.9). The bound holds for dead storage too, because the runtime keeps the address range of
     dead storage reserved, and an access that C makes inside the bound has the results of rule 6
     of D10.9. So the row gives a bound, and it does not say that the storage is live. A typed
     pointer can also be `null`, so the row says why it is not `null` where the contract of C needs
     an object.
  3. Storage that C gave: a value that a call of C in the same function returned or wrote, and a
     pointer that the function makes from it by a cast, with the size and the NUL that the
     declaration row of that call states. By A7 that size is never less than the pointee of the
     type that the declaration gives. Storage that a call in the function of a fort function of a
     trusted module gave or wrote is such storage too, with the size and the NUL that the row of
     that function states by its word `gives:` or `writes:`, or by a contract of `stdlib.md` that
     the row cites: `rt.alloc` gives `elem_size * count` zeroed bytes. That row is audited too,
     and it has a fixed form: the row of the function is its `//` lines directly above it, below
     its `///` text, and it holds a line that starts with `// gives:` or `// writes:` for each word
     that a call row cites. A call row cites the word as `the gives: of <the callee>` or
     `the writes: of <the callee>`, with the callee as the body spells it, and the body calls
     that callee. The lint reports a citation of a callee that the body does not call. It reports
     a citation of a callee that is an `extern fn` or a function of a module that is not trusted.
     It reports a citation of a callee whose row has no line with the cited word. It also reports
     text that starts a citation and that it cannot read as one.
  4. A NUL: the NUL of a string literal (D3.7), also through a global that is no `mut` global and
     that a literal initializes; the NUL of a buffer that `str.to_cstr` gave; or a NUL that the
     function, or a fort function of the same module that it calls, stores by a checked index
     (D10.6) into the fixed array or the span that the pointer comes from, at or after the element
     that the pointer names, and that no store changes before the call. The last element of a
     fixed array is such a place, and so is `text[n]`, where `decimal_text` of `std.rt` ends the
     text that `strtod` reads. The initializer of a local fixed array stores each element by a
     fixed index, so a NUL that it stores is such a NUL: `char[4] abc = {'a', 'b', 'c',
     cast(0, char)}` ends in a NUL at `abc[3]`. A NUL that the row of another trusted function
     states by its word `gives:` or `writes:`, or by a contract of `stdlib.md` that the row cites,
     is a NUL too, cited in the form of rule 3: `rt.decimal_text` writes one after its text into
     the span that it gets, and each element of `sys.args()` ends in a NUL (`stdlib.md` 2.1).
     A null pointer that is stored the same way as the last item of an
     array of pointers that C reads to its null item, as the `argv` of `execvp`, is the NUL of
     that array. Another `string` has no NUL.

  So a function that takes a bound or a NUL from its caller types its data `u8*` or `void*`, and
  it is a boundary function. A trusted function that gives C a parameter `iov32* v`, for a
  `struct iov32 { i32* base; u64 len; }`, takes `v->len` from a parameter source, and `iov32*`
  reaches no byte pointer, so its row cannot stand: it types `base` as `u8*`, and it is then a
  boundary function. A record that `readdir` gives holds `d_reclen` bytes, and the `char[256]`
  name of a `dirent` can pass the end of a short record, so a declaration that gives `dirent*`
  breaks A7. `std.libc` gives the type of the fields before the name. A function of `std` checks
  `d_reclen` against the size of a local `dirent`, copies `d_reclen` bytes into that local, and
  reads the name with `str.from_cbuf`, which reads only inside the local and panics when no NUL is
  there.

  **Storage of C.** Storage of C is storage that a call of C gave and that the runtime does not
  hold as an allocation or as frame storage (D10.9): the block of `malloc`, the text of `strerror`,
  the record of `readdir`. C, the system or another process can release it or change it. C can do
  so also in a later call of C that fort code makes: `free` releases the block of `malloc`, and a
  later call of `strerror` can change the text. The system or another process can do so at each
  time: another process can change the bytes of a shared mapping. No rule of D10.9 gives the
  result of an access to storage of C that one of the three released. So a trusted module keeps
  three rules for storage of C, and a module outside the trusted set keeps none:
  - A function of a trusted module gives its caller no pointer, no span and no string to storage
    of C that C, the system or another process can release or change while fort code holds the
    value, or the row of the function says why none of them does. The rule holds at any depth. It
    holds for the value, and for each pointer, each span and each string to storage of C that
    fort code can load from storage of C through the value, or through a value that it loaded
    this way. The row says why none of the three releases or changes the storage that each of
    them names, while fort code holds the value or a value that it loaded through it. A row
    for a pointer to a static record of C covers the record. It is wrong when it does not cover
    a block that a field of the record names and that one of the three can release. The row of
    a function is its `//` lines directly above it, as in rule 3. The function gives the value
    as its result, or by a store into a place that is no
    local of its run. The rule holds in the same way for a value that goes to other fort code as
    an argument of a call of a fort function or of a function value, for a value that C stores or
    gives to a fort function in a call that the function makes, and for a value in a field or an
    element of an aggregate. An owner and a `void*` count as each other pointer does: fort code
    can copy a view from an owner before a C function releases the storage. A function that
    copies the bytes into storage of fort code and gives the copy gives no such value, when the
    copy holds no pointer, no span and no string to storage of C. A copy that holds one is the
    same case: the function gives that value, and the rule holds for it at any depth.
     The Linux standard environment loader writes the current vector into a local of
     `std.sys.copy_environment`. Only that body can call `std.environment.load`. Only the body
     of that loader can call `std.environment.fort_linux_environment_slot`. Both bodies must
     come from a standard source root. Source cannot import either symbol or use it as a
     function value. The copy keeps the vector only while C cannot change it or release it.
     The Linux data symbol `environ` cannot be declared as an extern function.
  - A function of a trusted module makes no load and no store through a pointer, a span or a
    string to storage of C after a call that can release that storage, or its row says why the
    call released no byte that the access reaches. The rule holds in the same way for storage
    that the system or another process can release with no call of the program: the row says why
    the access reaches no byte that one of them released.
  - A function of a trusted module gives its caller no function pointer that C gave, and no value
    through which fort code can load a function pointer that C gave. No row makes such a value
    legal. A function pointer that C gave is a function pointer that fort code gets from C in one of
    the five ways of A7, `gives:`. C gives it as a result. C stores it in fort storage. Fort code
    reads it from storage of C. C gives it to a fort callback as an argument. Or a callback gave it
    to C, and C gives it back. It is one that C gave also when it names a fort function, because the
    value does not say which function it names. The rule holds at any depth. It holds for the value,
    and for each value that fort code can load from storage of C through the value, or through a
    value that it loaded this way. The function gives the value in one of the two ways that the
    first rule names. The rule holds in the same way for each of the three other values that the
    first rule names after them. A copy of the bytes that holds such a function pointer is the same
    case. The reason: a call through a function value in a module outside the trusted set has no
    call row. So a call there through a function pointer that C gave runs C code with arguments that
    no row covers. Three examples use a `struct ops { fn (i64 mut*, i64) void fill; }`. A function
    that gives its caller the pointer `ops*` to a static record of C gives such a value. A module
    outside the trusted set can then call `o->fill(p, 4)`. A function `load(ops mut* out)` gives one
    when it calls a C function that stores a function pointer in `out->fill`. A function
    `each(fn (fn (i64 mut*, i64) void) void cb)` gives one when it gives `cb` to a C function that
    calls `cb` with a function pointer. A value whose type reaches no function pointer type gives
    fort code no such load, because no cast gives a `void*` a type and no cast adds a pointer place
    (D3.14). So a `void*` to a record of C is no such value.

  For the first two rules, a function whose row cannot say so has a wrong row, and a function
  with no such row has an absent row. No row can stand for a function that breaks the third
  rule. Each is case 1 of the trusted premise (D10.7). The lint makes no check of these three
  rules: a reviewer reads the row and the function, as for each other row. A later change audits
  the rows of `std` against the first two rules.

  **One thread.** A fort program has one thread (D10.7). No trusted module declares a C function
  that starts a thread. The lint reports a declaration of `pthread_create`, `clone`, `clone3`,
  `thrd_create` or `vfork` in each file that it reads, and no row makes such a declaration legal.
  Each other C function that starts a thread which reads or writes storage of fort code, or
  calls a fort function, breaks the points `keeps:` and `calls:` of A7. A row that says the
  opposite is wrong, and the call is a case of the trusted premise (D10.7). A call of `vfork` starts
  no thread, and the list holds it for another reason. Its new process runs in the storage of its
  caller until that process ends or replaces its program. So the call returns two times in one
  storage, and its declaration breaks the rule of one return ("Calls from C").

  **Calls from C.** C calls a fort function only while a call of C that fort code made runs (A7,
  `calls:`). The function is a callback of that call: a parameter of the call gives it to C. Or
  it is a kept function: C kept it in an earlier call, and the row of the earlier declaration
  names each later call in which C calls it. So the fort code that made the call waits in it, and
  the function runs between no two operations of that code. The start code of C calls the emitted
  `main` one time, to start the run (D11.6), and this rule binds each other call. A declaration
  that lets C or the system call a fort function at another time breaks `calls:`, and no row
  makes it legal. `signal` and `sigaction` are such declarations when a parameter gives C a fort
  function as the handler: the system can call the handler between two operations of fort code.
  `atexit` is such a declaration too: C calls the kept function after the emitted `main` returns
  (D11.6), and no call of C that fort code made runs then. A row that says the opposite is wrong,
  and the call is a case of the trusted premise (D10.7). The lint reports no declaration of
  `signal`, `sigaction` or `atexit`: a reviewer reads the row, as for each other row. A call of C
  that fort code makes returns one time to its caller, or it ends the process. So the call returns
  no second time, and the program continues at no other place when control leaves the call. The
  compiler emits code for a call that returns one time: it can keep the value of a local in a
  register through the call, and the deferred code of a block runs only on the paths of D7.8. A
  declaration of a C function that returns a second time, or that continues at another place and
  does not end the process, breaks this rule, and no row makes it legal. `setjmp`, `_setjmp`,
  `sigsetjmp`, `__sigsetjmp` and `getcontext` return a second time. `longjmp`, `_longjmp`,
  `siglongjmp`, `setcontext` and `swapcontext` continue at another place. The C library of glibc
  gives `sigsetjmp` as a macro of `__sigsetjmp`, so the list holds both names. The lint reports a
  declaration of `setjmp`, `_setjmp`, `sigsetjmp`, `__sigsetjmp`, `getcontext`, `longjmp`,
  `_longjmp`, `siglongjmp`, `setcontext` or `swapcontext` in each file that it reads. `vfork` breaks
  the rule too: its two returns are in one storage, and the list of "One thread" holds it. A C
  function with another name that does the same, as `__longjmp_chk` of glibc, breaks the rule too.
  The lint does not report it, and a reviewer reads its row. Four calls keep the rule. A call of
  `makecontext` returns one time: only a call of `setcontext` or of `swapcontext` continues at the
  context that it made. `fork` returns one time in each of two processes, and each process has its
  own storage. A call that replaces the program of the process, as `execvp` when it gives no error,
  ends the run of the fort program, so it ends the process for this rule. A call that waits has not
  returned: it returns later, or the process ends first. C code keeps the rule too (A7, `calls:`). C
  code that returns a second time from a call that fort code made, or that leaves a fort function
  that it called with no return of that function, is a case of the trusted premise (D10.7).

  **The lint.** `tools/fort_lint.py` reads the `.ft` files of `std`, `src/fort`, `src/lsp`,
  `test/fort`, `test/lsp`, `test/library`, `test/tty`, `test/lang/run` and `test/lang/programs`. A
  file of the last two gets the checks of this decision and the errors of the compiler, and no check
  of D1.4, because a test exercises the language. The lint gives it the `--cfg` options of the
  `//! flags:` directive of its test (D21.1). It reports a trusted declaration with no row, a
  declaration row whose first line names another symbol or that does not give each of the five words
  once, and a function whose call rows do not count each call of an `extern fn`, of a boundary
  function and through a function value in its body, or count a call that the body does not hold. A
  row counts the calls that the body spells with its callee, and the count of the index is the
  authority: a callee whose calls the index counts more often than the text is an error. It reports
  a citation of rule 3 of a callee that the body does not call. It reports one of a callee that is
  an `extern fn` or a function of a module that is not trusted. It reports one of a callee whose row
  lacks the cited word. It reads a citation in the `//` lines directly above a function of a trusted
  module. A citation starts with `the` or `The`, then `gives:` or `writes:`, then `of`, then the
  callee. The callee is a name or a module path. Any number of groups can stand around it. One
  space stands between two of these parts. A line end can replace the space before `of` and the
  space after it. The lint also reports text of those lines that starts a citation and that does not
  read as one. Text starts a citation when it holds `the gives:`, `the gives of` or `gives: of`, or
  the same with `writes`. The letters can have each case. Any number of white space characters and
  of the quote characters `` ` ``, `'` and `"` can stand between the words and beside the colon. The
  next check reads each function that is no boundary function. It reports a `mut` global whose type
  reaches a byte pointer where the function names it between the brackets of a call. That call is a
  call of an `extern fn` or of a boundary function. It reads the callee of that call through each
  group around it, as `(strlen)(name)`. It sees the name anywhere between those brackets. The name
  can be an argument, or stand inside a cast, a nested call, an index, or a struct or array literal.
  It does not see a value that a local copies from a `mut` global first. It does not see a value
  that another function takes from a `mut` global and returns or stores, as `strlen(get())` for
  `fn get() char* { return name; }`. It does not see a length or a NUL of a `mut` global whose type
  reaches no byte pointer. It does not see a `mut` global between the brackets of a call through a
  function pointer that C gave. The reason: it does not tell a function pointer that C gave from a
  function pointer of fort code. It does report the global when the callee of that call holds the
  name of a boundary function as a value, as `(first ? take : other)(name)` or `g(takep)(name)`. It
  reads that callee back to a `}` and no further. So it reports no `mut` global for
  `hh{.g = takep}.g(name)`, a call through a field of a struct literal: it reads the callee as `.g`.
  The next check reports the value `takep` of that line, so the lint still reports the file. It
  checks no bound, length or NUL. It reports a name of a boundary function, outside an import, that
  stands neither as the callee of a call nor as an argument of a call whose callee is an `extern fn`
  or a function pointer. A group around an argument changes nothing: `take_cb((takep))` is
  `take_cb(takep)`. A boundary function as a value, and a function pointer that C gave, go only to
  C, as the callee or as an argument of such a call. The call row says so, and a reviewer checks it,
  because the lint does not tell a function pointer that C gave from a function pointer of fort
  code. So each call through a function value in a trusted module has a row: a trusted module that
  gives a boundary function to a function value of fort code, through a local or an element of a
  table, gives a module that is not trusted a function that trusts its caller. The last check
  reports each `extern fn` with one of 15 names: the 5 of "One thread" and the 10 of "Calls from C".
  It reads the text of each file of the run, with comments and literals left out, and it reads no
  index. So it sees a declaration in a module that is not trusted, and in each branch of a `$if`. It
  reports those 15 names and no other name. Each other check of this decision reads the index of a
  compile. Such a check sees nothing in a branch of a `$if` that this compile does not take (D21.2).
  For a standard-root check, the lint passes the target of that root to the compiler. Other files
  use the compiler's own target. The compiler also reads the `--cfg` options of a language test.
  A program of
  `test/lang/fail` does not run, and a program that a test suite holds as text is outside the files
  of the lint, so they need no row. The interface file of a library writes `import extern;` first in
  the section of each trusted module that is not of `std` (D9.11). The reason: no rule can check C,
  so each compile rule on a declaration checked a part of A7, and each review found one more route
  past it. A call outside the trusted set kept the same unchecked condition one step further out: a
  length that fits its buffer, a NUL inside its storage. A small trusted set, with a row for each
  declaration and for each call, makes A7 a question that a reviewer answers for one row at a time.
  Linux x86-64 uses the System V C ABI. Mac arm64 uses the Apple arm64 C ABI.
  The signature may use integers, floats, `bool`, `char`, enums, pointers and function pointers.
  The signature excludes spans, strings, structs and arrays by value.
  `extern fn printf(char* fmt, ...) i32;` declares a C variable tail.
  It follows one or more fixed parameters.
  Only an extern declaration may write `...`. A fort definition or function-pointer type cannot.
  A call supplies at least the fixed parameter count and may supply more arguments only for `...`.
  A variable tail accepts `i32`, `u32`, `i64`, `u64`, `f64`, pointers and function pointers.
  It rejects narrow integers, `bool`, `char`, enums, `f32` and aggregates as direct tail arguments.
  The caller casts narrow integers, `bool`, `char` and enums to `i32` for C default promotions.
  It casts `f32` to `f64`. A variable tail does not transfer ownership.
  An owning pointer lvalue lends through the tail; an owning rvalue is an error (D17.8).
  The compiler checks tail types, not C format strings or a C callee's expected tail types.
  A fixed extern uses a fixed LLVM declaration and call form on both targets.
  An extern with `...` uses a variadic LLVM form with its fixed prefix.
  On Linux the variadic call sets the System V vector-register count in `al`.
  Apple arm64 puts fixed C arguments in their normal registers and the variable tail on the stack.
  A fixed declaration of a variadic C function is an incorrect C prototype on both targets.
  The variable tail must appear in that function's extern declaration.
  An extern name is not a value; its ABI form comes from its declaration (D3.10).
  Extern call sites and extern declarations are `nobuiltin`, so rewriting cannot replace a
  declared C symbol.
  Narrow fixed parameters and results use D9.9's `zeroext` and `signext` attributes.
  C `char*` maps to `char*` or `u8*`; `size_t` to `u64`; `ssize_t` and `off_t` to `i64`.
  C `mode_t` maps to `u32` on Linux and `u16` on Mac; C `int` maps to `i32`.
  C `long` maps to `i64`; C `double` maps to `f64`.
  A variable mode argument to C `open` uses promoted `i32` or `u32`, not Mac's fixed `u16`.
  The same C symbol may be declared in several modules when the signatures are identical.
  Identity includes the variable-tail mark, fixed parameter types, result type and `own` (D17.13).
  Parameter names do not affect identity. Fort `char` is C's `unsigned char` (`i8 zeroext`, D3.2).
  The compiler
  never emits a call to a C symbol of its own accord: anything it needs at run time is a call to a
  function of `std.rt` (D13.1), whose symbols are mangled fort names (D9.7) and so cannot be the
  name of any C library function. A compiler-emitted `@memcmp` would be a second declaration of an
  target C symbol a program may also declare `extern`.
  This breaks D9.7's one entity per symbol, and it is
  the library-call rewriting `nobuiltin` exists two sentences above to prevent. `std.rt` reaches the
  C library through `std.libc`, with `extern` declarations that answer to this decision like every
  other module's. The runtime occupies no C name of its own, so nothing a program declares `extern`
  can collide with `std.rt` itself; but `std.rt` is in every closure (D9.10) and imports are
  transitive, so `std.libc`'s declarations are in every closure too, and a program that declares one
  of those C symbols itself must now agree with `std.libc`'s signature, `own` included (D17.13).
  That is a real tightening and it is this decision working: two disagreeing declarations of one C
  symbol are one target C symbol reached through two types.
  This is the bug the identity rule exists to
  catch. A program that wants a different spelling of `write` or `free` imports `std.libc` and calls
  it rather than redeclaring it.
- history: Amended 2026-09-14 (T-136): an extern was written `extern fn R name(P);`, with the
  result before the name, and it now matches a definition's shape (D8.1).
  Amended 2026-09-14 (T-086): the example declared `write` with a `void* buf`, which
  `std.libc` no longer spells that way, so a program that copied the line conflicted with the
  library's declaration by this decision's own identity rule. Amended 2026-09-10 with D19: the
  compiler itself set `al` to the vector-register count
  before every extern call, and extended narrow values by hand. Amended 2026-09-11: T-015 found that
  `string ==` needed `memcmp` and stopped rather than invent a fourth declaration group for
  `toolchain.md` 6 item 8; there is no fourth group. Amended 2026-09-11: "identical" did not say
  whether it meant the types or what the two modules wrote, and the bootstrap read it as the written
  declarations, since the check ran in the loader, before types exist. That refused a binding-level
  `mut`, which is not part of a function type (D3.10) and changes no emitted byte, and it refused
  two spellings of one imported enum -- for which no shared spelling exists, since a module can
  neither qualify a name with its own module name nor import itself, so such a program could not be
  written at all -- while accepting two genuinely different local types of one spelling. Amended
  2026-09-11 (T-074): "as written" is withdrawn and the word is again "identical", meaning the
  types; the check runs in the checker, where they exist. `char` and `u8` are one C type there,
  since fort `char` is C's `unsigned char` (D3.2) and this decision maps a C `char*` to either, and
  a struct or an enum is identified by the declaration it comes from (D3.8, D3.9), so two modules
  that each declare one do conflict. The diagnostic names the differing parameter and, where either
  declaration names a struct or an enum, carries a note saying that such a type is its declaration
  and not its spelling, with the two ways out: give both declarations that one type, importing it
  where it is missing, or declare the symbol in one module and export a fort function the others
  import. Either, not each: one module writing the `i32` an enum crosses as is the same class of
  fix, the enum being importable. Amended 2026-09-11 (T-088): an `extern fn` naming a runtime entry
  point was a case of its own -- the checker held it against the compiler's own prototype and the
  emitter replaced it with a canonical declaration -- because the runtime was C and shared the C
  name space with every program. The runtime is fort (D13.1 as amended), so there is no such name to
  declare and the case is withdrawn: an `extern` naming `fort_rt_del` is an ordinary declaration of
  an ordinary C symbol, and `toolchain.md` 6 item 8 has two declaration groups, externs and
  intrinsics. The same amendment tightens this rule where it used not to bite: `std.libc` rides into
  every closure behind `std.rt` (D9.10), so a program's own declaration of a libc symbol is now held
  against `std.libc`'s, where before it was held against nothing unless the program imported the
  library.
  Amended 2026-09-15 (T-140): C externs gained an explicit variable tail for both targets.
  Mac fixed externs gained fixed LLVM calls. Linux fixed extern IR keeps its old form.
  Amended 2026-09-15 (T-149): Mac extern declarations gained `nobuiltin`.
  Apple clang removed a failed `calloc` and matching `free` when the caller read no storage.
  The existing call-site `nobuiltin` did not keep that allocation failure observable.
  Amended 2026-09-17: before this date a Linux fixed extern kept a variadic LLVM declaration and
  call form, and only Mac extern declarations carried `nobuiltin`. From that date both targets
  used the fixed form for a fixed extern and `nobuiltin` on every extern declaration. A Linux
  fixed declaration of a variadic C function became an incorrect C prototype, so `std.libc`
  declared `open` and `snprintf` with `...` on Linux as it did on Mac.
  Amended 2026-11-02: each module could declare an `extern fn`. No rule can check C, so each
  declaration was a part of A7 of `ownership-design.md` 5.1 that only its author read, and the
  compile rules of D3.5 and D17.13 on a declaration each checked a part of A7. Each review found
  one more route by which a declaration that misstates C forged a pointer. The user directed:
  "Rework the design at the correct, i.e. vaguest/weakest link and course correct" (user,
  2026-11-02). Only a trusted module declares an extern now, and each declaration has an audit
  row. A count at c04d6836 (by text, with the `$if` blocks of each target) found 58 declarations
  in `std` on Linux and 59 on Darwin, 1 in `src` (`raise`), and 235 in 80 files of `test/lang` on
  each target. `test/fort` holds `umask` and `mkfifo` in two files and 1 declaration on Linux and
  3 on Darwin in `test/fort/support/heap.ft`. `raise`, `umask` and `mkfifo` go to `std.libc`.
  `heap.ft` and the files of `test/lang` that keep a declaration write `import extern;`. The
  programs that 42 suites of `test/fort` hold as text declare 227 externs, and the same rule
  holds for them.
  Amended 2026-11-02, a second time: a call of an `extern fn` was legal in each module, so A8 for
  code outside the trusted set still rested on each call keeping the contract of its callee. That
  is the condition that no rule checks, one step outside the declaration. The coordinator ruled
  on 2026-11-02, under the direction of the user above, that only a trusted module calls an
  extern or `str.from_cstr`, and that each such call has a row.
  Amended 2026-11-03: the rule named a function with a `char*`, `u8*` or `void*` parameter, so
  `rt.print_enum`, whose `enum_member@` holds a `char*`, gave a name with no NUL to `str.from_cstr`
  from a module that was not trusted (probed). A call row could take a bound from a callback that
  only C calls, and `test/fort/support/heap.ft` exports such a callback, `record`, which read past a
  local when a suite called it (probed). A trusted module could give a boundary function as a value.
  The coordinator ruled on 2026-11-03: a boundary function is one whose parameter type reaches a
  pointer to `char`, `u8` or `void` at any level; the callback source goes, and a parameter source
  stands only in a boundary function; the lint reports a boundary function as a value that goes
  elsewhere than to C; and the sources of a call row are exact. A count at c04d6836 (by text, each
  target) found 21 boundary functions in `std` (`str.from_cstr`, `libc.snprintf_float` and 19 of
  `std.rt`) and 118 names of them outside `std`: 26 in 4 files of `src/fort`, 20 in 9 files of
  `test/fort`, 59 in 38 files of `test/lang/run` and 13 in 5 files of `test/lang/fail`. Outside
  `std` the trees also hold 82 calls of 32 externs in 6 files of `src/fort` and 142 calls of 21
  externs in 21 files of `test/fort`. These go behind about 31 functions of `std` that take spans
  and strings, so the compiler and its suites are not trusted code. `record` gets a `u8*` parameter
  for its ranges, so it becomes a boundary function. 131 files of `test/lang` and `heap.ft` write
  `import extern;`, and their calls outside `test/lang/fail` get rows: 278 extern calls on Linux and
  281 on Darwin in 57 files, and 59 calls of boundary functions.
  Amended 2026-11-05: reach stopped at a function pointer type, and a call row named the sources
  of pointer arguments only. So a trusted `drain` that gave C a callback of fort code, which
  stored a pointer and a length that C read, was no boundary function, and a length that C read
  through a struct argument had no source. The sources overlapped with no order, the address of an
  element of a fixed array was one object, so a row for a whole buffer was false, and an entry
  file `std.ft` was trusted by its name (probed). The coordinator ruled on 2026-11-05: reach goes
  through the parameters and the result of a function pointer type; a row names a source for each
  pointer and each length that C reads or writes, at any depth; the sources have an order; the
  address of an element gives the rest of its object; and a module is trusted by the directory
  that the compiler loads it from. A count at c04d6836 (by text) found the same 21 boundary
  functions in `std` and 118 names of them outside `std`. The programs that suites of `test/fort`
  hold as text meet C in 46 suites: 227 declarations in 42, and 46 calls of C in 7, 4 of them
  with no declaration.
  Amended 2026-11-05, a second time: a length had to fit the bound of its own source only, so a
  `memmove` of `src.len` bytes into a shorter `dst` met each source rule (read). A cast lost the
  bound of an address, a byte pointer from a parameter kept the bound of one byte, the build
  `fort --lib std <root>` made no trusted module, a `string` had no element address, and a
  `dirent*` claimed more storage than a short record of `readdir` holds. The coordinator ruled on
  2026-11-05: each length fits the bound of each pointer that C uses it with; a pointer keeps the
  bound of its value through a cast; a byte pointer from a parameter is a parameter source, which
  comes first in the order; and the modules of `fort --lib std <root>` are trusted. The source
  list is a checklist for review: the ticket that writes the rows of `std` corrects it where a
  true row cannot be written.
  Amended 2026-11-06: the rows of `std` and of `test/fort/support/heap.ft`, written against the
  calls, tested the source list (read). Rule 1 took the `.ptr` and the `.len` of a span parameter,
  and a byte pointer cast from a typed parameter pointer, as parameter sources, so the row of
  `io.write`, which is no boundary function, could not stand, and rule 2 said the opposite for the
  cast. Rule 4 named no NUL that a fort function stores, so the rows of `rt.reads_back_f64`, whose
  NUL `decimal_text` stores, and of `sys.run`, whose `setenv` and `execvp` read the strings and the
  null item that `c_strings_of` stores, could not stand. Rule 1 now leaves a span, a string, their
  `.ptr` and `.len`, and a typed pointer to rule 2, also through a cast; rule 4 takes a NUL that the
  function or a fort function of its module stores by a checked index, a null item included; a rule
  reads a value where a fort function of the module makes it, while its storage lives; the callee of
  a call row is the call as the body spells it; and the lint lets a boundary function stand in an
  import. A trusted module gave `str.from_cstr` through a local function value, and through an
  element of a table, to a function of a module that is not trusted, which called it with a buffer
  that has no NUL, and the lint found nothing, because it took each function value for a pointer
  that C gave (probed). So each call through a function value in a trusted module has a call row: 4
  calls on Linux and 5 on Darwin in the trees of the lint (the comparators of `std.sort`, and the
  enumerator of C in `test/fort/support/heap.ft`). A callee that the text wrote with white space,
  `table[i + 1]`, counted no call, and a second call `table[i+1]` with another argument took its row
  (probed), so the count of the index is the authority over the count of the text. The trusted
  modules were "three kinds" and one more; they are four cases. A count at f1b9499f (the records of
  `fort --index` on each target) found 61 declarations in `std` on Linux and 62 on Darwin, 94 calls
  of an extern and 28 calls of a boundary function in `std` on each target, 22 boundary functions in
  `std`, and in `test/fort/support/heap.ft` 1 declaration and 1 call on Linux, and 3 declarations, 4
  calls and 1 boundary function that goes to C on Darwin. `src/fort`, `src/lsp`, `test/lsp`,
  `test/library`, `test/tty` and the other files of `test/fort` declare no extern, call none and
  name no boundary function. `rt.buffer_append` called `memcpy` with a span that a module can make
  of the buffer itself, so it calls `memmove` now.
  Amended 2026-11-07: the lint reads `test/lang/run` and `test/lang/programs`, with the checks of
  this decision only. A count at 5cec9672 (the records of `fort --index` on each target) found in
  `test/lang/run` 153 declarations in 52 files, 311 calls of an extern on Linux and 308 on Darwin,
  and 99 calls of a boundary function, and in `test/lang/programs` 3 calls of an extern. 7 tests
  whose subject is not this decision declared a symbol of `std.libc`; they import `std.libc` now,
  so 142 declarations in 45 files stay. 7 functions of 4 tests gave C a `string` parameter as a
  path, which has no NUL; they take `char*` now, and they are boundary functions, so the calls of
  a boundary function are 113.
  Amended 2026-11-07, a second time (coordinator ruling, 2026-11-07): the rows of `test/lang/run`
  met five values that no rule named: a NUL that the initializer of a local fixed array stores
  (`run/ffi/018`), a NUL that `rt.decimal_text` of another module stores (`run/stdlib/095`), the
  block of `rt.alloc` (`run/modes/014`, `run/stdlib/070`), the NUL of an element of `sys.args()`
  (`run/stdlib/019`), and `&m[0][0]` of a nested array, of which C reads each row
  (`run/ffi/011`). Rule 4 takes the NUL of an initializer; rules 3 and 4 take what the row of
  another trusted function states by its word `gives:` or `writes:`, or by a contract of
  `stdlib.md` that it cites, because that row is audited too; and rule 2 gives the address of an
  element of a nested fixed array the rest of the whole storage (`type-system.md` 3.1,
  `memory-model.md` 5), when each index after the first selects an element of a fixed array; a
  span keeps its own `.len`. The rows of `rt.decimal_text`, `rt.alloc`, `rt.args` and `sys.args`
  state those facts in the form of rule 3, and the lint checks each citation of them, because a
  review found that deleting those 4 rows left the lint at 0 problems (probed). The same review
  found rows of `run/stdlib/068` and `run/modes/014` that took the names of a `mut` global as
  their own bound; those tests keep the table in a local now, and the lint reports a `mut` global
  whose type reaches a byte pointer in an argument of a call of an `extern fn` or a boundary
  function, in a function that is no boundary function.
  Amended 2026-11-11: the rule had no paragraph on threads, and D10.7 listed a data race as
  undefined behavior. Rule 2 of the sources said that a typed pointer can be "`null` or
  dangling". The user ruled on 2026-11-11: "I don't want anything undefined." A fort program has
  one thread, and no trusted module declares a C function that starts one. A count at c95edf41
  (`grep -rnE 'extern fn (pthread_create|clone|clone3|thrd_create|vfork)\(' std src test`) found
  0 such declarations. A pointer whose storage is released is a pointer to dead storage (D10.9).
  Rule 2 now says that a bound holds for dead storage, that rule 6 of D10.9 gives the result of an
  access that C makes inside the bound, and that the row says why a typed pointer is not `null`.
  The lint implements the thread rule in a later change. The same amendment adds the paragraph
  "Storage of C". Before, no rule covered a view of storage of C that a function of a trusted
  module gives its caller and that C then releases. Probed: a trusted module with true rows gave a
  `rec*` view of a block of `aligned_alloc`, a second function gave the block to `free`, and a
  module outside the trusted set loaded through the view. It printed 41 before the call of `free`
  and 3414517530746182792 after it. The function that gives the view now needs a row, and a row
  that cannot stand is case 1 of the trusted premise (D10.7). A later change audits the rows of
  `std`. The same amendment gives the first rule its depth, and it names the system and another
  process beside C. Before, the first rule named only the value that the function gives. Probed: a
  function with a true row gave a pointer to a static record of C, and a module outside the
  trusted set loaded `h->next->value` from a block that C had released. It printed
  6510615555426900570. The same amendment adds the paragraph "Calls from C". Before, no sentence
  said when C can call a function that it keeps. Probed: a handler of `signal` stored `true` into
  a global that a loop of `main` read. A build with `-Xcc -O0` ended with status 0, a checked
  build with `-Xcc -O2` did not end, and a build with `--release -Xcc -O2` ended with status 2. A
  declaration that lets C or the system call a fort function at another time than in a call of C
  now breaks `calls:`.
  Amended 2026-11-12: the paragraph "Storage of C" had two rules, and no rule covered a function
  pointer that C gave. Probed at 25ed2418: a function of a trusted module with true rows gave an
  `ops*` to a static record of C, and a module outside the trusted set called `o->fill(p, 4)`. The C
  function wrote 4 words through a pointer to 1 word. A build with `-Xcc -O0` stopped with status
  134 after a false `integer overflow`, a build with `-Xcc -O2` ended with status 0, and the lint
  reported nothing. Two more programs with true rows gave the same 3 results (probed). In the first,
  C stored the function pointer in a record of the caller. In the second, C gave it as an argument
  to a callback of the caller. So the third rule names the five ways of A7, and it holds for each
  value that the first rule names. It makes such a function case 1 of the trusted premise (D10.7). A
  count at 94bf8f43 over the 792 structs of the 1590 `.ft` files found 46 fields of a function type.
  C fills 2 of them (read). One is `enumerator` of `test/fort/support/heap.ft`: one function loads
  it and calls it, and gives it to no caller. The other is `table` of
  `test/lang/run/ffi/016_grouped_function_table.ft`: C writes it in a local of `main`, and `main`
  gives it to no caller. So 0 functions break the third rule. The same amendment gives
  "Calls from C" the rule that a call of C returns one time to its caller, or ends the process.
  Before, no sentence said so. Probed at 25ed2418: a trusted module with true rows declared `setjmp`
  and `longjmp`. A function that set a local to 1 before the `longjmp` printed 1 in a build with
  `-Xcc -O0` and 0 in builds with `-Xcc -O1` and `-Xcc -O2`. A second program left a function
  through `longjmp`, and its 2 `defer` statements did not run. The first program with `_setjmp` and
  `_longjmp` printed 1 with `-Xcc -O0` and 0 with `-Xcc -O2` (probed). The file `setjmp/setjmp.h` of
  glibc 2.39 defines `sigsetjmp` as a macro of `__sigsetjmp`, and its `setjmp/Versions` gives
  `_setjmp`, `_longjmp` and `__sigsetjmp` as symbols (read). After a call of `setcontext` with the
  context that a call of `getcontext` saved, that call of `getcontext` returns a second time. A
  declaration of one of the 10 names now breaks the rule, and no row makes it legal. `vfork` returns
  two times in one storage, and the list of "One thread" holds it. The same amendment makes the two
  sentences on the lint of the thread rule one rule. The rule said "The lint reports a declaration
  of" the 5 names, and the note of 2026-11-11 said that the lint "implements the thread rule in a
  later change"; `git grep -c pthread_create -- tools` gave 0 at 361c6055. The lint now reports a
  declaration of each of the 15 names, in each file that it reads. One test and one mutation of the
  lint hold each name. A count at 94bf8f43 (`git grep -cE` for an `extern fn` with one of the 15
  names over the 1590 `.ft` files) found 0 such declarations. The same amendment gives "The lint"
  its 2 limits, which a review probed: the reader of a callee stops at a `}`, and a check that reads
  the index sees nothing in a branch of a `$if` that the compile does not take. For 3 branches under
  the lint targets `linux` and `darwin`, the lint reported the `mut` global only in the branch of
  the compiler's own target.

### D9.9 The internal calling convention
- owner: `module-system.md`.
- rule: Internal calling convention (v1 simplification): integers, pointers, `bool`, `char`, enums,
  function pointers and floats use the selected target's scalar C registers; every aggregate
  (struct, fixed array, span, `string`) is passed by a hidden pointer to a caller-made copy and
  returned through a hidden result pointer. Struct layout stays C-compatible, so pointer-based
  interop works. A fort function is usable as a C callback exactly when its signature is fixed
  and extern-legal, function-pointer parameters included (D3.10).
  In LLVM IR an aggregate argument is a
  plain `ptr` parameter, never `byval`, and an aggregate result is a leading `ptr sret(%T)`
  parameter on a function returning `void`; a span or `string` stays one hidden pointer and is never
  split into two scalars, so the entry module's `main` takes the argument span as one `ptr` (D11.6)
  by this rule and by no exception to it. `bool`, `char`, `u8` and `u16` parameters and results
  carry `zeroext`, `i8` and `i16` carry `signext`, and nothing wider carries an extension
  attribute, in fort and extern signatures alike (D9.8).
  The definition and every call mark the result pointer `sret(%T)` on both targets.
  System V passes it in the first integer register; Apple arm64 puts it in `x8`.
  A plain Mac call pointer would take `x0` and would break a return with scalar parameters.
  Extern signatures exclude aggregate results, so these result rules govern fort-to-fort calls.
- history: Amended 2026-09-10 with D19: the register-level spelling of the same convention is now
  LLVM's job, and the prototype read `const struct fort_slice*` while spans were called slices
  (D3.5). Amended 2026-09-11 (T-088): `fort_entry` was called from the C runtime, so this decision
  stated its C prototype; with `main` emitted by the compiler (D11.6 as amended) its span parameter
  is an ordinary aggregate parameter of this convention.
  Amended 2026-09-15 (T-140): Apple arm64 calls need call-site `sret` to use `x8`.
  Amended 2026-09-17: before this date a Linux call passed the result pointer as a plain `ptr`.
  From that date the call marked it `sret(%T)` on both targets, as the definition did.
  Amended 2026-09-28 (T-212): the rule named the compiler-emitted `fort_entry` as the function
  that took the argument span as one `ptr`. The compiler no longer emits it (D11.6 as amended),
  and the entry module's `main` takes the span by the same rule.

### D9.10 Whole-program compilation
- owner: `module-system.md`.
- rule: Whole-program compilation: the compiler walks the import closure from the entry file,
  type-checks every module, emits one LLVM IR module (D19.1), and runs `--cc` over it once to
  compile and link it (D14.3). Whole-program compilation is the default. A build that names
  `--lib` or `--use` is a library build, and D9.11 gives its interface files, its separate
  compilation, its cache and its incremental rebuilds. Every closure holds `std.rt` (D13.1),
  which the compiler loads as a root of its own beside the entry file, in a build and under
  `--check` alike, so the runtime is parsed,
  checked and emitted like any other module and its records appear in the index (D20.3). In a
  library build, a unit other than the library `std` reads `std.rt` from the interface file of
  `std` and emits no definition of it (D9.11). What
  `std.rt` imports is in the closure with it, `std.libc` above all, so every program is now compiled
  against those `extern` declarations and D9.8's identity rule binds its own declarations of those C
  symbols to them. Membership does not bind the name: a module that wants to name the runtime writes
  `import std.rt;` like any other importer (D9.3), and one that does not never sees it. A flag that
  leaves it out is deferred (D15).
- history: Amended 2026-09-10 with D19: the compiler emitted one assembly file that the system C
  compiler assembled and linked. Amended 2026-09-11 (T-088): the closure was the entry file's alone
  and `--cc` linked the C runtime object into it (D13.1 as amended). Note 2026-09-14 (T-132):
  `std.rt` imported `std.libc` alone, so every closure held two library modules; the fold of the
  float printers gave it `std.strbuf` as well, and `std.strbuf` imports `std.mem`, so every
  closure holds four. The sentence above does not change and the count is not in it; the cost of
  the three extra modules is measured in `notes/compiler.md` 7.
  Amended 2026-10-22: the rule held the sentence "Interface files, separate compilation, a module
  cache and incremental rebuilds are deferred." The user asked for compiled libraries "similar to
  crates" on 2026-10-22. D9.11 adds them as library builds beside this default.

### D9.11 Libraries and incremental builds
- owner: `module-system.md` (10.1 to 10.4), `toolchain.md` (1, 2.1 to 2.3), `grammar.md`
  (Module structure, Declarations).
- rule: A library is a named directory tree of modules. `fort --lib <name> <root>` builds it once
  into an artifact. A later build uses the artifact with `--use <name>=<path>`. A build that names
  `--lib` or `--use` is a library build. A build that names neither is a whole-program build
  (D9.10), and this decision changes nothing in it.

  The name of a library is one module-path segment: an identifier that is not a keyword or a
  reserved word (D9.1). The library `std` is the standard library (D9.2). The modules of a library
  are the regular `.ft` files below `<root>`, at any depth, whose directory names and base name
  are such segments. The file `<root>/a/b.ft` is the module `<name>.a.b`. Every import spells it
  `<name>.a.b`, in a module of the library and in a module outside it. The compiler ignores every
  other file and directory, and it follows no symbolic link. A root with no module is an error.

  The unit of a library build is the set of modules that the build compiles to one object. Under
  `--lib` the unit is every module of the library. Under `--use` without `--lib`, the unit is the
  entry unit: the modules of the closure that are in no used library. A module path whose first
  segment is the name of a used library resolves only in the interface file of that library, by
  the two readings of D9.3 over its modules. The compiler searches no root of D9.2 for such a
  path. A library build has no standard library directory, so a `std` path resolves only in a
  library named `std`. Under `--lib`, a path whose first segment is `<name>` resolves only among
  the modules that the walk lists, by the two readings of D9.3 over that list. The compiler opens
  no other file for such a path, so a symbolic link and a file that a case-insensitive file system
  matches give no module. Under `--lib`, a path whose first segment names neither `<name>` nor a
  used library is a compile error. The roots of a `--lib` closure are `std.rt` and then each
  module of the library in byte order of its path. Its dependency order is the post-order of that
  walk, as in D9.10.

  The artifact is the directory `<name>.flib/`. It holds `interface.ft`, `lib.a`, `manifest` and
  the directory `summaries/`. `toolchain.md` 2.2 gives the byte format of each.
  `interface.ft` is fort text that declares every module-level declaration of every module of the
  library (D9.6), with no function body. `lib.a` is an archive with one member: the object of the
  IR module of the library. `manifest` is text with one field on each line: the format version,
  the unit, the compiler identity, the target, the build mode, the bounds mode, each configuration
  pair (D21.1), `--cc`, each `-Xcc` argument, `--ar`, the source hash, the interface hash of each
  used library, the key, the interface hash, the archive hash and the summaries version.
  `summaries/` holds the file `ownership`, the ownership summaries of the functions of the
  library (`spec/ownership-design.md` 8), and its version is 2. The file also holds the
  release-only bit of each function of the library (D17.9), the one fact of another function that
  the ownership analysis reads (D17.11). The change that adds the bit sets the next version, and
  `toolchain.md` 2.2 names the version and the line of the bit.

  The interface file holds one section for each module of the library, in byte order of the
  module path. The section of a trusted module that is not of `std` starts with `import extern;`
  (D9.8). Then a section holds one import for each module that the source module selects
  with an import (D21.3) or that a value of the section names, in byte order of the path. Each
  import names the full module path, `<name>.a.b` for a module of the library, and has a binding
  that the compiler makes. Then the section holds each selected declaration
  of the module (D21.2), in byte order of its name. A name of another module is qualified with the
  binding of its module. Each constant has its folded value (D4.4, D4.6). Each `mut` global has the
  zero value of its type, because no dependent reads its initializer. No `$if` and no `$cfg`
  remain. A function is a bodiless declaration, `fn name(T p) R;`, which is legal only in an
  interface file. It declares a function of the internal calling convention (D9.9) with the symbol
  `<module>.<name>` (D9.7), and the object of the library defines it. `module-system.md` 10.3 fixes
  the spelling of each value and the spacing. The bytes of the file are a function of the sources
  of the library, the interface files that the build reads, the target and the configuration map.

  Every hash is SHA-256 (FIPS 180-4), written as 64 lowercase hex digits. The compiler identity
  is the hash of the bytes of the running compiler executable. The source hash covers the module
  path, the opened file path and the bytes of each module of the unit. The interface hash is the
  hash of `interface.ft` and `summaries/ownership`, each with its name and its byte count
  (`toolchain.md` 2.2). The key is the hash of the manifest lines from the format version to the
  last used library. So the key covers the compiler identity, the options that change the
  object, the target, the configuration, the source hash and the interface hash of each used
  library. It does not cover the source hash or the archive of a used library.

  The rebuild rule: the compiler rebuilds a unit when its key has no valid cache entry. A change
  to a library that keeps its interface hash keeps the key of each dependent, so no dependent is
  rebuilt. A change of its interface hash changes the key of each unit that uses the library. A
  change of a summary changes the interface hash, so it rebuilds each dependent.

  The cache directory is `--cache-dir <dir>`. Its default is `<root>/.fort-cache/` under `--lib`
  and `<entry dir>/.fort-cache/` otherwise. The cache entry of the key K is `<dir>/1/K/`. The
  compiler writes an entry or an artifact file by file. It removes `manifest`, writes each other
  file to a new temporary name in the same directory and renames it, and then writes `manifest`
  the same way. It removes a file or a link at a temporary name first, and an entry that stays
  there fails the write. Before the files of a library, it makes `summaries/` and removes each
  entry in it. A `summaries` that is a symbolic link, and an entry of it that is a directory with
  an entry, fail the write, and the compiler removes nothing outside the directory. A failed
  write leaves no manifest, and for an artifact it is an error with status 2. A directory is
  corrupt when its manifest is absent, has an unknown version or a
  malformed line, has a key that is not the hash of its lines, or names a file whose hash differs.
  A corrupt cache entry is a miss. A cache that the compiler cannot read or write gives a miss and
  no error. Only two builds use the cache: a `--lib` build that writes an artifact, and a build
  with `--use` that writes an object or an executable. A build with `--fir-stats` does not use
  it, because a hit runs no emitter and so cannot count what the emitter writes.

  The command line adds `--lib <name> <root>`, `--use <name>=<path>` (repeatable),
  `--emit-interface` (with `--lib`: write the interface file to stdout and stop),
  `--emit-summaries` (with `--lib`: write the summary file to stdout and stop), `--cache-dir
  <dir>`, `--cache-stats` (write one line about the cache to stdout, with the cause of each
  miss) and `--ar <path>` (default
  `ar`). The manifest of a used library must name `<name>`. Its compiler identity, target, build
  mode, bounds mode and configuration map must equal the ones of the build. The compiler has no
  option that removes a check (D10.6), so the bounds mode of each build is `on`; the manifest
  keeps the field. The command line must
  name with `--use` each library that its manifest uses, with the interface hash that the manifest
  records. The used libraries must not form a cycle. A failure of one of these rules is an error
  with status 2. `toolchain.md` 1 gives the combinations of options and the messages. One
  invocation builds one unit. It does not build a used library, so a build tool runs one
  invocation for each library, dependencies first.

  Linkage: each unit is one IR module (D19.1). It defines the functions and the data of its own
  modules. It declares each function of each interface module of its closure with `declare`, and
  each constant and global with an `external` global, all `dso_local` (D9.7). It repeats the named
  type of each struct of its closure. Its private data `@.str.<N>`, `@.file.<N>` and
  `@.enum.<name>` is numbered from 0 in each unit (D19.5). Only the entry unit holds `main` (D9.7,
  D11.6). The link line names the entry object and then the `lib.a` of each used library. A
  library comes before each library that it uses. Where this order leaves a choice, the name that
  is first in byte order comes first. The identity rule of D9.8 covers all units: a build checks
  its closure, and then it checks each extern declaration of each module of each used library that
  is not in its closure. Every closure holds `std.rt` (D9.10). The library `std` holds it, so a
  library build other than `--lib std` must use `std`.

  Whole-program mode stays the default. It reads no artifact, writes no cache and runs no
  archiver, and its emitted text does not change (D19.5). The bootstrap chain (D14.7), the
  fixpoint and the IR snapshots therefore do not change. The emitted text of a unit is a function
  of its sources, the interface files that it reads, the target and the invocation inputs other
  than `-o`, `--cache-dir` and `--cache-stats`. A program that a library build makes writes the
  same output and exits with the same status as its whole-program build. There are two
  exceptions. The first is a path in a runtime error message (D11.4): it is the path that the
  build of the library opened. The second is each of the three differences that no rule fixes
  between two builds of one program: the number of an address (D10.7), the depth of calls at
  which the stack cannot hold a frame (D10.8), and the operation that is the runtime error
  `out of memory` (rule 5 of D10.9).
  Only the IR text, `interface.ft` and `summaries/ownership` are byte-deterministic; an object
  and `lib.a` need not be.
- rationale: the user asked for "non-trivial caching resulting in e.g. static libraries --
  something similar to crates" on 2026-10-22. An interface file is fort text, so the parser and
  the checker read it and no second format needs a reader. A key that holds the interface hash of
  a dependency and not its source hash gives the crate rule: a change to a body rebuilds one
  library.
- history: Amended 2026-10-23: a first ruling of the user on 2026-10-23, "prefix outside only",
  let a module of a library import a sibling by its path below the root. The user replaced that
  ruling on 2026-10-23 with "long spelling only": every import names `<name>.<path>`, inside a
  library too, and no short form exists. `std` already imports that way. `src/lsp` imports its
  own modules as `lsp.<name>`, but it needs its one `import flt;` changed before it can be a
  library. The imports of the compiler change in the ticket that builds it as a library. The
  user ruled on 2026-10-23 that each invocation does one step and does not build a used library;
  a driver like cargo can come later. The coordinator ratified the other eleven choices of the
  first text on 2026-10-23. `--cache-stats` then gained the cause of each miss.
  Amended 2026-10-23: the write rule read "writes each other file to a temporary name in the
  same directory and renames it" and said nothing of `summaries/` or of a failed write. The
  compiler now empties `summaries/` and refuses a link at it, removes a file or a link at a
  temporary name and refuses an entry that stays there, and leaves no manifest after a failed
  write; ratified by the coordinator, 2026-10-23.
  Amended 2026-10-23: a build with `--use` and `--fir-stats` wrote an executable and so used the
  cache, and a hit could not write the `lowered N of M` line. Such a build now uses no cache;
  ratified by the coordinator, 2026-10-23.
  Amended 2026-10-26: `summaries/` held no file, its version was 1, and the interface hash was
  the hash of `interface.ft` alone. `spec/ownership-design.md` 8.2 gives the file
  `summaries/ownership`, the version 2, the interface hash of both files and `--emit-summaries`,
  so a change of a summary rebuilds each dependent; ratified by the coordinator, 2026-10-26.
  Amended 2026-11-02: a section started with its imports. The section of a trusted module now
  starts with `import extern;`, so a unit that reads the interface reads the extern declarations
  of the section as trusted (D9.8). The user directed: "Rework the design at the correct, i.e.
  vaguest/weakest link and course correct" (user, 2026-11-02). `test/library` declares no
  extern. Only libraries that suites of `test/fort` build from text declare one, and the
  interface text that those suites expect changes.
  Amended 2026-11-11: the rule named no release-only bit in `summaries/`, and the bounds mode of
  a build was `off` under `--no-bounds-check`. The user ruled on 2026-11-11: "I don't want
  anything undefined." The file `ownership` holds the release-only bit of each function, and the
  compiler has no option that removes a check, so each build has the bounds mode `on`. The
  compiler implements both rules in a later change. The same amendment names the second
  exception to the equal output of a library build. Before, the rule named the path of a runtime
  error message as "the one exception", and the number of an address can differ between two
  builds (D10.7).

## D10 Memory and runtime checks

### D10.1 Stack and heap
- owner: `memory-model.md`.
- rule: Stack: locals, parameters, fixed arrays and struct values; freed at scope exit. A local that
  an `&` names is in frame storage and not on the stack, and its storage is dead at scope exit
  (D10.9). An `&` names a local when the function holds an `&e`, or a span expression of `e` when
  `e` is a fixed array, for a place `e` that is the local or a part of it (D19.4). The term reads
  the source and no run: a local that an `&` names in code that no run reaches is in frame storage
  too. Heap: only through `new` and `regrow` (D12.2); freed only through `del` and `regrow`.
  **Zero bytes.** When the declaration of a local runs, each byte of its storage holds 0, padding
  included; then the initializer stores. It is the rule that D10.2 has for `new`. A local of a loop
  body gets its zero bytes at each run of its declaration, on the stack and in frame storage. The
  rule holds for a parameter and for a temporary (D6.3) too, because a view of a parameter reaches
  the storage that holds its argument. Each byte of the storage of a parameter holds 0 when its
  run starts, before the argument goes in. Each byte of the storage of a temporary holds 0 when
  its statement makes the temporary, before the value goes in. The rule holds for a global and
  for a module-level constant (D7.10) too. Each byte of its storage holds 0, padding included,
  before its initializer stores, and the initializer stores before the run starts. The
  initializer writes no padding byte, so each padding byte holds 0 when the run starts. A `move`
  or a `del` that empties a place leaves 0 in each byte of the place, padding included (D17.6,
  D17.9). The implicit `move` of `return x` is such a `move` (D17.5). The emptying stays no
  assignment for the owner rules (D17.6). `regrow` copies each byte of each element that it
  moves, padding included, and each byte of each element that it adds holds 0 (D12.2). After
  that, a byte changes only when a store or an emptying of the program writes it, or when C
  writes it, and `fir.md` 6 says which stores write the padding bytes of their destination. So
  each byte of the storage of a local, of a global, of a module-level constant and of an
  allocation holds 0, the byte that one of these wrote last, or the byte that `regrow` copied
  from an old element. A load of a padding byte through a view (D10.7) gives that byte, in each
  build and in the interpreter of `--fir-run`.
- history: Amended 2026-11-11: the rule said that each local was on the stack, and that the heap was
  reached "only through `new`; freed only through `del`". The user ruled on 2026-11-11: "I don't
  want anything undefined." A local that an `&` names is now in frame storage (D10.9), and `regrow`
  allocates and releases (D12.2). The compiler implements this rule in a later change.
  The same amendment adds the zero bytes of a local. Before, no rule gave the value of a padding
  byte of a local. Probed for a local `holed{u8 a; u64 b}` that a view of two `u64` reads: a build
  with `-Xcc -O0` printed 18446744073709551361 for its first word, and a build with `-Xcc -O1`, a
  build with `-Xcc -O2` and `--fir-run` printed 1. The compiler implements the zero bytes in a
  later change. The same amendment gives the zero bytes of a global, of a place that a `move` or a
  `del` empties, and of an element of `regrow`. Before, no rule gave the value of a padding byte of
  each of the three. Probed: the first word of a global `holed{1, 2}` printed 1, and the first
  word of a global owning struct printed 0 after its `move`, in builds with `-Xcc -O0` and
  `-Xcc -O2` and with `--fir-run`. A later change measures each lowering against this rule.

### D10.2 The new builtin
- owner: `memory-model.md`.
- rule: `new(T)` returns `T mut* own` to one zero-initialized `T`, for every `T` including an array
  (`new(u8[4])` is a `u8[4] mut* own`); `new(T, n)` returns `T mut@ own` of `n` zero-initialized
  elements (D17.3), where `n` is any integer type; a negative `n`, a size that overflows, or
  allocation failure is a runtime error; `n == 0` is allowed and yields a non-null pointer (the
  runtime allocates at least one byte). The storage comes from the allocator of the runtime, and
  allocation failure is the error `out of memory` of D10.9.
  `new(T{...})`, `new(T@)` and `new(void)` are errors. Inside
  `new(...)` an `own` parses only after a `*` (D17.3), so `new(string own)` does not parse. This
  holds at every group depth (D3.6): an `own` after a `)` does not parse inside `new(...)`, so
  `new((i32*) own)` and `new(((i32*) own))` do not parse and `new((i32* own))` does. A
  `mut` parses below the outermost position of `T` but never in it, so `new(T mut)` and `new(T*
  mut)` do not parse while `new(T mut*, n)` does. **The element type of the result is the element
  type written**: `new(void mut*, 16)` is a `void mut* mut@ own` and `new(void*, 16)` is a `void*
  mut@ own`. A fixed array shares its storage with its elements (D5.2), so the position a `[N]`
  follows takes no `mut` here either and D5.3 is the rule that refuses `new(i32 mut[4], n)`.
  `new(T*)` allocates one pointer slot and is legal.
- rationale: Rationale for zero-initialization: keeps "no undefined values" true at the cost of one
  zero fill; the earlier "uninitialized" text is withdrawn. Rationale for the outermost position:
  `new` marks the storage it allocates (D5.8), and that storage is the outermost position of `T`
  and nothing below it. A position below it describes storage `new` did not allocate -- what a
  pointer in the fresh memory would reach, and that pointer is null -- so the program says what it
  means there and `new` supplies the one mark that is its own.
- history: Amended 2026-09-14 (T-135): a `mut` never parsed inside `new(...)` and the result was
  writable at every level, so `new(node*, n)` answered `node mut* mut@ own` and the element type of
  the result was not the element type written. Three sites of the self-hosted compiler
  (`src/fort/gen.ft`, twice, and `src/fort/types.ft`) cast the result back down to the element type
  they had asked for, and one of them carried a comment naming this rule as the cause. Amended
  2026-09-10: the count was written inside the type (`new(T[n])`), which left no spelling for one
  array object, and a span was called a slice (D3.5).
  Amended 2026-10-06: the rule did not say whether an `own` after a group parses inside `new`.
  Both compilers refused `new((i32*) own)` and accepted `new(((i32*) own))`. Both now refuse each.
  Amended 2026-11-11: the rule named no allocator, and the rationale gave the cost of the zero fill
  as "one `calloc`". The user ruled on 2026-11-11: "I don't want anything undefined." The runtime
  now has its own allocator, which never gives the storage of a released allocation to another
  object (D10.9). The runtime implements this rule in a later change.

### D10.3 The del builtin
- owner: `memory-model.md`.
- rule: `del(x)` frees the allocation designated by its operand, which must have an `own` type; the
  full rules, including that `del` empties an lvalue operand and that `del` of a view, sub-span,
  `.ptr`, stack address or literal is a compile error, are D17.9. The allocation is one of `new`
  (D10.2) or of `regrow` (D12.2), and its storage is dead after the `del` (D10.9). The runtime has
  its own allocator (D10.9), so `new`/`del` and C `malloc`/`free` are not interchangeable. Memory
  from C is owned when its `extern` declaration says `own` (D17.13). A C function whose declaration
  takes the owner as `own`, for example `free`, releases it, and only a trusted module calls that
  function (D9.8). A `del` of an owner that C gave is the runtime error `invalid release`, because
  its address is no start of a live allocation of the runtime (D10.9). Storage of `new` or of
  `regrow` that a call gives to the C `free` breaks the contract of `free`: the call is a case of
  the trusted premise (D10.7).
- history: Amended 2026-09-29 (T-257): the rule read "memory from C is adopted with `cast`
  (D17.3)". A cast no longer adds `own` (D3.14).
  Amended 2026-11-11: the rule said "Allocation has no header, so `new`/`del` and C `malloc`/`free`
  are interchangeable". The user ruled on 2026-11-11: "I don't want anything undefined." The runtime
  now has its own allocator (D10.9), so a `del` of an owner that C gave is the runtime error
  `invalid release`, and a C function that takes the owner as `own` releases it. The compiler and
  the runtime implement this rule in a later change.

### D10.4 No pointer arithmetic
- owner: `memory-model.md`.
- rule: No pointer arithmetic: `p + 1`, `p++` and `p[i]` are errors. The only ways to get a pointer
  are `null`, `&`, `new`, `.ptr` in the positions of D3.5, a function name, calls, and a `cast`
  of another pointer to a
  pointee no larger, or of any pointer to `void*` (D3.14). No cast takes an integer to a pointer,
  and no cast takes a `void*` to a typed pointer, so arithmetic on the `u64` of an address gives
  no pointer: `cast(cast(p, u64) + 8, i32*)` is an error. D6.9 lists the only bodies and pointer
  types that can use `p[lo..hi]`. The forms `p[lo..]`, `p[..hi]` and `p[..]` are errors.
- history: Amended 2026-10-31: a cast from a `u64` gave a pointer, so the arithmetic that this
  decision refuses on a pointer was legal on the `u64` of its address, and each module could take
  `p[lo..hi]` of a raw pointer. The user ruled "(A) Close R1-R7" (user, 2026-10-31).

### D10.5 The null value
- owner: `memory-model.md`.
- rule: `null` is the zero pointer and function-pointer value. `== null` and `!= null` are allowed
  only on pointers, `void*` and function pointers; spans and strings compare `.len` or `.ptr`.
  `null` has no type of its own: it is usable only where a pointer, `void*` or function-pointer type
  is expected, so `print(null)` and `null == null` are errors. Dereferencing `null` is the runtime
  error `null dereference`, and a call of a null function pointer is the runtime error `null call`,
  each in both build modes (D10.6). Between two operands neither of which is `null`, the same-type
  rule is D6.2's.
- history: Amended 2026-09-11: the last sentence is a signpost added after T-027 consulted this
  decision for a pointer comparison that did not involve `null`.
  Amended 2026-11-11: the rule said "Dereferencing `null` is undefined behavior (a segfault in
  practice)". The user ruled on 2026-11-11: "I don't want anything undefined." A dereference of
  `null` is now the runtime error `null dereference` (D10.6). The compiler implements this rule in a
  later change.

### D10.6 Runtime checks
- owner: `memory-model.md`.
- rule: The runtime errors of this decision guard memory. Each is a runtime error in both build
  modes (D11.1), with the contract of D11.4:
  - an index out of range (D6.8) and a span expression out of range (D6.9): bounds checks are
    performed on every index and span operation;
  - `null dereference`: each evaluation of a place that goes through a null pointer, as `*p` and
    `p->f`. A load, a store, an `&`, a span expression, a `move` and a `del` of such a place are
    this error, also when the operation reads no storage, as `&p->f`: its result would derive from
    no address (D10.7);
  - `null call`: a call of a null function pointer (D3.10);
  - `invalid release`: a `del` or a `regrow` whose pointer is not `null` and is no start of a live
    allocation of the runtime; the pointer of a span or a `string` is its `.ptr` (D10.9, D12.2);
  - `out of memory`: a `new`, a `regrow` or the frame storage of a run for which the runtime has no
    storage (D10.2, D10.9);
  - a `regrow` to a count below the length of its span (D12.2).

  The compiler has no option that removes one of these checks. Bootstrap-0 is frozen, and it keeps
  its option `--no-bounds-check`. A use of an owner that is no local owner after its `move` or `del`
  reads the zero value (D17.6, D17.21). So a dereference of such a pointer is `null dereference`, an
  index of such a span or string is the index error, because its length is 0, and a `del` of it has
  no effect (D17.9). A `del` of `null` has no effect and is no error.
- history: Amended 2026-11-11: the title was "Bounds checks", and the rule said: "Bounds checks are
  performed on every index and span operation, in every build mode; `--no-bounds-check` disables
  them for benchmarking and is documented as unsafe." The user ruled on 2026-11-11: "I don't want
  anything undefined." The option was the one switch that removed a defined result, so the compiler
  loses it, and the rule now lists each runtime error that guards memory. The compiler implements
  this rule in a later change.

### D10.7 Undefined behavior in v1
- owner: `memory-model.md`.
- rule: A fort program has no undefined behavior. The compiler refuses a program with a diagnostic,
  or each operation that the program runs has a result that this log defines: a value, a runtime
  error (D11.4), the trap of a `noreturn` function (D8.5, D11.4), one of the results of D10.9 for an
  access to dead storage, or the memory fault of D10.8 when the stack cannot hold a frame.
  **The trusted premise.** One premise stays outside the guarantee. Fort cannot define what C code
  does, and it cannot define what a standard library does that the compiler did not check. Four
  cases have the behavior that C gives them, and fort defines no more:
  1. A trusted declaration or call whose row is wrong or absent (D9.8), or a function of a trusted
     module whose row for storage of C is wrong or absent (D9.8). A declaration that no row makes
     legal, and a function of a trusted module that breaks the third rule for storage of C, are this
     case too: no row can stand for them (D9.8). Examples are `memchr` declared with an `i64*`
     result for a search of one byte, a declaration whose parameter marks no `mut` at a level that C
     writes, a function that gives its caller a view of a block of `malloc` that a later call of
     `free` releases, a function that gives its caller a pointer to a record of C whose field holds
     a function pointer (D9.8, "Storage of C"), a declaration of `signal` whose parameter gives C a
     fort function as the handler, and a declaration of `setjmp` or of `longjmp` (D9.8,
     "Calls from C").
  2. C code that breaks A7 of `ownership-design.md` 5.1. Examples are C code that keeps an argument
     and gives it back in a later call, C code that starts a thread which reads or writes
     storage of fort code, C code that calls a fort function when no call of C that fort code
     made runs, and C code that returns a second time from a call that fort code made.
  3. A call in a trusted module whose arguments break the contract of its callee, which its call row
     states wrongly or does not state. Examples are a `char*` with no NUL inside its storage for
     `strlen`, a length past the end of a buffer for `memcpy`, and storage of `new` for `free`
     (D10.3). A call of C that changes a mapping of dead storage is this case too: `munmap`,
     `mprotect`, or `mmap` with a fixed address, for an address in a range that the runtime keeps
     reserved. The calls by which the runtime gives dead storage back to the system are the one
     exception (rule 6 of D10.9).
  4. A build with a standard library other than the one of the compiler: a build with `--std-dir`
     (D14.1), or with `--use std=<path>` of an artifact that `fort --lib std` built from another
     root (D9.11). It runs code that these rules did not check as `std`, such as a span of a raw
     pointer in each function.

  A module outside the trusted set declares no extern, calls no extern and names no boundary
  function (D9.8), and the three rules for storage of C bind only a function of a trusted module
  (D9.8). So cases 1 to 3 stand only in a trusted module. A module outside the trusted set
  has no undefined behavior, with no condition on its code: it can keep a pointer to storage of C
  that a function of a trusted module gave, copy it and load through it, because the row of that
  function covers each time that fort code holds the value. The row covers also each pointer, each
  span and each string to storage of C that fort code loads through the value, at any depth
  (D9.8). By the third rule, a module outside the trusted set gets no function pointer that C gave
  from a function of a trusted module (D9.8). That holds in each way that the rule names, at any
  depth. A pointer or a span to dead storage is no case of the trusted premise. A module outside the
  trusted set can give such a value to a function of a trusted module, and that function can give
  it to C. The value breaks no contract of case 3 while each access of C stays inside the bound
  that the call row gives (D9.8): rule 6 of D10.9 gives the result of each such access. An access
  of C outside that bound is case 3, as for live storage.
  **The defined results.** An earlier text of this decision listed cases of undefined behavior. Each
  case has a defined result:

  | case                                                            | defined result      | rule   |
  |-----------------------------------------------------------------|---------------------|--------|
  | a view or a copy, used after the `del` of its allocation        | dead storage        | D10.9  |
  | a pointer to a local, used after its scope or after its run     | dead storage        | D10.9  |
  | a dereference of `null`                                         | `null dereference`  | D10.6  |
  | a call of a null function pointer                               | `null call`         | D10.6  |
  | an owner that is no local owner, used after its `move` or `del` | the zero value      | D17.6  |
  | a `del` or a `regrow` of no start of a live allocation          | `invalid release`   | D10.9  |
  | a data race                                                     | cannot occur        | D9.8   |
  | an index or a span expression out of range                      | a runtime error     | D10.6  |
  | `p[lo..hi]` beyond the object                                   | the trusted premise | D6.9   |
  | a store over an owner that is not empty, a whole store          | a compile error     | D17.11 |
  | a leak of a local owner, a shallow `del`                        | a compile error     | D17.20 |
  | a `del` of a span of owners with one operand                    | a compile error     | D17.9  |
  | a local owner, used after its `move` or `del`                   | a compile error     | D17.21 |

  The rows are exact as follows. The first row is a use of a view, or of a copy made before a `move`
  or `del`, after the `del` of the allocation or after the `regrow` that released it (D12.2). The
  runtime never gives the storage of a released allocation to another object, and a local that an
  `&` names is in frame storage (D10.1), which is storage of the same kind. A read of dead
  storage gives the value that the storage held last, a write changes only dead storage, and each
  can stop the program with a memory fault. Neither reads or changes a live object (D10.9).
  The checks of `null` stand in both build modes, and FIR holds each one as a `check` of the kind
  `null` (`fir.md` 8). An owner that is no local owner is an owner in a global, a place through a
  pointer such as `p->next`, or an element of a span such as `kids[i]` (D17.21). After its `move` or
  its `del` the place holds the zero value (D17.6), and each use reads that value. Each use has one
  result:
  - a dereference of it is the runtime error `null dereference` (D10.6);
  - an index of it is the index error, and a span expression of it with a bound above 0 is the
    span error, because its `.len` is 0 (D10.6);
  - its `.len` is 0, and its `.ptr` is `null`;
  - a `del` of it has no effect (D17.9);
  - a `move` of it gives the zero value (D17.6);
  - a comparison of it with `null` is true (D10.5);
  - a copy of it, as a view or as an argument that lends it, has the zero value.

  No owner is a function pointer (D17.1), so no call goes through an owner. A `move` of an owning
  aggregate leaves the zero value in each field (D17.6), so a call through a function-pointer field
  of that aggregate is the runtime error `null call` (D10.6).
  The runtime knows the start of each live allocation, so the test of `invalid release` is exact
  (D10.9). A fort program has one thread: no trusted module declares a C function that starts a
  thread, and the lint of D9.8 reports a declaration of `pthread_create`, `clone`, `clone3`,
  `thrd_create` or `vfork`. C calls a fort function only while a call of C that fort code made
  runs (D9.8, "Calls from C"). So such a function runs inside that call, and no fort function
  runs between two operations of a run. A call of C that fort code makes returns one time to its
  caller, or it ends the process (D9.8, "Calls from C"). So the code after a call in a fort function
  runs at most one time for each run of the call. Control leaves a block only on one of the paths of
  D7.8, or the process ends. The compiler has no option that removes a check (D10.6). D6.9 gives
  the bodies that can write `p[lo..hi]`. A span beyond the object is case 3 of the trusted premise.
  The compile errors are the four obligations of D17.11, which the type of a place selects: what the
  compiler cannot prove is an error.
  There is no strict-aliasing rule:
  reading an object through a pointer to another type of the same size or a smaller one (`*cast(&x,
  u64*)` for an `f64 x`) is defined and yields the bit pattern. A load of a `bool` place gives the
  low bit of its byte, so it gives `true` or `false` for each bit pattern (D3.3).
  **The number of an address.** `cast(p, u64)` gives the number of the address that the pointer `p`
  holds (D3.14), and the print family writes that number for a pointer, a `void*` and a function
  pointer (D11.7). One storage has one number in one run: each operation of the run gives the same
  number for the same byte, while its storage is live and after its storage is dead (D10.9). This
  log fixes no number. The number of one storage can differ between two runs of one binary,
  between two builds of one program, and between a binary and the interpreter of `--fir-run`. So
  a program whose output depends on the number of an address has a defined result in each run,
  and two runs can give different results.
  A pointer to a local points at dead storage after the end of the scope of the local and after the
  return of its run, and no later local takes that storage (D10.9). Each entry of the block that
  declares a named local starts a new local, so a pointer to the local of an earlier entry points at
  dead storage.
  **Defined leaks.** Five cases keep an allocation until the process ends. Each is a defined result,
  and no rule makes it an error:
  - an allocation that only a cycle of owners holds, or that the program reaches only through such
    a cycle;
  - an allocation that an owner in a global holds, or that the program reaches only through such an
    owner;
  - an allocation that an owner holds on a path that calls `exit`, or that ends in a runtime error,
    a `panic`, a failed `assert` or a memory fault;
  - an allocation whose only owner is a place in dead storage, which a store through a pointer or
    a span to dead storage wrote, or that the program reaches only through such an owner (D10.9);
  - an allocation whose only owner is a place in storage of C, which a store through a pointer or
    a span to storage of C wrote, or that the program reaches only through such an owner (D9.8).

  **No forged pointer.** Fort code reaches storage only through a value that derives from an address
  of that storage, inside its object. A pointer to dead storage (D10.9) is such a value: it derives
  from an address of the storage that is now dead, and it reaches that dead storage only. The terms
  are exact:
  A run is one call of a fort function. Each call starts a new run with its own locals.
  A local of a run is a parameter, a named local or a temporary (D6.3) of the run. The storage of
  a local is each byte of it, its fields, its elements and its padding included. A byte of the
  frame of a run that is no storage of a local, such as padding between locals, a spilled
  register or the return address, has no address that fort code takes.
  An address of a local that a run took is a pointer or a span that an operation of that run
  computes from a place `e` that is the local or a part of it: `&e` (D5.8), and a span expression
  of `e` when `e` is a fixed array (D6.9). A part is a field or an element of a fixed array, at any
  depth, that the place reaches through no pointer and no span. An address of a global is `&e` or
  a span expression of a place of the global, and an address of an allocation is the result of a
  `new` (D10.2), of a `regrow` (D12.2) or of an `extern` that says `own` (D17.13). An address of
  the storage of a string
  literal is the `.ptr` of the literal, or a span expression of it (D3.7). An address of storage
  of C is a pointer that C gives to fort code: a result of an `extern fn`, an argument of a fort
  function that C calls, or a pointer that fort code reads from storage of C (A7).
  A value derives from an address `a` when it is `a`, when an operation computes it from operands of
  which one or more derive from `a` (`?:` is an exception below), or when a load reads it from
  storage that a store of a value that derives from `a` wrote. Each operation carries it: a copy, a
  `move`, an argument, a result, a field, an element, a `.ptr` or a `.len` of a value, an aggregate
  literal, `?:`, a cast (D3.14), an arithmetic, bitwise or shift operator, `&` or a span expression
  of a place reached through a value that derives from `a`, `p[lo..hi]` (D6.9), and each other
  operation. A call is no operation of this rule: its result derives only from what the value that
  the callee returns derives from, and the stores of the callee follow the rule for a store. A
  branch carries no derivation: the condition of an `if`, of a `switch` or of a loop gives no
  derivation to a value that a branch assigns. `?:` gives its result the derivation of the operand
  that it yields, and none from its condition or from the other operand. The load and the store can
  have different types, and a load that reads only some bytes of the store derives as well. Each of
  these steps can happen in any function, fort or C. A value derives from an address only through
  these steps: an integer constant, or bytes that no store of the program wrote, derive from no
  address, even when they are equal to one.
  The compile-time rules give this guarantee, and no undefined item is necessary for it. D3.14:
  no cast makes a pointer from an integer, gives a type to a `void*` or makes the pointee larger
  or more aligned, and no view adds or changes a pointer place, an argument of an `extern fn`
  included. D3.5: the `.ptr` of a span or a string is legal only as an operand of `==` or `!=` and
  as an argument of an `extern fn` in a trusted module, so no fort code loads or stores through
  it. D6.9 lists the only raw pointer spans. Source cannot call `rt.args_init`. D10.4: no pointer
  arithmetic. D10.6: each index and each
  span expression of a fixed array, a span or a string is in bounds, and each place that goes
  through a pointer goes through a pointer that is not `null`. No option removes these checks.
  D9.8: only a trusted module
  declares or calls an `extern fn`, or names a boundary function, and the rows of each
  declaration and each call say why A7 holds. For C, A7 of
  `ownership-design.md` 5.1 holds: C gives fort code only storage that C gave, or storage that
  fort code gave to C, with the whole pointee inside that storage, at an address aligned for the
  pointee, and with no `mut` that fort code did not give; C writes only a level that the type of a
  parameter marks `mut`; and C keeps no pointer to fort storage after the call returns. So a
  pointer that fort code holds is `null`, or a value that derives from
  an address and keeps its whole pointee inside the object of that address. That object is live,
  or its storage is dead (D10.9). For storage of C, the row of the function of a trusted module
  that gives the value says why C, the system or another process does not release or change the
  storage while fort code holds the value. The row holds at any depth: it covers each pointer,
  each span and each string to storage of C that fort code loads through the value (D9.8). A row
  that does not hold is case 1 of the trusted premise.
  A read or a write of the storage of a live local of a run goes through a value that derives from
  an address of that local that the run took. A pointer to dead storage reaches no live local, no
  live allocation and no global (D10.9). Fort code reaches a
  frame of a C function, or a byte of an allocator that is outside each allocation and outside
  dead storage, only through a
  pointer that C gave to that storage. An access by the name of a local in its own run goes through
  no value, and the guarantee covers each read and each write, of each type. It adds no
  strict-aliasing
  rule: the derivation of the value decides, and the type of the access does not.
  The guarantee holds under the trusted premise above, and it has no other condition.
- history: Amended 2026-09-29 (T-257): the list held "`del` of adopted memory (D17.3) that is not
  the start of an allocation" and "writing through a cast that added mutability into read-only
  memory". A cast adds neither `own` nor `mut` (D3.14); the second item was stale since T-085.
  Amended 2026-10-26: the user ruled "Yes, add A8 to D10.7", for assumption A8 of
  `ownership-design.md` 5.1. Before, the list had no forged pointer, so a callee could return
  `cast(cast(p, u64) + 8, i32*)` for `p = &x` of an `i32 x`, and a read through it was defined.
  Rules (b) and (e) and refinement R6 of `ownership-design.md` need the item.
  Amended 2026-10-31: the list held "an access to a local through a forged value". A read or a
  write of the storage of a local through a value that did not derive from an address of that
  local that the run took was undefined, and a forged access to a global, to an allocation, to a
  frame of a C function or to the bytes of the allocator was defined. A fort write through the
  result of `strchr` set the size word of a glibc chunk to 0, and the next `del` aborted. The user
  ruled "No undefined behavior. Fix with compile time guarantees" and "(A) Close R1-R7" (user,
  2026-10-31). D3.14, D6.9 and D17.13 now refuse each route by which fort code got such a value,
  so no program that compiles makes such an access, and the item went. The terms of the item stay
  as the terms of the guarantee, because D17.11 and D17.21 read them.
  Amended 2026-11-01: A7 let C give back storage that fort code gave to C in an earlier call, so
  `save(a[24..].ptr)` and a later `load()` gave fort code the byte after `a`, and no rule of one
  declaration can see that. The user ruled "A7: C keeps none" (user, 2026-11-01): C keeps no
  pointer to fort storage after the call returns, and C code that keeps one is outside the
  guarantee.
  Amended 2026-11-02: the guarantee named a compile rule of D17.13 on the `mut` of a pointer that
  C gives, and each module could declare an extern, so the case of a declaration that breaks A7
  stood in each module. The user directed: "Rework the design at the correct, i.e.
  vaguest/weakest link and course correct" (user, 2026-11-02). Only a trusted module declares an
  extern now, and its audit row says why A7 holds (D9.8). The coordinator ruled the same day that
  only a trusted module calls an extern or `str.from_cstr`, and that each such call has a row,
  and on 2026-11-03 that only a trusted module names a boundary function (D9.8). A module outside
  the trusted set then holds no declaration and no call that can break A7 or the contract of a C
  function, and the guarantee holds for its code with no condition on that code. The case of a
  standard library other than the one of the compiler names `--use std=` too (D9.11).
  Amended 2026-11-11: the rule said: "Undefined behavior in v1 is limited to: using a view, or a
  copy made before a `move` or `del`, after the allocation was freed; `del` of an `extern` result
  that is not the start of an allocation; dereferencing `null` or a dangling pointer; `p[lo..hi]`
  beyond the object, which only `str.from_cstr` and `rt.args_init` can write (D6.9), and which only
  trusted code calls (D9.8); calling a null function pointer; and data races." The rule also said
  that a pointer to a local "dangles" after the end of its scope, "also when a later local takes the
  same storage", and that four cases were outside the guarantee, of which the first was a build with
  `--no-bounds-check`. The user ruled on 2026-11-11: "I don't want anything undefined." The earlier
  ruling "no annotation" stands, so no compile-time rule covers a view. Each case of the list now
  has a defined result: dead storage (D10.9), a runtime error (D10.6), the zero value that a `move`
  or a `del` leaves (D17.6), a compile error (D17.11) or
  the trusted premise, which is the one premise that stays. The compiler loses `--no-bounds-check`
  (D10.6). The compiler and the runtime implement the results of D10.6 and D10.9 in a later change,
  and the lint implements the rule of one thread in a later change (D9.8). The trusted premise has
  four cases. Case 1 names a function of a trusted module whose row for storage of C is wrong or
  absent (D9.8), and case 3 names a call of C that changes a mapping of dead storage (D10.9).
  The same amendment adds the paragraph "The number of an address". Before, no sentence gave that
  number, and the run gate of `ownership-design.md` 17 asked for equal output. Probed: a program
  printed `cast(&x, u64) % 4096` for a local `x` as 3368 in a build with `-Xcc -O0`, as 3316 in a
  build with `-Xcc -O2` and as 932 with `--fir-run`. The same amendment names the load of a `bool`
  place (D3.3), and it names the time at which C calls a fort function (D9.8): case 1 and case 2
  of the trusted premise each got an example for a call at another time.
  Amended 2026-11-12: D9.8 has a third rule for storage of C, on a function pointer that C gave,
  and the rule that a call of C returns one time or ends the process. The text said "the two
  rules for storage of C"; it now says three. Case 1 names a declaration that no row makes legal
  and a function that breaks the third rule, with one example each. Case 2 got the example of C
  code that returns a second time. The trusted premise keeps its four cases. The list of the
  defined leaks had four cases, and none was an allocation whose only owner is a place in
  storage of C. It has five cases now. The note of 2026-11-11 said that the lint implements the
  rule of one thread in a later change; the lint implements it now (D9.8).

### D10.8 Stack probes
- owner: `memory-model.md`.
- rule: Frames larger than one page are probed so that a large local array plus recursion faults
  instead of skipping the guard page. Linux and Mac request `"probe-stack"="inline-asm"` on every
  fort definition.
  A module produced by `-S` carries the guarantee whatever the driver line is (D19.1).
- history: Amended 2026-09-10 with D19: the compiler emitted the page touches itself.
  Amended 2026-09-15 (T-140): Apple clang's C IR uses `__chkstk_darwin`.
  Amended 2026-09-17: Mac requested `"probe-stack"="__chkstk_darwin"` before this date. Only
  Apple's LLVM implements that probe on arm64: Homebrew clang 19.1.7 rejected it with
  `Unsupported stack probing method`. Apple clang 21 and clang 19.1.7 both accept `inline-asm` and
  emit the probes, so the default `--cc` of D14.3 can be any clang.
  Amended 2026-09-30 (T-268): every host now uses LLVM 18. Homebrew clang 18.1.8 on arm64 Mac
  accepts `inline-asm` and emits the same probe loop as clang 19.1.7 for a 100000-byte frame: a
  4096-byte `sub sp` and a `str xzr, [sp]` per page before the remainder.

### D10.9 Dead storage
- owner: `memory-model.md`.
- rule: Dead storage. The storage of an allocation is dead after its `del` (D10.3) and after its
  `regrow` (D12.2). A local that an `&` names is in frame storage (rule 3). The
  storage of such a local is dead after the end of the scope of the local, and each frame storage of
  a run is dead after the run returns. Each entry of the block that declares a named local starts a
  new local (D10.7), with new storage. The storage of a global and the storage of a string literal
  are never dead. Storage of C is no dead storage: it is storage that a call of C gave and that the
  runtime does not hold as an allocation or as frame storage. No rule of this decision gives the
  result of an access to storage of C after C, the system or another process released it. D9.8
  puts the duty on the trusted module: a function of it gives fort code no pointer, no span and no
  string to storage of C that one of the three can release or change while fort code holds the
  value, or its row says why none of them does. The duty holds at any depth: it covers each
  pointer, each span and each string to storage of C that fort code loads through the value
  (D9.8). So an access of fort code to storage of C that one of the three released shows a row
  that is wrong or absent, which is case 1 of the trusted premise (D10.7).
  1. The runtime never gives dead storage to another object. No later allocation, frame storage,
     global or allocation of C takes an address of it: the runtime keeps the address range reserved.
     The runtime keeps no state of its own in dead storage.
  2. A read through a pointer or a span to dead storage gives the value that the storage held last,
     or it stops the program with a memory fault. The value that the storage held last is the value
     that it held when it died, with the change of each later write through a pointer or a span to
     that dead storage. A write through such a value changes only dead storage, or it stops the
     program with a memory fault. Neither reads or changes a live allocation, the storage of a live
     local, a global, the frame of a run or the state of the runtime. Each access has one of its two
     results, and the rule does not say which: the runtime can keep the storage, or it can give the
     storage back to the system and keep the address range (rule 1). A read gives no third result.
     So the guarantee "No forged pointer" of D10.7 holds for a value that the program reads from
     dead storage: the read gives the value that the storage held last, as a read of live storage
     does. A `move` of an owner out of dead storage gives no second owner. Each operation that takes
     an owner out of a place leaves the zero value in that place. A `move` empties its operand, the
     implicit `move` of `return x` included (D17.5, D17.6). A `del` empties its operand (D17.9). A
     `regrow` stores the zero value into each owner slot of each old element (D12.2). So a place
     in dead storage whose owner went to another place held the zero value last. A store of an
     owner into dead storage stores a new allocation, or it takes the owner out of its source by
     one of these operations. So the place in dead storage is then the one place that holds the
     owner. The behavior is defined.
  3. A local that an `&` names is in frame storage (D10.1). An `&` names a local when the function
     holds an `&e`, or a span expression of `e` when `e` is a fixed array, for a place `e` that is
     the local or a part of it (D19.4). D10.7 gives the term "a part". The term "an `&` names"
     reads the source and no run. Frame storage is storage of the same kind as an allocation:
     rule 1 and rule 2 hold for it. A local that no `&` names has no address, so no pointer
     reaches it.
  4. `del(p)` of a pointer that is not `null` and is no start of a live allocation of the runtime is
     the runtime error `invalid release` (D10.6). Such a pointer is an interior pointer, a pointer
     to dead storage, or an address that C gave. For a span and a `string`, the pointer is the
     `.ptr`. The test is exact: the runtime knows each start. So a second `del` of one allocation,
     through a copy of its owner, is this error. `regrow(s, n)` makes the same test of the `.ptr`
     of `s` before it takes storage, so a `regrow` through such a copy is this error too (D12.2).
  5. When the runtime has no storage, or no address range, for a `new`, for a `regrow` or for the
     frame storage of a run, the operation is the runtime error `out of memory` (D10.2, D10.6).
  6. C code that a trusted module calls can get a pointer or a span to dead storage: a function of
     a trusted module gives C an argument of its caller, and the caller can be a module outside the
     trusted set. Inside the bound that the call row gives (D9.8), an access that C code or a
     system call makes to dead storage has the results of rule 2: a read gives the value that the
     storage held last, and a write changes only dead storage, or the process stops with a memory
     fault. A system call has one more result, because the system tests an address before it
     accesses the storage. For an address that the system cannot access, the call can give the
     error return of its contract (`EFAULT`), or the count of the bytes that it moved before that
     address when its contract has such a count. So a call of C with such an argument is no case of
     the trusted premise (D10.7). An access that C makes outside the bound of the row is case 3 of
     the trusted premise, as for live storage. A call that changes a mapping of dead storage is no
     access of this rule: `munmap`, `mprotect`, and `mmap` with a fixed address. The runtime makes
     such a call only to give dead storage back to the system, and it keeps the address range
     (rule 1, rule 2). Each other such call can give the address range to another object, or it
     can change the result of a later access, so rule 1 and rule 2 do not hold after it. The call
     row of such a call says why its address range holds no dead storage. A call whose row cannot
     say so is case 3 of the trusted premise.

  A memory fault is the signal of the system for an access to an address that has no storage
  (`SIGSEGV` or `SIGBUS`). The system ends the process. A memory fault is no runtime error of D11.4:
  the runtime writes no line for it and does not flush buffered output (D11.5).
  A view of an allocation, used after the `del`:

  ```fort
  node mut* own n = new(node);
  node* v = n;            // a view
  del(n);
  i32 x = v->value;       // reads dead storage, or stops with a memory fault.
                          // It never reads or changes a live object.
  ```

  A pointer to a local, used after the run returns:

  ```fort
  fn bad() i32* {
      i32 x = 5;
      return &x;          // `x` is in frame storage; the result points at dead storage
  }
  ```

  A dereference of `null` is no access to dead storage. It is a runtime error (D10.6):

  ```fort
  node* p = find(k);      // gives null
  i32 x = p->value;       // `null dereference` at this line.
  ```

- rationale: The user's rulings "no annotation" and "I don't want anything undefined." (user,
  2026-11-11) leave no proof at compile time for a view. Rule (e) of `ownership-design.md` 6.5
  measured 1,400 sites in 128 functions of `src/fort` and 17,193 sites in 1,981 functions of
  `test/fort`, and two cases stayed outside its scope (X4 and X5 of that document as it stood on
  2026-11-10). So the storage rules give the result at run time, with no annotation and no proof.
  The cost has targets. The checks of `null` cost at most 5 % of the run time. Dead storage with
  frame storage costs at most 15 % of the run time and at most 2 times the peak memory. A result
  above a target does not reopen the guarantee: it starts the next optimization of this fixed list,
  in this order.
  1. Keep a local on the stack when no callee keeps its address. A "keep" bit for each parameter, in
     the `summaries/` section of a library artifact (D9.11), holds that fact.
  2. Remove a check of `null` that the lowering proves.
  3. Give a compile error for a use after a release that one function proves on each path.
  4. Reuse dead storage after a sweep finds no pointer to it.

  Each of the optimizations 1 to 3 is legal only when it keeps each result of this decision. A
  program that the compiler accepts can tell that one of them ran only by one of the three
  differences that the run gate allows (`ownership-design.md` 17, case 5): the number of an
  address (D10.7), the depth of calls at which the stack cannot hold a frame (D10.8), and the
  operation that is the runtime error `out of memory` (rule 5). Optimization 1 can change each of
  the three for a local that it keeps on the stack. Optimization 4 does not keep them. A
  program can keep the integer of `cast(p, u64)` for a pointer `p` to dead storage, and a sweep
  finds no pointer in that integer. After the reuse, the integer can be equal to the address of a
  later allocation, so the program can tell that the reuse ran, and rule 1 says that no later
  allocation takes an address of dead storage. So optimization 4 needs a decision of its own,
  which amends rule 1, before any change implements it. It stands last in the list for that
  reason. The address
  space of a process is 128 TiB. At 1 GiB of allocation each second, it lasts 36 hours.
- history: Added 2026-11-11. The user ruled on 2026-11-11: "I don't want anything undefined." Before
  this date, D10.7 listed a use of a view after the `del` of its allocation, a use of a pointer to a
  local after its scope, and a `del` of a pointer that is no start of an allocation as undefined
  behavior, and D6.7 called the return of the address of a local "documented undefined behavior, as
  in C". The compiler and the runtime implement this rule in a later change.
  Amended 2026-11-12: rule 2 said that a `move` and a `del` store the zero value into the place,
  and `fir.md` 6 says that the emptying "is no store of D17.11". Rule 2 now says that each of the
  two empties its operand, which is the word of D17.6 and of D17.9. A `regrow` keeps the word of
  D12.2. No result changes.

## D11 Build modes and the runtime contract

### D11.1 The two build modes
- owner: `memory-model.md` (Runtime errors), `toolchain.md` (Build modes, runtime).
- rule: Two build modes. **Checked**, the default: `+ - *`, unary `-`, `++ --` and the compound
  assignments trap on overflow for signed and unsigned integers; a shift count that is negative or
  at least the operand width traps. **Release** (`fort --release`): overflow wraps in two's
  complement, and the shift count is taken modulo the width. Programs must not rely on either
  behavior for correctness. Both modes reject a store over an `own` value that the compiler cannot
  prove empty, at compile time (D17.11).
- rationale: user decision ("trap in debug, wrap in release").
- history: Amended 2026-10-22: the user made the overwrite check static. Before, checked builds
  trapped on a store over a live `own` value, and release builds stored without a check (D17.11).

### D11.2 The wrapping operators
- owner: `memory-model.md` (Runtime errors), `toolchain.md` (Build modes, runtime).
- rule: `+% -% *%` (and `+%= -%= *%=`) wrap in both modes. They exist so hashes, checksums and
  counters can be written once and behave identically in both modes. Recommended addition, flagged
  for the user.

### D11.3 Division errors in both modes
- owner: `memory-model.md` (Runtime errors), `toolchain.md` (Build modes, runtime).
- rule: Division by zero and `MIN / -1` (D6.13) are runtime errors in both modes.

### D11.4 The runtime error contract
- owner: `memory-model.md` (Runtime errors), `toolchain.md` (Build modes, runtime).
- rule: Runtime error contract: the runtime flushes buffered output, writes one line to stderr, and
  calls `abort()`, so the process dies with SIGABRT (status 134 under a shell). Formats:
  `<file>:<line>:<col>: runtime error: <message>` for checks (bounds, `null`, overflow, shift,
  division, allocation, release, enum `switch`), `<file>:<line>:<col>: panic: <message>` for
  `panic`, and `<file>:<line>:<col>: assertion failed: <expression text>` for `assert`. Deferred
  code does not
  run. The check messages are fixed, with the offending values in decimal:

  | Check                              | Message                                            |
  |------------------------------------|----------------------------------------------------|
  | index                              | `index 5 out of range for length 3` (`-1` prints signed) |
  | span bounds                        | `span bounds 2..7 out of range for length 3`       |
  | overflow of `+ - *`, `++`, `--`, unary `-` | `integer overflow`                         |
  | shift count                        | `shift count 64 out of range for i64`              |
  | division or remainder by zero      | `division by zero`                                 |
  | `MIN / -1`, `MIN % -1`             | `division overflow`                                |
  | negative `new` or `regrow` count   | `negative allocation count -1`                     |
  | `new` or `regrow` size overflow    | `allocation size overflow`                         |
  | allocation failure (D10.9)         | `out of memory`                                    |
  | `regrow` count below the length    | `regrow count 2 below length 3`                    |
  | dereference of `null` (D10.6)      | `null dereference`                                 |
  | call of a null function pointer    | `null call`                                        |
  | `del` or `regrow` of no start (D10.9) | `invalid release`                               |
  | an enum value no clause names (D7.7) | `enum value 0 is not a member of level`          |

  The end of a `noreturn` function has a trap (D19.7). Linux x86-64 raises SIGILL.
  Mac arm64 raises SIGTRAP. Neither target writes a message for this trap.
  A conforming body never reaches it. `<file>` is the path the compiler opened (search root as given
  plus the relative module path); the column of a check is that of its operator token, or of the
  builtin's name for `new`, `regrow`, `del`, `assert` and `panic`, or of the `switch` keyword for
  the default of D7.7; the `assert` text is the source text of the expression, verbatim. The
  operator token of `null dereference` is the `*` or the `->` whose operand is `null`. The operator
  token of `null call` is the `(` of the call. An `out of memory` for the frame storage of a run
  (D10.9) stands at the name of the function in its definition. A memory fault (D10.9) is no runtime
  error of this contract. The system ends the process with `SIGSEGV` or `SIGBUS`. The runtime writes
  no line and does not flush buffered output, as for the trap of a `noreturn` function.
- history: Amended 2026-09-10: the bounds message read `slice bounds ...` while spans were called
  slices (D3.5). Amended 2026-09-11 (T-020): the enum `switch` default of D7.7 was added.
  Amended 2026-09-15 (T-140): the `noreturn` trap now names both target signals.
  Amended 2026-10-22: the user made the overwrite check static, so the ownership check and its
  message `overwriting owned value` left this contract (D17.11).
  Amended 2026-11-11: the rule had no message for a dereference of `null`, for a call of a null
  function pointer, for a `del` of a pointer that is no start of an allocation and for `regrow`, and
  it named no memory fault. The user ruled on 2026-11-11: "I don't want anything undefined." Each of
  the four is now a runtime error with a fixed message (D10.6, D10.9, D12.2), and the contract says
  that a memory fault writes no line. The compiler and the runtime implement this rule in a later
  change.

### D11.5 Output buffering
- owner: `memory-model.md` (Runtime errors), `toolchain.md` (Build modes, runtime).
- rule: Output buffering: `print`/`println` write to a runtime buffer for stdout;
  `eprint`/`eprintln` are unbuffered; `fprint`/`fprintln` use one runtime buffer per descriptor, and
  `fprint(1, ...)` shares the stdout buffer with `print`. An `extern` write to a descriptor bypasses
  the buffers. Buffers flush when full, at exit, and before any runtime error. A buffered descriptor
  that is **interactive** is line-buffered as well: a newline written through it flushes the whole
  buffer, not only the bytes up to that newline, which is C's rule (C11 7.21.3p7) and makes a
  terminal show each `println` as the program runs. Interactive means `isatty` of the descriptor,
  and the runtime asks once, when it creates that descriptor's buffer or at the first output after
  a reset of the buffer, and at no other time, so that no `print` carries a system call of its
  own: a change of the file of a descriptor through a call of C is not seen until a reset. Every
  buffered descriptor is decided that way and not stdout alone, since `fprint(fd, ...)` on any
  descriptor has the same policy. The runtime exports `std.rt.flush(i32 fd)` and
  `std.rt.flush_all()`; `io.flush` calls the former, which is how a library call flushes a buffer
  the runtime owns. `std.rt.reset_buffer(i32 fd)` flushes the buffer of `fd` and resets
  it: the buffer asks `isatty` again at the next output to `fd`. `io.close` calls it before
  close(2), because a later open can give the number to a file of another type. `io.dup2` gives
  a descriptor another file, so it flushes the buffers of both descriptors and then calls it for
  the new one. So a descriptor that names a terminal after a close and an open, or after a dup2,
  is line-buffered, and one that names a regular file is not (`stdlib.md` 2.4).
- history: Amended 2026-09-11 (T-083): buffering was unconditional, so a program on a terminal
  showed nothing until it exited and its `print` output arrived after its `eprint` output whatever
  the order in the source. Amended 2026-09-11 (T-088): the two names were the C runtime's
  `fort_rt_flush` and `fort_rt_flush_all`; the behaviour is unchanged and only the runtime moved
  (D13.1 as amended).
  Amended 2026-11-06: a buffer kept the answer of `isatty` for the file that its descriptor named
  first, so after `io.dup2`, or after `io.close` and an open that got the same number, a regular
  file was line-buffered or a terminal was not (read in `std/rt.ft`). The coordinator ruled on
  2026-11-06 that `io.dup2` resets the state of the buffer of its new descriptor, and that
  `io.close` resets the buffer of the descriptor that it closes.

### D11.6 Process start
- owner: `memory-model.md` (Runtime errors), `toolchain.md` (Build modes, runtime).
- rule: Process start: the compiler emits `main(argc, argv)` in the entry module (D9.7). That
  `main` calls `std.rt.args_init(argc, argv)`, which builds the `string@` of arguments from `argv`,
  then `std.rt.args()`, which writes that span into the frame of the emitted `main`. It then calls
  the entry module's `main` (D8.6): with the span when that `main` declares the parameter, and with
  no argument when it does not. It then calls `std.rt.shutdown()` and returns `status & 0xFF`.
  Shutdown flushes output, then releases the owning argument header. `std.rt.exit` calls shutdown
  before C `exit`. Ordinary `flush_all` calls preserve the argument header.
  The span goes by pointer, which is D9.9's internal convention for an aggregate parameter. The
  span in the frame of the emitted `main` is the caller-made copy of that convention, so no second
  copy exists. `toolchain.md` 5 fixes the runtime entry points and `toolchain.md` 6 the definition
  the compiler writes.
- history: Amended 2026-09-10: the prototype took a `const struct fort_slice*` and the failure was
  `fort_rt_fail_slice`, while spans were called slices (D3.5). Amended 2026-09-11 (T-088): the C
  runtime owned `main(argc, argv)` and called `fort_entry` from C, which made `fort_entry` the one
  compiler-emitted exception to D9.8's ban on aggregates at the C boundary. With the runtime in fort
  (D13.1 as amended) the compiler emits `main` itself, so that exception is gone and the only C ABI
  surface left in a program the compiler builds is `main`, which the C start-up code calls with C
  types.
  Amended 2026-09-28 (T-212): the compiler also emitted `fort_entry` beside `main`. The emitted
  `main` called `fort_entry(args)`, and `fort_entry` copied the span into its own frame when the
  entry module's `main` declared the parameter, then called that `main`. The T-088 amendment left
  `fort_entry` unchanged and gave no reason for it. The emitted `main` now calls the entry
  module's `main` itself and passes its own span, which D9.9 already makes the caller-made copy.
  Amended 2026-12-01: normal process exit releases the runtime argument header after flushing output.

### D11.7 How the print family writes a value
- owner: `memory-model.md` (Runtime errors), `toolchain.md` (Build modes, runtime).
- rule: Value formatting by the print family: integers in decimal; `bool` as `true`/`false`; `char`
  as its byte; `u8` as a number; enums as the member name, or the number if no member matches;
  pointers, `void*` and function pointers as `0x` plus lowercase hex (`0x0` for `null`); `string` as
  its bytes; floats as the shortest decimal that round-trips in the argument's own type (`f32` or
  `f64`), `%g`-style (exponent form below 1e-4 or at 1e17 and above, the exponent written as `e`, a
  sign, and at least two digits: `1e+21`, `1.5e-07`), with `.0` appended when the text has neither
  `.` nor `e`; `inf`, `-inf`, `nan`. No separators are inserted between arguments; each argument is
  evaluated and written in turn, left to right.

## D12 Builtins

### D12.1 Builtins that take a type
- owner: `core-language.md` (Builtins).
- rule: Keywords with type operands: `new(T)`, `new(T, n)`, `sizeof(T)`, `cast(e, T)`.

### D12.2 Universe-scope functions
- owner: `core-language.md` (Builtins).
- rule: Universe-scope functions with ordinary call syntax and special typing. They may be shadowed
  by a module-level or local declaration (D7.9) and cannot be used as values:
  - `del(x)`: frees an `own` operand and empties it (D17.9); `del(s, d)` frees a span of owners
    after it moves each element into the drop `d`, which names a release-only fort function
    (D17.9);
  - `move(lv)`: yields an owning lvalue's value and empties it (D17.6). `move` and `regrow` are the
    two universe functions that yield a value, and that value must be used (`move(x);` as a
    statement is an error, D17.8);
  - `regrow(s, n)`: moves the elements of the span `s` into a new allocation of `n` elements and
    releases the old storage; the paragraph on `regrow` below gives the rule;
  - `assert(cond)`: `bool` argument; failure is a runtime error with the expression text;
  - `panic(msg)`: `string` argument; `noreturn`;
  - `print(...)`, `println(...)`: zero or more arguments of integer, float, `bool`, `char`, enum,
    pointer or `string` type to stdout, `println` appends `\n`;
  - `eprint(...)`, `eprintln(...)`: the same to stderr;
  - `fprint(fd, ...)`, `fprintln(fd, ...)`: the same to the descriptor `fd` (`i32`).

  Each argument compiles to one per-type runtime call. An untyped constant argument takes its
  default type (D4.5). Universe functions other than `move` and `regrow` yield no value: they are
  usable only as call statements (including as `defer` operands and in `for` init and step
  positions). `assert` is
  active in both build modes. Every runtime call a builtin makes is a call to a named function of
  `std.rt` (D13.1), an ordinary fort function reached by its mangled name (D9.7): the compiler holds
  the list of names, since fort has no attribute with which a module could mark a declaration as the
  target of a builtin, and `toolchain.md` 5.1 is that list. Not every builtin makes one. `move` is
  compiled where it stands, a read of the operand and a zeroing of it (D17.6), and `assert` calls
  only on the failing branch; `del` and `regrow` call, and so do `panic` and every member of the
  print family.
  **`regrow`.** In `regrow(s, n)`, `s` is an expression of type `T mut@ own`. An lvalue takes
  `move`, as each owner does (D17.6), so the usual form is `regrow(move(s), n)`. `n` is any integer
  type, as the count of `new` (D10.2). An operand of another type is a compile error: `T@ own` and
  `string own` are such types. The result is a `T mut@ own` of `n` elements in new storage. The
  first `s.len` elements are the elements of `s`, moved: each keeps its value, and an element that
  holds an owner still holds it. Each other element holds the zero value. `regrow` copies each
  byte of each element that it moves, padding included, and each byte of each other element holds
  0, padding included (D10.1). The result is in new storage also when `n` equals `s.len`.
  After it moves the elements, `regrow` stores the zero value into each owner slot of each old
  element, and then it releases the old storage. The owner slots are the slots of `slots(T)`
  (D17.11) that are in the fixed storage of the element (D17.9): an `own` reference, and each `own`
  reference in a field or in an element of a fixed array, at any level. An element of an `own` span
  that an old element held is in another allocation, which the new element owns, and `regrow` does
  not change it. Each other byte of the old storage keeps its value, so a `T` with no owner slot
  takes no store. The old storage is dead (D10.9). So a `move` through a view of an old element
  gives the zero value or a memory fault, and no second owner.
  The operand `s` is the zero span (`{null, 0}`), or its `.ptr` is the start of a live allocation
  of the runtime. When `s` is the zero span, `regrow` releases nothing, and the result is that of
  `new(T, n)`: a new span of `n` zero elements. A `.ptr` that is not `null` and is no start of a
  live allocation of the runtime is the runtime error `invalid release` (D10.6, rule 4 of D10.9).
  A span of length 0 whose `.ptr` is not `null`, as `new(T, 0)` gives it, is no zero span: `regrow`
  tests its `.ptr` and releases its storage.
  A count `n` below `s.len` is a runtime error in both build modes (D10.6, D11.4). A negative `n`, a
  size that overflows and `out of memory` are the errors of `new` (D10.2). The runtime tests in this
  order: a negative `n`, an `n` below `s.len`, the size, the operand, the storage. The operands are
  evaluated left to right (D6.3), so `n` is evaluated after a `move` in `s`: in
  `regrow(move(v), v.len * 2)` the count reads the emptied `v`. That count is 0, so the call is the
  runtime error of a count below the length when the span has an element. A count that reads the
  span goes into a local before the call. The form of doubling has two statements:

  ```fort
  u64 n = v.len * 2;
  v = regrow(move(v), n);
  ```

  The value is an `own` rvalue, so it must land (D17.8).
  The ownership analysis reads `regrow` as a `move` of `s` and a fresh allocation, with no call:
  kill rule 5 of D17.11 does not apply to it. The result is no fresh `new` of D17.11, and no gen
  rule gives a fact of an element of the result, because the first `s.len` elements can hold owners.
  The release-only bit of D17.9 reads `regrow` the same way: it is no call of an `extern fn` and no
  call of a function value. In a range loop, D17.10 refuses the `move` of the collection that such
  a `regrow` needs. `regrow` replaces the loop that moves each element into a larger span, whose
  stores the compiler cannot prove (D17.11). For a parameter `v` whose field `items` is a
  `func mut@ own`:

  ```fort
  // before
  func mut@ own bigger = new(func, cap);
  while (i < v->len) { bigger[i] = move(v->items[i]); i += 1; }
  del(v->items);
  v->items = move(bigger);
  // after
  v->items = regrow(move(v->items), cap);
  ```
- history: Amended 2026-09-11 (T-088): the calls named the C runtime's `fort_rt_*` entry points, the
  runtime being C (D13.1 as amended).
  Amended 2026-11-07: `del` takes a second operand, the drop of the elements of a span of owners
  (D17.9, the user ruling "del(s, drop)"). Before, `del` took one operand.
  Amended 2026-11-11: the rule had no `regrow`, and it said that `move` was "the one universe
  function that yields a value". The user ruled on 2026-11-11: "I don't want anything undefined."
  The user approved `regrow` on the same date, as a part of the design that follows from that
  ruling: the 13 stores of the trees that grow a span of owners in a loop have no proof under
  D17.11, and no gen rule for the elements of a fresh `new(T, n)` enters (D17.11, the history of
  2026-11-07). The compiler implements this rule in a later change.

## D13 Standard library scope

### D13.1 The standard library and the runtime are fort
- owner: `stdlib.md`.
- rule: The standard library is written in fort on top of `extern` declarations, and the runtime is
  part of it: `std.rt` is an ordinary fort module, in every import closure (D9.10) and compiled into
  the program like any other (D19.1). It owns process start and exit (D11.6), allocation (D10.2,
  D10.3), the runtime-error and panic paths (D11.4), and the formatting and buffering of the print
  family (D11.5, D11.7, D12.2); it reaches the operating system through `std.libc`, with ordinary
  `extern` declarations (D9.8).
  `toolchain.md` 5 names its entry points and fixes what each one does.
  In a library build (D9.11), `std.rt` is a module of the library `std`. The program then links
  it from the archive of that library.
- history: Amended 2026-09-11 (T-088): the runtime was `runtime/fort_rt.c`, compiled to
  `<std-dir>/fort_rt.o` and linked into every program, and this decision then called it permanent
  and not a self-hosting goal. The argument that reverses it: a builtin needs the compiler for one
  thing, the type-directed fan-out of one call into N typed calls, since fort has neither variadics
  nor generics; the *target* of each typed call can be an ordinary fort function, reached by its
  mangled name (D9.7) and compiled with the program by whole-program compilation (D9.10), exactly as
  `std.str.dup` already is. Go lowers `println` to `runtime.printint`, a Go package, and Rust lowers
  `v[i]` to `core::panicking::panic_bounds_check`, Rust code in `core`. Neither of the two things
  that kept the runtime in C applies to that target: nothing about it needs a C name and nothing
  needs a `.o`.
  Amended 2026-10-22: the user made the overwrite check static, so the runtime holds no failure
  path for it (D17.11).
  Amended 2026-10-22: every program compiled `std.rt` into its own module. D9.11 adds library
  builds, in which `std.rt` comes from the archive of the library `std`.

### D13.2 The v1 library modules
- owner: `stdlib.md`.
- rule: v1 modules: `std.sys` (exit, args, errno), `std.libc` (thin libc externs, named so that its
  short name does not collide with the common parameter name `c`), `std.mem` (copy, fill, equal),
  `std.io` (descriptors, read/write whole files and streams, close), `std.str` (compare, search,
  classify, parse integers, duplicate, NUL-terminated copies for C), `std.strbuf` (growable byte
  buffer), `std.vec` (`int_vec`, the non-generic pattern), `std.strmap` (string-keyed
  open-addressing table), `std.math` (float bit casts, abs/min/max per type), `std.sort` (an
  in-place sort of a typed span, in fort, and the pattern for each other element type),
  `std.net` (a TCP listener and a TCP connection over `std.libc`, IPv4 only and with no name
  resolution), `std.os` (the target triple and the path of the running binary) and `std.rt` (the
  runtime itself, D13.1:
  process start and exit, allocation, the failure paths, the print buffers and the float text of
  D18.1 to a descriptor or to a `str_buf`, over `std.libc` and `std.strbuf`). A C library
  function is declared in `std.libc` and nowhere else: the compiler, the runtime and the tests
  import it for `strerror`, `mkdtemp`, `fork`, `mkdir` and the like.
- history: Amended 2026-09-11 (T-087): the five `fort_rt_*` declarations stood in `std.libc`, whose
  header had to describe itself as libc "plus" the runtime; they moved to `std.rt`, so "thin libc
  externs" is true of `std.libc` without qualification. Amended 2026-09-11 (T-088): `std.rt` held
  `extern` declarations of the C runtime's entry points and nothing else; it is the runtime (D13.1
  as amended), so it declares no `fort_rt_` symbol and every module of this list is fort;
  `std.rt_float` joins the list with the float entry points D18.1 moves out of C. Note 2026-09-11
  (T-091): the migration window the note here described is closed. T-090 wrote the runtime in fort
  while the compiler still lowered every builtin to the C one, so `std.rt` held five `extern fn
  fort_rt_*` declarations for that window; T-091 retargeted the builtins, deleted the C runtime and
  those declarations, and "declares no `fort_rt_` symbol" is true of the module from that commit on
  (`bootstrap0/test/runtime_sig_test.c`, `std_rt_declares_no_runtime_c_symbol`). Amended 2026-09-13
  (T-045): `std.sort` joins the list. It is the first module this list gained after v1 was written,
  and `stdlib.md` 2.10 specifies it. Its element type must own nothing, because the sort permutes
  the elements inside C, where the ownership rules of D17 see nothing. Amended 2026-09-13 (T-107):
  `std.rt_float` held the two printers alone; it also holds the two buffer formatters of D18.1 as
  amended, and it imports `std.strbuf` for them. Amended 2026-09-14 (T-097): `std.net` joins the
  list and `stdlib.md` 2.13 specifies it. It resolves no name: `connect` reads a dotted quad,
  because `getaddrinfo` answers with a list the caller must free and no `extern` signature can
  carry that ownership across the boundary (D17, D9.8). Its seven `extern` declarations stand in
  `std.libc` with every other one, so a program that declares `socket` or `bind` itself must now
  match those signatures (D9.8).
  Amended 2026-09-14 (T-096): the entry for `std.rt_float` gave the reason for the split and no end
  for it; T-096 added the pointer to D18.1, which now carries the one condition that ends the split
  and the measurement of what the split costs today.
  Amended 2026-09-14 (T-131): the condition named in D18.1 arrived on that date, so the clause "for
  as long as the C bootstrap builds the compiler" in the `std.rt_float` entry is spent. The entry
  stays as it reads until T-132 folds the module into `std.rt`; D18.1's history note of the same
  date records that window.
  Amended 2026-09-14 (T-132): the window closed on the same date. `std.rt_float` leaves this list
  and its four functions are declarations of `std.rt`, which now imports `std.strbuf` for the two
  `append` functions. The list is one module shorter and `stdlib.md` 2.12 is a section of 2.11.
  The file `std/rt_float.ft` is gone, which took a pin of its own; D18.1's note of the same date
  says why. What the fold costs every program is measured in `notes/compiler.md` 7.
  Amended 2026-09-17: `std.os` joined the list and `stdlib.md` 2.14 specified it. Before this
  date the Linux sources of `std.libc` and `std.net` stood in `std/` and the Mac sources in
  `std/darwin/`. From that date `std.libc`, `std.net` and `std.os` had one source for each target,
  in `std/linux/` and `std/darwin/`.
  Amended 2026-09-25 (the user): every C library declaration moved into `std.libc`; until then
  the compiler, the runtime and the `test/fort` suites declared the functions they alone called.
  Amended 2026-10-31: `std.vec` held `ptr_vec`, whose slots were `void mut*`, and `std.sort`
  sorted through `libc.qsort`, whose comparator read each element through a cast from a
  `void*`. No cast gives a type to a `void*` now (D3.14), so neither works. The user ruled
  "(A) Close R1-R7" (user, 2026-10-31). A vector of pointers is a copy of the pattern with a typed
  slot, and `std.sort` sorts typed spans in fort (`stdlib.md` 2.7, 2.10).

### D13.3 The error-handling idiom
- owner: `stdlib.md`.
- rule: Error handling idiom (the earlier TBD): functions return `bool` or an error enum, with
  results delivered through `T mut*` out-parameters; `-1`/`null` sentinels where conventional;
  `panic` for programming errors; `defer` for cleanup. No `Result` type in v1.

### D13.4 The library at the C boundary
- owner: `stdlib.md`.
- rule: The stdlib never passes spans, strings or structs across an `extern` boundary; it unpacks
  `.ptr` and `.len`. Functions that hand a path to C copy it into a NUL-terminated buffer.
- history: Amended 2026-09-10: spans were called slices (D3.5).

### D13.5 Ownership in the library
- owner: `stdlib.md`.
- rule: Ownership in the library (D17): every function that allocates returns an `own` value
  (`str.dup`, `str.concat` and `strbuf.take` return `string own`, exact length, no NUL;
  `str.to_cstr` returns `char mut@ own` with a trailing NUL) or delivers it through an `own` slot
  (`io.read_file_bytes`); containers hold their storage as `own` fields (`str_buf { u8 mut@ own
  data; u64 len; }`, `int_vec`, `str_map`) and expose a value drop (`strbuf.drop`,
  `vec.int_drop`, `strmap.drop`) that takes the container by `move` and `del`s its `own` fields,
  and a `free`
  function that moves the container into its drop and leaves the zero value;
  out-parameters that receive ownership are pointers to `own` slots (`u8 mut@ own mut* out`), which
  the caller initializes to `{}` or `null`; `sys.args()` and every `view`-style accessor return
  borrowed values.
- history: Amended 2026-10-31: the list of containers held `ptr_vec`, which went with the ruling
  "(A) Close R1-R7" (user, 2026-10-31; D13.2).
  Amended 2026-11-06: each container has a value drop, and its `free` moves the container into the
  drop (the user ruling "Drop form everywhere", 2026-11-02; `spec/stdlib.md` 2.6 to 2.8). Before,
  the `free` function `del`ed the storage itself.

## D14 Toolchain and test conventions

### D14.1 The command line
- owner: `toolchain.md`.
- rule: `fort [options] entry.ft`. Options: `-o <file>` (default `a.out`), `-S` (stop after emitting
  `<entry>.ll`, D19.1), `-c` (stop after the object file), `-I <dir>` (repeatable), `--std-dir
  <dir>` (default `$FORT_STD_DIR`, else `std` beside the binary), `--release` (D11.1), `-l<lib>`
  (passed to the linker), `--cc <path>` (default `clang`
  on both targets; it must be a clang that compiles LLVM IR),
  `--target <triple>` (default built target,
  passed to `--cc` as `--target=<triple>`), `-Xcc <arg>` (repeatable, passed to `--cc` verbatim
  after the compiler's own arguments), `--cfg <list>` (D21.1, repeatable), `--check` (D20.1),
  `--json` (D20.2, only with `--check`),
  `--index` (D20.3, which implies `--check --json`), `--tokens` (lex the entry file alone and write
  its tokens to stdout; it resolves no import and parses nothing, and combining it with `--check`,
  `--json` or `--index` is a usage error), `--ast` (lex and parse the entry file alone and write its
  syntax tree to stdout as one S-expression; it resolves no import and checks nothing, and combining
  it with `--tokens`, `--check`, `--json` or `--index` is a usage error), `--fir` (check the
  closure of a program and write its FIR to stdout in the textual form of `spec/fir.md` 13, then
  stop before the emitter; it writes no file and takes the target rule of `--check`, and combining
  it with `--tokens`, `--ast`, `--check`, `--json` or `--index` is a usage error),
  `--fir-after=<pass>` (implies `--fir` and writes the FIR at the named point of `spec/fir.md`
  11; the names are `lower`, the output of the lowering, and `build-mode`, the output of the
  build-mode pass for the mode that `--release` selects, and any other
  name is a usage error), `--fir-test` (read the entry file as a FIR test of `spec/fir.md`
  16.3: check its prelude as the module `main`, parse its FIR text against that module, run the
  passes that its `//! pass:` directives name, in their order, and write the module to stdout in
  the textual form of `spec/fir.md` 13, or, when it names the pass `run`, the report of each run
  of the interpreter in its place, with the events of the run; a pass that the compiler does not
  run is an error with status 2, and combining it with `--tokens`, `--ast`, `--check`, `--json`,
  `--index`, `--fir` or `--fir-after` is a usage error), `--fir-verify-report` (implies `--fir`, and
  writes in place of the FIR one line to stdout for each function that breaks a rule of
  `spec/fir.md` 10, its first violation after the lowering or after the build-mode pass of the
  selected mode, then exits 0; `--fir-after` does not change the report), `--fir-stats` (after a
  build writes its module, write the line `lowered N of M` to stdout: N functions that the
  translator wrote of M definitions of fort functions, and N equals M, because a function that the
  translator does not write is a compile error, `spec/fir.md` 9.8; a bodiless declaration of D9.11
  is no definition; combining it with `--tokens`, `--ast`,
  `--check`, `--index`, `--fir` or `--fir-test` is a usage error), `--fir-run` (check the closure
  of a program and run its FIR with the interpreter of `spec/fir.md` 11 in place of a build, as the
  `main` that a build emits starts it; it writes no file, takes the target rule of `--check`,
  and ends as the checked build of the program ends: with its exit status, or by SIGABRT after
  an abort and by the trap signal of the target after a trap; a call that the interpreter does
  not run and an operation at which the interpreter stops are errors with status 2; combining it
  with
  `--tokens`, `--ast`, `--check`, `--json`, `--index`, `--use`, `--lib`, `--release`, `--fir`,
  `--fir-after`, `--fir-verify-report`, `--fir-test` or
  `--fir-stats` is a usage error; the run keeps each check of the checked mode), `--fir-events`
  (with `--fir-run`, write each ownership event of the run to stderr after the run, one line
  each, as `spec/fir.md` 11 spells it; it changes no status, and it is a usage error without
  `--fir-run`), `--` (each argument after it is an argument of the program of `--fir-run`, and
  it is a usage error without `--fir-run`), `--lib <name> <root>`,
  `--use <name>=<path>` (repeatable), `--emit-interface`, `--emit-summaries`, `--cache-dir
  <dir>`, `--cache-stats` and `--ar <path>` (the library builds of D9.11), `--help`, `--version`.
  `--lib` takes no entry file; every other build takes one.
  Exit status: 0 success, 1 compile error, 2 usage, toolchain (`--cc` failed) or internal error;
  usage and toolchain errors are printed as `fort: error: <message>`.
  A Linux x86-64 compiler stores `x86_64-linux-gnu` as its built target.
  A Mac arm64 compiler stores `arm64-apple-macosx11.0.0` as its built target. macOS 11.0 is the
  first macOS for Apple Silicon, and the build does not read the host version.
  The built target is `std.os.TARGET` of the standard root that the compiler is built with.
  The driver uses the stored built target when `--target` is absent.
  The compiler accepts `x86_64-linux-gnu` and `arm64-apple-macosxM.m.p` target forms.
  In IR modes, it rejects any other target form as a usage error with status 2.
  `-S --target` may select the other target and must emit IR for that selected target.
  A non-built target with `-S` requires an explicit `--std-dir` option before IR emission in a
  whole-program build. A library build reads no `--std-dir`; its used libraries carry the target.
  `--lib std` uses no library. Its root supplies the standard modules for the selected target,
  and the caller must give a root that matches that target.
  When `-S` and `-c` occur together, `-S` wins and permits that cross-target IR output.
  The caller must supply standard sources that match the selected target's C ABI and constants.
  The compiler checks that the option is present; it does not verify the sources' C ABI.
  Without `-S`, `-c` and linking require the selected target to equal the built target.
  They reject a different target with usage status 2 before IR or object output.
  The Mac compiler gets its running binary path from `_NSGetExecutablePath`.
  It uses `realpath` when that call succeeds. It uses the returned path if `realpath` fails.
  It then looks for `std` beside the binary. Linux uses `/proc/self/exe` for that lookup.
  `FORT_STD_DIR` and an explicit `--std-dir` keep their existing precedence.
- history: Amended 2026-09-10 with D19: `-S` emitted `<entry>.s`, `--cc` defaulted to `cc`, and
  `--target` and `-Xcc` did not exist. Amended 2026-09-10 with D20: `--check`, `--json` and
  `--index` did not exist. Amended 2026-09-11: `--tokens` did not exist. It is the observation point
  the self-hosted lexer is verified at, the two compilers' dumps being compared file by file over
  the whole repository, and the only thing stage2 can do before it has a parser. Amended 2026-09-11:
  `--ast` did not exist. It is the same observation point one pass later, the two compilers' syntax
  trees being compared file by file over the whole repository, and it is what a compiler with a
  parser and no checker can do.
  Amended 2026-09-15 (T-140): defaults now follow the binary's built target.
  Cross-target `-S` now uses a caller-selected standard root. Mac finds its binary through
  `_NSGetExecutablePath`.
  Amended 2026-09-15 (T-140): a two-component host version now gets a zero patch part.
  Amended 2026-09-16 (T-156): `--cfg` did not exist.
  Amended 2026-09-17: the Mac built target became the fixed `arm64-apple-macosx11.0.0`. Before
  this date the build read the host version with `sw_vers -productVersion`. On the same date the
  built target moved from the compiler's `platform` module to `std.os.TARGET` (D13.2), and the
  default `--cc` became `clang` on both targets (D14.3).
  Amended 2026-09-29 (T-221): `--fir` and `--fir-after=<pass>` did not exist. They are the
  observation point of FIR (`spec/fir.md` 17.1, open question 1), as `--ast` is of the parser.
  `--fir-after` names only the two points where FIR changes. `verify` is not a name, because
  the verifier changes nothing and runs twice (T-221 review, finding 3).
  Amended 2026-09-29 (T-224): `--fir-test` did not exist. It is the driver of the harness of
  `test/fir/` (`spec/fir.md` 16.3), as `--check` is the driver of the check mode.
  Amended 2026-09-30 (T-247): `--fir-after=build-mode` wrote the module that `--fir` writes, and
  `--fir-test` ran the one pass of its directive and refused `build-mode` with status 2. The
  build-mode pass exists now, and a test of it names the pass and then `verify`.
  Amended 2026-09-30 (T-253): `--fir-verify-report` and `--fir-stats` did not exist. They are the
  measurements of the migration (`spec/fir.md` 16.1, 16.5): the report runs rule V9 over a
  corpus without a panic, and the count gives the share of functions that the FIR path writes.
  Amended 2026-10-01 (T-255): `--fir-stats` counted "N functions that the FIR path wrote", and
  N was less than M when the direct path wrote a function. T-255 deleted the direct path, so a
  module that a build writes has N equal to M; the flag stays for `tools/ir_snapshot.sh`.
  Amended 2026-10-22: `--lib`, `--use`, `--emit-interface`, `--cache-dir`, `--cache-stats` and
  `--ar` did not exist, and every build took an entry file. They are the library builds of D9.11.
  Amended 2026-10-23: a non-built `-S` target required `--std-dir` in every build. A library
  build reads no `--std-dir`: the used library `std`, or the root of `--lib std`, supplies the
  standard modules.
  Amended 2026-10-26: `--emit-summaries` did not exist. It writes the summary file of a library
  (D9.11, `spec/ownership-design.md` 8.2); ratified by the coordinator, 2026-10-26.
  Amended 2026-10-24: `--fir-run` and `--` did not exist, and the passes of `--fir-test` were
  `none`, `verify` and `build-mode`. `--fir-run` runs the run corpus of the reference semantics
  of `spec/ownership-design.md` 3.5, and the pass `run` of `--fir-test` runs a FIR test with it.
  Amended 2026-10-24: `--fir-events` did not exist, and the report of the pass `run` held no
  event. Both report the events of the shadow state of `spec/ownership-design.md` 3.3 and 3.4.
  Amended 2026-11-11: the rule listed the option `--no-bounds-check` (D10.6), the build-mode pass
  took "the mode that `--release` and `--no-bounds-check` select", and `--fir-run` refused the
  option. The user ruled on 2026-11-11: "I don't want anything undefined." The compiler has no
  option that removes a check (D10.6), so the option goes from the list. The rule also named "an
  operation with no defined result" for a stop of the interpreter of `--fir-run`. No operation of a
  fort program is such an operation (D10.7), so the words "an operation at which the interpreter
  stops" replaced those words. The compiler implements this rule in a later change.

### D14.2 Diagnostics and recovery
- owner: `toolchain.md`.
- rule: Diagnostics go to stderr. Each diagnostic starts with a header line,
  `<file>:<line>:<col>: error: <message>`, and `note:` header lines can follow it. Errors without
  a position in the file (a missing `main`) use `1:1`. Under each header line the compiler writes
  as many rendered lines as the rendering needs, and each rendered line starts with a space. When
  the file path does not start with a space, the first byte of a line tells a header line from a
  rendered line. The rendered lines show the source line where the range of the diagnostic starts
  (D20.4), then an underline: `^` at the start column and `~` up to the end column, exclusive. A
  range that ends on a later line is underlined at least to the end of its first line, and its
  later lines need not be shown. The empty range at 1:1 and a file the compiler cannot read show
  no rendered line. A
  lexical error is reported and lexing resumes at the start of the next line, dropping the line it
  stands on with the tokens already lexed on it, so a file reports at most one lexical diagnostic
  per line and its token stream still covers the rest of the file and ends at the end of it; the
  file is parsed from those tokens, so an editor keeps the declarations after a half-typed literal,
  and the parser recovers from whatever construct the missing line broke. A file with a lexical
  error is not checked. After a syntax error the parser reports it, skips to the next statement,
  clause, field or declaration boundary and parses on, so a file reports one diagnostic for each
  construct that failed and not only for the first: at most 20 per file counted across its lexical
  and its syntax errors together, never two in a row at one position, and none for a construct whose
  tokens an earlier skip had already dropped. The skipped tokens are held in the tree as an error
  node that every later pass skips. A file with a syntax error is parsed whole and not checked.
  Every module of the closure is checked in dependency order; a declaration whose check failed has
  the error type, which silences every later diagnostic involving it, so an importer sees only its
  own errors. Positions of errors that concern a whole construct: "missing return" and a
  non-exhaustive enum `switch` are reported at the closing brace of the body or `switch`; an
  infinite-size struct at its `struct` keyword; a shadowing error at the inner declaration ("'n'
  shadows a parameter", "'n' shadows an enclosing local"). Those two are one case of a wider rule.
  A diagnostic about two declarations stands at the declaration in the module the compiler is
  checking; within one module it stands at the later of the two by position. Most such diagnostics
  report that one place and say nothing about the other: the two shadowing messages above do, and
  so do "'n' is already declared in this block", "duplicate parameter 'n'", "duplicate field 'n'"
  and "duplicate enum value N for 'n'". A diagnostic that reports the other declaration as well
  makes that second report its note. Every module of the closure is checked in dependency order
  (D9.10), which puts an imported module before its importer and leaves two modules that neither
  imports unordered. The error stands in the module being checked and not in the later of the two,
  so an unordered pair is settled as well: the module checked second carries the error. The note
  can therefore name a module the reader did not write, the standard library above all. The
  reason is the note's place. A nested note carries no severity of its own and goes with the
  error it follows (D20.2), and a client that cannot open a file may drop that file's diagnostics
  (`toolchain.md` 9.2). An error in a file the reader cannot open takes the note in the reader's
  own file with it and leaves the reader nothing. An error in the file the reader wrote survives
  the loss of its note, because the error says what is wrong. A diagnostic about anything but two
  declarations stands where the construct it names stands, in whatever file that is.
  The compiler never emits warnings in v1.
- history: Amended 2026-09-14 (T-112): which of two declarations carried the error and which
  carried the note was implemented and never decided, so no rule told a new diagnostic of that
  shape where to stand. Amended 2026-09-10 with D20: a syntax error stopped the file after one
  diagnostic with no recovery, and only the semantic errors of the first module that had any were
  reported. Amended 2026-09-10 with T-062: a lexical error stopped the compilation of the file
  after one diagnostic, the file was never parsed, and the cap of 20 counted syntax errors alone.
  Amended 2026-09-27 (T-191): a diagnostic was its header line alone, "one per line", and no line
  showed the source text or the range. The user accepted rendered lines under each header line,
  with no limit on their count, on 2026-09-25.

### D14.3 The --cc command line
- owner: `toolchain.md`.
- rule: Generated code is LLVM IR (D19.1), compiled and linked by `--cc` in one invocation, `<cc>
  --target=<triple> -O1 -fPIE -Wno-override-module -o <out> <entry>.ll [-l<lib>...] [<-Xcc
  args>...]`, `-O2` in place of `-O1` under `--release` and `-c` before `-o` when the compiler stops
  at the object; the executable is position-independent. The module holds the whole program, the
  runtime included (D9.10, D13.1), so the only inputs the line names are that module and the
  libraries the program asked for.
  Linux x86-64 and Mac arm64 use the same line, each with its own triple.
  `-c` removes the link libraries. The line passes no `-pie` and no `-Wl,-pie`: clang links a
  position-independent executable by default on both targets.
  The default `--cc` is `clang` on both targets.
  Neither target links an object from a fort C runtime (D13.1).
  A library build (D9.11) compiles the IR module of its unit with this line and `-c`. A `--lib`
  build then archives the object with `<ar> rcs`. An entry build then links its object and the
  archive of each used library with a second `--cc` line (`toolchain.md` 2.1).
- history: Amended 2026-09-10 with D19: generated code was GNU assembly, assembled and linked by the
  system C compiler. Amended 2026-09-11 (T-088): the line also named `<std-dir>/fort_rt.o`, the C
  runtime object (D13.1 as amended).
  Amended 2026-09-15 (T-140): Mac uses Apple clang and the Mach-O PIE linker flag.
  Amended 2026-09-17: the line dropped `-pie` and `-Wl,-pie`, because clang 18.1.3 for
  `x86_64-linux-gnu` and Apple clang 21 for arm64 both link a position-independent executable
  without them. The default `--cc` became `clang` on both targets. Before this date the Mac
  default was `/usr/bin/clang`. From that date the driver had no branch on the target.
  Amended 2026-10-22: every build ran one `--cc` line over one module of the whole program. D9.11
  adds library builds with a compile line, an archive line and a link line.

### D14.4 Where the language tests live
- owner: `toolchain.md`.
- rule: Language tests live under `test/lang/`: `run/<area>/NNN_name.ft` (compile, run, compare),
  `fail/<area>/NNN_name.ft` (must not compile), where `<area>` is one of `lexical constants
  operators casts mutability ownership declarations control switch defer functions structs enums
  arrays spans strings pointers globals builtins errors modes modules ffi stdlib`, plus
  `run/modules/<name>/main.ft` and `fail/modules/<name>/main.ft` for multi-file tests (the harness
  compiles `main.ft` with the directory as root and collects `error` annotations from every `.ft`
  file in it), `ffi/*.c` helpers, `programs/*.ft` for larger programs. The harness invokes `fort` on
  the test file itself (`main.ft` for multi-file tests) with `test/lang` as the working directory,
  so `<file>` in diagnostics and runtime errors is the path relative to `test/lang`. Directory tests
  exist only under `modules`. Verdicts: PASS, FAIL (the program or compiler misbehaved), ERROR (the
  compiler exited 2, crashed, timed out, or the harness could not link or start the program), XFAIL
  and XPASS for tests listed in `xfail.txt` (an ERROR on a listed test is XFAIL too). Compiler unit
  tests in C live in `bootstrap0/test/` using `test.h`.

### D14.5 Test file directives
- owner: `toolchain.md`.
- rule: Test file directives, all at the top of the file (`//!`) except `error`; in a multi-file
  test only `main.ft` carries directives and sibling modules carry none:
  - `//! run` or `//! fail` (required, first line);
  - `//! flags: --release` (extra compiler flags);
  - `//! args: a b c`; `//! link: ffi/helpers.c` (repeatable, relative to `test/lang`);
  - `//! stdin:` followed by `//< ` lines;
  - `//! stdout:` followed by `//| ` lines: the expected output is each line's text after
    `//| ` followed by a newline (a bare `//|` is an empty line); compared exactly, trailing
    spaces included; output without a final newline cannot be expressed, use `println`;
  - `//! exit: N` (default 0), `//! abort` (expect SIGABRT) or `//! signal: NAME` (expect that
    signal; the names are in `toolchain.md` 7.3);
  - `//! stderr: <substring>` (repeatable; each must appear in stderr); `flags`, `args`,
    `exit`, `abort`, `signal`, `stdin` and `stdout` appear at most once, `link`, `stderr` and
    `error-any` any number of times; a `fail` test carries at least one `error` or `error-any`;
  - `stdout`, `exit`, `abort`, `signal` and `stderr` each have a target form with the suffix
    `-<os>`, where `<os>` is a `$cfg(target_os)` value (`linux` or `macos`): `//! stdout-macos:`,
    `//! signal-macos: TRAP`, `//! exit-linux: 3`. The harness derives the OS from its `--target`
    triple. When the OS matches, the target form replaces the plain one: `stdout-<os>` replaces
    `stdout`, `stderr-<os>` replaces every `stderr`, and `exit-<os>`, `abort-<os>` or
    `signal-<os>` replaces the outcome. The plain form is the expectation of every other OS. A
    target form without its plain form (for an outcome, any of `exit`, `abort` and `signal`) is
    a lint error, and the rules of a plain directive hold for its target form: the three
    outcome forms of one OS are mutually exclusive, and only `stderr-<os>` repeats;
  - in `fail` tests, `//! error: <substring>` at the end of the offending line; every such line
    must produce a diagnostic on that line containing the substring, and no unannotated
    diagnostic may occur; `//! error-any: <substring>` at the top for errors without a useful
    line (for example circular imports).
  - every `fail` test has a golden, a file that holds the compiler's whole stderr for that test:
    `<stem>.stderr` beside `<stem>.ft`, and `expected.stderr` in the directory of a directory
    test. The stderr must equal the golden byte for byte after two normalizations: the
    `--std-dir` prefix of a path becomes `<std>`, and the absolute path of the corpus root
    becomes `<root>`. A missing golden fails the test. A golden without a `fail` test beside it
    is a lint error.
- history: Amended 2026-09-25: the `-<os>` target forms did not exist. Until then a run test
  whose outcome differs between the two targets ran on Linux alone, by an exclusion list in the
  darwin gate (4 fixtures: the trap signal, the errno numbers, the `sockaddr_in` family field
  and the import `$cfg(target_os)` selects). The same amendment lists `signal:` here; before it
  `toolchain.md` 7.2 alone named it.
  Amended 2026-09-27 (T-191): a `fail` test had no golden, and nothing held the compiler's
  stderr beyond the `error`, `error-any` and `stderr` substrings.

### D14.6 The test-to-source ratio
- owner: `toolchain.md`.
- rule: Coverage target: **more than two lines of test for each line of source** the
  project writes and ships -- the compiler (`bootstrap0/src/*.c`, `*.h`, `src/fort/*.ft`) and the
  standard library (`std/*.ft`), the runtime included, since it is `std.rt` -- measured against
  `bootstrap0/test/*.c`, `bootstrap0/test/common/*.h`, `test/**/*.ft` and `test/lang/ffi/*.c` by
  `agents/lines.py`. The implementation plan will size the corpus; the seed tests written in this
  phase establish the format and one example per feature area.
- history: Amended 2026-09-11 (T-076): until then the target was "three lines of test for each line
  of compiler", with the runtime and the standard library excluded from both sides, which credited
  library and runtime code with tests it did not have -- `test/runtime_test.c` counted 850 lines
  into the numerator while the 851 lines it tests counted nowhere, and a ticket writing `std/*.ft`
  met the ratio without the ratio seeing its code. The editor extension (`editors/`) still counts on
  neither side, that being a separate question about non-compiler code. Amended 2026-09-11 (T-088):
  the runtime is `std.rt` now (D13.1 as amended) and counts with `std/*.ft`; `runtime/*.c` and `*.h`
  stayed on the source side while those files existed. Amended 2026-09-12 (T-091): they are deleted
  and `agents/lines.py` globs them no longer, so the source side is the compiler and the standard
  library and nothing else. Amended 2026-09-14 (T-123, the user): until then the target was
  "about three lines of test for each line of source", and the corpus had never met it. Measured
  on 865a15c: 2.19, from 52963 source lines against 115824 test lines, so 3.0 needed about 43000
  further test lines. The user refused that backfill and set the target above 2.0, which the
  corpus meets today. The number changed and the rule that a ticket's own diff carries its
  tests did not: `agents/lines.py --since main --min 3.0` stays an acceptance criterion, because a
  per-branch minimum above the corpus target is what holds the corpus above its floor. Amended
  2026-09-25 (the user): the tool is `agents/lines.py`, in the gitignored directory of the process
  tooling, and no ctest runs it; until then it was `tools/lines.py` with the ctest `lines_selftest`.

### D14.7 The C-started target bootstrap chain
- owner: `toolchain.md` (8).
- rule: The production bootstrap detects and accepts exactly two host operating systems. Linux
  selects `linux` and `x86_64-linux-gnu`. Darwin selects `darwin` and
  `arm64-apple-macosx11.0.0`. The build rejects cross compilation and all other hosts.
  CMake reads `tools/bootstrap.ref` and owns the complete build graph. The file contains an ordered,
  gap-free list from `bootstrap-1`. Each row names one lowercase, full commit SHA. Each commit is in
  HEAD's history and contains the compiler and standard sources for both supported hosts. A shallow
  clone that lacks one listed commit cannot bootstrap. The C compiler builds only `bootstrap-1` for
  the detected host. Each listed source compiler builds the next listed revision for that host. The
  last listed compiler builds working-tree HEAD. The graph does not call a shell script to read the
  list or select a predecessor. CMake applies the configured checked or release mode to each source
  stage.
  `FORT_STAGE1_COMPILER` can name an external compiler. This mode skips the list and builds HEAD
  directly. `FORT_ENABLE_BOOTSTRAP0=OFF` requires that external compiler. Bootstrap mode rejects
  an external compiler. External-stage1 mode builds no C compiler target and registers no C
  compiler test. A successful native build proves the bootstrap edge.
  Add a pin only when the current last pin cannot build a required later revision. A new pin must
  build with its predecessor and build its successor. Both builds must pass on both supported host
  systems before the pin enters the list.
  The project does not maintain C-to-fort parity.
- rationale: One C compiler can start the same source chain on both supported systems. CMake records
  all dependencies and rebuilds only the affected stages.
- history: Amended 2026-09-24: the C compiler became bootstrap-0, and the list starts at
  `bootstrap-1`. Stage1 became the name of the compiler that builds HEAD. Before this date the C
  compiler was stage1 and the first listed revision was bootstrap-0.
  Amended 2026-09-17 (T-160). The two exclusive modes replace the C parity role. The
  native build proves the C-to-bootstrap-0 edge. External-stage1 mode contains no C compiler test.
  Amended 2026-09-17 (T-159). Removed the supplied-seed workflow after CMake took control
  of the complete graph. Amended 2026-09-17 (T-155). The C compiler replaces the user-supplied
  executable seed.
  Decided 2026-09-16 (T-150). The earlier chain used a supplied target seed from one source
  baseline.

## D15 Not in v1

Deferred deliberately. The specification lists each with the idiom to use instead.

Generics; untagged unions (idiom: a fat struct with a kind field); tagged unions and `Result`
(idiom: D13.3); methods; closures and nested functions; variadic fort function definitions;
variadic function-pointer types; overloading; default
and named arguments; visibility modifiers; type aliases; integer-range `for`; struct, array and
span equality; definite-assignment analysis (idiom: initialize with `{}` or a sentinel);
alignment and packed attributes (idiom: an opaque `u8[N]` field and a C shim); conditional
compilation; labeled `break` (idiom: a flag or a
helper function); raw strings; a blank identifier; compile-time function evaluation; `alignof`;
`sizeof(expr)`; array suffixes after a trailing pointer suffix (`i32[4]*[2]`, idiom: a struct);
string `switch`; linear ownership, that is compile-time detection of leaks and of use after
`move`, except the leaks of D17.20 and the uses of D17.21 (idiom: `defer del`, and the zeroing
that `move` and `del` leave behind, D17); `goto`
(never). Amended 2026-09-10: spans were called slices (D3.5). Amended 2026-10-22: the list
held "separate compilation and interface files". D9.11 adds both as library builds.
Amended 2026-10-24: D17.20 detects two kinds of leak, and linear ownership defers the others
(`spec/ownership-design.md` 6.6; user, 2026-10-24). The first is a named local of `own` reference
type at the end of its scope, or such a parameter or temporary at a `return`, that can hold an
allocation. The second is a `del` or an `own` cast that frees an object whose owners can hold
allocations. Each site of the first kind is a compile error. The compiler first reports each site
of the second kind and accepts the program; a later change makes each such site a compile error.
Before, linear ownership deferred the detection of every leak.
Amended 2026-10-25: a site of the first kind is a compile error (D17.20). Before, the compiler
reported each site of both kinds and accepted the program.
Amended 2026-10-31: D17.21 makes each use of a local owner that a `move`, a `del` or a call can
have vacated a compile error, and linear ownership defers the other uses after `move`. Before,
linear ownership deferred the detection of each use after `move`.

Deferred at the C boundary (2026-09-11, T-025): an extern link name or alias.
An extern still has no link name of its own; its declared name is its C symbol (D9.8).
Two declarations of one symbol must agree on their fixed prefix and variable-tail mark.
Amended 2026-09-15 (T-140): a C extern may now declare `...` after its fixed prefix.
Calls to that declaration may use different tail counts and types.
The compiler rejects tail types that require C default promotions.
The caller writes the explicit promotion cast. The compiler does not check C format strings.

Deferred in the runtime (2026-09-11, T-088): a flag that leaves `std.rt` out of the import
closure, for a program that carries a runtime of its own or targets an environment with none.
Every closure holds it (D9.10, D13.1) and there is no way to ask for a program without it; a
program that must not link one is outside v1.

Deferred on the toolchain side (user decision, 2026-09-10): building the module in process
through the LLVM C API, and everything that would come with it (a JIT, per-function control of
the pass pipeline, layout and target queries answered by LLVM rather than by the compiler's own
tables). The compiler appends IR text instead (D19.1) with one helper per instruction shape, so
that a later move to the API is a mechanical substitution rather than a rewrite; the idiom
meanwhile is `opt` and `llc` on the `-S` output.

## D16 Hazards not to re-litigate

Findings from the design reviews that look like bugs but are deliberate.

- Level-0 mutability is excluded from the monotone drop rule (D5.4) on purpose: the receiving
  variable's own mutability cannot alias anything.
- `.len` of a span is `u64` and nothing converts implicitly, so `for (u64 mut i = 0; ...)` is the
  idiom; `.len` of a fixed array is an untyped constant precisely to soften this. Amended
  2026-09-10: spans were called slices (D3.5).
- `print('a')` prints `a` and `print(cast('a', u8))` prints `97`, because `char` is distinct.
- `new(T)` returns `T mut* own` (D17.3); the earlier example `Point* p = new(Point);
  p->x = 10;` is now an error and must read `point mut* own p`.
- `for (i32 i = 0; ...)` is an error; the induction variable needs `mut`.
- Unsigned subtraction traps in checked mode (`len - 1` on an empty span); test before
  subtracting or use `-%` when wrapping is intended.
- `defer` captures nothing; after `defer del(p);`, a later `del(p); p = move(q);` frees `q`.
- `break` inside a `switch` inside a loop exits the switch, not the loop.
- Symbol mangling uses dots, not double underscores, because `a__b` is not injective.
- The module path separator and the member accessor are the same character on purpose (D9.1,
  D9.4), so `import std.io;` reads like a field access and nothing tells a module path from a
  qualified name by shape alone -- the dot is also the field accessor, the enum-member accessor
  (D3.9) and the qualified-name separator. Nothing has to tell them apart: an import path is its
  own grammar production and appears in no other construct, so there is nothing to parse either
  way, and the gain is one separator instead of two and a mangler that translates nothing (D9.7).
  The cost is paid in the diagnostics instead: a path whose separator is spelled `::` or `..` is
  named where it stands rather than reported as the `;` that ending the path early leaves missing
  (module-system.md 13). Weighed and rejected with it on 2026-09-11: dropping the separator before
  the brace of the grouped form, and leaving that one form on `::`.
- `extern` signatures exclude aggregates so the compiler does not need target C aggregate
  classification in v1.
- Generated code must be position-independent: `--cc` uses target PIE flags (D14.3) and
  the module names no absolute address; do not rely on `-no-pie`.
- The emitter appends LLVM IR text and never links or calls libLLVM (D19.1); the C API is
  deferred (D15), so no build of the compiler ever needs LLVM's headers or libraries.
- Never emit `nsw`, `nuw` or `exact`. Release mode's wrapping is defined (D11.1), so a
  poison-producing flag would be a miscompile waiting to happen, and in checked mode the check
  has already proved the absence of overflow, so the flag would buy nothing.
- Never emit a fast-math flag (`fast`, `nnan`, `ninf`, `reassoc` and the rest) on a float
  instruction: floats are IEEE 754 with `NaN != NaN` and no reassociation (D6.12).
- Never emit `!tbaa`. There is no strict-aliasing rule (D10.7), and emitting no type-based alias
  metadata is what makes that true by construction, without `-fno-strict-aliasing` on the `--cc`
  line.
- `own` and `mut` follow one placement rule (D5.3, D17.2): each marks the reference or storage
  of the type element it follows, and nothing precedes the base type. There is no front position
  to give a second meaning to.
- `move` and `del` empty an immutable binding; that is ownership ending, not an assignment
  (D17.6).
- `node mut* n = new(node);` is an error: an owning temporary must land in an `own` place
  (D17.8).

## D17 Ownership

Added after the v1 design review at the user's request; wherever an earlier decision or document
says ownership is "by convention", this section supersedes it.

### D17.1 The own qualifier
- owner: `type-system.md` (the `own` qualifier, placement, identity), `memory-model.md` (`move`,
  `del`, transfer, lending, the overwrite check), `core-language.md` (the `move` builtin,
  statements).
- rule: `own` is a qualifier on reference types: `T* own`, `void* own`, `T@ own`, `string own`. It
  states that the reference designates the start of a live allocation. The allocation is one of
  `new` (D10.2) or of `regrow` (D12.2), or one that an `extern` whose signature says `own` gave
  (D17.13). `del` releases an allocation of `new` or of `regrow`. A `del` of an owner that C gave
  is the runtime error `invalid release`, and a C function that takes the owner as `own` releases
  it (D10.3).
  It is erased at run time (same bits, layout and ABI) and is part of type identity: `node* own`
  and `node*` are different types, as are `fn (node* own) void` and `fn (node*) void`. `own` on a
  non-reference type (`i32 own`, `point own`, `i32[4] own`) or on a function-pointer type is an
  error; an array or struct that *contains* an `own` reference is an owning aggregate (D17.7).
- history: Amended 2026-09-29 (T-257): the allocation was "obtained from `new` (or adopted with
  `cast`, D17.3)". A cast no longer adds `own` (D3.14).
  Amended 2026-11-11: the rule said that the allocation was "obtained from `new` (or answered by an
  `extern` whose signature says `own`, D17.13) and that `del` on it is meaningful". The user ruled
  on 2026-11-11: "I don't want anything undefined." The runtime now has its own allocator (D10.9),
  so a `del` of an owner that C gave is the runtime error `invalid release` (D10.3). The rule now
  names `regrow` as a source of an allocation (D12.2). The compiler and the runtime implement this
  rule in a later change.

### D17.2 Where an own marker goes
- owner: `type-system.md` (the `own` qualifier, placement, identity), `memory-model.md` (`move`,
  `del`, transfer, lending, the overwrite check), `core-language.md` (the `move` builtin,
  statements).
- rule: Placement. An `own` follows a `*` or an `@` and marks the reference that suffix introduces
  as owning its target. It can also follow a grouped pointer, span, or string (D3.6).
  Inside `new(...)` it follows only a `*`, at every group depth (D10.2).
  `string`, a reference without a suffix (D3.7), takes it directly (`string
  own name`). It precedes `mut` in the position (`node* own mut p`, D5.3), never follows a
  non-reference base type or a fixed-array suffix (`node own*` and `node*[4] own` are errors; `node*
  own[4] t` is four owning pointers), and nothing precedes the base type.
  Each reference accepts at most one `own`, including across parentheses (D3.6).
  The outermost reference is the one the binding holds, so the `own` before the name says
  the binding owns what it refers to: `node* own p` and `u8@ own buf` are what `del(p)` and
  `del(buf)` require (D17.9). Each `own` marks one reference only: the safe failure mode for `node*
  mut@ own kids` is that `del(kids[i])` does not compile when the nodes belong to someone else (an
  arena, say).

  | Declaration                    | Meaning                                                  |
  |--------------------------------|----------------------------------------------------------|
  | `u8 mut@ own buf`              | owned span of writable bytes                             |
  | `u8@ own data`                 | owned span, read-only through this binding               |
  | `node mut* own n`              | owned writable node; `n` itself is fixed                 |
  | `node* mut@ own items`         | owned span of borrowed pointers, entries assignable      |
  | `node mut* own mut@ own kids`  | owned span of owned writable nodes, entries assignable   |
  | `node* own@ view`              | borrowed span of owned nodes                             |
  | `u8 mut@ own mut* out`         | borrowed pointer to an owned slot (an out-parameter)     |
  | `string own name`              | owned immutable characters (`str.dup`, `strbuf.take`)    |

- history: Amended 2026-09-10 with D5.3: until then an `own` before the base type marked the
  outermost reference and `node* own p` was an error. Amended 2026-09-10, separately: spans were
  called slices (D3.5).

  Amended 2026-10-05: parentheses permit multiple spellings and outer markers on grouped references.
  The former rule required one spelling for each type. Ownership restrictions stay unchanged.
  Amended 2026-10-06: the grouped clause named a pointer or span and omitted the string of D3.6.
  The clause for `new(...)` cites the group rule of D10.2.

### D17.3 What produces an owning value
- owner: `type-system.md` (the `own` qualifier, placement, identity), `memory-model.md` (`move`,
  `del`, transfer, lending, the overwrite check), `core-language.md` (the `move` builtin,
  statements).
- rule: Producers. `new(T)` yields `T mut* own` and `new(T, n)` yields `T mut@ own`, for every `T`
  that `new` accepts, which is D10.2's rule and not a second one: no `mut` in the outermost position
  of `T`, an `own` only after a `*`, and `T` itself neither `void` nor a span. `new(u8[4], n)` is
  `u8[4] mut@ own` and `new(node mut* own, n)` is `node mut* own mut@ own` whose slots are null. The
  result is always `own`, and `new` marks the storage it allocates writable (D5.8). That storage is
  the outermost position of `T`, which is why `T` may not spell a `mut` there: `new` supplies it, so
  each storage position accepts at most one `mut`. Below it `T` says what it means, and the element
  type of the
  result is the element type written -- `new(node* own, n)` is a `node* own mut@ own`, `n` owned
  slots whose nodes this span cannot write. `new(void*)` is legal
  and yields `void* mut* own`, one pointer slot, since a pointer to `void` has a size (D3.11); it is
  `new(void)` that is not
  legal, and D10.2 rejects that one. `regrow(s, n)` yields a `T mut@ own` from a
  `T mut@ own` (D12.2). Standard-library functions that allocate
  return `own` (D13.5). An `extern` whose result says `own` produces an owning value (D17.13). A
  `cast` carries `own` or drops it, and the target type of a cast decides (D3.14). A cast never
  adds `own`. Its result owns only what its operand owned. Span
  expressions (`buf[..]`, `buf[lo..hi]`) and `.ptr` always yield views, as do `&`, literals and the
  runtime's `args`.
- history: Amended 2026-09-14 (T-085): the adoption clause called itself "the same unsafe escape
  as adding `mut`" and gave a `void*` as the source of its example. D3.14 no longer lets a cast add
  `mut`, so adoption is the only unsafe mark a cast adds and the example says `void mut*`.
  Amended 2026-09-14 (T-135): `new` marked every position of `T` writable, so `new(node*,
  n)` was a `node mut* mut@ own` and `T` could spell no `mut` at all. `new(void*)` reads `void*
  mut* own` again, as it did before T-086, and the type T-086 gave it is now spelled `new(void
  mut*)`. Amended 2026-09-14 (T-086): `new(void*)` yielded `void* mut* own`, because the `void`
  base took no mark while `void mut*` was not a type. Amended 2026-09-10: the count moved out of
  the type, `new(T[n])` to `new(T, n)`. Amended
  2026-09-10, separately: the restriction read "not itself `own`, `mut` or a reference to `void`",
  which contradicted the `new(node* own, n)` in its own next clause, D10.2's parse rule, and `void*
  own` (D17.1); it was a second statement of D10.2's rule that had drifted from it, so it now cites
  it instead of restating it.
  Amended 2026-09-29 (T-257): the rule let `cast` add `own` to a pointer or span, "adopting memory
  that came from C (`cast(p, u8 mut* own)` for a `void mut*` from an extern that does not say
  `own`)", and called adoption "the one unsafe mark a cast adds". D3.14 now refuses that cast.
  Amended 2026-10-05: parentheses permit multiple spellings of one allocated element type.
  The marker and element restrictions stay unchanged across groups.
  Amended 2026-11-11: the rule named no `regrow` among the producers. The user ruled on 2026-11-11:
  "I don't want anything undefined." `regrow` is a producer (D12.2). The compiler implements this
  rule in a later change.

### D17.4 Lending
- owner: `type-system.md` (the `own` qualifier, placement, identity), `memory-model.md` (`move`,
  `del`, transfer, lending, the overwrite check), `core-language.md` (the `move` builtin,
  statements).
- rule: Lending. `own X` converts implicitly to `X` wherever a value meets an expected type, like
  dropping `mut` (D5.4); the two drops combine (`u8 mut@ own` to `u8@`). Dropping `own` at a level
  `k` is allowed only if every level between 1 and `k - 1` is immutable in the target (the D5.4
  shape: otherwise `node* mut@ w = kids; w[0] = &local;` would let `del(kids[0])` free a stack
  address) and only if no outer level keeps `own` (`node mut* own mut@ own` to `node mut* mut@ own`
  is an error, since the inner objects would then be owned by nobody); lend the whole thing instead.
  A cast is no escape from this rule behind a level that its result marks `mut`: at the first
  such level the cast must keep each pointer place of its source with its exact type, `own` mark
  included, except as an argument of an `extern fn` (D3.14). So `cast(kids, node mut* mut@)` is
  an error as `node mut* mut@ w = kids` is. In a read-only view the cast keeps each pointer place
  that carries `mut` or `own` with its exact type too (D3.14), so `cast(kids, node mut*@)` is an
  error, although `node mut*@ seen = kids` lends.
  Operands of `==`, `!=` and `?:` lend, so an `own` **lvalue** never blocks a comparison; an `own`
  **rvalue** operand is the error of D17.8 instead, `make() == null` above all, since lending it
  would leave nothing able to free it. `?:` is the exception: it yields `own` when both operands are
  `own` rvalues or `null` (D6.2), so the temporary lands wherever the conditional's value lands.
  Bootstrap-0 does not implement `?:` at all (`toolchain.md` 7.3), so that clause is carried by the
  self-hosted compiler alone: T-044 added it, with the `fail` test for
  `use(flag ? new(node) : new(node))` (`test/lang/fail/ownership/037_ternary_own_arms.ft`).
- history: Amended 2026-09-11: the comparison clause read "so `own` never blocks a comparison"
  without distinguishing an lvalue from an rvalue, which D17.8's "anything else is a compile error"
  contradicts for the rvalue (T-022). Amended 2026-09-12 (T-105): the stage1 clause cited `(D3.10)`
  for what stage1 does not implement. D3.10 decides function types and function pointers, and it
  states that function pointers are inside the bootstrap's subset; it lists nothing stage1 lacks.
  The list of the four families the C bootstrap lacks, `?:` among them, is `toolchain.md` 7.3, and
  the clause names that section now. Note 2026-09-13 (T-122): the sentence above about D3.10
  describes the log as it stood on 2026-09-13. On that date D3.10 still carried the title
  "Function types and function pointers". It still put function pointers inside the C bootstrap's
  subset, and it still listed nothing stage1 lacks. So the note above needed a date and no
  correction. Amended 2026-09-24: "Stage1" in the rule became "Bootstrap-0", the new name of the
  C compiler. The notes above use the old name.
  Amended 2026-10-26: the sentence on a cast to a target that marks level 1 `mut`. A cast was the
  escape from the drop rule at each level. D3.14 now refuses such a cast when it hides an owner
  place of its source, which is the form of this rule with a change of type. The user said "We
  can always retain own for extern callbacks. It doesn't affect C-interop." (2026-10-26), so an
  argument of an `extern fn` keeps the escape. The user then ruled "Generalize" (2026-10-26):
  the refusal covers each level that the result of the cast can change, and an added owner too.
  Amended 2026-10-27: the user ruled "Full static: no mut punning of pointers" (2026-10-27), and
  the cast keeps each pointer place, owner or not, with its exact type.
  Amended 2026-10-30: the sentence on a read-only view. The user ruled "Forbid it; typed handles"
  (2026-10-27), and a cast keeps each pointer place that carries a mark in any view (D3.14), with
  no exception for a drop that this rule makes implicitly.

### D17.5 Transfer
- owner: `type-system.md` (the `own` qualifier, placement, identity), `memory-model.md` (`move`,
  `del`, transfer, lending, the overwrite check), `core-language.md` (the `move` builtin,
  statements).
- rule: Transfer. Copying an `own` **lvalue** into an `own` place (a declaration's initializer, an
  assignment, an `own` parameter, an `own` element or field of a literal, a `return` operand that is
  not a local) requires `move(lv)`. An `own` **rvalue** (`new(...)`, a call result, `move(...)`,
  `cast(...)` to an `own` type) flows into an `own` place without it. `return x` where `x` is a
  local variable or parameter of `own` type is an implicit `move`.

### D17.6 The move builtin
- owner: `type-system.md` (the `own` qualifier, placement, identity), `memory-model.md` (`move`,
  `del`, transfer, lending, the overwrite check), `core-language.md` (the `move` builtin,
  statements).
- rule: `move(lv)` is a universe function (D12.2). Its operand is an lvalue of owning type (an `own`
  reference or an owning aggregate, D17.7); it yields the operand's value and empties the
  operand. The operand then holds its zero value (`null`, `{null, 0}`). After the emptying each
  byte of the operand holds 0, and the padding bytes of an owning aggregate are among them
  (D10.1). The emptying is no assignment, and it is no store of D17.11: the binding need not be
  `mut`, and after the move it still cannot be assigned to unless it is. When the operand is reached
  through an indirection (`*p`, `p->f`, `s[i]`), that level must be mutable, because the move
  changes storage that others can see: `move(v[0])` on a `node* own@ v` is an error, since nothing
  may be taken out of what was only lent. Fields and elements of a local value count as the local.
  Moving a zero value yields a zero value. `move` and `del` of a module-level constant (D7.10) are
  errors: it lives in read-only memory.
- history: Amended 2026-11-11: the rule said that `move` "sets the operand to its zero value", and
  it gave no value for a padding byte of an operand that is an owning aggregate. The user ruled on
  2026-11-11: "I don't want anything undefined." Each byte of the operand now holds 0 after the
  emptying, padding included (D10.1), and the emptying stays no assignment. Probed for a global
  struct `ob{u8 tag; i32 mut* own p}` whose 7 padding bytes held 255: its first word printed 0
  after its `move`, in builds with `-Xcc -O0` and `-Xcc -O2` and with `--fir-run`. A later change
  measures each lowering of the emptying against this rule.
  Amended 2026-11-12: the rule said that `move` "sets the operand to its zero value", and rule 2
  of D10.9 said that a `move` and a `del` store the zero value. `fir.md` 6 says that the emptying
  "is no store of D17.11", so one operation had the words "stores" and "no store". The rule now
  says that `move` empties the operand, which is the word of D17.9 and of `fir.md`, and that the
  emptying is no store of D17.11. No result changes.

### D17.7 Owning aggregates
- owner: `type-system.md` (the `own` qualifier, placement, identity), `memory-model.md` (`move`,
  `del`, transfer, lending, the overwrite check), `core-language.md` (the `move` builtin,
  statements).
- rule: Owning aggregates. A struct or fixed array that contains an `own` reference by value
  (directly or through nested aggregates) is owning. Copying an owning lvalue into an owning place
  (initialization, assignment, a by-value parameter, a literal element) requires `move`; returning a
  local owning value is an implicit move. Functions therefore take `vec*` or `vec mut*`. `del` of an
  aggregate is an error: `del` is shallow, and a struct frees its own fields.

### D17.8 An owning temporary must land
- owner: `type-system.md` (the `own` qualifier, placement, identity), `memory-model.md` (`move`,
  `del`, transfer, lending, the overwrite check), `core-language.md` (the `move` builtin,
  statements).
- rule: Temporaries must land. An `own` rvalue may only be bound to an `own` place, passed to an
  `own` parameter, or `del`ed. Anything else is a compile error ("owning temporary would leak"),
  because nothing could ever `del` it: converting or casting it to a non-`own` type (`node mut* n =
  new(node);`, `use(str.dup(x))`, `cast(new(node), node*)`), taking a span of it, indexing or taking
  `.ptr` of it (`new(u8, 8)[..4]`, `new(i32, 2)[0]`), accessing a field of an owning aggregate
  rvalue, and discarding it as an expression statement (`move(x);`, `str.dup(s);`).

### D17.9 What del requires
- owner: `type-system.md` (the `own` qualifier, placement, identity), `memory-model.md` (`move`,
  `del`, transfer, lending, the overwrite check), `core-language.md` (the `move` builtin,
  statements).
- rule: `del(x)` requires an `own` operand of any mutability: an `own` pointer, `void* own`, `own`
  span or `string own`, as an lvalue or an rvalue. On an lvalue, `del` empties the operand under the
  rules of D17.6, with the same mutability requirement through indirections; on an rvalue it only
  frees. `del(null)` (the literal adopts `void* own`) and `del` of a zero span or string are no-ops,
  so `del(buf); del(buf);` frees once. A use of a local owner after its `del` or `move` is a compile
  error (D17.21). A use of each other owner after its `del` or `move` reads the zero value (D17.6),
  and D10.7 names the result of each such use: a dereference is the runtime error `null dereference`
  (D10.6), and a `.len` is 0 with no error. `del` of
  a view, a sub-span, a `.ptr`, a stack address or a literal is a compile error, because none of
  them has an `own` type. This supersedes the earlier "del does not null its argument".
  A span of owners is an `own` span, of each mutability, whose element type `E` holds an `own`
  place in its fixed storage, at any level: an `own` reference, or a struct or a fixed array that
  holds one. `del` is shallow (D17.7), so after `del(s)` of a span of owners the elements can keep
  allocations that nothing frees. `del(s, d)` frees a span of owners and the owners of its
  elements. It evaluates `s` as `del(s)` does. It moves the span out of an lvalue `s` under the
  rules of D17.6, which leaves the zero value there, or it takes the value of an rvalue `s`. Then
  it calls `d(move(e))` for each element `e` of that span, from index 0 to the last, and then it
  frees the storage. A slot that holds the zero value goes into `d` too, so a drop accepts the zero
  value, as the drops of D13.5 do. The elements can be immutable: the moves out of them change
  only storage that the `del` frees.
  `d` names a fort function, as a name or as `m.f` with no parentheses, whose type is
  `fn (E) void`, exactly. A function value, a name in parentheses, an `extern fn`, a builtin and a
  value of another type are compile errors there, and so is a function of another type, a
  `noreturn` one included. `del(s, d)` of an operand that
  is no span of owners is a compile error: `'del' with a drop needs an own span whose elements
  hold owners, not <type>`. `del` takes one or two operands.
  `d` must be release-only. A function is release-only when three things are true. No statement
  of it stores a value other than a constant into a place whose type holds owners and that the
  statement reaches through memory: a global, a dereference, or an index into a span or a
  `string`. A constant of such a type is its zero value, so its store frees nothing and keeps
  nothing. It calls no `extern fn` and no function value, also when the call is harmless. Each
  fort function that it calls is release-only. The release-only functions are the greatest set
  that keeps the three conditions, so a cycle of calls with no break is release-only. A function
  whose body the build does not have is not release-only: a function of a used library (D9.11)
  among them, until its artifact holds the bit. When `d` is not release-only, `del(s, d)` is a
  compile error at `d`: `cannot drop the elements with '<d>': it is not release-only`. The notes
  name the statement that breaks the bit and the calls that reach it from `d`: `'<f>' calls '<g>'
  here` at each call of a shortest chain, and then one of `'<f>' stores an owner through memory
  here`, `'<f>' calls the extern '<x>' here`, `'<f>' calls a function value here` and `'<f>'
  calls '<g>', which has no body in this build`. A `d` with no body takes the note `'<d>' has no
  body in this build` at `d`. Checked and release builds give the same verdict, and `--check`
  gives it too.
  A `cast` that carries `own` from a span of owners to a span or a pointer of another element type
  is a compile error. The rules of D3.14 refuse each such cast: a span casts only to a span whose
  element type has the same shape, and a pointer place that carries a mark keeps its exact type.
  A cast to a span of the same element type keeps the elements, and `del(s, d)` frees them.
  `del(s)` with one operand of a span of owners leaks each allocation that an element holds. So it
  is a compile error at the name `del`, by obligation O-del of D17.11: `cannot del a span of owners
  with one operand: name the drop of its elements, del(s, <drop>)`. While the code that CI compiles
  holds such a `del`, the compiler lists each one under the option `--span-del-report` with that
  text and accepts the program. The change that makes the error needs no amendment of this entry
  (D17.11).
- rationale: a span of owners is the one owner whose elements no fact of D17.11 tracks, so no
  rule of one function can prove them empty before the storage goes (D17.20). The compiler writes
  the loop of the drain, and part 1 of D17.20 proves the parameter of `d` empty at each exit of
  `d`. The bit keeps `d` from storing an owner back into memory, which a drain could not see: the
  probe of the design wrote a new owner into element 0 through a global view of the span. So no
  element holds an allocation when the storage goes, and the analysis needs no fact of its own.
- history: Amended 2026-11-07: `del(s, d)`, the release-only bit and the rule of a `cast` of a span
  of owners, from refinement R8 of `spec/ownership-design.md` 7 (the user ruling "del(s, drop)",
  2026-11-07, over a ban of spans of owners and over a rule that proves a drain loop). Before,
  `del` took one operand, and a `del` or a `cast` of a span of owners had no rule (D17.20).
  Amended 2026-11-11: the rule said that a later change "makes each such `del` a compile error with
  that text and amends this entry", and it did not say what a use after `del` or `move` gives for an
  owner that is no local owner. The user ruled on 2026-11-11: "I don't want anything undefined." The
  rule now states the error, as obligation O-del of D17.11, and the report is the state of the
  compiler before the error. A use of an emptied owner that is no local owner reads the zero value,
  and D10.7 names the result of each such use: a load through it is the runtime error `null
  dereference` (D10.6). The compiler implements both rules in a later change.

### D17.10 Ownership in a range loop
- owner: `type-system.md` (the `own` qualifier, placement, identity), `memory-model.md` (`move`,
  `del`, transfer, lending, the overwrite check), `core-language.md` (the `move` builtin,
  statements).
- rule: A range `for` lends its collection storage.
  An owning span, `string own`, or owning fixed array never moves that storage.
  The loop never copies elements as owning values.
  A span or string lends through a header copy without its outermost `own`.
  The loop holds that header before its first iteration (D7.5).
  The checker refuses `del`, assignment, and `move` of the collection or containing storage inside
  the loop body. This rule also applies through aliases.
  The checker permits a fort call or another ownership operation only when it proves that the
  operation preserves the collection storage.
  Element writes remain legal if they do not invalidate the collection storage.
  A loop that changes its collection storage uses `while`.
  The loop variable's type is the element type without its outermost `own`.
  For `node mut* own mut@ own kids`, the variable is `node mut* c` in `for (node mut* c : kids)`.
  An `own` loop variable is an error.
  The checker refuses owning aggregate elements, because a loop variable cannot copy them without
  `move`. Iterate those collections by index.
  Moving an element out is explicit: `move(kids[i])`.
- history: Amended 2026-10-01 (T-263): The loop holds a lent header before its first iteration.
  The checker refuses operations that invalidate the collection storage inside the body.
  The previous rule lent an owning collection in its original place without this refusal.

### D17.11 The overwrite check
- owner: `type-system.md` (the `own` qualifier, placement, identity), `memory-model.md` (`move`,
  `del`, transfer, lending, the overwrite check), `core-language.md` (the `move` builtin,
  statements).
- rule: The owner rules. D17.11, D17.20 and D17.21 are the owner rules. This entry holds the frame
  of the three: the normative split, the obligations, the form catalogue and the one fact of another
  function. It then holds the overwrite check.
  **The normative split.** A decision of the owner rules holds three normative things: the
  guarantee, the obligations, and the forms that must compile. The guarantee is the compile-error
  rows of the table of D10.7. In a program that the compiler accepts with no report line of an owner
  rule, no run stores over an owner that holds an allocation, lets a local owner hold an allocation
  at the end of its scope, frees an object while an owner in it holds an allocation, or uses a local
  owner after its `move` or its `del`. The obligations and the form catalogue follow below. The gen
  rules and the kill rules of this entry, and each other rule of D17.11, D17.20 and D17.21 that says
  how the analysis proves an obligation, describe the implementation. A change of them needs no
  amendment of a decision when the gate holds. The gate tests the guarantee: no program that the
  compiler accepts, with no report line of an owner rule, gives an event of an error kind in the
  reference semantics (`spec/ownership-design.md` 3). An event of an error kind is an event whose
  disposition is a compile error (`spec/ownership-design.md` 3.4). The text of those rules stays in
  this log as the description of the implementation at the date of its last amendment.
  **The obligations come from the type.** `slots(T)` names the owner slots of a type `T`. An `own`
  reference (D17.1) is 1 slot: an `own` pointer, a `void* own`, an `own` span and a `string own`. A
  struct has the slots of each field. A fixed array has the slots of each element. An `own` span of
  an owning element type has the slots of its elements too; an empty span has no element, so it has
  no slot but its own. Each other type has no slot. The owner rules have four obligations. Each is a
  compile error when the compiler does not prove it: "Unknown is an error" (user, 2026-10-22) holds
  for each of the four.
  - O-store: each slot of the destination of a store is empty at the store. The overwrite check of
    this entry is this obligation. It covers a whole store of an aggregate.
  - O-end: each slot of a local is empty at its `dead` (part 1 of D17.20).
  - O-del: each slot of the pointee of a `del` is empty at the `del`, and a `cast` of part 2 of
    D17.20 has the same obligation. A span of owners takes `del(s, d)` (part 2 of D17.20, D17.9).
  - O-use: no use of a local owner reads it after its `move` or its `del` (D17.21).

  No syntactic condition selects what the compiler checks: the type of the place selects it. An
  operation on a place whose type has a slot has the obligation, in each form that the language can
  write it. Three rules start as reports. While the report of a rule has a line for the code that CI
  compiles, the compiler gives each site of that rule as a report line and accepts the program: the
  whole stores of O-store under `--whole-store-report`, part 2 of D17.20 under `--leak-report`, and
  the `del` of a span of owners with one operand under `--span-del-report`. A later change makes
  each of the three a compile error. That change needs no amendment of a decision, because the
  obligation is the rule and the report is the state of the compiler before the error.
  **The form catalogue.** Each form of this list must compile with no error of an owner rule and
  with no report line of one, in each storage class and for each type that the form can name. A form
  that does not compile is a defect of the compiler. A site that the compiler rejects takes one of
  these forms: no new gen rule, no kill exception and no exclusion answers such a site
  (`spec/ownership-design.md`, "Edge cases: who decides"). In the forms, `T` is an owning type: an
  `own` reference or an owning aggregate (D17.7). `P` is a place of type `T`. `T_drop` is the value
  drop of `T` (D13.5), a fort function that takes a `T` and releases each owner in it; for an `own`
  reference, `T_drop(move(x))` stands for `del(x)`. The storage classes are the places that can hold
  an owner: a local that is not memory, a memory local, a global, a field of each, an element of a
  fixed array, an element of a span, and a place through a pointer. In the examples, `box` is
  `struct box { u8 mut@ own data; }`, `box_drop` is its value drop, `make` returns a `box`, `holder`
  is `struct holder { box b; i32 n; }`, and `v->items` is a `box mut@ own`.
  1. Swap: `T nv = <value>; T old = move(P); P = move(nv); T_drop(move(old));`, in this order. When
     the lvalue is no tracked place, the form takes its address first, `T mut* q = &<lvalue>;`, and
     `P` is `*q`. An element of a fixed array takes a key local as its index.

     ```fort
     // in place of `v->items[i] = make();`
     box nv = make();
     box mut* q = &v->items[i];
     box old = move(*q);
     *q = move(nv);
     box_drop(move(old));
     ```
  2. Return the value, in place of `*out = f(...)`.

     ```fort
     // in place of `fn fill(box mut* out) void { *out = make(); }`
     fn fill() box { return make(); }
     ```
  3. Hoist the call: put the result of a call in a local, then write `move(b)` in the literal.

     ```fort
     // in place of `*p = holder{make(), 0};`
     box b = make();
     holder mut* own p = new(holder);
     *p = holder{move(b), 0};
     ```
  4. `drop_made`: `if (p == null) { return; } T v = move(*p); del(p); T_drop(move(v));`, with `p` in
     a pointer local.

     ```fort
     fn box_drop_made(box mut* own p) void {
         if (p == null) { return; }
         box v = move(*p);
         del(p);
         box_drop(move(v));
     }
     ```
  5. `del(s, T_drop)`. Move the span into a local first when it is a field, a global or an element.

     ```fort
     box mut@ own s = move(v->items);
     del(s, box_drop);
     ```
  6. `T_drop(move(x))` as the last use of `x`.

     ```fort
     box b = make();
     u64 n = b.data.len;
     box_drop(move(b));
     ```
  7. `regrow(move(s), n)` (D12.2).

     ```fort
     v->items = regrow(move(v->items), cap);
     ```

  Overwrite check. A store into an `own` reference-typed lvalue is legal only when the
  compiler proves, inside the function, that the destination holds the zero value at the store.
  Otherwise the store is a compile error, because the previous allocation could leak. The message
  is `overwriting owned value: cannot prove '<place>' is empty here`. `<place>` is the source text
  of the lvalue, or the declared name for a declaration. A note at the same position names the
  fix: `del or move '<place>' before this store`. The error and the note stand at the `=` token of
  an assignment. A declaration is a store like any other. Its error and its note stand at the
  declared name, because the parser records no location for the `=` of a declaration.
  The compiler tests the store after the right-hand side, so the effects of the right-hand side
  count (D6.3). A store of the zero value into an `own` lvalue is a store too, and it needs the
  same proof.
  Checked and release builds give the same verdict, and `--check` gives it too (D20.1). No build
  emits a runtime check for a store.
  The rule covers a store whose destination type is an `own` reference, and a whole store. A whole
  store is a store of a whole value of an owning aggregate (D17.7): its destination is a struct or
  a fixed array that holds an `own` reference in its fixed storage, at any depth. A whole store is
  legal only when the compiler proves, inside the function, that each owner below its destination
  holds the zero value at the store. The owners below a place `p` are the tracked places below `p`
  whose type is an `own` reference: each field of a struct and each element of a fixed array at
  each constant index, down to the `own` references (`fir.md` 11, Inner owners). The walk enters
  no pointer, no span and no `string`, so it ends: a struct that holds itself by value has an
  infinite size (D3.8). The test of a whole store is the test of a store into an `own` reference:
  the fact of each owner after the right-hand side and before the kill rules of the store. So a
  store of the zero value needs the proof too.
  Two kinds of whole store need no proof. The first is a store into an aggregate result, or into a
  part of it that the place reaches through no pointer and no span, as for an `own` reference
  below. The second is a store into the fixed storage of a named local when, on each path to the
  store, no store into the fixed storage of the local but a store of a zero form, and no address of
  that storage, stands after the start of the function or after the last end of the scope of the
  local (`fir.md` 11, Whole stores). A zero form is `{}`, `null`, or a literal whose members are
  each a zero form; it is the form of a store of the zero value that gen rule 4 reads (`fir.md` 11,
  Values). The rule reads the form and not the value. For `struct counted { i32 n; bool on; box b;
  }`, `c = counted{0, false, box{}};` writes the zero value and still ends the proof by this rule,
  because `0` and `false` are no zero forms. For `struct inner { u8 mut* own p; }` and `struct outer
  { inner i; u8 mut* own q; }`, `o = outer{inner{null}, null};` keeps it: the lowering puts the
  inner literal into a temporary, and the store of the temporary is a zero form too. The local then
  holds no allocation of its scope: the frame of a call holds no allocation of the call, a store of
  a zero form gives it none, and D17.20 reports a value that the local still holds at the end of its
  scope. A declaration is such a store, and so is `b = T{};` after `b.f = null;` that follows the
  declaration of `b`. No operation writes the storage of the local through a pointer to the local of
  an earlier entry of its block, or of an earlier scope: such a pointer points at dead storage, and
  a store through it changes only dead storage (D10.9). A destination of any other whole store that
  is no tracked place has no fact, so the compiler never proves its store: an element whose index is
  no key, and a place through a pointer that is not tracked.
  For a local `b` of type `box`, whose field `data` is an `own` reference, `box mut* own p =
  new(box); *p = move(b);` passes, because `new` fills `*p` with zero (gen rule 5). For a function
  `make` that returns a `box mut* own`, `p = make(); *p = move(b);` does not pass: the facts of a
  function say nothing about the result of another function. `p = new(box); *p = fill();` passes:
  `p` is fresh, so the call `fill()` keeps the fact of `p->data` (kill rule 5). For a function
  `keep` with a parameter of type `box mut*`, `p = new(box); keep(p); *p = fill();` does not pass:
  the operand `p` of `keep` ends the freshness of `p`, so the call kills the fact. For a parameter
  `q` of type `box mut*`, `del(q->data); *q = box{};` passes.
  Until the migration of the whole stores of the trees ends, a whole store that the compiler cannot
  prove is no error. `fort --whole-store-report` implies `--check` and lists each such store, and
  no build and no `--check` changes its verdict. The proof of the whole stores of one function has
  a work limit of its own (`fir.md` 11, Whole stores), and past it the compiler proves no whole
  store of the function and keeps each other verdict. A later change makes each whole store that
  the compiler cannot prove a compile error, and that change needs no amendment of this entry (the
  obligations above).
  The proof is a forward must-empty analysis over the FIR of one function (`fir.md` 11). A fact
  says that a tracked place holds the zero value. The analysis joins facts by intersection: a fact
  holds at the start of a block only when it holds at the end of each predecessor, on the edge from
  that predecessor. The edge where a test against `null` finds `null` also holds the facts of gen
  rule 6 (`fir.md` 11, Join). The entry block
  starts with the fact of each place in the storage of a temporary of the lowering and of a result
  that is no aggregate, which hold no allocation before their first store, and with no other fact.
  The analysis reads no other function, with one exception: the release-only bit of a callee
  (D17.9), which the paragraph after the kill rules gives.
  The tracked places are these, and no fact names another place:
  - a local or a global, then field projections and keyed index projections;
  - a place through a pointer local: a local of pointer type that is not memory, parameters
    included, then one dereference, then field projections and keyed index projections.
  An index projection is keyed when its index is a constant or a local that is not memory. Its
  key is that constant or that local. So an element `b[i]` is tracked when `b` is tracked and
  `i` is a key. The fact of a tracked place is keyed by its base, its projections and the keys of
  its indexes.
  So a store of an `own` reference through any other pointer, or into an element whose index is
  no key, is always an error. A global has no fact at the entry of a function, so a store into
  it needs a gen rule first: `del(g); g = move(x);` passes, and `g = move(x);` alone is an error.
  The kill rules below then apply to the fact of a global as to any other fact.
  A tracked place below `p` is a tracked place that starts with `p`, its base and all its
  projections, and continues with field projections and index projections on fixed arrays only.
  It lies in the storage of `p` and not behind a pointer.
  A fresh `new` is the value of a `new` expression of this function, before any other operation
  reads it.
  A local is memory when the function takes its address anywhere: an `&`, or a slice of a fixed
  array, whose lvalue starts at that local and contains no dereference and no index into a span
  or a `string`. An address whose lvalue passes through a dereference or through such an index
  names no byte of the local, so `&s.items[i]` leaves `s` a local that is not memory. The storage
  of an aggregate result is memory too, because it is the destination of the caller. A place reached
  through memory is a place of a memory local, a place of a global, a place through a pointer
  local, or a place that contains an index into a span or a `string`.
  Two places with one base are separate when neither has a dereference or an index into a span
  or a `string` after its first projection, and, at the first projection where they differ, both
  projections are fields. After a dereference or such an index, a place can name any storage, so
  `p->next->g` and `p->g` are not separate: `p->next` can hold the value of `p`. Two index
  projections differ when their keys differ, and an index with no key differs from every index.
  Then the places are not separate, because the two indexes can be equal.
  A pointer local `n` is fresh at a point when, on each path to that point, the last store into
  `n` writes a fresh `new`, and after that store no operand copies or moves the value of `n` and
  no `&` or slice names a place through `n`. A place through a fresh `n` contains no index into a
  span or a `string`. No other pointer can name the object of a fresh `n`, but an address of a place
  through `n` that the lowering holds for one store (`fir.md` 11, Held address, Whole stores): a
  temporary that is not memory, that only the check and the stores of that store read, and that no
  call gets. A pointer to dead storage, such as a pointer to an allocation that a `del` freed,
  reaches that dead storage only, and no later `new` takes it (D10.9).
  Each index stays in bounds and no operation accesses storage through `null`, because each such
  operation is a runtime error in each build (D10.6). So this rule needs no assumption on either.
  Borrows (refinement R6 of `spec/ownership-design.md` 7). The terms run and derive are those of
  D10.7: a run is one call of the function. A borrow local is a local that is not memory. An origin
  is the frame of a memory local, or `exposed`. The storage of an aggregate result is the
  destination of the caller, so its frame is no origin. At each point, the analysis
  gives each borrow local `v` the origins that the value of `v` can borrow, and it marks each memory
  local that can be exposed. The marks join by union: an origin or an exposure holds at the start of
  a block when it holds at the end of one predecessor. The entry block starts with no origin and no
  exposure, because no value derives from an address of a local before the run takes one.
  No step removes an exposure. A value borrows these origins:
  - a copy or a move of a place whose type is an `own` pointer: no origin, because the value holds
    the start of an allocation or `null` (D17.1), and an allocation shares no storage with a frame;
  - any other copy or move of the fixed storage of a borrow local `v`: the origins of `v`;
  - any other copy or move, of a place with a dereference or an index into a span or a `string`,
    of a global, of a memory local or of an aggregate result: `exposed`;
  - an `&`, or a slice of a fixed array, of the fixed storage of a local `x`: the frame of `x`, or
    no origin when `x` is an aggregate result. Of a place of a global that contains no dereference
    and no index into a span or a `string`: no origin. Of any other place: the origins of a copy of
    the pointer that the last load of the place reads, or no origin when that pointer is an `own`
    pointer or the pointer of an `own` span or `string`. A slice of a span or a `string`: the
    origins of a copy of it. Each of these also borrows the origins of a copy of each index of its
    place, and a slice also the origins of its bounds;
  - a call: `exposed`. A `new` and a constant: no origin. Each other operation: the origins of each
    of its operands, also an arithmetic, a comparison and a cast to an integer.
  A store into the whole of a borrow local `v` gives `v` the origins of its value, and a store into
  a part of `v` adds them. A store into any other place exposes each memory local whose frame its
  value borrows, and a call exposes each memory local whose frame one of its operands borrows,
  the callee of a call through a function value included. In a statement, the exposures of a call
  come before the kill rules, and the origins and the exposures of a store come after them.
  The pointer that the last load of a place reads is the pointer of its last dereference, or the
  pointer of the span or the `string` of its last index into a span or a `string`. A place with a
  dereference or such an index can be a place in the fixed storage of a memory local `x` whose
  frame is an origin only when that pointer borrows the frame of `x`, or borrows `exposed` while
  `x` can be exposed. When that pointer is an `own` pointer, or the pointer of an `own` span or
  `string`, the place is a place of no such local. Such a place can still be each other place
  reached through memory: each place of an aggregate result and of a global, and each place with
  a dereference or an index into a span or a `string`. Fixed storage is a place with no
  dereference and no index into a span or a `string`.
  This rule assumes that no operation accesses the storage of a local through a value that does
  not derive from an address of that local that the run took, as D10.7 gives, and that an `own`
  pointer holds the start of an allocation or `null` (D17.1). D3.14 refuses each cast that lets a
  store write an address of a local into the bytes of an owner slot, an argument of an
  `extern fn` included.
  The origins have a limit of their own. Their bits are the borrow locals times 1 more than the
  memory locals whose frames are origins, plus those memory locals. A forward fixpoint over the
  blocks gives the origins at the start of each block. It takes each block in the order of its
  number, and then each successor of a block whose state at its end changed, its origins or its
  exposures, first in, first out.
  Each transfer of a block charges its statements and its terminator times the bits. When the
  charges pass 16777216 (2^24), the kill rules read each place with a dereference or an index into a
  span or a `string` as a possible place of each memory local, as before refinement R6. A function
  with no memory local whose frame is an origin, or with no fact, takes no fixpoint and no charge.
  The functions of the compiler, its language server and the standard library charge 2883987 or
  less, and a function of the module tests or of the language tests 3037320 or less.
  These gen rules make a fact true:
  1. Entry zeroing: the entry block stores the zero value once into each local of `own`
     reference type (D19.4, `fir.md` 9.2).
  2. `del(p)` makes `p` empty (D17.9).
  3. `move(p)` makes its source `p` empty, and each tracked place below `p` (D17.6).
  4. A store of the zero value into `p` makes `p` and each tracked place below `p` empty. A store
     of the zero value is a store of a zero form: `{}`, `null`, or a literal whose members are each
     a zero form, at any depth.
  5. A store of a fresh `new` into a pointer local `n` makes each tracked place through `n` empty,
     because `new` fills its storage with zero (D10.2).
  6. A test against `null` (refinement R7 of `spec/ownership-design.md` 7): a branch on `p == null`
     or `p != null`, with the operands in either order, where `p` is a tracked place of a pointer
     type, makes `p` empty on the edge where the test finds `null`. The test reads `p` once, before
     the branch, and the fact holds from that read: the kill rules of each operation after the read
     apply to it, also between the read and the branch. The branch is that of an `if`, of a loop
     condition or of `?:`, and the test can stand under `!`. A test that is the left operand of `&&`
     or of `||` makes `p` empty in the right operand when the right operand runs only where the test
     finds `null`, as in `p == null && e` and `p != null || e`. The value of a whole `&&` or `||`
     makes no fact, because the lowering joins its two operands before the branch. `fir.md` 11
     (Tests) gives the FIR form of a test and of its edge.
  7. A store of a literal into `p` makes each tracked place below a member of `p` empty when the
     literal gives that member a zero form, or leaves that field out as a designated literal does
     (D6.5). A member that is itself a literal applies the rule to its own members. So for `struct
     flow { u64 count; bits entry; }`, whose `bits` holds an `own` reference, `f = flow{.count =
     n}; f.entry = make_bits(n);` passes: the literal leaves `entry` out, and the call keeps the
     facts of the local `f`, which is not memory. A whole store through an address that the
     lowering holds (kill rule 2) makes no member empty, because its gen rule reads its place
     through that address. So for `struct pair { u8 mut* own a; u8 mut* own b; }` and a fresh `p`
     of type `pair mut* own`, `*p = pair{.a = new(u8)}; p->b = new(u8);` is an error at `p->b`:
     the `new` of the literal is a writer.
  These kill rules make a fact false:
  1. A store into a place `d` whose base is a local or a global kills the fact of each tracked
     place with that base that is not separate from `d`. So a store into a pointer local `p` kills
     each fact through `p`, and a store into `b[j]` kills the fact of `b[i]`. A store into a
     local that is a key kills each fact whose place has that key.
  2. A store into a place through a fresh pointer local kills only what rule 1 kills. A whole
     store through an address that the lowering holds is no such store. The lowering holds such
     an address for a whole store whose place is no fixed storage and whose right side has a
     writer (a call, a `new`, a `move` or a `del`; `fir.md` 2, 9.3), such as `*p = fill()` or
     `p->inner = fill()`. The store kills as a store through another pointer (rule 3), and it ends
     the freshness of `p` (`fir.md` 11, Fresh). So for a fresh `p` and a parameter `q` of type
     `box mut*`, `del(q->data); *p = move(b); q->data = new(u8);` is an error at `q->data`, and for
     `struct holder { box inner; u8 mut* own data; }` and a fresh `p` of type `holder mut* own`,
     `p->inner = fill(); p->data = new(u8);` is an error at `p->data`.
  3. Any other store through a pointer kills each fact about a place reached through memory, with
     three exceptions. It keeps a fact about a place through a fresh pointer local. It keeps a fact
     that rule 1 keeps for the same base. It keeps a fact about a place in the fixed storage of a
     memory local whose frame is an origin when its destination cannot be a place of that local
     (Borrows above). A store is through a pointer when its destination contains a dereference or
     an index into a span or a `string`. A destination with a dereference or an index into a span
     or a `string` after its first projection, such as `p->next->g`, can name any object but such
     a memory local that it cannot be, so the store kills each fact reached through memory except a
     fact through a fresh pointer local and such a fact of a memory local.
     One pointer value names one object, and the separate fields of one object do not overlap.
     Another pointer can hold the value of `p`, so its store kills each fact through `p`.
  4. A store straight into a place of a memory local or of a global, whose destination contains
     no dereference and no index into a span or a `string`, kills each fact about a place that
     contains a dereference or an index into a span or a `string`, with two exceptions. It keeps a
     fact about a place through a fresh pointer local. For a store into a memory local `x` whose
     frame is an origin, it keeps a fact about a place that cannot be a place of `x` (Borrows
     above); a store into an aggregate result keeps no such fact. A pointer can hold the address of
     that local or global, so a place through the pointer can name the bytes of the store. The store
     writes no byte of another local or another global, so it keeps their facts. Rule 1 applies to
     its own base.
  5. A call kills each fact except the facts about a local that is not memory and about its
     places that are not reached through memory, and the facts about a place through a fresh
     pointer local. `new` and `del` are no calls under this rule. The operands of a call are read
     before its kill, so an operand that copies or moves `n` ends the freshness of `n` first. No
     pointer that a callee can reach names the object of a fresh `n`: `n` is not memory, and the
     only other pointers to the object are the held address and the address of a whole store that
     the lowering holds for a store through `n` (Fresh above), which no call gets. So the callee
     can reach no byte of the object (D10.7).
  A store applies the kill rules first and its gen rule after them. A call in the right-hand side
  kills before the store. `del` and `move` are no stores, and they apply only their gen rule.
  **The one fact of another function.** The release-only bit of a callee (D17.9) is the one fact of
  another function that the analysis reads. The release-only functions are the greatest set that
  keeps the three conditions of D17.9 over the whole unit, and a library artifact holds the bit of
  each of its functions in its `summaries/` section (D9.11). At a call that names a release-only
  fort function as its callee, kill rule 5 keeps each fact that it keeps at another call: the facts
  about a local that is not memory and about its places that are not reached through memory, and the
  facts about a place through a fresh pointer local. It also keeps each fact whose place holds only
  `field` projections and `index` projections on a fixed array or on an `own` span (`fir.md` 5.5).
  The base of such a place can be a local that is not memory, a memory local or a global. It kills
  each other fact: a place with any other projection, a dereference among them, loses its fact,
  unless the place goes through a fresh pointer local. A call through a function value reads no bit.
  Operation 2 of D17.21 keeps its rule: a call vacates each memory owner, also when its callee is
  release-only. `regrow` is no call under kill rule 5 and under operation 2 of D17.21 (D12.2).
  Each store into an `own` reference-typed place needs the fact of that place after the
  right-hand side and before its own kill rules. The entry zeroing of gen rule 1 needs none unless
  a check stands right before it. A store into an aggregate result, or into a part of it that the
  place reaches through no pointer and no span, needs none unless a check stands right before it
  (`fir.md` 11).
  That place is the destination, the storage that the store writes and whose address D6.3
  computes before the right-hand side, so a right-hand side that can change the storage that the
  lvalue names makes the store an error.
  The proof of one function has a limit. Its work is the sum of three counts in the FIR of the
  function: its statements and terminators times the sum of its overwrite checks and its stores into
  an `own` reference-typed place that need a proof, that no check stands right before and that write
  no whole temporary or result that is no memory (`fir.md` 11); its blocks times its locals; and,
  for each local `k` that is not memory, the stores whose place has the base `k` times the
  temporaries of the lowering that are not memory and that exactly one store writes, with a copy of
  `k` or with a copy of `k` cast to `u64`. The third count includes such a temporary whether or not
  an index reads it (`fir.md` 11). The first count bounds the walk of the facts, because a check or
  a store names at most one fact and a store right after a check of its place names the fact of that
  check, and the search for an equal fact. The second bounds the sets of the dataflows of the stale
  index temporaries, of the fresh pointer locals and of the whole temporaries and results that are
  no memory, whose fact takes one bit of the local. The third bounds the steps that mark the index
  temporaries stale. The analysis measures the work before any dataflow. When the work passes
  1048576 (2^20), the analysis proves no store of the function, so each store into an `own`
  reference-typed place of that function is an error, but for a store into a whole temporary or
  result that is no memory, which no lvalue names: D17.8 keeps the lowering from a store over a live
  one. The first of those errors has a second note at the same position: `the function exceeds the
  work limit of D17.11; split it`. A function with no overwrite check and no store that needs a
  proof has no work. The functions of the compiler, its language server and the standard library
  measure 25734 or less, and a function of the language tests 25216 or less. The one exception is
  `big` of `fail/ownership/060`, which passes the limit on purpose.
  `del` and `move` leave zero behind. So for locals `v`, `a` and `b`, `del(v.data); v.data =
  new(...)` passes, `a = move(b)` after `move(a)` passes, and a store into a local that holds `{}`
  or `null` passes.
  For a parameter `b` of type `int_buf mut*`, `del(b->items); b->items = new(i32, 8);` passes,
  and `b->items = new(i32, 8);` alone is an error, because the entry value of `b->items` is
  unknown. So an out-parameter store needs `del(*out); *out = move(buf);`.
  For a fresh `node mut* own n = new(node)` and locals `l` and `r`,
  `n->left = move(l); n->right = move(r);` passes: the store into `n->left` keeps the fact of the
  separate field `n->right`. For a function `g`, `g(); n->left = move(l);` passes too, because the
  call keeps the facts through the fresh `n` (kill rule 5). For parameters `p` and `q`, in
  `del(p->f); q->g = 0; p->f = new(T);` the last store is an error, because `q` can hold the value
  of `p`.
  For a parameter `v` of type `node_vec mut*`, `u64 k = v->len; del(v->items[k]);
  v->items[k] = move(n);` passes, because both elements have the key `k`. Without the local `k`,
  `v->items[v->len]` has no key, and the store is an error.
  For a parameter `l` of type `list mut*`, `node mut* own n = new(node); n->next = move(l->head);
  l->head = move(n);` passes: `n` is fresh, so the store into `n->next` keeps the fact of
  `l->head` that the `move` made.
  For the same `l`, `if (l->head == null) { l->head = new(node); }` passes, because the test makes
  `l->head` empty in the arm (gen rule 6). `if (l->head == null) { g(); l->head = new(node); }` is
  an error, because the call `g()` kills that fact (kill rule 5). For a parameter `p` of type `i32
  mut* own`, `if (p != null) { del(p); }` leaves `p` empty after the `if`: on the edge where the
  test finds `null`, and after the arm.
  For `struct cell { i32 mut* own o; u64 v; }` and a parameter `q` of type `cell mut*`, `i32 mut*
  own mut x = null; i32 mut* own mut* px = &x; del(q->o); q->o = new(i32); x = new(i32);` passes:
  `q` borrows no origin, because no address that the run takes reaches a parameter, so the store
  into `q->o` keeps the fact of `x`. For a global `P` of type `i32 mut* own mut*` and a function
  `keep` that stores its argument into `P`, `keep(&x); del(x); i32 mut* own mut* p = P; del(*p); *p
  = new(i32); x = new(i32);` is an error at `x`: the call exposes `x`, the copy of `P` borrows
  `exposed`, and the store through `p` kills the fact of `x`. `P = &x;` in place of the call exposes
  `x` too. For a parameter `n` of type `cell mut* own`, `P = &x; del(x); n->v = 1; x = new(i32);`
  passes, because `n` holds the start of an allocation (D17.1).
  A declaration in a loop is an error when the loop body does not `del` or `move` the local:
  `for (i32 mut i = 0; i < 3; i++) { i32 mut* own p = new(i32); }` is an error at `p`,
  because the back edge joins a live `p` with the entry zeroing.
- history: Amended 2026-09-11: `for (i32 mut i = 0; i < 3; i++) { i32 mut* own p = new(i32); }`
  leaked one allocation per iteration with no diagnostic, while the same program written as an
  assignment trapped (T-022's review).
  Amended 2026-10-22: the user made the overwrite check static. Before, checked builds trapped at
  run time on a store over a live `own` value, and release builds stored without a check. The user
  ruled that a destination the compiler cannot prove empty is an error ("Unknown is an error").
  The coordinator ratified on 2026-10-22 that a place through any pointer local that is not
  memory is tracked, and that a store through a pointer keeps the facts of its separate fields.
  The coordinator also ratified that an element with a constant or local index is tracked, and
  that a store through a fresh pointer and a fact through it do not kill each other.
  The coordinator ruled in review round 1 that a global is a tracked place, so that a store into
  a global after its `del` passes.
  Amended 2026-10-23: an `&` whose lvalue passes through a dereference or through an index into a
  span or a `string` makes no local memory, and a store straight into a memory local or a global
  keeps the facts of other locals and other globals (kill rule 4); ratified by the coordinator on
  2026-10-23. Before, `&s.items[i]` made `s` memory, and such a store killed each fact about a
  place reached through memory, as a store through a pointer does. Rule 4 still kills each fact
  through a pointer that is not fresh, because the pointer can hold the address of the local or
  the global.
  Corrected 2026-10-23 after review: two places are separate only when neither has a dereference
  or an index into a span or a `string` after its first projection. Before, `p->next->g` and
  `p->g` were separate, so `p->next = p; del(p->g); p->next->g = new(node); p->g = new(node);`
  passed and stored over a live allocation. The same review added the limit of 2^20 on the work
  of one function. Corrected 2026-10-23 in review round 2: the work counts the overwrite checks,
  the blocks times the locals and the stale steps, and the analysis measures it before any
  dataflow, so a function with many blocks and few checks cannot take unbounded time.
  Corrected 2026-10-23 after the final review of PR 155: the third count of the work named the
  index temporaries that copy a local. The analysis counts each temporary that one store writes
  with a copy of a local that is not memory, whether or not an index reads it, and the count
  now says so. A later review found that the errors of a function past the limit did not name
  the limit. The coordinator ruled that the first error takes the second note above.
  Amended 2026-10-24: a store tests the fact of its destination, whose address D6.3 computes
  before the right-hand side, and the rule assumes that each index stays in bounds and that no
  access goes through `null` (D10.6, D10.7); ratified by the coordinator, 2026-10-24. Before, the
  text read word for word as the fact of the lvalue after the right-hand side. That proved
  `t->cur[i] = flip(t) ? move(t->cur[i]) : move(t->cur[i]);`, where `flip` changes `t->cur`, and
  the analysis accepted the store, which wrote over a live allocation.
  Amended 2026-10-24: the entry block starts with the fact of the storage of each temporary and
  of a result that is no aggregate, so a store into a temporary or a result needs the proof too.
  The first count of the work takes the overwrite checks and the stores that need a proof, that no
  check stands right before and that write no whole temporary or result that is no memory, whose
  fact takes one bit of the local; a function with such a store has work, and past the limit a
  store into such a local is no error. The measured maxima are 11872 and 23608. Ratified by the
  coordinator, 2026-10-24. Before, the entry block started with no fact, the first count took the
  overwrite checks alone, a function with no overwrite check had no work, and the functions of the
  compiler, the server and the standard library measured 4451 or less.
  Amended 2026-10-26: gen rule 6, the edge of a test against `null` (refinement R7 of
  `spec/ownership-design.md` 7); proposed 2026-10-26, ratified by the user 2026-10-26. Before, no
  rule made a fact of a test, so for a parameter `l` of type `list mut*`, `if (l->head == null) {
  l->head = new(node); }` was an error, and the program needed a `del` of the null `l->head` first.
  Amended 2026-10-27: the borrows and the exposure of refinement R6 of `spec/ownership-design.md` 7
  narrow kill rules 3 and 4, and the origins take a limit of their own; proposed 2026-10-27,
  ratified by the user 2026-10-27. Before, a store through a pointer killed each fact of each memory
  local, and a store straight into a memory local killed each fact through a pointer that is not
  fresh. So `x = new(i32)` after a store through a parameter `q` was an error for a memory local
  `x`, though no address of `x` can reach `q`, and the `del` of an `own` pointer whose inner owners
  a store into a memory local followed was a site of part 2 of D17.20. No verdict of the five
  trees turned into an error: the 22 sites of D17.11 and the 22 of part 1 stayed, and part 2 lost
  one of 23 sites, in `test/lang/run/ownership/062`. The examples above add `run/ownership` 071 and
  072 and `fail/ownership` 076 and 077, whose two errors bring the sites of D17.11 in `test/lang`
  to 24.
  Amended 2026-10-31: the Borrows said that a same-size reinterpretation that writes an address of
  a local into the bytes of an owner slot is outside the guarantee. The user ruled "(A) Close
  R1-R7" (user, 2026-10-31), and D3.14 refuses each such cast, an argument of an `extern fn`
  included, so no form stays outside.
  Amended 2026-11-06: the measured maxima of the work are 25734 (`driver.library_entry`) for the
  compiler, its language server and the standard library, and 25216 (`main` of `run/ffi/011`) for
  the language tests. Before, the entry gave the maxima of 2026-10-24, 11872 and 23608. Later
  changes of the compiler and of the language tests made the functions longer; the limit and each
  verdict stay.
  Amended 2026-11-06: the user ruled "Check whole stores" (user, 2026-11-06), and the rule covers
  the whole stores. Before, it covered only a store whose destination type is an `own` reference,
  and it did not check an assignment of an owning aggregate field by field. So `box mut* own p =
  make(); *p = fill();` compiled and lost the allocation that `make` stored in `p->data`. The whole
  stores start as a report, as the overwrite check went from a report (5152c9fd) to an error
  (d8a9e096).
  Amended 2026-11-07: kill rule 5 keeps the facts about a place through a fresh pointer local. The
  coordinator ruled it on 2026-11-06 under the user ruling "Check whole stores" (user,
  2026-11-06), which says that `new(T)` in the same function proves a whole store. Before, a call
  killed each fact reached through memory, a fact through a fresh pointer local too, so `p =
  new(box); *p = fill();` was no proof, and `g(); n->left = move(l);` after a fresh `new` of `n`
  was an error. Measured with `fort --whole-store-report` over the 1,427 entries of the trees on
  each target: 29 of the 30 whole stores of cause 3 are proved, each a store after a fresh `new` in
  the same function. No entry changes its output under `--check` or `--leak-report`, so no error
  of D17.11 or D17.20 in the trees changes. The user ruled on 2026-11-07 "Narrow premise 1": premise
  1 of `spec/ownership-design.md` names this exception. The coordinator ruled on 2026-11-07 that a
  whole store through an address that the lowering holds kills as a store through another pointer
  and ends the freshness of `p`, the reading of `fir.md` 11; before, kill rule 2 read as if it
  covered such a store, and the compiler did not.
  Amended 2026-11-07: a zero form is a literal whose members are each a zero form at any depth, and
  gen rule 7 makes each member empty that a literal gives a zero form or leaves out. The coordinator
  ruled both on 2026-11-06 under the user ruling "Check whole stores". Before, a zero form was `{}`,
  `null`, or a literal whose members are each `{}` or `null`, so `o = outer{inner{null}, null};`
  ended the proof by the scope of a named local, and no rule made a member of a literal empty unless
  the whole literal was a zero form. Measured as above, 3 more whole stores are proved, and the
  trees go from 472 such stores to 440 on each target; still no entry changes its output under
  `--check` or `--leak-report`. A grow loop of a vector stays unproved: a gen rule for the elements
  of a fresh `new(T, n)` that keys each element loses its fact at `i += 1`, so the coordinator ruled
  on 2026-11-07 that no such rule enters, and the migration of the whole stores rewrites the 13 such
  stores of the trees.
  Amended 2026-11-11: the rule started at "Overwrite check" and held no frame of the owner rules. It
  said that "The analysis reads no other function", that a later change of the whole stores "amends
  this entry", that a store through a pointer to the local of an earlier entry "is undefined
  (D10.7)", that an access through a dangling pointer "is outside the guarantee of this rule", and
  that "a build with `--no-bounds-check` is outside the guarantee". The user ruled on 2026-11-11: "I
  don't want anything undefined." The user approved on the same date the design that follows from
  that ruling. The entry now holds the normative split, `slots(T)` with the four obligations, the
  form catalogue and the release-only bit as the one fact of another function, and each of the three
  cases has a defined result: dead storage (D10.9) or a runtime error (D10.6). The gen rules and the
  kill rules keep their text. The compiler implements the obligations over `slots(T)`, the
  release-only exception of kill rule 5 and the errors of the three reports in later changes.

### D17.12 Owned strings
- owner: `type-system.md` (the `own` qualifier, placement, identity), `memory-model.md` (`move`,
  `del`, transfer, lending, the overwrite check), `core-language.md` (the `move` builtin,
  statements).
- rule: Strings. `string own` is an owned, immutable character sequence: `str.dup`, `str.concat` and
  `strbuf.take` return it; literals, sub-strings and `sys.args()` are `string`. `del(string own)` is
  legal and `del(string)` is not. A string built in a `u8 mut@ own` becomes a `string own` with
  `cast(move(buf), string own)` (the target says `own`, so the source must be moved, D3.14);
  `cast(buf, string)` lends a view instead. A store into a `string own` lvalue obeys the
  overwrite check of D17.11, at compile time.
- history: Amended 2026-10-22: the user made the overwrite check static, and the rule gained the
  sentence on a store into a `string own` lvalue (D17.11).

### D17.13 own in an extern signature
- owner: `type-system.md` (the `own` qualifier, placement, identity), `memory-model.md` (`move`,
  `del`, transfer, lending, the overwrite check), `core-language.md` (the `move` builtin,
  statements).
- rule: `own` may appear in `extern` signatures. It is erased, and it documents the C side's
  convention: `extern fn malloc(u64 n) void mut* own;` (the storage malloc answers is storage the
  caller may write, D3.11), `extern fn free(void* own p) void;` (a caller drops the `mut` at the
  call, D5.4). Signature identity includes `own` (D9.8). A C function whose result is owned on
  some calls and borrowed on others is declared in its borrowing form, because one symbol has one
  signature (D9.8). The owning form is a fort function that allocates the buffer itself:
  `std.libc` declares `realpath` with a `char mut*` buffer, and `std.os.real_path` allocates that
  buffer with `new`.
  **The `mut` of a pointer from C is a point of the audit.** No compile rule reads the `mut` of a
  pointer type that C gives: a result, a parameter type of a callback, or a type that a `mut`
  level of a parameter holds. Only a trusted module declares an `extern fn` (D9.8), and the audit
  row of each declaration says why each such type marks `mut` only where C gives storage that
  fort code may write (the point `gives:` of A7 of `ownership-design.md` 5.1). C gives such
  storage in three cases: storage of C that the contract makes writable, as
  `__errno_location() i32 mut*`; a new allocation, which the type says with `own`, as
  `malloc(u64 n) void mut* own`; and an argument that fort code gave with that `mut`, as
  `getcwd(char mut* buf, u64 size) char mut*`. So `extern fn strchr(char* s, i32 c) char mut*`
  breaks A7: `strchr(cast(&x, char*), c)` gives a writable pointer into an immutable local `x`.
  `strchr(char* s, i32 c) char*` keeps A7. An out-parameter marks `mut` the level that C writes,
  and the pointer that C stores there marks only what C gives: `strtod(char* s, char* mut* end)
  f64`, because C stores a pointer into `s` in `*end`. A C stream or a C object that one C
  function opens and another closes is an allocation of C: `opendir(char* path) void mut* own`
  with `closedir(void mut* own dir) i32`.
- history: Amended 2026-09-14 (T-086): `malloc` was declared `void* own`, because `void mut*` was
  not a type until D3.11 was amended.
  Amended 2026-09-29 (T-257): added the borrowing form for a C result that is owned on some calls
  only. A cast no longer adds `own` (D3.14), so an `extern` signature is the one way that C memory
  gets an owner.
  Amended 2026-10-31: an extern result could mark `mut` where no argument had the mark, so
  `strchr` gave a writable pointer into a local that fort code lent read-only. The user ruled
  "(A) Close R1-R7" (user, 2026-10-31). A count at 855b512f over `src`, `std`, `test/fort`,
  `test/lsp`, `test/lang` and `test/library` found 2 such declarations, `opendir` in the two
  `std.libc` modules, which now says `own`. `__errno_location`, `__error`, `fdopendir` and the
  C allocators of three tests have no pointer parameter and stay legal. A review of 2026-10-31
  found that the first text read the result alone and the fixed parameters alone: `...`, a
  function pointer parameter, a callback parameter and a function pointer result each gave back
  a `mut` (probed). The rule now reads each type that C gives, and the count stays 2. A review of
  2026-11-01 found the out-parameter: `strtol` with `char mut* mut* endptr` stored a `mut` pointer
  into the immutable argument (probed). The rule now reads the types that a `mut` level of a
  parameter holds, and the count is 3 with `malloc_get_all_zones` of a test. A review of
  2026-11-01 found that the `strsep` example of "The cost" broke A7: C `strsep` writes a NUL into
  the string, a level that `char* mut*` marks read-only. The coordinator ratified `strtod` as the
  example (2026-11-01).
  Amended 2026-11-02: the rule of 2026-10-31 refused a pointer type that C gives with a `mut`
  that no fixed parameter of the same type had, unless it said `own` or the extern had no
  parameter that can carry a pointer. It read the types of one declaration, and C does more than
  the types say. Three review rounds each found forms that it took and that wrote an immutable
  local: a callback of a callback, a struct field that C writes, an out-parameter in the variable
  tail, and storage of C that C filled from an earlier argument (`pthread_getspecific`). The user
  directed: "Rework the design at the correct, i.e. vaguest/weakest link and course correct"
  (user, 2026-11-02). Only a trusted module declares an extern now (D9.8), and the `mut` of each
  pointer that C gives is a point of the audit row of the declaration. The rule went. The
  declarations that it changed keep A7, and they stay: `opendir` says `own`, `strtod` and
  `strtof` take `char* mut* end`, and `malloc_get_all_zones` of
  `test/fort/support/heap.ft` takes `zone** mut* addresses`.

### D17.14 What ownership does not track
- owner: `type-system.md` (the `own` qualifier, placement, identity), `memory-model.md` (`move`,
  `del`, transfer, lending, the overwrite check), `core-language.md` (the `move` builtin,
  statements).
- rule: Not tracked at compile time: a view, or a copy made before a `move` or `del`, used after
  the allocation was freed, which reads or writes dead storage (D10.9); an `own` value that is
  never freed, except where D17.20 applies, which is a defined leak (D10.7).
  D17.20 makes two kinds of leak compile errors. The first is a named local of `own` reference
  type or of an owning aggregate type (D17.7) at the end of its scope, or such a parameter or
  temporary at a `return`, that can hold an allocation. The second is a `del` or an `own` cast that
  frees an object whose owners can hold allocations. Each site of the first kind is a compile
  error. A site of the second kind is a compile error too (obligation O-del of D17.11); the
  compiler first reports each such site and accepts the program, and D17.11 says when the report
  becomes the error. D17.21 makes each use of a local owner that a `move`, a `del` or a call can
  have vacated a compile error. A use of each other owner after its `move` or `del` reads the zero
  value, so a load through it is a runtime error (D10.6). The linear check that would make the
  other leaks and the other uses after `move` compile errors is deferred (D15); this design is its
  intended base and adds no syntax it would not need.
- history: Amended 2026-09-29 (T-257): the list held "two `own` copies made through `cast`". A cast
  no longer adds `own` (D3.14), and `cast(move(x), ...)` ends the source binding (D17.5).
  Amended 2026-10-24: D17.20 takes the part that it covers out of this list
  (`spec/ownership-design.md` 6.6; user, 2026-10-24). Before, the list held "an `own` value that
  is never freed" with no exception, and the deferred linear check covered every leak.
  Amended 2026-10-25: a site of the first kind is a compile error (D17.20). Before, the compiler
  reported each site of both kinds and accepted the program.
  Amended 2026-10-31: D17.21 takes the uses of a local owner after its `move` or `del` out of the
  deferred linear check. Before, the deferred check covered each use after `move`.
  Amended 2026-11-06: the first kind covers a local of an owning aggregate type too (D17.20).
  Before, it covered a local of `own` reference type only.
  Amended 2026-11-11: the rule said "Not tracked, exactly as in C", and D10.7 made a use of a view
  after the free undefined. The user ruled on 2026-11-11: "I don't want anything undefined." Such a
  use now reads or writes dead storage (D10.9), a leak that no rule refuses is a defined leak
  (D10.7), and a use of an owner that is no local owner after its `move` or `del` reads the zero
  value (D17.6). D10.7 now names the result of each such use: a load through the owner is a
  runtime error (D10.6), and a `.len`, a `del`, a `move`, a comparison with `null` and a copy stop
  no program. The compiler and the runtime implement these rules in a later change.

### D17.20 Leak
- owner: `memory-model.md` (`move`, `del`, transfer, lending, the overwrite check, the leak rule),
  `type-system.md` (the `own` qualifier, owning aggregates), `core-language.md` (`del`,
  statements), `fir.md` 11 (the pass).
- rule: Leak. The terms are those of `spec/ownership-design.md` 2. An owner is a tracked place of
  D17.11 whose type is an `own` reference (D17.1). A local owner is an owner in the fixed storage of
  a local (`fir.md` 5.5). A memory owner is a local owner of a memory local of D17.11. The analysis
  reads the FIR of one function and no other function, but for the release-only bit of a callee,
  the one exception of D17.11. An owner holds the zero value, or is empty, at a point when the
  analysis proves the emptiness fact of D17.11 for that owner at that point
  (`spec/ownership-design.md` 4.4 and 4.7).
  This entry holds two of the four obligations of D17.11, which the type of a place selects: O-end
  is part 1, and O-del is part 2. D17.11 holds the normative split and the form catalogue. The forms
  of that catalogue must compile under this rule, and the text below that says how the analysis
  proves an obligation describes the implementation.
  Part 1. Take a named local at the end of its scope, or a parameter or a temporary at a `return`.
  The analysis must prove that each local owner in it holds the zero value. Otherwise the exit is a
  compile error, because the allocation can leak: `leak: cannot prove '<place>' is empty at this
  exit`, with the note `del or move '<place>' before this exit`. The error stands at the `dead`
  marker or the `return` of `fir.md` 9.5: the closing brace, the end of a `case` clause, or the
  `return`, `break` or `continue` that leaves the scope. A `case` clause has no closing brace, so
  its scope ends at its last token: the `;` of its last statement, or the closing brace of a block
  that ends the clause. An exit into an abort block has no obligation. An exit that no run reaches
  keeps its obligation where `fir.md` 9.5 places it, because the analysis follows each edge of
  the FIR, also the edge out of `while (true)` that no run takes (`fir.md` 11, Join). So a
  `void` function whose body ends in `while (true)` needs the zero value of each local owner at
  the closing brace of its body. The end of a `noreturn` body is an abort block, so it has no
  obligation. There is one
  error for each location and owner local, so a deferred block that expands at two exits with one
  location gives one error for each owner local there. Checked and release builds give the same
  verdict, and `--check` gives it too (D20.1).
  The proof of the exits of one function has a limit. Its leak work is the sum of the three counts
  of the work of D17.11 and a fourth count: the statements and terminators of the function times its
  owner locals that are no scratch local. A scratch local is a temporary, or the result `_0`, of an
  `own` reference type that is not memory (`fir.md` 11, Scratch). The exit of a scratch temporary
  reads one bit, which the second count of D17.11 bounds. The leak work takes the three counts also
  in a function with no check and no store that needs a proof, whose work of D17.11 is 0. When the
  leak work passes 1048576 (2^20), the analysis proves no exit of the function, with two exceptions.
  First, an exit of a scratch local holds, because D17.8 keeps the lowering from a `return` while a
  temporary holds an allocation. Second, a named local has no obligation at a `return`. FIR text can
  reach a `return` with a named local whose scope no `dead` ended (`fir.md` 11, Exits), but the
  lowering writes the `dead` of each named local of each scope that a `return` leaves (`fir.md`
  9.5), so the obligation of a lowered named local stands at a `dead`. The first error of an owner
  local in such a function has a second note at the same position: `the function exceeds the work
  limit of the leak rule; split it`. The note names no limit of D17.11. The work of D17.11 and its
  verdicts do not change, so the first error of D17.11 in a function past both limits takes the
  note of D17.11. Only `big` of `fail/ownership/060` and `big` of `fail/ownership/090` pass the
  limit of the leak work, on purpose.
  Part 1 applies to a named local, a parameter or a temporary whose type is an `own` reference or
  an owning aggregate type (D17.7). The local owners of a local of an owning aggregate type are the
  owners in its fixed storage: each field and each element at a constant index of a fixed array,
  also through nested structs and fixed arrays, whose type is an `own` reference. There is one
  error for each location and local, and `<place>` names the first local owner of the local that
  the analysis does not prove: `p.a`, `e.one.a`, `v[0]`. The order is that of the declarations of
  the fields and of the indexes of the elements, and the owners below a field or an element come
  before those of the next one.
  The exits of the locals of an owning aggregate type have a limit of their own. Their aggregate
  work is the sum of the leak work and two products: the statements and terminators of the
  function times the steps of the inner owners of part 2 (`fir.md` 11, Inner owners), and the
  statements and terminators times the steps of the owners of each local of an owning aggregate
  type, which are 1 more than the most steps from the type of the local to an owner, for each
  owner. A count stops at 2^32 (4294967296). When the aggregate work passes 1048576 (2^20), the
  analysis proves no exit of a local of an owning aggregate type. The first such error in the
  function has a second note at the same position: `the function exceeds the aggregate work limit;
  split it`. The aggregate work holds the leak work, so past the limit of the leak work the second
  exception above holds for a named local of an owning aggregate type too. The work of D17.11, the
  leak work and their verdicts do not change.
  Part 2. Take `del(p)` where the type of `p` is `T* own`, of each mutability, and `T` holds owners
  in its fixed storage. The analysis must prove each owner of `*p` empty, as a tracked place of
  D17.11 through `p`. Otherwise the `del` is a compile error, because it frees an object whose
  owners can hold allocations: `leak: cannot prove '<place>' is empty before this del`. The error
  stands at the `del` keyword, with the note `move '<place>' into a local and del it first`. A
  `cast` that carries `own` from `T* own` to `U* own`, where `U` is another type, `void` included,
  has the same obligation for each owner of `*p`. Its error is `leak: cannot prove
  '<place>' is empty before this cast` at the `cast`, with the same note. The obligation also
  holds when the analysis proves `p` itself empty right before the `del` or the `cast`, by the fact
  of D17.11 for `p` (refinement R7 of `spec/ownership-design.md` 7): a `del` of the zero value frees
  nothing (D17.9), and a `cast` of it gives the zero value. When `p` is no pointer local that is not
  memory, D17.11 tracks no place through it, so the `del` or the `cast` is an error, unless the
  analysis proves `p` empty. Part 2 takes no span. A span of owners (D17.9) ends through
  `del(s, d)`: part 1 proves at each exit of `d` that each owner of its parameter is empty, and
  `d` is release-only, so it stores no owner through memory and no element holds an allocation
  when the storage goes. The analysis adds no fact for it (refinement R8 of
  `spec/ownership-design.md` 7). A `cast` of a span of owners to another element type is an error
  (D17.9). A `del(s)` of a span of owners with one operand is a compile error (D17.9, obligation
  O-del of D17.11), so part 2 has no obligation of its own for it.
  A leak through a cycle of owners, a leak of an owner that a global holds, and a leak on a path
  that calls `exit` or ends in a runtime error are no errors of this rule. Each is a defined leak:
  the allocation stays until the process ends (D10.7; `spec/ownership-design.md` 5.2, X3).
  `<place>` is source text. For a named local or a parameter, it is the declared name. An owner
  of `*p` is written in source form, from the source text of `p` and its field names (`p->items`,
  `p->a.b`). A temporary is written as the source text of the expression whose value it holds. No
  message about fort source names a FIR local. For FIR text with no source tree, the message names
  the FIR place (`fir.md` 11, Exits).
  What the analysis cannot prove: a value that the owner holds on some paths only, and a memory
  owner after a call. Each is an error. `del` is always a fix for part 1: it frees what the
  function still owns, and it does nothing on a vacated or a null owner (D17.9). For part 2, the
  fix moves each inner owner into a local first.
  So `{ i32 mut* own n = new(i32); }` is an error at the closing brace, and
  `{ i32 mut* own n = new(i32); defer del(n); }` passes. For `struct buf { i32 mut* own data; }`
  and a function `fill` that takes a `buf mut*`, `{ buf mut b = buf{}; fill(&b); }` is an error at
  the closing brace that names `b.data`, because the call can leave an allocation there, and
  `{ buf mut b = buf{}; defer del(b.data); fill(&b); }` passes.
  For `struct pair { i32* own a; i32* own b; }`, `pair mut* own q = new(pair); del(q);` passes,
  because `new` fills `*q` with zero (D10.2).
  For a parameter `q` of type `pair mut* own`, `del(q);` alone is an error, because the entry
  values of `q->a` and `q->b` are unknown, and `del(q->a); del(q->b); del(q);` passes. In
  `if (q == null) { del(q); return; }`, the `del` passes too, because the test makes `q` empty in
  the arm (D17.11 gen rule 6). For a parameter `l` of type `list mut*` whose field `head` is a
  `node mut* own`, the `del` of `while (l->head != null) { ... } del(l->head);` passes when the
  loop ends only at its condition: the edge out of the loop makes `l->head` empty, so the `del`
  frees nothing.
  Part 2 starts as a report. A first change lists each site of part 2 that the analysis cannot
  prove and accepts the program. A later change makes each such site a compile error, and that
  change needs no amendment of this entry (D17.11, the obligations). Part 1 took this path, from a
  report (e0bb6c0a) to an error, as the overwrite check of D17.11 went from a report (5152c9fd) to
  an error (d8a9e096).
- rationale: an obligation that the analysis cannot prove is an error, as in D17.11 ("Unknown is
  an error", the user, 2026-10-22), so the rule keeps no list of known gaps. `del` is shallow
  (D17.7), so a `del` of an object whose owners hold allocations leaks them. The order of the
  rules follows the ruling on Q1 (`spec/ownership-design.md` 12) and the ruling of 2026-11-01: the
  `own` locals and the shallow `del` came first, the owning aggregates followed the migration of
  their exits, and a span of owners ends through `del(s, d)` of D17.9 (R8).
- history: Amended 2026-10-24: the user approved parts 1 and 2 of spec/ownership-design.md 6.3
  (user, 2026-10-24). The coordinator ruled the position and the note of the error of part 2, the
  message of a `cast` and the text of `<place>`. The coordinator also ratified seven additions to
  the text of the design: the terms and the emptiness fact, the limit of R1, the limit of R8 by
  the ruling on Q7, the cases of X3, what the analysis cannot prove, the examples, and the report
  stage. The number is D17.20 and not D17.15, because `notes/ownership-retrospective.md` cites
  D17.13 to D17.19 of the tag `ownership-wave-final` (`spec/ownership-design.md` 6.6).
  Amended 2026-10-25: part 1 is a compile error. Before, the compiler listed each site of part 1
  under the option `--leak-report` and accepted the program (e0bb6c0a). The entry also takes the
  leak work, its limit, the two exceptions past the limit and the note of the limit, which `fir.md`
  11 held alone, and the rule of one error for each location and owner local; the coordinator
  ratified both on 2026-10-25. `spec/ownership-design.md` 4.8 gives another limit, 2^24, and another
  note, for the analysis of each rule of its design. The coordinator ruled in review round 1 that
  the entry states the end of a `case` clause and its position, the obligation of an exit that no
  run reaches, and the FIR place in a message about FIR text with no source tree. Before, the
  entry named only the closing brace, `return`, `break` and `continue`, and it said that no message
  names a FIR local.
  Amended 2026-10-26: the obligation of part 2 holds when the analysis proves `p` empty, and a test
  against `null` can prove it (D17.11 gen rule 6, refinement R7 of `spec/ownership-design.md` 7);
  proposed 2026-10-26, ratified by the user 2026-10-26. Before, `if (q == null) { del(q); }` was a
  site that the analysis could not prove for a parameter `q`, and so were `del(l->head)` after a
  loop on `l->head != null`, and `del(p)` after `move(p)` or after `del(p)`, with no test.
  Amended 2026-11-01: the owning aggregate locals wait for the migration of each of their exits,
  and no longer for refinement R1 of `spec/ownership-design.md` 7. The user ruled "Drop R1,
  migrate all" (user, 2026-11-01) after a probe of R1 proved 1,148 of the 5,616 exits that the
  aggregate report lists and added 0.19 to 0.21 s to `fort --check` of `src/fort/main.ft`
  (`spec/ownership-design.md` 7). Before, the owning aggregate locals waited "until refinement R1".
  Amended 2026-11-06: part 1 covers the locals of an owning aggregate type, and each exit of such
  a local that the analysis cannot prove is a compile error. Before, such a local had no obligation
  of part 1, and the option `--aggregate-report` listed each exit that the analysis could not prove
  and accepted the program (40713b8f). The migration that the user ruled on 2026-11-01 ("Drop R1,
  migrate all") ended each such exit in each tree that CI compiles, on the Linux and the Darwin
  target, but two exits of a fail test, which now hold the error. The option went with the error.
  The entry takes the aggregate work, its limit and its note, which `fir.md` 11 held alone, and the
  text of `<place>` for such a local; the coordinator ratified both on 2026-10-31.
  Amended 2026-11-07: a span of owners ends through `del(s, d)` of D17.9 (the user ruling
  "del(s, drop)", 2026-11-07). Before, a `del` or a `cast` of such a span waited for refinement R8
  with no obligation of part 2, by the ruling on Q7.
  Amended 2026-11-11: the rule said that the analysis "reads the FIR of one function and no other
  function", that the leak of a `del(s)` of a span of owners with one operand "is outside the
  guarantee of this rule", that a leak through a cycle of owners and a leak on a path that calls
  `exit` or ends in a runtime error "are outside the guarantee of this rule too", and that the
  change that makes part 2 an error "amends this entry". The user ruled on 2026-11-11: "I don't want
  anything undefined." The entry now names its two obligations of D17.11, the release-only bit is
  the one fact of another function, a `del(s)` of a span of owners with one operand is a compile
  error, and each other leak of the list is a defined leak (D10.7). The compiler implements the
  release-only exception and the two errors in later changes.

### D17.21 Use after move or del
- owner: `memory-model.md` (`move`, `del`, transfer, lending, the overwrite check, the leak rule,
  the use rule), `core-language.md` (`move`, `del`, statements), `fir.md` 11 (the pass).
- rule: Use after `move` or `del`. This entry holds obligation O-use of the four obligations of
  D17.11, which the type of a place selects; D17.11 holds the normative split and the form
  catalogue. The terms owner, local owner and memory owner are those of D17.20, and the analysis
  reads the FIR of one function and no other function. It does not read the release-only bit of
  D17.11 either, so operation 2 below holds at each call. Places,
  tracked places, keys, separate places, fixed storage and the Borrows are those of D17.11. A
  place contains `p` when `p` is a tracked place below it (D17.11). A fixed array of owners has an
  owner at each constant index in its bounds. A `move` or a `del` of a place vacates it: it
  leaves the zero value there (D17.6, D17.9).
  An owner that is no local owner has no obligation of this rule: a global, a place through a
  pointer such as `p->next`, and an element of a span such as `kids[i]`. A use of it after a
  `move` or a `del` reads the zero value that the operation left (D17.6, D17.9), in both build
  modes. So a load or a store through it is the runtime error `null dereference`, an index of it
  is the index error, because the length of the zero span and of the zero string is 0, and a `del`
  of it has no effect (D10.6).
  A place can overlap a local owner `p` when one of these is true:
  - It is a place in the fixed storage of the local of `p`, and it is not separate from `p`
    (D17.11). So `p` itself, a place that contains `p` and a part of `p`, such as `p.ptr`, can
    overlap `p`. For an owner `b[k]` of a fixed array `b`, `b[j]` can overlap it, also for a key
    `j` other than `k` and for an index that is no key.
  - It has a dereference or an index into a span or a `string`, and it can be a place in the
    fixed storage of the local of `p` (D17.11, Borrows). Then `p` is a memory owner. The type of
    the place does not change this (D10.7). Past the limit of the charges of the Borrows, such a
    place can be a place of each memory local, as for the kill rules of D17.11.
  A local owner `p` can be vacated at a point when a path of the FIR reaches the point through
  one of these operations, and no event that ends the state follows the operation on that path:
  1. a `move` or a `del` of a place that can overlap `p`, also the implicit `move` of `return x`
     (D17.5, D17.7);
  2. a call, when `p` is a memory owner. Kill rule 5 of D17.11 kills each fact of a memory owner
     at a call whose callee is not release-only. At a call that names a release-only callee, it
     keeps the facts that D17.11 lists ("The one fact of another function"). This rule reads no
     bit: it takes `p` as vacated after each call, also when the callee is release-only. `new` and
     `del` are no calls, and `regrow` is no call (D12.2).
  Two events end the state:
  - a store whose destination is `p` or contains `p`, when no store into the local that is the
    key of an index of that destination follows the store on the path;
  - the edge where a test against `null` finds a value that is not `null`, because a vacated owner
    holds the zero value. The test compares `p` with `null`, or `p.ptr` when `p` is a span or a
    `string` (D10.5), in the forms of gen rule 6 of D17.11: the branch of an `if`, of a loop
    condition or of `?:`, with the operands in either order, also under `!`. A test that is the
    left operand of `&&` or of `||` ends the state in the right operand when the right operand
    runs only where the test finds a value that is not `null`, as in `p != null && e` and
    `p == null || e`. The value of a whole `&&` or `||` ends nothing. The event holds from the
    read of the test, so an operation of the list above between that read and the branch vacates
    `p` again. It ends the state when no store into the local that is the key of an index of `p`
    follows the read on the path.
  Inside one statement, the reads come in the order of `fir.md` 7: the operands in evaluation
  order, each index local before its place, and the pointers that the destination of a store
  loads after the right side. A `move` operand vacates its place right after its read, so a later
  read in the same statement can see the zero value: `take(move(p), *p)` reads `p` after its
  `move`, and that read is a use. A `del` vacates its operand after the reads of its access path.
  A call vacates after the reads of its callee and of its arguments, and before the store of its
  result. A store ends the state after the reads of its right side and of its destination. A
  terminator reads its operands. `check(overwrite: p)` reads the pointers that the address of `p`
  loads, and its test of `p` is no read of this rule (`fir.md` 7).
  A use of a local owner `p` is a read of one of these places:
  - a tracked place in fixed storage that is `p`, that contains `p`, or that is a part of `p`,
    such as `p.ptr`. So a read of `b[k]` is a use of the owner `b[k]` and of no other element;
  - a place in fixed storage that is no tracked place, because an index of it is no key, when it
    can overlap `p`. So a read of `b[i]` for an index `i` that is no key is a use of each owner
    of `b`;
  - a place with a dereference or an index into a span or a `string`, when it can overlap `p`.
  The reads of an operation are the read of the value of each operand and the reads of each
  access path: `p->f` and `p[i]` read `p`, and `**q` reads `*q`. An access path reads in this way
  also when the operation stores into the place, takes its address, or moves or deletes it. So a
  load through `p` (`*p`, `p->f`,
  `p[i]`), a span expression of `p`, and a copy of `p`, of `p.ptr` or of a place that contains
  `p` are uses, and so is a read of an element of a fixed array of owners whose index is no key.
  A copy is each read of the value of a place: as an operand, an argument, an
  initializer or a lend (D17.4).
  Three reads of a place in fixed storage are no uses, by the ruling on Q5
  (`spec/ownership-design.md` 12). D17.6 and D17.9 define the zero value that each of them sees:
  - the read of the operand of a `move` or a `del`. The reads of its access path stay uses, so
    `del(p->f)` uses `p`;
  - a read of the `.len` of a span or a `string`;
  - a comparison of a pointer, or of the `.ptr` of a span or a `string`, with `null`.
  A store into a place reads no value of it, so a store into `p` is no use. A read of a place
  with a dereference or an index into a span or a `string` is a use of each memory owner that the
  place can overlap, with two exceptions: the read of the operand of a `move` or a `del`, and a
  comparison with `null`. A read of a `.len` there is a use, because the analysis reads no type
  through a pointer.
  The analysis must prove at each use of a local owner `p` that `p` cannot be vacated there.
  Otherwise the use is a compile error, because the read can see the zero value that a `move` or
  a `del` left, and a load through that value dereferences `null` (D10.5, D17.9):
  `use after move or del: '<place>' can be vacated here`. A note names one operation of the list
  above from which a path reaches the use with no event that ends the state:
  `'<op>' is moved here` at a `move` or at the `return` of an implicit `move`,
  `'<op>' is deleted here` at a `del`, and `'<place>' can change in this call` at a call. When
  more than one operation does this, the note names the first in the order of the source
  positions. The error stands at the source expression whose read is the use. A use in an abort
  block keeps its obligation. There is one error for each location and each local whose owner
  the use reads, so a deferred statement that expands at two exits with one location gives one
  error for each such local there. Checked and release builds give the same verdict, and `--check`
  gives it too (D20.1).
  `<place>` is source text, as in D17.20. When the use reads a place of an `own` reference type in
  the fixed storage of the local of the owner, `<place>` is the source text of that place (`p`,
  `s.b`, `b[k]`, `b[i]`). Otherwise it is the first owner of that local that can be vacated there,
  in the order of its fields and indexes, written as the declared name with the field names and
  the constant indexes in source form (`s.b` for a copy of `s`, `x` for `**px`). A temporary is
  written as the source text of the expression whose value it holds. No message about fort source
  names a FIR local. For FIR text with no source tree, the message names the FIR place.
  `<op>` is the place that the `move` or the `del` vacates, which can differ from `<place>`: the
  source text of the operand of the `move` or the `del`, or of the `x` of `return x`. So
  `del(b[1]); i32 v = *b[0];` gives the error `'b[0]' can be vacated here` and the note
  `'b[1]' is deleted here`. When the source holds no `move`, `del` or `return` at the operation,
  `<op>` is `<place>`. For FIR text with no source tree, `<op>` is the declared name of a named
  local or a parameter when the operand is that whole local, and otherwise the FIR place of the
  operand. A call vacates the owner that the use reads, so its note names `<place>`.
  The proof of one function has a limit of work, as D17.11 and D17.20 give theirs. Its charge
  counts the walks of the blocks in its fixpoint. A walk of a block charges the statements, the
  terminator and the acts of the block times the values of the state, and a walk of a block that
  ends in a test against `null` charges twice. An act is one step of this rule in a block: a read
  that can read an owner, a `move` or a `del` that can vacate one, a call when a memory local holds
  an owner, which counts twice (its exposures and its vacating), a store into a place whose base is
  a local, which can store into a key, and the read of a test against `null`. A store counts once
  more when its place is a tracked place in fixed storage of a local whose type holds an owner,
  and once more when a memory local holds an owner (its borrows). The values are the owners that
  the reads of the function name, each with one value more for each local key of its place. The
  analysis charges the first pass over the blocks before it makes the state. When the charge
  passes 16777216 (2^24), the analysis proves no use of the function. Then each error names the
  first owner that its use reads, no note names an operation, and the first error of the function
  has the note `the function exceeds the work limit of D17.21; split it`. A function with no
  `move`, no `del` and no call that can vacate an owner takes no fixpoint and no charge.
  The rule takes the assumptions of D17.11, those of its Borrows included (D10.7, D17.1). A use
  of `p` that cannot be vacated is no error of this rule, also when `p` holds a `null` that a
  store wrote or the entry value of a parameter: a load through `null` is the runtime error
  `null dereference` (D10.5, D10.6). A view or a copy of the value of `p` that a lend made before
  the `move` or the `del` designates the allocation and not the storage of `p`, so a read through
  it is no use of `p`. A
  use of it after the free reads or writes dead storage (D10.9, D17.14). A read of a vacated owner
  of this function that a callee makes through a pointer is no error of this rule. In the callee
  the owner is no local owner, so the read sees the zero value, as the paragraph on such an owner
  above gives (`spec/ownership-design.md` 5.2, X2).
  What the analysis cannot prove: a use after a `move` or a `del` on some paths only, a use of a
  memory owner after a call, and a use after a `move` or a `del` of a place that can overlap the
  owner and does not contain it, such as another element of one fixed array or a place through a
  pointer. Each is an error. The fix moves the access into a function that takes a pointer, where
  the owner is no local owner of that function (X2).
  So `i32 mut* own p = new(i32); del(p); *p = 1;` is an error, with the note
  `'p' is deleted here` at the `del`. For `i32 mut* own mut p`, `del(p); p = new(i32); *p = 1;`
  passes, because the store into `p` follows the `del`. After `if (c) { del(p); }`,
  `if (p != null) { *p = 1; }` passes, because the edge into the arm finds `p` not `null`. For a
  function `take` with the parameters `i32 mut* own a` and `i32 v`, `take(move(p), *p);` is an
  error, because the read of `p` in `*p` comes after the `move`.
  For `u8 mut@ own buf = new(u8, 4)`, `u8 mut@ own c = move(buf); u64 n = buf.len;` and then
  `if (buf.ptr == null) { del(buf); }` pass: a read of `.len`, a test against `null` and a `del`
  are no uses. `u8 x = buf[0];` after the `move` is an error.
  For `struct pair { i32* own a; i32* own b; }` and `pair mut s = {}`,
  `s.a = new(i32); s.b = new(i32); del(s.a); i32 v = *s.b;` passes, because `s.a` and `s.b` are
  separate. After it, `pair t = move(s); i32 w = *s.b;` is an error, because the `move` of `s`
  vacates `s.b`.
  For `i32 mut* own[2] mut b = {}` and `u64 mut k = 0`, the code
  `del(b[k]); k = 1; del(b[k]); b[k] = new(i32); k = 0; i32 v = *b[k];` is an error with the
  `<place>` `b[k]`: the store into `k` follows the store into `b[k]`, so that store ends no state.
  For the same `b` and `u64 mut k = 1`, `del(b[k]); b[k] = new(i32); *b[k] = 9;` passes: the
  store into `b[k]` ends the state of `b[k]`, and the read of `b[k]` uses no other element.
  For a local `i32 mut* own mut x = new(i32)` and `i32 mut* own mut* px = &x`, `x` is a memory
  owner, and `px` borrows the frame of `x` (D17.11, Borrows). `del(*px); *x = 1;` is an error
  `'x' can be vacated here`, with the note `'*px' is deleted here` at the `del`.
  `del(x); i32 v = **px;` is an error, because the read of `*px` can overlap `x`.
  `del(x); del(*px);` passes, because the operand of a `del` is no use, also through a pointer.
  For a parameter `r` of type `i32 mut* own mut*`, `del(*r); *x = 1;` passes, because `r` borrows
  no origin. `f(); *x = 1;` is an error for each call `f()`, with the note
  `'x' can change in this call`.
  In a function that returns `i32 mut* own`, `i32 mut* own p = new(i32); defer *p = 0; return p;`
  is an error, because `return p` moves `p` before the deferred code runs (D7.8, D17.5).
  The rule started as a report (02968a64) that listed each use that the analysis cannot prove and
  accepted the program. The uses of the corpora then moved into functions that take pointers, and
  each such use became a compile error, as part 1 of the leak rule of D17.20 went from a report
  (e0bb6c0a) to an error (f9d56037), and the overwrite check of D17.11 from a report (5152c9fd) to
  an error (d8a9e096). D15 and D17.14 take the part that this rule covers
  (`spec/ownership-design.md` 6.6).
- rationale: a `move` or a `del` leaves the zero value (D17.6, D17.9), so a later load through a
  vacated owner dereferences `null` (D10.5), and an index into a vacated span fails its bounds
  check (D10.6). An obligation that the analysis cannot prove is an error, as in D17.11 ("Unknown
  is an error", the user, 2026-10-22), so the rule keeps no list of known gaps. The exempt reads
  see the zero value that D17.6 and D17.9 define, so they need no proof (the ruling on Q5). A
  vacated owner holds the zero value, so a test that finds another value proves that no `move` and
  no `del` emptied it since its last store. The analysis of this rule reads no other function, so
  operation 2 stays at each call, also where kill rule 5 of D17.11 keeps a fact at a call of a
  release-only callee (premise 1 of `spec/ownership-design.md`). By the ruling on Q1, the rule
  follows a sound refinement R6, which D17.11 (Borrows) holds.
- history: Added 2026-10-27 from rule (b) of `spec/ownership-design.md` 6.2, with the reads of the
  ruling on Q5 (section 12), the borrows of refinement R6 (D17.11, Borrows) and assumption A8
  (D10.7). Proposed 2026-10-27; approved by the user 2026-10-27. The user ruled two points on
  2026-10-27. Through a pointer, the operand of a `move` or a `del` and a comparison with `null` are
  no uses ("Exempt move/del and null test"). The edge where a test finds a value that is not `null`
  ends the state ("Yes, the non-null edge clears it"). The coordinator ratified on 2026-10-27 the
  other choices that the design leaves open: the position of the error, the note, `<place>`, one
  error for each location and local, a use in an abort block, the limit of work, and no amendment of
  D15 and D17.14 before the error. Review round 1 added the order inside a statement and the keys of
  an event that ends the state. The coordinator ruled in review round 2 that a read of a tracked
  place in fixed storage is a use of that place and of the owners below it only, and that the
  non-null edge takes each form of gen rule 6 and the test of `p.ptr`. The number follows D17.20
  (`spec/ownership-design.md` 6.6).
  Amended 2026-10-30: the report. The option `--move-report` lists each use that the analysis
  does not prove, and no verdict of a build or of `--check` changes. The entry takes the charge,
  the value and the note of the limit of work. Before, it said only that the change that adds the
  report gives them. `spec/ownership-design.md` 6.2 gives the uses that the report lists.
  Amended 2026-10-31: each use that the analysis does not prove is a compile error, after the
  migration of the uses that the user ruled ("Migrate only", 2026-10-31; `spec/ownership-design.md`
  6.2), and the option `--move-report` goes. The note of a `move` or a `del` names `<op>`, the place
  that the operation vacates. Before, the compiler listed each use under `--move-report` and
  accepted the program, and each note named `<place>`, so `del(t.e[1]); *t.e[0]` gave the note
  `'t.e[0]' is deleted here`. The change amends D15 and D17.14 too.
  Amended 2026-11-11: the rule said that a use of an owner that is no local owner after a `move` or
  a `del` "is outside the guarantee of this rule", that "a load through `null` stays undefined",
  that a use of a view after the free "stays undefined", and that a read of a vacated owner that a
  callee makes through a pointer "is outside the guarantee of this rule". The rationale said that
  "The analysis reads no other function, so kill rule 5 stays at each call". The user ruled on
  2026-11-11: "I don't want anything undefined." Each of the four cases now has a defined result:
  the zero value, with the result that D10.7 names for each use of it, or dead storage (D10.9). A
  load through the zero value is a runtime error (D10.6). Kill rule 5 of D17.11 takes
  the release-only exception. Operation 2 of this rule said: "Kill rule 5 of D17.11 kills each fact
  of a memory owner at a call, and this rule takes `p` as vacated after the call. `new` and `del`
  are no calls." Operation 2 keeps its rule: a call vacates each memory owner. Its text now names
  the exception of kill rule 5, and it names `regrow` as no call (D12.2). The compiler implements
  the checks of `null` in a later change.

### D17.22 Static ownership proof
- owner: `memory-model.md` (2.6), `ownership-proof.md`, `toolchain.md` (build modes).
- rule: A build with static ownership enforcement proves the ownership operations of its checked
  fort closure. The proof applies in debug and release builds. A missing proof is a compile error.
  The proof uses fort bodies or checked summaries bound to precompiled fort libraries (D9.11).
  It adds no lifetime annotation, contract syntax, `unsafe` block, or runtime identity data.

  Each live allocation has exactly one owner. A move changes that owner and preserves the
  allocation identity. A release ends the identity. Owning edges cannot form a cycle.
  Before a reference write, prove one target slot on each reaching alternative. Before an owner
  overwrite, prove that the target is empty after right-side effects. A non-reference write must
  be disjoint from reference slots of its fort target. Before a shallow release, prove that the
  allocation has no owned children. Normal storage end requires empty owning slots.

  A borrow retains its source across copies, aggregate operations, casts, stores, and calls.
  Each use and outward transfer of a borrow requires a live source. A write that replaces a
  borrowed slot does not read its old contents. A borrow cannot leave a frame if it designates
  storage that ends with that frame. Apply deferred effects before checking normal return.

  Normal executable exit requires that no fort allocation obligation remains. This includes
  owning globals and owners in suspended fort frames. A library can retain owners between calls
  and supplies explicit cleanup. A proved abort does not require cleanup. An unknown outcome does
  not remove a possible normal continuation.

  An admitted `extern` declaration is the foreign trust boundary (D9.8, D17.13). Check fort
  arguments and declared ownership transfers. Proof requires no body for a foreign function.
  The foreign premise covers hidden effects and validity of foreign results. A cast cannot
  introduce foreign trust. Analyze available fort callback bodies as fort code.

  This is the target for static enforcement. Until default enforcement lands, unselected builds
  retain the rules of D17.11, D17.14, D17.20 and D17.21. D10.9 defines the runtime behavior of dead
  storage. That behavior supplies no static proof for a use after release or storage end.
- rationale: A unique target and an acyclic owner graph give stores and cleanup local proof rules.
  Inferred caller requirements avoid annotations. A checker can reject an operation when it lacks
  the facts that the rules require.
- history: The user approved the fresh ownership plan and its unique reference write rule.

## D18 Float printing in the runtime

Names the entry points that produce D11.7's float text and settles what D11.7 leaves to the runtime.

### D18.1 The two float entry points
- owner: `toolchain.md` (5.1 entry points).
- rule: The runtime exports exactly two float entry points, `std.rt.print_f32(i32 fd, f32 v)` and
  `std.rt.print_f64(i32 fd, f64 v)`. The print family (D12.2) calls one of them per float
  argument and passes the value in the argument's own type: an `f32` is never widened to `f64`
  first, because the digits printed depend on the type (D11.7). They stand in `std.rt` with every
  other entry point, so D9.10 settles their membership like every other declaration of that
  module: every closure holds them, whether or not a float stands in it. `std.rt` exports beside
  the two printers the two buffer formatters `append_f32(strbuf.str_buf mut* b, f32 v)` and
  `append_f64(strbuf.str_buf mut* b, f64 v)`, which give the same bytes to a `str_buf` rather than
  to a descriptor. Those two are library functions and not entry points: the compiler emits no
  call that names them, so the entry-point list of `toolchain.md` 5.1 stays the two printers
  (D18.4). One formatter serves both forms, so the two cannot disagree over a value, and that is
  why they stand in `std.rt` and not in `std.strbuf`; `std.rt` imports `std.strbuf` for them, so
  every closure holds `std.strbuf` and `std.mem` as well. What that costs a program that prints no
  float is measured: 8,549 bytes of `.text` and 105,914 bytes of emitted IR on 2026-09-14, against
  0 for the split this decision described before T-132. `notes/compiler.md` 7 holds the
  measurement and the command for each number.
- history: Amended 2026-09-11 (T-088): the two were C entry points named `fort_rt_print_f32` and
  `fort_rt_print_f64`, back when the runtime was C (D13.1 as amended). Amended 2026-09-13 (T-107):
  the module held the two printers alone, so a program could put a float on a descriptor and
  nowhere else, and the JSON writer of `src/lsp/json.ft` had no `write_f64`; `stdlib.md` 2.12
  specifies the two `append` functions and `std.rt_float` imports `std.strbuf` for them. Amended
  2026-09-14 (T-096): the rule as it stood gave the C bootstrap's refusal of floats as the reason
  for the split and put no end on it, which left the end of the split a hope; T-096 added the one
  condition that ends it, named the `fort_stage2` input that makes the condition checkable, and
  added the sentence that keeps the freeze of `bootstrap0/src` out of that condition. T-096
  measured the fold instead of making it, because the user kept the C bootstrap as the compiler
  that builds the compiler on that date; the measurement and its commands are in
  `notes/compiler.md` 7. The same amendment corrected the membership sentence, which until then
  read "loads `std.rt_float` as a root of every closure exactly as D9.10 loads `std.rt`": T-041
  had narrowed the loading rule to a closure that holds a float, and the narrowing reached
  `src/fort/modules.ft` and `notes/compiler.md` and never this field. T-096's first commit left
  the old sentence standing beside its own and so made one field state two loading rules; the
  review of 2026-09-14 found it, since `agents/check_decisions.py` compares two revisions and
  cannot see a field that contradicts itself. Amended 2026-09-14 (T-131): **the condition named
  above arrived on this date.** The `fort_stage2` target takes the last pin of `tools/bootstrap.ref`
  as its input and not the binary built from `bootstrap0/src`, so a fort compiler builds the fort
  compiler and `std/rt.ft` may hold a float. The fold of the two modules is T-132's and did not
  land with the condition. So between T-131 and T-132 the split stands although the condition
  that ends it holds; this note records that window rather than hiding it, and T-131's log
  carries it as a deviation. The sentences above that describe what the C bootstrap forces on
  `std/rt.ft` are the state before T-131 and hold no longer: the C bootstrap reads pin 0's
  library and never HEAD's (`notes/compiler.md` 8, invariant 5).
  Amended 2026-09-14 (T-132): **the window closed on the same date.** `std.rt_float` declares
  nothing and its four functions are declarations of `std.rt`, so the two entry points are
  `std.rt.print_f32` and `std.rt.print_f64` and the compiler names one module and not two. The
  paragraphs this rule carried until now stated the split, the reason for it, the on-demand
  loading rule that D9.10 does not have, and the one condition that ends it; all four are spent
  and the rule above replaces them with the fold and its measured cost. The fold moved no pin:
  fort has had floats since T-040, every pin implements them, and the split existed only because
  the C bootstrap compiled the whole import closure. The fold did move a **pin**, for the other
  reason `notes/compiler.md` 8 invariant 3 now states: pin 0's loader reads
  `<std-dir>/rt_float.ft` into any closure holding a float, and `std/rt.ft` holds floats after
  the fold, so pin 0 demanded a file HEAD means to delete. `bootstrap-1` is the commit of the
  fold, whose compiler asks for no such file, and `std/rt_float.ft` goes in the commit after it.

### D18.2 Shortest round-trip digits
- owner: `toolchain.md` (5.1 entry points).
- rule: Shortest round-trip. The digits are the shortest decimal that reads back as the value in
  that type and, among the strings of that length that read back as it, the one nearest the value,
  ties going to the even last digit. That text is what this decision fixes; how the runtime arrives
  at it is an implementation matter, described in `toolchain.md` 5.1. The layout around the digits
  is the runtime's own work, so the bytes are D11.7's and not a C library's `%g`.

### D18.3 The layout of float text
- owner: `toolchain.md` (5.1 entry points).
- rule: Layout. D11.7's choice of form is decided on the decimal exponent `e` of the leading digit:
  exponent form when `e < -4` or `e >= 17`, fixed form otherwise, so `1e-4` prints `0.0001` and
  `1e16` prints `10000000000000000.0`. `-0.0` prints `-0.0`, its sign taken from the sign bit
  (D6.12: `-0.0 == 0.0`, so no comparison can). A NaN prints `nan` whatever its sign bit and
  payload, since D11.7 lists `inf`, `-inf` and `nan` and no `-nan`.

### D18.4 No other float entry point
- owner: `toolchain.md` (5.1 entry points).
- rule: No other float entry point. The conversions of D3.14 (float to integer, saturating with NaN
  to zero, and integer to float) are emitted in the module the compiler generates (D19.1), not
  called for, so the list in `toolchain.md` 5.1 stays complete (D11.6).

## D19 Target: LLVM IR

Decided 2026-09-10, before any code-generation ticket had started; the earlier target, x86-64 GNU
assembly, survives only in the history of this file and of `toolchain.md`.

### D19.1 One textual LLVM IR module
- owner: `toolchain.md` (6, the IR contract).
- rule: The compiler emits one textual LLVM IR module (`.ll`, LLVM 18 syntax, opaque pointers) for
  the whole program (D9.10), built by string appending, and hands it to clang (D14.3). The
  translator of D19.8 writes each function: it scans a FIR function once to classify its locals and
  then appends in one forward pass over it. The compiler never links libLLVM or calls its C or C++
  API: the bootstrap stays a dependency-free C11 program and the self-hosted compiler needs no
  foreign bindings. The module carries `target triple = "x86_64-unknown-linux-gnu"` for Linux or the
  selected `arm64-apple-macosxM.m.p` for Mac. It carries no datalayout, module flags, comments or
  `source_filename`. Clang derives the target layout from the selected triple. Every emitted module
  must pass `opt -passes=verify`; the language-test harness checks that (`run_tests.py --verify-ir`)
  and the emitter suites verify each module they emit. The goldens of
  `bootstrap0/test/gen_module_test.c` are the reference for the form of a module until the contract
  below says otherwise.
  A library build (D9.11) emits one such module for each unit, and the module holds that unit.
- history: Amended 2026-09-15 (T-140): Mac IR uses the selected Apple triple without a datalayout.
  Amended 2026-09-25 (the user): the hand-written samples under `test/ir/` and the pipeline test
  that ran them were retired; until then they were the reference for the form of a module.
  Amended 2026-09-28 (T-209): the module was built "in one forward pass" over the checked tree
  alone. D19.8 adds FIR, and the translator appends from it.
  Amended 2026-09-30 (T-255): the rule said that the direct path of the emitter appends in one
  forward pass over the checked tree. T-255 deleted the direct path, and the translator writes
  every function. The same day `toolchain.md` 6 item 1 dropped "in one forward pass", item 10
  dropped the sentence that the tree walk never has to know its predecessors and named the
  blocks by FIR block number, and section 8 replaced the direct path with the pipeline of FIR.
  Amended 2026-10-22: every build emitted one module for the whole program. D9.11 adds library
  builds, which emit one module for each unit.

### D19.2 Type mapping
- owner: `toolchain.md` (6, the IR contract).
- rule: Type mapping. `i8 i16 i32 i64` and `u8 u16 u32 u64` are the LLVM types `i8 i16 i32 i64`:
  signedness lives in the instruction (`sdiv` against `udiv`, `sext` against `zext`, `icmp slt`
  against `icmp ult`) and never in the type (D3.1). `char` is `i8` compared and extended as unsigned
  (D3.2). `bool` is `i1` as a value and `i8` in memory (D3.3), so a `bool` field or global has the
  layout and the two values of C's `_Bool`: every load of a `bool` place is a `load i8` and a
  `trunc`, every store a `zext` and a `store i8`. `f32` and `f64` are `float` and `double`. Every
  pointer, `void*` and function pointer is the opaque `ptr` (D3.11, D3.10); the pointee type is the
  compiler's business and appears only on the instructions that need it, so a function pointer is a
  `ptr` and a call through one an ordinary `call` whose function type is written out, `call i32
  (i32, i32) %t0(...)`, as item 8's variadic form is: an opaque `ptr` carries no signature, so the
  spelled type is the only description of the callee at that site. `T[N]` is `[N x T]` (D3.4); a
  span and `string` are the one type `%fort.span = type { ptr, i64 }` (D3.5, D3.7); a struct is
  `%struct.<dotted name>` with its fields in declaration order and never `packed`, because LLVM lays
  that type out exactly as C does (D3.8); an enum is `i32` (D3.9); `void` is `void` and only a
  result type. Float to integer uses the saturating intrinsics of D3.14 and every other conversion
  the obvious cast instruction.
- history: Amended 2026-09-10: the IR type was `%fort.slice` while spans were called slices (D3.5).

### D19.3 Aggregates live in memory
- owner: `toolchain.md` (6, the IR contract).
- rule: Aggregates live in memory. Only scalars are SSA values: a struct, fixed array, span or
  `string` always occupies a place (an `alloca`, a global, or memory reached through a `ptr`) and is
  never loaded or stored as one value, so the emitter never writes `insertvalue` or `extractvalue`
  on a fort aggregate (its only `extractvalue` takes apart the `{iN, i1}` that an overflow intrinsic
  returns, D19.6). Copying an aggregate is `llvm.memmove`, which reads the whole source before it
  changes the destination (D6.3): two places of a program can overlap in part (D3.14), and
  `llvm.memcpy` has no defined result for such an overlap. A copy is `llvm.memcpy` only where the
  compiler proves that the source and the destination are equal or do not overlap, as for a copy
  into or out of a slot that the compiler made and that no pointer of the program reaches. Zeroing
  an aggregate is `llvm.memset` and reaching
  a field or element is `getelementptr`. This is D9.9's model spelled in IR. The lowering of D19.8
  keeps the same model: a FIR local of aggregate type is a place, and an operand of aggregate type
  names a place.
- history: Amended 2026-09-10: spans were called slices (D3.5). Amended 2026-09-28 (T-209): the
  walk wrote LLVM text directly; D19.8 makes it write FIR. Amended 2026-09-30 (T-255): the rule
  said that this model keeps code generation "one tree walk with a destination place per
  expression (D19.1)", and that the lowering is that walk. T-255 deleted the direct path, which
  was the tree walk.
  Amended 2026-11-11: the rule said "Copying an aggregate is `llvm.memcpy`", for each copy. The
  user ruled on 2026-11-11: "I don't want anything undefined." A copy between two places that can
  overlap in part is now `llvm.memmove` (D6.3). The compiler implements this rule in a later change.

### D19.4 Entry-block allocas and SSA discipline
- owner: `toolchain.md` (6, the IR contract).
- rule: Entry-block allocas and SSA discipline. A local that no `&` names is an `alloca` in the
  entry block, before any other instruction and in declaration order, because LLVM's promotion
  passes look only there. A local here is a named local, a parameter copy or a compiler temporary.
  No `alloca` is variable-length (array lengths are constants, D3.4, and `new` is the heap, D10.2).
  A local that an `&` names is in frame storage (D10.1), and it is no `alloca`. An `&` names a
  local when an `&e`, or a span expression of `e` when `e` is a fixed array, has a place `e` that
  is the local or a part of it (D10.7, D10.9). The zero bytes of D10.1 hold for both kinds of
  storage. The emitter builds no `phi` and carries no value
  across a merge point: a temporary is used only in the block that defines it or in a block that
  block dominates, and `&&`, `||` and `?:` short-circuit through a stack slot (D6.3) that the
  optimizer promotes. Control flow is explicit blocks: `br` for `if`, `while`, `for`, `break` and
  `continue`; an LLVM `switch` with one case per label and a default block for a fort `switch`
  (D7.7); a fresh block for the statements D14.2 allows after a terminating one. Together with D19.3
  this is what keeps the module verifier-clean without any analysis in the emitter.
- history: Amended 2026-11-11: the rule said "Every local, parameter copy and compiler temporary is
  an `alloca` in the entry block", which contradicted the frame storage of D10.1 and D10.9. The user
  ruled on 2026-11-11: "I don't want anything undefined." The compiler implements this rule in a
  later change.

### D19.5 The emitted text is a function of the program and target
- owner: `toolchain.md` (6, the IR contract).
- rule: The emitted text is a function of the program, selected target and invocation inputs
  other than the `-o` output path.
  Two `-S` runs use identical arguments except the `-o` output path.
  That path does not enter the emitted IR text.
  A self-hosted compiler reaches a fixpoint when stage2 and stage3 emit byte-identical modules
  for the same sources and selected target in both build modes: checked and `--release` (D11.1).
  No option removes a check (D10.6), so each stage binary holds the checks.
  The toolchain must make two comparisons in each of the two modes. It must compare with `cmp` the
  `-S` output that two distinct stages emit for one input, with `diff` as the debugging output, and
  it must compare two stage binaries byte for byte.
  On Mac, both links use one output pathname.
  The toolchain copies the first binary before relinking.
  Equal binaries are one program, so by the first
  sentence of this rule they emit one module for one input and selected target.
  The toolchain must not add a third
  `-S` run over stage3 to compare that text. That inference assumes the determinism this rule
  states, so the binary comparison tests a consequence of this rule and not the rule itself. The
  module comparison of two distinct stages narrows the gap, and no comparison this rule requires
  holds two runs of one compiler against each other. Hence: every value, parameter and block is
  named, so LLVM never numbers anything implicitly; per function and reset at each definition,
  instruction results are `%t<N>` in emission order, blocks are `%L<N>` by FIR block number with
  FIR block 0 always literally `entry` and the failure blocks numbered after the last FIR block in
  the order of the blocks that make them (`fir.md` 12.4), locals are `%<ident>.<slot>` by the
  local's index in the function, parameters arrive as `%<ident>.in`, an aggregate result pointer is
  `%ret.sret` and compiler-made places are `%tmp<K>` from a third per-function counter. A name that
  embeds a fort identifier always contains a dot and a name the compiler invents never does, which
  is what makes collisions impossible: an identifier cannot contain a dot (D2.3), so a local named
  `tmp` is `%tmp.0` and never `%tmp0`, and `%ret.sret` cannot be a local named `ret`, whose names
  are `%ret.<slot>` and `%ret.in`. Module-level counters (`@.str.<N>`, `@.file.<N>`) are assigned on
  first use and never deduplicated by content; enum tables are keyed by the mangled name. Order is
  by construction and never by iteration over a hash table: modules in dependency order,
  declarations in source order, runtime declarations in the fixed order of `toolchain.md` 5.1,
  intrinsics in a fixed table order, `extern` declarations in first-use order, attribute groups at
  fixed indices with unused indices simply absent.
  Apart from the selected target, nothing in the text depends on the environment:
  no timestamps, no compiler version, no comments, no `!llvm.ident`, and no path other than the ones
  D11.4 prints, which `@.file.<N>` holds exactly as the compiler opened them, so comparing two
  stages means using the same working directory and arguments except `-o`.
  Source roots, build mode and selected target still match; the IR is not path-free.
  An integer constant is printed in decimal without padding and with the
  signedness of its fort type (`store i8 -1` for an `i8`, `store i8 255` for a `u8`, and `i64` MIN
  as `-9223372036854775808`); a float constant is printed as the LLVM hex literal of its `double`
  bit pattern, an `f32` constant converted to `double` first, so no decimal rounding can differ
  between two stages.
- history: Amended 2026-09-10 with how the naming half is checked: `opt -passes=verify` cannot
  enforce it, because an instruction after a terminator makes the verifier *create* an implicit
  number rather than reject the module. `opt-18` exits 0 on a block whose `unreachable` is followed
  by a `br`, splits it and prints the remainder as `0: ; No predecessors!` -- an implicitly numbered
  block, which is the one thing this decision forbids. The verifier is a floor; the emitter's own
  tests assert block structure. Amended 2026-09-12 (T-039) with which comparison performs it.
  `tools/fixpoint.sh` does not run stage3 with `-S`: it compares the stage2 and stage3 **binaries**
  with `cmp`, and equal bytes are one program, which emits one module for one input. The module
  comparison it does run is stage1's against stage2's, which this decision does not ask for and
  which is stronger, since it holds the two compilers against each other rather than one compiler
  against itself. It runs in both build modes, as this decision requires, and `diff` is still the
  debugging output. A ticket that reads the sentence above must not add a third `-S` run to perform
  it literally. Amended 2026-09-13 (T-109) to state the two comparisons this decision requires.
  Until then the rule read "and the bootstrap script compares them with `cmp` over `-S` output,
  with `diff` as the debugging output", where "them" is stage2 and stage3, so the note above
  corrected the rule instead of the rule stating it. Two sentences of that note describe the log as
  it stood on 2026-09-12. This decision does ask for the module comparison of two distinct stages
  from this date, and "the sentence above" there means the sentence this note quotes. The rule
  names no script and no test: it states the requirement, and `notes/testing.md` 5 records how
  `tools/fixpoint.sh` and the ctest `bootstrap` meet it, so a rename of either amends no decision.
  The rule also carries the condition of the inference in the note above: equal binaries prove
  equal modules only under the determinism the rule itself requires, so that comparison tests a
  consequence of the rule. Nothing in the repository compares two runs of one compiler on one
  input. The module comparison of stage1 against stage2 on each run, and `tools/diff_ir.sh` over
  the 516 `.ft` files of the repository that compile (the ctest `diff-ir`, measured 2026-09-13),
  would both fail with high probability on a hash-seeded emitter; that is probability and not
  proof. The gap is T-039's inference and this amendment leaves it where it was.
  Amended 2026-09-14 (T-131): the pair the toolchain compares changed and this rule did not. The
  bootstrap became a chain of pinned commits of this repository (`notes/compiler.md` 8): the C
  compiler builds pin 0, each pin builds the next, and the last pin builds HEAD. The last pin and
  HEAD are different programs, so the module the last pin emits for `src/fort` differs from
  HEAD's on any commit that touches the emitter, and the comparison of stage1's module against
  stage2's would then report a difference that is not a defect. Both members of the pair must
  embody HEAD's sources. `tools/fixpoint.sh` therefore compares the module **stage2 and stage3**
  emit, where stage2 is HEAD's sources through the last pin and stage3 is HEAD's sources through
  stage2, and it compares the **stage3 and stage4** binaries with `cmp`. That is two distinct
  stages over one input, two stage binaries, two `-S` runs and no third, so the requirement above
  is met word for word. T-131 weakened nothing. The module comparison the script ran before was
  wider than the requirement above, because it held two compilers against each other; the
  comparison from this date is the one the two sentences above describe.
  Amended 2026-09-15 (T-140): the selected target now determines the IR header.
  Mac binary comparisons use an identical linker output path for both stages.
  Apple code signatures can differ when only the output path differs.
  The toolchain snapshots the first binary before it links the second at that path.
  Amended 2026-09-15 (T-140): two `-S` runs may use different `-o` paths without changing IR.
  Amended 2026-09-17 (T-160): the project removed C-to-fort comparisons. The fixed-point CTest
  entry is now `fixpoint`.
  Amended 2026-09-29 (T-261): the rule read "in both build modes" and "two comparisons in each
  build mode". The fixpoint is now checked in four modes, checked and `--release`, each with and
  without `--no-bounds-check`. The user ruled on 2026-09-29.
  `--no-bounds-check` removes the index and span checks from the stage binaries, so a stage3
  built with it is a different program that must reproduce itself too.
  Amended 2026-09-30 (T-255): blocks were `%L<N>` "in creation order", the order in which the
  direct path created them. T-255 deleted the direct path, and the translator names each block by
  its FIR block number.
  Amended 2026-11-11: the rule gave "four modes: checked and `--release` (D11.1), each with and
  without `--no-bounds-check` (D10.6)". The user ruled on 2026-11-11: "I don't want anything
  undefined." The compiler loses the option (D10.6), so the fixpoint has the two build modes, and
  each stage binary holds the checks. The fixpoint script implements this rule in a later change.

### D19.6 Checks and failure blocks
- owner: `toolchain.md` (6, the IR contract).
- rule: Checks and failure blocks. Every runtime check (D10.6, D11.1, D11.3) computes one
  `i1` that is true on failure and branches with the failure block as the first label; `assert` is
  the exception, since its operand is already the success condition (D12.2), and so is the `default`
  D7.7 gives an enum `switch`, which the switch's own default edge reaches. Failure blocks are
  emitted after every normal block of the function, in ascending label order; each holds exactly one
  call to the `toolchain.md` 5.1 entry point, with the offending values, the file constant and the
  line and column of D11.4's position rule, followed by `unreachable`. The failure entry points
  carry `cold noreturn nounwind` on their definitions, in the group `#8` of `toolchain.md` 6 item
  14: `noreturn` is truthful, since every one of them is `fn noreturn` in `std.rt` (D8.5, D13.1) and
  aborts, and `cold` lays the block out of line, which is what the out-of-line failure stubs used to
  do. No option removes a check (D10.6).
  A test that the runtime makes inside one of its entries is no check of this rule and has no
  failure block. `alloc` makes the tests of the size and of `out of memory`. The entry that releases
  makes the test of `invalid release` (D10.9). The entry of `regrow` makes its five tests (D12.2).
- history: Amended 2026-09-11 (T-020): the `switch` default was added, with `std.rt.fail_enum` in
  `toolchain.md` 5.1, which was then the C `fort_rt_fail_enum`. Amended 2026-09-11 (T-088): the
  attributes stood on a `declare` of a C entry point and `noreturn` was truthful because the C
  function was `_Noreturn`; the runtime is fort (D13.1 as amended) and the module defines it, so
  they stand on the definition the compiler emits from its `noreturn` fort signature.
  Amended 2026-10-22: the user made the overwrite check of D17.11 static, so it is no runtime
  check and has no failure block.
  Amended 2026-11-11: the rule said "`--no-bounds-check` removes exactly the index and span branches
  (D10.6)". The user ruled on 2026-11-11: "I don't want anything undefined." The compiler loses the
  option (D10.6). The check of `null` (D10.6) is a runtime check of this rule, with a failure block.
  The rule did not say where the runtime makes its own tests. It now says that `alloc`, the entry
  that releases and the entry of `regrow` make their tests inside the runtime (D10.9, D12.2). The
  compiler and the runtime implement this rule in a later change.

### D19.7 The trap after a noreturn body
- owner: `toolchain.md` (6, the IR contract).
- rule: The trap D8.5 requires after the body of a `noreturn` function and after every call to one
  is `call void @llvm.trap()` followed by `unreachable`.
  Linux x86-64 lowers `llvm.trap` to `ud2` and raises SIGILL.
  Mac arm64 lowers it to `brk` and raises SIGTRAP. Neither target writes a message.
  `unreachable` alone is not a trap; LLVM can let control fall through it.
  The compiler therefore emits the call and not only the terminator (D11.4).
- history: Amended 2026-09-15 (T-140): the trap signal now follows the selected target.

### D19.8 FIR, the representation between the checker and the IR text
- owner: `fir.md`.
- rule: The compiler lowers each checked function body to FIR, verifies it, runs its passes over it,
  and translates it to the LLVM IR text of `toolchain.md` 6 (`fir.md`). FIR follows the shape of
  Rust's MIR: a control-flow graph of basic blocks for each function, whose statements read and
  write places (a local or a global with projections for a field, an element or a dereference),
  whose operands say whether they `copy` or `move`, and whose runtime checks are `check`
  terminators. FIR holds fort types and is not in SSA form. The deferred statements are expanded on
  each path that runs them, and every statement carries its source location. The lowering makes
  every decision that depends on fort meaning and emits every runtime check. The build-mode pass
  removes the checks the selected mode drops and rewrites the operations it changes, and the flow
  analyses run before it, so an analysis gives one answer in every mode. Before the build-mode
  pass, the emptiness pass proves each overwrite check in every mode (D17.11, `fir.md` 11). The
  translator maps each FIR construct to LLVM text, chooses the LLVM instruction from the fort
  types, and makes the choices that depend on the target; it does not read the build mode. A
  feature of the language that is not in the core of FIR lowers into it, so the translator and the
  analyses do not change for it; a feature that needs a new projection or constant extends the
  core once. A function that the
  lowering does not support, or that needs a `std.rt` entry that the closure lacks for a check
  that the selected mode keeps, is a compile error (`fir.md` 9.8).
- rationale: two passes derived one fact from the tree four times, and each time nothing compared
  the two answers: the parameter types of a runtime entry (T-072), lvalue-ness (T-193), whether a
  body can fall off its end, and the expansion of deferred statements. One lowering derives each
  fact once, and the translator and every flow analysis read the result. A fixed core with places
  and explicit moves is also where the features D15 defers need the least change: the user
  chose it over a model of the LLVM output on 2026-09-28, because the latter read like LLVM and
  gave only checks of the emitter's own text.
- history: Amended 2026-09-30 (T-255): the rule said that until the migration of `fir.md` 16
  ends, the direct path of the emitter writes each function that the lowering does not support.
  T-255 deleted the direct path. The same day the rule gained the compile error for a function
  that needs a `std.rt` entry that the closure lacks for a check that the selected mode keeps;
  until then the direct path wrote such a function and called the missing entry.
  Amended 2026-10-22: the user made the overwrite check static, so the emptiness pass now runs
  before the build-mode pass in every mode (D17.11).

## D20 Editor support

Decided 2026-09-10. An editor underlines the construct a diagnostic is about and jumps to the name a
declaration introduces, so both are recorded from the parser on. The check mode is the compiler's
whole editor interface: it never grows a server. The identifier index is D20.3, decided once the
checker could resolve a name; D20.5 fixes what the self-hosted compiler's modules must be for a
language server to use them, while the server itself lands after the bootstrap fixpoint.

### D20.1 The check mode
- owner: `toolchain.md` (1, 4).
- rule: `fort --check entry.ft` lexes, parses, resolves the import closure, and checks each module.
  It also lowers each fort body to FIR, verifies it and runs the emptiness pass of D17.11 on it,
  so it reports each overwrite error that a build reports.
  It then stops: no LLVM IR, no `--cc`, no temporary directory, so `-o`, `-S`,
  `-c`, `-l`, `--cc` and `-Xcc` are unused as they already are under `-S`. `--target` selects the
  three configuration values of D21.1. An unsupported target is a usage error. Exit 0 when nothing
  was reported, 1 when anything was, 2 for a usage, toolchain or internal error (D14.1). The entry
  module need not define `main`: under `--check` it is a module under inspection and not a program,
  so D8.6 is not applied. Every other rule holds, the diagnostics of D14.2 included.
- history: Amended 2026-09-16 (T-156): `--target` now selects the D21.1 configuration values under
  `--check`. The earlier rule named `--target` as unused in this mode.
  Amended 2026-10-22: the user made the overwrite check static, so check mode now lowers each
  body to FIR for the emptiness pass of D17.11.

### D20.2 The JSON document
- owner: `toolchain.md` (1, 4).
- rule: `fort --check --json entry.ft` writes one JSON document to stdout and no text diagnostic;
  `fort: error:` lines stay on stderr, so a client tells a crash (exit 2, stdout empty) from a
  verdict (exit 0 or 1, one document). The document is built whole and written with one `fwrite`, so
  stdout is a complete document or empty and never a truncated one. `--json` without `--check` is a
  usage error: a build spawns `--cc`, which inherits stdout, so no build can promise that; `-S`,
  which spawns nothing, could be given the document by a later amendment. The document is
  `{"version": 1, "files": [...], "diagnostics": [...], "symbols": [...]}`, one line, `"version"` 1
  for this form. `"files"` lists every file the compiler read, in that order, as the `<file>` of
  D14.2, so a client can clear the stale diagnostics of a file that no longer has any. A diagnostic
  is `{"file", "line", "col", "end_line", "end_col", "severity", "message", "notes": [{"file",
  "line", "col", "end_line", "end_col", "message"}]}`, the notes of D14.2 nested under the error
  they follow. `"severity"` is `"error"` on every diagnostic the compiler reports as one, there
  being no warnings in v1, and `"note"` on a note that follows no error and so has none to nest
  under; a nested note carries no severity of its own, its place saying what it is. Positions are
  the 1-based byte columns of D14.2 and D20.4 with the end exclusive, and converting them to UTF-16
  is the client's job. `"symbols"` is the identifier index of D20.3, which is empty unless `--index`
  was given.

### D20.3 The identifier index
- owner: `toolchain.md` (1, 4).
- rule: `fort --index entry.ft` fills `"symbols"` with the identifier index. `--index` implies
  `--check` and `--json`, so the index is always a member of the document of D20.2 and is the empty
  array without it. The index holds one record per identifier occurrence the checker resolved, in
  every module of the closure that was checked: `{"file", "line", "col", "end_line", "end_col",
  "name", "kind", "type", "is_decl", "decl": {"file", "line", "col", "end_line", "end_col"} |
  null}`. The record's own range is the range of that one name token and never the construct's first
  token (D20.4), so an editor underlines the name the reader pointed at and nothing else. `"kind"`
  is the kind of what the name denotes, spelled as a diagnostic spells it: `module`, `fn`, `extern
  fn`, `struct`, `enum`, `enum member`, `field`, `constant`, `global`, `local`, `parameter` or
  `builtin` (D7.9, D7.10, D3.9, D12.2). `"type"` is the declaration's type as a declaration spells
  it (D5.2, D5.3). It is the empty string for a name that denotes no value type -- a module, a
  struct name, an enum name, a builtin -- and `null` when the declaration failed to check, whose
  type is the poison of D14.2 and says nothing a reader wants; a client renders `null` as unknown
  and the empty string as nothing at all, so the two cases stay apart. `"is_decl"` is true on the
  occurrence that declares the name here and false on every use of it. The `as` alias of an import
  is a declaration by that rule: it introduces the name in the importing module (D9.3), so its
  occurrence is `true` while its `"decl"` still points at the declaration it binds, since going to
  the definition of an alias must land on the thing and not on the import line; an import without an
  alias introduces the name the declaration already has, so its occurrence is a use like any other.
  `"decl"` is the range of the declaring name token, which for a record with `"is_decl"` is its own
  range except on an alias; it is `null` for a builtin, which no source declares, and the empty
  range at 1:1 of the module's own file for a module, which is declared by a file and has no name
  token (D9.1, and D14.2's position for what has none): going to the definition of a module
  qualifier then opens that file at the top, where `null` would be indistinguishable from a
  builtin's nothing to jump to. The consequence is that an `as` alias is the only kind `module`
  record whose `"is_decl"` is true: a module declared by a file has no name token for a rename to
  anchor on, and an import without an alias is a use like any other. Records are ordered by file, an
  imported module before its importers (D9.10), and within a file by the start of the occurrence. A
  name the checker did not resolve carries no record, so a file with errors still indexes everything
  that resolved; neither does a construct that has no name token of its own, nor a segment of an
  import path before its last, which names a search directory and not a module (D9.2, D9.3), nor the
  pseudo-fields `.len` and `.ptr`, which are a property of the type rather than a declaration of any
  module (D3.4, D3.5, D3.7). An occurrence and its declaration each carry the type and the
  declaration range in full: the document is read once and thrown away, so a client never resolves a
  reference into a second table.
- history: Amended 2026-09-10: the consequence read "no record has `"is_decl"` true for kind
  `module`", contradicting the alias rule three sentences above it and the index the compiler
  already emits, where `import m as alias;` gives `alias` an `"is_decl"` of true.

### D20.4 Ranges
- owner: `toolchain.md` (1, 4).
- rule: Ranges. A position is a range: from the first byte of its first token to one past the last
  byte of its last token, the start inclusive and the end exclusive, both 1-based byte columns with
  a tab counting as one column (D14.2). No token spans lines (D2.9), so the range of a single token
  ends on the line it starts on. Every syntax-tree node carries the range from its own anchor token,
  which is its first token except on the nodes named after an operator, where it is that operator
  (`toolchain.md` 4), to the end of the last token of the construct; the runtime-error position of
  `toolchain.md` 4 is the start of that range and is unchanged. A node whose start cannot move over
  the opening delimiter of the construct does not stretch over the closing one either: a
  parenthesized expression is the inner expression's own node, anchored at its own first token or at
  its operator, so it covers neither parenthesis rather than covering the `)` alone and reading as a
  range that begins inside the text it is about. Every node that a name declares or mentions also
  carries the range of that name token, and a node without a name carries the empty range for it. A
  node with no token of its own, such as the implicit block of a case body (D7.6), begins as the
  empty range where the construct it stands for begins. Extending a range moves its end to the later
  of the two ends and never moves its start, so extending it again with a token it already covers
  changes nothing and a node anchored at its operator never ends up with an end before its start. An
  error without a position in the file is the empty range at 1:1 (D14.2). The header line of the
  text form of D14.2 prints the start only. The underline under it shows the range.
- history: Amended 2026-09-27 (T-191): the text form printed the start only and showed nothing of
  the range, so the ranges changed no diagnostic text.

### D20.5 The self-hosted compiler is re-entrant
- owner: `toolchain.md` (1, 4).
- rule: The self-hosted compiler is re-entrant. A language server analyses one document many times
  in one process, so `src/fort` is written for that from its first module rather than retrofitted:
  no module-level mutable state outlives one analysis -- the diagnostic sink, every counter and
  every cache is a field of a session value passed down, never a global; every allocation an
  analysis makes comes from that session's pool and dies with it, so a thousand re-analyses of one
  document do not grow the heap; no library module ends the process, an impossible input being a
  `panic` at the API boundary that broke its precondition (D13.3) rather than an exit in a leaf; and
  every read of a source file goes through one function, so a server can hand it a buffer it holds
  in memory instead of a path. The C bootstrap satisfies none of these and is not required to: it is
  a batch process that exits when it is done, and the freeze of T-046 (`toolchain.md` 7.3,
  `notes/compiler.md` 8) leaves it that way. What a `panic` buys over an exit is a documented
  boundary and a stated precondition, not in-process recovery -- `std.rt.panic` aborts like any
  other failure (D11.4), and a server that must survive a
  malformed document runs the analysis where it can observe that abort. The protocol, the wire
  format and the server's own structure are not decided here and land after the bootstrap fixpoint,
  which the ctest `fixpoint` and `tools/fixpoint.sh` perform (T-039); this decision fixes only what
  the compiler's modules must be for such a server to be possible at all.
- history: Amended 2026-09-12 (T-105): two citations. The first said the protocol and the server
  "land after the bootstrap fixpoint (D19.5)". D19.5 requires the emitted text to be a function of
  the program and states the condition of the fixpoint, and it decides no milestone. Its rule
  still says the bootstrap script compares the two stages with `cmp` over `-S` output; T-039's
  history note records that `tools/fixpoint.sh` compares the stage2 and stage3 **binaries** instead,
  and that a ticket must not add a third `-S` run to perform the rule sentence literally. The
  citation was accurate on 2026-09-11, when D19.5 was the only statement of that comparison. It
  outlived its subject on 2026-09-12, when T-039 put the comparison that performs the fixpoint in
  `tools/fixpoint.sh` and the ctest `bootstrap`; it became wrong rather than being wrong from the
  start. The sentence names the ctest `bootstrap` and `tools/fixpoint.sh` now. The second citation
  said "D14.6's freeze (T-046)". D14.6 is the test-to-source ratio and holds no freeze; that
  citation was wrong when this decision was written on 2026-09-11, since D14.6 said the same thing
  then. The freeze of the C bootstrap is `toolchain.md` 7.3 and `notes/compiler.md` 8, which the
  sentence names now. Amended 2026-09-13 (T-109): D19.5's rule states both comparisons itself from
  that date, so the sentence above about what its rule "still says" describes the log as it stood
  on 2026-09-12.
  Amended 2026-09-17 (T-160): the fixed-point CTest entry is now `fixpoint`.

## D21 Compile-time selection

### D21.1 Configuration values
- owner: `core-language.md` (Expressions), `toolchain.md` (1), `grammar.md` (Expressions).
- rule: `$cfg(name)` is a constant expression of type `string`. The `name` uses the identifier
  syntax but is not a name lookup. One configuration map applies to the complete module closure.
  The expression returns the configured bytes. It reports a compile error when the key is absent.
  An empty configured value is present and returns the empty string.

  `--cfg key=value[,key=value]*` adds user pairs. The option is repeatable. A value ends at a comma,
  can contain `=`, and can be empty. An empty list entry, an assignment without `=`, an invalid key,
  or a duplicate key is a usage error. The compiler rejects a duplicate even when both values are
  equal.

  The selected target always supplies `target_os`, `target_arch`, and `target_abi`. Users cannot
  override these keys. `x86_64-linux-gnu` supplies `linux`, `x86_64`, and the empty string.
  `arm64-apple-macosxM.m.p` supplies `macos`, `aarch64`, and the empty string. `--target` selects
  these values during a build and during `--check`. `--tokens` and `--ast` parse `$cfg` without
  evaluating it.

### D21.2 Compile-time conditions
- owner: `core-language.md` (Compile-time selection), `grammar.md` (Declarations, Statements),
  `type-system.md` (Selection constant expressions), `toolchain.md` (1, 2, 4, 9.1).
- rule: `$if (condition) { ... } else $if (condition) { ... } else { ... }` selects declarations
  at module level and statements inside a function. Each branch holds constructs of its context.
  An `else $if` chain selects its first true branch. A chain with no true condition and no `else`
  selects nothing. One chain can contain at most 256 conditions. The compiler reports the 257th
  `$if` as a compile error.

  A condition must have type `bool` and must be a selection constant expression. Selection
  constant expressions use the ordinary expression grammar and the precedence of D6.1. The first
  version accepts literals, `$cfg`, fixed-array `.len`, and unconditional immutable declarations
  from the same module. Such a declaration must have an unqualified primitive type or plain
  `string`. It can depend only on the same inputs and on other such declarations. Operators
  combine these values under the ordinary constant rules. The selector rejects pointer,
  reference, array, and enum values. Imported declarations, declarations inside a `$if`, and
  run-time values are not available to a condition. The selector resolves only declarations that
  a condition reaches. It resolves them lazily and does not use source order. A reached cycle
  reports once, at the reference that closes the cycle. `&&`, `||`, and `?:` do not evaluate an
  operand that the result does not select.

  `sizeof` is not a selection constant expression. The rule is syntactic. Before the selector
  evaluates a chain, it reads each condition of that chain. A condition that contains `sizeof`
  reports `'sizeof' is not available in a $if condition` at its first `sizeof` in source order.
  This includes a `sizeof` in an operand that `&&`, `||`, or `?:` does not select, and a
  `sizeof` in the condition of an `else $if` after the selected branch. The selector reports the
  same text at the first `sizeof` of a reached declaration's initializer. It also reports it at
  the first `sizeof` of an array length that a fixed-array `.len` evaluates. A nested `$if` in an
  inactive branch reports nothing.

  The lexer and parser read all branches. They report lexical and syntax errors in any branch.
  The compiler selects branches before module closure construction and ordinary name collection.
  Later passes inspect only selected branches. The selector does not evaluate a nested `$if` in
  an inactive branch. An inactive branch adds no name, semantic diagnostic, index item, data,
  function, or instruction. `--ast` prints all branches.

  A declaration branch contains declarations or nested declaration `$if` forms. A statement
  branch contains statements or nested statement `$if` forms. `$if` is not a field, enum member,
  parameter, type, or expression form.
- history: Amended 2026-10-08: The first version also accepted `sizeof(T)` in a condition. The
  selector runs before the checker, so it kept a second copy of the checker's type and size rules
  to compute `sizeof`. Each difference between the two copies was a defect: an array that is too
  large behind a pointer, an array of a struct, and a `void` part of a function type. Now the
  checker alone sizes a type. The target keys of D21.1, as `$cfg(target_arch)`, give the facts
  about the target.

### D21.3 Conditional imports
- owner: `module-system.md` (Import forms and resolution), `grammar.md` (Module structure),
  `toolchain.md` (2, 4, 9.1).
- rule: A module-level `$if` chain is an import selector when at least one recursive branch leaf
  is an `import`. Each other leaf must be an `import`, a nested import selector, or empty. A chain
  with no import leaf is a declaration selector under D21.2. This includes an all-empty chain. A
  chain with an import leaf and a declaration leaf reports one syntax diagnostic at its opening
  `$if`. A module-level statement remains a syntax error.

  An import selector occurs before each declaration and declaration selector. Parsed forms set
  this order. An inactive import selector after a declaration is still an import-after-declaration
  error. Each condition follows D21.2. A reached ordinary name is unavailable because the compiler
  has not collected declarations. `$cfg` remains available. Short-circuit evaluation does not
  resolve an unselected name or evaluate an unselected trap.

  The compiler selects the branch before it resolves an import path. An inactive import causes no
  file probe, source read, module identity, binding, duplicate-binding, or cycle operation. A
  selected import has the ordinary D9.3 semantics. It alone contributes its module and binding to
  the closure, later passes, generated LLVM IR, and identifier index. The AST retains both
  branches. Lexical and syntax diagnostics still report from both branches. The D21.2 limit of 256
  conditions applies without change.

## Ready-to-implement checklist

- [x] Every TBD in the original notes has a decision above.
- [ ] `grammar.md` covers every construct named here.
- [ ] Each specification document cites the decisions it implements and contains no "TBD",
      "pending" or "not finalized".
- [ ] Every operator, keyword and builtin appears in at least one seed test under `test/lang/`.
- [ ] Runtime behavior of every check is stated for both build modes.
- [ ] ABI, layout and mangling are stated.
- [ ] Standard library signatures are fixed.
- [ ] CLI, diagnostics and test conventions are fixed.
- [ ] Ownership (D17) is reflected wherever a document mentions `new`, `del`, heap memory or a
      function that allocates, and every `own` rule has a run test and a fail test.
