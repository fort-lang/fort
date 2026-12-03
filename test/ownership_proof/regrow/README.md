# Concrete `regrow` cases

These five sources test allocation identity and owner transfer under D12.2 and D17.22.
They stay outside language and module test discovery. Do not run `stale_equal.ft`.
The static reference model rejects its old view under `spec/ownership-proof.md` 2.

| Source | Model test | Native exit |
|---|---|---|
| `scalar_live.ft` | `test_scalar_live_probe` | 23 |
| `stale_equal.ft` | `test_stale_equal_probe` | Compile only |
| `child_kept.ft` | `test_child_kept_probe` | 29 |
| `empty_allocated.ft` | `test_empty_allocated_probe` | 0 |
| `empty_null.ft` | `test_empty_null_probe` | 0 |

`test/ownership_model_regrow_test.py` builds independent typed programs for these sources.
It observes individual scalar reads instead of calculating the final sum in `scalar_live.ft`.
The test adds the observed values and checks 23. The model represents concrete span lengths
with registered array layouts. Each array names its typed element layout.
The tests also check nested owner slots and borrowed fields.
They check fresh equal-count storage and empty owners.

Each allocation has a history. A transfer records its previous and next owner locations.
A missing location means that the value is in transit. A release records the retired leaves.
The tests replay these events and check one owner location for each live identity.
The equal-count failure names allocation 1 and its release in `grow`.
The child test keeps allocation 2 across the container transfer.
The old child slot becomes empty before the old container release.

D12.2 evaluates the source move before the count. The count tests cover a saved count,
a negative count, a short count, size overflow, and a read of the emptied source header.
The last test uses `Length(source)`, which gives 0. Multiplication by 2 keeps that value at 0.
An abort has no result allocation. It can leave the source owner in transit.
The model does not claim byte padding effects or allocator exhaustion behavior.

Run the model tests without a compiler:

```sh
python3 -m unittest discover -s test -p 'ownership_model*test.py'
```

The native probe on `voyager.local` uses the Darwin arm64 compiler and standard root from
`a2ba5b0dc73590fad01d80f78947138799d85a4e`. All five sources lower with `--fir`.
The four executed sources give the exits in the table. No rejected source executes.
Set `compiler` and `standard` to a compiler and its standard root. Run from the repository root:

```sh
mkdir -p build/native-regrow
for source in test/ownership_proof/regrow/*.ft; do
    "$compiler" --std-dir "$standard" --fir "$source" \
        > "build/native-regrow/$(basename "$source" .ft).fir" || exit 1
done
for name in scalar_live child_kept empty_allocated empty_null; do
    "$compiler" --std-dir "$standard" --cc clang \
        "test/ownership_proof/regrow/$name.ft" -o "build/native-regrow/$name" || exit 1
    case "$name" in
        scalar_live) expected=23 ;;
        child_kept) expected=29 ;;
        *) expected=0 ;;
    esac
    status=0
    "build/native-regrow/$name" || status=$?
    test "$status" -eq "$expected" || exit 1
done
```

The existing `test/fort/fir/interpreter_regrow_test.ft` supplies separate runtime evidence.
It checks scalar moves, nested owners, runtime failure order, and stale storage events.
It does not supply expected outcomes to the concrete reference model.
