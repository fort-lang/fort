#!/usr/bin/env python3
"""Generate cases for owner moves, release, and empty destination slots."""

import argparse
import itertools
import json
from pathlib import Path
import sys

from proof_matrix import write_test


CASES = {
    "move_right": (("move", "right_copy", "right"),),
    "move_both": (("move", "left_copy", "left"), ("move", "right_copy", "right")),
    "drop_left": (("release", "left"),),
    "drop_right": (("release", "right"),),
    "release_after_move": (("move", "left_copy", "left"), ("release", "left_copy")),
    "replace_after_move": (("move", "left_copy", "left"), ("release", "left_copy"),
                           ("allocate", "left")),
    "move_into_empty": (("empty", "right_copy"), ("assign", "right_copy", "right")),
    "release_empty_twice": (("release", "left"), ("release", "left")),
}


def build(m, wrapped, formal, same, actions):
    leaf, local, slot = m.Leaf, m.Local, m.Slot
    layouts = (
        m.Layout("scalar", (leaf((), m.Kind.SCALAR),)),
        m.Layout("owner", (leaf((), m.Kind.OWNER, "scalar", True),)),
        m.Layout("borrow", (leaf((), m.Kind.BORROW, "scalar"),)),
    )
    params = (slot("first", "borrow"), slot("second", "borrow"))
    select = m.Function("select", (m.Block("entry", (), m.Return(m.Copy(local(formal)))),),
                        parameters=params, result="borrow")
    callee = "wrap" if wrapped else "select"
    functions = [select]
    lines = [f"fn select(i32* first, i32* second) i32* {{ return {formal}; }}"]
    if wrapped:
        forward = m.Call("select", tuple(m.Copy(local(p.name)) for p in params), local("view"))
        block = m.Block("entry", (forward,), m.Return(m.Copy(local("view"))))
        functions.append(m.Function("wrap", (block,), parameters=params, result="borrow",
                                    locals=(slot("view", "borrow"),)))
        lines.append("fn wrap(i32* first, i32* second) i32* { return select(first, second); }")
    actuals = ("left", "left" if same else "right")
    selected = actuals[0 if formal == "first" else 1]
    lines.append("fn main() i32 {")
    owners = {"left": "left", "right": "right"}
    sites = {}
    released = {}
    ops = []
    for name, value in (("left", 11), ("right", 22)):
        sites[name] = len(lines) + 1
        lines.extend((f"    i32 mut* own mut {name} = new(i32);", f"    *{name} = {value};"))
        ops.extend((m.Allocate(local(name)), m.Store(m.Deref(local(name)), m.Literal(value))))
    lines.append(f"    i32* view = {callee}({', '.join(actuals)});")
    ops.append(m.Call(callee, tuple(m.Lend(local(name)) for name in actuals), local("view")))
    for kind, name, *rest in actions:
        if kind == "release":
            origin = owners[name]
            if origin:
                released[origin] = len(lines) + 1
            owners[name] = None
            lines.append(f"    del({name});")
            ops.append(m.Release(local(name)))
        elif kind == "allocate":
            assert owners[name] is None
            owners[name] = "fresh"
            lines.extend((f"    {name} = new(i32);", f"    *{name} = 33;"))
            ops.extend((m.Allocate(local(name)), m.Store(m.Deref(local(name)), m.Literal(33))))
        elif kind == "empty":
            owners[name] = None
            lines.append(f"    i32 mut* own mut {name} = null;")
        else:
            source = rest[0]
            owners[name], owners[source] = owners[source], None
            prefix = "i32 mut* own " if kind == "move" else ""
            lines.append(f"    {prefix}{name} = move({source});")
            ops.append(m.Store(local(name), m.Move(local(source))))
    read = len(lines) + 1
    op_read = len(ops)
    lines.append("    i32 value = *view;")
    ops.append(m.Read(m.Deref(local("view"))))
    for name, origin in owners.items():
        if origin:
            lines.append(f"    del({name});")
            ops.append(m.Release(local(name)))
    lines.extend(("    return value;", "}", ""))
    body = m.Block("entry", tuple(ops), m.Return())
    locals_ = tuple(slot(name, "owner") for name in owners) + (slot("view", "borrow"),)
    entry = m.Function("main", (body,), locals=locals_)
    result = m.run(m.Program(layouts, (*functions, entry)))
    release = released.get(selected)
    if release is not None:
        assert result.status is m.Status.VIOLATION, result
        assert result.failure.category is m.Category.DANGLING, result
        assert result.failure.site == m.Site("main", "entry", op_read), result
    else:
        assert result.status is m.Status.NORMAL, result
        assert dict(result.observations[0].leaves) == {(): 11 if selected == "left" else 22}, result
    return "\n".join(lines), sites[selected], read, release


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model_dir", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(args.model_dir))
    import ownership_model as m

    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    cases = itertools.product((False, True), ("first", "second"), (False, True), CASES)
    for index, (wrapped, formal, same, action) in enumerate(cases):
        code, alloc, read, release = build(m, wrapped, formal, same, CASES[action])
        path = output / f"owner_case_{index:02}.ft"
        path.write_text(code)
        rows.append({"source": path.name, "allocation": alloc, "read": read,
                     "release": release, "wrapped": wrapped, "action": action})
    (output / "outcomes.json").write_text(json.dumps(rows, indent=2) + "\n")
    write_test(output, rows, "proof_owner_actions", "owner actions")
    rejected = sum(row["release"] is not None for row in rows)
    print(f"{len(rows)} concrete cases match. {len(rows) - rejected} accept. {rejected} reject.")


if __name__ == "__main__":
    main()
