#!/usr/bin/env python3
"""Generate checked field cases from the reviewed concrete interpreter."""

import argparse
import hashlib
import itertools
import json
from pathlib import Path
import sys


def from_block(model, name, ops, *, parameters=(), locals_=()):
    block = model.Block("entry", tuple(ops), model.Return())
    return model.Function(name, (block,), parameters=parameters, locals=locals_)


def write_concrete(model, same, reverse, wrapped, released):
    local, leaf, slot = model.Local, model.Leaf, model.Slot
    layouts = (
        model.Layout("int", (leaf((), model.Kind.SCALAR),)),
        model.Layout("owner", (leaf((), model.Kind.OWNER, "int", True),)),
        model.Layout("view", (leaf((), model.Kind.BORROW, "int"),)),
        model.Layout("box", (leaf(("view",), model.Kind.BORROW, "int"),)),
        model.Layout("box_ref", (leaf((), model.Kind.BORROW, "box", True),)),
    )
    params = (
        slot("first", "box_ref"),
        slot("second", "box_ref"),
        slot("a", "view"),
        slot("b", "view"),
    )
    writes = (
        model.Store(model.Deref(local("first"), ("view",)), model.Copy(local("a"))),
        model.Store(model.Deref(local("second"), ("view",)), model.Copy(local("b"))),
    )
    stamp = from_block(model, "stamp", writes[::-1] if reverse else writes, parameters=params)
    wrap = from_block(
        model,
        "wrap",
        (model.Call("stamp", tuple(model.Copy(local(param.name)) for param in params)),),
        parameters=params,
    )
    operations = [
        model.Allocate(local("left")),
        model.Allocate(local("right")),
        model.Store(model.Deref(local("left")), model.Literal(11)),
        model.Store(model.Deref(local("right")), model.Literal(22)),
        model.Call(
            "wrap" if wrapped else "stamp",
            (
                model.Address(local("one")),
                model.Address(local("one" if same else "two")),
                model.Lend(local("left")),
                model.Lend(local("right")),
            ),
        ),
    ]
    if released:
        operations.append(model.Release(local(released)))
    index = len(operations)
    operations.append(model.Read(model.Deref(local("one", ("view",)))))
    for owner in ("left", "right"):
        if owner != released:
            operations.append(model.Release(local(owner)))
    entry = from_block(
        model,
        "main",
        operations,
        locals_=(
            slot("left", "owner"),
            slot("right", "owner"),
            slot("one", "box"),
            slot("two", "box"),
        ),
    )
    funcs = (entry, stamp, wrap) if wrapped else (entry, stamp)
    return model.run(model.Program(layouts, funcs)), index


def write_source(same, reverse, wrapped, released):
    signature = "ref_box mut* first, ref_box mut* second, i32* a, i32* b"
    writes = ["    first->view = a;", "    second->view = b;"]
    lines = ["struct ref_box { i32* view; }", f"fn stamp({signature}) void {{"]
    lines.extend(reversed(writes) if reverse else writes)
    lines.append("}")
    if wrapped:
        lines.extend((f"fn wrap({signature}) void {{", "    stamp(first, second, a, b);", "}"))
    lines.extend(
        (
            "fn main() i32 {",
            "    i32 mut* own left = new(i32);",
            "    i32 mut* own right = new(i32);",
            "    *left = 11;",
            "    *right = 22;",
            "    ref_box mut one = {};",
            "    ref_box mut two = {};",
            f"    {'wrap' if wrapped else 'stamp'}(&one, &{'one' if same else 'two'}, left, right);",
        )
    )
    release_line = None
    if released:
        release_line = len(lines) + 1
        lines.append(f"    del({released});")
    read_line = len(lines) + 1
    lines.append("    i32 value = *one.view;")
    lines.extend(f"    del({owner});" for owner in ("left", "right") if owner != released)
    lines.extend(("    return value;", "}", ""))
    return "\n".join(lines), read_line, release_line


def validate_write_result(model, result, read, value):
    if value is None:
        assert result.status is model.Status.VIOLATION, result
        assert result.failure is not None, result
        assert result.failure.category is model.Category.DANGLING, result
        assert result.failure.site == model.Site("main", "entry", read), result
    else:
        assert result.status is model.Status.NORMAL, result
        assert result.failure is None, result
        assert len(result.observations) == 1, result
        assert result.observations[0].site == model.Site("main", "entry", read), result
        assert dict(result.observations[0].leaves) == {(): value}, result


