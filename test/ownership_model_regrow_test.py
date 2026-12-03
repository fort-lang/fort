#!/usr/bin/env python3
"""Test typed regrow transfers independently of compiler state (D12.2 and D17.22)."""

import unittest

from ownership_model_test import ModelTest, atoms, function, m


INT = m.Layout("int", (m.Leaf((), m.Kind.SCALAR),), width=4)
CELL = m.Layout("cell", (m.Leaf(("child",), m.Kind.OWNER, "int", True),), width=8)
RECORD = m.Layout(
    "record",
    (
        m.Leaf(("tag",), m.Kind.SCALAR),
        m.Leaf(("rows", 1, "child"), m.Kind.OWNER, "int", True),
        m.Leaf(("saved",), m.Kind.BORROW, "int"),
    ),
    width=24,
)


def array(element, length):
    return m.Layout(
        f"{element.name}_{length}",
        tuple(
            m.Leaf((index,) + leaf.path, leaf.kind, leaf.target, leaf.mutable)
            for index in range(length)
            for leaf in element.leaves
        ),
        element=element.name,
        length=length,
    )


ARRAYS = tuple(array(element, length) for element in (INT, CELL, RECORD) for length in (0, 1, 2, 4))
LAYOUTS = (
    INT,
    CELL,
    RECORD,
    *ARRAYS,
    *(m.Layout(a.name + "_owner", (m.Leaf((), m.Kind.OWNER, a.name, True),)) for a in ARRAYS),
    m.Layout("int_owner", (m.Leaf((), m.Kind.OWNER, "int", True),)),
    m.Layout("int_borrow", (m.Leaf((), m.Kind.BORROW, "int"),)),
    m.Layout("int_span", (m.Leaf((), m.Kind.SPAN, "int"),)),
)


def program(operations=(), *, slots=(), functions=(), layouts=()):
    return m.Program(
        LAYOUTS + tuple(layouts), (function("main", operations, slots=slots),) + functions
    )


def grow(element="int", length=2, count=4):
    return function(
        "grow",
        parameters=(m.Slot("source", f"{element}_{length}_owner"), m.Slot("count", "int")),
        result=f"{element}_{count}_owner",
        end=m.Return(m.Regrow(m.Move(m.Local("source")), m.Copy(m.Local("count")))),
    )


def heap(identity, path=()):
    return m.Target(m.Region.HEAP, identity, path=path)


def frame(name, identity=1):
    return m.Target(m.Region.FRAME, identity, name)


