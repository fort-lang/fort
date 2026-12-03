#!/usr/bin/env python3
"""Test concrete span windows and the distinction between a header and its source."""

import unittest

from ownership_model_test import ModelTest, atoms, function, m


def array(name, length):
    return m.Layout(
        name,
        tuple(m.Leaf((index,), m.Kind.SCALAR) for index in range(length)),
        element="int",
        length=length,
    )


LAYOUTS = (
    m.Layout("int", (m.Leaf((), m.Kind.SCALAR),), width=4),
    array("empty", 0),
    array("one", 1),
    array("two", 2),
    array("four", 4),
    m.Layout("one_owner", (m.Leaf((), m.Kind.OWNER, "one", True),)),
    m.Layout("two_owner", (m.Leaf((), m.Kind.OWNER, "two", True),)),
    m.Layout("four_owner", (m.Leaf((), m.Kind.OWNER, "four", True),)),
    m.Layout("span", (m.Leaf((), m.Kind.SPAN, "int"),)),
    m.Layout("mut_span", (m.Leaf((), m.Kind.SPAN, "int", True),)),
    m.Layout("span_ref", (m.Leaf((), m.Kind.BORROW, "span", True),)),
    m.Layout("mut_span_ref", (m.Leaf((), m.Kind.BORROW, "mut_span", True),)),
    m.Layout("span_owner", (m.Leaf((), m.Kind.OWNER, "span", True),)),
    m.Layout("span_record", (m.Leaf(("saved",), m.Kind.SPAN, "int"),)),
    m.Layout("record_owner", (m.Leaf((), m.Kind.OWNER, "span_record", True),)),
)


def program(operations=(), *, slots=(), functions=(), globals=()):
    return m.Program(
        LAYOUTS, (function("main", operations, slots=slots),) + tuple(functions), tuple(globals)
    )


def after_call(*, replace=True, slice=False):
    """Represent the three span header examples with explicit call evaluation steps."""
    index = function(
        "index",
        ((m.Store(m.Deref(m.Local("out")), m.Copy(m.Local("fresh"))),) if replace else ()),
        parameters=(m.Slot("out", "span_ref"), m.Slot("fresh", "span")),
        result="int",
        end=m.Return(m.Literal(1 if replace else 0)),
    )
    operations = [
        m.Allocate(m.Local("left")),
        m.Allocate(m.Local("right")),
        m.Store(m.Deref(m.Local("left"), (0,)), m.Literal(11)),
        m.Store(m.Deref(m.Local("right"), (0,)), m.Literal(22)),
        m.Store(m.Deref(m.Local("right"), (1,)), m.Literal(23)),
        m.Store(m.Local("view"), m.Span(m.Local("left"))),
        m.Store(m.Local("fresh"), m.Span(m.Local("right"))),
        m.Release(m.Local("left")),
        m.Call("index", (m.Address(m.Local("view")), m.Copy(m.Local("fresh"))), m.Local("index")),
    ]
    if slice:
        operations.extend(
            (
                m.Store(m.Local("tail"), m.Span(m.Local("view"), m.Local("index"))),
                m.Store(m.Local("length"), m.Length(m.Local("tail"))),
                m.Read(m.Local("length")),
                m.Read(m.Local("tail")),
                m.Read(m.Index(m.Local("tail"), 0)),
            )
        )
    else:
        operations.append(m.Read(m.Index(m.Local("view"), m.Local("index"))))
    operations.append(m.Release(m.Local("right")))
    return program(
        operations,
        slots=(
            m.Slot("left", "one_owner"),
            m.Slot("right", "two_owner"),
            m.Slot("view", "span"),
            m.Slot("fresh", "span"),
            m.Slot("index", "int"),
            m.Slot("tail", "span"),
            m.Slot("length", "int"),
        ),
        functions=(index,),
    )