def read_concrete(m, same, read_first, wrapped, release):
    local, leaf, slot = m.Local, m.Leaf, m.Slot
    layouts = (
        m.Layout("int", (leaf((), m.Kind.SCALAR),)),
        m.Layout("owner", (leaf((), m.Kind.OWNER, "int", True),)),
        m.Layout("view", (leaf((), m.Kind.BORROW, "int"),)),
        m.Layout("box", (leaf(("view",), m.Kind.BORROW, "int"),)),
        m.Layout("box_ref", (leaf((), m.Kind.BORROW, "box", True),)),
    )
    params = (slot("first", "box_ref"), slot("second", "box_ref"), slot("fresh", "view"))
    first = m.Deref(local("first"), ("view",))
    second = m.Deref(local("second"), ("view",))
    replace = m.Store(first, m.Copy(local("fresh")))
    if read_first:
        operations = (
            m.Store(local("saved"), m.Copy(second)),
            replace,
            m.Store(first, m.Copy(local("saved"))),
        )
    else:
        operations = (replace, m.Store(first, m.Copy(second)))
    copy = from_block(m, "update", operations, parameters=params, locals_=(slot("saved", "view"),))
    wrap = from_block(
        m,
        "wrap",
        (m.Call("update", tuple(m.Copy(local(p.name)) for p in params)),),
        parameters=params,
    )
    left, right = local("left"), local("right")
    first_slot, second_slot = local("one", ("view",)), local("two", ("view",))
    ops = [
        m.Allocate(left),
        m.Allocate(right),
        m.Store(m.Deref(left), m.Literal(11)),
        m.Store(m.Deref(right), m.Literal(22)),
        m.Store(first_slot, m.Lend(right)),
        m.Store(second_slot, m.Lend(right)),
    ]
    if release == "before_right":
        ops.append(m.Release(right))
    ops.append(
        m.Call(
            "wrap" if wrapped else "update",
            (
                m.Address(local("one")),
                m.Address(local("one" if same else "two")),
                m.Lend(left),
            ),
        )
    )
    if release.startswith("after_"):
        ops.append(m.Release(local(release.removeprefix("after_"))))
    read_at = len(ops)
    ops.append(m.Read(m.Deref(first_slot)))
    ops.extend(
        m.Release(local(owner)) for owner in ("left", "right") if owner != release.split("_")[1]
    )
    entry = from_block(
        m,
        "main",
        ops,
        locals_=(
            slot("left", "owner"),
            slot("right", "owner"),
            slot("one", "box"),
            slot("two", "box"),
        ),
    )
    result = m.run(m.Program(layouts, (entry, copy, wrap) if wrapped else (entry, copy)))
    origin = "left" if same and not read_first else "right"
    if origin == release.split("_")[1]:
        assert result.status is m.Status.VIOLATION, result
        assert result.failure.category is m.Category.DANGLING, result
        expected_site = m.Site("main", "entry", read_at)
        if release == "before_right":
            expected_site = m.Site("update", "entry", 0 if read_first else 1)
        assert result.failure.site == expected_site, result
        return None
    assert result.status is m.Status.NORMAL, result
    value = dict(result.observations[0].leaves)[()]
    assert value == (11 if origin == "left" else 22), result
    return value


def read_source(same, read_first, wrapped, release):
    signature = "ref_box mut* first, ref_box mut* second, i32* fresh"
    lines = ["struct ref_box { i32* view; }", f"fn update({signature}) void {{"]
    if read_first:
        lines.append("    i32* saved = second->view;")
    lines.extend(
        (
            "    first->view = fresh;",
            "    first->view = saved;" if read_first else "    first->view = second->view;",
            "}",
        )
    )
    if wrapped:
        lines.extend((f"fn wrap({signature}) void {{", "    update(first, second, fresh);", "}"))
    lines.extend(
        (
            "fn main() i32 {",
            "    i32 mut* own left = new(i32);",
            "    i32 mut* own right = new(i32);",
            "    *left = 11;",
            "    *right = 22;",
            "    ref_box mut one = {.view = right};",
            "    ref_box mut two = {.view = right};",
        )
    )
    owner = release.split("_")[1]
    if release == "before_right":
        lines.append("    del(right);")
    which = "one" if same else "two"
    lines.append(f"    {'wrap' if wrapped else 'update'}(&one, &{which}, left);")
    if release.startswith("after_"):
        lines.append(f"    del({owner});")
    lines.extend(
        (
            "    i32 value = *one.view;",
            f"    del({'right' if owner == 'left' else 'left'});",
            "    return value;",
            "}",
            "",
        )
    )
    return "\n".join(lines)


