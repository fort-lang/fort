# fort toolchain

This document specifies the `fort` compiler's command line, build pipeline, build modes,
diagnostics, runtime, code generation contract and test conventions for v1. It implements D14
together with D9.10, D9.11, D10, D11, D12, D18 and the run-time side of D17. Where it disagrees with
`decisions.md` or `grammar.md`, those files win (D1.2).

**Static analysis contract (D19.8).** Solve summaries before final ownership, null and
bounds checks. The analysis uses no lifetime annotations, report-only flags or heuristic
work limits. D10.6 keeps unproved null and bounds checks. Bootstrap-0 stays frozen.
D10.9 remains active during migration and regression testing. Retirement needs a separate
change. No new runtime entry or public option is necessary.
The compiler writes `llvm.memmove` for aggregate copies (D6.3, D19.3) and zeroes locals, globals,
emptied places, and `regrow` elements (D10.1, D12.2).

Sections: 1 Command line; 2 Build pipeline; 3 Build modes; 4 Diagnostics; 5 The runtime;
6 Code generation contract; 7 Testing; 8 Compiler architecture sketch; 9 Not in v1.

## 1. Command line

```sh
fort [options] entry.ft
```

Exactly one entry file is given; the first argument that does not start with `-` is the entry
file (D14.1). Options and the entry file may appear in any order. A `--lib` build takes no entry
file: `fort [options] --lib <name> <root>`.

| Option              | Meaning                                                    | Default    |
|---------------------|------------------------------------------------------------|------------|
| `-o <file>`         | output path                                                | see below  |
| `-S`                | stop after emitting the LLVM IR module (D19.1)             | off        |
| `-c`                | stop after compiling it to an object file                  | off        |
| `-I <dir>`          | add a search root after the entry directory; repeatable    | none       |
| `--std-dir <dir>`   | standard library directory                                 | see below  |
| `--release`         | release mode (section 3, D11.1)                            | checked    |
| `-l<lib>`           | passed to the linker as given; repeatable, in order        | none       |
| `--cc <path>`       | the clang that compiles and links the IR (D14.3)           | see below  |
| `--target <triple>` | select the IR target; pass it to `--cc` (D14.1)              | see below  |
| `--cfg <list>`      | add compile-time `key=value` pairs; repeatable (D21.1)      | none       |
| `-Xcc <arg>`        | passed to `--cc` verbatim, after the arguments below       | none       |
| `--check`           | run the front end only and stop (D20.1)                    | off        |
| `--json`            | write the check document to stdout (D20.2), needs `--check`| off        |
| `--index`           | fill the document's identifier index (D20.3)               | off        |
| `--tokens`          | write the entry file's tokens to stdout and stop (D14.1)   | off        |
| `--ast`             | write the entry file's tree to stdout and stop (D14.1)     | off        |
| `--fir`             | write the program's FIR to stdout and stop (D14.1)         | off        |
| `--fir-after=<pass>` | write the FIR after `<pass>` and stop (D14.1)              | none       |
| `--fir-test`        | run the passes of a FIR test and write the FIR (D14.1)     | off        |
| `--fir-verify-report` | write the first FIR violation of each function; stop (D14.1) | off   |
| `--fir-stats`       | after the build, write `lowered N of M` (D14.1)            | off        |
| `--fir-run`         | run the program's FIR with the interpreter (D14.1)         | off        |
| `--fir-events`      | with `--fir-run`, report the ownership events (D14.1)      | off        |
| `--`                | the arguments after it go to the program of `--fir-run`    | none       |
| `--lib <name> <root>` | build the library `<name>` from `<root>` (D9.11)           | off        |
| `--use <name>=<path>` | use the library artifact `<path>`; repeatable (D9.11)      | none       |
| `--emit-interface`  | write the interface file of `--lib` and stop (D9.11)       | off        |
| `--emit-summaries`  | write the summary file of `--lib` and stop (D9.11)         | off        |
| `--cache-dir <dir>` | the cache directory of a library build (D9.11)             | see below  |
| `--cache-stats`     | write the cache outcome of a library build (D9.11)         | off        |
| `--ar <path>`       | the archiver of a `--lib` build (D9.11)                    | `ar`       |
| `--help`            | print the usage line and exit 0                            |            |
| `--version`         | print the compiler version and exit 0                      |            |

- `-o`, `-I`, `--std-dir`, `--cc`, `--target`, `--cfg`, `-Xcc`, `--use`, `--cache-dir` and
  `--ar` take the following argument, and `--lib` takes the two following arguments;
  `-l<lib>` is one argument. `-I` roots are searched in command-line order (D9.2) and `-Xcc`
  arguments are passed in command-line order. The last `-o`, `--std-dir`, `--cc`, `--target`,
  `--cache-dir` and `--ar` win.
- `--cc` must name a clang, since nothing else reads LLVM IR (D14.1, D19.1).
  The compiler defaults to `clang` on both targets (D14.3).
- The default target is the compiler binary's built target (D14.1).
  Linux x86-64 stores `x86_64-linux-gnu`. Mac arm64 stores the fixed `arm64-apple-macosx11.0.0`.
  The value is `std.os.TARGET` of the standard root that the compiler is built with
  (`std/linux/os.ft` or `std/darwin/os.ft`). The build passes no `--target` to a compiler that
  it builds.
  An IR mode may select either target form with `--target`.
  An unsupported form exits 2 before the compiler creates output.
- The selected target supplies the three configuration values of D21.1. `--target` therefore
  remains active under `--check` and `--fir`. `--tokens` and `--ast` do not evaluate
  configuration values.
- The default output is `a.out`; with `-c` it is `<entry>.o` and with `-S` `<entry>.ll` (D14.1),
  where `<entry>` is the entry file's base name without `.ft`, placed in the current directory as
  `cc` does.
- `-o -` names stdout. With `-S` the compiler writes the IR module to stdout. With `-c` the
  object goes to stdout. The compile line gets `-o -` in a whole-program build and in a `--lib`
  build, and clang writes the object to stdout. A build with `--use` writes the object to stdout
  itself (section 2.1, step 6). Neither mode makes a file named `-`; `-o ./-` names that file.
  A link writes an executable and a `--lib` build writes an artifact directory, so `-o -`
  without `-S` or `-c` is the usage error `-o - requires -S or -c` in both. `--emit-interface`
  and `--emit-summaries` always write to stdout and take no `-o`. `--check`, `--tokens`,
  `--ast`, `--fir`, `--fir-after`, `--fir-verify-report`, `--fir-test` and `--fir-run` do not use
  `-o`, so `-o -` changes nothing there.
- The default standard library directory is `$FORT_STD_DIR` when set, else `std` beside
  the running `fort` binary. Linux reads its binary path from `/proc/self/exe`.
  Mac reads it from `_NSGetExecutablePath`, then uses `realpath` when it succeeds.
  If `realpath` fails, Mac uses the path `_NSGetExecutablePath` returned.
- `-S` and `-c` together stop at the IR. With `-S`, `-l`, `--cc` and `-Xcc` are unused.
  `--target` remains active and selects the IR triple, ABI and target standard root.
  A target other than the built target requires an explicit `--std-dir` option with `-S` in a
  whole-program build; a library build reads no `--std-dir` (section 2.1). The used library
  `std` supplies the standard modules of a library build, and the root of `--lib std` supplies
  them when it builds `std` itself.
  This rule also applies when `-c` appears with `-S`.
  The caller must select sources that match that target. The compiler checks option presence.
  It does not inspect the sources for C ABI agreement.
- `-c` and linking accept only the built target. A different target exits 2 before output.
- `--check` runs steps 1 to 3 of section 2 and stops there: no IR, no `--cc`, no temporary, and
  the entry module need not define `main`, since it is a module under inspection and not a
  program (D20.1, D8.6). With it, `-o`, `-S`, `-c`, `-l`, `--cc` and `-Xcc` are unused.
  `--target` and `--cfg` supply configuration values. `--json` replaces the text diagnostics with
  the document of section 4.1 on stdout. It is a usage error without `--check`, since a build spawns
  a `--cc` that inherits
  stdout and could not promise a complete document or nothing (D20.2). `--index` fills the
  document's `"symbols"` array with the identifier index of section 9.1 and implies `--check` and
  `--json`, so `fort --index main.ft` is the whole of what an editor runs (D20.3).
- `--tokens` runs the lexer over the entry file and stops there: it resolves no import, parses
  nothing and needs no standard library, so it is the one thing a compiler with a lexer and no
  parser can do (D14.1). It writes one line per token to stdout, ending with the `end of file`
  token, and is a usage error together with `--check`, `--json` or `--index`, which all need a
  front end; every other option is unused. A lexical error is reported on stderr in the form of
  section 4 and lexing resumes at the next line (D14.2), so the dump covers the whole file either
  way and the status is then 1. A line is

  ```sh
  <line>:<col>-<end_line>:<end_col> <value> "<spelling>" <kind>
  ```

  where the range is the token's (D20.4), 1-based with a tab counting as one column and its end
  exclusive; `<value>` is the magnitude of an integer literal (D2.5) or the byte of a char literal
  (D2.7) and 0 for every other kind; `<spelling>` is the token's source bytes, and for a string
  literal its decoded bytes (D2.9), with `"`, `\`, a newline, a tab, a carriage return and every
  byte outside printable ASCII written as `\"`, `\\`, `\n`, `\t`, `\r` and `\xHH` with
  uppercase hex digits, so that one token is one line; and `<kind>` is the token kind as a
  diagnostic names it -- the word for a keyword, the glyph for an operator, and one of
  `identifier`, `integer literal`, `float literal`, `char literal`, `string literal`, `$cfg`,
  `$if` and `end of file` -- which stands last because it is the only field that may hold a space.
  So
  `fort --tokens` on a file holding `x = 0x10;` writes

  ```sh
  1:1-1:2 0 "x" identifier
  1:3-1:4 0 "=" =
  1:5-1:9 16 "0x10" integer literal
  1:9-1:10 0 ";" ;
  2:1-2:1 0 "" end of file
  ```

  Compiler unit tests hold this format.
- `--ast` runs the lexer and the parser over the entry file and stops there: it resolves no
  import, checks nothing and needs no standard library, so it is what a compiler with a parser
  and no checker can do (D14.1). It writes the entry file's syntax tree to stdout as one
  S-expression followed by one newline, and is a usage error together with `--tokens`, which
  writes a dump of its own, or with `--check`, `--json` or `--index`, which all need a front end;
  every other option is unused, as under `--tokens`. A lexical error is reported and lexing
  resumes at the next line, and a syntax error is reported and the parser skips to the next
  boundary (D14.2), so a tree covering the whole file is written either way and the status is
  then 1. The form is `(kind field... child...)`, `nil` for an absent fixed child, so that the
  position of every child is visible. A kind is one of

  ```sh
  module import path item fn extern-fn param struct field-decl enum member var compile-if
  type prim string void noreturn name fn-type ptr span array
  block assign incdec call-stmt if while do for range-for switch case defer return
  break continue init designator
  int float char str bool null cfg ident unary binary ternary call index span field arrow
  cast sizeof new struct-lit array-lit error
  ```

  one per production of `grammar.md` in its order, with three spellings that are not
  productions: an `extern fn` (D9.8) prints as `extern-fn` rather than `fn`, a `default` clause
  (D7.6) as `(case default ...)`, and a type suffix prints as the suffix it is, `ptr`, `span` or
  `array`. Four things the form adds to a bare tree: a function's parameters and
  a clause's labels stand in a group of their own, `(params ...)` and `(labels ...)`, so that
  they are not read as the children after them; a type position prints its `own` and `mut` as
  words after what they qualify (D5.3, D17.2), and a type suffix prints as `(ptr ...)`,
  `(span ...)` or `(array <length> ...)` with its own markers; an operator prints as the token
  kind a diagnostic names it by (`+`, `<<=`, `++`); and a region a syntax error made the parser
  skip prints as `(error)`, with no children (D14.2). The decoded bytes of a string literal and
  the text of a float literal print between double quotes with `"` and `\` escaped and **every**
  byte outside printable ASCII written as `\xHH` with uppercase hex digits -- `\x0A` for a
  newline and `\x09` for a tab, where the token dump above writes `\n` and `\t` -- so that a
  tree is one line. So `fort --ast` on a file holding `fn f() void { i32 mut x = 1; }` writes

  ```sh
  (module (fn (type (void)) f (params) (block (var x (type (prim i32) mut) (int 1)))))
  ```

  Compiler unit tests hold this format.
- `--fir` runs steps 0 to 3 of section 2 over the closure of a program and stops there. It
  writes the FIR module of the program to stdout in the textual form of `spec/fir.md` 13 and
  exits 0 (D14.1). It writes no IR and no file and runs no `--cc`, so `-o`, `-S`, `-c`, `-l`,
  `--cc` and `-Xcc` are unused. It takes the target rule of `--check`: any target form that the
  compiler accepts, and no link restriction. The entry module must define `main`, as in a build.
  A compile error prints its diagnostics, writes no FIR and exits 1. `--fir` is a usage error
  together with `--tokens`, `--ast`, `--check`, `--json` or `--index`, which write another text
  or stop at another pass. `--fir-after=<pass>` is one argument. It implies `--fir` and writes
  the FIR at a named point of `spec/fir.md` 11: `lower`, the output of the lowering, or
  `build-mode`, the output of the build-mode pass. Any other name, the empty name and `verify`
  included, is a usage error. The last `--fir-after` wins. `build-mode` runs the pass for the
  mode that `--release` selects, and the verifier after it. `--fir` and
  `--fir-after=lower` do not read that flag. The module holds each function with a body of the
  closure: the modules in the order of D9.10, and the functions of each in source order. A blank
  line stands between two functions. The verifier tests each function before the print, and a
  violation ends the compiler with a panic (`spec/fir.md` 3). The lowering does not lower every
  construct yet.
  For a function that holds such a construct, `--fir` writes the line
  `// not supported: <kind> at <line>:<col>` in place of the function (`spec/fir.md` 9.8). `<kind>`
  is the name of the tree node, as `--ast` writes it, and the location is the node's location in
  the tree (`spec/fir.md` 9.8): the operator of a binary, unary or field node, the `(` of a call.
- `--fir-test` reads the entry file as a FIR test of `spec/fir.md` 16.3, whose header
  `test/fir/README.md` describes. It checks the lines of the `//! prelude:` block as the module
  `main` through steps 0 to 3 of section 2, with no entry rule, so the prelude need not define
  `main`. A diagnostic of the prelude names the line and the column of the test file. The
  compiler then parses the FIR text of the file against that module, runs the passes that the
  `//! pass:` directives name, in their order, writes the module to stdout in the textual form of
  `spec/fir.md` 13 and exits 0 (D14.1). A diagnostic of the prelude or of the FIR text writes no
  FIR and exits 1. The pass `none` runs nothing. The pass `verify` runs the verifier of
  `spec/fir.md` 10 on each function, and the first violation ends the compiler with a panic.
  The pass `build-mode` runs the ownership pass of `spec/fir.md` 11 on each function, which
  reports nothing here. It then runs the build-mode pass with that proof, so an overwrite check
  that the ownership pass does not prove stays. It does not run the verifier. Its argument
  `--release` selects the release mode, and with no argument it runs the default
  mode. The pass `run` runs the module with the interpreter of `spec/fir.md` 11.3 and captures what
  it writes to the descriptors 1 and 2. With no argument it runs the program `main.main` as
  `--fir-run` does, with the path of the test as its one argument. Its arguments can also name a
  function, as `main.f`, and a value for each parameter of it: a decimal integer that fits an
  integer type, or `true` or `false` for a `bool`. When a test names the pass `run`, the
  compiler writes the report of each run in place of the module (`spec/fir.md` 16.3), with a
  line for each ownership event of the run before the line of its end (`spec/fir.md` 11.3). The
  compiler reads every directive before it runs a pass. An unknown pass, an argument of
  `none` or `verify`, an argument of `build-mode` that is no mode, and arguments of `run` that
  name no function or give no value that fits each parameter exit 2. `--fir-test` takes
  the target rule of `--check` and is a usage error together with `--tokens`, `--ast`, `--check`,
  `--json`, `--index`, `--fir` or `--fir-after`.
- `--fir-run` follows section 2 through verification in step 3. It then runs the interpreter
  of `spec/fir.md` 11.3 in place of a build (D14.1). The run starts as the
  `main` of section 6 item 22 starts: `std.rt.args_init` with the arguments, `std.rt.args`, the
  entry `main` and `std.rt.shutdown`. The arguments are the entry file, as the compiler was given
  it, then each argument after `--`. Each function goes through the lowering and the verifier, and
  no ownership pass and no build-mode pass runs, so the run has each check of the checked mode and
  a `check(overwrite: p)` continues. The program writes to the
  descriptors of the compiler, and the run ends as the checked build of the program ends: with the
  exit status of the program, or by SIGABRT after an abort and by the trap signal of the target
  after a trap, SIGILL for `x86_64-linux-gnu` and SIGTRAP for `arm64-apple-macosxM.m.p`. A call
  of a function that the interpreter does not run is the error `the run calls '<name>', which the
  interpreter does not run`, and an operation at which the interpreter stops, such as a null
  dereference in FIR that holds no `check` of the kind `null` (`spec/fir.md` 8),
  is the error `the run stops at <file>:<line>:<col>: <what>`; each exits with 2. A compile error
  of the closure exits with 1 before the run. `--fir-run` writes no file and runs no `--cc`, so
  `-o`, `-S`, `-c`, `-l`, `--cc` and `-Xcc` are unused. It takes the target rule of `--check`. It
  is a usage error together with `--tokens`, `--ast`, `--check`, `--json`, `--index`, `--use`,
  `--fir`, `--fir-after`, `--fir-verify-report`, `--fir-test` or `--fir-stats`, and with `--lib`
  as `--lib` says. It is also a usage error together with `--release`,
  because the run keeps each check of the checked mode. `--` ends the options: each argument
  after it, an option too, goes to the program, and `--` is a usage error without `--fir-run`.
- `--fir-events` takes `--fir-run`, before or after it. After the run, the compiler writes each
  ownership event to stderr after program output. Each line starts with
  `fort: event <kind> in <function> at <line>:<col>` (`spec/fir.md` 11.3). The events
  change no status and no output of the program. `--fir-events` is a usage error without
  `--fir-run`.
- `--fir-verify-report` implies `--fir` and takes its target rule. It lowers each function of
  the closure as `--fir` does and runs the verifier of `spec/fir.md` 10 in report mode, first on
  the output of the lowering and then, when the function keeps every rule, on the output of the
  build-mode pass for the mode that `--release` selects. That pass removes
  the overwrite checks that the ownership pass proves, and the run reports no overwrite error of
  D17.11 (`spec/fir.md` 11). The verifier stops at the first violation of a function, so for
  each function that breaks a rule it writes one line to stdout, the first violation,
  `<file>:<line>:<col>: fir.verify: V<n> <what>: <function> bb<k> statement <i> (s<N>)`, where
  the location is the name of the function. It exits 0 whatever it found. A function that the
  lowering does not support writes nothing. `--fir-after` does not change the report
  (`spec/fir.md` 16.5).
- After lowering and verification, solve summaries and check each body. Then run the build-mode
  pass, verifier and translator (`spec/fir.md` 3, D19.8). Each ownership, lifetime, definite
  null, definite bounds or path-constant trap failure is a compile error. The compiler exits 1
  and writes no module in `--check`, checked and `--release` modes. Unsupported lowering
  constructs and missing or mismatched `std.rt` entries for retained checks are also compile errors
  (`spec/fir.md` 9.8). For a print function or `str_eq`, check the signature in that section.
  V7 first checks the reported operands against `spec/fir.md` 8. Compare the required
  entries with the checked declarations after proof and before the mode rewrite.
  A check that the selected mode removes or static proof elides needs no entry.
  The translator assumes the signatures of the other `std.rt` functions that it calls.
  The analysis still uses their effects (D17.20).
  `--fir-stats` then writes one line to stdout after the module is written, `lowered N of M`: N
  functions that the translator wrote of M definitions of fort functions in the closure, the
  compiler-emitted `main` not counted. A refusal is a compile error, so in a line that a build
  writes N equals M. A compile error writes
  no line. It combines with `-S`, `-c` and `--release`, and it is a usage
  error together with `--tokens`, `--ast`, `--check`, `--index`, `--fir`, `--fir-after`,
  `--fir-verify-report` or `--fir-test`, which emit no module.