class SpanHeaderTest(ModelTest):
    def test_index_rebind_reads_23_after_the_call(self):
        result = self.normal(after_call())
        self.assertEqual(atoms(result), [{(): 23}])
        self.assertEqual(
            result.allocations, (m.Allocation(1, "one", False), m.Allocation(2, "two", False))
        )

    def test_index_stale_passes_bounds_then_fails_at_the_element_read(self):
        result = self.failure(after_call(replace=False), m.Category.DANGLING)
        self.assertEqual(result.failure.site, m.Site("main", "entry", 9))
        self.assertEqual(atoms(result), [])
        self.assertEqual(
            result.allocations, (m.Allocation(1, "one", False), m.Allocation(2, "two", True))
        )

    def test_slice_rebind_uses_the_new_length_and_reads_23(self):
        result = self.normal(after_call(slice=True))
        observed = atoms(result)
        self.assertEqual(observed[0], {(): 1})
        self.assertEqual(observed[1], {(): m.SpanValue(m.Target(m.Region.HEAP, 2), 4, 8)})
        self.assertEqual(observed[2], {(): 23})

    def test_length_reads_the_saved_header_after_release(self):
        result = self.normal(
            program(
                (
                    m.Allocate(m.Local("owner")),
                    m.Store(m.Local("view"), m.Span(m.Local("owner"))),
                    m.Release(m.Local("owner")),
                    m.Store(m.Local("length"), m.Length(m.Local("view"))),
                    m.Read(m.Local("length")),
                ),
                slots=(
                    m.Slot("owner", "two_owner"),
                    m.Slot("view", "span"),
                    m.Slot("length", "int"),
                ),
            )
        )
        self.assertEqual(atoms(result), [{(): 2}])

    def test_empty_slice_at_the_upper_bound_keeps_a_one_past_window(self):
        result = self.normal(
            program(
                (
                    m.Allocate(m.Local("owner")),
                    m.Store(m.Local("view"), m.Span(m.Local("owner"), 2)),
                    m.Read(m.Local("view")),
                    m.Store(m.Local("length"), m.Length(m.Local("view"))),
                    m.Read(m.Local("length")),
                    m.Release(m.Local("owner")),
                ),
                slots=(
                    m.Slot("owner", "two_owner"),
                    m.Slot("view", "span"),
                    m.Slot("length", "int"),
                ),
            )
        )
        self.assertEqual(
            atoms(result),
            [
                {(): m.SpanValue(m.Target(m.Region.HEAP, 1), 8, 8)},
                {(): 0},
            ],
        )

    def test_read_through_an_empty_window_fails_bounds(self):
        result = self.failure(
            program(
                (
                    m.Allocate(m.Local("owner")),
                    m.Store(m.Local("view"), m.Span(m.Local("owner"), 2)),
                    m.Read(m.Index(m.Local("view"), 0)),
                ),
                slots=(m.Slot("owner", "two_owner"), m.Slot("view", "span")),
            ),
            m.Category.BOUNDS,
        )
        self.assertEqual(result.failure.site, m.Site("main", "entry", 2))

    def test_read_past_a_nonempty_narrowed_window_fails_bounds(self):
        result = self.failure(
            program(
                (
                    m.Allocate(m.Local("owner")),
                    m.Store(m.Local("view"), m.Span(m.Local("owner"), 1, 2)),
                    m.Read(m.Index(m.Local("view"), 1)),
                ),
                slots=(m.Slot("owner", "four_owner"), m.Slot("view", "span")),
            ),
            m.Category.BOUNDS,
        )
        self.assertEqual(result.failure.site, m.Site("main", "entry", 2))

    def test_bounds_failure_does_not_establish_source_liveness(self):
        result = self.failure(
            program(
                (
                    m.Allocate(m.Local("owner")),
                    m.Store(m.Local("view"), m.Span(m.Local("owner"))),
                    m.Release(m.Local("owner")),
                    m.Read(m.Index(m.Local("view"), 2)),
                ),
                slots=(m.Slot("owner", "two_owner"), m.Slot("view", "span")),
            ),
            m.Category.BOUNDS,
        )
        self.assertEqual(result.failure.site, m.Site("main", "entry", 3))

    def test_length_needs_live_header_storage(self):
        result = self.failure(
            program(
                (
                    m.Allocate(m.Local("header")),
                    m.Store(m.Local("alias"), m.Lend(m.Local("header"))),
                    m.Release(m.Local("header")),
                    m.Store(m.Local("length"), m.Length(m.Deref(m.Local("alias")))),
                ),
                slots=(
                    m.Slot("header", "span_owner"),
                    m.Slot("alias", "span_ref"),
                    m.Slot("length", "int"),
                ),
            ),
            m.Category.DANGLING,
        )
        self.assertEqual(result.failure.site, m.Site("main", "entry", 3))

    def test_copy_still_requires_a_live_span_source(self):
        result = self.failure(
            program(
                (
                    m.Allocate(m.Local("owner")),
                    m.Store(m.Local("view"), m.Span(m.Local("owner"))),
                    m.Release(m.Local("owner")),
                    m.Store(m.Local("copy"), m.Copy(m.Local("view"))),
                ),
                slots=(
                    m.Slot("owner", "two_owner"),
                    m.Slot("view", "span"),
                    m.Slot("copy", "span"),
                ),
            ),
            m.Category.DANGLING,
        )
        self.assertEqual(result.failure.site, m.Site("main", "entry", 3))

    def test_store_replaces_a_stale_header_without_reading_it(self):
        result = self.normal(
            program(
                (
                    m.Allocate(m.Local("owner")),
                    m.Store(m.Local("view"), m.Span(m.Local("owner"))),
                    m.Release(m.Local("owner")),
                    m.Store(m.Local("view"), m.Zero()),
                    m.Read(m.Local("view")),
                ),
                slots=(m.Slot("owner", "two_owner"), m.Slot("view", "span")),
            )
        )
        self.assertEqual(atoms(result), [{(): m.SpanValue()}])

    def test_nested_slice_and_copy_keep_byte_offsets(self):
        result = self.normal(
            program(
                (
                    m.Allocate(m.Local("owner")),
                    m.Store(m.Deref(m.Local("owner"), (2,)), m.Literal(47)),
                    m.Store(m.Local("view"), m.Span(m.Local("owner"), 1, 4)),
                    m.Store(m.Local("tail"), m.Span(m.Local("view"), 1, 2)),
                    m.Store(m.Local("copy"), m.Copy(m.Local("tail"))),
                    m.Read(m.Local("copy")),
                    m.Read(m.Index(m.Local("copy"), 0)),
                    m.Release(m.Local("owner")),
                ),
                slots=(
                    m.Slot("owner", "four_owner"),
                    m.Slot("view", "span"),
                    m.Slot("tail", "span"),
                    m.Slot("copy", "span"),
                ),
            )
        )
        self.assertEqual(
            atoms(result),
            [
                {(): m.SpanValue(m.Target(m.Region.HEAP, 1), 8, 12)},
                {(): 47},
            ],
        )

    def test_slice_cannot_enlarge_a_window(self):
        for lower, upper in ((-1, 1), (0, 2), (1, 0)):
            with self.subTest(lower=lower, upper=upper):
                self.failure(
                    program(
                        (
                            m.Allocate(m.Local("owner")),
                            m.Store(m.Local("view"), m.Span(m.Local("owner"), 1, 2)),
                            m.Store(m.Local("tail"), m.Span(m.Local("view"), lower, upper)),
                        ),
                        slots=(
                            m.Slot("owner", "two_owner"),
                            m.Slot("view", "span"),
                            m.Slot("tail", "span"),
                        ),
                    ),
                    m.Category.BOUNDS,
                )

    def test_index_rejects_a_negative_index(self):
        self.failure(
            program(
                (
                    m.Store(m.Local("view"), m.Span(m.Global("array"))),
                    m.Read(m.Index(m.Local("view"), -1)),
                ),
                slots=(m.Slot("view", "span"),),
                globals=(m.Slot("array", "two"),),
            ),
            m.Category.BOUNDS,
        )

    def test_mutable_span_writes_the_original_typed_slot(self):
        result = self.normal(
            program(
                (
                    m.Store(m.Local("view"), m.Span(m.Global("array"), 1)),
                    m.Store(m.Index(m.Local("view"), 0), m.Literal(29)),
                    m.Read(m.Global("array", (1,))),
                ),
                slots=(m.Slot("view", "mut_span"),),
                globals=(m.Slot("array", "two"),),
            )
        )
        self.assertEqual(atoms(result), [{(): 29}])

    def test_immutable_span_rejects_a_store(self):
        self.failure(
            program(
                (
                    m.Store(m.Local("view"), m.Span(m.Global("array"))),
                    m.Store(m.Index(m.Local("view"), 0), m.Literal(29)),
                ),
                slots=(m.Slot("view", "span"),),
                globals=(m.Slot("array", "two"),),
            ),
            m.Category.READ_ONLY,
        )

    def test_slice_cannot_add_mutability(self):
        self.failure(
            program(
                (
                    m.Store(m.Local("view"), m.Span(m.Global("array"))),
                    m.Store(m.Local("mutable"), m.Span(m.Local("view"))),
                ),
                slots=(m.Slot("view", "span"), m.Slot("mutable", "mut_span")),
                globals=(m.Slot("array", "two"),),
            ),
            m.Category.TYPE,
            m.Status.INVALID,
        )

    def test_empty_fixed_array_has_an_empty_window(self):
        result = self.normal(
            program(
                (
                    m.Store(m.Local("view"), m.Span(m.Global("array"))),
                    m.Store(m.Local("length"), m.Length(m.Local("view"))),
                    m.Read(m.Local("length")),
                ),
                slots=(m.Slot("view", "span"), m.Slot("length", "int")),
                globals=(m.Slot("array", "empty"),),
            )
        )
        self.assertEqual(atoms(result), [{(): 0}])

    def test_returned_span_cannot_designate_the_ending_frame(self):
        make = function(
            "make",
            slots=(m.Slot("array", "two"), m.Slot("view", "span")),
            operations=(m.Store(m.Local("view"), m.Span(m.Local("array"))),),
            result="span",
            end=m.Return(m.Copy(m.Local("view"))),
        )
        result = self.failure(
            program(
                (m.Call("make", destination=m.Local("out")),),
                slots=(m.Slot("out", "span"),),
                functions=(make,),
            ),
            m.Category.ESCAPE,
        )
        self.assertEqual(result.failure.site, m.Site("make", "entry", 1))

    def test_retained_aggregate_checks_the_span_source_on_return(self):
        save = function(
            "save",
            (m.Store(m.Global("saved", ("saved",)), m.Span(m.Local("array"))),),
            slots=(m.Slot("array", "two"),),
        )
        result = self.failure(
            program(
                (m.Call("save"),), functions=(save,), globals=(m.Slot("saved", "span_record"),)
            ),
            m.Category.ESCAPE,
        )
        self.assertEqual(result.failure.site, m.Site("save", "entry", 1))

    def test_retained_owned_subtree_checks_the_span_source_on_return(self):
        save = function(
            "save",
            (
                m.Allocate(m.Global("saved")),
                m.Store(m.Deref(m.Global("saved"), ("saved",)), m.Span(m.Local("array"))),
            ),
            slots=(m.Slot("array", "two"),),
        )
        result = self.failure(
            program(
                (m.Call("save"),), functions=(save,), globals=(m.Slot("saved", "record_owner"),)
            ),
            m.Category.ESCAPE,
        )
        self.assertEqual(result.failure.site, m.Site("save", "entry", 2))

    def test_call_result_keeps_the_selected_span_destination(self):
        replace = function(
            "replace",
            (m.Store(m.Deref(m.Local("out")), m.Copy(m.Local("fresh"))),),
            parameters=(m.Slot("out", "mut_span_ref"), m.Slot("fresh", "mut_span")),
            result="int",
            end=m.Return(m.Literal(31)),
        )
        result = self.normal(
            program(
                (
                    m.Allocate(m.Local("left")),
                    m.Allocate(m.Local("right")),
                    m.Store(m.Local("view"), m.Span(m.Local("left"))),
                    m.Store(m.Local("fresh"), m.Span(m.Local("right"))),
                    m.Call(
                        "replace",
                        (m.Address(m.Local("view")), m.Copy(m.Local("fresh"))),
                        m.Index(m.Local("view"), 0),
                    ),
                    m.Read(m.Deref(m.Local("left"), (0,))),
                    m.Read(m.Deref(m.Local("right"), (0,))),
                    m.Release(m.Local("left")),
                    m.Release(m.Local("right")),
                ),
                slots=(
                    m.Slot("left", "one_owner"),
                    m.Slot("right", "two_owner"),
                    m.Slot("view", "mut_span"),
                    m.Slot("fresh", "mut_span"),
                ),
                functions=(replace,),
            )
        )
        self.assertEqual(atoms(result), [{(): 31}, {(): 0}])

    def test_call_result_rechecks_the_selected_span_source(self):
        release = function(
            "release",
            (m.Release(m.Local("owner")),),
            parameters=(m.Slot("owner", "two_owner"),),
            result="int",
            end=m.Return(m.Literal(31)),
        )
        result = self.failure(
            program(
                (
                    m.Allocate(m.Local("owner")),
                    m.Store(m.Local("destination"), m.Span(m.Local("owner"))),
                    m.Call(
                        "release", (m.Move(m.Local("owner")),), m.Index(m.Local("destination"), 0)
                    ),
                ),
                slots=(m.Slot("owner", "two_owner"), m.Slot("destination", "mut_span")),
                functions=(release,),
            ),
            m.Category.DANGLING,
        )
        self.assertEqual(result.failure.site, m.Site("main", "entry", 2))

    def test_fixed_array_index_keeps_local_emptying_rights(self):
        owners = m.Layout(
            "owners", (m.Leaf((0,), m.Kind.OWNER, "one", True),), element="one_owner", length=1
        )
        empty = function(
            "empty",
            (m.Release(m.Index(m.Local("items"), 0)),),
            parameters=(m.Slot("items", "owners", writable=False),),
        )
        main = function(
            "main",
            (
                m.Allocate(m.Local("items", (0,))),
                m.Call("empty", (m.Move(m.Local("items")),)),
            ),
            slots=(m.Slot("items", "owners"),),
        )

        result = self.normal(m.Program(LAYOUTS + (owners,), (main, empty)))
        self.assertEqual(result.allocations, (m.Allocation(1, "one", False),))

        owner_span = m.Layout("owner_span", (m.Leaf((), m.Kind.SPAN, "one_owner"),))
        indirect = function(
            "empty",
            (
                m.Store(m.Local("view"), m.Span(m.Local("items"))),
                m.Release(m.Index(m.Local("view"), 0)),
            ),
            parameters=(m.Slot("items", "owners"),),
            slots=(m.Slot("view", "owner_span"),),
        )
        rejected = self.failure(
            m.Program(LAYOUTS + (owners, owner_span), (main, indirect)), m.Category.READ_ONLY
        )
        self.assertEqual(rejected.failure.site, m.Site("empty", "entry", 1))

    def test_slice_argument_checks_bounds_and_source_before_call(self):
        sink = function("sink", parameters=(m.Slot("unused", "span"),))
        for upper, category in ((2, m.Category.DANGLING), (3, m.Category.BOUNDS)):
            with self.subTest(upper=upper):
                result = self.failure(
                    program(
                        (
                            m.Allocate(m.Local("owner")),
                            m.Store(m.Local("view"), m.Span(m.Local("owner"))),
                            m.Release(m.Local("owner")),
                            m.Call("sink", (m.Span(m.Local("view"), 0, upper),)),
                        ),
                        slots=(m.Slot("owner", "two_owner"), m.Slot("view", "span")),
                        functions=(sink,),
                    ),
                    category,
                )
                self.assertEqual(result.failure.site, m.Site("main", "entry", 3))

    def test_unchanged_stale_header_survives_an_unrelated_call(self):
        noop = function("noop")
        result = self.normal(
            program(
                (
                    m.Allocate(m.Local("owner")),
                    m.Store(m.Local("view"), m.Span(m.Local("owner"))),
                    m.Release(m.Local("owner")),
                    m.Call("noop"),
                    m.Store(m.Local("length"), m.Length(m.Local("view"))),
                    m.Read(m.Local("length")),
                ),
                slots=(
                    m.Slot("owner", "two_owner"),
                    m.Slot("view", "span"),
                    m.Slot("length", "int"),
                ),
                functions=(noop,),
            )
        )
        self.assertEqual(atoms(result), [{(): 2}])