class RegrowTest(ModelTest):
    def test_history_keeps_scoped_owner_instance(self):
        owner = m.Local("owner")
        use = (m.Live("owner"), m.Allocate(owner), m.Release(owner), m.Dead("owner"))
        result = self.normal(program(use + use, slots=(m.Slot("owner", "int_owner", scoped=True),)))
        installed = [event.destination for event in result.history if event.action == "transfer"]
        released = [event.source for event in result.history if event.action == "release"]
        self.assertEqual(installed, released)
        self.assertEqual([location.instance for location in installed], [1, 2])

    def history_owners(self, result):
        """Replay each history edge. One allocation has one current owner location."""
        owners = {}
        seen = set()
        for event in result.history:
            if event.action == "allocate":
                self.assertNotIn(event.allocation, seen)
                seen.add(event.allocation)
                owners[event.allocation] = None
            elif event.action == "transfer":
                self.assertIn(event.allocation, owners)
                self.assertEqual(owners[event.allocation], event.source, event)
                owners[event.allocation] = event.destination
            else:
                self.assertEqual(event.action, "release")
                self.assertIn(event.allocation, owners)
                self.assertEqual(owners.pop(event.allocation), event.source, event)
                for _, atom in event.contents:
                    if isinstance(atom, m.OwnerValue):
                        self.assertIsNone(atom.target, event)
        self.assertEqual(set(owners), {a.identity for a in result.allocations if a.live})
        if result.status is m.Status.NORMAL:
            self.assertEqual(owners, {})
        return owners

    def test_scalar_live_probe(self):
        result = self.normal(
            program(
                (
                    m.Allocate(m.Local("source")),
                    m.Store(m.Index(m.Local("source"), 0), m.Literal(11)),
                    m.Store(m.Index(m.Local("source"), 1), m.Literal(12)),
                    m.Call("grow", (m.Move(m.Local("source")), m.Literal(4)), m.Local("output")),
                    *(m.Read(m.Index(m.Local("output"), i)) for i in range(4)),
                    m.Store(m.Local("length"), m.Length(m.Local("source"))),
                    m.Read(m.Local("length")),
                    m.Release(m.Local("output")),
                ),
                slots=(
                    m.Slot("source", "int_2_owner"),
                    m.Slot("output", "int_4_owner"),
                    m.Slot("length", "int"),
                ),
                functions=(grow(),),
            )
        )
        self.assertEqual(atoms(result), [{(): n} for n in (11, 12, 0, 0, 0)])
        self.assertEqual(sum(row[()] for row in atoms(result)[:3]), 23)
        old = next(e for e in result.history if e.action == "release" and e.allocation == 1)
        self.assertEqual(old.site, m.Site("grow", "entry", 0))
        self.assertEqual(dict(old.contents), {(0,): 11, (1,): 12})
        self.assertEqual([a.layout for a in result.allocations], ["int_2", "int_4"])
        self.history_owners(result)

    def test_stale_equal_probe(self):
        result = self.failure(
            program(
                (
                    m.Allocate(m.Local("source")),
                    m.Store(m.Index(m.Local("source"), 0), m.Literal(11)),
                    m.Store(m.Local("view"), m.Span(m.Local("source"))),
                    m.Call("grow", (m.Move(m.Local("source")), m.Literal(2)), m.Local("output")),
                    m.Read(m.Index(m.Local("view"), 0)),
                    m.Release(m.Local("output")),
                ),
                slots=(
                    m.Slot("source", "int_2_owner"),
                    m.Slot("output", "int_2_owner"),
                    m.Slot("view", "int_span"),
                ),
                functions=(grow(count=2),),
            ),
            m.Category.DANGLING,
        )
        self.assertEqual(result.failure.site, m.Site("main", "entry", 4))
        self.assertIn("identity=1", result.failure.detail)
        self.assertIn("release at Site(function='grow'", result.failure.detail)
        self.assertEqual([a.live for a in result.allocations], [False, True])
        self.assertEqual(self.history_owners(result), {2: frame("output")})

    def test_child_kept_probe(self):
        result = self.normal(
            program(
                (
                    m.Allocate(m.Local("source")),
                    m.Release(m.Index(m.Local("source"), 0, ("child",))),
                    m.Allocate(m.Index(m.Local("source"), 0, ("child",))),
                    m.Store(m.Deref(m.Index(m.Local("source"), 0, ("child",))), m.Literal(29)),
                    m.Store(
                        m.Local("child_view"), m.Lend(m.Index(m.Local("source"), 0, ("child",)))
                    ),
                    m.Call("grow", (m.Move(m.Local("source")), m.Literal(2)), m.Local("output")),
                    m.Read(m.Deref(m.Local("child_view"))),
                    m.Read(m.Index(m.Local("output"), 0, ("child",))),
                    m.Read(m.Index(m.Local("output"), 1, ("child",))),
                    m.Release(m.Index(m.Local("output"), 0, ("child",))),
                    m.Release(m.Index(m.Local("output"), 1, ("child",))),
                    m.Release(m.Local("output")),
                ),
                slots=(
                    m.Slot("source", "cell_1_owner"),
                    m.Slot("output", "cell_2_owner"),
                    m.Slot("child_view", "int_borrow"),
                ),
                functions=(grow("cell", 1, 2),),
            )
        )
        self.assertEqual(
            atoms(result), [{(): 29}, {(): m.OwnerValue(heap(2))}, {(): m.OwnerValue()}]
        )
        transfers = [e for e in result.history if e.action == "transfer" and e.allocation == 2]
        self.assertEqual(
            [(e.source, e.destination) for e in transfers],
            [
                (None, heap(1, (0, "child"))),
                (heap(1, (0, "child")), None),
                (None, heap(3, (0, "child"))),
            ],
        )
        release_index = next(
            i for i, e in enumerate(result.history) if e.action == "release" and e.allocation == 1
        )
        self.assertLess(result.history.index(transfers[-1]), release_index)
        self.assertEqual(
            dict(result.history[release_index].contents), {(0, "child"): m.OwnerValue()}
        )
        self.assertEqual([a.layout for a in result.allocations], ["cell_1", "int", "cell_2"])
        self.history_owners(result)

    def empty_probe(self, allocated, count=1):
        result = self.normal(
            program(
                (
                    *((m.Allocate(m.Local("source")),) if allocated else ()),
                    m.Store(
                        m.Local("output"), m.Regrow(m.Move(m.Local("source")), m.Literal(count))
                    ),
                    *((m.Read(m.Index(m.Local("output"), 0)),) if count else ()),
                    m.Release(m.Local("output")),
                ),
                slots=(m.Slot("source", "int_0_owner"), m.Slot("output", f"int_{count}_owner")),
            )
        )
        self.assertEqual(atoms(result), [{(): 0}] if count else [])
        self.assertEqual(len(result.allocations), 2 if allocated else 1)
        self.history_owners(result)
        return result

    def test_empty_allocated_probe(self):
        result = self.empty_probe(True)
        self.assertEqual(
            [(e.allocation, e.site.operation) for e in result.history if e.action == "release"],
            [(1, 1), (2, 3)],
        )

    def test_empty_null_probe(self):
        result = self.empty_probe(False)
        self.assertEqual(
            [(e.allocation, e.site.operation) for e in result.history if e.action == "release"],
            [(1, 2)],
        )

    def test_zero_count_creates_a_fresh_owned_empty_allocation(self):
        for allocated in (False, True):
            with self.subTest(allocated=allocated):
                self.empty_probe(allocated, count=0)

    def test_null_source_ignores_the_registered_source_length(self):
        result = self.normal(
            program(
                (
                    m.Store(m.Local("output"), m.Regrow(m.Move(m.Local("source")), m.Literal(1))),
                    m.Read(m.Index(m.Local("output"), 0)),
                    m.Release(m.Local("output")),
                ),
                slots=(m.Slot("source", "int_4_owner"), m.Slot("output", "int_1_owner")),
            )
        )
        self.assertEqual(atoms(result), [{(): 0}])
        self.history_owners(result)

    def count_failure(self, count, category):
        result = self.failure(
            program(
                (
                    m.Allocate(m.Local("source")),
                    m.Store(m.Local("output"), m.Regrow(m.Move(m.Local("source")), count)),
                    m.Read(m.Local("output")),
                ),
                slots=(m.Slot("source", "int_2_owner"), m.Slot("output", "int_4_owner")),
            ),
            category,
            m.Status.ABORT,
        )
        self.assertEqual(result.failure.site, m.Site("main", "entry", 1))
        self.assertEqual(result.allocations, (m.Allocation(1, "int_2", True),))
        self.assertEqual(result.history[-1].source, frame("source"))
        self.assertEqual(result.history[-1].destination, None)
        self.assertEqual(atoms(result), [])
        self.assertEqual(self.history_owners(result), {1: None})
        return result

    def test_count_below_old_length_aborts_without_result_owner(self):
        result = self.count_failure(m.Literal(1), m.Category.REGROW_COUNT)
        self.assertEqual(result.failure.detail, "regrow 1 2")

    def test_count_reads_the_moved_source_header(self):
        result = self.count_failure(m.Length(m.Local("source")), m.Category.REGROW_COUNT)
        self.assertEqual(result.failure.detail, "regrow 0 2")

    def test_negative_count_fails_before_the_old_length_test(self):
        result = self.count_failure(m.Literal(-1), m.Category.ALLOC_COUNT)
        self.assertEqual(result.failure.detail, "alloc_count -1")

    def test_size_overflow_aborts_without_result_owner(self):
        result = self.count_failure(m.Literal(1 << 62), m.Category.ALLOC_SIZE)
        self.assertEqual(result.failure.detail, "allocation size overflow")

    def test_saved_count_survives_the_source_move(self):
        result = self.normal(
            program(
                (
                    m.Allocate(m.Local("source")),
                    m.Store(m.Local("count"), m.Length(m.Local("source"))),
                    m.Store(
                        m.Local("output"),
                        m.Regrow(m.Move(m.Local("source")), m.Copy(m.Local("count"))),
                    ),
                    m.Release(m.Local("output")),
                ),
                slots=(
                    m.Slot("source", "int_2_owner"),
                    m.Slot("output", "int_2_owner"),
                    m.Slot("count", "int"),
                ),
            )
        )
        self.assertEqual(len(result.allocations), 2)
        self.history_owners(result)

    def test_nested_owner_and_borrow_keep_their_child_origin(self):
        result = self.normal(
            program(
                (
                    m.Allocate(m.Local("source")),
                    m.Store(m.Index(m.Local("source"), 0, ("tag",)), m.Literal(17)),
                    m.Allocate(m.Index(m.Local("source"), 0, ("rows", 1, "child"))),
                    m.Store(
                        m.Deref(m.Index(m.Local("source"), 0, ("rows", 1, "child"))), m.Literal(41)
                    ),
                    m.Store(
                        m.Index(m.Local("source"), 0, ("saved",)),
                        m.Lend(m.Index(m.Local("source"), 0, ("rows", 1, "child"))),
                    ),
                    m.Store(m.Local("output"), m.Regrow(m.Move(m.Local("source")), m.Literal(2))),
                    m.Read(m.Deref(m.Index(m.Local("output"), 0, ("saved",)))),
                    m.Read(m.Index(m.Local("output"), 1)),
                    m.Release(m.Index(m.Local("output"), 0, ("rows", 1, "child"))),
                    m.Release(m.Local("output")),
                ),
                slots=(m.Slot("source", "record_1_owner"), m.Slot("output", "record_2_owner")),
            )
        )
        self.assertEqual(
            atoms(result),
            [
                {(): 41},
                {("tag",): 0, ("rows", 1, "child"): m.OwnerValue(), ("saved",): m.BorrowValue()},
            ],
        )
        old = next(e for e in result.history if e.action == "release" and e.allocation == 1)
        self.assertEqual(
            dict(old.contents),
            {
                (0, "tag"): 17,
                (0, "rows", 1, "child"): m.OwnerValue(),
                (0, "saved"): m.BorrowValue(heap(2)),
            },
        )
        self.history_owners(result)

    def test_borrowed_back_link_keeps_the_retired_container_origin(self):
        record = m.Layout("back", (m.Leaf(("saved",), m.Kind.SPAN, "back"),))
        one, two = array(record, 1), array(record, 2)
        owners = tuple(
            m.Layout(a.name + "_owner", (m.Leaf((), m.Kind.OWNER, a.name, True),))
            for a in (one, two)
        )
        result = self.failure(
            program(
                (
                    m.Allocate(m.Local("source")),
                    m.Store(m.Index(m.Local("source"), 0, ("saved",)), m.Span(m.Local("source"))),
                    m.Store(m.Local("output"), m.Regrow(m.Move(m.Local("source")), m.Literal(2))),
                    m.Read(m.Index(m.Local("output"), 0, ("saved",))),
                ),
                slots=(m.Slot("source", "back_1_owner"), m.Slot("output", "back_2_owner")),
                layouts=(record, one, two) + owners,
            ),
            m.Category.DANGLING,
        )
        self.assertEqual(result.failure.site, m.Site("main", "entry", 3))
        self.assertIn("identity=1", result.failure.detail)
        self.history_owners(result)

    def test_held_result_destination_in_old_storage_is_dead(self):
        cell = m.Layout("link", (m.Leaf(("next",), m.Kind.OWNER, "link_2", True),))
        one, two = array(cell, 1), array(cell, 2)
        owner = m.Layout("link_1_owner", (m.Leaf((), m.Kind.OWNER, "link_1", True),))
        result = self.failure(
            program(
                (
                    m.Allocate(m.Local("source")),
                    m.Store(
                        m.Index(m.Local("source"), 0, ("next",)),
                        m.Regrow(m.Move(m.Local("source")), m.Literal(2)),
                    ),
                ),
                slots=(m.Slot("source", "link_1_owner"),),
                layouts=(cell, one, two, owner),
            ),
            m.Category.DANGLING,
        )
        self.assertEqual(result.failure.site, m.Site("main", "entry", 1))
        self.assertEqual(self.history_owners(result), {2: None})

    def test_invalid_types_cannot_give_a_normal_result(self):
        cases = (
            ("int_owner", "int_2_owner", m.Literal(2)),
            ("int_2_owner", "int_owner", m.Literal(2)),
            ("int_2_owner", "cell_2_owner", m.Literal(2)),
            ("int_2_owner", "int_4_owner", m.Literal(2)),
            ("int_2_owner", "int_2_owner", m.Literal(True)),
        )
        for source, output, count in cases:
            with self.subTest(source=source, output=output, count=count):
                self.failure(
                    program(
                        (
                            m.Allocate(m.Local("source")),
                            m.Store(m.Local("output"), m.Regrow(m.Move(m.Local("source")), count)),
                        ),
                        slots=(m.Slot("source", source), m.Slot("output", output)),
                    ),
                    m.Category.TYPE,
                    m.Status.INVALID,
                )

    def test_same_slot_equal_count_keeps_a_fresh_identity(self):
        result = self.normal(
            program(
                (
                    m.Allocate(m.Local("source")),
                    m.Store(m.Index(m.Local("source"), 0), m.Literal(37)),
                    m.Store(m.Local("source"), m.Regrow(m.Move(m.Local("source")), m.Literal(2))),
                    m.Read(m.Index(m.Local("source"), 0)),
                    m.Store(m.Local("view"), m.Span(m.Local("source"))),
                    m.Read(m.Local("view")),
                    m.Release(m.Local("source")),
                ),
                slots=(m.Slot("source", "int_2_owner"), m.Slot("view", "int_span")),
            )
        )
        self.assertEqual(atoms(result), [{(): 37}, {(): m.SpanValue(heap(2), 0, 8)}])
        self.history_owners(result)

    def test_zero_leaf_elements_still_retire_the_old_allocation(self):
        unit = m.Layout("unit", ())
        one, two = array(unit, 1), array(unit, 2)
        owners = tuple(
            m.Layout(a.name + "_owner", (m.Leaf((), m.Kind.OWNER, a.name, True),))
            for a in (one, two)
        )
        result = self.normal(
            program(
                (
                    m.Allocate(m.Local("source")),
                    m.Store(m.Local("output"), m.Regrow(m.Move(m.Local("source")), m.Literal(2))),
                    m.Read(m.Index(m.Local("output"), 1)),
                    m.Release(m.Local("output")),
                ),
                slots=(m.Slot("source", "unit_1_owner"), m.Slot("output", "unit_2_owner")),
                layouts=(unit, one, two) + owners,
            )
        )
        self.assertEqual(atoms(result), [{}])
        self.assertEqual(len(result.allocations), 2)
        self.history_owners(result)

    def test_result_child_must_be_released_before_its_container(self):
        result = self.failure(
            program(
                (
                    m.Allocate(m.Local("source")),
                    m.Allocate(m.Index(m.Local("source"), 0, ("child",))),
                    m.Store(m.Local("output"), m.Regrow(m.Move(m.Local("source")), m.Literal(2))),
                    m.Release(m.Local("output")),
                ),
                slots=(m.Slot("source", "cell_1_owner"), m.Slot("output", "cell_2_owner")),
            ),
            m.Category.LEAK,
        )
        self.assertEqual(result.failure.site, m.Site("main", "entry", 3))
        self.assertEqual(
            self.history_owners(result), {2: heap(3, (0, "child")), 3: frame("output")}
        )

    def test_copy_cannot_supply_the_regrow_source(self):
        self.failure(
            program(
                (m.Store(m.Local("output"), m.Regrow(m.Copy(m.Local("source")), m.Literal(2))),),
                slots=(m.Slot("source", "int_2_owner"), m.Slot("output", "int_2_owner")),
            ),
            m.Category.TYPE,
            m.Status.INVALID,
        )


if __name__ == "__main__":
    unittest.main()