- In the fort compiler's `--ast` form, a C extern with `...` prints a bare `...` last in its
  `(params ...)` group. The mark is not a `(param ...)` child.
  A fixed extern prints no mark, and a fort definition cannot print this mark (D8.3, D9.8).
  Thus `extern fn c(i32 x, ...) void;` prints

  ```sh
  (module (extern-fn (type (void)) c (params (param (type (prim i32)) x) ...) nil))
  ```

  Bootstrap-0 need not parse or print this new C extern form.
- The entry file's directory is always a root and the current directory never is (D9.2).
- `--lib <name> <root>` builds the library `<name>` from the directory `<root>` (D9.11,
  `module-system.md` 10.1) by the steps of section 2.1. `<name>` must be a module-path segment.
  The build takes no entry file, so an argument that does not start with `-` is an unexpected
  argument. The default output is the artifact directory `<name>.flib` in the current directory;
  with `-c` it is `<name>.o` and with `-S` `<name>.ll`. `--lib` is a usage error together with
  `-I`, `-l`, `--check`, `--json`, `--index`, `--tokens`, `--ast`, `--fir`, `--fir-after`,
  `--fir-test`, `--fir-verify-report`, `--fir-stats`, `--fir-run` or `--`. `--std-dir` is unused.
- `--use <name>=<path>` names the artifact directory `<path>` of a built library. The argument
  splits at its first `=`. `<name>` must be a segment and `<path>` must not be empty. Two `--use`
  options of one name, or a `--use` of the `--lib` name, are a usage error. A build with `--use`
  and without `--lib` takes an entry file and follows section 2.1. `--std-dir` is unused in it.
  `--use` is unused under `--tokens` and `--ast`. Every other mode that loads a closure reads the
  interface files (`module-system.md` 10.2).
- A library build that is neither `--lib std` nor a build with `--use std=<path>` is a usage
  error, because every closure holds `std.rt` and only the library `std` holds it (D9.10, D9.11).
- `--emit-interface` requires `--lib`. It checks the library, writes its interface file to
  stdout (`module-system.md` 10.3) and stops, so it writes no file and runs no `--cc`. Its bytes
  are the bytes of the `interface.ft` of the artifact. It is a usage error together with `-S`,
  `-c` or `-o`.
- `--emit-summaries` requires `--lib`. It checks the library, writes its summary file to stdout
  (section 2.2, D9.11) and stops, so it writes no file, uses no cache
  and runs no `--cc`. Its bytes are the bytes of the `summaries/ownership` of the artifact. It is
  a usage error together with `-S`, `-c`, `-o` or `--emit-interface`, because each of them names
  another output.
- `--cache-dir <dir>` selects the cache directory of section 2.3. The default is
  `<root>/.fort-cache` under `--lib` and `<entry dir>/.fort-cache` otherwise. `--cache-stats`
  writes one line to stdout after the build: `cache hit <unit> <name> <key>` or
  `cache miss <unit> <name> <key> <cause>`, where `<unit>` is `library` or `entry`,
  `<name>` is the library name or the entry module path, as a manifest value, and `<key>` is the
  key of section 2.2 (section 2.2 gives the manifest value form). `<cause>` is `absent`,
  `corrupt` or `unreadable` (section 2.3), so the line reports each miss and its cause. A build
  that does not use the cache writes no line, and a compile error writes no line. Each of the
  two options requires `--lib` or `--use`.
- `--ar <path>` names the archiver that writes `lib.a` (section 2.1). It requires `--lib`. The
  default is `ar` on both targets.
- A build with neither `--lib` nor `--use` is a whole-program build. It reads no artifact, uses
  no cache and runs no archiver, so its IR text and its outputs are those of section 2 (D9.10,
  D19.5).

Exit status (D14.1):

| Status | Meaning                                                                          |
|--------|----------------------------------------------------------------------------------|
| 0      | success                                                                          |
| 1      | at least one compile error was reported (section 4)                              |
| 2      | usage error, unreadable entry file, internal error, or failure of `--cc`         |

A run of `--fir-run` that the program ends exits as the program ends instead: with the status of
the program, or by the signal of an abort or a trap.

Usage errors, internal errors and failures of `--cc` are reported as `fort: error: <message>`
on stderr, for example `fort: error: cannot read 'x.ft': No such file or directory` or
`fort: error: cc failed with status 1`. `fort` with no arguments prints one usage line and exits
with 2; `--help` prints that line and then the table above, and exits 0.

These are all the `fort: error: <message>` texts. Each exits with status 2 (D14.1).
Twenty-four report a command line the compiler cannot use and then print the usage line:
`missing argument for option '<opt>'`, `unexpected argument '<arg>'` (a second entry file),
`unknown option '<opt>'`, `no entry file`, `-o - requires -S or -c`, `--json requires --check`
(D20.2),
`--tokens does not combine with --check, --json or --index`,
`--ast does not combine with --tokens, --check, --json or --index`,
`--fir does not combine with --tokens, --ast, --check, --json or --index`,
`unknown --fir-after pass '<name>'`,
`--fir-test does not combine with --tokens, --ast, --check, --json, --index or --fir`,
`--fir-stats does not combine with --tokens, --ast, --check, --index, --fir or --fir-test`,
`--fir-run does not combine with --tokens, --ast, --check, --json, --index, --use, --release
or another --fir option`,
`-- requires --fir-run`, `--fir-events requires --fir-run`,
`invalid --cfg assignment '<entry>'`, `invalid --cfg key '<key>'`, `empty --cfg list entry`,
`duplicate --cfg key '<key>'`, and `cannot override compiler configuration key '<key>'`,
`unsupported target '<triple>'`, `--std-dir is required for cross-target -S`,
`cannot compile object for target '<triple>' with a '<built target>' compiler`, and
`cannot link target '<triple>' with a '<built target>' compiler`.
The last four target errors stop before output. `<triple>` shows the selected target.
`<built target>` shows the binary's built target.
Four report an operation of section 2 that
failed, with the system's error text as `<reason>`: `cannot read '<file>': <reason>` (the entry
file), `cannot write '<file>': <reason>` (the LLVM IR module), `cannot create a temporary directory
in '<dir>': <reason>` (`mkdtemp` under `$TMPDIR`) and `cannot run '<cc>': <reason>` (`--cc` could
not be started). Two report the outcome of `--cc`: `cc failed with status <n>` and `cc failed with
signal <n>`. Six report a FIR test that `--fir-test` cannot run: `the .fir test has no '//!
pass:' directive`, `unknown pass '<name>'`, `the pass '<name>' takes no argument`, `unknown
build mode '<argument>'`, `the pass 'run' names no function '<name>'` and `invalid argument
'<argument>' of the pass 'run'`. Two report a run of `--fir-run` that does not end as a program
ends: `the run calls '<name>', which the interpreter does not run` and `the run stops at
<file>:<line>:<col>: <what>`. The last two are the compiler's own failures: `internal error: <what>`
and `out of memory`.

A library build (D9.11) adds two groups of texts, each with status 2. Twelve report a command
line the compiler cannot use and then print the usage line: `-o - requires -S or -c` (an
artifact build), `invalid library name '<name>'`,
`invalid --use argument '<arg>'`, `duplicate library '<name>'`,
`--lib does not combine with -I, -l, --check, --json, --index, --tokens, --ast or a --fir option`,
`--emit-interface requires --lib`, `--emit-interface does not combine with -S, -c or -o`,
`--emit-summaries requires --lib`,
`--emit-summaries does not combine with -S, -c, -o or --emit-interface`, `--ar requires --lib`,
`<option> requires --lib or --use` (for `--cache-dir` and `--cache-stats`), and
`a library build needs --use std=<path>`. Fifteen report an artifact,
a library root, a file of the build, the archiver or the compiler executable:
`cannot read library root '<root>': <reason>`,
`library root '<root>' holds no module`, `cannot read library '<path>': <reason>`,
`library '<path>' is corrupt`, `library '<path>' is named '<other>', not '<name>'`,
`library '<name>' was built with another <field>`, where `<field>` is `compiler`, `target`,
`build mode` or `configuration`,
`library '<name>' uses library '<dep>', which no --use names`,
`library '<name>' was built against another interface of '<dep>'`,
`library cycle: '<a>' uses '<b>' uses '<a>'`, which starts and ends at the first library of
the cycle in byte order of the name, `cannot write '<file>': <reason>` for a file of an artifact,
the `-c` output of a build with `--use` or a file of the temporary directory,
`cannot run '<ar>': <reason>`, `ar failed with status <n>`, `ar failed with signal <n>`,
`cannot read '<file>': <reason>` for the `lib.a` of the archive line, the object
`<tmp>/<entry>.o` of the compile line of a build with `--use` or the running compiler
executable, and `internal error: the system gives no path of the compiler executable`. A
`<file>` of `cannot write` is the path in the artifact, `D`, `D/F` or `D/summaries/<entry>`, the
`-c` output or the path in the temporary directory, and never a temporary name. A hit and a miss
give the same `cannot write` text for the `-c` output. A failure of the cache is no error
(section 2.3).

```sh
fort main.ft -o main                          # build ./main in checked mode
fort -S main.ft                               # write main.ll and stop
fort -c main.ft                               # write main.o and stop
clang --target=x86_64-linux-gnu -o main main.o          # link the -c object by hand
fort --release -o main main.ft                # release mode
fort -I lib -I vendor -lm main.ft             # extra roots, link libm
fort --cc clang-18 --target x86_64-linux-gnu -Xcc -fuse-ld=lld main.ft
fort -S --target arm64-apple-macosx26.6.2 --std-dir mac-std main.ft
fort --check lib/util.ft                      # check that module and its imports, print nothing
fort --check --json main.ft                   # one JSON document on stdout, for an editor
fort --index main.ft                          # the same document with the identifier index
fort --tokens main.ft                         # one line per token of that file, nothing else
fort --fir main.ft                            # the FIR of the program, nothing else
fort --fir-run main.ft -- a b                 # run the FIR of the program with the arguments a b
fort --fir-run --fir-events main.ft           # the same run, and its ownership events on stderr
FORT_STD_DIR=/opt/fort/std fort main.ft
fort --lib std build/std                      # build std.flib from a standard root
fort --lib geom lib/geom --use std=std.flib   # build geom.flib against std.flib
fort --use std=std.flib --use geom=geom.flib -o app main.ft
fort --lib geom lib/geom --use std=std.flib --emit-interface   # the interface on stdout
fort --lib geom lib/geom --use std=std.flib --emit-summaries   # the summaries on stdout
```

The only environment variables read are `FORT_STD_DIR` (D14.1) and `TMPDIR`, which locates the
temporary directory for the intermediate IR file (D19.1).

## 2. Build pipeline

A build with neither `--lib` nor `--use` is whole-program (D9.10), and it has the steps below.
Section 2.1 gives the steps of a library build (D9.11).

0. In an IR mode or under `--check` or `--fir`, select the built target or the explicit
   `--target` (D14.1). Reject an unsupported target form with status 2 before step 1.
   Under `--check` or `--fir`, the selected target supplies the configuration values of D21.1.
   A non-built `-S` target requires an explicit `--std-dir` before step 4.
   A non-built `-c` or link target exits 2 before step 4 unless `-S` also appears.
