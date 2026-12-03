#!/usr/bin/env python3
"""Compare eight resolved calls with interpreter revision eef6e401."""

import itertools
import json
from pathlib import Path
import sys


FUNCTIONS = """fn pick_left(i32* first, i32* second) i32* { return first; }
fn pick_right(i32* first, i32* second) i32* { return second; }

fn choose(bool left_side) fn (i32*, i32*) i32* {
    if (left_side) { return pick_left; }
    return pick_right;
}

fn main(string@ args) i32 {
    bool left_side = args.len > 1;
    i32 mut* own mut left = new(i32);
    i32 mut* own mut right = new(i32);
    *left = 11;
    *right = 22;
    fn (i32*, i32*) i32* selected = choose(left_side);
"""

CASES = {
    "both_live": ((), ("    del(left);", "    del(right);")),
    "correlated_release": (
        ("    if (left_side) { del(right); } else { del(left); }",),
        ("    if (left_side) { del(left); } else { del(right); }",),
    ),
    "release_left": (("    del(left);",), ("    del(right);",)),
    "same_actual": (("    del(right);",), ("    del(left);",)),
}


def concrete(m, case, left_side):
    leaf, local, slot = m.Leaf, m.Local, m.Slot
    layouts = (
        m.Layout("int", (leaf((), m.Kind.SCALAR),)),
        m.Layout("owner", (leaf((), m.Kind.OWNER, "int", True),)),
        m.Layout("view", (leaf((), m.Kind.BORROW, "int"),)),
    )
    parameters = (slot("first", "view"), slot("second", "view"))
    chosen = "first" if left_side else "second"
    return_arg = m.Block("entry", (), m.Return(m.Copy(local(chosen))))
    callee = m.Function("selected", (return_arg,), parameters=parameters, result="view")
    view = local("view")
    actuals = (local("left"), local("left" if case == "same_actual" else "right"))
    ops = [
        m.Allocate(local("left")),
        m.Allocate(local("right")),
        m.Store(m.Deref(local("left")), m.Literal(11)),
        m.Store(m.Deref(local("right")), m.Literal(22)),
        m.Call("selected", tuple(m.Lend(item) for item in actuals), view),
    ]
    live = ["left", "right"]
    release = {
        "both_live": None,
        "correlated_release": "right" if left_side else "left",
        "release_left": "left",
        "same_actual": "right",
    }[case]
    if release is not None:
        ops.append(m.Release(local(release)))
        live.remove(release)
    read_at = len(ops)
    ops.append(m.Read(m.Deref(view)))
    ops.extend(m.Release(local(name)) for name in live)
    entry = m.Function(
        "main",
        (m.Block("entry", tuple(ops), m.Return()),),
        locals=(slot("left", "owner"), slot("right", "owner"), slot("view", "view")),
    )
    result = m.run(m.Program(layouts, (entry, callee)))
    if case == "release_left" and left_side:
        assert result.status is m.Status.VIOLATION, result
        assert result.failure.category is m.Category.DANGLING, result
        assert result.failure.site == m.Site("main", "entry", read_at), result
        return None
    assert result.status is m.Status.NORMAL, result
    value = dict(result.observations[0].leaves)[()]
    assert value == (11 if left_side or case == "same_actual" else 22), result
    return value


def main():
    sys.path.insert(0, sys.argv[1])
    import ownership_model as m

    output = Path(sys.argv[2])
    output.mkdir(parents=True, exist_ok=True)
    for case, (before, after) in CASES.items():
        second = "left" if case == "same_actual" else "right"
        lines = (
            f"    i32* view = selected(left, {second});",
            *before,
            "    i32 value = *view;",
            *after,
            "    return value;",
            "}",
            "",
        )
        (output / f"{case}.ft").write_text(FUNCTIONS + "\n".join(lines))
    rows = []
    for case, left_side in itertools.product(CASES, (False, True)):
        value = concrete(m, case, left_side)
        rows.append({"source": f"{case}.ft", "left_side": left_side, "value": value})
    (output / "outcomes.json").write_text(json.dumps(rows, indent=2) + "\n")
    print("Eight resolved calls match. Seven accept. One reads a released source.")


if __name__ == "__main__":
    main()
