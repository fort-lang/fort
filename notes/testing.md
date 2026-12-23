# fort testing: how a test is written and how a change is judged

This document holds every fact about the test corpora and the merge gate: what each suite is, how
to write one, what each oracle can see, and what it cannot see. `spec/toolchain.md` 7 specifies
the language test format and wins over this file; `spec/decisions.md` and `spec/grammar.md` win
over both (D1.2).

T-098 created the headings below. T-099 moved into them the test half of the `## Build and test`
section of `AGENTS.md`, and the test bullets of its `## Technical Standards` section with it, one
bullet at a time and without a rewrite.

## 1. The merge gate

- **The development targets** (2026-09-26; `cmake/dev_targets.cmake`). The build has two
  components: `fort` (the compiler, the standard library, the language server and the editor
  extension; the language server imports the compiler's modules, so one component holds both)
  and `bootstrap0` (the C bootstrap compiler). Each has six steps: `format` and `format-check`
  (clang-format over its C sources), `lint` (clang-tidy for `bootstrap0`; `tools/fort_lint.py`
  for `fort`), `unit` and `integration` (its ctests with that label), and `check`, which runs
  `format-check`, `lint`, `unit` and `integration` and stops at the first failure. The fort
  targets carry the step's name (`check`); `bootstrap0/CMakeLists.txt` defines `bootstrap0-<step>`,
  whose ctest runs over `build/<Host>/<preset>/bootstrap` and so sees bootstrap0's tests alone; and
  `<step>-all` runs the step for both components. Each test carries one component label,
  `bootstrap0`, `fort` or `lsp`, and a new test must carry one too. The targets select by
  component and step (`ctest -L '^(fort|lsp)$' -L '^unit$'`; repeated `-L` options select the
  tests that match all of them), and so does CI (T-261). The label `lsp` holds the language
  server's tests, `lsp-modules` (`test/lsp`) and `lsp-binary`, so a CI step runs them apart from
  the compiler's (T-264). Unit:
  `test/fort` (`fort-modules-1-of-2` and `fort-modules-2-of-2`, and `fort-modules-shards`, which
  holds the parts against the whole list), `test/lsp` (`lsp-modules`), `test/fir` (`fir` and
  `fir-run-tests`), `long-imports` (`tools/long_imports.py --check`, which fails on a short
  import of a compiler module), `long_imports_selftest` and `lang_harness_selftest` (the tool
  and the `--use` and `--cache-dir` options of `run_tests.py`), `highlight_selftest`,
  `extension_selftest`, `fort_lint_std` (`tools/fort_lint.py` over one module of `std/` and over
  the modules of both targets), `fort_lint_rows` (`test/fort_lint_rows_test.py`: each rule of the
  lint on the audit rows of D9.8, and the boundary functions of the lint against the ones that the
  compiler refuses, over a module of each parameter type and over the `std` of the build),
  `panic_coverage`, `panic_coverage_selftest`, `typed_pins_selftest` (`tools/typed_pins.py`) and one
  `mutation_anchors_<table>` test for each table in `tools/mutations`, the three `mutate_`
  tests of `--check` over the fixture `test/mutate/strict_table.json`, and `drop-fields`
  (`test/drop_fields_test.py`: no function of src/fort, src/lsp, std, test/fort, test/lsp or
  test/library dels the storage below a field or an element of a span whose type has a value drop,
  with a control tree), and `runtime-table` (`test/runtime_table_test.py`: each runtime entry that
  `fir_llvm.ft` and `gen.ft` call has the name, the parameter types, the result type and the
  `noreturn` state of its definition in `std/rt.ft`, with a control tree; census row E48);
  the 71 bootstrap0 C suites. Integration: the corpus (`lang`, `lang-json`), `fir-run`,
  `library-interface`, `library-artifact`, `library-use`, `library-cache`, `fixpoint`,
  `leak-sites`, `ir-flags` (6 below), `null-split` (`test/null_split_test.py`), `tty`,
  `stack_depth` and `lsp-binary`; bootstrap0 has none,
  since building bootstrap-1 proves the C compiler. `leak-sites` (`test/leak_sites_test.py`) runs
  `--leak-report` on both targets over each suite of test/fort and test/lsp, a program that imports
  each module of test/fort/support, each program of test/library and each entry of test/lang. It
  holds each run at no error (a fail entry of test/lang excepted), each line of a report at a known
  form, the sites of part 2 of the leak rule in the test trees at its list, and a control program at
  one site. Part 1 is a compile error on the owner locals and on the owning aggregate locals, so a
  drop of a support module that misses a release leaves an error at its exit, which the test reads
  also in a module that no suite imports. It replaced nine ctests of the report of the owning
  aggregate locals, one for each test tree, and `aggregate-sites`, which held that report in
  src/fort, src/lsp and std. Those three trees take the error from other steps: the last pin builds
  src/fort and has no such error, so `fixpoint`, whose stage3 the compiler of HEAD builds, holds
  src/fort, and so does `leak-sites` through each suite that imports a module of src/fort; the build
  of `fort-lsp` with the compiler of HEAD holds src/lsp; and each test build holds the std modules
  that it imports. The label `libraries` holds `library-compiler` and `fort-modules-libraries`,
  which carry no step label, so `unit` and `integration` leave them out. CI runs them twice
  (`notes/environment.md` 7). `stack_depth` gives each compiler of the build a 1 MB stack and a
  type of 254 nested groups (D2.11). Before the checkers kept their suffixes on a stack of their
  own, that type needed 1792 KB in a darwin debug build. The unit tests of the tools
  (`lang_selftest`, `fort_lint_selftest`, `mutate_selftest`) went on 2026-09-26. On linux each
  target runs as `tools/vm <target>`.
- **Ownership inventory**. The `ownership-inventory` integration test compares test inputs
  and expected results with `test/ownership_inventory.txt`. It records the suites in
  `test/fort/owner`, the fixtures in `test/ownership_proof` and the overwrite oracle cases.
  It also records generator seeds, expected verdicts, failure events and mutation keys.
  The suites run the checks. A matching inventory alone cannot establish a verdict.
  In mixed suites, matches on names, calls, embedded programs and diagnostics give additional
  coverage. These matches can miss cases or include unrelated code. An import records a
  dependency. It does not identify which tests exercise an ownership rule.
  The `ownership-inventory-probes` unit test changes temporary copies of selected inputs.
  It checks which edits must change the inventory and which must leave it unchanged.
  Before you update the baseline, run `python3 -B test/ownership_inventory_test.py --list`
  and review the added and removed records.
- **GitHub PR CI supplies the merge gate** (2026-10-01; T-306).
  `.github/workflows/ci.yml` runs on PRs against the repository.
  The gate `ci-status` requires `bootstrap0`, `fort` and `darwin` to pass.
  Darwin requires the hosted matrix or the selected reporter's success on the tested SHA.
  The status context `fort/darwin/<run>/<attempt>` isolates retries. A failed or expired
  private claim fails Darwin. Only an unclaimed run can fall back to hosted macOS.
  Read those workflows for the current OS, sanitizer, format, lint, test, and fixpoint matrices.
  Record the PR head SHA and the tested revision. PR CI can test a generated merge revision.
  Record run URLs, job conclusions, and relevant test counts in the ticket.
  A missing, pending, cancelled, or failed required result does not pass the gate.
  Local tests provide development evidence. They do not replace PR CI.
  `AGENTS.md` defines the review, branch-update, and GitHub merge procedure.
- The local `gate` target remains available for diagnosis. It is not a merge requirement.
  It runs `check-all`, then the configure, build, and test steps for `asan-debug` and `ubsan-debug`.
  Run `tools/vm gate` in the VM, or build the `gate` target of the `debug` preset on Darwin.
  **Never kill a guest process by pattern.** The VM is shared by every worktree, so
  `tools/vm run 'pkill -f ctest'` or `pkill -f run_tests.py` ends the runs of the other agents as
  well, and each of them reads the kill as a test failure in their own branch. T-043 did it to
  stop its own gate and had to report the damage it could not undo. To stop a run of your own,
  send TERM to the pid the shell gave you (`tools/vm gate > build/gate.log 2>&1 & pid=$!`, then
  `kill -TERM "$pid"`); never `pkill -f 'tools/vm gate'`, which also matches every waiter that
  quotes the command, and never INT, which a backgrounded script cannot trap (T-113). Since T-113
  the gate ends its guest step within a second of the TERM and releases its hold on the worktree.
  What a kill does **not** do is stop a ninja already running in the guest: `ssh -T` allocates no
  pty, so the guest command gets no `SIGHUP` when the connection drops. A leftover build is made
  harmless by the hold rather than prevented; `notes/environment.md` 1 says how to find one.
  **One worktree has one `build/<Host>/<preset>`, so two gates in it collide** and the collision
  reads as a test failure rather than as contention: two ninja processes drive the same directory,
  one rewrites an object the other is linking, and the tail of the log names whichever test lost.
  The worktree belongs to whoever holds the ticket until they hand it back, so a coordinator
  re-gates only after the implementor has reported, never beside it (T-087, where a coordinator gate
  and an implementor gate ran together and the exit 1 was the collision). Two other readings cost
  the same hour there and are worth knowing as shapes: a `tail` of a log file the run has not
  finished writing reports the previous run's verdict, and piping the gate into `head` closes the
  pipe early, which kills it with SIGPIPE and yields a status that has nothing to do with the tests.
  Capture the whole output to a file under the worktree, wait for the process, and report the
  exit status the shell gives (`tools/vm gate > build/gate.log 2>&1; echo $?`).

- **Quote a ctest label total with the tree it was measured on.** A label total is the volatile
  number, because any ticket may register a suite: T-078 added `mutate_selftest`, so `ctest -L
  unit` moved from 78 to 79 and every gate criterion of 2026-09-12 and 2026-09-13 that says "0
  tests failed out of 78" now meets a reader who finds 79. T-103 then added `knowledge_lint` and
  `knowledge_lint_selftest`, which take the label to 81. Each of those lines was true of its own
  tree, and none of them becomes false, but a reader comparing two tickets meets two numbers for
  one label. Write "78 unit tests of that tree", or name the sha. A corpus count carries its own
  guard and needs no qualifier, because it moves only when a `.ft` file is added or removed, and
  the `*_FILES` equalities make that a counted edit that fails a test (T-078).

- **A measurement that several tests share is stated once, in the module they import.** T-094
  measured 46 releases over the six `test/fort/driver_lifetime_*_test.ft` probes and wrote the
  count into a sentence that five of the six files repeat. Its review then added three releases
  and re-worded four of the five, and the fifth said 43 for two tickets, until T-118 re-ran all
  47 deletion rounds to find out which number was the measured one. The count, the command that
  produces it and the one release that no single test witnesses now stand in
  `test/fort/support/lifetime.ft`, which all six probes import, and the six say only that the
  measurement was made. A number that five files repeat needs five correct edits at the next
  measurement; a number in the module they share needs one (T-118).

## 2. Unit tests in C

- The C-started build registers 69 C unit suites on linux and on darwin. Each suite has the labels
  `unit` and `bootstrap0`. These suites test the C implementation. An external-stage1 build
  registers none of these suites, because it does not add `bootstrap0/CMakeLists.txt`.
- New C unit suites use inline source or local sandbox fixtures. Only a bootstrap-library contract
  can read the bootstrap-1 standard library. `runtime_sig_test` and `check_conv_test` are the two
  contract suites. They also have the label `bootstrap-contract`.
- Unit tests: `bootstrap0/test/<component>_test.c` with `bootstrap0/test/common/test.h`; the suite
  name is the file stem and `bootstrap0/test/` already holds one per component, `runtime_test.c`
  being the C runtime's and not the compiler's, so check the name is free before writing the file (a
  shell redirection overwrites a suite silently and the gate then reports only its absence); every
  `bootstrap0/test/*_test.c` is globbed into an executable
  `build/<Host>/<preset>/test/<component>_test` linked against `fort_core`, and a ctest of the same
  name. A `TEST` body is one macro argument: a comma outside parentheses (a brace initializer, for
  example) splits it. `#val` in an assertion message is the argument after macro expansion, so
  compare through a variable when the expected text matters. Suites are ordinary C11: no
  `__VA_OPT__`, and `-Wtype-limits` (gcc) rejects assertions that are always true, such as
  `TEST_ASSERT_GE_SIZE(n, 0)`. The `TEST_ASSERT_*_INT64`/`_SIZE` operands are printed with
  `PRId64`/`%zu`, so cast plain literals and `long` values (`(int64_t)0`) or `-Wformat` fails the
  build. A suite whose literals are the test data (sample values, expected texts) wraps them in
  `// NOLINTBEGIN(readability-magic-numbers)` with a comment saying so rather than naming each.
  The sanitizer presets run the unit tests with `allocator_may_return_null=1` (ctest sets the
  environment, `cmake/sanitizers.cmake`) because the runtime's out-of-memory path is tested with
  an impossible allocation; run a suite by hand under those presets with the same variable.
- **The C unit suites run on linux and on darwin.** The first darwin run failed 6 compilations
  and 20 test cases. Four rules keep a suite portable:
  - Compare a `uint64_t` with `TEST_ASSERT_EQ_UINT64`, not `TEST_ASSERT_EQ_SIZE`. `size_t` is
    `unsigned long` on darwin and `uint64_t` is `unsigned long long`, so `%zu` fails `-Wformat`.
  - Build an expected command line from `FORT_DEFAULT_CC`, `FORT_DEFAULT_TARGET` and
    `cross_target()` in `bootstrap0/test/common/driver_helpers.h`. Do not write `clang` or
    `x86_64-linux-gnu` in the text.
  - Capture driver output with `capture_stream()`, not `tmpfile()`. Darwin's `tmpfile()` reads
    `TMPDIR`, and 2 driver tests set `TMPDIR` to an empty or a missing directory.
  - Find the running binary with `_NSGetExecutablePath` on darwin; `/proc/self/exe` is linux only.
- A test that must observe a program the compiler spawns uses a fake one:
  `bootstrap0/test/common/fake_cc.sh` is the `--cc` of the driver suites, it writes its own path and
  every argument, one per line, into `$FORT_FAKE_CC_LOG` and exits with `$FORT_FAKE_CC_STATUS`, so
  the whole clang command line is one string comparison and the failure path is a variable away.
  CMake passes its path as `FORT_FAKE_CC` to the suites that name it, and to no others (a
  `target_compile_definitions` over a list after the glob loop: `driver_test` asserts the command
  line, `driver_check_test` that `--check` spawns nothing and `driver_conformance_test` that the
  runs which stop before `--cc` spawn nothing), since a unit test has no working directory it can
  rely on. A new suite that needs it is added to that list, not left to inherit it.
- The code that two or more suites share lives in `bootstrap0/test/common/`: `test.h`, `common.h`,
  `fork.h`, the `<component>_helpers.h` files and `fake_cc.sh`. The suites are the `*_test.c` files
  of `bootstrap0/test/` and nothing else. A suite includes a shared header as `"common/<name>.h"`,
  which resolves from the directory of the suite; no include path names `common/`. Each suite links
  `fort_core` directly. The shared code is headers only today. Its one compiled member,
  `test/ast_dump.c`, became what `fort --ast` writes and moved to `bootstrap0/src/ast_dump.c`
  (T-033). A new compiled helper goes into `common/` and needs an OBJECT library in
  `bootstrap0/CMakeLists.txt`, so that `-Werror` and clang-tidy read it once. A suite links
  `fort_core`, so a helper may not take the name of a compiler function (`type_error` is types.h's
  error-type constructor, not a test helper).
- clang-tidy's `readability-function-size` caps `main` at about 60 `TEST_RUN`s (statement
  threshold 800; each `TEST_RUN` expands to about 13 statements, so 89 measured 1162): split a
  larger suite into two files with a shared `bootstrap0/test/common/<component>_helpers.h` whose
  helpers are `static inline` so that a suite using only some of them still builds under `-Werror`.
  `bootstrap0/test/common/fork.h` runs a function in a forked child and captures its stderr and exit
  status, for paths that end the process (`fatal_oom`); under asan the child runs LeakSanitizer at
  exit, so the forked function must not drop a block it allocated (blocks its still-live frames
  point to are reachable and fine).
- `TEST_ASSERT_TRUE(f())` and `TEST_ASSERT_FALSE(f())` evaluate their argument twice when it
  fails, once for the test and once for the `#val` of the message, so a call with side effects
  runs a second time on the failing path only. Keep it: it caught a checker that could not run
  twice over one tree. A helper whose second run must not differ either stores the result in a
  variable first or is made idempotent.

## 3. Language tests

- A run test's program executes in a temporary directory (`tempfile.mkdtemp`) holding only the
  compiled program itself, so it cannot open a **pre-existing** file that ships beside the test. It
  may freely create a file there and read it back, which `run/stdlib/051`, `054` and `055` do. A
  program that must read a file it did not write is given `/dev/stdin` as its argument and fed by a
  `//! stdin:` block -- the harness gives the child a pipe on fd 0 and opening `/dev/stdin` re-opens
  it -- which is how `programs/wc.ft`, `cat.ft` and `wordfreq.ft` run. `programs/wc.ft` is
  additionally the fenced block of `spec/stdlib.md` 4 byte for byte below its directives, so an
  edit to either must be made to both; strip the `//!`, `//|` and `//<` lines and diff to check.
- Language tests: `test/lang/run_tests.py [filter]` (decisions D14.4, D14.5; toolchain.md 7.3
  describes every option and verdict). `test/lang/xfail.txt` lists tests the compiler cannot
  pass yet; a listed test that passes fails the run, so shrink the list in the same commit that
  makes tests pass. The product compiler runs the complete corpus with the current standard
  library, on both targets: a test whose outcome differs between them carries the plain
  directive and its `-<os>` form (`//! signal: ILL` and `//! signal-macos: TRAP` in
  `run/ffi/009`, `//! stdout-macos:` in `run/modules/conditional_imports`, D14.5), and the
  harness selects the form of its `--target`. Until 2026-09-25 the darwin gate excluded 4
  fixtures instead. A test that prints an errno number or writes a field whose type differs
  (`sockaddr_in.family`) compares against the `std.libc` constant or writes under
  `$if ($cfg(target_os) == ...)` instead, so its expected output is the same on both targets.
  The harness has no bootstrap expectation list. `run_tests.py --lint`
  validates directives without a compiler and runs before every test run;
  `run_tests.py --check-json` is a mode of its own (ctest `lang-json`, label `integration`) that
  holds the document of `fort --check --json` against the text form on every fail test and ignores
  `xfail.txt`, since it judges the two forms of one run rather than the test. Its `--check` runs
  leave the flag `--fir` of a test out (`NOT_WITH_CHECK`), because `--fir` does not combine with
  `--check` and would exit 2; the test run holds the status of `--fir`
  (`fail/ownership/074_leak_under_fir.ft`). It also selects a test with an `index.json` beside it,
  runs that one with `--index` and holds its `"symbols"` against the file byte for byte (D20.3): the
  golden is one record per line as `render_index` spells it, it and `expected.stderr` (the next
  bullet) are the two non-`.ft` files a directory test may hold, and `--lint` checks its shape
  without a compiler, so a golden
  edited by hand into another spelling of the same records fails the lint rather than the run.
  Regenerate one with `fort --index` and `render_index`, never by hand. A compiler exit status
  other than 0 or 1 is an `ERROR`, which `xfail.txt` still covers. Discovery matches a test file's
  stem (the name without `.ft`) against `^(\d{3})_([a-z0-9_]+)$` or `^[a-z0-9_]+$`, so the corpus
  cannot host a test whose *file name* is the thing under test: `fail/structs/my.app.ft` is
  `lint: fail/structs/my.app.ft: bad test name`, and a rule about a file name (a dotted entry
  name, D9.1) is pinned by a unit test instead. A directory test (`<name>/main.ft`) may stand only
  under a `modules` area, whatever else it exercises -- elsewhere the lint is `directory test
  outside modules` -- and its name there is a bare `[a-z0-9_]+` rather than the numbered form the
  single-file areas use; a `//! link:` path is relative to `test/lang`, so a multi-module test
  reaches `ffi/helpers.c` from `run/modules` like any other. The harness and its unit tests are
  Python 3.12, standard library only, wrapped at 100 columns (the host's
  `ruff format --line-length 100` is the reference); the harness has no unit tests of its own
  since 2026-09-26.
  On voyager.local, `/bin/false` is absent. This made three inherited fixture tests error (T-143).
  Use `shutil.which("false")` for a fixture that runs on Mac and Linux.
  The host and slot-2 VM suites each pass 185 of 185 tests with this fixture.