CASES = (
    ("repeat", "selected", "selected", "old", True, 11),
    ("sibling_read", "other", "selected", "old", True, None),
    ("sibling_survives", None, "other", "fresh", False, 22),
    ("sibling_stale", None, "other", "old", False, None),
    ("updated_survives", None, "selected", "old", False, 11),
    ("updated_stale", None, "selected", "fresh", False, None),
)


def sibling_concrete(m, copied, observed, released, before, expected):
    local, leaf, slot = m.Local, m.Leaf, m.Slot
    layouts = (
        m.Layout("int", (leaf((), m.Kind.SCALAR),)),
        m.Layout("owner", (leaf((), m.Kind.OWNER, "int", True),)),
        m.Layout("view", (leaf((), m.Kind.BORROW, "int"),)),
        m.Layout(
            "pair",
            (leaf(("other",), m.Kind.BORROW, "int"), leaf(("selected",), m.Kind.BORROW, "int")),
        ),
        m.Layout("pair_ref", (leaf((), m.Kind.BORROW, "pair", True),)),
    )
    selected = m.Deref(local("first"), ("selected",))
    updates = [m.Store(selected, m.Copy(local("incoming")))]
    if copied:
        updates.append(m.Store(selected, m.Copy(m.Deref(local("second"), (copied,)))))
    params = (slot("first", "pair_ref"), slot("second", "pair_ref"), slot("incoming", "view"))
    update = from_block(m, "update", updates, parameters=params)
    old, fresh = local("old"), local("fresh")
    ops = [
        m.Allocate(fresh),
        m.Allocate(old),
        m.Store(m.Deref(fresh), m.Literal(11)),
        m.Store(m.Deref(old), m.Literal(22)),
        m.Store(local("item", ("other",)), m.Lend(old)),
        m.Store(local("item", ("selected",)), m.Lend(old)),
    ]
    release_index = len(ops) + (0 if before else 1)
    release = m.Release(local(released))
    if before:
        ops.append(release)
    addr = m.Address(local("item"))
    ops.append(m.Call("update", (addr, addr, m.Lend(fresh))))
    if not before:
        ops.append(release)
    read_index = len(ops)
    ops.extend(
        (
            m.Read(m.Deref(local("item", (observed,)))),
            m.Release(old if released == "fresh" else fresh),
        )
    )
    entry = from_block(
        m, "main", ops, locals_=(slot("old", "owner"), slot("fresh", "owner"), slot("item", "pair"))
    )
    result = m.run(m.Program(layouts, (entry, update)))
    if expected is not None:
        assert result.status is m.Status.NORMAL, result
        assert dict(result.observations[0].leaves) == {(): expected}, result
        return None
    assert result.status is m.Status.VIOLATION, result
    assert result.failure.category is m.Category.DANGLING, result
    assert result.failure.site == (
        m.Site("update", "entry", 1) if before else m.Site("main", "entry", read_index)
    ), result
    return {"function": result.failure.site.function, "release_operation": release_index}


def sibling_source(copied, observed, released, before):
    lines = [
        "struct ref_pair { i32* other; i32* selected; }",
        "fn update(ref_pair mut* first, ref_pair mut* second, i32* incoming) void {",
        "    first->selected = incoming;",
    ]
    if copied:
        lines.append(f"    first->selected = second->{copied};")
    lines.extend(
        (
            "}",
            "fn main() i32 {",
            "    i32 mut* own old = new(i32);",
            "    i32 mut* own fresh = new(i32);",
            "    *fresh = 11;",
            "    *old = 22;",
            "    ref_pair mut item = {.other = old, .selected = old};",
        )
    )
    release = f"    del({released});"
    if before:
        lines.append(release)
    lines.append("    update(&item, &item, fresh);")
    if not before:
        lines.append(release)
    read = len(lines) + 1
    lines.append(f"    i32 value = *item.{observed};")
    lines.extend(
        (f"    del({'old' if released == 'fresh' else 'fresh'});", "    return value;", "}", "")
    )
    return "\n".join(lines), 4 if before else read, lines.index(release) + 1


MODEL_SHA256 = "891b2197c268945caa03f02977963253d5197d2d02741c7930db38006d3a7f4e"


