#!/usr/bin/env python3
"""Hold the split of the null check repair against each order of the operands of one item.

The lowering completes a pending move before a later operand checks its source.
Six additional programs check the first failing location, the event and field order. The test
builds each sequence of 1 to 4 operands of 5 forms, 780 sequences, as the arguments of a call and
as the members of a literal: 1560 cases. The forms are `move(xK)` of a local, `move(p->a->b)`,
`p->a->v`, `new(leaf)` and `mk(K)`, a call that writes a line and returns a new pointer. One
generated program holds the cases. The test builds it in 3 modes: the default level, `--release`
and `-Xcc -O0`, and it runs it with `--fir-run` as the fourth mode.

Each mode runs the program twice in two ways. With no argument, the program runs each case with
a valid `p->a`, and the output must be the output of the model of this script: the lines of the
calls and then the values of the operands in order. The second `move(p->a->b)` of a case gives
null, which the case writes as 1000. With the number of a case as its argument, the program runs
that case with a null `p->a`. Each case with a `move(p->a->b)` or a `p->a->v` must write the
lines of the calls before the first of them and end with `runtime error: null dereference` and
SIGABRT at it, which is where the program dereferences null. Each other case must run as with a
valid pointer. The fourth mode runs only the null cases of the sequences of 1 or 2 operands,
because each run of `--fir-run` lowers the whole program again; the native modes run all 1320.

The script exits 0 when each build and each run gives the output of the model, and 1 when one
does not.
"""

import argparse
import collections
import concurrent.futures
import itertools
import pathlib
import subprocess
import sys
import tempfile

# The forms of an operand: the text of the operand and the type of its parameter or member.
FORMS = ("x", "b", "v", "n", "c")
OWNED = "leaf mut* own"
TYPES = {"x": OWNED, "b": OWNED, "v": "i32", "n": OWNED, "c": OWNED}
# The sequences: each sequence of 1 to 4 forms, 780 of them.
SEQUENCES = [s for n in range(1, 5) for s in itertools.product(FORMS, repeat=n)]
SEQUENCE_COUNT = 780
# The cases: each sequence as the arguments of a call and as the members of a literal.
SHAPES = ("call", "literal")
CASE_COUNT = 1560
# The cases whose null run dereferences null: a sequence with a `b` or a `v`, 660 sequences.
NULL_CASE_COUNT = 1320
# The cases whose null run `--fir-run` holds: the sequences of 1 or 2 operands with a `b` or a
# `v`, 18 sequences.
FIR_NULL_LENGTH = 2
FIR_NULL_COUNT = 36
# The cases of one function of the dispatch of the program.
GROUP = 40
# The native modes, as the options of `fort`.
MODES = (("default", []), ("release", ["--release"]), ("O0", ["-Xcc", "-O0"]))
PRELUDE = """import std.str;

struct leaf {
    i32 value;
}

struct mid {
    i32 v;
    leaf mut* own b;
}

struct top {
    mid mut* a;
}

fn quiet(i32 k) leaf mut* own {
    leaf mut* own l = new(leaf);
    l->value = k;
    return l;
}

fn mk(i32 k) leaf mut* own {
    println("mk ", k);
    return quiet(k);
}

fn value_of(leaf mut* own l) i32 {
    i32 mut v = 1000;
    if (l != null) {
        v = l->value;
    }
    del(l);
    return v;
}
"""


def operand(form, k):
    """The text of the operand of `form` at position `k`."""
    return {
        "x": f"move(x{k})",
        "b": "move(p->a->b)",
        "v": "p->a->v",
        "n": "new(leaf)",
        "c": f"mk({20 + k})",
    }[form]


def value(form, k, moved):
    """The value that the case writes for the operand of `form` at position `k`. `moved` says
    that an earlier operand moved `p->a->b`."""
    return {
        "x": 100 + k,
        "b": 1000 if moved else 5,
        "v": 7,
        "n": 0,
        "c": 20 + k,
    }[form]


def read(form, place):
    """The value of the parameter or the member `place` of `form`: an owner gives its value and
    ends."""
    if TYPES[form] == OWNED:
        return f"value_of(move({place}))"
    return place