1. Read the entry file and derive its module path and root (exit 2 if unreadable, 1 if the base
   name contains a `.` or a `:`, the two characters a module path is spelled with, which would
   let it collide with that module's symbols). The base name need not otherwise be an identifier:
   the entry file is named on the command line rather than reached by an import path, so
   `007_case.ft` is the module `007_case` and nothing can import it, and `my-app.ft` is legal too
   (D9.1 as amended).
2. Parse each root and each newly reached module. Select its import `$if` branches before any
   inactive path probe, source read, module identity, binding, duplicate-binding, or cycle
   operation. Resolve only its selected imports. Select its declaration `$if` branches before name
   collection. Collect its selected declarations (module-system.md 2 and 3). Continue until the
   closure is complete. Reject cycles and duplicate identities (exit 1). `std.rt` is a root of the
   closure beside the entry file. The compiler loads it whether or not anything imports it (D9.10,
   D21.2, D21.3, section 5).
3. Check every module in dependency order, imported modules first (exit 1), including front-end
   unused level-0 `mut` and constant index/span checks (D5.1, D6.8, D6.9).
   Apply D5.1 to selected locals and parameters of fort function definitions. Skip
   declarations without bodies. Check selected global definitions across the unit,
   including in standalone `--check` and the entry unit with `--use`. Exempt `--lib`
   globals and imported declarations. Only D5.1 uses possible writes and writable views
   in inactive syntax (D21.2).
   This scan performs no semantic lookup and issues no diagnostic in an inactive branch.
   Lower and verify the bodies of the unit. Solve requirements and effects by recursive group
   before final diagnostics (`fir.md` 11.2). Then check ownership, lifetime, nullability, bounds
   and path-constant traps. For a program, check normal executable return after startup, entry
   and shutdown (D17.20). Unproved ownership or lifetime, a definite null use, a definite
   bounds failure or a path-constant trap is a source error (exit 1). Unknown null or bounds
   cases keep runtime checks (D10.6). Check required runtime entries for failures and
   retained checks now (`fir.md` 9.8). Apply the build-mode pass only after these checks.
4. Emit one LLVM IR module for the closure to `<tmp>/<entry>.ll` (D19.1), or to the `-S` output
   and stop.
5. Run `<cc>` over that module once: it compiles and links in one invocation (D14.3), exit 2 on
   failure. The line is

   ```sh
   clang --target=x86_64-linux-gnu -O1 -fPIE -Wno-override-module \
       -o <out> <tmp>/<entry>.ll <-l options> <-Xcc args>
   ```

   This line is the Linux x86-64 form. Mac arm64 uses the same line with
   `--target=arm64-apple-macosxM.m.p`.
   Both targets use `-O2` in place of `-O1` under `--release` (D14.3).
   Both add `-c` before `-o` and omit the `-l` options for `-c`.
   The line passes no `-pie`: clang links a position-independent executable by default on
   both targets.
   The module is the only compiler-produced input: it holds the runtime (D9.10, D13.1).
   Linux clang finds the cross sysroot, `Scrt1.o`, `crti.o`, `crtn.o` and linker itself.
   Mac Apple clang finds its active SDK and Mach-O linker through the host toolchain.
   The default `<cc>` is `clang` on both targets; an explicit `--cc` overrides it.
   `-Wno-override-module` silences a triple warning; `.ll` tells clang the input is IR.
   The line passes no `-x ir` and links no object from a fort C runtime.
6. Remove the temporary directory.

`--check` stops after step 3 (D20.1): it emits no module, creates no temporary directory, runs no
`--cc`, and does not apply the entry-point rule of D8.6, since the file it is given is a module
under inspection rather than a program.
When the module supplies a valid program entry, `--check` includes the normal return proof
(D20.1). Otherwise it checks the bodies and infers their requirements as for a library.
The same input and entry give the same static verdict in all three modes (D19.8).

- The temporary directory comes from `mkdtemp` under `$TMPDIR` (default `/tmp`) and is removed
  whether or not `--cc` succeeded.
- `--cc` uses the selected built-target line above, in that order.
  `-fPIE` and the target's PIE link flag make a position-independent executable (D14.3, D16).
- Every emitted module passes `opt -passes=verify` (D19.1): the language-test harness verifies
  the module of every test that compiles (`run_tests.py --verify-ir`, section 7.3), and the
  emitter suites verify each module they emit. The harness also fails a module that calls or
  declares `llvm.memcpy` (item 3 of section 6). `llvm.trap` raises SIGILL on x86-64 and SIGTRAP
  on arm64 (`test/lang/run/ffi/009`).
- An object from `-c` contains the whole program, the runtime included, so linking it needs no
  input the compiler produced beyond the object itself (D9.10, D13.1). In a library build, an
  object from `-c` holds one unit, and a link of the entry object needs the `lib.a` of each used
  library as well (section 2.1, D9.11).

Where things live: `<std-dir>/*.ft` holds the standard library modules of D13.2 (`std.sys`,
`std.libc`, `std.rt`, `std.mem`, `std.io`, `std.str`, `std.strbuf`, `std.vec`,
`std.strmap`, `std.math`) as source, compiled with every program that imports them;
`std.rt` is the runtime (section 5) and is compiled with every program, imported or not (D9.10);
`<bindir>/fort` is the compiler, and `<bindir>/std` its fallback `--std-dir`. Only
modules in the import closure are read (module-system.md 10). A `--std-dir` (or `FORT_STD_DIR`)
that does not hold the library therefore fails every compile, a program with no `import` at all
included, with `module 'std.rt' not found` naming a module the user never wrote: the runtime is
read from there like any other standard library module.

### 2.1 Library builds (D9.11)

A library build compiles one unit (`module-system.md` 10.1) to one object. A `--lib` build has
these steps:

0. Select the target as in step 0 of section 2, with one change: a library build reads no
   `--std-dir`, so a non-built `-S` target needs none. The used library `std` supplies the
   standard modules, and step 1 requires its target to equal the selected target. `--lib std`
   uses no library: its root supplies the standard modules, and the caller must give a root that
   matches the selected target, as for `--std-dir` (section 1).
1. Read the manifest, the `interface.ft` and the `summaries/ownership` of each `--use` artifact
   once and validate them (section 2.2). Later steps use the bytes that this step checked.
   Apply the rules of D9.11 to the used libraries: the name, the compiler identity, the target,
   the build mode, the bounds mode and the configuration map; each library that a manifest uses;
   no cycle. Exit 2 on the first failure, with the message of section 1.
2. Walk `<root>` and list the modules of the library in byte order of the module path. Read each
   module file once. The source hash of step 3 and the parse of step 4 use these bytes, and no
   step reads the file again. Exit 2 when the root cannot be read or holds no module.
3. Compute the source hash and the key (section 2.2). When the build writes an artifact, look up
   the cache entry of the key (section 2.3). On a hit, write the files of the entry to the
   artifact (section 2.2), write the `--cache-stats` line and exit 0.
4. Parse each root and each newly reached module, as in step 2 of section 2, with the roots and
   the resolution of `module-system.md` 10.2. Check modules and imported extern declarations
   (`module-system.md` 10.4). Apply step 3 of section 2 to the unit with the imported facts of
   step 1 (exit 1). Infer requirements and effects between calls. A library can keep global
   owners between calls. It has no executable return obligation (D17.20).
5. Write the interface file and the summary file. Under `--emit-interface`, write the interface
   file to stdout and stop. Under `--emit-summaries`, write the summary file to stdout and stop.
6. Emit the IR module of the unit to `<tmp>/<name>.ll`, or to the `-S` output and stop.
7. Run the compile line, to the `-c` output and stop under `-c`:

   ```sh
   clang --target=x86_64-linux-gnu -O1 -fPIE -Wno-override-module \
       -c -o <tmp>/<name>.o <tmp>/<name>.ll <-Xcc args>
   ```

8. Run the archive line, which writes an archive with one member:

   ```sh
   ar rcs <tmp>/lib.a <tmp>/<name>.o
   ```

   An archiver can write a time stamp into the archive, so two builds can write two different
   `lib.a` files. The compiler runs the archiver with `ZERO_AR_DATE=1` in its environment, which
   makes the archiver of macOS write zero for each time stamp. GNU ar writes zero only when
   binutils was built with deterministic archives as its default, as the ar of Ubuntu 24.04 was;
   GNU ar ignores the variable.
   Only the IR text, `interface.ft` and `summaries/ownership` are byte-deterministic (D9.11,
   D19.5). The manifest records the SHA-256 of the `lib.a` that it stands beside.

9. Write the cache entry and then the artifact (sections 2.2 and 2.3). Write the `--cache-stats`
   line. Remove the temporary directory.

A build with `--use` and without `--lib` has these steps:

0. Select the target as in step 0 of a `--lib` build.
1. Validate the used libraries as in step 1 of a `--lib` build.
2. Read the entry file and load its closure as in steps 1 and 2 of section 2, with the
   resolution of `module-system.md` 10.2. Read each file once. The entry unit is the set of
   closure modules that are in no used library. The source hash of step 3 uses the bytes that this
   step parsed.
3. When the build writes an object or an executable and names no `--fir-stats`, compute the
   source hash and the key of the entry unit and look up its cache entry. On a hit, go to step 7
   with the object of the entry.
4. Check the modules and extern declarations. Apply step 3 of section 2 to the entry unit
   with the validated summaries of step 1. Include initial facts and effects of used libraries
   in the normal return proof (D17.20). An interface declaration has no body to lower.
   The entry summaries stay in memory. `--check` stops here.
5. Emit the IR module of the entry unit to `<tmp>/<entry>.ll`, or to the `-S` output and stop.
6. Run the compile line of a `--lib` build over it, with the output `<tmp>/<entry>.o`. Read the
   object once and write those bytes to the cache entry, except under `--fir-stats`, which uses
   no cache (section 2.3).
7. Under `-c`, write the object, the bytes of step 6 or the object of the entry after a hit, to
   the `-c` output and stop. The compiler writes it as clang writes an output. When stat(2),
   which follows a symbolic link, finds a regular file or no file at the path, the bytes go to a
   temporary file in its directory, which is renamed over the path: a failed write leaves the
   old file, a link to a regular file is replaced and its target stays, and the new file has the
   mode 0666 less the umask. A device, a FIFO or another type, such as `/dev/null` or
   `/dev/stdout`, is written in place, and so is a path whose temporary file cannot be made. So
   a hit and a miss write the `-c` output in one way, and the cache holds the object that the
   compile line wrote whatever the `-c` output is. Else run the link line:

   ```sh
   clang --target=x86_64-linux-gnu -o <out> <object> <archives> <-l options> <-Xcc args>
   ```

   `<object>` is the object of the entry unit. `<archives>` is the `lib.a` of each used library,
   in the link order of `module-system.md` 10.4. Each `lib.a`, and the `object.o` of a cache hit,
   is the checked copy in the temporary directory (section 2.2, Reading).
8. Write the `--cache-stats` line. Remove the temporary directory.

The three lines are the Linux x86-64 form. Mac arm64 uses the same lines with
`--target=arm64-apple-macosxM.m.p`. The compile line uses `-O2` in place of `-O1` under
`--release` (D14.3). `<ar>` replaces `ar`, and `<cc>` replaces `clang`. A failure of `--cc` or
`--ar` exits 2 with the messages of section 1. Each line runs in the order shown.

### 2.2 The artifact and the manifest (D9.11)

The artifact `<name>.flib/` is a directory with four entries:

| Entry          | Content                                                                    |
|----------------|----------------------------------------------------------------------------|
| `interface.ft` | the interface file of `module-system.md` 10.3                              |
| `lib.a`        | the archive of the archive line of section 2.1, with the member `<name>.o` |
| `manifest`     | the fields below                                                           |
| `summaries/`   | the summary file `ownership` (below); the manifest gives the version, 3    |

The manifest is text. Each line is `<field>` or `<field> <value>`, and it ends with one newline
byte. In a value, the bytes 0x21 to 0x7E stay as they are, except `\`. Every other byte, a space
and `\` included, is `\xHH` with uppercase hex digits. A `cfg` line has two values with one space
between them. A hash is 64 lowercase hex digits. The lines come in this order:

| Line                | Unit    | Value                                                   |
|---------------------|---------|---------------------------------------------------------|
| `fort-manifest 1`   | both    | the format version                                      |
| `library <name>`    | `--lib` | the library name                                        |
| `entry <module>`    | entry   | the entry module path                                   |
| `compiler <hash>`   | both    | the SHA-256 of the running compiler executable          |
| `target <triple>`   | both    | the selected target (D14.1)                             |
| `mode <mode>`       | both    | `checked`, or `release` under `--release` (D11.1)       |
| `bounds <on\|off>`  | both    | `on` in each build (D9.11, D10.6); see below            |
| `cfg <key> <value>` | both    | one line for each pair of the configuration map (D21.1) |
| `cc <path>`         | both    | the `--cc` value as written                             |
| `xcc <arg>`         | both    | one line for each `-Xcc` argument                       |
| `ar <path>`         | `--lib` | the `--ar` value as written                             |
| `source <hash>`     | both    | the source hash                                         |
| `use <name> <hash>` | both    | one line for each `--use`: its interface hash           |
| `key <hash>`        | both    | the key                                                 |
| `interface <hash>`  | `--lib` | the interface hash of the two files (below)             |
| `archive <hash>`    | `--lib` | the SHA-256 of `lib.a`                                  |
| `summaries 3`       | `--lib` | the version of `summaries/`                             |
| `object <hash>`     | entry   | the SHA-256 of `object.o` (section 2.3)                 |

- The `bounds` line is `bounds on` in each build. No option removes an unproved index
  or span check (D10.6). The manifest keeps the field (D9.11).
  The reader rejects an older artifact with `bounds off`.
- The `cfg` lines hold the whole configuration map, the three target keys included, in byte
  order of the key. The `xcc` lines keep the command-line order. The `use` lines are in byte
  order of the name.
- The **source hash** is the SHA-256 of one byte string. For each module of the unit, in byte
  order of the module path, the string holds the module path, a newline, the path that the
  compiler opened, a newline, the byte count of the file in decimal, a newline and the bytes of
  the file, the same bytes that the build parses (section 2.1). The module path and the opened
  path are written as manifest values, because the base name of an entry file can hold any byte
  but `.` (D9.1). The opened path is in the hash because the IR text holds it (D11.4, D19.5).
- The **key** is the SHA-256 of the bytes of the manifest lines from `fort-manifest 1` to the last
  `use` line, each with its newline. The key line follows them. The lines after it give the
  outputs, which the key does not cover.
- The **interface hash** is the SHA-256 of one byte string. For `interface.ft` and then
  `summaries/ownership`, the string holds the file name as this sentence writes it, a newline,
  the byte count of the file in decimal, a newline and the bytes of the file. So the bytes of one
  file cannot move to the other file and keep the hash. The `use` line of a dependent holds the
  interface hash, and the key covers the `use` lines, so a change of a summary changes the key of
  each dependent (D9.11).
- The `--cc`, `-Xcc` and `--ar` values change the object, so the key covers them. It covers the
  text of the values and not the programs that they name. It covers no environment of the tools
  either, such as `PATH`, `CCC_OVERRIDE_OPTIONS` or `SDKROOT`: a change there that changes the
  object keeps the key, so the build then needs a new cache directory.

**The summary file (version 3).** `summaries/ownership` holds the stable facts of
`fir.md` 11.1 and 11.2 (D9.11, D17.11, D19.8). Derive them from checked initializers,
verified FIR bodies and validated imports for this target and configuration. Declarations
alone cannot determine them. Compute them before the mode rewrite. The same inputs give
the same bytes in both modes and under `--emit-summaries`.

The file is deterministic text. Start with `library <name>`. Write initial global records
and then function records in byte order of qualified symbol within each group. Use one
record per global and one per concrete fort function, including concrete instantiations.
Keep the dotted names of D9.7, including `.type.n<K>...`. Use stable site identifiers local
to the defining function and canonical path and set order. Do not serialize traversal order
or compiler addresses. The compiler identity fixes the encoding within this version.

- A global record gives the initial facts of each relevant path, including occupancy and
  reference origins. The zero placeholder in `interface.ft` gives no proof of those facts.
- A `fn` record includes requirements, possible and guaranteed effects, nested result and
  out-parameter origins, parameter and global effects, aliases, escapes, fresh sites, control
  outcomes and the release-only bit (D17.9). Include effects that reach other libraries.
  For each result, out-parameter and global path, pair each possible nonzero origin with
  its conditional lifetime guarantee or an explicit lack of proof (`fir.md` 11.1).
  Include the requirements for each guarantee. An unknown origin gives no guarantee.
  Preserve the pairs through import and substitution. An origin set alone cannot show
  that a new view after conditional replacement is valid.
  Encode the finite callback graph of `fir.md` 11.2. Order nodes by function, site and
  canonical input mapping. Use stable identifiers for entry and exit. Order edges by
  their endpoints and labels. Include cycles, invocation conditions, symbolic callback
  paths, signatures, argument mappings, requirements, effects and dependencies on results.
  A caller substitutes actual targets across units before proving its obligations
  (`fir.md` 11.2). A declaration alone supplies no callback guarantee.
  Encode an empty set explicitly. Absence of a required field never means preservation.

Version 2 cannot supply these facts. Change the version for an incompatible format or
interpretation. An effect change in a body changes the summary bytes even when
`interface.ft` stays identical. It changes the interface hash and the key of each dependent.

**Write protocol.** The compiler writes an artifact or a cache entry `D` in this order. It makes
`D` when it does not exist. It removes `D/manifest`. For a library, it makes `D/summaries` when it
does not exist and removes each entry in it, so a file of an older build does not stay. It writes
each other file `F` to `D/F.tmp.<pid>`, where `<pid>` is the process id in decimal, and renames
it to `D/F`: for a library `interface.ft`, `summaries/ownership` and `lib.a`, in this order. Then
it writes `D/manifest` in the same way. Each step can fail the write: a
`D/summaries` that is a symbolic link, to a directory or to a file, an entry of it that is a
directory with an entry, and an entry at `D/F.tmp.<pid>` that unlink(2) does not remove, such as
a directory. A file or a link at that name, which an earlier run with the same process id can
leave, is removed first.
The compiler follows no link at `D/summaries` or at a temporary name, so it removes nothing
outside `D` and writes through no link that it did not make. A failed write leaves no
`D/manifest`, and for an artifact it is the error `cannot write '<file>': <reason>` of section 1,
with status 2. A reader that opens `D/manifest` between two steps finds none. A reader that read
the manifest before a writer started can then read a file of the newer build. The SHA-256 of that
file differs from its manifest line, so rule 4 below makes the directory corrupt for that reader.

**Reading.** A reader reads each file of a directory once: the manifest, `interface.ft`,
`summaries/ownership`, and `lib.a` or `object.o`. It checks the bytes that it read, and then it
uses only those bytes. It parses the `interface.ft` and `summaries/ownership` bytes that it
checked, it writes the checked bytes when it copies an entry to an artifact, and it links a copy
of the checked `lib.a` or `object.o` that it writes to the temporary directory. So a file that a
writer replaces after the check never reaches the build.

**Validation.** A directory is valid when all of these are true; else it is corrupt:

1. `manifest` exists, and each of its lines has the form and the order of the table above.
2. The first line is `fort-manifest 1`, and a library has `summaries 3`.
3. The key line holds the SHA-256 of the lines before it.
4. The SHA-256 of each file that an output line names equals that line. The `interface` line
   names `interface.ft` and `summaries/ownership`, and it holds their interface hash.
5. A library has `summaries/ownership` in the stated version. Its library name must agree
   with the manifest. Check complete, unique coverage against the interface and its concrete
   symbols. Reject unknown records, duplicate or missing facts, invalid names, impossible
   paths, incompatible types, invalid parameter or site references and inconsistent effects.
   Check complete coverage of output pairs against the path and origin sets. Reject
   a guarantee for an unknown origin or a reference to an absent requirement.
   Check callback paths, signatures and argument mappings against their declared types.
   Check node identities, entry and exit nodes, site references and edge endpoints.
   Cycles in the callback graph are valid.
   Check references into dependencies against the validated interfaces and summaries of
   those dependencies. A changed dependency hash invalidates the recorded use (D9.11).
   Another directory entry in `summaries/` breaks no rule.

A corrupt `--use` artifact is the error `library '<path>' is corrupt`. A corrupt cache entry is a
miss (section 2.3).

### 2.3 The cache (D9.11)

The cache directory is the `--cache-dir` value, else `<root>/.fort-cache` under `--lib`, else
`<entry dir>/.fort-cache`. The compiler makes it, and its subdirectory `1`, when they do not
exist. The 1 is the version of the cache layout. The cache entry of the key K is the directory
`<cache>/1/K/`.

- A library entry holds the four entries of the artifact. An entry of the entry unit holds
  `object.o`, the object of the compile line, and `manifest`.
- A lookup finds a hit when the entry is valid (section 2.2) and its key line holds K. Each other
  outcome is a miss, with one of three causes: `absent` (no entry), `corrupt` (a corrupt entry)
  or `unreadable` (a cache directory that the compiler cannot read). `--cache-stats` writes the
  cause (section 1).
- After a miss the compiler builds the unit and writes the entry by the write protocol. When it
  cannot write the entry, the build goes on and gives the same result.
- On a hit of a library, the compiler writes the files of the entry to the artifact `-o` by the
  write protocol. On a hit of the entry unit, it links the `object.o` of the entry.
- The compiler never removes an entry.
- Only two builds use the cache: a `--lib` build that writes an artifact, and a build with
  `--use` that writes an object or an executable. `--lib` with `-S` or `-c`, `-S`, `--check`,
  `--fir`, `--fir-stats`, `--emit-interface` and `--emit-summaries` do not read or write it. A
  hit runs no emitter, so a build with `--fir-stats` could not write its `lowered N of M` line
  (D9.11).

**The rebuild rule.** The key of a unit covers the interface hash of each used library and not
its source hash or its archive (section 2.2). A change to the body of a function of a library
changes its source hash, so that library misses and is rebuilt. When the change keeps each
declaration and each summary, its interface hash stays the same, so each library and entry unit
that uses it keeps its key and hits. The link line of the program then names the new archive. A
change of a declaration or of a summary changes the interface hash, so each unit that uses the
library misses and is rebuilt. A build tool runs `fort` for each library
in dependency order and then for the program, and the cache decides what each run compiles.

## 3. Build modes

Both modes keep unproved `bounds`, `span` and `null` checks (D10.6). The build-mode pass
removes these checks after proof (`fir.md` 11, D19.8). Release mode also removes dynamic
overflow and shift checks. Addition, subtraction and multiplication wrap. Shift counts
use a mask (D11.1).
Static compile errors are identical in `--check`, checked, and `--release` modes. The compiler
emits the same shape of IR in both modes; `--cc` compiles with `-O2` under `--release` instead of
`-O1` (D14.3).

| Check                                                           | checked       | `--release`   |
|-----------------------------------------------------------------|---------------|---------------|
| signed overflow: `+ - *`, unary `-`, `++ --`, `+= -= *=`        | trap          | wrap          |
| unsigned overflow, same operators                               | trap          | wrap          |
| `+% -% *%`, `+%= -%= *%=` (D11.2)                               | wrap          | wrap          |
| shift count negative or `>=` width (D11.1)                      | trap          | masked        |
| `/ %` by zero, `MIN / -1`, `MIN % -1` (D6.13)                   | trap          | trap          |
| path-constant `/0`, `MIN/-1`, shift, overflow, `enum` (D19.8)   | compile error | compile error |
| dynamic failure at an implicit enum default (D7.7)              | trap          | trap          |
| constant fold out of range (D4.4)                               | compile error | compile error |
| constant or FIR-proved definite OOB index or span (D6.8, D6.9)  | compile error | compile error |
| dynamic index or span out of range (`proved_safe` elided, D10.6)| trap          | trap          |
| definite-`Null` dereference or indirect call (D10.5)            | compile error | compile error |
| `MaybeNull` place or call with a null value at run time         | trap          | trap          |
| `new`: negative count, size overflow, no memory (D10.2)         | trap          | trap          |
| `regrow`: the errors of `new`, a count below the length (D12.2) | trap          | trap          |
| `del` on `{Foreign}` origin pointer (D17.9, D17.13)             | compile error | compile error |
| `del`/`regrow`: `invalid release` (transitional, D10.9, D12.2)  | trap          | trap          |
| no memory for frame storage (transitional, D10.9)               | trap          | trap          |
| failed owner or lifetime proof, unused `mut` (D5.1, D17.11)     | compile error | compile error |
| `assert(cond)` (D12.2)                                          | trap          | trap          |
| `panic(msg)`                                                    | trap          | trap          |
| `cast` (D3.14)                                                  | no trap       | no trap       |

"Trap" is the runtime error contract of D11.4: flush, one line on stderr, `abort()`. "Wrap" is
two's complement; "masked" means `count & (width - 1)`. No build mode emits a runtime check for a
store into an `own` place: the FIR ownership pass proves each one at compile time with zero
report-only flags (D17.11). Programs must not rely on wrapping or trapping for correctness (D11.1);
the wrapping operators exist for code that needs wrap-around in both modes. `p[lo..hi]` on a raw
pointer has no bounds check (D6.9). A range beyond the object is a case of the trusted premise
(D10.7). The pointer still needs the null check for `MaybeNull` (D10.6). D10.9 remains active
until a separate change after migration and regression tests (`memory-model.md` 8.2).

## 4. Diagnostics

Compile-time diagnostics (D14.2) are written to stderr. Each one starts with a header line:

```sh
<file>:<line>:<col>: error: <message>
<file>:<line>:<col>: note: <message>
```

- `<file>` is the path the compiler opened: the entry file as given on the command line, an
  imported module as `<root>/<relative path>` with the root as given (`-I lib` gives
  `lib/util.ft`; the entry directory is the entry path's directory part, or nothing).
- `<line>` is 1-based; `<col>` is the 1-based column of the offending token's first byte, a tab
  counting as one column. A `note:` follows the `error:` it belongs to, with its own position.
- A position is the start of a range (D20.4): the diagnostic is about the bytes from `<line>`
  and `<col>` to one past the last byte of the construct's last token, and every syntax-tree
  node carries that range and the range of its name. The header line prints the start only, so
  an end never appears in a header line.
- Under each header line the compiler writes the rendered lines of its range (D14.2). The first
  is the source line where the range starts, the second is an underline, and each starts with
  four spaces. The underline has `^` at `<col>` and `~` up to the end column, exclusive; an empty
  range has the `^` alone. A range that ends on a later line is underlined to the end of its
  first line, and its later lines are not shown. Before the `^`, the underline copies each tab of
  the source line as a tab and writes a space for every other byte, so the `^` stands under its
  byte at any tab width. Columns count bytes, so a multi-byte character before the range moves
  the `^` one column right for each extra byte on a terminal that shows the character in one
  column. The header line is exact either way. A column past the end of its line stands one past
  the last byte of the line.
- The empty range at 1:1 is no position in the file and shows no rendered line. A lexical error
  at the first byte of a file has that range too, because the lexer reports a position and no
  token there (a rejected byte is not a token), so it shows its header line alone:
  `lex.ft:1:1: error: unexpected character '$'` has no line under it. A file the
  compiler cannot read, and a line the file does not have, show no rendered line either; the
  header line is written as before. The compiler reads the file through the same source it
  compiled, so the rendered line is the text the diagnostic is about.
- A rendered line starts with a space. A header line starts with its file path, and a path can
  start with a space: `fort --check " sp.ft"` prints a header line that starts with one. For a
  path that does not start with a space, a line that starts with a space is a rendered line and
  a line that starts with any other byte is a header line. The test harness relies on that, and
  no path of the test corpus starts with a space (7.3). A tool that reads the header lines only
  never reads a source line that itself spells `x.ft:1:1: error: y` as a diagnostic.
  `fort --check --json` writes no text form (section 4.1).
- An error without a position in the file, such as a missing `main`, uses `1:1` (D14.2). The
  entry file's base name is not one of these: it need not be a valid module name at all (D9.1,
  `module-system.md` 2).
- A lexical error is reported and lexing resumes at the start of the next line (D14.2): the line
  the error stands on is dropped whole, the tokens already lexed on it included, so a file reports
  at most one lexical diagnostic per line and the token stream covers the rest of the file and
  ends at the end of it. The parser reads those tokens and recovers from what the missing line
  broke, which costs it nothing when the line was a statement of its own and costs it the
  enclosing construct when the line carried a `{`, a `(` or a declaration header. The
  declarations after a half-typed literal therefore still reach the syntax tree and an editor
  keeps its index of them; a file that reported anything is not checked.
- After a syntax error the parser reports it and unwinds the construct it was parsing, reporting
  nothing more until it reaches a recovery point: the statement loop of a block or of a `case`
  clause, the clause loop of a `switch`, the field loop of a struct body, or the declaration loop
  of the module. There it skips what is left
  of the failed construct, keeps the skipped tokens as an error node that every later pass skips,
  and parses on, so a file reports one diagnostic for each construct that failed (D14.2). A
  parameter list, an argument list, an import item list and an enum body have no recovery point
  of their own and recover through the construct that encloses them.
- A skip runs to the end of the failed construct. It consumes at least one token, so it always
  makes progress, and then, outside the `(` and `[` the construct left open, consumes a `;`, and
  consumes the `}` that closes a brace it saw opened; it stops before a `}` it did not see opened
  and before a token that starts an ordinary top-level declaration, the end of the file ending
  every skip.
  The outermost brace pair that the skip saw opened ends the skip at its `}`, with one
  exception. Inside an open `(` or `[`, which the construct left open or the skip opened, a
  brace literal does not end the skip when a `;`, `,`, `)` or `]` follows its `}`. The skip goes
  on to the end of the group, so the `;` of a `for` header and the `,` of an argument list are
  not boundaries: `for (i32 mut[2] a = {}; a < 3; a++)` reports once. The token directly before
  the `{` decides that the pair is a literal: a `=`, `,`, `(` or `[`, or an identifier that a
  `=` or a `,` comes directly after. Any other `{` opens a block, so a block that a stray `;`
  follows still ends the skip. A struct literal with a qualified name and a typed array literal
  count as blocks. A block whose `{` comes directly after a `,`, `(` or `[` counts as a literal.
  Which other tokens stop it depends on the recovery point: a skip that stands where a statement
  or a clause would stops before `case` and `default`, since a switch body holds nothing else,
  and one that stands where a statement would also stops before a statement keyword (`if while
  for switch defer return break continue do $if`). A skip at the top level also stops before
  `$if`, which starts the next conditional declaration. A struct field is skipped to its `;` or
  to the `}` of the body, and a skip at the top level, where a `}` closes nothing, consumes one.
  Two
  lookaheads settle the braces a skip did not see opened: a `}` that a `;` follows closes a brace
  initializer or a struct literal the construct opened, since no block is followed by a `;`
  (D7.3), and a `}` that a `)` or a `]` follows stands inside a bracket the construct left open,
  where it closes nothing; both go with the skipped region. A `{` a construct left open is not
  counted: which brace it was meant to be is not decidable from the tokens, so the skip leaves
  the next `}` to the body it belongs to and drops the unclosed construct instead.
- A block, a `case` clause, a struct body and an enum body also end where a top-level declaration
  starts: at `struct`, `enum`, `extern`, `import`, or a `fn` followed by a name and then a `(`
  (a `fn` at statement level is a function type, whose `(` comes at once, D3.10). A file with a
  missing `}` therefore reports `expected '}', found 'fn'` once, at the
  declaration that follows it, instead of one diagnostic per following declaration (D14.2). The
  mirror holds for the `{` of a function body, a struct body or an enum body, which a complete
  declaration header precedes: a missing one is reported once and the body is read as though it
  were there, instead of the body being read as declarations.
  This missing-`}` boundary does not include `$if`. A `$if` form is valid inside a block and a
  `case` clause, so those bodies parse it as the next statement.
- A file reports at most 20 diagnostics, its lexical and its syntax errors counted against one
  budget, and the parser drops an error that starts where the one reported before it started; the
  lexer and the parser go on silently after either, so the tokens and the tree cover the whole
  file whatever was reported (D14.2). Diagnostics come out in the order they are reported,
  which is source order except where a construct is judged after its parts are parsed: the
  features the bootstrap lacks (toolchain.md 7.3) are reported that way, so a `do`-`while` whose
  body has a mistake reports the body's line first. Nothing reads a diagnostic's position
  relative to another's: the test harness matches each `error:` line to the annotation on its own
  line (D14.5).
- Every module of the closure is checked in dependency order (D14.2); a file with a syntax error
  is parsed whole and not checked. A declaration whose check failed has the error type, which
  silences every later diagnostic involving it, so an importer sees only its own errors.
- A diagnostic about two declarations stands at the declaration in the module the compiler is
  checking; within one module it stands at the later of the two by position (D14.2). The
  shadowing rule above is one case of it. Most such diagnostics report that one place alone:
  `'n' is already declared in this block`, `'n' shadows a parameter`, `'n' shadows an enclosing
  local`, `duplicate parameter 'n'`, `duplicate field 'n'` and `duplicate enum value N for 'n'`.
  A diagnostic that reports the other declaration as well makes that second report its note, and
  two do: `conflicting declarations of extern '<name>'` (`module-system.md` 13) and
  `redeclaration of '<name>'` (D7.9). Dependency order puts an imported module before its
  importer (D9.10) and leaves two modules that neither imports unordered. The error stands in the
  module being checked, so the module checked second carries it either way, and the note can name
  a module the reader did not write. The reason is section 9.2: a client that cannot
  open a file may drop that file's diagnostics, and a nested note goes with the error it follows,
  so an error placed in the file the reader cannot open leaves the reader nothing at all. A
  diagnostic about anything but two declarations stands where the construct it names stands, in
  whatever file that is, because it has no second place that says as much.
- A module-level `$if` with both an import leaf and a declaration leaf reports
  `a module $if cannot contain both imports and declarations` at its opening `$if`. An import
  selector after a declaration reports `an import comes before every declaration` at its opening
  `$if`, even when its selected branch is empty (D21.3).
- A `$if` condition that contains `sizeof` reports `'sizeof' is not available in a $if condition`
  at its first `sizeof`, before the selector evaluates the chain. An operand that the result does
  not select reports too. A reached declaration and a fixed-array `.len` length report the same
  text at their first `sizeof` (D21.2).
- The compiler emits no warnings (D14.2): unused imports, unused variables and statements after
  a terminating statement are not diagnosed.

```sh
main.ft:5:1: error: redeclaration of 'twice'
    fn twice(i32 n) i32 {
    ^~~~~~~~~~~~~~~~~~~~~
main.ft:1:1: note: previous declaration of 'twice' here
    fn twice(i32 n) i32 {
    ^~~~~~~~~~~~~~~~~~~~~
main.ft:11:5: error: cannot assign to immutable 'x'
        x = 2;
        ^
main.ft:12:14: error: the initializer expects u8, not i32
        u8 b = x + 1;
                 ^~~
util.ft:15:1: error: expected ';', found '}'
    }
    ^
```

The range of a function declaration ends at the `}` of its body, on a later line, so its
underline stops at the end of the header line. The third diagnostic stands at the `+`, because a
binary expression anchors its range at its operator (D20.4), and its range ends after the `1`.

Runtime diagnostics (D11.4) use the same position syntax, followed by `abort()`, so the shell
reports status 134:

```sh
main.ft:12:14: runtime error: index 5 out of range for length 3
main.ft:20:5: panic: queue empty
main.ft:31:5: assertion failed: n > 0
```

The position of a runtime error is the operator token of the failing operation (`[`, `+`, `-`, `*`,
`/`, `%`, `<<`, `>>`, `++`, `--`, a compound-assignment operator, unary `-`) or the builtin name for
`new`, `assert` and `panic`. The assertion text is the verbatim source text of the argument. Runtime
messages are listed in section 5.

### 4.1 The check document (D20.2)

`fort --check --json entry.ft` writes one JSON document to stdout instead of the
compile-time lines of this section and no text diagnostic; the `fort: error:` lines of section 1
stay on stderr. The document is built whole and written with one `fwrite`, so stdout holds a
complete document or nothing: a client reads exit 0 or 1 with a document as a verdict and exit 2
with empty stdout as a crash. The document is one line ended by a newline; it is shown here over
several:

```json
{"version": 1,
 "files": ["main.ft", "util.ft"],
 "diagnostics": [{"file": "main.ft", "line": 7, "col": 5, "end_line": 7, "end_col": 6,
                  "severity": "error", "message": "cannot assign to immutable 'x'",
                  "notes": [{"file": "main.ft", "line": 3, "col": 9, "end_line": 3, "end_col": 10,
                             "message": "'x' declared here"}]}],
 "symbols": []}
```

- `"version"` is 1 for this form; a client that reads another number stops.
- `"files"` lists every file the compiler read, in that order, each spelled as the `<file>` of a
  diagnostic is, so a client knows which files it may clear stale diagnostics for. A file that was
  reached but could not be read is not listed.
- A diagnostic carries the whole range of D20.4: `"line"` and `"col"` are the start the text form
  prints, `"end_line"` and `"end_col"` are one past its last byte, all 1-based with a tab counting
  as one column. Columns are byte columns; converting them to UTF-16 code units is the client's
  job. `"severity"` is `"error"` on every diagnostic the compiler reports as one, there being no
  warnings in v1 (D14.2, D20.2).
- The `note:` lines of an error are nested in its `"notes"`, in order, each with its own range; a
  note carries no severity there. A note that follows no error has no error to nest under and
  stands as a diagnostic of its own, whose `"severity"` is `"note"`.
- `"symbols"` is the identifier index of section 9.1, which `--index` fills and which is the
  empty array without it (D20.3).
- Diagnostics appear in the order they were reported, which is the order of the text form.
- `--json` is a usage error without `--check`: the `--cc` a build spawns inherits stdout, so the
  guarantee above is the check mode's alone (D20.2). The document is written only when the
  compiler reaches a verdict: a usage error, a toolchain error or an internal error leaves stdout
  empty and exits 2 (D14.1).

## 5. The runtime

The runtime is `std.rt`, an ordinary fort module (`<std-dir>/rt.ft`) that the compiler loads into
every import closure and emits into the program's module like any other (D13.1, D9.10). It owns
process start and exit (D11.6), heap allocation (D10.2, D10.3), the runtime-error and panic paths
(D11.4), formatting and buffering for the print family (D11.5, D11.7, D12.2, D18), and the program
arguments for `std.sys`. It imports `std.libc` and reaches the operating system through it (D9.8):
`write` for the buffers, `abort` for the failure paths, `isatty` for D11.5's question and `strlen`
for `str.from_cstr`. It imports `std.heap`, the allocator of the runtime (D10.9, `stdlib.md` 2.16),
for `alloc`, `release` and `free` below. `std.heap` takes its storage from the system with `mmap`
and calls no allocator of C. A program that writes
`import std.rt;` calls it as it calls any module (D9.3), but for `args_init`: only the `main`
that the compiler emits calls it (section 6 item 22), and each name of it in source is the error
`'std.rt.args_init' belongs to the start of the program` (D6.9).

Four things about it are not ordinary, and they are the whole list: it is a root of every closure,
imported or not (D9.10); the compiler knows the names of section 5.1 and emits calls to them
(D12.2); its `struct enum_member` is the `%fort.enum_member` of section 6 item 2 rather than a
`%struct.` of its own; and the definitions of its `noreturn` entry points carry the attribute
group of item 14, which no other fort function gets. Everything else in it -- its buffers, its
helpers, its own `extern` declarations -- is an ordinary module's.

The compiler holds the list of names below, since fort has no attribute with which a module could
mark a declaration as the target of a builtin (D12.2), and emits its calls against the signatures
this section fixes, by the mangled names of D9.7 (`@"std.rt.print_i64"`). It emits no declaration
for any of them: the module that holds the call holds the definition too (section 6 item 8). In a
library build, the archive of `std` holds the definitions. A unit other than `std` then declares
each entry point that it calls with the `declare` lines of `module-system.md` 10.4 (D9.11).

### 5.1 Entry points

**The state since 2026-11-11.** D10.3, D10.6, D10.9 and D12.2 change four points of this section.
The first three points and the entry of `regrow` of the fourth point are implemented, and the text
below describes them. The compiler and the runtime implement the frame storage of the fourth point
in a later change. Until then, the text below describes the `std.rt` of that date for it. First,
the runtime has its own allocator: `alloc`, `release` and `free` do not call `calloc` and `free` of
C, and the runtime never gives dead storage to another object (D10.9). Second, the entry `release`
takes the position of its `del` and reports `invalid release` for a pointer that is not `null` and
starts no live allocation of the runtime (D10.9, D11.4). The entry has a new name because the
compiler that builds this one still emits a call of `free` with one argument: `free` stays for that
compiler, and it reports `invalid release` with no position of a `del`. Third, `std.rt` has the
entry of the check kind `null`, `fn fail_null(bool call, char* file, u32 line, u32 col) noreturn`
(`spec/fir.md` 8), and the list below gives it. Fourth, `std.rt` gets an entry for `regrow`, which
makes its five tests inside the runtime (D12.2, D19.6), and the runtime gives and releases the frame
storage of a run (D10.9). `regrow` stores the zero value into each owner slot of each old element
before it releases the old storage (D12.2). The runtime makes these stores, in `regrow_move`, from
the offsets that the compiled code gives: the byte offset of each word of each owner slot in one
element. The compiled code calls `regrow`, then `regrow_move`, then `release` with the old pointer
and the position of the `regrow` (`spec/fir.md` 12.2). `regrow` makes the five tests in full. Its
test of the operand is the test of a `del` with no release, `heap.is_start` (`stdlib.md` 2.16): a
zero span passes, and a null pointer with a length that is not 0, or a pointer that is not `null`
and starts no live allocation of the runtime, is `invalid release`. After
`s = regrow(move(s), 2)`, a view `q` of an old element names dead storage. The compiler
rejects `regrow(move(q->data), 3)` (D12.2, D17.11). If this code reaches the runtime
during the transition under D10.9, the read can fault. If it succeeds, it reads the
zero span that `regrow` stored. Only an owner that a trusted module forges gives `regrow` an
operand that starts no live allocation (`test/lang/run/errors/068`). The change that adds an entry
adds its signature to the list below.

The signatures are fort, and `std.rt` defines each one; fort has no prototype, so the bodies are
simply left out here. Their IR follows from the type table of section 6
item 2 and the convention of item 7 and is nothing special: a `bool` result is `zeroext i1` and a
`bool` parameter `i1 zeroext`, `i8` being `bool`'s memory type alone; a `char` parameter is
`i8 zeroext`; `u64` and `i64` are both `i64` (D9.9). An aggregate result is the leading
`ptr sret(%T)` of item 7 on a `void` function, which is what `args` returns through. `loc`
abbreviates the three parameters `char* file, u32 line, u32 col`, the position of D11.4. Every
`fail_*` function, `panic`, `assert_fail` and `exit` is `fn noreturn` (D8.5).

```fort
// The table a print of an enum reads (D3.9, D12.2). It is the fort type of the
// `%fort.enum_member` the compiler emits (section 6 items 2 and 21).
struct enum_member { i32 value; char* name; }

// Allocation (D10.2, D10.3, D10.9). `alloc` returns zeroed storage of the
// allocator of the runtime (`std.heap`, `stdlib.md` 2.16) for `count` elements
// of `elem_size` bytes, at least one byte so the result is never null (`new(T, 0)`
// is non-null); an overflowing product is the runtime error `allocation size
// overflow` at `loc`, and a failed allocation is `out of memory` at `loc`: the
// system gives no storage, or the allocator has no address range left (D10.9
// rule 5). `release` releases the allocation of `alloc` that starts at `p`, for
// the `del` at `loc`; a null `p` is a no-op, and a `p` that starts no live
// allocation of `alloc` is the runtime error `invalid release` at `loc` (D10.9
// rule 4): an address inside an allocation, the start of a dead allocation,
// storage of C, a local or a global. `free` does what `release` does with no
// position: its `invalid release` stands at `<runtime>:0:0`. The compiler
// emits a call of `release` for each `del` and no call of `free`; `free` stays
// for the compiler of `tools/bootstrap.ref`, which emits a call of it.
// Ownership (D17) is erased: the runtime sees plain pointers, and the compiler
// zeroes a `del` or `move` operand itself (section 6, items 17 and 18). The
// result of `alloc` is `void mut*`, storage of no type that the caller may
// write, and it has no `own`: `std.heap.take` gives a plain pointer, and no
// cast adds the mark (D3.14). The compiler types the result of a `new` itself
// (section 6, item 17). No cast gives a type to a `void*` (D3.14), so a program
// that calls this entry point directly gives the result only to C, to `release`
// or to `free`. `release` and `free` take `void*`, which each pointer reaches by
// the monotone drop of D5.4.
// The entries are not called `new` and `del`: `new` is a keyword (D2.4), and `del`
// is a universe function that a module-level declaration of that name shadows
// (D12.2, D7.9) -- inside `std.rt`, which releases its own buffers and its argv
// storage with `del`, that would cost the module the operation it needs. A name
// is free to take when the module implements the builtin rather than using it,
// which is why `panic` below is `panic`.
fn alloc(u64 elem_size, u64 count, char* file, u32 line, u32 col) void mut*;
fn release(void* p, char* file, u32 line, u32 col) void;
fn free(void* p) void;

// `regrow` (D12.2). `regrow` makes the tests of a `regrow` in their order and gives the
// new storage of `count` elements, each byte 0: `old` and `old_len` are the pointer and
// the length of the operand span, and `is_signed` says that `count` holds the bits of an
// `i64`. `regrow_move` copies the bytes of the old elements into `fresh` and then stores
// zero into each word of `old` that `slots` names in each element of `elem_size` bytes.
// It releases nothing: the compiled code calls `release` with the old pointer after it.
fn regrow(void* old, u64 old_len, u64 elem_size, u64 count, bool is_signed, loc) void mut*;
fn regrow_move(u8 mut@ fresh, u8 mut@ old, u64 elem_size, u64@ slots) void;

// Strings (D3.7). `str_eq` is true when the two strings have the same length and
// the same bytes, which is what `==` and `!=` on strings compare, so the zero
// string equals `""`. The compiler emits no call to a C symbol of its own accord
// (D9.8), so the byte comparison this needs is the runtime's, reached through
// `std.libc` like every other call it makes.
fn str_eq(char* a, u64 a_len, char* b, u64 b_len) bool;

// Failures (D11.4): flush every buffer, write one line to stderr, abort.
// Values arrive sign-extended to 64 bits; `hi` is `len` for `e[lo..]`;
// `type_name` is the NUL-terminated name of the shifted operand's type, and it
// carries the suffix because `type` is a reserved word (D2.4); `text` is the
// NUL-terminated source text of the assert argument. `fail_div_overflow` is
// `MIN / -1` and `MIN % -1`; `fail_alloc_count` is `new(T, n)` with a negative
// signed `n`; `fail_enum` is the default a switch over an enum with no `default`
// clause is given (D7.7), where `type_name` is the enum's name, and it is
// emitted in both build modes. `fail_null` is a place through a null pointer
// when `call` is false, and a call through a null function value when `call`
// is true (D10.6).
fn fail_bounds(i64 index, u64 len, char* file, u32 line, u32 col) noreturn;
fn fail_span(i64 lo, i64 hi, u64 len, char* file, u32 line, u32 col) noreturn;
fn fail_null(bool call, char* file, u32 line, u32 col) noreturn;
fn fail_overflow(char* file, u32 line, u32 col) noreturn;
fn fail_shift(i64 count, char* type_name, char* file, u32 line, u32 col) noreturn;
fn fail_div_zero(char* file, u32 line, u32 col) noreturn;
fn fail_div_overflow(char* file, u32 line, u32 col) noreturn;
fn fail_alloc_count(i64 n, char* file, u32 line, u32 col) noreturn;
fn fail_enum(i64 v, char* type_name, char* file, u32 line, u32 col) noreturn;
fn panic(string msg, char* file, u32 line, u32 col) noreturn;
fn assert_fail(char* text, char* file, u32 line, u32 col) noreturn;

// Printing (D11.5, D11.7, D12.2): format one value per D11.7 and append it to the
// buffer of `fd`. A float arrives in its own type and prints with the shortest
// digits that round-trip in that type (D18); `print_f32` and `print_f64` are the
// two float entry points of D18.1 and D18.4, and an `f32` is never widened to an
// `f64` first, because the digits depend on the type.
// `flush` writes out one buffer (`io.flush` and `io.dup2` call it); `flush_all`
// writes out every buffer, at exit and before every failure. A buffer whose
// descriptor is a terminal is written out at every newline too (D11.5, 5.3).
fn print_i64(i32 fd, i64 v) void;
fn print_u64(i32 fd, u64 v) void;
fn print_f32(i32 fd, f32 v) void;
fn print_f64(i32 fd, f64 v) void;
fn print_bool(i32 fd, bool v) void;
fn print_char(i32 fd, char c) void;
fn print_ptr(i32 fd, void* p) void;
fn print_str(i32 fd, string s) void;
fn print_enum(i32 fd, i32 v, enum_member@ table) void;
fn flush(i32 fd) void;
fn flush_all() void;

// Process (D11.6, D8.6). The compiler emits `main(argc, argv)` in the entry
// module (section 6 item 22): it calls `args_init`, which builds the argument
// span from `argv` (one string per argument, NUL-terminated, since it is the
// `argv` byte sequence itself), then `args`, then the entry module's `main`,
// then `shutdown`, and returns `status & 0xFF`. Shutdown flushes every
// buffer, then releases the owning argument header. `args()` hands out
// the span for `sys.args()` before shutdown. Ordinary `flush_all` calls
// preserve that header. `exit` calls shutdown, then C `exit` with
// `status & 0xFF`; `sys.exit` is a call to it.
fn args_init(i32 argc, char* mut* argv) void;
fn args() string@;
fn shutdown() void;
fn exit(i32 status) noreturn;
```

`std.rt` is the only module the compiler names, and the list above is every name it knows
(D11.6, D18.4). It exports two more float functions, `append_f32` and `append_f64`, which give a
`str_buf` the bytes the printers give a descriptor (`stdlib.md` 2.12); the compiler emits no call
that names them, so they are not entry points and this list stays complete. The module's buffers,
its helpers and everything else it needs are its own and are exported like any module's (D9.6),
which makes them implementation details a program must not use (`stdlib.md` 1.1); `sys` and `io`
import it for `exit`, `args`, `flush`, `flush_all` and `reset_buffer` (`stdlib.md` 3) and the
rest of the library leaves it alone. `errno` is not its business either: `sys.errno()` reaches
libc's `__errno_location` directly.

The two float printers stood in a module of their own, `std.rt_float`, until T-132. They stood
apart because a compiler that builds the runtime must accept floats to compile them and the C
bootstrap does not, and the C bootstrap compiled `std/rt.ft` into every closure it read. T-131
ended that: the C bootstrap builds pin 0's `src/fort` with pin 0's library and reads HEAD's
library never (`notes/compiler.md` 8, invariant 5), so `std/rt.ft` may hold a float and T-132
made the two modules one. Deleting `std/rt_float.ft` took a pin of its own, because the last
pin's loader read that file name for any closure holding a float (`notes/compiler.md` 8,
invariant 3). What the fold costs is measured: a program that prints no float paid
nothing for the split and now pays 8,549 bytes of `.text` and 105,914 bytes of emitted IR, because
a module emits every definition of every module of its closure with no reachability filter;
`notes/compiler.md` 7 holds the measurement and the command for each number.

The float printers are the one place where the runtime asks for a formatted value
rather than laying the bytes out itself. What D18.2 fixes is the text, not the method; one method,
and the one the C runtime used, is to ask `snprintf("%.*e", ...)` for one significant digit, then
two, and so on, and keep the first length whose text `strtod` reads back as the value, since 17
digits for `f64` and 9 for `f32` (`strtof`) always read back. `printf` returns the nearest decimal
of the length asked for, which is not always the one to keep: for a normal power of two above the
minimum normal the values that read back as it reach half an ulp above and only a quarter below, the
binade below being coarser, so the nearest decimal can fall short of that interval while the next
one up falls inside it, and that neighbour is worth trying before lengthening. The neighbour below
never needs trying, the gap below a float never being wider than the gap above. That method asks two
things of the C library which the standard permits but does not require and glibc provides, a
correctly rounded `printf` (ties to even) and a correctly rounded `strtod` down to the subnormals,
where it also reports `ERANGE`, which the caller ignores because only the value matters. Any
implementation that produces the digits of D18.2 and the layout of D18.3 is admissible.

### 5.2 Messages

Each failure writes exactly one line, after `flush_all`, then aborts (D11.4). The entry points
are those of 5.1, in `std.rt`:

| Entry point           | Line after `<file>:<line>:<col>: ` (D11.4)                   |
|-----------------------|--------------------------------------------------------------|
| `fail_bounds`         | `runtime error: index 5 out of range for length 3`           |
| `fail_span`           | `runtime error: span bounds 2..7 out of range for length 3`  |
| `fail_null`, a place  | `runtime error: null dereference`                            |
| `fail_null`, a call   | `runtime error: null call`                                   |
| `fail_overflow`       | `runtime error: integer overflow`                            |
| `fail_shift`          | `runtime error: shift count 64 out of range for i64`         |
| `fail_div_zero`       | `runtime error: division by zero`                            |
| `fail_div_overflow`   | `runtime error: division overflow`                           |
| `fail_alloc_count`    | `runtime error: negative allocation count -1`                |
| `alloc` (overflow)    | `runtime error: allocation size overflow`                    |
| `alloc` (no memory)   | `runtime error: out of memory`                               |
| `release` (no start)  | `runtime error: invalid release`                             |
| `fail_enum`           | `runtime error: enum value 0 is not a member of level`       |
| `panic`               | `panic: <message bytes>`                                     |
| `assert_fail`         | `assertion failed: <expression text>`                        |

`<file>` is as in section 4. Numbers in messages are decimal; the index, the span bounds and
the allocation count are printed as signed values. Falling off the end of a `noreturn` function
executes the trap of section 6 item 20 (D8.5, D19.7). Linux x86-64 raises SIGILL with no message.
Mac arm64 raises SIGTRAP with no message.

`free` writes the line of `release` after `<runtime>:0:0: ` (5.1). The line `out of memory` of
`alloc` also reports the end of the address range of the allocator (D10.9 rule 5).

The change that implements D12.2 adds one line (5.1, the state since 2026-11-11):

| Source                | Line after `<file>:<line>:<col>: ` (D11.4)     |
|-----------------------|------------------------------------------------|
| the entry of `regrow` | `runtime error: regrow count 2 below length 3` |

The entry of `regrow` also writes the line `runtime error: invalid release`, for an operand that is
no zero span and starts no live allocation of the runtime, and the lines of `fail_alloc_count` and
of `alloc`. The line `runtime error: out of memory` also reports that the runtime has no storage for
the frame storage of a run, at the name of the function in its definition (D10.9, D11.4). A memory
fault writes no line and flushes no buffer: the system ends the process with `SIGSEGV` or `SIGBUS`
(D11.4).

### 5.3 Buffering

| fd    | Used by                              | Policy (D11.5)                                   |
|-------|--------------------------------------|--------------------------------------------------|
| 1     | `print`, `println`, `fprint(1, ...)` | buffered, and line-buffered when interactive     |
| 2     | `eprint`, `eprintln`                 | unbuffered; every call writes immediately        |
| other | `fprint(fd, ...)`, `fprintln`        | one buffer per descriptor, same policy as 1      |

A buffered descriptor is flushed when its buffer is full, at exit, and before any runtime error. It
is *interactive* when `isatty` says so, which the runtime asks once, when it creates that
descriptor's buffer, and once more at the first output after `io.close` or `io.dup2` resets the
buffer with `std.rt.reset_buffer`, and at no other time, so that no `print` carries a system call of
its own; a descriptor that is interactive is flushed at a newline as well, the whole buffer and not
only the bytes up to the newline. That is C's rule (C11 7.21.3p7) and the reason a reader cares is
the order it fixes: on a terminal each `println` appears as the program runs, and `print` and
`eprint` output interleave in the order the program wrote them, where before this rule a program
printing one line to each showed the `eprint` line alone until it exited. On a pipe or a file
nothing changes: `print` output waits for a flush, so redirecting a program still yields the same
bytes in the same few writes. Line buffering is decided per descriptor and not for stdout alone,
`fprint(fd, ...)` on a terminal being as interactive as `print` is.

Asking costs the program nothing it can observe: `isatty` fails with `ENOTTY` on a descriptor
that is not a terminal, and `sys.errno()` hands a program the errno of its own last call
(`stdlib.md` 2.4), so the runtime restores errno around the question.

`fprint(1, ...)` shares the stdout buffer with `print` (D11.5). The runtime tells descriptors
apart by number alone, so `fprint(2, ...)` behaves as `eprint`. An `extern` write to a
descriptor bypasses the buffers; a program that mixes the two on one descriptor flushes first
(`io.flush`, D11.5). A write error on any descriptor is ignored; the bytes are dropped. The
buffer size is the runtime's choice.

`test/tty_test.py` (the ctest `tty`) is the witness for the interactive half: the language
harness captures a program's stdout through a pipe, so no test under `test/lang` can take the
interactive path, and the script drives a compiled program on a real pseudo terminal instead.

## 6. Code generation contract

This section is normative for the compiler. The LLVM IR module it emits must satisfy every item
and must pass `opt -passes=verify` (D19.1). The two examples at the end are what the compiler
emits for their programs, plus a hand-written definition of each `std.rt` entry point the example
calls, over the C library, where a module the compiler builds holds the whole of `std.rt` (item 8,
D9.10, D13.1). `test/fort/fir_llvm_example_test.ft` holds the function that the FIR translator
writes for each program, and the goldens of `bootstrap0/test/gen_module_test.c` hold the form of
the frozen C compiler, whose runtime took a pointer and a length before D6.9. A change to the
emitter's text is a change here.

1. **Form and module header.** One textual module (`.ll`, LLVM 18 syntax, opaque pointers) holds
   the whole program (D9.10, D19.1) and is built by appending text. In a library build, one module
   holds each unit, with the additions of `module-system.md` 10.4 (D9.11). It
   begins with

   ```llvm
   target triple = "x86_64-unknown-linux-gnu"
   ```

   for Linux x86-64. Mac arm64 begins with the selected
   `target triple = "arm64-apple-macosxM.m.p"` (D14.1, D19.1).
   Linux keeps its normalized header bytes. Neither target emits `target datalayout`.
   Apple clang derives the Mac layout from its triple. The module carries no `!llvm.module.flags`,
   no `!llvm.ident`, no `source_filename` and no comments (D19.1): clang derives the layout from
   the triple, and position independence comes from the `--cc` line (section 2), not from module
   flags. Sections appear in this order and nowhere else: the triple, the named types, the
   module-level globals and constants (D7.10), the function definitions, the private data, the
   declarations, the attribute groups. Forward references to globals are legal in `.ll`, which
   is what lets one pass emit a function before the data it names. Naming and ordering inside
   each section follow D19.5. Two `-S` runs keep equal source text, source roots, working
   directory, build mode, and selected target. Their arguments differ only in the `-o` path.
   That different output path does not change IR bytes.

2. **Type mapping** (D19.2). The value type is what a temporary holds; the memory type is what
   an `alloca`, a global or a field holds.

   | fort                     | value type        | memory type     | notes                        |
   |--------------------------|-------------------|-----------------|------------------------------|
   | `i8 i16 i32 i64`         | `i8 i16 i32 i64`  | same            | `sdiv`, `sext`, `icmp slt`   |
   | `u8 u16 u32 u64`         | `i8 i16 i32 i64`  | same            | `udiv`, `zext`, `icmp ult`   |
   | `bool`                   | `i1`              | `i8`            | 0 or 1 in memory (D3.3)      |
   | `char`                   | `i8`              | `i8`            | unsigned byte (D3.2)         |
   | `f32`, `f64`             | `float`, `double` | same            | D3.1                         |
   | `T*`, `void*`, `fn (P) R`| `ptr`             | `ptr`           | opaque (D3.10, D3.11)        |
   | `T[N]`                   | none              | `[N x T]`       | outside in (D3.6)            |
   | `T@`, `string`           | none              | `%fort.span`    | `type { ptr, i64 }`          |
   | `struct a.b.s`           | none              | `%struct.a.b.s` | fields in order, no `packed` |
   | `enum`                   | `i32`             | `i32`           | D3.9                         |
   | `void`                   | `void`            | none            | result type only             |

   Signedness is in the instruction, never in the type (D3.1), and an array type nests outside
   in, so `i32[3][4]` is `[3 x [4 x i32]]` (D3.6). Every load of a `bool` place is a
   `load i8` and a `trunc`, every store a `zext` and a `store i8`, so a `bool` field has C's
   `_Bool` layout and `std.rt.print_bool(i32, bool)` needs no special case; the
   `trunc`/`zext` pairs disappear in the optimizer. One `%fort.span` serves every span and
   `string`, because with opaque pointers `i32@`, `u8@` and `string` have identical IR (D3.5,
   D3.7). `%fort.span` and `%fort.enum_member = type { i32, ptr }` are emitted in every module,
   used or not, so the emitter tracks nothing; unused named types are legal. `%fort.enum_member`
   is the IR of `std.rt`'s own `struct enum_member` (section 5.1) and is emitted under that name
   rather than as `%struct.std.rt.enum_member`, one named type for one layout.

3. **Aggregates live in memory** (D19.3). Only scalars are SSA values: a struct, fixed array,
   span or `string` always occupies a place, is copied with `llvm.memmove.p0.p0.i64`, zeroed
   (`{}`, `del`, `move`) with `llvm.memset.p0.i64`, and reached field by field or element by
   element with `getelementptr`. `llvm.memmove` reads the whole source before it changes the
   destination, so the two ranges of a copy can overlap in part (D6.3). Each copy of an
   aggregate is `llvm.memmove`, and a module holds no `llvm.memcpy` (D19.3, `fir.md` 12.1). The
   copies of items 7 and 18 into a `%tmpK` slot and out of it are `llvm.memmove` too.
   Bootstrap-0 is frozen, and it keeps `llvm.memcpy` for each copy.
   The emitter never loads or stores an aggregate as one value and
   never writes `insertvalue` or `extractvalue` on one; its only `extractvalue` takes apart the
   `{iN, i1}` of an overflow intrinsic (item 15). Exactly three `getelementptr` shapes exist,
   and all three always carry `inbounds`: `inbounds <arrty>, ptr %a, i64 0, i64 %i` for an
   element of a fixed array, `inbounds <elemty>, ptr %p, i64 %i` for an element reached through
   a pointer or a span's `.ptr`, and `inbounds %struct.x, ptr %s, i32 0, i32 <k>` for a field.
   A proof or runtime check establishes element bounds (item 16, D10.6). Field and header
   accesses are in bounds by construction. This permits `inbounds` (D9.9).

4. **Symbols, linkage, visibility** (D9.7). The dotted names of D9.7 are quoted:
   `@"main.add"`, `@"std.io.read_file"`, `@"main.LIMIT"`; quoting is uniform and does not change
   the fort symbol name, which is `main.add`.
   C names (`extern` declarations, and the `main` the compiler emits) are unquoted; the runtime
   is fort, so `@"std.rt.print_i64"` is quoted like every other dotted name (D9.7). Fort
   functions, constants and globals are `dso_local` with the default external linkage (D9.6), so
   fort-to-fort calls are direct, a call into the runtime among them, and fort data is addressed
   PC-relative; `extern` symbols carry no `dso_local` and go through the procedure linkage and
   global offset tables. Private data (`@.str.N`, `@.file.N`, `@.enum.<path.name>`, `@.words.N`)
   is `private unnamed_addr`.

   A name LLVM's unquoted identifiers (`[-a-zA-Z$._][-a-zA-Z$._0-9]*`) do not admit is quoted
   too, which only an entry module's can be, since every other module path is identifiers
   joined with dots (D9.1): `%"struct.a\22b.point"` and `@".enum.a\22b.color"` for an entry
   file `a"b.ft`. Inside the quotes, the two bytes a quoted name cannot hold, `"` and `\`, and
   every byte outside the printable range are written as the `\XX` hex pair of item 5, which
   LLVM reads back to the byte. Mach-O adds a leading `_` to the external object symbol.
   That prefix stays outside the IR name and keeps the name mapping injective (D9.7).
   One target symbol is one IR entity: `main` is reserved, so the checker refuses an `extern` that
   declares it (D9.7, module-system.md 13) and the emitter declares no name it defines, which
   leaves the definition of item 22 alone. A runtime entry point is a fort definition in the
   module like any other, so nothing declares it either (item 8). In a library build, a unit
   other than `std` declares each runtime entry point and each other function of an interface
   module (`module-system.md` 10.4, D9.11). It still declares no name that it defines.

5. **Data emission.** Private data follows the function definitions, `@.file.N` constants before
   `@.str.N` before `@.enum.*` before `@.words.N` (D19.5):

   ```llvm
   @.file.0 = private unnamed_addr constant [9 x i8] c"abort.ft\00", align 1
   @.str.0  = private unnamed_addr constant [7 x i8] c"before\00", align 1
   @"main.LIMIT"   = dso_local constant i32 100, align 4
   @"main.TABLE"   = dso_local constant [2 x ptr] [ptr @"main.f", ptr @"main.g"], align 8
   @"main.counter" = dso_local global i64 0, align 8
   @"main.origin"  = dso_local global %struct.main.point zeroinitializer, align 4
   ```

   - A string literal is `[len + 1 x i8]` with the trailing NUL that `len` excludes (D3.7);
     non-printable bytes are written as `\XX` hex pairs.
   - `constant` for module constants (D7.10) and for private data, `global` for `mut` globals;
     an all-zero `global` lands in `.bss` and a nonzero one in `.data` by itself, and a
     `constant` whose initializer holds a relocation lands in `.data.rel.ro` because the module
     is compiled as position-independent code (item 6).
   - `unnamed_addr` marks private data only: a named fort constant keeps its address significant
     because `&CONST` is expressible (D6.7).
   - Every global, `alloca`, `load` and `store` carries an explicit `align N` from D3.1 and
     D3.8.
   - Only referenced private data is emitted: a program with no check has no `@.file.N`
     (the example of 6.1), and an enum table exists only if some `print` of that enum type is
     compiled (item 21).
   - `@.words.N` is the table of a `regrow` (`spec/fir.md` 12.2): `[K x i64]` with the byte offset
     of each word of each owner slot in one element, `align 8`. `N` counts the `regrow` sites of the
     unit that have a table, from 0 in the order of first use. The counter never joins two
     constants by content, as for `@.str.N` (D19.5): two `regrow` sites whose tables have the
     same text name two constants. An element type with no owner slot has no table: its site
     passes a span of length 0 with a null pointer and takes no number.

6. **Position independence** (D14.3, D16). Nothing in the IR expresses it: `dso_local` (item 4)
   and section 2's `-fPIE` and target PIE link flag give PC-relative data.
   Fort-to-fort calls stay direct; C externs use the target's linker stubs or linkage tables.
   The one requirement the module carries
   is that an address is never an integer constant derived from a symbol; addresses appear only
   as `ptr` values and as `ptr` constants in initializers.

7. **Calling convention, fort to fort** (D9.9). Scalars (integers, `bool`, `char`, enums,
   pointers, function pointers, floats) are ordinary parameters and results.
   LLVM applies System V on Linux and Apple arm64 on Mac.
   A struct, fixed array, span or `string` argument is a plain `ptr` parameter: the
   caller allocates a copy in its entry block, `llvm.memmove`s into it and passes its address,
   and `byval` is never used, since it would mean a callee-visible copy on the stack rather than
   the pointer in the integer slot D9.9 requires. An aggregate result is a leading
   `ptr sret(%T) %ret.sret` parameter on a function whose result type is `void`; the pointer
   arrives in `rdi` on Linux; the callee echoes it in `rax`.
   Both targets mark `sret(%T)` on the definition and at the call site.
   Apple arm64 then puts the result destination in `x8`, not `x0` (D9.9).
   A span or `string` is one hidden pointer and is never split into two scalars, so the entry
   module's `main` takes the argument span as one `ptr` (D9.9, D11.6). `bool`, `char`, `u8` and
   `u16` parameters and results carry `zeroext` and `i8` and `i16` carry `signext`, in fort and
   extern signatures alike, so an extern-legal signature is a valid C callback by construction
   (D9.9).
   Every fort definition is `define dso_local <ret> @"m.f"(...) #0`, where `#0` is
   `{ nounwind "frame-pointer"="all" "probe-stack"="inline-asm" }` on both targets (D10.8).
   `nounwind` stands because fort has
   no exceptions, the frame pointer because it is what a debugger gets without DWARF (section
   9), and `probe-stack` for item 13.

   A call through a function pointer is an ordinary `call` whose callee is the `ptr` value and
   whose function type is written out, because an opaque pointer carries none (D19.2):
   `call i32 (i32, i32) %t0(i32 %t1, i32 %t2)`.
   An aggregate result is `call void (ptr, i32) %t0(ptr sret(%T) %r.0, i32 3)` on both targets.
   `opt -passes=verify` accepts the call-site attribute.
   The callee is evaluated before the arguments (D6.3) and every rule
   above holds at that call site unchanged, aggregate arguments and the extension attributes
   included, so it differs from the call of a name only in the callee and that type (D3.10). The
   callee is always a fort function, since an `extern fn` in value position is an error (D3.10).
   An extern direct call takes its target ABI form from its declaration (item 8).

8. **Extern declarations** (D9.8). An extern function uses unmangled C types.
   A fixed extern uses a fixed LLVM declaration and call form on both targets. The declaration
   carries `nobuiltin`:

   ```llvm
   declare i64 @write(i32, ptr, i64) nobuiltin
   declare signext i8 @c_narrow(i8 signext, i16 zeroext) nobuiltin
     %t12 = call i64 @write(i32 %t8, ptr %t9, i64 %t10) #3
     %t11 = call signext i8 @c_narrow(i8 signext %t8, i16 zeroext %t9) #3
   ```

   A C extern that writes `...` keeps its fixed prefix in a variadic LLVM type:

   ```llvm
   declare i32 @printf(ptr, ...) nobuiltin
     %t13 = call i32 (ptr, ...) @printf(ptr %t9, i32 %t11, double %t12) #3
   ```

   On Linux the variadic call type sets the System V vector-register count in `al`.
   Apple arm64 puts the variable `i32` and `double` arguments on the stack.
   A fixed declaration of C `printf` would use the wrong form on both targets.
   Only `i32`, `u32`, `i64`, `u64`, `f64`, pointers and function pointers can appear in that tail.
   The call site writes their actual LLVM types; unsigned integers use the same IR widths.
   `#3 = { nobuiltin }` stays on each extern call site on both targets.
   Each extern declaration also carries `nobuiltin`. Apple clang can
   otherwise mark `calloc` as an allocator whose call and matching `free`
   have no observable effect. This can remove an allocation failure when
   the caller reads no storage (D10.2, D11.4). The attributes prevent rewriting C calls
   without changing intrinsic lowering driver-wide.
   A function-pointer call is fixed (D3.10); an extern name is not a pointer value.

   The Linux environment snapshot calls its scoped accessor (D9.8). The emitter gives the address
   of `@environ = external global ptr, align 8` at that call site.

   The runtime needs no declaration at all: `std.rt` is in the closure (D9.10), so the module
   that holds a call to `@"std.rt.print_i64"` holds its definition, emitted from fort source like
   every other function (item 7). A `declare` beside a `define` is a redefinition `opt` rejects,
   and a call into the runtime is an ordinary fort-to-fort call, non-variadic, with the parameter
   and result attributes item 7 gives the fort signature of section 5.1 and no `#3`.

   The intrinsics are declared with the spellings LLVM 18 prints, in this fixed order, one per
   type actually used and none otherwise:

   ```llvm
   declare void @llvm.memmove.p0.p0.i64(ptr nocapture writeonly,
       ptr nocapture readonly, i64, i1 immarg) #5
   declare void @llvm.memset.p0.i64(ptr nocapture writeonly, i8, i64, i1 immarg) #6
   declare { i8, i1 } @llvm.sadd.with.overflow.i8(i8, i8) #4
   declare i32 @llvm.fptosi.sat.i32.f64(double) #4
   declare void @llvm.trap() #7
   ```

   The `llvm.memmove` declaration is one line in the module and is wrapped here only to fit the
   page. It has no `noalias`: its two ranges can overlap (D6.3). No module declares
   `llvm.memcpy` (item 3). The order is: `llvm.memmove.p0.p0.i64`, then `llvm.memset.p0.i64`,
   then the overflow
   family in the order `sadd ssub smul uadd usub umul` and, within each, the widths
   `i8 i16 i32 i64` (item 15), then `llvm.fptosi.sat.i<N>.f32`, `llvm.fptosi.sat.i<N>.f64`,
   `llvm.fptoui.sat.i<N>.f32` and `llvm.fptoui.sat.i<N>.f64` by ascending target width (item
   12), then `llvm.trap` (item 20). The parameter attributes shown are part of the spelling.

   Only referenced declarations are emitted, in a fixed order (D19.5): `extern` C functions in
   first-use order, which is the order of the first call of each in the text of the function
   definitions (`spec/fir.md` 12.5), then the intrinsics in the order of the table above, the
   two groups separated by a blank line. There are two groups and no third: a symbol is declared
   exactly once, and every fort function the module calls, the runtime's included, is defined in
   it. Two modules that declare one C symbol are two fort declarations of one target symbol and
   yield one `declare`, which is why the extern group is keyed by the C name and not by the
   declaration (D9.7, D9.8).

9. **Normalization** (D9.8, D19.2). A narrow value is not widened to 32 bits: an `i8` value has
   type `i8` and its width is in the type. The only extensions the emitter produces are the
   `zeroext` and `signext` attributes of item 7, which make LLVM normalize on both sides of a
   call, the `trunc` and `zext` of `bool`'s value and memory types, and the explicit conversions
   of item 12.

10. **Locals, control flow, evaluation order** (D19.4). Every local, scalar parameter copy and
    compiler temporary is an `alloca` in the entry block, before any other instruction, in
    declaration order; nothing is variable-length. Names are fixed by D19.5, per function and
    reset at each definition: `%t<N>` for an instruction result in emission order, `%L<N>` for a
    block by its FIR block number with FIR block 0 always literally `entry` and the failure blocks
    after the last FIR block (`fir.md` 12.4), `%<ident>.<slot>` for
    a local or parameter slot, `%<ident>.in` for an incoming parameter, `%ret.sret` for an
    aggregate result pointer, and `%tmp<K>` from a third counter for a place the compiler
    invents (an aggregate argument copy, a short-circuit slot). A name that embeds a fort
    identifier always contains a dot and an invented one never does, so a local named `tmp` is
    `%tmp.0` and cannot collide with `%tmp0` (D19.5). In the end state a local that an `&` names
    is in frame storage, and it is no `alloca` (D19.4, D10.9). The compiler implements frame
    storage in a later change. Each byte of the storage of a local holds 0 when its declaration
    runs (D10.1). The compiler writes those bytes into the `alloca` of a named local at each run
    of its declaration: `llvm.memset` over an aggregate, and a store of the zero constant for a
    scalar (`fir.md` 12.2). The entry block stores the zero value into `%result` (`fir.md` 12.1).
    In the end state the same bytes are 0 in frame storage.

    A scalar parameter arrives as `%<name>.in` and is stored into its slot immediately. An
    aggregate parameter is not copied again: its place is the caller-made copy the incoming
    `ptr` designates (item 7), which the callee may write to, since D8.2's by-value rule is
    satisfied by the caller's copy. Control flow is explicit blocks: `if`, `while`,
    `for`, `break` and `continue` become `br`; a fort `switch` on an integer, `char` or enum
    becomes an LLVM `switch` with one case per label and a default block: the `default` clause
    wherever it stands, the continuation when there is none, and, for an enum switch with no
    `default` clause, a failure block calling `std.rt.fail_enum` with the operand
    sign-extended to 64 bits and the enum's name, which is the default D7.7 gives it and which
    neither build mode removes; `&&`, `||` and
    `?:` short-circuit through a stack slot rather than a `phi`; after a terminating statement
    the lowering opens a fresh block for the unreachable statements D14.2 allows. Evaluation
    order needs nothing: LLVM keeps the order of side effects, the lowering orders the calls,
    loads and stores as D6.3 requires, `fd` once (D6.3, D12.2), and the translator keeps that
    order. Deferred statements are already expanded at each exit by the lowering (D7.8,
    `fir.md` 9.5).

11. **SSA discipline** (D19.4). Because every user-visible value lives in an `alloca`, a
    temporary `%tN` is used only in the block that defines it or in a block that block dominates
    (its own check's continuation and failure blocks). The emitter never carries a value across
    a merge point and never builds a `phi`; the optimizer does. This is what satisfies the
    verifier's dominance rule without any analysis in the compiler.

12. **Casts** (D3.14). `trunc`, `zext` and `sext` for integer to integer, widening by the
    source's signedness; `zext i1` for `bool` to integer; `ptrtoint` for pointer to `u64`;
    `inttoptr` only for a `u64`-to-pointer cast in hand-written FIR text, which V4 admits; no fort
    source produces it (D3.14); nothing at all for pointer to pointer and for casts that only
    drop mutability or ownership (D5.4, D17.4); `sitofp` and `uitofp` for integer to float;
    `fptrunc` and `fpext` for float to float; and the saturating intrinsics for float to integer,
    because plain `fptosi` is poison out of range while D3.14 requires truncation toward zero,
    saturation at the target's range, 0 for NaN, and no trap:

    ```llvm
      %t3 = call i32 @llvm.fptosi.sat.i32.f64(double %t2)
    ```

13. **Stack probing** (D10.8). Both targets write `"probe-stack"="inline-asm"` on every fort
    definition.
    The backend establishes a frame larger than a page one page at a time.
    The attribute stays in `-S` IR, so the driver line cannot remove the guarantee.

14. **Checks and failure blocks** (D19.6). Every runtime check computes one `i1` that is true on
    failure and branches with the failure label first:

    ```llvm
      br i1 %t4, label %L1, label %L0
    ```

    `assert` is the one exception: its operand is already the success condition, so it branches
    to the continuation first (D12.2), and the `default` D7.7 gives an enum `switch` is reached
    by that switch's default edge rather than by a branch of its own. The continuation label is
    allocated before the failure label, and failure blocks are emitted after every normal block
    of the function, in ascending label order (D19.5), so the one a `switch` makes is written
    before the bodies of its clauses, whose own checks take larger labels. Each failure block
    holds exactly one call to the section 5.1 entry point, with the check's values,
    `ptr @.file.N` and the `i32` line and column of section 4's position rule, followed by
    `unreachable`; nothing else, because the callee aborts (D11.4). A failure block is the
    emitter's own code and not a call the program wrote, so the call-site trap of D8.5 and D19.7
    does not stand in it; a program that calls an entry point of section 5.1 itself gets that
    trap like any other call to a `noreturn` function (item 20).
    Every `noreturn` entry point of section 5.1 carries
    `#8 = { cold noreturn nounwind "frame-pointer"="all" "probe-stack"="inline-asm" }`.
    The entry points are the `std.rt.fail_*`
    family, `std.rt.panic` and `std.rt.assert_fail`, which the failure blocks call, and
    `std.rt.exit`, which only `std.rt` reaches. `noreturn` is truthful,
    since each is `fn noreturn` in fort and aborts (D8.5), and `cold` lays the block out of line,
    which on an exit path is a layout hint and nothing more. `#8` is `#1` of item 20 plus `cold`,
    since these are fort definitions and carry what every fort definition carries (item 7); the
    emitter gives it to the definitions of the names it knows (section 5.1) and to no other fort
    function. It is a new index rather than the `#2` that used to hold `{ cold noreturn nounwind }`
    on the runtime's C declarations, because those two sets of attributes are not the same and one
    index cannot mean both. No attribute is put on a failure call site.

15. **Integer checks** (D11.1, D11.3). In checked mode one intrinsic per operation, at the
    operand's width:

    ```llvm
      %t2 = call { i32, i1 } @llvm.sadd.with.overflow.i32(i32 %t0, i32 %t1)
      %t3 = extractvalue { i32, i1 } %t2, 0
      %t4 = extractvalue { i32, i1 } %t2, 1
      br i1 %t4, label %L1, label %L0
    ```

    `llvm.sadd`, `llvm.ssub` and `llvm.smul` `.with.overflow.iN` for signed `+ - *`, the
    `llvm.uadd`, `llvm.usub` and `llvm.umul` family for unsigned; unary `-`, `++`, `--` and the
    compound assignments use the same intrinsics (negation is `llvm.ssub.with.overflow.iN(0,
    x)`). Release mode and the wrapping operators `+% -% *%` emit plain `add`, `sub` and `mul`.
    `nsw`, `nuw` and `exact` are never emitted (D16): release mode's wrapping is defined
    behavior, and in checked mode the check has already proved the absence of overflow. No
    float instruction carries a fast-math flag, since floats are IEEE 754 (D6.12, D16).

    A shift count is materialized at 64 bits (`sext` for a signed count type, `zext` for an
    unsigned one) so that a negative count is reported with its signed value, then
    `icmp uge i64 %cnt, <width>` branches to a `std.rt.fail_shift(i64 %cnt, ptr @.str.T, ...)`
    block, where `@.str.T` is the shifted operand's type name; release mode replaces the check
    with `and i64 %cnt, <width - 1>` (D11.1). The count is then truncated to the operand's type
    and the shift is `shl`, `ashr` for a signed operand or `lshr` for an unsigned one (D6.2), so
    a shift never produces poison. Division and remainder, in both modes (D6.13): `icmp eq %d,
    0` branches to `std.rt.fail_div_zero`; for a signed type the conjunction of
    `icmp eq %d, -1` and `icmp eq %n, <MIN>` branches to `std.rt.fail_div_overflow`; then
    `sdiv`, `srem`, `udiv` or `urem`.

16. **Bounds checks** (D6.8, D6.9). These branches apply to checks that remain after proof.
    The index is sign-extended (signed) or zero-extended
    (unsigned) to `i64`, then one `icmp uge i64 %idx, %len` branches to
    `std.rt.fail_bounds(i64 %idx, i64 %len, ...)`, so a negative index fails the same compare.
    Element addressing is `getelementptr inbounds` (item 3):

    ```llvm
      %t2 = getelementptr inbounds [3 x i32], ptr %a.0, i64 0, i64 %t0
      %t5 = getelementptr inbounds i32, ptr %t4, i64 %t3
    ```

    A span expression checks both bounds with one branch (`icmp ugt i64 %hi, %len`,
    `icmp ugt i64 %lo, %hi`, `or i1`) into `std.rt.fail_span(i64 %lo, i64 %hi, i64 %len, ...)`. A
    fixed array's length is an `i64` literal. No option removes these branches (D10.6).

    A null check compares the pointer or the function value with `null` and branches into
    `std.rt.fail_null(i1 zeroext <call>, ...)`, where `<call>` is `true` for a call through a
    function value (D10.5, D10.6, `fir.md` 8). The `bool` carries `zeroext`, as each narrow
    argument does (item 8). Both build modes keep this check for a `MaybeNull` pointer.

    ```llvm
      %t6 = load ptr, ptr %p.1, align 8
      %t7 = icmp eq ptr %t6, null
      br i1 %t7, label %L5, label %L3
    ```

17. **`new` and `del`** (D10.2, D10.3, D17.9).

    ```llvm
      %t0 = call ptr @"std.rt.alloc"(i64 4, i64 1, ptr @.file.0, i32 7, i32 13)
    ```

    `new(T, n)` materializes `n` as `i64` first and, when its fort type is signed, branches on
    `icmp slt i64 %n, 0` to `std.rt.fail_alloc_count(i64 %n, ...)`; it then calls
    `std.rt.alloc(sizeof(T), %n, loc)` and writes the header field by field into the destination
    place (`getelementptr inbounds %fort.span, ptr %d, i32 0, i32 0` for `ptr`, `i32 0, i32 1`
    for `len`). `del(x)` loads the pointer (field 0 for a span or `string`), calls
    `std.rt.release(ptr %p, ptr @.file.0, i32 <line>, i32 <col>)` with the position of the name
    `del` (D11.4) and, on an lvalue operand, zeroes the place: `store ptr null` for a pointer, a
    16-byte `llvm.memset` for a span or `string`. On an rvalue nothing is stored. The runtime makes
    the start test of D10.9 rule 4 inside `release`, so the compiled code has no branch for it.

18. **Ownership** (D17). `own` is erased: same types, same ABI, same normalization, and neither the
    module nor the runtime carries ownership information. `move(lv)` reads the operand's value into
    an intermediate of the emitter's own -- the register a `load` names for a pointer or a `void*`,
    a `%tmpK` slot an `llvm.memmove` fills for a span, a `string` or an owning aggregate -- zeroes
    the operand (`store ptr null` or `llvm.memset`) and only then copies the value on to the
    destination, in both build modes (D17.6). A whole argument temporary can hold a move from
    disjoint storage. Before the translator reuses a call slot early,
    it also proves that the remaining argument evaluation cannot observe its previous contents
    (fir.md 12.1). Without these proofs, a held move uses a separate evaluation slot.
    The translator fills the call slot after all actual arguments have a value.
    A separate intermediate preserves the value when the destination can overlap the source
    (`s = move(s)`, `*p = move(*q)` after
    `del(*p)`, `v[i] = move(v[j])` after `del(v[i])`, D17.11). No store emits an overwrite check.
    The ownership pass proves each store into an `own` reference-typed place at compile time.
    The build-mode pass removes
    its FIR check in every build mode (D17.11, `fir.md` 11). Every mode emits the plain store with
    no temporary. The entry block stores the zero value once into the slot of each local of `own`
    reference type (D19.4, `fir.md` 9.2), because the ownership pass reads that store as the entry
    zeroing of D17.11. `return x` of an `own` local or parameter is the implicit move of D17.5: the
    value is read, the operand is then zeroed the same way, and only then does the function return,
    so a `defer del(x)` above it sees the zero value (D7.8).

19. **Builtins** (D12.2). The print family evaluates `fd` once (`1`, `2`, or the first argument)
    and then each argument left to right, one call per argument (D11.5): `i8 i16 i32 i64`
    sign-extended to `i64` to `std.rt.print_i64`; `u8 u16 u32 u64` zero-extended to `i64` to
    `print_u64`; `f32` and `f64` to `std.rt.print_f32` and `print_f64` (D18.1); `bool`
    passed as it stands to `print_bool`, whose parameter is a fort `bool`; `char` to
    `print_char`; an enum as `i32 %v` and a span of `@.enum.<path.name>` to `print_enum`; a
    pointer, `void*` or function pointer to `print_ptr`; a `string`, a literal too, as one
    `string` argument to `print_str`, by one hidden pointer (D9.9; D6.9: the runtime takes no
    pointer and length pair). Each unqualified name
    here is a function of `std.rt` (section 5.1). `println` and its
    relatives end with `std.rt.print_char(i32 %fd, i8 zeroext 10)`. `assert(cond)` branches to
    a block that calls `std.rt.assert_fail(ptr @.str.N, ptr @.file.N, i32 line, i32 col)` and
    is followed by `unreachable`, in both build modes, where `@.str.N` is the verbatim source
    text of the argument; `panic(msg)` calls `std.rt.panic(ptr, ptr, i32, i32)`, whose first
    `ptr` is the hidden pointer of the `string msg` (D9.9), and is
    followed by `unreachable` (D11.4).

20. **`noreturn`** (D8.5, D19.7). A `noreturn` fort function is
    `define dso_local void @"m.f"(...) #1` with
    `#1 = { noreturn nounwind "frame-pointer"="all" "probe-stack"="inline-asm" }`.
    The block that would fall off the end of its body ends
    with

    ```llvm
      call void @llvm.trap()
      unreachable
    ```

    as does every call site of such a function (D8.5 requires the trap in both places).
    `llvm.trap` is the trap instruction D8.5 asks for, and `unreachable` alone would not be one,
    since LLVM may let control fall through it. Linux x86-64 raises SIGILL with no message.
    Mac arm64 raises SIGTRAP with no message (D11.4).

    `noreturn` is emitted on a fort definition, as `#1` above and as the `#8` of item 14 on the
    runtime's, and never on a declaration of a C function the program wrote with `extern fn`,
    whatever its fort return type. The reason is that the optimizer deletes the trap after a call
    to a function it is told never returns: for a fort definition that is harmless, because the
    trap at the end of the body survives, but an `extern` that returns anyway must still hit a trap
    at the call site (`memory-model.md` 6), which only an unadorned declaration preserves.

21. **Enum tables** (D3.9, D12.2).

    ```llvm
    @.enum.main.color = private unnamed_addr constant [3 x %fort.enum_member]
        [%fort.enum_member { i32 0, ptr @.str.3 },
         %fort.enum_member { i32 5, ptr @.str.4 },
         %fort.enum_member { i32 6, ptr @.str.5 }], align 8
    ```

    The table is one line in the module and is wrapped here only to fit the page, as the
    `llvm.memmove` declaration of item 8 is. One entry per member in declaration order;
    `%fort.enum_member = type { i32, ptr }` has C's 16-byte layout with its 4 bytes of padding, so
    it matches `std.rt`'s `struct enum_member` (section 5.1), which is emitted under this name
    and not as a `%struct.` of its own (item 2). A table is emitted only for an enum
    some `print` of that type reaches.

22. **`main`** (D11.6, D8.6). The compiler emits it in the entry module, and it is the only
    unmangled definition there (D9.7). `@main` is the C entry point the start-up code calls, so it
    takes C's `argc` and `argv` and returns C's `int`; it is a definition of this module like any
    other and carries `dso_local` and `#0` (item 4, item 7). It calls the entry module's `main`
    directly. When that `main` declares the parameter, `@main` passes `ptr %args`, the span it
    built in its own frame. That span is the caller-made copy of item 7, so the callee uses it in
    place and no second copy exists (item 10). The examples below show Linux IR:

    ```llvm
    define dso_local i32 @main(i32 %argc, ptr %argv) #0 {
    entry:
      %args = alloca %fort.span, align 8
      call void @"std.rt.args_init"(i32 %argc, ptr %argv)
      call void @"std.rt.args"(ptr sret(%fort.span) %args)
      %t0 = call i32 @"main.main"(ptr %args)
      call void @"std.rt.shutdown"()
      %t1 = and i32 %t0, 255
      ret i32 %t1
    }
    ```

    When the entry module's `main` takes no parameter, the call passes no argument and the rest
    is the same:

    ```llvm
    define dso_local i32 @main(i32 %argc, ptr %argv) #0 {
    entry:
      %args = alloca %fort.span, align 8
      call void @"std.rt.args_init"(i32 %argc, ptr %argv)
      call void @"std.rt.args"(ptr sret(%fort.span) %args)
      %t0 = call i32 @"main.main"()
      call void @"std.rt.shutdown"()
      %t1 = and i32 %t0, 255
      ret i32 %t1
    }
    ```

    `std.rt.args` returns an aggregate, so it takes the destination as the hidden result pointer
    of item 7, written `sret(%fort.span)` on its own definition.
    The call writes `call void @"std.rt.args"(ptr sret(%fort.span) %args)` on both targets
    (D9.9).
    `args_init` runs first, since `args` hands out what it built. Shutdown runs after the fort
    entry returns. It flushes output before releasing the owning argument header.
    Prove global owners empty after shutdown (D17.20). This adds no instruction or call.
    The `and` is D11.6's `status & 0xFF`.

23. **`-S` and `-c`** (D14.1). `-S` writes the module and stops, so the text above is exactly
    what a user reads; `-c` writes it into the temporary directory and runs `--cc -c` over it
    (section 2). The compiler never writes a `.s` file; `llc` over the `-S` output is how a
    human reads the machine code.

The attribute groups have fixed indices, and only the used ones are emitted, so gaps in the
numbering are normal (D19.5):

- `#0 = { nounwind "frame-pointer"="all" "probe-stack"="inline-asm" }` on every fort definition
  on both targets (item 7), and `#1`, the same set plus `noreturn`, on a `noreturn`
  definition (item 20).
- `#2` is not emitted: it held `{ cold noreturn nounwind }` on the runtime's `_Noreturn` C
  declarations, which item 8 no longer produces. The hand-written modules of 6.1 and 6.2 declare
  what they call and number their own groups (preamble), which is why one of them still shows it.
- `#3 = { nobuiltin }` on every extern call site (item 8).
- `#4 = { nocallback nofree nosync nounwind speculatable willreturn memory(none) }` on the
  overflow intrinsics (item 15) and on `llvm.fptosi.sat` and `llvm.fptoui.sat` (item 12).
- `#5 = { nocallback nofree nounwind willreturn memory(argmem: readwrite) }` on `llvm.memmove`.
- `#6 = { nocallback nofree nounwind willreturn memory(argmem: write) }` on `llvm.memset`.
- `#7 = { cold noreturn nounwind memory(inaccessiblemem: write) }` on `llvm.trap` (item 20).
- `#8 = { cold noreturn nounwind "frame-pointer"="all" "probe-stack"="inline-asm" }`, `#1` plus
  `cold`, on the definitions of the `noreturn` entry points of section 5.1 (item 14).

`mustprogress` is deliberately absent everywhere, from `#4`, `#5` and `#6`, where clang would
print it, and from fort definitions: it licenses the optimizer to delete a loop with no side
effects, and a fort `while (true) { }` must keep running (D8.4 counts it as terminating, and
D14.2 emits no warning about what follows it).

### 6.1 A program without checks

```fort
fn main() i32 { println("hello, world!"); return 0; }
```

in `main.ft` is:

```llvm
target triple = "x86_64-unknown-linux-gnu"

%fort.span = type { ptr, i64 }
%fort.enum_member = type { i32, ptr }

define dso_local void @"std.rt.print_str"(i32 %fd, ptr %s) #0 {
entry:
  %t0 = getelementptr inbounds %fort.span, ptr %s, i32 0, i32 0
  %t1 = load ptr, ptr %t0, align 8
  %t2 = getelementptr inbounds %fort.span, ptr %s, i32 0, i32 1
  %t3 = load i64, ptr %t2, align 8
  %t4 = call i64 @write(i32 %fd, ptr %t1, i64 %t3) #3
  ret void
}

define dso_local void @"std.rt.print_char"(i32 %fd, i8 zeroext %c) #0 {
entry:
  %byte.0 = alloca i8, align 1
  store i8 %c, ptr %byte.0, align 1
  %t0 = call i64 @write(i32 %fd, ptr %byte.0, i64 1) #3
  ret void
}

define dso_local void @"std.rt.args_init"(i32 %argc, ptr %argv) #0 {
entry:
  ret void
}

define dso_local void @"std.rt.args"(ptr sret(%fort.span) %ret.sret) #0 {
entry:
  %t0 = getelementptr inbounds %fort.span, ptr %ret.sret, i32 0, i32 0
  store ptr null, ptr %t0, align 8
  %t1 = getelementptr inbounds %fort.span, ptr %ret.sret, i32 0, i32 1
  store i64 0, ptr %t1, align 8
  ret void
}

define dso_local void @"std.rt.shutdown"() #0 {
entry:
  ret void
}

define dso_local i32 @"main.main"() #0 {
entry:
  %result = alloca i32, align 4
  %tmp0 = alloca %fort.span, align 8
  store i32 0, ptr %result, align 4
  %t0 = getelementptr inbounds %fort.span, ptr %tmp0, i32 0, i32 0
  store ptr @.str.0, ptr %t0, align 8
  %t1 = getelementptr inbounds %fort.span, ptr %tmp0, i32 0, i32 1
  store i64 13, ptr %t1, align 8
  call void @"std.rt.print_str"(i32 1, ptr %tmp0)
  call void @"std.rt.print_char"(i32 1, i8 zeroext 10)
  store i32 0, ptr %result, align 4
  %t2 = load i32, ptr %result, align 4
  ret i32 %t2
}

define dso_local i32 @main(i32 %argc, ptr %argv) #0 {
entry:
  %args = alloca %fort.span, align 8
  call void @"std.rt.args_init"(i32 %argc, ptr %argv)
  call void @"std.rt.args"(ptr sret(%fort.span) %args)
  %t0 = call i32 @"main.main"()
  call void @"std.rt.shutdown"()
  %t1 = and i32 %t0, 255
  ret i32 %t1
}

@.str.0 = private unnamed_addr constant [14 x i8] c"hello, world!\00", align 1

declare i64 @write(i32, ptr, i64) nobuiltin

attributes #0 = { nounwind "frame-pointer"="all" "probe-stack"="inline-asm" }
attributes #3 = { nobuiltin }
```

The module the compiler emits for that program differs from this one in one way, and the way is
the size: it also holds every definition of `std.rt` and of `std.libc`, because every closure
holds the runtime (D9.10, D13.1). The five definitions above stand for them, over the C library's
`write`, so that the example is small enough to read and links on its own. Every
other byte is what the compiler writes: `main.main` and the `main` of item 22, the
quoted dotted names of item 4, the private data of item 5 and the attribute group of item 7.

### 6.2 A program with a check

```fort
fn main() i32 {
    println("before");
    i32[3] a = {};
    i64 mut i = 5;
    return a[i];
}
```

in `abort.ft`, whose module path is therefore `abort` (D9.1) and whose `main` is the symbol
`abort.main` (D9.7), with the `[` of `a[i]` at line 12, column 13, is, on the same terms:

```llvm
target triple = "x86_64-unknown-linux-gnu"

%fort.span = type { ptr, i64 }
%fort.enum_member = type { i32, ptr }

define dso_local void @"std.rt.print_str"(i32 %fd, ptr %s) #0 {
entry:
  %t0 = getelementptr inbounds %fort.span, ptr %s, i32 0, i32 0
  %t1 = load ptr, ptr %t0, align 8
  %t2 = getelementptr inbounds %fort.span, ptr %s, i32 0, i32 1
  %t3 = load i64, ptr %t2, align 8
  %t4 = call i64 @write(i32 %fd, ptr %t1, i64 %t3) #3
  ret void
}

define dso_local void @"std.rt.print_char"(i32 %fd, i8 zeroext %c) #0 {
entry:
  %byte.0 = alloca i8, align 1
  store i8 %c, ptr %byte.0, align 1
  %t0 = call i64 @write(i32 %fd, ptr %byte.0, i64 1) #3
  ret void
}

define dso_local void @"std.rt.args_init"(i32 %argc, ptr %argv) #0 {
entry:
  ret void
}

define dso_local void @"std.rt.args"(ptr sret(%fort.span) %ret.sret) #0 {
entry:
  %t0 = getelementptr inbounds %fort.span, ptr %ret.sret, i32 0, i32 0
  store ptr null, ptr %t0, align 8
  %t1 = getelementptr inbounds %fort.span, ptr %ret.sret, i32 0, i32 1
  store i64 0, ptr %t1, align 8
  ret void
}

define dso_local void @"std.rt.shutdown"() #0 {
entry:
  ret void
}

define dso_local void @"std.rt.fail_bounds"(i64 %i, i64 %n, ptr %f, i32 %l, i32 %c) #8 {
entry:
  %t0 = call i64 @write(i32 2, ptr @.str.1, i64 65) #3
  call void @abort() #3
  call void @llvm.trap()
  unreachable
}

define dso_local i32 @"abort.main"() #0 {
entry:
  %result = alloca i32, align 4
  %a.0 = alloca [3 x i32], align 4
  %i.1 = alloca i64, align 8
  %tmp0 = alloca %fort.span, align 8
  store i32 0, ptr %result, align 4
  %t0 = getelementptr inbounds %fort.span, ptr %tmp0, i32 0, i32 0
  store ptr @.str.0, ptr %t0, align 8
  %t1 = getelementptr inbounds %fort.span, ptr %tmp0, i32 0, i32 1
  store i64 6, ptr %t1, align 8
  call void @"std.rt.print_str"(i32 1, ptr %tmp0)
  call void @"std.rt.print_char"(i32 1, i8 zeroext 10)
  call void @llvm.memset.p0.i64(ptr align 4 %a.0, i8 0, i64 12, i1 false)
  call void @llvm.memset.p0.i64(ptr align 4 %a.0, i8 0, i64 12, i1 false)
  store i64 0, ptr %i.1, align 8
  store i64 5, ptr %i.1, align 8
  %t2 = load i64, ptr %i.1, align 8
  %t3 = icmp uge i64 %t2, 3
  br i1 %t3, label %L2, label %L1

L1:
  %t4 = getelementptr inbounds [3 x i32], ptr %a.0, i64 0, i64 %t2
  %t5 = load i32, ptr %t4, align 4
  store i32 %t5, ptr %result, align 4
  %t6 = load i32, ptr %result, align 4
  ret i32 %t6

L2:
  call void @"std.rt.fail_bounds"(i64 %t2, i64 3, ptr @.file.0, i32 12, i32 13)
  unreachable
}

define dso_local i32 @main(i32 %argc, ptr %argv) #0 {
entry:
  %args = alloca %fort.span, align 8
  call void @"std.rt.args_init"(i32 %argc, ptr %argv)
  call void @"std.rt.args"(ptr sret(%fort.span) %args)
  %t0 = call i32 @"abort.main"()
  call void @"std.rt.shutdown"()
  %t1 = and i32 %t0, 255
  ret i32 %t1
}

@.file.0 = private unnamed_addr constant [9 x i8] c"abort.ft\00", align 1
@.str.0 = private unnamed_addr constant [7 x i8] c"before\00", align 1
@.str.1 = private unnamed_addr constant [66 x i8]
    c"abort.ft:12:13: runtime error: index 5 out of range for length 3\0A\00", align 1

declare void @abort() nobuiltin
declare i64 @write(i32, ptr, i64) nobuiltin

declare void @llvm.memset.p0.i64(ptr nocapture writeonly, i8, i64, i1 immarg) #6
declare void @llvm.trap() #7

attributes #0 = { nounwind "frame-pointer"="all" "probe-stack"="inline-asm" }
attributes #3 = { nobuiltin }
attributes #6 = { nocallback nofree nounwind willreturn memory(argmem: write) }
attributes #7 = { cold noreturn nounwind memory(inaccessiblemem: write) }
attributes #8 = { cold noreturn nounwind "frame-pointer"="all" "probe-stack"="inline-asm" }
```

The `@.str.1` constant is one line in the module and is wrapped here only to fit the page, as the
`llvm.memmove` declaration of item 8 is. The locals are entry-block allocas. The first
`llvm.memset` of `%a.0` and the `store i64 0` into `%i.1` are the zero bytes of each declaration
(D10.1), and the second `llvm.memset` is the initializer `{}`. The `store i32 0` into `%result`
in the entry block, here and in 6.1, is the zero value of the result (`fir.md` 12.1). The bounds
check of item 16 branches to a failure block at the end of the
function, the message of `print_str` is the `string` of the temporary `%tmp0`, which the call
passes by its address (item 7), and `%fort.enum_member` is emitted although nothing uses it
(item 2). The definition of `std.rt.fail_bounds` carries the `#8` of item 14 and ends with
the `llvm.trap` of item 20 after its call to a C function declared `noreturn` nowhere. The
program prints `before`, then `abort.ft:12:13: runtime error: index 5 out of range for length 3`,
and dies with SIGABRT (D11.4).

## 7. Testing

### 7.1 Layout (D14.4)

```sh
test/
  test.h                       C unit-test macros
  common.h                     TEST_UNUSED and shared helpers, provided by the implementation
  <component>_test.c           one C suite per compiler component (lexer_test.c, ...)
  lang/
    run_tests.py               runs every language test below
    xfail.txt                  tests the compiler cannot pass yet
    run/<area>/NNN_name.ft     compile, run, compare
    fail/<area>/NNN_name.ft    must not compile, with annotated errors
    fail/<area>/NNN_name.stderr the golden: the compiler's whole stderr for that test
    run/modules/<name>/main.ft multi-file run test; the directory is the root
    fail/modules/<name>/main.ft multi-file fail test, same rule
    fail/modules/<name>/expected.stderr the golden of that multi-file fail test
    ffi/*.c                    C helpers for `link:` directives
    programs/*.ft              larger programs, treated as run tests
```

`<area>` is one of `lexical constants operators casts mutability declarations control switch
defer functions structs enums arrays spans strings pointers globals builtins errors modes modules
ffi stdlib ownership`: `errors` holds the `abort` tests of the runtime checks, `modes` the
`--release` tests, `stdlib` the tests of the standard library once it exists, and `ownership` the
run tests of `own`, `move`, lending and `del` and the fail tests of every rule of D17, the
overwrite check of D17.11 included. `NNN` is a three-digit sequence number and `name` a short
snake-case description. Paths in `link:` are relative to `test/lang/`.

### 7.2 Directives (D14.5)

All directives are `//!` lines at the top of the file, except `error`, which annotates a line:

| Directive                       | Meaning                                                  |
|---------------------------------|----------------------------------------------------------|
| `//! run` or `//! fail`         | required, first line                                     |
| `//! flags: --release`          | extra compiler flags                                     |
| `//! args: a b c`               | program arguments, split on spaces                       |
| `//! link: ffi/helpers.c`       | C helper to link, relative to `test/lang`; repeatable    |
| `//! stdin:` then `//< ` lines  | standard input, one line per `//< ` line                 |
| `//! stdout:` then `//| ` lines | expected stdout, compared exactly, trailing spaces included |
| `//! exit: N`                   | expected exit status, default 0                          |
| `//! abort`                     | expect termination by SIGABRT                            |
| `//! signal: NAME`              | expect termination by that signal                        |
| `//! stderr: <substring>`       | `<substring>` must appear in stderr; repeatable          |
| `//! stdout-<os>:` then `//| ` lines | expected stdout when the harness runs for `<os>`      |
| `//! exit-<os>: N`              | expected exit status when the harness runs for `<os>`    |
| `//! abort-<os>`                | expect SIGABRT when the harness runs for `<os>`          |
| `//! signal-<os>: NAME`         | expect that signal when the harness runs for `<os>`      |
| `//! stderr-<os>: <substring>`  | in stderr when the harness runs for `<os>`; repeatable   |
| `//! error: <substring>`        | `fail` tests only, at the end of the offending line      |
| `//! error-any: <substring>`    | `fail` tests only, at the top                            |

The expected output is each `//| ` line's text after the marker followed by a newline; a bare
`//|` is an empty line. Output without a final newline cannot be expressed, so tests end their
output with `println`. Every `stderr:` substring must appear in stderr.

`<os>` is a `$cfg(target_os)` value, `linux` or `macos`. A target form states the expectation
of one OS where the two targets differ: a trap is SIGILL on x86-64 and SIGTRAP on arm64, and an
import `$cfg(target_os)` selects prints another value. The plain form stays the expectation of
every other OS, so a reader sees both in the header. A target form without its plain form is a
lint error; for `exit-<os>`, `abort-<os>` and `signal-<os>` any plain outcome serves. The rules
of a plain directive hold for its target form: it appears at most once (`stderr-<os>` repeats),
and the three outcome forms of one OS are mutually exclusive. `stderr-<os>` replaces every
plain `stderr:`, and an outcome form replaces the plain outcome whole.

In a `fail` test every `//! error:` line must produce a diagnostic on that line containing the
substring, and no unannotated diagnostic may occur; `//! error-any:` requires some diagnostic to
contain the substring and is for errors without a useful line, such as circular imports.

Every `fail` test also has a golden, which is not a directive (D14.5): `NNN_name.stderr` beside
`NNN_name.ft`, or `expected.stderr` in the directory of a directory test. The golden holds the
compiler's whole stderr for the test, the rendered lines of section 4 included, and the harness
compares it byte for byte after two normalizations, because both directories differ between
machines. The `--std-dir` prefix of a path becomes `<std>`. The absolute path of the corpus root
becomes `<root>`: a test path is relative, because the compiler runs in `test/lang` (D14.4), but
a module's identity is its real path, so a message about two names for one file quotes the root
in full. The annotations stay: an `error:` says at the line what the test is about, and the
golden pins the rendering.

### 7.3 What the harness does

`test/lang/run_tests.py [options] [filter...]` (Python 3, standard library only) runs the
compiler named by `--fort` (default `$FORT`, else `build/<Host>/debug/fort`, `<Host>` being `Linux`
or `Darwin`) with `--std-dir` from `--std-dir` (default `$FORT_STD_DIR`, else `std` beside the
compiler) and `--cc` from `--cc` (default `clang`, which must be a clang as `--cc` is, D14.1).
`--target` (default `x86_64-linux-gnu`) is the triple the harness passes to `--cc` as
`--target=<triple>` when it links a test's C helpers itself. `--verify-ir` runs `fort -S -o prog.ll
<test>` for every test whose compilation succeeds and verifies the module with `<opt> -passes=verify
-disable-output` (D19.1); `--opt` names that program (default `opt-18`). A module the verifier
rejects is a FAIL; an `opt` that cannot be launched, times out or dies by a signal is an ERROR, like
a compiler exit 2 (D14.1). A module that the verifier accepts and that calls or declares
`llvm.memcpy` is a FAIL too: each copy of an aggregate is `llvm.memmove` (D19.3).
`--runner` names a command that runs the programs when binfmt does not,
`-j` the number of parallel tests, `--timeout` the seconds per step, `-v` prints the commands and
outputs of failures and `--keep` keeps the temporary directories. The
compiler runs with `test/lang` as its working directory (D14.4). Each test uses a fresh
temporary directory as `TMPDIR`, sets `LC_ALL=C`, and disables core dumps.
The `--target` triple names the target OS: `arm64-apple-macosxM.m.p` with three ASCII numeric
parts is `macos`, and every other string is `linux`. The harness applies the `-<os>` directives
of that OS (7.2) and sets `QEMU_LD_PREFIX` for `linux` unless it inherits a value; for `macos`
it removes the variable:

| Directive    | Harness action                                                              |
|--------------|-----------------------------------------------------------------------------|
| `run`        | `fort <flags> -o prog <test>` must exit 0; run `prog`; compare its output    |
| `fail`       | `fort <flags> -o prog <test>` must exit 1 with only annotated errors        |
| (golden)     | the compiler's stderr of a `fail` test must equal its golden (7.2)          |
| `flags:`     | appended to the `fort` command line                                         |
| `args:`      | appended to the program's command line                                      |
| `link:`      | `fort -c`, then `cc -o prog prog.o <helpers>`                               |
| `stdin:`     | the `//< ` lines, each with a newline, are the program's stdin; else empty   |
| `stdout:`    | the program's stdout must equal the `//| ` lines; with no directive, empty   |
| `exit:`      | the program's exit status must equal `N`                                    |
| `abort`      | the program must die with SIGABRT (status 134 from the shell)               |
| `signal:`    | the program must die with `SIG<NAME>`, one of the six names below           |
| `stderr:`    | each substring must occur in the program's (`run`) or compiler's (`fail`) stderr |
| `error:`     | an `error:` line with that file and line must contain the substring         |
| `error-any:` | some `error:` line must contain the substring                               |

`<test>` is the test file, or `main.ft` in a multi-file test; `-o` names a file in the temporary
directory even for a `fail` test, so a compiler that wrongly succeeds never writes `a.out` into
`test/lang`. `//! abort` is the spelling for SIGABRT and `//! signal:` covers the rest: its text is
a signal's POSIX name without the `SIG` prefix, one of `ABRT`, `BUS`, `FPE`, `ILL`, `SEGV` and
`TRAP` (`signal: ABRT` says what `abort` says). Any other name, and a number, is a lint error, since
the set is normative here rather than whatever the machine running the harness happens to define.
`exit:`, `abort` and `signal:` state one outcome between them and are mutually exclusive. Before the
`stderr:` substrings of a `run` test are looked for, the lines qemu-user adds when a signal kills
the program (`qemu: uncaught target signal 6 (Abort) - core dumped`) are dropped, since native
execution prints nothing there; that holds for every signal, so a `signal:` test compares the
program's own stderr and not qemu's note. For `error:` the harness also fails the test when the
compiler reports an `error:` for a line that carries no annotation; a diagnostic matched by an
`error-any:` counts as annotated, and further diagnostics on an annotated line are accepted. In
multi-file tests, directives are read from `main.ft`, `//! error:` annotations from every `.ft` file
in the directory (D14.4), and no `-I` is passed because the directory is the root (D9.2). A compiler
exit status other than 0 or 1 (2 is a usage, toolchain or internal error, D14.1), a compiler crash,
a compiler timeout, a failure of the harness's own `link:` step and a program that cannot be started
are `ERROR`, not a verdict about the test; a program that times out is a `FAIL`.

The harness takes the lines that start with a byte other than a space as the header lines of
section 4 and matches its patterns against those lines alone, so a rendered source line is never
read as a diagnostic. That holds because no path of the corpus starts with a space. A `fail`
test whose golden is missing is a `FAIL`, and a `FAIL` that names a golden names its first
differing line with both spellings. `--bless` writes the golden of each
selected `fail` test from the compiler's stderr, normalized as in 7.2, and then judges the test
against it. A compiler step that is an `ERROR` writes no golden. A reviewer reads the diff of the
goldens as part of the change. `--bless` does not combine with `--check-json`.

One expectation file beside the harness lists path prefixes of tests (relative to `test/lang`,
`#` comments allowed). `xfail.txt` names the tests the compiler cannot pass yet. A listed test
that fails or errors is `XFAIL`, a listed test that passes is `XPASS` and fails the run, so the
list shrinks in the commit that makes tests pass. `--xfail` names another list.
`--no-xfail` ignores the list.

The C compiler is frozen against general language work. It changes only for a specified C defect
or to keep the native C-to-bootstrap-1 edge working on a supported host. Product tests do not run
the C compiler (T-046, T-160).

The harness prints one `PASS`, `FAIL`, `XFAIL`, `XPASS` or `ERROR` line per test with the
reason where there is one, then a summary, and exits with 1 if any test is `FAIL`, `XPASS` or
`ERROR`; each `filter` selects the tests whose path contains it. `--list` prints the selected
tests and their count. `--lint` validates the corpus without a compiler and fails on: a first
line other than `//! run` or `//! fail` or one that does not match the directory; an unknown,
malformed, duplicated or empty directive; a `signal:` naming none of the six signals above;
two of `exit`, `abort` and `signal` together; a run-only directive in
a `fail` test or `error`/`error-any` in a `run` test; a `link:` file that does not exist; a
`//<` or `//|` not followed by a space or outside its block; a directive after the header or in
a sibling module; a `fail` test with neither `error:` nor `error-any:`; a golden with no test
beside it and a golden beside a `run` test; an unknown area, a badly named test, a stray file,
a directory test outside `modules`, and a gap or duplicate in the `NNN` numbering of an area;
and an expectation-list entry that matches no test. A run performs the same checks first and
stops when they fail, and fails when the filters select no test.

### 7.4 Examples

The examples are abbreviated; the seed corpus holds full versions in the areas named. A run
test under `test/lang/run/arrays/`:

```fort
//! run
//! stdout:
//| 3 2
fn main() i32 {
    i32[3] a = {1, 2, 3};
    println(a[2], " ", a[1]);
    return 0;
}
```

A fail test, `test/lang/fail/mutability/001_assign_immutable.ft`:

```fort
//! fail
fn main() i32 {
    i32 x = 1;
    x = 2;                       //! error: immutable
    return x;
}
```

An abort test with `stderr:` under `test/lang/run/errors/`; `before` is flushed by the failure
path (D11.4):

```fort
//! run
//! args: abcde
//! abort
//! stderr: runtime error: index 5 out of range for length 3
//! stdout:
//| before
fn main(string@ args) i32 {
    i32 mut@ own xs = new(i32, 3);
    defer del(xs);
    println("before");
    xs[args[1].len] = 1;
    return 0;
}
```

An ownership fail test under `test/lang/fail/ownership/`, one annotated line per rule (D17.5,
D17.8, D17.9):

```fort
//! fail
struct node { i32 v; }

fn main() i32 {
    node mut* own a = new(node);
    node mut* own b = a;         //! error: move
    node mut* c = new(node);     //! error: would leak
    node* view = a;
    del(view);                   //! error: own
    del(a);
    return 0;
}
```

A multi-file test, `test/lang/run/modules/<name>/main.ft` with `util.ft` beside it:

```fort
//! run
//! stdout:
//| 7
import util;
import util.twice;

fn main() i32 {
    println(util.inc(twice(3)));
    return 0;
}
```

```fort
// util.ft
fn twice(i32 x) i32 {
    return x * 2;
}

fn inc(i32 x) i32 {
    return x + 1;
}
```

A release-mode test under `test/lang/run/modes/` uses the length of a program argument.
Its checked-mode twin keeps the argument. It replaces the flag and expected stdout with
`//! abort` and `//! stderr: runtime error: integer overflow`.

```fort
//! run
//! args: x
//! flags: --release
//! stdout:
//| -2147483648
fn main(string@ args) i32 {
    i32 mut x = 2147483647;
    x += cast(args[1].len, i32);
    println(x);
    return 0;
}
```

An FFI test under `test/lang/run/ffi/`, with its helper in `test/lang/ffi/helpers.c`:

```fort
//! run
//! link: ffi/helpers.c
//! stdout:
//| 12
import extern;

// C: helper_add, test/lang/ffi/helpers.c. Gives back a plus b.
// gives: nothing. writes: nothing. keeps: nothing. calls: nothing. frees: nothing.
extern fn helper_add(i32 a, i32 b) i32;

// C call helper_add: no pointer argument.
fn main() i32 {
    println(helper_add(5, 7));
    return 0;
}
```

The test module writes `import extern;`, because only a trusted module declares or calls an
`extern fn`, and each declaration and each call has a row (D9.8).

```c
int32_t helper_add(int32_t a, int32_t b) { return a + b; }
```

`args:` and `exit:` are exercised by a `main(string@ args)` that returns `cast(args.len, i32)`
under `//! args: one two` and `//! exit: 3`.

### 7.5 Compiler unit tests in C

Each `bootstrap0/test/<component>_test.c` is one suite built against the compiler's sources and
`test.h`: tests are defined with `TEST(name, body)`, registered with `TEST_RUN`, and the suite exits
through `TEST_EXIT` with status 0 (ok), 1 (a failed assertion) or 2 (a test error). The first
command-line argument, when present, is a name prefix selecting tests. `TEST_ASSERT_*` macros log
file, line, expression, actual and expected values and return `TEST_RESULT_FAIL`. A body is one
macro argument, so a comma outside parentheses inside it must be parenthesized.

```c
#include "test.h"
#include "lexer.h"

TEST(lexes_hex_literal, {
    lexer_t lx;
    lexer_init(&lx, "0x7F");
    token_t t = lexer_next(&lx);
    TEST_ASSERT_EQ_INT32(t.kind, TOK_INT);
    TEST_ASSERT_EQ_INT64(t.value, 127);
})

int main(int argc, char** argv) {
    TEST_INIT("lexer", argc, argv);
    TEST_RUN(lexes_hex_literal);
    TEST_EXIT();
}
```

The names `lexer_t`, `lexer_init`, `lexer_next`, `token_t` and `TOK_INT` are chosen in the
implementation phase (section 8). Unit tests cover what language tests cannot observe directly:
the token stream, the parser's speculative rewinds, constant folding at the edges of the
`[-2^63, 2^64 - 1]` range (D4.4), the mutability-drop check (D5.4) and option parsing.

### 7.6 Coverage target (D14.6)

The corpus aims at more than two lines of test for each line of source (`agents/lines.py`): `wc -l`
over `bootstrap0/test/*.c`, `bootstrap0/test/common/*.h`, `test/**/*.ft` and `test/lang/ffi/*.c`
against `wc -l` over `bootstrap0/src/*.c`, `bootstrap0/src/*.h`, `src/fort/*.ft` and `std/*.ft`, the
runtime among them (D13.1). The standard library is source and not test (D14.6): it is code the
project ships, and the tests that exercise it are `test/lang/run/stdlib`. The seed tests of the
design phase establish the format with one example per area; the full corpus is sized as follows,
in files:

| Area                    | run | fail |
|-------------------------|-----|------|
| lexer and literals      | 30  | 30   |
| operators and constants | 50  | 35   |
| casts                   | 25  | 20   |
| mutability              | 20  | 40   |
| control flow            | 45  | 25   |
| functions               | 30  | 25   |
| structs                 | 30  | 20   |
| enums                   | 20  | 15   |
| arrays                  | 30  | 15   |
| spans and `new`/`del`   | 35  | 20   |
| strings                 | 30  | 10   |
| pointers                | 25  | 20   |
| defer                   | 20  | 10   |
| modules                 | 30  | 30   |
| FFI                     | 20  | 10   |
| globals                 | 15  | 10   |
| builtins                | 30  | 10   |
| stdlib                  | 45  | 5    |
| ownership               | 15  | 20   |
| programs                | 20  | 0    |
| total                   | 565 | 370  |

Every operator, keyword and builtin appears in at least one run test and, where it can be
misused, one fail test (decisions.md checklist). Every runtime check has an `abort` test in
checked mode and, for the checks that release mode removes, a release-mode twin.

## 8. Compiler architecture sketch

This section is not normative. It records the intended shape so that the other sections are
implementable; the design is to be planned in the implementation phase.

- **Language and dependencies.** C11, POSIX, no external libraries; one binary `fort`. The
  repository holds `src/` (compiler), `std/*.ft` (standard library, the runtime `std.rt`
  included), `test/` (section 7) and a build script producing `build/fort` and `build/std/` with
  the library sources.
- **The chain that builds the compiler** (D14.7). CMake detects Linux or Darwin from the host
  operating system. It rejects cross compilation and all other systems. The C compiler builds
  `bootstrap-1` for that host. Each source pin builds the next pin. The last pin builds HEAD.
  `tools/bootstrap.ref`
  holds the ordered, gap-free list of full commit SHAs. CMake validates and owns this graph. A
  graph does not call a shell script to read the list or select a predecessor. A shallow clone that
  lacks
  a listed commit cannot bootstrap. `FORT_STAGE1_COMPILER` skips the list and builds HEAD directly.
  `FORT_ENABLE_BOOTSTRAP0=OFF` requires this external compiler. Add a pin only when the current last
  pin cannot build a required later revision. A new pin must build with its predecessor and build
  its successor. Both builds must pass on both supported host systems before the pin enters the
  list. The C unit suites test the C implementation. Product tests use the current compiler and
  current standard library. A successful native build proves the C-to-bootstrap-1 edge.
  External-stage1 mode registers no bootstrap tests. The project does not maintain C-to-fort parity.
- **Driver.** Parses options (section 1), owns the module table keyed by real path, runs the
  passes below, invokes `--cc` over the emitted module (D14.3) and maps failures to exit
  statuses.
- **Lexer.** A complete token array per file (kind, position, literal value) applying D2; the
  array makes each speculative parse of `grammar.md` section 7 a saved and restored index.
- **Parser.** Recursive descent over the token array, one AST per module, with the nesting
  limit of D2.11; imports go back to the driver, which loads modules until the closure is
  complete and acyclic.
- **Checker.** Two-phase top-level resolution per D7.10: phase one enters every module-level
  name; phase two resolves types, signatures, constant values and struct sizes lazily with cycle
  detection, so declaration order never matters; then each body is checked against D3 to D8 and
  D17 (including unused level-0 `mut` across `$if` branches and constant index/span checks on
  fixed arrays, string literals, `{}`, and constant `new(T, K)`) and the AST is annotated with
  types, constant values, lvalue mutability, resolved symbols and overwrite targets.
- **Codegen.** Lower each body to FIR and expand deferred statements (D7.8, D19.8).
  Verify the unit. Solve summaries before final ownership, null and bounds diagnostics.
  Mark proved checks. Apply the build-mode pass, verify again and translate to a single
  LLVM IR module (section 6, D19.1). The translator uses neither libLLVM nor register
  allocation. Section 12 of `fir.md` defines local and temporary storage. Unsupported
  lowering is a compile error (`fir.md` 9.8).
- **Memory.** Arenas per compilation; nothing is freed before exit.

## 9. Editor support

An editor asks the compiler two questions about a saved file: what is wrong with it, and what
does this name mean. Section 4.1 answers the first; the identifier index below answers the second.
Both are one batch run of `fort`, and the check mode is the compiler's whole editor interface: it
never grows a server (D20).

### 9.1 The identifier index (D20.3)

`fort --index entry.ft` runs the check mode and fills the document's `"symbols"` array with one
record per identifier occurrence the checker resolved, in every module of the closure that was
checked. `--index` implies `--check` and `--json`, so the option is the whole command line an
editor needs; without it `"symbols"` is the empty array.

```json
{"file": "main.ft", "line": 7, "col": 16, "end_line": 7, "end_col": 19,
 "name": "add", "kind": "fn", "type": "fn (i32, i32) i32", "is_decl": false,
 "decl": {"file": "mathx.ft", "line": 12, "col": 8, "end_line": 12, "end_col": 11}}
```

- The record's own range is the range of that one name token, never the construct's first token
  (D20.4): the range of `add` in `mathx.add(1, 2)` covers `add` alone, so an editor underlines the
  name the reader pointed at. Positions are the 1-based byte columns of section 4, the end
  exclusive; converting them to UTF-16 code units is the client's job, as it is for a diagnostic.
- `"name"` is the identifier as it is spelled at that occurrence, so an `as` alias reads as the
  alias and the declaration it binds reads as its own name (D9.3).
- `"kind"` is what the name denotes, spelled as a diagnostic spells it: `module`, `fn`,
  `extern fn`, `struct`, `enum`, `enum member`, `field`, `constant`, `global`, `local`, `parameter`
  or `builtin` (D7.9, D7.10, D3.9, D12.2).
- `"type"` is the declaration's type as a declaration spells it, the `mut` of level 0 included
  (D5.2, D5.3): `i32`, `i32 mut* own`, `fn (i32, i32) i32`. It is the empty string for a name that
  denotes no value type, which is a module, a struct name, an enum name and a builtin, and `null`
  when the declaration failed to check, which a client renders as unknown: the type it has is the
  poison of section 4 and says nothing a reader wants (D20.3).
- `"is_decl"` is true on the occurrence that declares the name in this file and false on every use
  of it, and `"decl"` is the range of the declaring name token: for a declaration, its own range.
  An `as` alias declares its name in the importing module (D9.3), so it is the one record with
  `"is_decl"` true whose `"decl"` lies elsewhere: going to the definition of `double` in
  `import util.twice as double;` lands on `twice`, while the alias is still the anchor a rename of
  `double` in this file starts from. An import without an alias introduces the name its declaration
  already has, so its occurrence is a use.
- `"decl"` is `null` for a builtin, which no source declares (D12.2), and the empty range at 1:1 of
  the module's file for a module, which a file declares and which has no name token (D9.1), so
  jumping to the definition of `mathx` in `mathx.add(1, 2)` opens `mathx.ft` at the top rather than
  reading as a builtin's nothing to jump to. No record is therefore a module's declaration, and a
  module has no rename anchor.
- Records are ordered by file, an imported module before its importers (D9.10), and within a file
  by the start of the occurrence, so a client may bisect the records of a file by position.
- A name the checker could not resolve carries no record, and a file that did not parse
  contributes none, so a file with errors still indexes everything that resolved. A construct with
  no name token of its own carries none either, and neither does a segment of an import path
  before its last: those name search directories, not modules (D9.2, D9.3). The pseudo-fields
  `.len` and `.ptr` carry none: they are a property of the type and not a declaration of any
  module (D3.4, D3.5, D3.7).
- Every record repeats the type and the declaration range of the name it resolves, so a client
  answers hover and go-to-definition from the record under the cursor alone.
- A conditional import contributes records only from its selected branch. An inactive import adds
  no module record, binding record, declaration record, or use record. Both branches remain in the
  syntax tree (D21.3).

### 9.2 What an editor does with it

The index is a batch answer about the file as it was saved, which is what an editor built on
`--index` can promise: it publishes the diagnostics of `"files"`, clearing the files that no longer
have any, and serves hover and definition from the records of the last run whose closure contained
the file. `"files"` is the set a client may clear, not the set it publishes: every entry of
`"diagnostics"` is published whether or not its file is listed, since an error about a file
the compiler never read names a file that `"files"` cannot hold (section 4.1, D20.2) -- with the
one exception that a client which cannot open a file may drop that file's diagnostics, there being
nothing to show them against. Between two saves the answers are stale, and a client says so rather
than guessing. The VS Code extension in `editors/vscode` is the client this repository ships, and
it takes the smaller half of this: `--check --json` and the diagnostics alone, with no index, no
hover and no definition (T-089). It is also the instance of that exception: it runs the compiler in
the development VM and shows the answers on the host, so a diagnostic whose file lies outside the
workspace folder -- the standard library, read from the compiler's own directory in the guest --
names a file the editor cannot open, and it is dropped rather than published against a path that
resolves to nothing. `editors/README.md` is its install guide and its list of limitations.

## 10. Not in v1

Deferred by D15 and the design reviews: debugger support (no DWARF, no `!dbg` metadata; the
frame pointer of section 6 item 7 and the symbol names are what a debugger gets), an optimizer
of the compiler's own and `-O` options on `fort`'s command line (`--cc` optimizes the module at
`-O1`, or `-O2` under `--release`, D14.3), building the module through the LLVM C API in process
(D15), warnings, a package manager, a build of a used library by the build that uses it (D9.11
builds one unit in each invocation), optimization across the units of a library build, documentation
generation, cross-target objects and links, any target beyond Linux x86-64 and Mac arm64,
`--help` text beyond the
usage line, and conditional compilation. The idioms that replace the deferred language features
are listed with each item in D15.