class SpanValidationTest(ModelTest):
    def test_invalid_array_shape_cannot_produce_normal_outcome(self):
        bad = m.Layout("bad", (m.Leaf((0,), m.Kind.SCALAR),), element="int", length=2)
        self.failure(
            m.Program(LAYOUTS + (bad,), (function("main"),)), m.Category.PROGRAM, m.Status.INVALID
        )

    def test_width_must_be_a_positive_integer(self):
        for width in (0, -1, True):
            with self.subTest(width=width):
                bad = m.Layout("bad", (), width=width)
                self.failure(
                    m.Program(LAYOUTS + (bad,), (function("main"),)),
                    m.Category.PROGRAM,
                    m.Status.INVALID,
                )

    def test_unknown_array_element_layout_is_invalid(self):
        bad = m.Layout("bad", (), element="absent")
        self.failure(
            m.Program(LAYOUTS + (bad,), (function("main"),)), m.Category.PROGRAM, m.Status.INVALID
        )

    def test_span_dereference_is_a_type_error(self):
        self.failure(
            program((m.Read(m.Deref(m.Local("view"))),), slots=(m.Slot("view", "span"),)),
            m.Category.TYPE,
            m.Status.INVALID,
        )

    def test_boolean_bound_is_a_type_error(self):
        self.failure(
            program(
                (
                    m.Store(m.Local("index"), m.Literal(True)),
                    m.Store(m.Local("view"), m.Span(m.Global("array"))),
                    m.Read(m.Index(m.Local("view"), m.Local("index"))),
                ),
                slots=(m.Slot("index", "int"), m.Slot("view", "span")),
                globals=(m.Slot("array", "two"),),
            ),
            m.Category.TYPE,
            m.Status.INVALID,
        )


if __name__ == "__main__":
    unittest.main()