def locals_of(sequence):
    """The declarations of the locals that the `x` operands move."""
    return [
        f"    leaf mut* own x{k} = quiet({100 + k});"
        for k, form in enumerate(sequence)
        if form == "x"
    ]


def case_text(number, shape, sequence):
    """The functions of case `number`: `case_<number>(top mut* p)` and its callee or type."""
    args = ", ".join(operand(form, k) for k, form in enumerate(sequence))
    out = []
    if shape == "call":
        params = ", ".join(f"{TYPES[form]} o{k}" for k, form in enumerate(sequence))
        values = ', " ", '.join(read(form, f"o{k}") for k, form in enumerate(sequence))
        out.append(f"fn sink_{number}({params}) void {{")
        out.append(f"    println({values});")
        out.append("}")
        out.append(f"fn case_{number}(top mut* p) void {{")
        out.extend(locals_of(sequence))
        out.append(f"    sink_{number}({args});")
        out.append("}")
        return out
    members = " ".join(f"{TYPES[form]} m{k};" for k, form in enumerate(sequence))
    inits = ", ".join(f".m{k} = {operand(form, k)}" for k, form in enumerate(sequence))
    values = ', " ", '.join(read(form, f"q.m{k}") for k, form in enumerate(sequence))
    out.append(f"struct pack_{number} {{ {members} }}")
    out.append(f"fn case_{number}(top mut* p) void {{")
    out.extend(locals_of(sequence))
    out.append(f"    pack_{number} q = pack_{number}{{{inits}}};")
    out.append(f"    println({values});")
    out.append("}")
    return out


def cases():
    """The cases in order: each sequence as a call and then as a literal."""
    return [(shape, sequence) for sequence in SEQUENCES for shape in SHAPES]


def program():
    """The text of the program of each case."""
    out = [PRELUDE]
    table = cases()
    for number, (shape, sequence) in enumerate(table):
        out.extend(case_text(number, shape, sequence))
    for number in range(len(table)):
        out.append(f"fn run_{number}(bool valid) void {{")
        out.append("    mid mut m = mid{.v = 7, .b = quiet(5)};")
        out.append("    top mut t = top{.a = &m};")
        out.append("    if (!valid) {")
        out.append("        t.a = null;")
        out.append("    }")
        out.append(f"    case_{number}(&t);")
        out.append("    del(m.b);")
        out.append("}")
    groups = range(0, len(table), GROUP)
    for first in groups:
        out.append(f"fn group_{first}(i64 k, bool valid) void {{")
        for number in range(first, min(first + GROUP, len(table))):
            out.append(f"    if (k == {number}) {{")
            out.append(f"        run_{number}(valid);")
            out.append("    }")
        out.append("}")
    out.append("fn run(i64 k, bool valid) void {")
    for first in groups:
        out.append(f"    if (k < {first + GROUP}) {{")
        out.append(f"        group_{first}(k, valid);")
        out.append("        return;")
        out.append("    }")
    out.append("}")
    out.append("fn main(string@ args) i32 {")
    out.append("    i64 mut k = 0;")
    out.append("    if (args.len < 2) {")
    out.append(f"        while (k < {len(table)}) {{")
    out.append('            println("case ", k);')
    out.append("            run(k, true);")
    out.append("            k += 1;")
    out.append("        }")
    out.append("        return 0;")
    out.append("    }")
    out.append("    if (!str.parse_i64(args[1], &k)) {")
    out.append("        return 2;")
    out.append("    }")
    out.append('    println("case ", k);')
    out.append("    run(k, false);")
    out.append("    return 0;")
    out.append("}")
    return "\n".join(out) + "\n"


def calls_before(sequence, stop):
    """The lines of the `c` operands of `sequence` before position `stop`."""
    return [f"mk {20 + k}" for k, form in enumerate(sequence[:stop]) if form == "c"]