def write_test(output, suite, rows):
    digest = hashlib.sha256((output / "proof_field_cases.json").read_bytes()).hexdigest()
    code = [
        "//! run",
        "//! flags: -I ../../src -I support",
        "//! stdout:",
        f"//| matched {len(rows)} concrete field {suite} cases",
        "/// Checks source and expected results from the reviewed concrete interpreter.",
        "/// The interpreter revision is 2f5a2c561ea43e8f2a0d38ecbf428cca58e1959e.",
        f"/// Expected rows have SHA-256 {digest}.",
        "/// Run `python3 test/fort/support/proof_fields.py <model-dir> <output-dir>` to regenerate.",
        "/// Rejected programs only lower and undergo proof.",
        "import fort.proof.model;",
        "import proof_env;",
        "",
    ]
    for index, row in enumerate(rows):
        lines = row["lines"]
        code.extend((f"fn check_{index}() void {{", f"    string[{len(lines)}] lines = {{"))
        code.extend("        " + json.dumps(line) + "," for line in lines)
        names = row["names"]
        code.extend(
            (
                "    };",
                f"    string[{len(names)}] names = {{"
                + ", ".join(json.dumps(name) for name in names)
                + "};",
                "    proof_env.env mut* own context = proof_env.make(lines[..], names[..]);",
                "    defer proof_env.drop_made(move(context));",
                "    model.result verdict = proof_env.prove(context);",
            )
        )
        if row["value"] is not None:
            code.extend(
                (
                    "    assert(verdict.outcome == model.outcome.proved);",
                    f"    assert(verdict.source.line == {row['allocation']});",
                )
            )
        else:
            code.extend(
                (
                    "    assert(verdict.outcome == model.outcome.violation);",
                    "    assert(verdict.reason == model.reason.released_source);",
                    f"    assert(verdict.at.line == {row['read']});",
                    f"    assert(verdict.related.line == {row['release']});",
                )
            )
        code.extend(("}", ""))
    code.append("fn main() i32 {")
    code.extend(f"    check_{index}();" for index in range(len(rows)))
    code.extend(
        (
            f'    println("matched {len(rows)} concrete field {suite} cases");',
            "    return 0;",
            "}",
            "",
        )
    )
    (output / f"proof_field_{suite}_test.ft").write_text("\n".join(code))


def row(code, value, names, origin, read, release):
    lines = code.splitlines()
    return {
        "lines": lines,
        "names": names,
        "value": value,
        "read": read,
        "release": release if value is None else None,
        "allocation": next(i + 1 for i, line in enumerate(lines) if f"{origin} = new(i32)" in line),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model_dir", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    assert (
        hashlib.sha256((args.model_dir / "ownership_model.py").read_bytes()).hexdigest()
        == MODEL_SHA256
    )
    sys.path.insert(0, str(args.model_dir))
    import ownership_model as model

    args.output.mkdir(parents=True, exist_ok=True)
    suites = {}
    rows = []
    for same, reverse, wrapped, released in itertools.product(
        (False, True), (False, True), (False, True), (None, "left", "right")
    ):
        result, concrete_read = write_concrete(model, same, reverse, wrapped, released)
        code, read, release = write_source(same, reverse, wrapped, released)
        origin = "right" if same and not reverse else "left"
        value = None if released == origin else (11 if origin == "left" else 22)
        validate_write_result(model, result, concrete_read, value)
        names = ["main", "wrap", "stamp"] if wrapped else ["main", "stamp"]
        rows.append(row(code, value, names, origin, read, release))
    suites["writes"] = rows
    rows = []
    for same, read_first, wrapped, released in itertools.product(
        (False, True), (False, True), (False, True), ("after_left", "after_right", "before_right")
    ):
        value = read_concrete(model, same, read_first, wrapped, released)
        code = read_source(same, read_first, wrapped, released)
        lines = code.splitlines()
        origin = "left" if same and not read_first else "right"
        read = next(i + 1 for i, line in enumerate(lines) if "i32 value =" in line)
        if value is None and released == "before_right":
            read = 3 if read_first else 4
        release = lines.index(f"    del({released.split('_')[1]});") + 1
        names = ["main", "wrap", "update"] if wrapped else ["main", "update"]
        rows.append(row(code, value, names, origin, read, release))
    suites["reads"] = rows
    rows = []
    for name, copied, observed, released, before, value in CASES:
        sibling_concrete(model, copied, observed, released, before, value)
        code, read, release = sibling_source(copied, observed, released, before)
        origin = "fresh" if value == 11 else "old"
        rows.append(row(code, value, ["main", "update"], origin, read, release))
    suites["siblings"] = rows
    (args.output / "proof_field_cases.json").write_text(json.dumps(suites, indent=2) + "\n")
    expected = {"writes": (24, 16), "reads": (24, 10), "siblings": (6, 3)}
    for suite, rows in suites.items():
        assert (len(rows), sum(row["value"] is not None for row in rows)) == expected[suite]
        write_test(args.output, suite, rows)
        accepted = sum(row["value"] is not None for row in rows)
        print(f"{suite}: {len(rows)} cases; {accepted} accept; {len(rows) - accepted} reject")


if __name__ == "__main__":
    main()