- **20 files of `test/lang/fail` are no UTF-8 text on purpose** (D2.1): the `.ft` and `.stderr`
  files of `fail/lexical/019` to `027`, and `text.ft` and `expected.stderr` of
  `fail/modules/035_utf8_in_module`. The harness decodes a test file with `errors="replace"` and
  compares a golden as bytes. `directives` of `tools/panic_coverage.py` and `report` of
  `test/leak_sites_test.py` each stopped with a `UnicodeDecodeError` on them. A reader of the
  corpus or of the stderr of the compiler reads bytes or decodes with `errors="replace"`. An
  editor that saves such a file as UTF-8 text destroys its test. Write the bytes with a script.
  Then run `python3 -c 'import sys; open(sys.argv[1], "rb").read().decode()' <file>`: it must
  fail.
- **Every `fail` test has a golden stderr** (T-191, D14.5). The golden rule: `NNN_name.stderr`
  stands beside `NNN_name.ft`, and `expected.stderr` stands in the directory of a directory test. It
  holds the compiler's whole stderr for the test: each header line and the rendered lines under it
  (`spec/toolchain.md` 4). `judge_fail` compares it byte for byte after the other checks, a missing
  golden is a `FAIL`, and the reason names the first line that differs. The normalization rule: the
  harness replaces the `--std-dir` prefix of a path with `<std>` and the absolute path of the corpus
  root with `<root>`, and changes nothing else. A test path is already relative to `test/lang`, but
  `fail/modules/013_same_file` quotes a real path in its note (`both name <root>/fail/...`), and
  before the second normalization its golden blessed on the Mac failed in the VM, where the root is
  `/vagrant/.worktrees/...`. A golden that quotes a line of the standard library therefore changes
  when that line moves: `fail/ffi/004` and `fail/ffi/006` quote `<std>/libc.ft`, whose lines are the
  same in `std/linux` and `std/darwin` today. Both hosts gate every merge, so an edit to one copy of
  `libc.ft` goes red on its own host; the coordinator accepted that coupling on T-191. The bless
  rule: `run_tests.py --bless [filter...]` writes the goldens of the selected `fail` tests from the
  compiler's output and then judges them; a compiler step that is an `ERROR` writes nothing. Bless
  only the tests a change touches, and read `git diff -- '*.stderr'` before the commit, because the
  diff of the goldens is the review of the new text. `--lint` rejects a golden with no `.ft` beside
  it and a golden beside a `run` test. **Select the fail corpus as `fail/`, not `fail`**: a filter
  is a substring of the path, and on 2026-09-27 `run_tests.py --list fail` printed 275 tests, 23 of
  them run tests such as `run/errors/008_assert_failure.ft`, against 252 for `--list fail/`. The
  harness matches its diagnostic patterns only against lines that start with a byte other than a
  space, so a rendered source line that spells `x.ft:1:1: error: y` is never read as a diagnostic. A
  path can start with a space (`fort --check " sp.ft"` prints such a header line), so a test file
  name must not.
- A directive lint gotcha: `run_tests.py --lint` rejects any line of a test whose text holds `//!`
  after code, so a comment inside a test that quotes a directive (`the //! stderr: lines`) fails
  the lint with `only '//! error:' may follow code on a line`. Say "the stderr directives in this
  test's header" instead.
- **The harness judges a line, not a count, so a `fail` test cannot hold the number of
  diagnostics.** `judge_fail` groups what the compiler reported by `(file, line)` and asks whether
  each annotated line carries a message with the expected text. A diagnostic that is **added**
  beside a right one on the same line, or **doubled**, leaves the whole corpus green. T-117
  measured it on 2026-09-13: dropping a guard added `'<<' takes an integer left operand, not
  <error>` at column 20 of line 3 and `646 tests: 646 passed` stayed green. T-124 measured it
  again on 2026-09-14: a guard that reported where a child had already reported left
  `648 tests: 648 passed`. Both times one unit test went red and nothing else did. So a ticket
  that adds, moves or removes a diagnostic asserts the count where a test can read it --
  `diag_lines()` in `bootstrap0/test/*_test.c` or `check_env.errors(&e)` in `test/fort/*_test.ft` --
  and uses the `fail` test for the text and the position.
  **A diagnostic that is removed is as invisible as one that is added, and neither directive can
  see it** (T-129, the first mutation measurement of a removal). `judge_fail` asks whether an
  annotated line carries a message, so a line that loses one of two keeps its annotation; and
  `_stderr_problems` (`run_tests.py:670`) reports only `stderr lacks '<s>'`, so `//! stderr:`
  asserts presence and has no negative or counting form. Measured on T-129: the guard that
  silences `the expression expects <error>, not a constant` took `fail/constants/012` from 27
  diagnostics on 13 lines to 14 and the whole corpus from 14 such diagnostics to 0, and the
  corpus read `665 tests: 665 passed` with the guard reverted in both compilers. Three of the
  five tests of `bootstrap0/test/check_poison_test.c` went red under that mutant and
  `test/fort/check_test.ft` aborted. A removal therefore needs the count and nothing else will do.
  **The position a `//! error:` annotation pins is the line alone. `//! stderr:` pins the
  column** (T-128). The harness matches an annotation to a diagnostic by `(file, line)` and by
  substring, so a report that moves along its line changes nothing it can see; a `//! stderr:`
  line is a substring of the compiler's whole stderr, repeatable, and a `fail` test may carry
  several, so `//! stderr: :39:13: error: constant 9223372036854775808 does not fit i64` pins the
  line, the column and the text together. Reach for it when the **column** is the rule under
  test -- a diagnostic that must stand at an operand rather than at the operator around it -- and
  not otherwise, because each one names a line number and moves when the file above it grows.
  **The file is the second thing it pins, and the first thing nothing else can see** (T-112). An
  annotation lives in a file of the test, so a diagnostic that moves to another file leaves its
  annotation unmatched and the run fails for the missing annotation rather than for the rule: the
  test then reads as one that lost a diagnostic, and the reader learns nothing about where the
  diagnostic went. A `//! stderr:` line that carries the path as the compiler spells it says the
  rule instead. Measured on T-112: swapping the error and the note of `conflicting declarations
  of extern` took `fail/modules/009_extern_local_types` red both ways, but only with the
  directive did the run name `stderr lacks 'fail/modules/009_extern_local_types/main.ft:18:22:
  error: conflicting'`. So reach for it when the **column** or the **file** is the rule under
  test, and not otherwise.
  Measured on T-128: a mutant that reported the pair's constants at the operator moved the column
  from 13 to 33 and left the line and the text identical. With the two `stderr:` lines the corpus
  read `664 tests: 663 passed, 1 failed` and named only those two substrings; with them removed
  it read `664 tests: 664 passed`, the C suite exited 0 and `test/fort` read
  `173 tests: 173 passed`. `fail/constants/014_a_comparison_of_two_untyped_operands.ft` was the
  first `fail` test to use the directive.
- **A `fail` test may not mix a lexical or a syntax diagnostic with a semantic one.** `lex_file`
  reports, and the driver then stops before the checker runs (D14.2), so a file whose lexical
  error is annotated alongside an expected type error never produces the second one and the run
  fails on the missing annotation. Split them into two files. Found by T-029 while filling the
  `fail/lexer` gaps. A parser diagnostic does the same thing, and it is easier to write by
  accident, because a marker the parser refuses reads like a marker the type builder refuses:
  T-086 wrote five bad `void` declarations into one test and got three parser messages and
  nothing at all for the two the checker owns, `void mut v` and `void mut@ s`. Check which pass
  owns each message (`fort --check` prints them all) before annotating a second line.
  The bootstrap0 parser reported four unannotated errors in
  `fail/mutability/014_unused_mut_scope.ft`. It rejects `$` in `$if` and can report a
  later brace during recovery. Put each such token on a line that already has a fort
  `//! error:` annotation. Run `parser_recovery_test` and the fort language test.
- **A whole directory in `xfail.txt` hides a class of programs from every pass behind it.** Both
  bugs the deep review of T-015 found were at a module boundary, because `run/modules/` is
  entirely expected to fail, so no program with two modules had ever reached the emitter: an
  `extern` declared in each of two modules was emitted twice, and nothing else crossed a module
  at all. A ticket that adds a pass reads `xfail.txt` for the directories its pass now walks and
  writes one test per class they cover, rather than trusting the corpus it can see.
- A new `std/*.ft` reaches the language harness only after `tools/vm build <preset>` copies it
  into `build/<Host>/<preset>/std`: running `run_tests.py` by hand against a source
  that has not been copied reports `module 'std.x' not found`. `test/lang/run/stdlib` is where a
  library module is tested.
- **A free under test hides a defect of the drop at the end of the same local.** The free empties
  the local, so the drop at the end runs on the zero value, and a deletion of the drop call from
  the `drop_made` changes no stdout and gives no event of the fir-run oracle. In 6 tests of PR 212,
  2 programs and 4 run tests, only `--aggregate-report` saw such a deletion; that option went when
  part 1 of the leak rule became an error on the owning aggregate locals. Such a deletion now
  leaves an error at the exit of the drop or of the local, which the build of the test gives, and
  ctest `leak-sites` gives it on the Linux and the Darwin target. To judge a drop, delete each
  release and each drop call, one at a time, and run that test, the language harness and the
  fir-run oracle.
- **Put the drop of a type in the module of the type when a heap probe holds its free.** At
  dacafa1d the three probes of test/lsp reached each release of `json.free`, `docs.free`,
  `rpc.free` and `server.free`, and a deletion of each of the 15 releases turned a test red. A drop
  that a test holds would copy those releases, and a probe would then reach the copy and not the
  release that src calls. So the drops stand in src/lsp, each free moves its value into the drop
  of its type, and the probes end each value through `drop_made`, which reaches the same drops:
  each release stands once.
  `prover.drop` stands in src/fort/owner/prover.ft for the same reason: at 87e1a668 only the heap
  probe of test/fort/owner/prover_test.ft caught a deletion of `del(p->inners)` or
  `del(p->uses)` from `prover.free`.
- **A read of dead storage has two legal results, so a test pins the one that the allocator
  gives for its size (D10.9 rule 2).** `run/pointers/015` reads a small dead view at once and
  pins the old bytes. `run/pointers/018`, `020` and `022` pin the memory fault after the
  give-back, with `//! signal: SEGV` and `//! signal-macos: BUS` and an empty stdout, because a
  fault flushes no buffer (D11.5). A module test cannot survive a fault, so
  `test/fort/heap_holes_test.ft` gives the dead range to `io.write`: the system call returns an
  error for a range with no access and writes the bytes of a range that stayed (rule 6).
  `test/fir_run_test.py` accepts a memory fault of the binary where the interpreter reports
  `use after release` (`stops_at_dead_storage`) and the directive of the program expects the
  signal: the output of the binary is then a start of the output of the interpreter. To compare
  addresses, a test keeps `cast(p, u64)` from before
  the `del`: 100,000 later allocations give 0 equal addresses in `run/pointers/015`.
  `test/fort/heap_walk_test.ft` holds rule 1 for a whole run of mixed sizes: it records the start
  and the kept bytes of each of its 30,136 blocks, sorts the records, and compares the end of
  each block with the start of the next one. A comparison with the live blocks alone misses a
  block that takes dead storage. A second `del` of storage that went back must be `invalid
  release` and no fault: `run/errors/056` and `057` hold that, and `057` is the one run test of
  the release rule that fails when a small chunk that went back keeps its table word.

## 4. fort module tests

- `run_tests.py` passes `FORT_TEST_SOURCE_ROOT` and `FORT_TEST_STD_DIR` to test executables.
  These paths name the checkout and the configured standard root.
  The C-string fixtures assemble Darwin and Linux source roots in their scratch directories.
  The source module corpus runs the debug and release fixtures.
  The archive corpus uses debug artifacts and runs the debug fixture.
- **A `test/fort` suite that checks two sources must reopen its environment between them.** A
  module set answers a path it has already loaded from the tree that load left, so a second
  `check_env.check_src` over one environment silently re-checks the first source and its
  assertions then pass or fail for the wrong reason; the first sink still holds the first check's
  diagnostics as well. `check_env.reopen` is `bootstrap0/test/common/check_helpers.h`'s `begin()`
  and goes between the assertions about one source and the next check. The C helpers reset per
  check, so a translated suite that drops the reset is the failure mode to look for.
- **Run a `test/fort` binary from a scratch directory, never from `test/fort`.**
  `check_env.open` and `modules_env.open` create `sandbox<n>/` **relative to the working
  directory** (`test/fort/support/modules_env.ft:46`) and `drop` never removes it (`:52`), so a
  suite run by hand from the corpus root writes its sandboxes into the source tree. T-117 ran
  `check_test.ft` that way, `git add -A` swept 50 `test/fort/sandbox*/main.ft` into a commit, and
  the four `.ft` count constants would have gone wrong at the next measurement. `run_tests.py`
  gives each test a directory of its own under `build/`, so the harness never leaks one; only a
  hand-run does. `.gitignore` now holds `test/fort/sandbox*/`, which closes the commit half of it
  whatever anyone remembers. **The ignore line does not close the other half**: a tool that walks
  the filesystem still counts the directories, and `git status` no longer shows them. Measured on
  T-117's fix round, a second hand-run left 51 sandboxes with an empty `git status --short`.
  Compile with `-o` into `build/` and run from there. Read `ls -d test/fort/sandbox*` rather than
  `git status` when a source count is wrong. T-247 met it again: hand runs from `test/fort` left
  117 sandboxes, and `highlight_selftest` counted 1000 corpus files against 790.
  **The working directory is any directory, and the ignore line names one** (T-127). A hand run
  from the **top of the worktree** writes `./sandbox<n>/`, which `test/fort/sandbox*/` does not
  match. One run of `check_test.bin` from there left 196 `sandbox<n>/main.ft` files in the root,
  and the next source count included all 196 files.
  `git status --short` did show all 196, which is the one advantage of the root over
  `test/fort/`, and it is why this line is a rule about the working directory and not a second
  `.gitignore` entry. Remove them with `rm -rf sandbox[0-9]*`. Then run the
  source counter that reported the mismatch.