def valid_lines(sequence):
    """The lines of one case with a valid `p->a`: the lines of the calls, then the values."""
    values = []
    moved = False
    for k, form in enumerate(sequence):
        values.append(str(value(form, k, moved)))
        moved = moved or form == "b"
    return calls_before(sequence, len(sequence)) + [" ".join(values)]


def first_null(sequence):
    """The position of the first operand that dereferences `p->a`, or None."""
    for k, form in enumerate(sequence):
        if form in ("b", "v"):
            return k
    return None


def valid_output():
    """The output of the program with no argument."""
    out = []
    for number, (_, sequence) in enumerate(cases()):
        out.append(f"case {number}")
        out.extend(valid_lines(sequence))
    return "\n".join(out) + "\n"


def null_cases():
    """Each case whose null run dereferences null, with its stdout."""
    out = []
    for number, (_, sequence) in enumerate(cases()):
        stop = first_null(sequence)
        if stop is not None:
            lines = [f"case {number}"] + calls_before(sequence, stop)
            out.append((number, len(sequence), "\n".join(lines) + "\n"))
    return out


def run(command, timeout):
    """The status, the stdout and the stderr of `command`."""
    try:
        done = subprocess.run(command, capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return None, b"", b"timeout"
    return done.returncode, done.stdout, done.stderr


def compare(label, got, stdout, null):
    """A line for each way in which the run `got` differs from the model, or none."""
    status, out, err = got
    text = err.decode("utf-8", "replace").strip().replace("\n", " | ")[:300]
    if null:
        if status != -6:
            return [f"{label}: status {status}, want SIGABRT: {text}"]
        if err != null:
            return [f"{label}: stderr {text!r}, want {null!r}"]
    elif status != 0 or err:
        return [f"{label}: status {status}: {text}"]
    if out.decode("utf-8", "replace") != stdout:
        return [f"{label}: stdout differs: {out[:200]!r} want {stdout[:200]!r}"]
    return []


def order_cases():
    """Literal members can move a pointer before another member reads it."""
    head = """struct leaf { i32 value; }
struct node { i32 value; leaf* own next; }
struct pair { leaf* own a; i32 b; i32 c; }
fn use(node mut* n, i32* other) i32 {
"""
    tail = """
    del(p.a);
    return p.b + p.c;
}
fn main() i32 {
    node mut h = node{1, new(leaf)};
    println(use(&h, null));
    del(h.next);
    return 0;
}
"""
    for name, fields, col in (
        ("positional", "move(n->next), n->next->value, *other", 41),
        ("repeated", "move(n->next), n->next->value, n->next->value", 41),
        ("arithmetic", "move(n->next), n->next->value + 1, 2", 41),
        ("designated", ".a = move(n->next), .c = n->next->value, .b = *other", 51),
    ):
        text = head + "    pair p = pair{" + fields + "};" + tail
        yield name, text, f"5:{col}", "null dereference"
    span = """struct node { i32 mut@ own xs; }
struct pair { i32 mut@ own rest; i32 value; }
fn use(node mut* n) i32 {
    pair p = pair{move(n->xs), n->xs[0]};
    del(p.rest);
    return p.value;
}
fn main() i32 {
    node mut h = node{new(i32, 1)};
    println(use(&h));
    del(h.xs);
    return 0;
}
"""
    yield "span", span, "4:37", "index 0 out of range for length 0"
    # Reversing the field order would read the old length. The named literal must give 0.
    named = span.replace("i32 mut@ own rest; i32 value;", "i32 value; i32 mut@ own rest;")
    named = named.replace(
        "move(n->xs), n->xs[0]", ".rest = move(n->xs), .value = cast(n->xs.len, i32)"
    )
    yield "length", named, None, None


def check_order(base, tmp, timeout):
    """Compare the complete diagnostic and the interpreter event in each affected case."""
    failures = []
    runs = 0
    for name, text, pos, error in order_cases():
        source = pathlib.Path(tmp) / f"{name}.ft"
        source.write_text(text, encoding="utf-8")
        for mode, flags in (*MODES, ("fir", ["--fir-run", "--fir-events"])):
            label = f"{mode} {name}"
            cmd = base + flags + [str(source)]
            if mode != "fir":
                binary = str(source.with_suffix(".bin"))
                built = run(cmd + ["-o", binary], timeout)
                if built[0] != 0:
                    failures.append(f"{label}: build failed: {built[2][-2000:]!r}")
                    continue
                cmd = [binary]
            got = run(cmd, timeout)
            runs += 1
            want = (0, b"0\n", b"")
            if error:
                diagnostic = f"{source}:{pos}: runtime error: {error}\n"
                if mode == "fir" and error == "null dereference":
                    diagnostic += (
                        f"fort: event use after move in {name}.use at {pos} "
                        f"through moved {name}.main _1 by a callee\n"
                    )
                want = (-6, b"", diagnostic.encode())
            if got != want:
                failures.append(f"{label}: got {got!r}, want {want!r}")
    print(f"null_split: literal order: {runs} runs, {len(failures)} differ")
    return failures


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--fort", required=True, help="the compiler")
    parser.add_argument("--std-dir", required=True, help="the standard root of the built target")
    parser.add_argument("--cc", help="the C compiler that links a program")
    parser.add_argument("--target", help="the target triple")
    parser.add_argument("-j", "--jobs", type=int, default=4, help="runs at once")
    parser.add_argument("--timeout", type=float, default=600.0, help="the limit of one step")
    args = parser.parse_args(argv)
    assert len(SEQUENCES) == SEQUENCE_COUNT
    assert len(cases()) == CASE_COUNT
    nulls = null_cases()
    assert len(nulls) == NULL_CASE_COUNT
    fir_nulls = [c for c in nulls if c[1] <= FIR_NULL_LENGTH]
    assert len(fir_nulls) == FIR_NULL_COUNT
    base = [args.fort, "--std-dir", args.std_dir]
    if args.cc:
        base += ["--cc", args.cc]
    if args.target:
        base += ["--target", args.target]
    failures = []
    tally = collections.Counter()
    runs = 0
    with tempfile.TemporaryDirectory(prefix="fort-null-split-") as tmp:
        failures.extend(check_order(base, tmp, args.timeout))
        source = pathlib.Path(tmp) / "split.ft"
        text = program()
        source.write_text(text, encoding="utf-8")
        # The first access through p->a must fail at its second arrow.
        diagnostics = [
            f"{source}:{n}:{line.index('p->a->') + 5}: runtime error: null dereference\n".encode()
            for n, line in enumerate(text.splitlines(), 1)
            if "p->a->" in line
        ]
        assert len(diagnostics) == len(nulls)
        errors = dict(zip((case[0] for case in nulls), diagnostics))
        want = valid_output()
        commands = []
        for name, options in MODES:
            binary = str(pathlib.Path(tmp) / f"split_{name}")
            built = run(base + options + ["-o", binary, str(source)], args.timeout)
            if built[0] != 0:
                failures.append(f"{name}: the build failed: {built[2][-2000:]!r}")
                continue
            commands.append((f"{name} valid", [binary], want, False))
            for number, _, stdout in nulls:
                cmd = [binary, str(number)]
                commands.append((f"{name} case {number}", cmd, stdout, errors[number]))
        fir = base + ["--fir-run", str(source)]
        commands.append(("fir valid", fir, want, False))
        for number, _, stdout in fir_nulls:
            cmd = fir + ["--", str(number)]
            commands.append((f"fir case {number}", cmd, stdout, errors[number]))
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            done = pool.map(lambda c: (c, run(c[1], args.timeout)), commands)
            for (label, _, stdout, null), got in done:
                runs += 1
                found = compare(label, got, stdout, null)
                failures.extend(found)
                kind = "null" if null else "valid"
                tally[f"{label.split()[0]} {kind}"] += len(found)
    for line in failures[:50]:
        print(line)
    for key in sorted(tally):
        print(f"null_split: {key}: {tally[key]} differ")
    print(
        f"null_split: {CASE_COUNT} cases, {SEQUENCE_COUNT} sequences, {runs} runs, "
        f"{len(failures)} differ"
    )
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
