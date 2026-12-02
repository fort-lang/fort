# Whole-program ownership fixtures

These six programs define three acceptance pairs for the approved static ownership redesign.
The planned specification is `spec/ownership-proof.md`, under decision D17.22.
The expected verdicts follow the approved rules. The current ownership implementation supplies no
expected verdict. A borrow keeps its source through a copy, field, call, and return. A move keeps
allocation identity. Release ends that identity.

The programs use current fort grammar. They need no lifetime annotations or `unsafe`.
They use no external input. Keep this directory outside `test/lang/` and `test/fort/` discovery.
The standard test runner must not execute the rejected programs.

## Expected static verdicts and source anchors

Each rejected source has one `// reject:` marker. The marker identifies the use that must fail.
A diagnostic can also identify the earlier release and borrow source. No diagnostic wording is
required yet.

| Source | Static verdict | Source anchor |
|---|---|---|
| `buffer_accept.ft` | accept | line 24: `before[0]`; line 29: `after[0]` |
| `buffer_reject.ft` | reject | line 25: `before[0]`; `buffer_after_grow` |
| `list_accept.ft` | accept | line 32: `last->prev`; line 36: `rest->prev = null` |
| `list_reject.ft` | reject | line 28: `chain.head->prev->value`; `list_back_link_after_release` |
| `parser_accept.ft` | accept | lines 33 and 36: `kept.tokens[0].bytes[i]` and `[1].bytes[i]` |
| `parser_reject.ft` | reject | line 34: `kept.tokens[0].bytes[i]`; `parser_retained_view_in_loop` |

### Buffer with borrowed slices

`view` returns a slice of the owned buffer. The accepted program finishes its first slice reads
before `grow`. It gets a new slice after growth. `grow` copies the elements, releases the old
allocation, and installs the larger allocation.

The rejected program retains the first slice across `grow`. The release in `grow`, line 11, ends
its source allocation. The read at line 25 must fail, although the release occurs through a helper
call. Copying elements into a new allocation does not change the old slice's source.

### Owned list with borrowed back-links

Three nodes own their next node. Each back-link borrows its previous node. The accepted program
walks both directions after the owner moves into `chain`. Those moves keep allocation identity.
Before it releases the first node, it clears the second node's back-link. It then moves the second
node into the head slot. Cleanup releases the two remaining nodes.

The rejected program leaves the second node's back-link unchanged. It releases the first node at
line 26. The projected read through `chain.head->prev` at line 28 must fail. The new head remains
live, but its back-link still names the released node.

### Parser that retains input views

`parse` finds the space in the byte sequence `ab cd`. It keeps the input view in `p.input` and
stores two slices in token fields. The returned parser keeps those sources after the call ends.
The accepted program reads both tokens in loops before it releases the input.

The rejected program releases the input at line 31, before the loop at line 33.
The token read at line 34 must fail on the first iteration. The view remains in a token field of
the returned parser. Neither the return nor the loop changes its source.

## Unique reference write targets

Each declaration writes its own local slot. Aggregate initializers write fields of that local.
The following assignments cover the reference slot writes in the accepted programs.
Moves also empty their exact source slots.

| Source | Reference assignments | Target argument |
|---|---|---|
| `buffer_accept.ft` | line 12: `b->data` | The only call passes `&b`, one local buffer. |
| `list_accept.ft` | lines 18 to 21: `prev` and `next` | Three distinct `new(node)` sites. |
| `list_accept.ft` | line 28: `current` | One local pointer slot. |
| `list_accept.ft` | line 36: `rest->prev` | The moved second node, from one allocation site. |
| `list_accept.ft` | line 38: `chain.head` | One local field. |
| `parser_accept.ft` | lines 14, 15, and 19: token `bytes` | Constant indices in local `p`. |

The parser has three token assignment sites. Each site writes one fixed field.
The buffer copy loop writes scalar elements. The parser sum loops write scalar totals.
The list loop reads alternative nodes but writes only the local `current` slot.

## Expected accepted output

All accepted programs exit 0. Each output ends with a newline.

`buffer_accept.ft`:

```
before=30
after=60 capacity=4
```

`list_accept.ft`:

```
forward=60
back=30 20 10
head=20 has_prev=false
```

`parser_accept.ft`:

```
lengths=2 2
sum=394
```

## Baseline behavior and reproduction

The recorded baseline is `a2ba5b0dc73590fad01d80f78947138799d85a4e`.
Its compiler parses all six fixtures. `parser_accept.ft` compiles, exits 0, and gives the output
above. The current ownership pass blocks the other two accepted programs:

- `buffer_accept.ft:24:24` reports `use after move or del: 'b.data' can be vacated here`.
  Its note at `23:19` says `'b.data' can change in this call`, for `view(&b)`.
  The same error occurs at `26:5` and `29:23`.
- `list_accept.ft:21:17` reports
  `overwriting owned value: cannot prove 'first->next' is empty here`.
  Its note says `del or move 'first->next' before this store`.

These are exact baseline blockers. The expected accepted verdicts remain requirements for the
redesign. The read-only `view` does not vacate buffer storage. The first node starts with a
null `next` field. Writes to the other nodes do not change that field.

The source lint with the baseline compiler also stops on these ownership blockers.
It cannot complete its index-based checks for those sources.
No rejected program runs during validation.

Run these commands from the checkout root. Use a native Linux or Darwin host.
Put LLVM 18 `clang` and `opt` on `PATH`. The build follows `tools/bootstrap.ref`.
At the recorded baseline, the commands build the measured compiler and its standard library.

```sh
cmake -S . -B build/ownership-native -G Ninja -DCMAKE_BUILD_TYPE=Debug \
    -DFORT_TARGET_CC=clang -DFORT_OPT=opt
cmake --build build/ownership-native --target fort
compiler=build/ownership-native/fort
standard=build/ownership-native/std
mkdir -p build/ownership-programs
```

To repeat parsing:

```sh
for source in test/ownership_proof/programs/*.ft; do
    "$compiler" --ast "$source" > "build/ownership-programs/$(basename "$source").ast" || exit 1
done
```

To repeat the accepted build results:

```sh
for source in test/ownership_proof/programs/*_accept.ft; do
    output="build/ownership-programs/$(basename "$source" .ft)"
    if "$compiler" --std-dir "$standard" --cc clang "$source" -o "$output"; then
        "$output" || exit 1
    fi
done
```

To repeat the source lint:

```sh
python3 tools/fort_lint.py --fort "$compiler" --std-dir "$standard" \
    test/ownership_proof/programs/*.ft
```