- Three corpora run through `run_tests.py`, which takes their root as `--root`.
  CTest `lang` runs the product language corpus with `xfail.txt`. The CTests
  `fort-modules-<k>-of-<n>` run `test/fort/<x>_test.ft` against the compiler modules, and CTest
  `lsp-modules` runs `test/lsp/<x>_test.ft` against the language server's modules.
  `lang` is an integration test and the others are unit tests. `run_tests.py --shard k/n` runs
  the tests at positions k, k + n, ... of the sorted selection, so n parts run each test once.
  `FORT_MODULE_SHARDS` in `CMakeLists.txt` sets n (2). The label `modules` marks the parts, and
  the CI job `modules` runs one part on each runner (`notes/environment.md` 7).
  `test/module_shards_test.py` (ctest `fort-modules-shards`) lists the whole corpus and each
  part with `--list` and fails when a test is in two parts or in none. It checks that the Linux
  and Darwin matrices each list each part once and that the gate requires both targets.
  A `test/fort` test is an
  ordinary run test in the D14.5 directives whose header carries `//! flags: -I ../../src` (the
  compiler's working
  directory is the corpus root, so the path has two `..`, not three). A compiler module is
  `fort.<path>` under that root, as the library `fort` spells it (D9.11), and
  `tools/long_imports.py` writes a short import of one in that spelling. **The tests of `src/lsp`
  stand in `test/lsp`** (T-264; `test/fort` until then), in the same format, and a server module is
  `lsp.<name>` under the same root `src` (T-063). A corpus of its own lets the label `lsp` run the
  server's tests apart from the compiler's. The files keep the `lsp_` prefix they took in
  `test/fort` (`lsp_json_test.ft`, `json_test.ft` being the compiler writer's). A file name is
  `<module>_test.ft` or `<module>_<case>_panic_test.ft` for a test whose program must end in a
  panic, since a panic kills the program and each one needs a file; any other `.ft` at that root is
  `bad test name`, because a typo there would otherwise run nowhere and say nothing. Check that
  a new name is free before you write the file: a change wrote a new `modules_at_panic_test.ft`
  over the test of `modules.at` and then renamed it, and only ctest `panic_coverage` saw the lost
  site (`modules.ft`, "modules.at: index out of range").
  **Code several of those tests share lives in `test/fort/support/*.ft`**, which they reach with a
  second include root (`//! flags: -I ../../src -I support`; `-I ../fort/support` from
  `test/lsp`, whose tests share `support/heap.ft` with the compiler's): a `test/fort` test is a
  program rather than a translation unit, so the `#include`d helper a C suite would use
  (`bootstrap0/test/common/types_helpers.h`) has to be an imported module (`support/types_env.ft`,
  T-032). The directory is invisible to the harness: `discover` walks `run`, `fail`, `programs` and
  takes each other `*_test.ft` of the corpus, `fir/flow_test.ft` included, but none of `support/`.
  So a test misfiled there would run nowhere and say nothing. `_report_misplaced_tests` closes
  that (T-079): a `*_test.ft` below `support/` is `test in support/, which holds shared code
  only`, a lint problem and not a test. Another `.ft` that is not a test is `bad test name`.
  `agents/lines.py` counts `test/**/*.ft` as test lines and `src/fort/**/*.ft`,
  `src/lsp/**/*.ft` and `std/**/*.ft` as source lines, `test/highlight_test.py` tokenizes them,
  and `tools/fort_lint.py` lints them with the search roots its `SOURCE_SETS` table pairs with
  the glob (`-I src -I test/fort/support`); a file named on its command line takes
  the roots of its own `-I` options.
  **The lint's roots are a superset of the directives' and not a copy of them**, which is the
  property to keep. `grep -h '//! flags:' test/fort/*.ft | sort | uniq -c` counted three shapes
  among the 161 tests of T-063, before T-264 moved the server's tests to `test/lsp`: 87 carry
  `-I ../../src/fort -I support`, 53 carry `-I ../../src/fort` alone and 21 carry
  `-I ../../src/fort -I support -I ../../src`. The lint gave all 161 the same three roots, in
  another order. Since the compiler imports its modules as `fort.<path>` (D9.11), 372 of the 374
  tests of `test/fort` and `test/lsp` carry flags in 3 shapes: 209 `-I ../../src -I support`, 129
  `-I ../../src` alone and 34 `-I ../../src -I ../fort/support`, and the lint gives each the two
  roots `src` and `test/fort/support`. The two agree about which file answers an import only while
  no root shadows another, and today nothing does: `test/fort/support` holds no module named `fort`,
  `lsp` or `std`, and no test directory holds a module that a support module also names, so a
  support module answers the same import under both (T-063). Without those roots `fort --index`
  reports `module 'fort.containers' not found` and every name in the file goes unjudged, which it
  did until T-079. **`test/fort` is not a leak oracle**: the gate's `asan-debug` and `ubsan-debug`
  presets instrument the native compiler, not the x86-64 program the harness builds and runs under
  qemu, so a `del` a module forgets leaks silently through all three presets. A module that
  promises its allocations die with the value that owns them (D20.5) needs a witness of its own --
  in-band accounting the module already keeps (`containers.pool_used`), or the allocator itself:
  the live view of `test/fort/support/heap.ft` counts each block that a round keeps, so a probe
  of identical rounds holds an early sample of it against the late ones
  (`the_blocks_a_node_owns_are_released_with_it` in `test/fort/types_table_test.ft`). Verify such
  a witness by deleting the `del` it covers and watching it go red; two of them in `types.ft` had
  no witness at all until that was measured.
  **An allocator probe without the live view needs two views, because each is blind to what the
  other sees** (T-034), and both of them can miss a leaked block above 128 KB (section 4 of this
  file). They do not always miss it: a deleted `strbuf.free(&g->out)` moved the break of
  `driver_lifetime_emitter_test.ft` by 109043712 bytes. **The lifetime probes hold a third view
  alone, the live view.** On Linux it is `uordblks + hblkhd` of glibc's `mallinfo2(3)`, so it counts
  the mmap blocks. On macOS it counts the bytes of each live block. On Linux it also counts the
  free blocks in the thread cache of glibc. So it does not see the release of a small block while
  that cache has space:
  `test/fort/heap_test.ft` measures what it sees. A block that every round keeps is never in that
  cache, so the view moves by the kept bytes times the rounds between the samples. At b6676ced, 57
  deletions of a release on the paths of the six probes ran one at a time under glibc 2.39 and 2.43.
  The compiler refused one. The live view alone held red each of the 49 deletions that the largest
  of the three views held red, in the same probes, and moved by 24032 bytes or more. The other 7
  deletions left every view below `lifetime.BOUND`. 5 of them delete a release that a second call
  makes again. 2 are the only releases of blocks that no probe round fills:
  `syms_free(&g->declared)` and `del(ck->sized)`, so they have no witness.
  `test/fort/support/lifetime.ft` names the 7 and says why for each. The break did not move for a
  deleted `strbuf.free(&g->scratch)` or `strbuf.free(&g->globals)` under glibc 2.39 or 2.43, and the
  live view moved by 24032 to 76848 bytes. With nothing deleted, the live view read 0 for each of
  the six probes at three trees under both glibc versions. **The early sample must come after the
  live view stops rising.** With nothing kept, the view rises in the first rounds by more than
  `lifetime.BOUND`: the checked mode under glibc 2.43 rose by 4928 bytes, and its last move came at
  round 698, 1302 rounds before its early sample at round 2000. The emitter mode under glibc 2.39
  rose by up to 27312 bytes by round 10, and its early sample comes at round 400. A change that
  makes the rise go on past the early sample fails a probe with nothing kept. The cause is read in
  glibc and not measured: the first rounds fill the thread cache that the view counts. D9.8 excludes
  a struct result from an `extern`. So `test/fort/support/heap.ft` declares `mallinfo2` with the
  hidden result pointer of the x86-64 System V ABI.
  The address a round is handed catches a leak the allocator serves out of its own free chunks --
  a 64-byte vector -- and misses a large one, because a small probe block still comes back at the
  same address while the heap has grown: with `defer analysis_free` deleted in the driver the
  address probe read 0 while the program break had climbed by megabytes, so the release it
  claimed to witness was unwitnessed. The program break (`sbrk(0)`, the Linux system view that
  `test/fort/support/heap.ft` gave until the live view replaced it) catches exactly the other
  half: it did not move at all when `del(set->modules.items)` was deleted. So a probe without the
  live view watched both, and more than one address when a round allocated several blocks -- a
  dropped `del(set->order.items)` left the address of the module vector exactly where it was, so
  `modules_closure_test.ft` watched three addresses and the break, and every one of the six
  releases was verified against the view that moved. Sample the early round against the **last
  sixteen** rounds and take the smallest distance: the allocator's small-block position runs
  through a cycle once the program's own path is long enough to change a bin -- which the
  harness's `mkdtemp` directory is, while a hand run from `/tmp/prog` is not, so a probe reads 0
  by hand and 12208 under the harness -- and one late round in every cycle is in step with the
  early one whatever the period, while a leak moves all of them. Two late samples were the rule
  until T-038 measured a period of **eight** over the emitter's round and read 26512 with nothing
  leaking; the window has to cover the cycle, and sixteen covers every period seen so far.
  **Take the early sample after the heap reaches its steady size.** On glibc 2.43 (Ubuntu 26.04,
  the `ubuntu-latest` runner) the break of 400 emitter rounds grew once by 176128 bytes between
  round 200 and round 300 and then stayed flat to round 1199, with nothing kept, after the AST
  arena, the type table and the module vectors began to free their objects from the newest. The
  three chains cause the step together: the old free of any one of them removes it. The early
  sample at round 200 fell before the step and the probe went red (PR 179).
  `driver_lifetime_emitter_test.ft` runs 800 rounds since, and a mutant that keeps one module of
  each round still turns it red. To measure another glibc in the Linux VM, extract its
  `libc6_<version>_amd64.deb`, link `lib` and `lib64` to `usr/lib` and
  `usr/lib64`, and pass `--runner "qemu-x86_64-static -L <root>"` to `run_tests.py`. Running its
  loader directly moves the start of the break and made a probe red on the base tree too.
  **The break of a lifetime probe is no verdict under glibc 2.43, so the probes do not read it.**
  With nothing kept, the break of the emitter mode changed between two values about 1.9 MB apart
  from one round to the next: glibc gave the top of the heap back to the system after some rounds
  and not after others. A change of the order or of the size of the allocations moved which value
  the early round and the last sixteen rounds read. `gen.gen_main` freed its four argument lists
  at its exit (PR 204), and bda63b82 added one `u64` field to `types.layout` (PR 208). The
  emitter probe then measured a system distance of 1896448 and 1912832 bytes and a live distance
  of 0 under glibc 2.43, and 0 under 2.39. In e0080544, 330 of the last 400 rounds read the high
  value, so a later early sample does not help. Since then `test/fort/support/lifetime.ft` holds
  the live view alone, and both trees pass under glibc 2.39 and 2.43. A probe that holds the break
  or the address of a block can meet the same false failure. Where the live view is available,
  hold it instead.
  **Every leak probe holds the live view alone, and `test/fort/support/heap.ft` gives no other
  view.** At d2f5b2b6, 16 test files read the break or the address of a block: 13 in `test/fort` and
  3 in `test/lsp` (`grep -rln "system_view\|block_view" test --include=*_test.ft`). For each probe,
  a measurement read the live view at the samples of the old views. It ran the 16 files under glibc
  2.39 and 2.43 with nothing deleted, and with the order and the count of the allocations moved by
  11 settings: a block of 24 to 100000 bytes kept before the tests, or a block of 40 to 20000 bytes
  held through each round. The break and the addresses read 0 in each run. The block view of
  `lsp_docs_test.ft` read 12112 to 32016 bytes in 3 runs under glibc 2.39, and that of
  `lsp_json_arena_test.ft` read 42288 in 1 run, each above its bound of 4096. Then a deletion of
  each line that holds a release in a `src` function on the static call path of a probe round made
  438 trees. The compiler refused 135. The other 303 ran one at a time under both glibc versions. Of
  them, the old views and the other assertions of the files failed 179, and the live view and the
  same assertions failed the same 179 and 3 more. No run that the old views failed passed with the
  live view. The old views missed 5 deletions under glibc 2.43 that they caught under 2.39, among
  them `del(t->layout)` in `types.type_table_free`, which keeps 80 bytes in each round. They missed
  2 under glibc 2.39 that they caught under 2.43. The live view and the same assertions failed the
  same 182 under each glibc. Two changes keep each witness. `types_table_test.ft` takes a bound of
  1024 on both targets, since that deletion moves the live view by 7840 bytes and the view read 0
  with nothing kept. The early sample of the session, documents and store probes of `test/lsp` moved
  from round 3 to round 20: with nothing kept, the live view rose under glibc 2.39 until round 7,
  and the store probe read 4480 to 4928 bytes at round 3, above its bound.
  **Since the runtime has its own allocator (D10.9), the live view is `std.heap.live_bytes()`,
  and it is exact on both targets.** `test/fort/support/heap.ft` declares no C function and has
  no `$if` block. A `new` adds the bytes that `std.heap.kept_bytes` gives for its size, and a
  `del` takes them out at once. So a round that keeps nothing moves the view by 0 from the first
  round, and no cache of an allocator fills. The numbers above that name `mallinfo2`, the thread
  cache and the rise of the first rounds describe the allocator of glibc, which the runtime used
  before. The view does not count storage of `malloc` or of `calloc`.
  On macOS the address of a buffer is no view of the heap: the allocator serves a block from a
  per-CPU magazine, so `heap.ADDRESS_IS_A_VIEW` in `test/fort/support/heap.ft` was false there,
  `fir_env.address_moved` answered 0, and each probe that sampled an address asserted on it only
  where the constant was true (T-256, T-270). A probe then read the system view only, which on
  macOS counts live bytes exactly and reads 0 when the rounds keep nothing, so its bound must sit
  below the smallest release it watches: `types_table_test.ft` missed a lost `del(t->layout)`,
  3136 bytes over its rounds, under a bound of 8192, and takes 1024 on macOS since (T-270).
  LLVM 18 made the macOS address checks fail 9 rounds in 10 with nothing leaking (T-270).
  **A round large enough to witness a big release makes the block view useless**, which is the
  other half of the same measurement: a round that allocates a hundred kilobytes and gives it all
  back leaves free chunks of every size, so the 32-byte probe lands wherever one starts and ranged
  over 450 KB with nothing leaking. A probe that read the block view switched it off for such a
  round and said why in the test. Every release that round covered then had to be large enough
  for the *break* to move, which the deletion experiment confirmed one release at a time.
  **Two calls that release the same vector cannot be witnessed apart.** `gen_free`'s `slots_free`
  and `gen.function_begin` both release the emitter's slot vector, and deleting either
  alone leaks nothing: 15 of `gen_free`'s 16 releases turned T-038's probe red and the sixteenth
  only did so when both were deleted. When a deletion leaves a probe green, ask whether a second
  call already covers it before raising the round size, and write the answer down -- what the
  redundant call answers for there is a stale slot and not a leak, which is a correctness question
  with a witness of its own.
  **A round that does nothing witnesses nothing, and it looks exactly like a round that works**:
  T-038's first emitter round was driven by a program with a type error, so `-S` stopped at the
  front end, the emitter never ran and *all sixteen* deletions still turned the test red -- from
  the block-view noise of the four rounds before it. Check that the program the probe compiles
  actually compiles, by hand, before reading a single deletion result.
  A probe over a whole driver run belongs in a file of its own
  (`test/fort/driver_lifetime_*_test.ft`), since forty other tests in the same program fragment the
  heap for reasons that are not leaks.
  **One probe holds one mode, because `run_tests.py` kills a program at 60 s.** The six
  `test/fort/driver_lifetime_*_test.ft` files were one program until T-094. That program ran 63 s
  alone and 92 s to 98 s while three worktrees gated together, so it timed out twice for a reason
  that was not the branch under test. Do not lower the rounds to fit the clock: T-084 proved that
  a round which is too small witnesses no leak at all. Give each mode a program of its own, which
  divides the work of each program and leaves every round as it was. Measured on a 4-CPU VM: the
  longest program run went from 16.7 s to 6.7 s, the six programs together cost 15 s more CPU,
  because the harness compiles six programs and not one, and each mode gets a heap that no earlier
  mode fragmented (T-094).
  **Neither view sees a leak of a block above 128 KB while the round frees no other block of that
  size.** glibc serves an allocation above `M_MMAP_THRESHOLD`, 131072 by default, by mmap, so the
  program break does not move; and a round large enough to ask for one is a round whose block view
  is already off. The condition is the whole rule: glibc raises that threshold to the size of any
  mmap'd chunk it frees, up to 32 MB, so a round that frees one 227 KB block and leaks a second of
  the same size takes the second out of the heap and **does** move the break. A release whose call
  never runs never raises the threshold, which is the case measured here. T-094 measured it on
  `strbuf.free(&g->out)`: the emitter probe emits a module of 226998 bytes and stays green when
  that release is deleted, while the closure probe, whose module is about two kilobytes, goes red.
  A release is therefore witnessed by the mode whose round keeps it inside the heap, so run a
  deletion sweep over **every** probe and not over the one that looks right. T-094's sweep took 46
  releases, one deletion at a time, each against all six probes: 45 of them turned at least one
  probe red, and the 46th is the `slots_free` pair that two calls share. That sweep also found the
  rule above twice: `strbuf.free(&doc)` in `driver.write_document` had no witness at all until the
  width of the index probe came down from 40 to 27, which takes the document from 92003 bytes to
  62541 and its buffer from an mmap block of 131072 to a heap block of 65536 (T-094).
  T-255 deleted the `slots_free` pair, `scopes_free` and the release of `defers` with the direct
  path, so 43 of those releases remain; the emitter probe then emitted 155159 bytes, still an
  mmap block, and nobody measured the 43 again.
  **A probe also sizes its round**: a release of one small block per round is seen by neither view,
  because the allocator serves the next round's block out of the chunk the round just freed while
  the break stands still -- deleting `del(t->params)` in `types.ft` left `types_table_test.ft`
  green while every other release of that function turned it red (T-084). The round therefore
  repeats the allocation the release covers (two hundred parameter lists, a thousand child lists)
  until the leak is a round's worth rather than a block's, and the deletion test is what says it is
  enough. **Such a probe runs first in its program**: the free chunks that earlier tests leave
  absorb its leak. `small_rounds_leave_the_heap_where_it_was` in `fir_flow_test.ft` leaks 64
  bytes in each of 100 calls per round when `bits_free(&next)` is deleted. Run after the other
  tests of the program, its break read 0; run first, it read 675840 (T-233).
  **A `//! stderr:` directive cannot see a line that should not be there**: it is a substring
  check over the whole run, so "this call wrote nothing" is asserted by capturing the descriptor
  into a file and comparing the bytes: `test/fort/support/capture.ft` does the `dup`/`dup2` and
  the flush around it, and `diag_mute_test.ft` and `driver_test.ft` call it rather than repeating
  the redirect. A mute that kept printing passed the directive form of that test and failed the
  captured form.
  **Product compiler scope.** The `lang` test uses `xfail.txt`. It runs the complete product
  corpus with the current standard library (T-160).

- **`tools/panic_coverage.py` holds each panic site against its tests** (ctest `panic_coverage`,
  D11.4). A site is one `panic(...)` call in `src/fort/*.ft`, `src/lsp/*.ft` or `std/**/*.ft`. A
  `test/fort` or `test/lsp` panic test answers a site when one `//! stderr:` text holds the whole
  text of the site and is part of `panic: <text>`. A `test/lang` program that aborts answers a `std`
  site in the same way, and no other site. The tool fails for a site with no test, a panic test that
  answers no site or two sites, two sites with one text, and a stale declaration. Above a site,
  write `// panic-coverage: unreachable: <reason>` when no caller can reach it. Write `//
  panic-coverage: tests: <stem> ...` when its text comes from a caller, as in `panic(who)`.
  `test/panic_gaps.txt` lists the sites with no test: 119 of 248 at its first commit. When you add a
  test of a listed site, remove its line in the same commit; the tool fails until you do. A new site
  needs a test or a declaration, not a new line. The tool accepts a new line, so review holds that
  the list only gets shorter, as it does for `test/lang/xfail.txt`. A `test/fir` file is not read,
  so the `fir_verify.verify` site names its `test/fort` tests only.
  **A site that a test can call is reachable, even when no caller in the compiler breaks the
  guard.** D9.6 exports every function, so a test calls it with the precondition broken. A count
  that is a plain `u64` or `u32` field, such as `f.locals.len` beside its `own` span, is a value
  that a test sets: 6 `fir` tests (`test/fort/fir_*_limit_panic_test.ft`) set one to its limit.
  Three of the first five unreachable declarations were wrong in this way, and a probe of each one
  exited 134. The other two guarded the length of a span, which the forged length below reaches.
  A struct value is a value that a test builds, so an argument that needs a well-formed value
  fails: `flt.round_ratio` assumed trimmed bignums, and a divisor with a zero top limb reached
  its guard. Begin each unreachable reason with `probed:` (a program ran and stopped before the
  site) or `read:` (an argument from the code). One argument is sound for a whole class: a panic
  after a `switch` that names every member of an enum is dead, because D7.7 gives that switch a
  trapping `default`. `cast(250, types.type_kind)` stopped with `enum value 250 is not a member of
  type_kind`. **A length can be forged, so a guard on the `.len` of a span is reachable.**
  `p[lo..hi]` on a pointer makes a view with no runtime check, in `str.from_cstr` and
  `rt.args_init` only (D6.9). A same-size
  reinterpretation (D10.7) can write the pointer or the length of a span:
  `cast(&tt.nodes, raw mut*)->len = n`, with `raw` a struct of two `u64`, reached
  `types.reserve` before D3.14 refused that cast, which hides the owner `tt.nodes`. An argument
  of an `extern fn` still reaches the header (`libc.memcpy` over `&tt.nodes`), and so does a
  span that owns nothing. D6.9 and D10.7 make such a view a case of the trusted premise. No test
  forges a length or a pointer, so such a site stays listed. A site that needs more memory or time
  than a test can use stays listed too. The comment lines above an entry or a group give the
  reason. The list holds 17 of 215 sites, each a site that needs a forged length
  (`python3 tools/panic_coverage.py` prints the totals).
- **`test/fir` holds the FIR tests**, one `.fir` file each, in the format that `test/fir/README.md`
  gives (`spec/fir.md` 16.3). The header is the leading run of `//!` and `//|` lines: one or more
  `//! pass: <name>`, an optional `//! prelude:` block of fort declarations, and one outcome,
  `//! expect:` with its `//|` lines, `//! error: <text>` or `//! panic: <text>`. The FIR text of
  the function follows the header, and the FIR parser reads the header as comments.
  `test/fir/run_tests.py` runs `fort --fir-test <file>` from `test/fir` for each file: the
  compiler checks the prelude as the module `main`, parses the text against it, runs the passes in
  order and writes the module. The harness compares stdout with the `expect:` block and shows a
  unified diff for a difference; `--bless` rewrites the block. Exit 2 from the compiler is an
  `ERROR`. The pass `build-mode` runs no verifier, so each of the 20 tests of
  `test/fir/build_mode/` names `verify` in a second `pass:` directive (T-247). The ctest `fir` is
  a unit test and runs the compiler natively, with the environment of the sanitizer presets. Name
  a test `test/fir/<pass>/NNN_name.fir`. `agents/lines.py` counts no `.fir` file as a test line, and
  `test/highlight_test.py` counts no `.fir` file either (T-224).
  **The pass `verify` ends the compiler with SIGABRT at the first violation**, which `//! panic:`
  matches, so each red case of a rule is a file of its own, `test/fir/verify/vNN_name.fir`. Two
  violations have no text: the grammar gives every block a terminator (V1), and the parser
  refuses a block that the function does not have (V2). Their `.fir` files hold the parser's
  diagnostic, and `test/fort/fir_verify_v01_panic_test.ft` and `fir_verify_v02_panic_test.ft`
  build the violation with the constructors. `test/fort/fir_verify_test.ft` reaches every clause
  in one program through `fir_verify.find_violation`, which returns the violation and does not
  panic. It parses each case against a prelude and a sandbox `std/rt.ft` that declares the eleven
  runtime entries, because a `check_env` sandbox has an empty runtime (T-229).
  **The verifier finishes all local rules before it runs V9 and V11 to V15.** A green case of
  a local rule can break a flow rule. For example, it can read an unassigned temporary.
  The helpers `green` and `green_func` accept a flow violation, and `flow_green` accepts none.
  A green `.fir` file that runs `verify` keeps all rules. `//! panic:` matches a
  substring, so a red file whose text passes 100 columns drops the prefix `fir.verify: ` (T-233).
  **The pass `run` writes a report in place of the module** (`test/fir/run/`, `spec/fir.md`
  16.3): what the run wrote to the descriptors 1 and 2, then one line for its end. The tests run
  with the real `--std-dir`, so a failed check writes the message of `std.rt`. `run_tests.py
  --run` (ctest `fir-run-tests`) runs each function of each test under the pass `run` in place of
  the passes of the test, with 0 for each integer and `false` for each `bool`, and counts the
  ends. A function whose parameter takes no such value, a run past 10 s and a test that expects a
  panic or a diagnostic cannot run, and the harness counts each with its reason; it fails only
  when the compiler fails. It found two defects before its first commit: a read of a `void`
  local and the loop of `green_constant_pruned`, which never ends, also natively.
- **The run corpus holds fir.interpreter against the native checked build** (ctest `fir-run`,
  `spec/ownership-design.md` 3.5). `test/fir_run_test.py` runs each program of `test/lang/run` and
  `test/lang/programs` under `fort --fir-run` with its flags, without `--release`, its arguments
  after `--` and its stdin. A program whose stderr holds `the run calls '<name>', which the
  interpreter does not run` is `outside`. Each other program is
  built in the checked mode with the same flags and run with the same input, and the two must give
  the same stdout, stderr and status. The script prints the three counts, the count of the outside
  programs for each function, and its time; the ticket log holds the measured numbers. A program
  of the corpus that prints an address cannot pass, so the corpus holds none. The ctest passes
  `--events`, so each run has `--fir-events`: the comparison of stderr leaves the event lines out,
  and only the programs of `EXPECTED_EVENTS`, each with its ownership defect, may make an event.
  A new program that leaks makes the test fail; fix the program or list it with its defect.
  One program differs and is pinned (`PINNED_DIFFERENCES`): `run/errors/060` forges an owner of
  the address after the last byte of an allocation, and the two runs report its `invalid
  release` at two `del`s. The script holds the stdout and the end of the stderr of each run, and
  `test/fir_run_rules_test.py` (ctest `fir_run_rules_selftest`) holds both rules of acceptance
  with no build. A program whose C files act before `main` (a constructor) calls C first in
  `main`, so that the interpreter reports it as `outside` (`run/errors/067`).
- **The suite of fir.shadow derives each report from the design** (`test/fort/fir/shadow_test.ft`).
  Each event of `spec/ownership-design.md` 3.4 has a run that makes it and a run at its boundary
  that makes none: the first and the last byte of an allocation and of an owner word, a span of
  length 0, a `del` of null and of an interior pointer, a cycle of two owners, a tag through a cast
  to `u64` and back, and a kept frame tag. The group `forged` holds 49 runs: each step of the
  derivation that `spec/ownership-design.md` 3.3 lists reaches a run with no event, and each kind of
  access through a value, the whole place of a `del` included, reaches a run with one. Four fort
  cases hold a `del` through a forged pointer, a panic message in a buffer of the run and of its
  caller, and the `dead` of a `u32` that shares a word with a live `u32`. A frame holds its locals
  in the order of their numbers, so `&y + 8` reaches `x` in most of its cases. A store of a byte
  beside an owner word goes through an address of the same local, because a byte of the next local
  or of padding through `&p` is `forged`. A person derived each expected report from the design; no
  case was blessed from a run. `run_env.events` turns the report of the events on. Four cases hold
  the cycle mark of a `leak at exit`. One allocation owns itself, and one stands below a cycle. Two
  links stand below a link that a shallow `del` leaked. One run has both kinds and gives two events
  at one location. The rows `leak-at-exit` of `tools/mutations/shadow.json` hold the mark.
- **The oracle test holds a rule against the runs of the oracle** (`test/fort/owner/oracle_test.ft`,
  `spec/ownership-design.md` 3.6). It checks a batch of fort source in a sandbox, lowers each
  function, runs the pass of the rule on it and runs it in `fir.interpreter`. A site is a function
  and the location of a `check(overwrite: p)` or of a store that needs a proof, and the lowering
  puts the store at the location of its check (`spec/fir.md` 9.3), so the two share a site, which is
  rejected when the pass proves either not. An `overwrite` event at a store into a place of an `own`
  reference type marks its site. A site with no error and such an event is a false accept, which
  fails the test. A site with an error and no such event is a false reject, which the test counts.
  The sets are the hand cases of the design reviews, an accept case and a reject case for each item
  of design 5.4 that the rule uses, and the seeded family and the shapes of
  `test/fort/support/generator.ft`. The typed family of that module has tests of its own, and the
  same rule judges it (the entry on the typed family below). The test keeps only the functions
  that check, lower and verify: a function whose lines hold a
  diagnostic leaves its batch, and the test checks the batch again. Two checks at one location stop
  the test, because their verdicts would join. The expected stdout holds every count and the ends of
  the runs of each set (return, exit, abort, trap, outside, fault), so a change of the pass or of
  the oracle changes the text. A person derived each reject line of the hand and item cases from the
  rule; the counts of the families are measured. `tools/mutations/oracle.json` holds the mutants of
  `owner.place` and `owner.prover` that prove too much, with the oracle test as its one stage. The
  log of a round says whether the test printed a false accept or only a changed count.
  **The gate judges each item in a closed world.** A rule of the compiler refuses an item in one of
  three ways. The pass gives one of its functions an error of D17.11, D17.20 or D17.21. The pass
  leaves a site of `--leak-report` or of `--whole-store-report` with no proof. The item holds a
  one-operand `del` of a span of owners (`--span-del-report`, D17.9). The gate runs
  `fort.fir.release` too: the item of a `del(s, d)` whose drop is not release-only gets the error
  of D17.9 (`judgement.refused_drain`, the case `drop_store`). An item also takes each rule of each
  item whose function it names (`refuse_callers`). **One rule gives each event of each run its
  ruling** (`judgement.ruling_of`, `test/fort/support/judgement.ft`). The gate of this test, the
  typed family and the form corpus (`forms_test.ft`, `run_cell`) call it. 6 files in `test/` read
  the events of a run: `grep -rlE 'sh\.events\.items\[|events = true' test --include=*.ft` printed 6
  names on 2026-11-14. 3 of them give each event a ruling, and each takes it from `ruling_of`:
  `judgement.collect`, `oracle_test.collect` and `forms_test.run_cell`. 3 give no event a ruling, so
  they call no rule. `owner/whole_oracle_test.ft` reads the event text of `run_env` and matches an
  `overwrite` to a whole store site of the prover: a proved site with that event is a false accept
  of the prover. `fir/shadow_test.ft` and `fir/interpreter_test.ft` hold the event text of
  `fir.shadow` itself. The site checks of `oracle_test.collect` (`collect_leak`, `collect_use`,
  `is_own_store`) match an event to a site in the same way. This command counts the calls of a rule
  outside `judgement.ft`, with the comment lines out: `grep -rnE
  '\b(is_error|is_trusted|ruling_of|rule|is_silent)\(' test --include=*.ft | grep -v
  '^test/fort/support/judgement.ft:' | grep -vE '^[^:]*:[0-9]+: *//'`. It printed 11 lines on
  2026-11-14: the definition of `disposition.is_error` (1), the unit tests of the rules with
  events that they make (`disposition_test.ft` 1, `judgement_test.ft` 5), the gate (3:
  `ruling_of`, `is_trusted` for the count of the trusted kinds, and `is_silent` for the end of a
  run) and the form corpus (1: `ruling_of`). The rule reads the one table of the
  event kinds first (`disposition.is_error`, `test/fort/support/disposition.ft`). That function
  reads the kind of the event, its cycle mark and one flag of its location. The flag says that a
  `leak` stands at the `dead` marker of an abort block (`judgement.at_abort`). An exit into an
  abort block has no obligation (D17.20), so that `leak` is no error. A `leak` at a scope end
  before a `panic` is an error. The test holds no list of event kinds or statement forms that it
  does not judge. The table `TABLE` has one row for each event kind. An `overwrite`, a `leak` and a
  `use after move` are errors. A `leak at exit` is an error unless a cycle of owners holds its
  allocation. The table trusts the other 6 kinds (A1, A2, A8), and `is_error` gives `false` for
  them. **The rule takes an event of a trusted kind as an error too** (`judgement.is_trusted`). So
  each of the 10 kinds is an error in each family. The two exceptions are the `leak` at an abort
  block and the `leak at exit` of a cycle. Before the join the typed family had that rule, and the
  gate of this test did not judge the 6 kinds. The one rule is the rule that rejects more.
  `disposition.index_of` is a `switch` with no `default`, so a new event kind is a compile error
  there (D7.7). `disposition.is_complete` holds the order of the rows, and the oracle test stops
  first when it fails. `test/fort/owner/disposition_test.ft` holds the table and the error kinds
  for each cycle mark and each flag. **A report line takes only an event of the kind that its
  option owns, on the line that it names** (`judgement.rule`, `judgement.reports_at`). An error of
  the pass refuses the program, so an item with an error gets no ruling for its events. A line of
  `--leak-report` takes a `leak`. A line of `--whole-store-report` takes an `overwrite`. Each of
  the two names a function, and it takes no event of another function: a FIR text gives two
  functions the same lines. A line of `--span-del-report` takes a `leak` on the line of its `del`,
  and the checker writes it with no function. A line of `--leak-report` at a `cast` names each
  `del` of its function that frees an object with no owner by its type too
  (`judgement.name_bare_dels`): the owners of the object of the `cast` leak at that `del`. It
  names them only when its function has 1 `cast` statement (`judgement.cast_count`). With 2 or
  more, the line cannot tell the `del` of the result of the reported `cast` from the `del` of the
  result of a `cast` that the pass proved, so it names no `del` (`two_casts` of the hand batch of
  `judgement_test.ft`). No
  report option owns another kind, so no line takes a `use after move`. No line takes a
  `leak at exit`: that event stands at the last statement of its run and not at the statement that
  lost the allocation. Before the join, a line of `--leak-report` excused each `leak` and each
  `leak at exit` of its item on each line. An error event that no rule takes fails the item, also
  an item with a report line. **`judgement.KNOWN` is the one list of the known failures of the
  closed-world tests.** A row gives the count of the failures of one unit with one class. The
  units are the 3 sets of this test (the hand items with the FIR cases, the seeded family, the
  shapes) and the 8 parts of the typed family. A failing item of this test has the class of its
  first error event (`judgement.class_of_event`): `released` for a `use after release`, `scope`
  for a `use after scope`, and no class for each other kind. A `use after move` reads the moved
  tag of its access (`fir.shadow`): `moved` when no frame held the vacated slot (an owner that is
  no local), `callee read` when a frame other than the one of the slot read it (X2 of
  `spec/ownership-design.md` 3.4), and no class when a function read a vacated slot of its own
  frame (rule (b), D17.21). The gate also fails an item with no error event of the pass when a
  run of it ends in a fault that `judgement.is_silent` reads, as the typed family does
  (`judge_end`); such an item has no class. 176 runs of items with no error of the pass ended in a
  fault on 2026-11-14, and each holds an error event or ends in `null dereference`, so none fails
  for this rule. `judgement.hold_known` stops the test when a set has a failure with no class, and
  when the count of a class is above or below its row (`known_stop_test.ft` holds the stop). So
  a count of `KNOWN` goes down only, in the change that makes its item pass, and it goes up only
  with an edit of the list. The list has 29 rows and the total 773. The hand set has 14
  (`released` 11, `scope` 2, `callee read` 1), the seeded family 97 (`moved` 1, `released` 96),
  the shapes 18 (`released`) and the typed family 644 (`moved` 585, `callee read` 42,
  `span pointer` 13, `range callback` 4). The lines `known:` of `judgement_test.ft` print each sum.
  The gate did not count the 127 items of the classes `released` and `scope` before the join. The
  last line of the expected stdout gives the events of a trusted kind in the items that the
  compiler accepts with no error and no report line: 125, of them 123 `use after release` and 2
  `use after scope`. `FLOORS` holds the least count of accepted items of each family, and
  `hold_floor` stops the test below it. So a family that accepts no item stops the test. `FORCED`
  runs a case of `GATE_CASES` with a chosen set of report lines and no error. Each of its 52 rows
  names the line of each report line and the event kind that then fails the item, and another
  verdict stops the test (`run_forced`). The rows hold that a line of one rule takes no event of
  another rule and no event on another line. **The judge and the pass call the same functions of
  `fir` and `types`.** This command lists them:

      comm -12 \
        <(grep -v '^ *//' test/fort/owner/oracle_test.ft \
          | grep -oE '\b(fir|types)\.[a-z_0-9]+\(' | sort -u) \
        <(cat src/fort/owner/*.ft | grep -v '^ *//' \
          | grep -oE '\b(fir|types)\.[a-z_0-9]+\(' | sort -u)

  The command reads only `test/fort/owner/oracle_test.ft` and only the modules `fir` and `types`.
  It prints 13 names. The support files of the test add 3 names, and none of the 3 has a `bool`
  result: `ast.ast_len`, `fir_print.print_symbol` and `session.diags`. So the test and the pass
  share 16 functions, and 4 of them have a `bool` result.
  A mutant of a function of that list with a `bool` result changes the pass and the judge together.
  Those functions are `fir.term_is_abort`, `fir.stmt_reads`, `types.type_is_owning_aggregate` and
  `types.type_is_reference`. So each needs a case for each branch. `tools/mutations/oracle.json` has
  19 rows for the 4 functions: 6 rows D17.20-abort, 3 rows D17.11-reads, 5 rows D17.20-owning and 5
  rows D17.1-reference. `fir.stmt_reads` has 6 `if` conditions, and
  `types.type_is_owning_aggregate` has 4. Each of the other 2 functions is 1 `return` expression
  with no `if`. **`oracle_test` does not hold 3 of those 10 conditions.** A mutant of each of the 3
  passes the test. Each reason below has the mark `read`: code was read, and no compiler build
  measured the reason. The first condition is `t->layout->state == layout_state.l_error` in
  `types.type_is_owning_aggregate` (`src/fort/types.ft:766`). A mutant that returns true there
  passes. The reason (`read`): a struct in error does not reach the pass. The second condition is
  `i != 0` in the `del` branch of `fir.stmt_reads` (`src/fort/fir.ft:1142`). A mutant that lets a
  `del` read its place 2 times passes. The reason (`read`): 3 of the 4 loops of the pass over
  `fir.stmt_reads` return before the loop for a `del`. They are in `prover.gen_reads`,
  `prover.apply_scratch_reads` and `alias.apply_reads`. The loop of `place.apply_fresh_reads` clears
  1 bit of the fresh set, and a second clear changes nothing. The third condition is
  `s->kind != stmt_kind.st_assign` in `fir.stmt_reads` (`src/fort/fir.ft:1148`). A mutant with no
  such guard passes. The reason (`read`): only a `live` and a `dead` then go on. `fir.stmt_live` and
  `fir.stmt_dead` set no `value`, and a zero `value` has 0 operands. No row and no measured mutant
  changes the condition of the panic in `types.type_is_owning_aggregate` (`l_resolved`). There,
  the mutant that drops `e->is_own` and the mutant `layout->owning || true` go red only by pinned
  lines, with exit 0 and no panic.
  **In the table flow, 8 of the 19 rows stop when the compiler with the mutant builds `std`.** The 8
  rows are D17.20-owning-none, D17.20-owning-struct, D17.1-reference-none, D17.1-reference-void,
  D17.1-reference-pointer, D17.1-reference-span, D17.1-reference-string and D17.11-reads-none.
  `tools/mutate.py` builds a compiler with the mutant, and that compiler builds the test. For these
  8 rows the table flow holds "the compiler with the mutant does not build `std`". It does not hold
  the case of the row. A second flow puts the mutant only into the modules that the test imports.
  There, a compiler with no mutant builds the test from a tree with the mutant in `src/`. In that
  flow, 1 of the 8 rows has a new case that goes red by itself: `string_owner` for
  D17.1-reference-string. No checked-in tool runs that flow.
  `fir.term_is_abort` gives the flag of an abort block. The case `before_check` of the gate holds a
  block that ends in a `check`, and `abort_block` one that ends in a `panic`. The FIR case
  `leak_abort` holds a block that ends in a `trap`, and the case `unreachable` of the gate one that
  ends in `unreachable`. `fir.stmt_reads` gives `take_named` each operand of a statement. The FIR
  case `value_call` and row accept-value-caller of `tools/mutations/disposition.json` hold a
  constant that an assignment reads. The FIR case `const_call` holds the callee operand of a call
  through a value. **The test holds the `del` branch of `fir.stmt_reads` only through the pass.**
  Row D17.11-reads-del takes two false rejects of the FIR case `del_join` from the pinned stdout,
  and no panic stops the test. The judge does not show that mutant: `take_named` reads a constant of
  a function, and a `del` reads a `move`. With the mutant in `take_named` alone, the stdout of the
  test does not change. For `types.type_is_owning_aggregate`, the hand case `fa1` holds a fixed
  array of `own` pointers. The case `nested_array` of the gate holds a fixed array of a struct that
  owns. For `types.type_is_reference`, the case `string_owner` of the gate holds a `string own`. The
  sandbox runtime (`test/fort/support/run_env.ft`) holds `void* own` and an owning span. With a
  mutant of either, it does not check, and the test stops at the first batch. A new function that
  the judge and the pass both call needs a case and a row for each branch. **The case `whole_chain`
  is no item of the hand set** (`GATE_ITEMS`). Its store of a whole struct goes over the owner of an
  allocation that owns a second one. A line of `--whole-store-report` does not excuse the `leak at
  exit` of the second allocation, and the rows of `FORCED` for the case hold that. Only `FORCED`
  runs the case, and the test stops when no row of `FORCED` names it. **No test holds that the
  compiler gives `whole_chain` only the whole line at this revision.** The rows of `FORCED` set the
  lines by hand. **The row `leak at
  exit` judges only a run of a program whose `main` returns.** `shadow.test_exit` gives that event,
  and the interpreter calls it only there (`interpreter.run_program`). So the gate judges that kind
  in the hand cases and in the seeded family only. A run of the shapes or of the FIR cases runs
  one function and gives no such event. The expected stdout of the test holds each count of the
  gate. The site counts below stay as the report of each rule, and the rows of
  `tools/mutations/oracle.json` read them. `tools/mutations/disposition.json` holds the gate, with
  the oracle test as its one stage. Its rows mute an error kind, change `judgement.KNOWN` or
  `FLOORS`, take the report lines of one option from each item, or let a line take more.
  The table has 57 rows. `tools/mutate.py` counts a row as caught when the stage gives a `FAIL` line
  of `test/lang/run_tests.py`. On 2026-11-14, 12 of the rows and then 6 more, 4 of them new, ran
  through `tools/mutate.py --only` on the named native host (arm64 Darwin, host build, `--runner
  'bash -c'`), and each gave such a line. On 2026-11-13 a script on that host caught each of the 50
  rows of that day by a stop of the gate. The Linux VM ran no row. Its `build` reads
  `disposition.ft`, `judgement.ft` and `oracle_test.ft`. The row event-kinds of
  `tools/mutations/shadow.json` adds an event kind, and the disposition test does not compile.
  **The exhaustive family of 97 statements is gone.** Until 2026-11-13 `generator.ft` held the
  lists `PRELUDE`, `VOCABULARY` and `PROLOGUE`, and the oracle test judged the 19,014 functions of
  at most 2 statements over them. That family gave events of 3 kinds, `overwrite`, `leak` and `use
  after move`, and 1 failing item. Its class is `callee read` (X2): a callee reads the vacated
  slot of a local of its caller. The 8 parts of the typed family gave 46,529, 3,775 and 1,232
  events of those 3 kinds before the operation `callee read`, and no failure of that class. So
  the operation `callee read` of `OPERATIONS` (with the callee `PEEK`) and the storage class
  `argument` of `STORAGES` came first, and the typed family gives the class now: 42 failures of
  the 8 parts. The pass proves no exit of a local whose address went to a callee when a call
  follows, so the class needs `argument`, which releases its place with no call at the end. The
  function of that failing item is the hand case `vacated_view` now. The site lines of the family
  left the expected stdout with it. The largest held 85,958 sites of the overwrite rule with 0
  false accepts. The hand cases, the seeded family and the shapes print their site lines as
  before. The removal took no mutation row from the oracle test. Before it, the test alone caught
  193 of the 280 rows of `tools/mutations/oracle.json`, `aggregate.json`, `leak.json` and
  `vacated.json`. After it, the test catches each of those 193 and 2 more, compared by row on a
  host with the debug preset.
  **The test holds part 1 of the leak rule of D17.20 too.** An exit site is a function and the
  location of a `dead` of an owner local outside an abort block, or of a `return`, and a `leak`
  event at it is in the scope of the rule. The sites come from the FIR, and the exits of the proof
  only mark them rejected: with sites from the proof alone, row D17.20-dead of
  `tools/mutations/oracle.json`, which drops each obligation of a `dead`, changed only counts and
  printed no false accept. The run reports a `leak` with no tag, at the item where the count of the
  allocation becomes 0, and the `dead` markers of one scope share a location, so the test moves each
  `dead` to a line of its own from `DEAD_LINE` before it proves and runs the batch (`relocate`); a
  `dead` changes no fact and no run. Without the move, a `leak` of a struct local at a closing brace
  would mark the site of an `own` local at that brace. The move gives each `leak` of two locals at
  one brace its own event. So a change of the move changes the counts of the line `gate leak` with
  no change of a run. **The owners at one `return` share one site, and their `leak` has no tag.** So
  one owner that the pass does not prove at a `return` hides a wrong proof of another owner at that
  `return`: the site is a reject with an event either way. The parameters and the temporaries end at
  the `return` together, and only a tag on the event would part them. A function can have a
  parameter or a temporary of an owning aggregate type. A `leak` at its `return` marks no site of an
  owner local (`unsure`). No event tells that `leak` from the `leak` of an owner local. **No other
  condition of
  a run keeps a `leak` from its site.** An owner that a store puts into dead storage is a defined
  leak (D10.7, `spec/ownership-design.md` 3.4) and no event of an error kind. But a test that kept
  each `leak` of a run with a `use after scope` from its site hid two false accepts of mutants
  (`dangle_mix`, `late_dangle`). The access and the leak need
  not touch one owner. Such a case stands in `test/fort/owner/prover_test.ft` with a comment,
  and not in the oracle sets. The exit cases (`EXIT_CASES`) hold one case for each exit kind, and
  the seeded family inserts into them as into the hand cases.
  **The test holds part 2 of the leak rule too.** A site of part 2 is a function and the location of
  a `del` of a `T* own`, or of a `cast` whose operand moves a `T* own`, where `T` holds an owner by
  the checker's mark of its type (`holds_owners`), and not by `owner.place`, so that the sites come
  from the FIR and a pass that lists no obligation has a site too. The test reads the operand of a
  `cast` and not its target type, which the pass reads, so it copies no condition of the pass: a
  `cast` to a pointer to `T` is a site that the pass does not reject, and its object leaks at the
  `del` of the new pointer, which has a site of its own. The run reports a `leak` at a `del` that
  frees an object with an owner slot of a live allocation, so the event marks the site of that
  `del`. No event stands at a `cast`: a `leak` at a
  `del` of a pointer to an object with no owner by its type comes after a `cast` that hid the
  owners, and it marks the `cast` sites of its function, or of the batch when its function has
  none; with no `cast` site the test counts a false accept. So a hand case with two `cast` sites
  of one function cannot tell them apart. A `leak` at a `del` of a span marks no site of part 2. A
  one-operand `del` of a span whose elements hold owners gets a line of `--span-del-report` (D17.9).
  That line excuses the `leak` at its `del` and no other event. The cases of part 2 (`DEL_CASES`)
  give each kind of site, and the
  seeded family inserts into them. A set prints its line of part 2 only when it holds a site of
  part 2. So a case with
  none adds no line to the expected stdout. A store through a view after a proved `cast` gives the
  object an owner that the `del` of the new pointer leaks, and no site has that event, so the case
  would count a false accept: it stands in `test/fort/owner/prover_test.ft` (`cast_alias` with a
  view of the old pointer) with a comment, and not in the oracle sets. Since 2026-11-11 the case
  is a defect against the gate of D17.11 that a later change closes (`spec/fir.md` 11, Inner
  owners). The form with a view of the new pointer does not compile since D3.14 refuses a cast
  that hides an owner place, so `cast_view` is gone.
  **The test holds the tests against null of D17.11 gen rule 6 too.** The items `test_null`,
  `test_loop` and `test_alias`, the exit case `tested` and the part 2 cases `tested` and
  `tested_field` give each edge and a call or a store after the test. The rows `if empty`,
  `if live`, `while` and `choose load` of `generator.OPERATIONS` test the place of each cell of the
  typed family against null. Only FIR text puts a
  statement between the read of a test and its `switch`, so the FIR cases `null_call`,
  `null_alias`, `null_place`, `null_temp` and `null_stale` hold those kills, and `null_leak` and
  `null_del` hold the edge of the other value. **A seeded case names no place that a loop of the
  case tests**: the seeded family inserts a store into each place before the end of the loop body,
  and the loop then never ends. With `l->head` in the places of `tested_field`, the test ran for
  more than 8 minutes before it was stopped, with no line of output past its buffer.
  Parentheses around a place, a type or an array element type preserve its storage.
  A missing marker can make the checker reject `seeded_put(&a[0])` for a fixed array.
  A span needs no marker for this operation. A text search missed decrements and
  counted writes in sibling blocks. Use the parsed syntax of each edit to find
  writes in the scope of a local or parameter. A direct store to an imported field
  uses the binding. Follow an index only for a known fixed array. Check the generated
  declaration before the oracle filters variants. See `test/fort/owner/seeded_test.ft`.
  An insertion before the first switch label broke the syntax of a seeded variant.
  Keep that item out of the shared text. Check the two adjacent items and retain
  the marker assertion in `check_batch`. See `switch_edits` in `test/fort/owner/oracle_test.ft`.
  Variant 52 of `k2o` lost the only write to `H`. It passed beside variant 54 and failed
  alone. Give each shared mutable global an address use in the inactive prelude arm
  (D21.2). Keep the original declarations and line numbers. Test the isolated item
  and both orders of the pair in `global_edits`.
  **The test holds refinement R6 of the kill rules too** (D17.11, Borrows; `owner.alias`). The
  hand cases `k2` and `k2r` to `k2l` bring the address of a memory local `x` to a store through a
  pointer by each path of R6: a call argument and a call result, a memory local that a callee
  writes (`n4a`, the case `n4` of the design for rule (a)), a store into a global and through a
  pointer, an integer that a store puts into memory, a join and a back edge; each run overwrites
  `x`, so a mutant that drops one path prints a false accept; `k2v` stores through a pointer that
  it loads from a global with no copy into a local. D3.14 refuses `cast(&m, u64 mut*)`, so `k2i`
  gets its view of the slot `m` from `libc.memmove`; the call kills the fact of `x`, and a
  `del(x)` after it makes `x` empty again before the store of the integer. `k2o` and `k2p` store
  through an `own` pointer and a parameter, and their runs hold that R6 may keep the fact of `x`.
  A step that no run can show, such as a comparison that carries an address or the frame of an
  aggregate `_0`, stands in `test/fort/owner/alias_test.ft` over FIR text, and the rows
  `D17.11-alias` of `tools/mutations/emptiness.json` hold it there. A case of `alias_test.ft` frees
  its memory local before any call that follows its check: a call kills each fact of a memory
  local, so a call between the `del` and the exit makes the exit unproved for a reason that is not
  R6.
  **The oracle reports an access through a forged pointer as `forged`**, a break of A8
  (`spec/ownership-design.md` 3.4). D10.7 states A8 as a guarantee of the compile-time rules of
  D3.5, D3.14, D6.9 and D17.13, so a program that compiles makes no such access unless C breaks
  A7; a FIR test still can. A FIR run that writes `x` through the address of `y` plus 8 reports
  `forged` at the access and no event after it, so the test counts no false accept there, though R6
  may keep the fact of `x`. Each set prints its count of `forged` events on its line `gate forged`.
  A second line gives its rejected sites that have no event at or after a `forged` event of their
  function. Such a site is no false reject, because the run reports no event after `forged`.
  The generator forges no pointer to a local, and no hand case does: no cast makes a pointer from an
  integer (D3.14), so a shape
  lends through `cast(x, i32*)` where it kept a `u64`, and `g4` reads no pointer back after its cast
  to `u64`. So each set prints 0 `forged` events, and the other counts did not change when the event
  came (measured).
  **The test holds part 1 of the leak rule on the owning aggregate locals too** (D17.20). A site
  is a function and the location of a `dead` of a local of an owning aggregate type outside an
  abort block, or of a `return` of a function with a parameter or a temporary of such a type, from
  the FIR, or of an exit of `proof.aggregates` (`add_aggregates`). The site is rejected only with
  the error of the function (`prover.has_error`), so a mutant that drops the error prints false
  accepts. Each `leak` event marks the site at its location. The
  event at a `return` does not say which owner leaked, so an exit of an owner local that the pass
  does not prove at that `return` rejects the site too. Such a masked site hides a wrong proof of
  the aggregate, so each set prints its masked sites and those with an event, and the case `masked`
  holds one. The cases of `AGG_CASES` give each exit kind, a callee that frees the local through its
  address (a false reject that a summary of the callee (R1, dropped, `spec/ownership-design.md` 7)
  can prove), an owner on some paths, a fixed array and a nested struct, and the seeded family
  inserts into them.
  A deferred block of several lines in a hand case lets the seeded family put a store into it,
  which expands at two exits with one location: two checks there stop the test, so each deferred
  `del` of `AGG_CASES` takes one line. Each set has 0 false accepts, and the expected stdout holds
  its false rejects.
  **The test holds rule (b) of D17.21 too.** A site of rule (b) is a function, the location of an
  item and a local whose owner the item reads, from `proof.uses`, rejected when the pass does not
  prove the use and `prover.has_error` holds, so the test holds the verdict of the error and the
  row D17.21-error of `tools/mutations/oracle.json` prints false accepts. A `use after move` event
  marks the sites of rule (b) under two conditions. Its moved tag names a local of a function, and
  the frame of that function read the slot (no ` by a callee`). An event of a slot of no local, a
  global or an allocation, marks no site. An event that a callee read marks no site. The gate judges
  such an event as it judges each event. The event stands at the load
  through the null, and it does not name the read of the vacated slot that gave the null, which can
  be an earlier copy (`v = x;` and then `*v`), so it marks each site of its function and local: a
  false accept is such an event with no rejected site of that function and local. So a wrong proof
  of one read hides behind a rejected read of the same local in the same function, and a site with
  no event can count as one with an event (`h4`). A slot that held no allocation gives no moved tag,
  so a local that is null at the entry gives no event. The programs of `USE_CASES` hold rule (b)
  as hand cases, and the seeded
  family inserts into them. A rejected use with no event at or after a `forged` event of its
  function counts apart, as the sites of the other rules do. Each set has 0 false accepts, and its
  false rejects come from three gaps of the rule: a `del` of one element can vacate another element
  of a fixed array, a call can vacate a memory owner, and a store through a pointer ends no state.
  The expected stdout of the test holds the counts. A load of an element of a span after its `move`
  gives no event: the bounds check of the empty span aborts the run first (`use span`). The rows
  D17.21 of `tools/mutations/oracle.json` make the pass prove too much, and each one makes the test
  print a false accept of rule (b); D17.21-test-both needed the hand case `null_edge`, whose load
  stands on the edge where its test finds null. The case `global_ptr` loads through a global that
  holds the address of the owner: no program before it stored a local address into a global, so the
  oracle did not see that the pass named no owner through a global. A seeded variant inserts or
  removes one statement, so a hand case whose loop ends through one statement of its body only can
  run forever: a removed `del`, or an inserted store into the tested place when the places line
  names it, keeps the test true. The first `while_test` hung the test for 30 minutes; its loop now
  has a second exit, a `break`.
- **The form corpus holds each form of the catalogue in each storage class**
  (`test/fort/owner/forms_test.ft`, D17.11, `spec/ownership-design.md` 16). The tables `FORMS`,
  `CLASSES` and `SHAPES` are data, and the test writes one program for each cell of their product.
  `reason_of` gives the reason for which a cell has no program, and `REASONS` holds each reason.
  Each program goes through the steps of `driver.overwrite_entry`: the checker, the lowering, the
  verifier, the three errors of the owner rules and the three reports. Each program then runs
  under `fir.interpreter`, and each event goes through `disposition.is_error`. `KNOWN` lists each
  cell that an owner rule rejects, with its diagnostic and the letter of its class of defect
  (`DEFECTS`). The change that repairs a defect removes its rows and lowers `KNOWN_COUNT`. A cell
  that had a program before a change gets no new row in it. A cell that gets its first program can
  enter `KNOWN` with its class of defect, and the ticket Notes name the owner of the class. The test
  stops when a cell outside `KNOWN` fails, when a cell of `KNOWN` passes and when a cell of `KNOWN`
  fails with another text. The test also runs a program that an owner rule rejects. A run with an
  event of an error kind, or with an exit status that is not 0, stops the test, and no row of
  `KNOWN` excuses it. A cell that had a program and fails is a defect of the change that makes it
  fail. Do not add a row for it. The expected stdout of the test holds each count: the cells, the
  programs, each reason, each form and each class of defect. Read the counts there. The test binary
  takes 2 arguments for a person. `list` prints each rejected cell as a row of `KNOWN`.
  `dump <form> <class> <type>` prints the program of one cell, with each position from 0. Give the
  dump to `fort --check --whole-store-report --leak-report --span-del-report` to see the diagnostic
  of the driver.
- **The typed family judges each function that the compiler takes with exit 0 against the runs of
  the oracle** (`test/fort/owner/typed/`, `test/fort/support/judgement.ft`).
  `test/fort/support/generator.ft` builds the family from three tables: `TYPES`, `STORAGES` and
  `OPERATIONS`. A function tests one place, a value of a type in a storage class, and each statement
  of it is an operation. A text of a table holds codes: `%P` is the place, `%R` its release, `%F` a
  value with a live owner. A code whose form is the empty text has no form in that cell, and an
  operation that names it does not apply there. An operation whose statement repeats the statement
  of an earlier row in a cell does not apply there. So a new type, storage class or operation is one
  row. The expected stdout of `count_test.ft` shows what the row adds. It holds the count of the
  cells, the vocabulary of each cell, the cells of each operation and the functions of 0 to 3
  operations. Each storage class takes the input `live`. The place holds an owner at the entry when
  `live` is true, and the empty value when it is false.
  **The judgement is closed-world.** `judgement.ft` checks a batch of 200 functions of one cell and
  lowers each. It gives each a verdict as a build with
  `--whole-store-report --leak-report --span-del-report` does. The checker, the lowering or the
  verifier gives `refused`. A pass of `owner.prover` or the release-only rule of D17.9 gives
  `rejected`. A report line gives `reported`, and each other function is `accepted`. The compiler
  exits 0 for `accepted` and for `reported`, and the judgement runs each such function with each
  input that it reads. Each event of such a run gets its ruling from `judgement.ruling_of`. The
  gate of the oracle test takes each ruling from the same function, so one rule judges each family
  (the entry on the oracle test above). The rule reads the one table of the event kinds
  (`disposition.is_error`). It takes two events as no error. The first is a `leak` at a `dead` of a
  block that ends in an abort (D17.20). The second is a `leak at exit` of a cycle of owners. It
  takes an event of each of the six kinds that the table trusts as an error, so each of the ten
  kinds of `fir.shadow` is an error. Three report rules take an error, and each needs a report
  line that names the line of the event. A line of `--leak-report` takes a `leak` on the line that
  it names. A line of `--whole-store-report` takes an `overwrite` on the line that it names. Each
  of the two takes an event of the function that it names only. `--span-del-report` takes a `leak`
  on the line of a `del` that it lists. A report line takes no event on another line of its
  function, and the test compares the line and not the column. A path names the entry module only
  when its last component is `main.ft` (`judgement.is_entry`). No report option owns another kind,
  so no report line takes a `leak at exit`, a `use after move` or a `use after release`. A run
  that ends in a fault other than
  `null dereference` with no error event is an error too. A function with an error is a failure.
  **The family gives 4 of the 10 event kinds.** Its runs give `overwrite`, `leak`,
  `use after release` and `use after move`. They give no `leak at exit`, `double release`,
  `invalid release`, `use after scope`, `duplicate owner` and `forged`. So a count of 0 for one of
  those 6 kinds says that no function reaches the kind. It does not say that the compiler holds the
  rule of the kind. The expected stdout of each `part_<k>_test.ft` holds the counts of the part.
  They are the events of each kind and the errors of each kind. The events are those of each run,
  also of a rejected function. The errors are those of the functions with exit 0. Then come the
  errors of the kinds that the gate judges, and those of the kinds that it trusts. Then come the
  events that each other ruling takes, and the runs by their end.
  **Each known failure has a class and a key.** `judgement.class_of` gives a failure a row of
  `judgement.CLASSES`. It reads the kind of the first error, the operation at the line of that error
  and the names of the statements of the function. It reads no run, so its test is necessary for the
  cause of the class and does not prove the cause. In the storage classes `field`, `spanned` and
  `global` the place is no local. So the class `moved` takes each use after move there, and
  `judgement.is_far` reads no statement. In the storage classes `local`, `parameter` and `element`
  it takes a use after move only in the types `box` and `span`. The function must hold a statement
  that vacates an inner owner there. `class_of` asks `is_far` first, so the class `moved value`
  takes a use after move in those three storage classes only. Both classes have one more condition
  there. The place cannot be vacated at the error, in the sense of D17.21
  (`judgement.is_vacated`). A statement of `judgement.VACATES` before the error vacates the whole
  place. Two events end that state: a store into the place (`judgement.FILLS`), and the test of
  `choose load` against `null`. The row `defer` of `VACATES` is the exception: its drop runs at the
  end of its block, so a `defer` before the error vacates nothing at the error. A `defer` counts
  only in a later turn of a loop that opens before it (`judgement.is_turned`), and the test reads
  no fill in that case. A use of a place that can be vacated is a use of a moved local. The use
  rule must reject it, so that failure has no class. The class `moved value` has a second
  condition (`judgement.is_part_vacated`). No statement that moves or releases an inner owner of
  the place can run before the error. `judgement.is_part_vacate` finds such a statement by the text
  of its row of `OPERATIONS`: a `move` or a `del` of `%S` or of `%O`. So a new row of that shape
  needs no change of the judgement. The inner owners of `arr`, `cell` and `nest` stand in the fixed
  storage of the local. So the use rule must reject a use after that statement too. That test reads
  no store and no null test: no event ends the state of an inner owner for it. For both conditions
  a statement can run before the error in two cases. It stands before the statement of the error,
  or a loop holds the error (`judgement.is_error_turned`). A `defer` before the error is no such
  statement for the first condition, as the rule above says. A loop that opens at the statement of
  the error holds it too: the head of a `range` loop reads its collection in each turn. The cause
  of the class `moved value` must be present too. It is a store of `move(y)` before the error, or
  a `self` after it in a storage class whose call moves the place. The class `moved value` has a
  third condition (`judgement.is_between`). No statement before the error can run while the whole
  place can be vacated. Such a statement follows a statement that vacates the whole place, with no
  fill between the two, and it is no fill itself. The compiler must reject the function at that
  statement when the statement uses the place (D17.21). The test holds no list of the statements
  that use the place, so it is true for each statement there. So it gives no class to more
  functions than the use rule rejects, and never a class to a function that the rule must reject.
  A function of 4 operations is the first with such a statement before a store and a use. The
  expected stdout of each
  `part_<k>_test.ft` holds the count of each class and two lines for each failure. The first line
  holds the key of the function: the names of its type, of its storage class and of its operations.
  So a new row of a table moves the key of no function. The second line holds the class, the first
  error, each other kind of error of the runs after `, also`, and the verdict. A function that
  enters the list, one that leaves it and one that changes its class each change a line. A part
  gives the exit status 1 when a failure has no class, and when the count of a class is above or
  below its row of `judgement.KNOWN` (`judgement.known_exit`). So a change that adds a failure of
  a known class is red until it edits `KNOWN` too, and the review refuses that edit.
  `python3 tools/typed_pins.py --fort <compiler>` writes the
  `//|` lines of the 8 parts and of `cells_test.ft` from their runs. It writes no file for a test
  that does not exit 0, and `--check` writes no file and exits 1 on a change. A test name after the
  options, as `judgement_test`, makes it write that test only. The cause of a class is a use that no
  rule of the compiler refuses. D17.21 gives an owner that is no local no obligation. No rule holds
  a view or a pointer into an `own` span after the release of its allocation. No class takes a `del`
  of the collection in the body of its range loop, because the checker refuses that function
  (D17.10).
  **`judgement_test.ft` holds the judgement itself.** It prints `rule` for each kind in each of its
  cases. Then it prints `is_entry`, `named_of`, `reports_at`, `at_abort`, `end_of`, `is_silent`,
  `is_vacate`, `is_fill`, `is_part_vacate`, `class_of`, `class_of_event`, the rows and the sums of
  `KNOWN`, `holds_known`, `known_exit` and `exit_of` over tables. The line of `is_part_vacate`
  holds a count: 3 of the 7 operations on an inner owner vacate it. A new operation on an inner
  owner changes that line. It judges a batch of functions that it writes: each rule that the typed
  family does not reach has a function there.
  `tools/mutations/generator.json` holds 111 rows of the generator, of the judgement and of the
  form corpus in 3 stages: `count_test.ft` with `judgement_test.ft` and `known_stop_test.ft`, then
  `part_6_test.ft` for the 2 rows that change `run_part`, then `forms_test.ft` for the 2 rows of
  the cells of form 7. On 2026-11-13 each of the 91 rows of that day changed a stage on a
  host with the debug preset: 6 rows the exit status of a test, and 85 rows only its stdout. On
  2026-11-14, 12 rows, 6 of them new, and then 12 more, 11 of them new, ran through `tools/mutate.py
  --only` on the named native host, and each gave a `FAIL` line of `test/lang/run_tests.py`. So the
  count of the rules that the test holds is the count of those rows, and a rule with no row has no
  measure. The boundaries of `is_part_vacated` and of `is_passed` have 3 of the rows
  (`judgement-part-vacate-at-error`,
  `judgement-passed-at-error`, `judgement-passed-before-error`). `is_between` has 4
  (`judgement-between-none`, `-fill`, `-filled` and `-defer`). The length test of `is_entry` has 1
  (`judgement-entry-length`), which the line of `std/libc.ft` catches.
  **The 8 parts are the 2-operation family.** Batch `j` of the family belongs to part `j` modulo 8.
  The compile of a part and its run each take less than 30 s in the VM with 4 parts at a time. The
  limit of the harness is 60 s for each step. `cells_test.ft` judges the functions of 0 and of 1
  operation of each cell apart. The compiler accepts the declarations of each cell and its function
  with no operation. A declaration that it does not accept stops a test with the text of the batch.
  Run each compiled test from a directory of its own. `check_env` makes `sandbox<N>` in the working
  directory, and two tests in one directory read the files of each other.
  **The 3-operation mode is not in PR CI.** A compiled `part_<k>_test` with the arguments
  `<operations> <part> <parts>` judges that part of the family of that many operations. It prints
  the same lines, then the text of the first function of each class and of each function with no
  class. It exits 1 only when a failure has no class: `KNOWN` has rows for the parts of PR CI only.
  Compile `part_1_test.ft` once and run `<binary> 3 <k> 400` for each `k` from 1 to 400. Functions
  of 3 operations reach the classes `view` and `moved value`, which the 2-operation family does not
  reach. A `moved value` of a callee needs 3: `callee read`, a statement that vacates, and `self`.
  So those two classes have the count 0 in each `part_<k>_test.ft`, and `judgement_test.ft` holds
  their rules.
  **The judgement gives a class to each failure of 3 operations, and not to each failure of 4.**
  On 2026-11-14, after the operation `callee read` and the storage class `argument`, the binary
  of `part_6_test.ft` judged the whole family of 3 operations in 415 parts (`<binary> 3 <k>
  415`): 4,152,748 functions and 53,790 failures. The classes took `moved` 49,012, `callee read`
  2,341, `view` 1,239, `span pointer` 716, `moved value` 314 and `range callback` 168. No failure
  had no class, and each of the 415 parts gave the exit status 0. Before those two rows, on
  2026-11-13, the family held 3,318,911 functions and 34,858 failures, and the same binary judged
  240 of
  the 18,326 parts of the family of 4 operations (`<binary> 4 <k> 18326` for `k` = 1, 77, 153 and
  so on to 18,165): 1,920,000 functions and 26,138 failures. No run measured the family of 4
  operations after the two rows. 36 of those failures have no class,
  and the 26 parts that hold them gave the exit status 1. Each of the 36 is a `use after move` at
  a `read` or a `load` of an `arr`, a `cell`, a `nest` or a `box`. The key of each holds `self` or
  an operation that stores `move(y)`: `move in`, `swap` or `choose`. That is the cause of the
  class `moved value`. The text of 3 of the 36 was read, and no run measured the cause of the
  other 33. The tests of `is_part_vacated` and of `is_between` deny
  the class: the first reads no fill, and the second counts each statement. So a run of the
  family of 4 operations is red at this revision, and no part of it counts as a pass. A finer
  test in the judgement, or a rule of the compiler for the cause, must come before that family
  joins a gate.
- **The suites of fir.interpreter derive each expected value apart from the interpreter**
  (`test/fort/fir/interpreter_test.ft`, `interpreter_source_test.ft`). Python's integers and IEEE
  doubles gave each value at each boundary of each type when the cases were written: the wrap at
  the width, the sign of `div`, `rem` and `shr`, the overflow tests, the saturation of a float to
  an integer, and the rounding of a 64-bit integer to `f32`. No case makes a NaN: its bits differ
  between x86-64 and arm64. `support/run_env.ft` gives the sandbox a runtime whose failed check
  writes `<line>:<col>: <kind>` and its operands with no path, and a `std.libc` with the externs
  that the interpreter runs; `run_in` runs one function of a parsed module, and `stack_limit`
  lowers the stack limit in bytes for one run. A `bool` argument of `run_in` goes into its
  parameter as a whole byte, so a case can give the byte 2 or 3 and test the low bit of each
  load. A program of these suites runs in the process of the test, so a case that a `--fir-run`
  process ends by a signal stands in `driver_abort_status_test.ft` and
  `driver_trap_status_test.ft`.
- **A test of the FIR lowering compares a whole function, and derives it before the run**
  (T-236). `test/fort/support/lower_env.ft` checks a source in a sandbox whose `std/rt.ft`
  declares the eleven entries of the check kinds and `str_eq`, lowers one function, runs
  `fir_verify.find_violation`, and gives the printed text. A location in FIR is where the parser
  starts the node: the operator of a binary or unary node, the `(` of a call, the `[` of an
  index, the `.` of a field, the `?` of `?:`, and the keyword of a statement or a `cast`. T-236
  took one location of an arm `move(p)` at the name and not at its `(`, and the run showed it.
  Count the column of that token, or compute it from the source text with a script. The sandbox
  runtime also declares the nine print functions and `enum_member` (T-239). A line of FIR can pass
  the 100 columns of a source line, such as a `print_enum` call with its member table, so
  `lower_env.expect` joins a wanted line that ends with `\` to the next entry; no line of FIR ends
  with `\`. Three of T-239's hand-derived texts failed at their first run, and the lowering was
  right each time: a column of `&` read for that of `(`, the `\"` that the printer writes in a
  `bytes` text, and the lengths of `i32[2][3]`, which D3.6 reads like C, two arrays of three.
  Settle a column with a script that prints the column of each token, and a length with D3.6.
  **A change that adds statements to most expected texts re-derives them with a bless run that
  names the kinds of change it accepts** (T-244). The `dead` markers of T-244 changed 61 texts in
  8 suites. For one run, `lower_env.expect` printed the wanted and the lowered text and did not
  panic. A script then wrote a text back only when each difference was an added `dead` line or
  a store whose location alone moved, and it printed each moved store for review. Any other
  difference stops the script and writes nothing. The texts of new behavior are still derived by
  hand before their first run.
- **A test of the build-mode pass runs the verifier on both sides of the pass** (T-247).
  `test/fort/support/pass_env.ft` parses a FIR text against a prelude, or lowers a source, in the
  sandbox of `lower_env`. It runs the verifier, `fir_passes.build_mode` and the verifier again,
  and holds that each block has the number of its position. Give each `check` of a hand-written
  text a continuation of its own: a continuation that a `switch` or a `goto` names too breaks V11,
  and two of the texts of T-247 did so before their first run.
- **A `test/fort` program cannot open `std/rt.ft`, so the compiler holds a runtime signature
  when it compiles the test.** `run_tests.py` runs the program in a `mkdtemp` directory that
  holds only the program, and `check_env` sandboxes get an empty runtime. Write
  `import std.rt;` and bind the entry to a local whose declared type spells the whole signature:
  `fn (i64, u64, char*, u32, u32) noreturn bounds = rt.fail_bounds;`. A declaration that differs
  is a compile error, and the run then holds the module's table against the same spelling.
  `test/fort/fir_terminator_test.ft` holds its eleven check rows this way (T-213).
- **A test that drives a program over a pipe must size the script against the pipe, which holds
  64 KiB.** Nothing drains the pipe while the program under test reads it, so a script above the
  capacity blocks the writer -- the test itself -- and the run dies at `run_tests.py`'s 60 s
  timeout with no output to read. `test/lsp/lsp_protocol_test.ft` writes its whole script and
  closes the writing end before the server starts, which is safe for the few hundred bytes of a
  recorded exchange and for the answers, which are smaller. A script of two thousand messages
  goes through a **file** instead (`io.write_file`, then `io.open_read`), which has no capacity:
  `test/lsp/lsp_server_lifetime_test.ft` does that, and the harness gives each test a directory
  of its own, so the file is the test's alone (section 3). Two pipes and not one, when the
  program answers: one for its input, one for its output, and the output is drained after the
  loop ends (T-064).
- **A binary a CMake target builds needs a test that executes the binary**, and a suite of the
  modules inside it is not that test. Every `test/lsp` suite of `src/lsp` drives the modules in
  one program of its own, so `src/lsp/main.ft` and the wiring around it -- stdin and stdout as
  the descriptors, the loop's status as the process status -- were covered by nothing until
  `test/lsp_binary_test.sh` fed the binary a recorded script (ctest `lsp-binary`, labels `lsp`
  and `integration`). Hold such a script against a wrong binary before
  trusting it: this one exits 1 for `/bin/cat` and for `build/<Host>/<preset>/fort` (T-064).

- **`library-interface` holds the interface file of `std` against its sources** (D9.11).
  `test/library/interface_test.py` writes the interface with `--lib std <std> --emit-interface`
  twice and from a copy of the root at another path, and requires the same bytes. It then builds
  `test/library/checker.ft`, a program over the compiler modules that loads a program with
  `modules.use_library` in place of the standard library directory. A program that imports every
  section must check clean, and the writer must write each section that a check read as the same
  text. Each program of `test/lang` must then give the same error lines and status against the
  interface as against the sources; notes are not compared, because a note can point into the
  interface file. The checker reads the text of `--emit-interface` with no artifact, and only a
  program over the compiler modules can write a checked section again, so `--use` does not
  replace it.
- **`library-artifact` holds the artifact of `--lib std` against a reading that shares no code
  with the compiler** (D9.11). `test/library/artifact_test.py` builds `std.flib` twice and
  requires the same bytes in each file. It writes the manifest from the table of toolchain.md 2.2
  with Python's hashlib and requires the same text. It verifies the IR module of the library and
  of the other target, from a root that it assembles for that target. Each program of
  `test/library/programs` must give the same stdout, stderr and status when it is built with
  `--use std=<artifact>` as when it is built whole, and each `declare` line of its entry unit
  must carry the types of the definition in the library module. The archiver of macOS writes the
  time stamp of
  each member unless `ZERO_AR_DATE=1` is set (probed with `/usr/bin/ar rcs` twice over one
  object). The compiler sets it for the archiver (toolchain.md 2.1, step 8), so the test removes
  it from its environment, and on macOS the two archives are equal only through the compiler.
  GNU ar 2.42 of the VM writes zero stamps by default. The module
  suite `driver_artifact_test.ft` runs the build with a `--cc` and an `--ar` that are scripts, so
  the bytes of each file are known; only the ctest runs the real tools.
- **`library-use` holds the run corpus of `test/lang` built against `std.flib`** (D9.11).
  `test/library/use_test.py` builds each program whose kind is `run` twice, with `--std-dir` and
  with `--use std=<artifact>`, and requires the same compile status and, from the two programs,
  the same stdout, stderr and status. It also verifies the IR module of each entry unit. A
  used library must have the build mode, the bounds mode and the configuration of the build, so
  the script builds one artifact for each set of `--release` and `--cfg`
  that the programs give. A program with `//! link:` helpers is compiled with `-c` and linked by
  hand, with the `lib.a` after the helpers. The program of `test/library/chain` is built against
  `std.flib` and two more libraries, `zzz` using `aaa`; GNU ld resolves archives in the order of
  the line, so it refuses `main.o aaa.a zzz.a`, and only the link order of module-system.md 10.4
  links it. The artifact is built from the `--std-dir` of the
  whole program, so a path in a runtime error message is the same in both builds (D11.4) and
  stderr is compared byte for byte. The module suite `driver_use_test.ft` runs `--use` with a
  `--cc` and an `--ar` that are scripts, and it forges manifests to reach each refusal of
  toolchain.md 1: a cycle of used libraries comes from no build, because a build of `a` against
  `b` must name `a` with `--use` when `b` uses `a`, and `--use` of the `--lib` name is refused.
  Each program is built against `std.flib` twice with one cache directory, so the warm build links
  the object that the fill build stored and must give the same outcome.
- **A library build of a test reads and writes the cache, so name its cache directory** (D9.11,
  toolchain.md 2.3). By default `--lib` writes `<root>/.fort-cache` and `--use` writes
  `<entry dir>/.fort-cache`, which puts entries into `test/lang` or a standard root. The scripts
  of `test/library` pass `--cache-dir` in their temporary directory; `find test std -name
  .fort-cache` after a `use_test.py` run gave 0. A suite that builds one unit twice and asserts
  the compile line gets a hit the second time: `driver_use_test.ft` calls
  `sandbox_tree.remove_caches()` (`test/fort/support/sandbox_tree.ft`) before each build, so its
  builds compile as before, and `driver_cache_test.ft` counts the compile lines of hits and
  misses. `library-cache` (`test/library/cache_test.py`) builds `test/library/chain` cold, fill
  and warm with the real tools and holds the rebuild rule over an edit of a body and of a
  declaration.

## 5. Product tests and the fixed point

- Product tests use `build/<Host>/<preset>/fort` and `build/<Host>/<preset>/std`. They do not
  compare the C compiler with the fort compiler.
- The ctest `fixpoint` compiles HEAD twice. It compares the two LLVM modules and the two compiler
  binaries. It also verifies both modules with LLVM. It does that in two build modes: checked
  and `--release` (T-261). CI runs it on the Linux and the Darwin
  runners (`notes/environment.md` 7).
- A successful native build proves the bootstrap edge. The C compiler builds bootstrap-1.
  Bootstrap-0 builds the next compiler in the C-started chain.
- External-stage1 mode uses an external compiler to build HEAD. It registers no bootstrap tests
  and no C unit suites (T-160).

## 6. Generated code

- `run_tests.py --verify-ir` runs `opt -passes=verify` over the `-S` output of every language
  test that compiles, and every emitter suite verifies each module it emits. Under that option
  the harness also fails a module that calls or declares `llvm.memcpy`: each copy of an
  aggregate is `llvm.memmove` (D19.3). It reads each line that does not start with `@`, so the
  text of a string constant does not count. It searches for the text `llvm.memcpy.` with no `@`
  before it, so the name in quotes counts also: LLVM reads `@"llvm.memcpy.p0.p0.i64"` as the
  intrinsic. The worked examples of `spec/toolchain.md` 6 are held by the goldens of
  `bootstrap0/test/gen_module_test.c`. Until 2026-09-25 hand-written modules under `test/ir/` and
  `test/pipeline_test.sh` ran the pipeline over them, and four host scripts (`core`, `net-layout`,
  `allocation-failure`, `abi-probe`) compared the std with the C headers and read clang's assembly;
  each fact they held that the corpus did not is a corpus test now (`run/ffi/013` writes the BSD
  `sin_len`, `run/errors/034` and `run/modes/031` request a block nothing reads), and the rest was
  covered by `run/ffi`, `run/stdlib`, `test/fort/gen_*_test.ft` and `fixpoint`.
- **The gen suites emit with no runtime in the closure**, so the calls the emitter writes into it
  reach a name the module neither defines nor declares, which LLVM rejects as a forward reference
  to nothing. `verified()` appends a `declare` for every row of `runtime_sig.h` to the file the
  verifier reads and to nothing else, so `ir()` stays the emitter's own text
  (`gen_runtime_declarations` in `bootstrap0/test/common/gen_helpers.h`, which skips a name the
  module defines). A test that needs the runtime's own definitions -- the `#8` of item 14, the
  `%fort.enum_member` of item 2, the dependency order -- calls `emit_with_runtime`, which writes a
  small `std/rt.ft` in the sandbox and names that directory. A `fn noreturn` in such a stub needs a
  terminating statement (D8.4, D8.5): an empty body is `a noreturn function must end in a
  terminating statement`, and `while (true) { }` is the shortest one that asks for no intrinsic of
  its own. **The fort gen suites need a runtime in the closure.** `test/fort/gen_*_test.ft` emit
  through FIR, which refuses a check or a print whose runtime function the closure lacks, so
  `gen_env.open_body`, `open_src` and `open_module_rt` write `lower_env.RUNTIME` as the
  `std/rt.ft` of the sandbox, and `open_module` keeps the empty one for a case that holds the
  refusal (`gen_fir_test.ft`). A suite of one expression reads the FIR text of the whole `main`
  (`gen_env.main_text`, which runs the block check), so its expected lines carry the numbers
  that they have in that definition (T-255). **The source of a gen suite must free each `own`
  local.** An exit that the emptiness pass cannot prove is an error (D17.20), so the emitter
  writes no `main`, and the suite stops at `report == BLOCKS_OK` with `the module holds no closed
  definition`. A `defer del(x)` right after the declaration runs after the store of the result,
  so it changes no expected line before the `return` (`test/fort/gen_multidim_test.ft`).
- **`tools/ir_snapshot.sh <fort> <std-dir> <out-dir>` writes the `-S` output of the run
  tests of `run_tests.py --list run/`** in three modes: `default`, `release` and `nobounds`
  (T-192). `<std-dir>` is the staged `build/<Host>/debug/std`, not `std/`, which the compiler
  refuses. A ticket that must not change the emitted IR uses it as its identity check (T-193).
  Take one snapshot with `main` and one with the branch, then run `diff -r`; an empty diff is the
  evidence.
  T-255 measured that the deletion of the direct path changed no module: the snapshots of
  414d8b7c and of its branch gave an empty `diff -r` over 1293 modules of 431 tests. Give both
  snapshots the same
  `<std-dir>` path, because every module holds the paths of the standard modules. A test that the
  compiler refuses goes into `<out-dir>/skipped.txt`. Measured on T-192: two snapshots of one
  compiler gave an empty `diff -r` on both hosts, and a mutant that wrote `align 2` for each
  `align 1` store in `gen_store` changed 1278 of 1278 modules.
  `tools/ir_snapshot.sh --fir-stats <fort> <std-dir> <out-dir>` also passes `--fir-stats`
  (D14.1) and writes the line `<mode> <test> lowered N of M` of each module to
  `<out-dir>/stats.txt`, with the sums of each mode at the end (T-253).
- **The oracle of the FIR migration is `tools/fir_diff.py <before> <after> <out>`, and not
  `llvm-diff` alone** (T-253, `spec/fir.md` 16.2). It compares a snapshot of a compiler before
  T-253, whose direct path wrote every function, with a snapshot of a later compiler. Since T-255
  every compiler writes each function through FIR, so the snapshots of two such compilers compare
  with `diff -r` as above, and the script stays for a comparison with an old snapshot.
  `llvm-diff-18` reported no difference for a dropped `zeroext`, a doubled `align` or a dropped
  `sret`, at a call or on a definition: three
  mutants of `fir_llvm.ft` and five edits by hand of one module left its report empty. Its report
  is also no record of instructions: for an added `%tmp1` slot it printed
  `> %fd.0 = alloca i32`. The script runs `llvm-diff` over each pair of modules of two
  snapshots (`--llvm-diff llvm-diff-18` in the VM,
  `/opt/homebrew/opt/llvm@18/bin/llvm-diff` on the Mac), then compares every definition whose
  text differs and exits 1 when a difference is unclassified; its docstring gives the model and
  the rule of each item. **What a block of the model holds**: its writes and its terminator in
  order, under a label that a walk from `entry` gives, so two swapped branch targets change it.
  A load carries the writes that can reach it and write its storage, so a load may move past a
  write into other storage and not past one into its own. Two storages are one unless both are
  named objects (allocas, `%tmp` slots, parameters, `%ret.sret`, globals) or a local whose
  address has not escaped at the load meets a pointer that a load gave. A call writes every
  storage but a local that has not escaped and that it does not name; a print entry of `std.rt`
  writes no global of another module. The first review of T-253 found four holes in a first
  model that compared events in any order: swapped `br i1` targets (mutant M4 printed `false`
  for `true` and was classified), a memcpy of the wrong size or alignment, a load moved past a
  store into its own storage, and an extra store of zero. Measured on T-253 with main at
  2574dc63 as `<before>` and the branch as `<after>`, one `<std-dir>` for both: 108819
  definitions of 1281 modules differ, `llvm-diff` names 101827 of them, and none is
  unclassified, on both hosts. Of the definitions that each mutant changed, none is classified:
  50556 (M4, the targets of a `bool` switch swapped), 50990 (M5, the targets of a check
  swapped), 11190 (`zeroext`), 116943 (`align`) and 606 (`sret`); so are the three edits
  (`.tickets/evidence/T253/mutant_check.py`). The rules accept differences in text, and two rest
  on facts about `std.rt` and not on the text (a print entry writes no global of the program;
  the entry of a check kind, whose pointer arguments are global constants, reads no storage of
  the function and no aggregate result; `panic` is no such entry, because its message can point
  into a local), so the run corpus and `fixpoint` stay the witnesses of behavior. Review round 2
  found four more holes by hand edit (a load inside a run named by a count of writes, a memcpy
  source with no read tag, the fills of two exclusive branches moved to one memcpy, a store
  moved across a `panic` that reads it) and one real difference of the FIR path (the padding of
  a designated literal, which the oracle's `zero` rule accepted); the oracle refuses each now.
  Review round 3 found three more by hand edit (a read inside a run named by its path and count
  and not by its value, a memcpy source written on the back edge of a loop, a memset of a part
  against a memset of the whole) and one more real difference (stale padding in a member of a
  designated literal that a `%tmp` slot held), so the effect of a run now holds the padding of
  each struct that it splits, and the FIR side may zero padding but never leave it stale
  (`padding`). Over the run corpus the oracle exits 1 with three unclassified definitions,
  `reads` of `run/structs/014_literal_reads_old_value` in each mode: that is the one difference
  in behavior of `spec/fir.md` 12.5 (D6.3), and the test holds the output of the FIR path.
- **`fort --fir-verify-report` runs rule V9 over a corpus without a panic** (T-253, D14.1): it
  prints one line for each function that breaks a rule of `spec/fir.md` 10, its first
  violation, and exits 0.
  `.tickets/evidence/T253/v9_report.sh` runs it and `-S --fir-stats` over `test/lang`,
  `src/fort`, `src/lsp` and `std` in the three modes.
- **`ir-flags` holds the text of each emitted module against the census of `notes/compiler.md` 9**
  (`test/ir_flags_test.py`, 2026-11-12). It compiles with `-S` each run entry of test/lang (the
  directories `run` and `programs`), `src/fort/main.ft` and `src/lsp/main.ft`, for the Linux and the
  Darwin target, in the checked and in the release mode. Each module holds the functions of `std`
  that its program reaches. The test does not compile test/fort, because each suite holds the
  modules of the compiler again. It reads each line of each module, and each line must have a kind
  that the test knows: a type, a global, a definition, a declaration, an `attributes` line, a label,
  an instruction, a case of a `switch`. It holds 0 of each token of its list `ZERO` (`nsw`,
  `noundef`, `noalias`, `undef`, `poison`, a plain `fptosi`, `phi`, `inttoptr` and more) on each
  line of each kind. Each kind has a form and a list of the words that it can hold (`PERMITTED`),
  and a word outside the list is a problem. So an attribute, a calling convention, a linkage or a
  flag that the emitter starts to write turns the test red, on a `declare`, a `define`, a `call` or
  a global line also. A global has one of 5 forms; one of them holds the offsets of the owner words
  of a `regrow` (`@.words.N`). Each `attributes` line and each declaration of an intrinsic has one
  exact text, so a token of `HEADER_ONLY` (`willreturn`, `memory`, `nocapture` and more) stands only
  there. The test holds each `inbounds` at one of 3 forms, and the count of the word in a module is
  the count of the lines of the 3 forms. It holds each `unreachable` after a failure entry of
  `std.rt`, after `llvm.trap`, or in a block that no path from `entry` reaches. It holds each
  `alloca` at a fixed size in the block `entry`, an alignment on each `load` and each `store`, no
  `load` of the type `i1`, and a fixed length on each call of the copy intrinsic and each
  `llvm.memset`. The copy intrinsic is `llvm.memmove` (D19.3): no line outside a global holds the
  text `llvm.memcpy`, as for `run_tests.py --verify-ir` (the first bullet of this section). No line
  holds the name of an intrinsic in quotes: LLVM reads `@"llvm.memcpy.p0.p0.i64"` as the intrinsic.
  A fort module with the name `llvm` gives each of its functions and globals such a name, and no run
  entry has one (`notes/compiler.md` 9.3, the row of the name of a fort function). It pins the set
  of the forms that the corpus shows (`EXPECTED_SHAPES`) and not a count of occurrences: an
  occurrence count changes with each new entry and with each edit of `std`. The test prints the
  counts of each target and mode. No file holds the count of the entries: a walk of its own finds
  each file of `run` and `programs` with the line `//! run`, and the set of the entries that the
  test compiles must be that set. So two changes that each add a run entry both stay green after the
  merge. A control module holds each token as a name, in a string and in a comment, and the list
  `FOREIGN` holds a line that is a problem for each line kind, so a scan that counts nothing or
  counts a name fails. Ten mutants of the emitter each turned the test red: `add nsw` in place of
  `add`, no `llvm.trap` before `unreachable`, no alignment on a `load`, `mustprogress` in the
  attribute group 0, `noundef` on each parameter of an `extern` declaration, `fastcc` on each
  `define` line, `fastcc` on each call of a fort function, `thread_local` on each mutable global,
  `llvm.memcpy` in `gen.COPY_INTRINSIC`, and the same name in quotes. The test has the labels `fort`
  and `integration`, so the fort tests on Linux and Darwin include it. A
  change that makes the emitter write a new word or a new form must change the test and the census
  in one commit. The test cannot see a property that needs a run: the value of an index, a null
  pointer, two places that overlap.

## 7. What a test cannot see

- **A terminal is a test environment no pipe can stand in for.** `test/lang/run_tests.py` captures
  a program's stdout through a pipe, so a rule that only holds on an interactive descriptor --
  D11.5's line buffering -- is invisible to the whole language corpus, which stays green with the
  feature deleted. `test/tty_test.py` (ctest `tty`, label `integration`) is the shape that sees it:
  it compiles one program with the built compiler and runs it twice, under `pty.fork()` and under
  pipes, asking what has arrived while the program is still blocked in a read of stdin. Two
  traps cost T-083 an hour between them. A pty master loses whatever is still in the line
  discipline once the last slave closes, so the program blocks a second time and the parent reads
  the line **while the child lives** rather than after it exits. And a `done` predicate that stops
  at a substring (`"bye" in text`) returns before the newline that follows it arrives in the next
  chunk, which is a flake of about one run in five: wait for the whole line (`"bye\n"`), and
  prove a pty harness is not flaky with `ctest --repeat until-fail:20` rather than one green run.
  It drives one program for each runtime, `test/tty/print_then_wait.ft` and
  `rt_print_then_wait.ft`, because `std.rt` and the C runtime are both live until T-091 and each
  one holds its own buffers.
- **A blocking write never returns short, so no test here witnesses a retry loop over `write(2)`.**
  POSIX makes a blocking write to a pipe or to a file return only after it has written every byte.
  `write_all` in `std/rt.ft` therefore runs its loop a second time only after `EINTR` or on a
  non-blocking descriptor, and a fort program can arrange neither. A
  200000-byte write to the harness's pipe arrives whole, and cutting that loop to a single `write`
  left `run/stdlib/090` green. The `EINTR` branch beside it is uncovered for the same reason, so
  name **both** branches when you record the gap. Assert that every byte arrives, which does catch
  a bypass path that drops bytes, and write in the test what it cannot see instead of claiming the
  loop. **The reason changed on 2026-09-14 and the gap did not** (T-097). Until then the reason
  was that `std/libc.ft` declared no `pipe`, no `mkfifo` and no `socket`, so no short-writing
  descriptor could be opened at all. `std.net` adds `socket`, `bind`, `listen`, `accept` and
  `connect`, and six tests open a loopback connection, so the corpus now has such a descriptor.
  It still cannot make one write short. A blocking socket write returns only when every byte is
  in the send buffer, and the guest's loopback buffer measured **2612608** bytes against the
  **12288** that `run/stdlib/119` sends, a margin of 212. Filling it would need a write larger
  than the buffer, which in a one-process test deadlocks: nothing reads the other end while the
  writer blocks. `O_NONBLOCK` is still out of reach, because `std.libc` declares `fcntl` but no
  `F_SETFL` or `O_NONBLOCK`, and `socket` takes no `SOCK_NONBLOCK` here.
- **An errno that a later call could overwrite is not witnessed by a call that succeeds.**
  `net.close_and_fail` in `std/linux/net.ft` reads `errno`, closes the descriptor its failed call
  opened and writes `errno` back, so that a caller of `net.listen` reads the `bind(2)` error and
  not `close(2)`'s. Deleting the write-back leaves `run/stdlib/118` green, which names the exact
  errno of three failures (22, 111, 88), because `close(2)` of a valid descriptor succeeds and
  leaves `errno` alone. The branch that needs the write-back is a `close` interrupted by a
  signal, which no test here can arrange. Keep the write-back, and say in the source that nothing
  holds it (T-097).
- **A mutation audit measures what the corpus holds, which the ratio cannot.** T-077 broke, one at
  a time, one line of each of the 88 decisions `src/fort/check.ft` and `src/fort/check_stmt.ft`
  cite. It ran the fail tests, run tests, check documents, and fort module tests against each
  mutant. **79 of the 88 went red,
  4 survived and 5 could not be broken by a mutation at all**; the five are the rows where a
  citation names a rule another pass holds, and each is a build error or a lint failure rather
  than a test.
  Three of the four survivors had one shape, and the shape is the reason to run this on a
  transliterated module: the C twin is pinned by a unit test in `bootstrap0/test/*_test.c` that the
  fort port never got, while the language corpus, which judges both compilers, held the rule for
  neither. Mutating the three C lines names the three tests that hold them. The fourth survivor was
  held on neither side, which the same method measured.
  Three traps, each of which cost that ticket a wrong verdict or a wrong claim.
  **Select the oracle by what a test imports, not by its name.** A filter of `check` over
  `test/fort` ran 15 tests where 21 import the checker, so every "survived" verdict was a
  survival against 15 of 21 until the four were re-run against all 161.
  **Do not edit the test tree while a batch runs.** A harness that reads a file during the write
  reports a failure that belongs to no mutation.
  **Say how strong each verdict is.** A verdict a mutant measured, a claim probed by compiling a
  program, and a claim read off the source are three things, and an audit that gives them one word
  hides which rows a reader may rely on.
  T-078 ran the same method over the C emitter and used those three words for its rows. Four
  things it adds, for the audit after it.
  **The runner is in the repository and the table is data**: `tools/mutate.py` and
  `tools/mutations/emitter_bootstrap.json`, 76 rows of file, anchor text and replacement, so a
  later audit writes a table and not a program. T-154 adds 12 output-branch rows and 1
  cited decision, for 88 rows over 73 decisions now. `tools/mutate.py <table> --only D3.8` re-runs
  one row. The `--check` option builds
  nothing and reports every anchor that no longer
  matches its file, which is the one way a table of textual anchors rots.
  The runner has no unit tests since 2026-09-26 (`test/mutate_test.py` held its parser, anchors,
  guards, restore and timeout verdict); run `--check` before a round.
  **Order the stages by cost and stop at the first red one.** In the emitter that is one `ninja`
  and `ctest -L unit -R '^(gen|driver|selfcheck|runtime_sig|types_abi|mem)[a-z_]*_test$'`, a
  median of 6 s over a 3 s to 19 s range, against 320 s to 420 s for a round that goes on to
  `ctest -L unit` and `ctest -L integration` (`lang` before 2026-09-26). 69 of 72 rounds stopped at
  the cheap stage.
  **A test that reads a source must not judge a round that rewrites it.** The runner's own
  selftest once asserted the table's anchors against the live `bootstrap0/src/gen*.c`, went red
  inside a round and made a survivor read `caught`. `--check` reads the text with the applied row
  put back, so a second row on the same lines is not called stale.
  **Measure a guard on every row, not on one.** The first version of the second and third guards
  asked whether the replacement text occurred exactly once, and the test proved them on 2 of the
  76 rows. They were dead for 3 rows whose replacement repeats text the file already had (D3.14,
  D8.5, D20.4), so `--check` exited 1 on a table that had not rotted -- the failure the third
  guard exists to stop. The test now applies **all 88** rows one at a time, in about 0.4 s, and
  the rule reads "`old` is absent and `new` is present". Any test that asserts something about a
  source file carries this trap; ask what it does while the file is broken on purpose, and ask it
  for every row rather than for a representative one.
  **Couple the row count to the sources on purpose.** A ticket that adds or removes a `Dn.m`
  citation in the files of `tools/mutations/emitter_bootstrap.json` has three ways out. It adds
  a row and runs it
  (`python3 tools/mutate.py tools/mutations/emitter_bootstrap.json --only D6.14`). Or it adds a
  row that records why the rule needs no mutation. Or, if the citation sits on a line that
  implements no rule, it says so in the row and moves the citation. The coupling is what stops an
  audit going stale. T-046 froze `bootstrap0/src` on 2026-09-14, so from that date the count moves
  only when a bug fix adds or removes a `Dn.m` citation in one of its files.
  **Mutate through `tools/mutate.py`, and never leave a mutated source across a tool call.** The
  runner restores in a `finally`, reads the copy it saved rather than `git checkout`, and ends a
  run by rebuilding and comparing the md5 with the baseline, except after a timeout row, where it
  restores the files, builds nothing and says it measured nothing. So a restore that did not
  compile is visible at once. A mutation by hand has none of that: on 2026-09-14 two
  implementors stopped at once on a spend limit, and T-127's worktree then held a mutation of
  `bootstrap0/src/check.c` and `src/fort/check.ft` that reverted T-128's fix. Nothing in the
  repository said the tree was mutated. Three rules follow.
  Run `tools/mutate.py <table> --check` before the round, not after it rots.
  **The first round of a run in the VM can read `stale`.** In three runs of
  `tools/mutations/emptiness.json` on 2026-10-23, the first row gave the md5 of the baseline:
  `ninja` ran only `Publishing build/fort` and did not build HEAD again, and the next rounds did.
  Host and guest clocks agreed within 0.2 s. `--only` keeps the order of the table, so add a row
  that an earlier run caught and that stands before the others, or run the first row by hand
  with `touch` in the guest before `ninja`, and quote the md5 of its mutant. On 2026-10-24 the
  first two rounds of one run of that table read `stale` in VM slot 3, with the clocks equal:
  put two such rows before the rows that you measure.
  On 2026-11-14 in VM slot 4, 6 of 47 rounds read `stale`: the first round of 5 tables, and the
  second round of `tools/mutations/whole.json` after a first round that read `stale`. With
  `--runner` set to a script that runs `sleep 5` and then `tools/vm run "$@"`, each of the 6
  built its mutant and read `caught`. Use that runner when a row must not read `stale`.
  **A stage that exits other than 0 reads `caught`, whatever the cause.** On 2026-11-12 the disk
  was full during a run of `tools/mutations/generator.json`. The compiler could not write
  its output in 34 of 50 rows, the harness printed a line `ERROR` and each row read `caught`. So
  read the logs of `--log-dir` before you trust a run: `grep -l '^ERROR' <log dir>/*` must print no
  file, and each log must hold a line `FAIL`.
  **Each table describes itself.** `ls tools/mutations/*.json` lists the tables.
  `jq -r '[input_filename] + .sources | join(" ")' tools/mutations/*.json` prints each table and
  the files that it covers. That is the `"sources"` list that the runner saves. The `comment` list
  at the head of a table says what its rows cover, which `binary` its md5 guard reads, and how to
  run it: the host, the build and the `--runner`. Write a fact about one table into its
  `comment`, not into this file. `--check` exits 1 for a table whose `comment` list is empty or
  absent. Two earlier changes
  mutated `src/fort/check.ft`, and then both compilers, by hand, because no table covered either
  file. `tools/mutations/checker_fort.json` covers one rule of the fort checker, the pointer places
  that a cast keeps (D3.14), since 2026-10-26. `tools/mutations/extern_fort.json` covered the rule
  of D17.13 on the pointers that an `extern fn` declaration gives, and it went with that rule when
  the rows of D9.8 replaced it. `jq` above lists the tables that cover `src/fort/check.ft` today.
  **The checker table reads its rows from history.** Commit 39a58dd8 deleted every `Dn.m`
  citation of `bootstrap0/src/check.c` and `check_stmt.c` and kept the code. The table has one
  row for each of the 78 decisions those files cited at `39a58dd8^`, one row for each of the 6
  spec sections they cited with a rule that no decision row breaks (`grammar.md 4`,
  `module-system.md 8.1`, `module-system.md 8.3`, `toolchain.md 7.3`, `toolchain.md 9.2`,
  `toolchain.md 6 item 3`), and eight second-facet rows: 92 rows.
  `grep -cE 'D[0-9]+\.[0-9]+' bootstrap0/src/*.c` prints 0 for each file, so the coupling rule
  above has no citation to read in `bootstrap0/src`. A bug fix that moves a rule edits the row's
  anchor, and `--check` finds the row that it breaks. PR CI runs `--check` on each table, so
  the change that breaks the anchor goes red in its own PR.
  **The checker table runs on a darwin host, without the VM.** Run
  `python3 tools/mutate.py tools/mutations/checker_bootstrap.json --runner 'bash -c'` after
  `cmake --preset debug`. A round costs a median of 6.9 s (3.6 s to 60 s), and 85 rounds of one
  run cost 735 s. Its `build` command sets `ZERO_AR_DATE=1`, because the darwin linker
  writes the modification time of each object into the binary. Without it two builds of one
  source gave two md5 values, so the last line of the runner would read `MISMATCH`. With it,
  two builds gave one value.
  **The fort emitter table reads its citations from history and its lines from today.** Commit
  c9b834a7 deleted the citations of `src/fort/gen.ft`, `gen_expr.ft`, `gen_stmt.ft` and
  `gen_data.ft`, and b0606efa then replaced the direct path by FIR. At `a3e0c95d` those files
  cited 86 decisions, the bare `D16` (5 times), 19 `item N` and 2 sections of `toolchain.md`;
  `gen_fir.ft` cites `toolchain.md 1` today. The table has a row for each at the current line that
  decides the rule, two for D16, and 8 further rows, except four rules: 114 rows. These four rules
  have no row and no mutation-measured verdict. D2.4 has no emitter line: the lexer refuses a
  reserved word (`fail/lexical/002_reserved_word`). D9.5 has no emitter line either: `modules.ft`
  refuses an import cycle before the checker runs (`fail/modules/001_circular`). The emitter line of
  D4.4 is a panic that `tools/panic_coverage.py` holds as unreachable: `consts.cv_to_float` reaches
  it only for an integer constant, and an integer of less than 2^64 in magnitude is finite in `f32`
  (`consts_float_test`). The emitter line of D17.8 is a panic that
  `fir_lower_builtin_value_panic_test` reaches with a forged statement: `lower_builtin` meets no
  builtin but `move` there, and the checker refuses a discarded `move`
  (`fail/ownership/018_discard_own_rvalue`). No compile reaches either panic, so a mutant of either
  line measures no rule of the emitter.
  **A mutant of `src/fort` reaches two places.** bootstrap-2 builds the product compiler from it,
  and each `test/fort` suite compiles the mutated module itself. So a row that turns every suite
  red usually means that the compiler stopped on `std.rt`, often with a panic of `fir_verify`.
  It does not mean that every suite names the rule.
  **Its stages are `run_tests.py` runs, so the runner names no test.** `failing_tests` reads the
  summary of ctest. Read the `FAIL` and `ERROR` lines of the round's log under `--log-dir`.
  Keep the stages targeted: the FIR corpus, the `gen_` and `fir_` suites, the `driver_` suites
  and four areas of the language corpus. PR CI runs the full suites. Run it with
  `--runner 'bash -c'` after `cmake --build --preset debug`. A round cost a median of 70 s (5 s to
  205 s) over 31 rounds of the final run.
  A mutant must still compile under `-Werror`. A replacement that makes a static function, a
  parameter or a variable unused stops the build (`build-failed`, 8 of the first 81 mutants).
  Keep the name in the expression: `if (!cv_fits(v, underlying) && false)`, not `if (false)`.
  Where no table covers the file, apply and restore in **one** shell command, from a pristine copy
  that same command made.
  Prove the restore with `md5 -q <file>` against the value it read before the mutation, and with
  `git status --short`. **Never restore with `git checkout <file>`**: it throws away uncommitted
  work in the same file, which is `tools/mutate.py`'s own stated reason for saving a copy. That is
  the one reason. Restore with `git show main:<path> > tmp && mv tmp <path>`, which touches no
  other work; the coordinator restored T-127's two files that way and `md5 -q` then read
  `bbde7b5ca321f3e1834837d6474ae5e0` and `9c18ea9291e8c35bb91cfcda822a6f8f`, which are main's
  (T-134).
  **PR CI runs `--check` on each table.** On 2026-10-08 a change to `check_size_fits`
  made row `D3.1` of `tools/mutations/checker_bootstrap.json` stale, and no gate saw it. The
  ctest `mutation_anchors_<table>` (labels `fort` and `unit`) runs `tools/mutate.py <table>
  --check --strict` for each `tools/mutations/*.json`. The `bootstrap` jobs of `fort.yml` run
  it in PR CI and in the merge queue. It exits 1 for a stale anchor or a table without a
  `comment`. Run `ctest --preset debug -R '^mutation_anchors_'` after a change to a source.
  **Plain `--check` lets a stale row pass when the row's `new` text is in the file.** It reads
  such a row as applied by a round in progress. Some rows have `new` text that is in the clean
  file, and the repointed `D3.1` row is one of them: a scratch edit that moved its anchor left
  `--check` at exit 0. This command prints the number of those rows, then the number of rows of
  all tables:
  `python3 -c 'import json,glob; r=[m["new"] in open(m["file"]).read() for t in
  sorted(glob.glob("tools/mutations/*.json")) for m in json.load(open(t))["mutations"]];
  print(sum(r), len(r))'`. Run it from the top of the worktree.
  `--strict` counts no row as applied, so a missing anchor is stale. With one row applied at a
  time, `--strict` exits 1 for each row but one. That row (`D3.8` of `emitter_fort.json`) keeps
  its anchor inside `new`. So **a stage must not run these tests**: the stage of
  `emitter_bootstrap.json` that runs `ctest -L unit` excludes them with
  `-E "^mutation_anchors_"`. Plain `--check` exits 0 for each row applied one at a time.
  The fixture `test/mutate/strict_table.json` has one row of this shape. The ctest
  `mutate_check_applied` requires exit 0 from plain `--check` on it, and
  `mutate_check_strict_stale` requires a failure from `--check --strict`.

- **An oracle is only an oracle where it derives its answer differently, so say
  for each half of one whether it is independent or shared.** T-064 swept every offset of a
  document against a hand-written oracle and the sweep stayed green over a bug in the module's
  line rule: `oracle_character` in `test/lsp/lsp_text_test.ft` derived the end of a line with the
  same expression as `line_end` in `src/lsp/text.ft`, so it tested that expression against itself.
  The halves of it now read: `oracle_units` decodes RFC 3629 a second time (independent),
  `oracle_span` splits the lines forward where the module walks back from the line feed
  (independent), and the rule that an offset inside a terminator counts to the end of the line it
  ends is **shared**, because it is the ticket's own ruling and both sides state it.
  A shared rule is not an untested rule, and this is the second half of the lesson: a **round-trip
  sweep constrains what the oracle sweep cannot judge.**
  `every_offset_comes_back_from_its_position` asserts `back <= at` and that the position of the
  offset it answered is the position it started from, and each alternative to the ruling breaks
  one of those two -- rounding an offset inside a terminator forward to the next line moves `back`
  past `at`, and counting the terminator as a character of its line breaks the reconvergence. So
  an oracle sweep and a round-trip sweep answer different questions, and a rule the oracle shares
  needs the second one (T-064).

## 8. The grammar and the extension

- The TextMate grammar is checked by `test/highlight_test.py` (ctest `highlight_selftest`, label
  `unit`, run from `test/`): it reads the D2.4 keyword lists and the D2.10 operator list out of
  `spec/decisions.md` and the same sets out of the grammar, so the two cannot drift. It reads them
  through `decisions.rule_of` (`test/decisions.py`), which returns the `rule` field of one entry,
  (T-100): a test that opens the
  decision log calls that one parser rather than matching the entry shape itself, and it collapses
  the whitespace of the rule before it searches for a sentence, because the rule wraps at 100
  columns and a line break must not decide whether a test passes. That only
  works while the rules keep their canonical shapes, `\b(?:a|b)\b` for keywords and `(?:\+|-)`
  for operators; a rule whose scope is in a keyword or operator family but whose pattern matches
  neither shape fails the test. Its other half is a small TextMate engine that asserts the scopes
  of `test/highlight/scopes.ft` (`//^` lines: alternating text and scope fields naming what the
  line above must produce), of the D5.3 and D17.2 marker tables, and of **every fort source the
  project writes**, which must tokenize with no `invalid.` scope and no unscoped character, so a
  new file the grammar mishandles fails here. `CORPUS_DIRS` is that list -- `test/lang/run`,
  `test/lang/programs`, `std`, `src/fort`, `src/lsp`, `test/fort` (its `support/` included),
  `test/lsp`, `test/tty`, `test/library`, `test/ownership_proof/programs`, and
  `test/ownership_proof/regrow`.
  T-145 added two net test programs and routed them into the grammar corpus; since 2026-09-25
  `run/ffi/013` and `run/stdlib/118` hold the C layout and the errno values on both targets.
  No test asserts the exact number of files; `CORPUS_MINIMUMS` gives each directory a floor.
  The other `.ft` files are listed in `EXCLUDED_DIRS`, each
  because it is meant to hold a lexical error (`test/lang/fail`, `test/highlight/scopes.ft`,
  `editors/vscode/test/fixtures/lexical.ft`), and a test asserts that partition, so a new
  directory of fort is a red test rather than a corpus nobody tokenizes -- which is what
  `test/fort` and `test/lang/programs` both were until T-079 measured it.
  **One test checks one directory of `CORPUS_DIRS`, and the corpus is tokenized once** (T-104).
  `test_the_corpus_is_the_size_it_says_it_is`, now `test_the_corpus_walk_holds_no_duplicate`, walked
  the corpus to count it and then tokenized every file a second time, which took one run of the
  module to 1396 calls of `Engine.tokenize` over 7575844 bytes where the corpus is 685 files and
  3844648 bytes. That second walk also gave cover to `src/lsp` and `test/tty`, which stood in
  `CORPUS_DIRS` with no test of their own. Each directory now has one test, `CORPUS_MINIMUMS` gives
  each its floor, and `test_every_corpus_directory_is_checked_by_a_test` reads the source of the
  class and holds the calls to `check_directory` against `CORPUS_DIRS`. A ticket that adds a
  directory adds a test with it, or that guard goes red.
  **The engine finds the leftmost token of a line in one search.** It called `re.search` once for
  each of the 53 top-level rules at each position, and a search scans to the end of the line, so a
  line cost `positions x rules x length` and not its bytes. `Scanner` writes the rules as one
  alternation, each inside a group of its own, and `SlowScanner` keeps the old search as the
  oracle of `ScannerTest`. The two changes take the module from 31.55 s to 4.87 s, five runs each
  under `debug`, and a run makes 773 calls of `Engine.tokenize` where it made 1396.
  **`SlowEngine` inherits `tokenize` from `Engine`**, so an instrument that wraps the method on
  both classes wraps the second one over the first and counts the 29 calls of the oracle sweep
  twice: T-075 read 802 calls over 4204178 bytes on `main` that way, which is 773 + 29 and
  4089469 + 114709. Wrap `Engine.tokenize` alone, and assert `"tokenize" not in
  SlowEngine.__dict__` beside it so the next override is seen. Corrected, the instrument
  reproduces T-104's figure exactly: 773 calls over 4089469 bytes on `main`, and 774 over 4096421
  on a branch that adds one 4388-byte test file under `CORPUS_DIRS`. A ticket that adds such a
  file raises both numbers in the docstring of `CorpusTest`, and measures them rather than
  deriving them.
  **Hold a
  rewrite of that engine to the dump and not to the assertions**: a
  scanner that reports other scopes passes the suite and silently changes what the grammar is held
  to. The dump is five lines of Python and prints 945748 lines for the 685 files of 2026-09-14;
  take it before the change and after it, and `diff` the two:

      cd test && python3 -c 'import highlight_test as h
      e = h.Engine(h.load_grammar())
      for p in sorted({p for d in h.CORPUS_DIRS for p in d.rglob("*.ft")}):
       t = p.read_text(encoding="utf-8")
       for k in e.tokenize(t):
        print(p.relative_to(h.ROOT), k.line, k.start, k.end, repr(k.text), k.scopes)'

  The path is relative to the top of the worktree, so two worktrees that hold the same scopes give
  the same md5. An absolute path gives two md5s for one answer, and the second reader then builds
  a dump of their own (T-104, its review).
  **Set `PYTHONDONTWRITEBYTECODE=1` for a hand run of a Python suite you are mutating.** T-104 ran
  two mutants of one file within a few seconds and read the same three failures for both, because
  the second run loaded the `__pycache__` of the first. CMake sets the variable for every Python
  ctest, so the gate never meets it; a hand run does.
- The VS Code extension is plain JavaScript on the VS Code API, with no npm dependency and no build
  step. Its logic lives in `editors/vscode/lib/check.js`, which never `require('vscode')`, so Node's
  built-in runner tests it: `tools/vm run 'cd editors/vscode && node --test'` (ctest
  `extension_selftest`, label `unit`, run from `editors/vscode`; `node --test` with no argument
  discovers `test/*.test.js` itself, and naming the directory fails on newer Node). `extension.js`
  is the only file that may touch the API, so keep it thin and move anything with a case analysis
  into `lib/`; it is driven through `test/fake_vscode.js`, which answers its `require('vscode')` and
  its `require('child_process')` by patching `Module._load` before loading a fresh copy of it, so a
  save, a failed run, a close and two checks racing are all tested with no editor, no VM and no
  compiler. **A check answers about a closure, not about one file**, so an ordering guard keyed on
  the file that was checked is not enough: the first version dropped a superseded run of the same
  file and still let an older run of `main.ft` repaint an error in `mathx.ft` that a newer check of
  `mathx.ft` had just cleared. The generation is therefore recorded per *published* file as well,
  and a test that means to see that has both files in **one** closure -- two disjoint closures pass
  either way. A test that means to see the ordering of a **close** needs a closure wider than one
  departed file as well, because a queue of one drains before any later event can reach it: T-106's
  first version had a duplicate re-check and a re-check that erased a live error, and both were
  invisible to a two-file closure (T-106). What that cannot check is that VS Code calls the
  extension the way its API is documented to, which is what the manual smoke test in
  `editors/README.md` is for, and a change to `extension.js` is run through it by hand -- by the
  user, since VS Code runs on their machine and an agent cannot reach it. Its fixtures are real
  compiler output: regenerate them with `fort --check --json` over `editors/vscode/test/fixtures/`
  rather than by hand, and a helper that is not a suite, such as `test/fake_vscode.js`, defines no
  test of its own, since Node 18 loads every file under `test/`.
- **What checks `.ft` source, and what does not** (T-076). Three things do. `tools/fort_lint.py`
  (target `lint`) holds `std/**/*.ft` (outside the target directories), `std/<target>/**/*.ft`,
  `src/fort/**/*.ft`, `src/lsp/**/*.ft`, `test/fort`, `test/lsp`, `test/library` and `test/tty`
  to the identifier conventions of D1.4, to the naming rules of `notes/style.md` 3.1, to 100
  columns, and to the audit rows of D9.8: a declaration row above each `extern fn` of a trusted
  module, call rows that count each call of an extern, of a boundary function and through a
  function value, and a boundary function as a value only on its way to C. It reads each citation
  of rule 3 in a call row, and it reports text that starts a citation and that it cannot read. It
  reports a `mut` global whose type reaches a byte pointer between the brackets of a call of C,
  in a function that is no boundary function. It reports each `extern fn` with one of the 15
  names of D9.8 ("One thread", "Calls from C"). That check reads the text of each file and no
  index, so it sees each branch of a `$if` and a module that is not trusted. It reports the
  first byte of a file that is no UTF-8 text (D2.1), for each file that it checks. The lexer of
  `src/fort` rejects such a file too, for a byte in code, in a comment and in a string literal
  (`test/fort/lexer_utf8_test.ft`, `test/lang/fail/lexical/019` to `027`). The lexer gives one
  error for each line and 20 diagnostics for a file at most (D14.2). So it gives no line for
  that byte when an earlier lexical error stands in its line or the file is past that limit.
  A function of a trusted module whose result type reaches a pointer, a span or a string needs a row
  line `// gives: <text>`. The lint reports the function without that line (`gives_row_problems`).
  The reach reads the type and each struct that the type names, at any depth. The form `// gives:`
  is a convention of the lint: D9.8 does not state it. The lint checks that the line is there and
  that it holds text. The text is UTF-8, and a space, a separator, a control character, a format
  character, a mark with no base and a blank letter of Unicode are no text: a line with only U+00A0,
  U+3000, U+0085, U+200B or U+3164 after the word holds none. The lint does not check rule 1 or rule
  2 of "Storage of C" (D9.8). A reviewer reads the reason of the line against these 2 rules. That
  check reads the result type only. It does not see an out parameter, a store into a global or a
  value that goes to another function as an argument. The row of a function is the `//` lines
  directly above the line of its `fn`. A function that stands after another item on its line has no
  row for this check or for a citation, and the message of a citation says so. A call row still
  stands for each function of its line. A citation holds its callee on one line, in a group too. The
  rows `D9.8-gives-*` of `tools/mutations/rows_lint.json` hold the check. A row can hold a line that
  starts `// Audit:`. It states a limit of the row that an audit found, as the row of `write` in
  `std/linux/libc.ft` does. The lint does not read that line.
  The lint finds a
  boundary function by the parameter types that the index records spell, and `fort_lint_rows`
  holds that answer equal to the one of the compiler. A call row names the callee as the body
  spells it, with no white space (`libc.write`, `table[i+1]`). The rows count the calls in the
  text, and the count of the index (the records, and the brackets of a call through a value) is
  the authority: a callee that the text counts lower is an error. Each target lints its own
  `$if` branches and
  `std/<target>`, so the lint step on macOS checks the rows of `std/darwin`. In the VM a
  wrapper script that adds
  `--target arm64-apple-macosx11.0.0` to the compiler, with `--std-dir` set to the output of
  `tools/assemble_std.sh darwin` and `--target darwin`, lints the Darwin side.
  A module of `src/fort` takes `-I src`, because it imports its siblings as `fort.<path>` from
  that root (D9.11); it reads `fort --index` (D20.3) rather than tokenizing
  fort a second time, so the kinds and types it reasons about are the checker's own answers, and a
  second tokenizer cannot drift from the language. `lint` passes `--target`, so each host lints
  its own `std/<target>/*.ft` under its own root: one root declares one libc, and the other
  target's modules are linted on the other host (the `cross-target` test that linted them under an
  assembled root was removed on 2026-09-26).
  `test/highlight_test.py` tokenizes `std/`,
  `src/fort/` and `test/lang/run` against the TextMate grammar, which is the only check that grammar
  has. `agents/lines.py` counts `std/**/*.ft`, nested and target modules included, as source for
  the test-to-code ratio (T-144).
  The compiler and runtime are source too (D14.6).
  What still does not: **there is no formatter** -- indentation,
  spacing, brace placement and blank lines in `.ft` are review's alone, since `.clang-format` has no
  fort equivalent; the lint sees only what the checker resolved, so an unresolved name is judged by
  nothing (D20.3 gives it no record), though the names around it in a file that fails to compile are
  judged as usual and the error is reported beside them; `test/lang/**` is outside the checks of
  D1.4, of `notes/style.md` 3.1 and of the width, because a test exercises the language rather than
  exemplifying the conventions, but `test/lang/run` and `test/lang/programs` get the audit rows of
  D9.8 and the errors of the compiler, each file with the `--cfg` options of its `//! flags:`
  (`ROWS_ONLY` and `lang_options` of `tools/fort_lint.py`); and nothing
  checks import order, doc comments or dead code. Block comments need no check: `/*` is a lexical
  error in the compiler itself (D2.2). A new fort source outside `std/`, `src/fort/`
  and `src/lsp/` is checked by nothing until a glob in `fort_lint.py` names it. A nested test
  module, `test/fort/fir/flow_test.ft`, runs and is linted: the harness takes each `*_test.ft`
  of a module corpus outside `run/`, `fail/`, `programs/` and `support/`. The compiler runs in
  the corpus root, so a nested test spells `-I ../../src -I support` as a root test does.
  **One `fort --index` run judges every file
  of the closure it indexed**, not only the file it names: the run indexes the whole import
  closure and each record carries its own file (D20.3), so `lint_files` takes the first file it
  has not judged as the next entry and reads the records of every file of the set out of that one
  document. One run per file re-checked each closure once per member, which is O(n^2) checker
  work: the 166 files of the default set took 166 runs and 46.9 s under the debug preset, and take
  141 runs and 14.9 s this way (T-095). 127 of those 141 runs are the `test/fort` tests, which no
  module imports, so 141 is near the floor until `fort` accepts more than one entry file. Four
  rules hold the new shape to the old verdict, and a change there must keep all four. A file the
  document does not name stays pending and becomes an entry itself, so no file goes unjudged; a
  run judges a file only when that file's search roots equal the entry's, since a file keeps the
  roots its own set gives it (D9.2), and the default set loses no run to that rule; a run that
  fails gives its error to its entry alone and leaves the other files a run each; `real_path`
  memoises `os.path.realpath` per distinct name, because one document holds 33000 records and the
  uncached filter cost 0.39 s per file, more than the compiler run it filtered. The one behaviour
  that did change: a run's diagnostics go to every file that run judges, so a broken module now
  names itself once in each file of its closure rather than once in each file that imports it.

## 9. The test-to-code ratio

- Every ticket meets the 3:1 test-to-code ratio on its own diff, not on the repository average:
  `python3 agents/lines.py --since main --min 3.0` is an acceptance criterion of every
  ticket that adds **source** lines -- the compiler, `std/*.ft` and the runtime, which are what
  D14.6 counts since T-076, so a ticket writing only library or runtime code answers for its
  tests like any other -- and the implementor runs it before the gate. The repository ratio
  drifted from 3.34 to 2.50 over six tickets while every one of them passed, because a large corpus
  hides a thin diff, and it measured 2.41 on 2026-09-11 (22776 source lines against 54891 test
  lines, the first figure to count `std/` and the runtime). The two numbers answer different
  questions and both are working: the per-ticket rule is not retroactive, so the corpus figure is
  a lagging indicator of everything that landed before it and climbs only asymptotically even if
  every future ticket hits 3:1 exactly. Measure it with
  `tools/vm run 'python3 agents/lines.py'` before quoting it; never repeat the figure from this
  line. A ticket that cannot reach 3:1 says so in its log with the reason rather than lowering the
  number. Run it on the host when the worktree has a VM of its own, because git in that guest
  cannot open the main checkout (`notes/environment.md` 3, T-099); `tools/vm run 'python3
  agents/lines.py --since main --min 3.0'` works only in a VM brought up from the main checkout.
  `--since` reads `git diff main...HEAD`, so it counts **committed** work only. A branch
  whose tests are still staged or untracked reads as the ratio of the commits before them. That
  number is smaller than the truth, and it sends an implementor off to write tests the branch
  already has. Commit first, then measure. Run from a worktree, it needs
  `--root <worktree>`: the default root is the parent of the script's own directory, the main
  checkout, and there it printed `no source lines added` for a branch with 100 source lines
  (T-257, 2026-09-29). Write `python3 agents/lines.py --root "$PWD" --since main --min 3.0`.
- `agents/lines.py` does not see `editors/`. A branch that changes the VS Code extension alone
  therefore has no figure from the tool, and the criterion is met by hand. Count with `git diff
  --numstat main...HEAD` and the tool's own convention: net lines, raw `wc -l`, comments and blank
  lines counted on both sides. T-092 measured 208 net source lines against 710 net test lines,
  which is 3.41. Its first count reported 2.70, because it compared added lines with added lines
  and dropped the deletions. State the two numbers and the command; do not report a figure per
  non-comment line, which no tool here uses. Count the corpus figure on `main` and not on the
  branch. The extension measured 496 source lines against 1154 test lines there, which is 2.33.
  That figure lags for the same reason the repository figure does: the per-ticket rule is not
  retroactive. The branch figure is the one the criterion asks for. T-089 and T-092 both
  rediscovered this rule.
- **`agents/lines.py` does not see a test written in shell or in Python either** (T-131). Its
  `TEST_GLOBS` are `bootstrap0/test/*.c`, `bootstrap0/test/common/*.h`, `test/**/*.ft`,
  and `test/lang/ffi/*.c`. Its `SOURCE_GLOBS` include the two compilers,
  `std/*.ft`, `std/linux/*.ft` and `std/darwin/*.ft` (T-144). So a ticket whose deliverable is
  the build or a tool gets no useful figure: T-131 changed `CMakeLists.txt`, six scripts under
  `tools/` and the language harness, and the tool read
  `+2 source lines, +0 test lines, ratio 0.00`, the 2
  being its one edit to `std/rt.ft`. Measure such a branch by hand, as the `editors/` bullet
  above does, with `git diff --numstat main...HEAD` and the tool's convention: net lines, raw
  `wc -l`, comments and blank lines on both sides. T-131 measured 469 net lines of build, tool and
  harness against 258 net lines of test, which is 0.55. Its log says why it cannot reach 3:1.
  A CMake graph needs a real build. A native workflow and the `fixpoint` test hold that graph.
- **The corpus is smaller than the sizing table of `spec/toolchain.md` 7.6, and T-046 measured by
  how much.** That table sizes the corpus at 565 `run` and 370 `fail` files, 935 together. On
  47f98c2 the corpus holds 643 tests: 400 under `run`, 222 under `fail` and 21 under `programs`,
  which the table counts on its `run` side. `python3 test/lang/run_tests.py --list | tail -1`
  gives the total and
  `for d in test/lang/{run,fail}/* test/lang/programs; do echo "$d $(ls "$d" | wc -l)"; done`
  splits it by area, the three sums of its rows being the 400, the 222 and the 21. Seventeen of
  the table's twenty rows are under their row and three are over: `stdlib` holds 115 `run` files
  against 45, `ownership` 24 `run` and 38 `fail` against 15 and 20, and `programs` 21 against
  20. The largest gaps are `strings` (5 of 30 `run`), `mutability` (5 of 20 and 10 of 40),
  `lexical` (5 of 30 and 15 of 30) and `control` (14 of 45). Four directories have no row in the
  table at all and hold 89 tests: `errors` (32), `modes` (30), `switch` (16) and `declarations`
  (11). The corpus figure of `agents/lines.py` moves with the same shortfall: it read 2.17 on
  47f98c2 (52163 source lines against 113082 test lines) against the 3.0 D14.6 then set. **The
  user took that decision on 2026-09-14: no backfill, and the target drops to above 2.0**, which
  the corpus meets (2.19 on 865a15c, `python3 agents/lines.py`). The per-branch criterion stays at
  `--min 3.0`, because a branch minimum above the corpus target is what holds the corpus above its
  floor; a ticket still answers for its own diff.
- The ratio is a prompt, not a verdict: what a review asks is which rules of the decisions a ticket
  cites have no test at all, unit or language, and the answer decides the ticket. T-014 measured
  0.76 and merged, because the number could not see that it took 57 entries out of xfail.txt -- a
  body of language tests that already existed and only then began to exercise the code, adding not a
  line to the diff -- while the coverage question found three rules that were untested and also
  broken (a noreturn function type that never matched, an unchecked shift count that made the two
  build modes disagree, and an index expression that handed out a pointer into a dead temporary).
  Ask a reviewer for the list of untested rules whenever a ticket misses the ratio, and merge or
  refuse on that list.
