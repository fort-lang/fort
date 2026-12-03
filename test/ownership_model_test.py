#!/usr/bin/env python3
"""Test concrete ownership with programs that do not use compiler state or inference."""

import importlib.util
from pathlib import Path
import sys
import unittest

MODEL = Path(__file__).resolve().parents[1] / "tools/ownership_model.py"
SPEC = importlib.util.spec_from_file_location("ownership_model", MODEL)
m = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = m
SPEC.loader.exec_module(m)


LAYOUTS = (
    m.Layout("int", (m.Leaf((), m.Kind.SCALAR),)),
    m.Layout("owner", (m.Leaf((), m.Kind.OWNER, "int", True),)),
    m.Layout("borrow", (m.Leaf((), m.Kind.BORROW, "int", True),)),
    m.Layout("view", (m.Leaf((), m.Kind.BORROW, "int"),)),
    m.Layout("owner_ref", (m.Leaf((), m.Kind.BORROW, "owner", True),)),
    m.Layout("owner_view", (m.Leaf((), m.Kind.BORROW, "owner"),)),
    m.Layout("borrow_ref", (m.Leaf((), m.Kind.BORROW, "borrow", True),)),
    m.Layout("pair", (m.Leaf(("left",), m.Kind.OWNER, "int", True),
                      m.Leaf(("right",), m.Kind.OWNER, "int", True),
                      m.Leaf(("tag",), m.Kind.SCALAR))),
    m.Layout("pair_owner", (m.Leaf((), m.Kind.OWNER, "pair", True),)),
    m.Layout("pair_ref", (m.Leaf((), m.Kind.BORROW, "pair", True),)),
    m.Layout("node", (m.Leaf(("next",), m.Kind.OWNER, "node", True),
                      m.Leaf(("value",), m.Kind.SCALAR))),
    m.Layout("node_owner", (m.Leaf((), m.Kind.OWNER, "node", True),)),
    m.Layout("node_ref", (m.Leaf((), m.Kind.BORROW, "node", True),)),
    m.Layout("array", (m.Leaf((0,), m.Kind.OWNER, "int", True),
                       m.Leaf((1,), m.Kind.OWNER, "int", True))),
    m.Layout("borrow_record", (m.Leaf(("saved",), m.Kind.BORROW, "int", True),)),
    m.Layout("record_owner", (m.Leaf((), m.Kind.OWNER, "borrow_record", True),)),
    m.Layout("borrow_node", (m.Leaf(("back",), m.Kind.BORROW, "borrow_node", True),)),
    m.Layout("borrow_node_owner", (m.Leaf((), m.Kind.OWNER, "borrow_node", True),)),
    m.Layout("outer", (m.Leaf(("child",), m.Kind.OWNER, "borrow_record", True),)),
    m.Layout("outer_owner", (m.Leaf((), m.Kind.OWNER, "outer", True),)),
    m.Layout("unit", ()),
    m.Layout("unit_owner", (m.Leaf((), m.Kind.OWNER, "unit", True),)),
)


def function(name, operations=(), *, slots=(), parameters=(), result=None, end=None):
    return m.Function(name, (m.Block("entry", tuple(operations), end or m.Return()),),
                      tuple(parameters), tuple(slots), result)


def program(operations=(), *, slots=(), functions=(), globals=(), end=None, blocks=None):
    main = function("main", operations, slots=slots, end=end)
    if blocks is not None:
        main = m.Function("main", tuple(blocks), locals=tuple(slots))
    return m.Program(LAYOUTS, (main,) + tuple(functions), tuple(globals))


def atoms(result):
    return [dict(observation.leaves) for observation in result.observations]


class ModelTest(unittest.TestCase):
    def normal(self, value):
        result = m.run(value)
        self.assertEqual(result.status, m.Status.NORMAL, result.failure)
        self.assertIsNone(result.failure)
        return result

    def failure(self, value, category, status=m.Status.VIOLATION):
        result = m.run(value)
        self.assertEqual(result.status, status, result.failure)
        self.assertEqual(result.failure.category, category)
        return result


class ConcreteOwnershipTest(ModelTest):
    def test_allocation_release_and_typed_scalar_read(self):
        result = self.normal(program((
            m.Allocate(m.Local("p")),
            m.Store(m.Deref(m.Local("p")), m.Literal(42)),
            m.Read(m.Deref(m.Local("p"))),
            m.Release(m.Local("p")),
            m.Read(m.Local("p")),
        ), slots=(m.Slot("p", "owner"),)))
        self.assertEqual(atoms(result), [{(): 42}, {(): m.OwnerValue()}])
        self.assertEqual(result.allocations, (m.Allocation(1, "int", False),))

    def test_move_preserves_identity_and_empties_source(self):
        result = self.normal(program((
            m.Allocate(m.Local("p")),
            m.Read(m.Local("p")),
            m.Store(m.Local("q"), m.Move(m.Local("p"))),
            m.Read(m.Local("p")),
            m.Read(m.Local("q")),
            m.Release(m.Local("q")),
        ), slots=(m.Slot("p", "owner"), m.Slot("q", "owner"))))
        observed = atoms(result)
        self.assertEqual(observed[0], observed[2])
        self.assertEqual(observed[1], {(): m.OwnerValue()})

    def test_self_move_holds_the_destination_before_emptying(self):
        self.normal(program((
            m.Allocate(m.Local("p")),
            m.Store(m.Local("p"), m.Move(m.Local("p"))),
            m.Release(m.Local("p")),
        ), slots=(m.Slot("p", "owner"),)))

    def test_borrow_survives_owner_move(self):
        result = self.normal(program((
            m.Allocate(m.Local("p")),
            m.Store(m.Local("b"), m.Lend(m.Local("p"))),
            m.Store(m.Local("q"), m.Move(m.Local("p"))),
            m.Store(m.Deref(m.Local("b")), m.Literal(7)),
            m.Read(m.Deref(m.Local("q"))),
            m.Release(m.Local("q")),
        ), slots=(m.Slot("p", "owner"), m.Slot("q", "owner"), m.Slot("b", "borrow"))))
        self.assertEqual(atoms(result), [{(): 7}])

    def test_release_invalidates_a_borrow_on_read(self):
        result = self.failure(program((
            m.Allocate(m.Local("p")),
            m.Store(m.Local("b"), m.Lend(m.Local("p"))),
            m.Release(m.Local("p")),
            m.Read(m.Local("b")),
            m.Allocate(m.Local("p")),
        ), slots=(m.Slot("p", "owner"), m.Slot("b", "borrow"))), m.Category.DANGLING)
        self.assertEqual(result.failure.site, m.Site("main", "entry", 3))
        self.assertEqual(result.allocations, (m.Allocation(1, "int", False),))

    def test_replacement_does_not_revive_an_old_borrow(self):
        result = self.failure(program((
            m.Allocate(m.Local("p")),
            m.Store(m.Local("b"), m.Lend(m.Local("p"))),
            m.Release(m.Local("p")),
            m.Allocate(m.Local("p")),
            m.Read(m.Local("p")),
            m.Read(m.Local("b")),
        ), slots=(m.Slot("p", "owner"), m.Slot("b", "borrow"))), m.Category.DANGLING)
        self.assertEqual(atoms(result)[0][()].target.identity, 2)
        self.assertEqual(result.allocations, (m.Allocation(1, "int", False),
                                              m.Allocation(2, "int", True)))

    def test_copy_preserves_a_scalar_and_a_borrow(self):
        result = self.normal(program((
            m.Store(m.Local("x"), m.Literal(9)),
            m.Store(m.Local("y"), m.Copy(m.Local("x"))),
            m.Store(m.Local("a"), m.Address(m.Local("x"))),
            m.Store(m.Local("b"), m.Copy(m.Local("a"))),
            m.Read(m.Local("x")), m.Read(m.Local("y")),
            m.Read(m.Local("a")), m.Read(m.Local("b")),
        ), slots=(m.Slot("x", "int"), m.Slot("y", "int"),
                  m.Slot("a", "borrow"), m.Slot("b", "borrow"))))
        observed = atoms(result)
        self.assertEqual(observed[:2], [{(): 9}, {(): 9}])
        self.assertEqual(observed[2], observed[3])

    def test_copy_rejects_an_owner_even_when_empty(self):
        for allocate in ((), (m.Allocate(m.Local("p")),)):
            with self.subTest(allocated=bool(allocate)):
                self.failure(program(allocate + (m.Store(m.Local("q"), m.Copy(m.Local("p"))),),
                                     slots=(m.Slot("p", "owner"), m.Slot("q", "owner"))),
                             m.Category.TYPE, m.Status.INVALID)

    def test_empty_move_and_repeated_empty_release_are_valid(self):
        result = self.normal(program((
            m.Store(m.Local("q"), m.Move(m.Local("p"))),
            m.Release(m.Local("p")), m.Release(m.Local("q")),
            m.Release(m.Local("q")), m.Read(m.Local("q")),
        ), slots=(m.Slot("p", "owner"), m.Slot("q", "owner"))))
        self.assertEqual(atoms(result), [{(): m.OwnerValue()}])
        self.assertEqual(result.allocations, ())

    def test_live_owner_overwrite_fails_at_the_store(self):
        result = self.failure(program((
            m.Allocate(m.Local("p")), m.Allocate(m.Local("q")),
            m.Store(m.Local("p"), m.Move(m.Local("q"))),
            m.Release(m.Local("p")),
        ), slots=(m.Slot("p", "owner"), m.Slot("q", "owner"))), m.Category.OVERWRITE)
        self.assertEqual(result.failure.site, m.Site("main", "entry", 2))

    def test_zero_store_cannot_discard_an_allocation(self):
        self.failure(program((m.Allocate(m.Local("p")),
                              m.Store(m.Local("p"), m.Zero())),
                             slots=(m.Slot("p", "owner"),)), m.Category.OVERWRITE)

    def test_allocate_cannot_overwrite_an_owner(self):
        self.failure(program((m.Allocate(m.Local("p")), m.Allocate(m.Local("p"))),
                             slots=(m.Slot("p", "owner"),)), m.Category.OVERWRITE)

    def test_null_can_be_read_but_cannot_be_dereferenced(self):
        result = self.failure(program((m.Read(m.Local("p")), m.Read(m.Deref(m.Local("p")))),
                                     slots=(m.Slot("p", "owner"),)), m.Category.NULL)
        self.assertEqual(atoms(result), [{(): m.OwnerValue()}])

    def test_a_borrow_cannot_release_an_allocation(self):
        self.failure(program((m.Release(m.Local("b")),), slots=(m.Slot("b", "borrow"),)),
                     m.Category.TYPE, m.Status.INVALID)

    def test_frame_exit_rejects_a_live_local_owner(self):
        result = self.failure(program((m.Allocate(m.Local("p")),),
                                     slots=(m.Slot("p", "owner"),)), m.Category.LEAK)
        self.assertEqual(result.failure.site, m.Site("main", "entry", 1))

    def test_global_owner_must_be_empty_on_normal_exit(self):
        self.failure(program((m.Allocate(m.Global("p")),), globals=(m.Slot("p", "owner"),)),
                     m.Category.LEAK)

    def test_global_owner_can_transfer_to_a_local(self):
        self.normal(program((m.Allocate(m.Global("p")),
                             m.Store(m.Local("q"), m.Move(m.Global("p"))),
                             m.Release(m.Local("q"))), slots=(m.Slot("q", "owner"),),
                            globals=(m.Slot("p", "owner"),)))

    def test_projected_owner_fields_move_independently(self):
        result = self.normal(program((
            m.Allocate(m.Local("pair", ("left",))),
            m.Allocate(m.Local("pair", ("right",))),
            m.Store(m.Local("pair", ("tag",)), m.Literal(11)),
            m.Store(m.Local("p"), m.Move(m.Local("pair", ("left",)))),
            m.Read(m.Local("pair")),
            m.Release(m.Local("p")), m.Release(m.Local("pair", ("right",))),
        ), slots=(m.Slot("pair", "pair"), m.Slot("p", "owner"))))
        self.assertEqual(atoms(result)[0][("left",)], m.OwnerValue())
        self.assertEqual(atoms(result)[0][("right",)].target.identity, 2)
        self.assertEqual(atoms(result)[0][("tag",)], 11)

    def test_aggregate_move_clears_owner_and_scalar_leaves(self):
        result = self.normal(program((
            m.Allocate(m.Local("a", ("left",))),
            m.Store(m.Local("a", ("tag",)), m.Literal(13)),
            m.Store(m.Local("b"), m.Move(m.Local("a"))),
            m.Read(m.Local("a")), m.Read(m.Local("b", ("tag",))),
            m.Release(m.Local("b", ("left",))),
        ), slots=(m.Slot("a", "pair"), m.Slot("b", "pair"))))
        self.assertEqual(atoms(result), [
            {("left",): m.OwnerValue(), ("right",): m.OwnerValue(), ("tag",): 0}, {(): 13}])

    def test_aggregate_store_checks_the_second_owner_leaf(self):
        self.failure(program((
            m.Allocate(m.Local("a", ("right",))),
            m.Store(m.Local("a"), m.Move(m.Local("b"))),
        ), slots=(m.Slot("a", "pair"), m.Slot("b", "pair"))), m.Category.OVERWRITE)

    def test_array_indices_name_distinct_owner_slots(self):
        self.normal(program((
            m.Allocate(m.Local("a", (0,))), m.Allocate(m.Local("a", (1,))),
            m.Release(m.Local("a", (1,))), m.Release(m.Local("a", (0,))),
        ), slots=(m.Slot("a", "array"),)))

    def test_release_rejects_a_live_nested_owner(self):
        self.failure(program((
            m.Allocate(m.Local("p")),
            m.Allocate(m.Deref(m.Local("p"), ("right",))),
            m.Release(m.Local("p")),
        ), slots=(m.Slot("p", "pair_owner"),)), m.Category.LEAK)

    def test_nested_owners_can_be_released_in_order(self):
        self.normal(program((
            m.Allocate(m.Local("p")), m.Allocate(m.Deref(m.Local("p"), ("left",))),
            m.Release(m.Deref(m.Local("p"), ("left",))), m.Release(m.Local("p")),
        ), slots=(m.Slot("p", "pair_owner"),)))

    def test_borrow_of_an_owner_slot_resolves_its_current_value(self):
        result = self.normal(program((
            m.Store(m.Local("alias"), m.Address(m.Local("p"))),
            m.Allocate(m.Deref(m.Local("alias"))),
            m.Store(m.Local("q"), m.Move(m.Local("p"))),
            m.Allocate(m.Local("p")),
            m.Read(m.Deref(m.Local("alias"))),
            m.Release(m.Deref(m.Local("alias"))), m.Release(m.Local("q")),
        ), slots=(m.Slot("p", "owner"), m.Slot("q", "owner"), m.Slot("alias", "owner_ref"))))
        self.assertEqual(atoms(result)[0][()].target.identity, 2)

    def test_read_only_borrow_cannot_write_the_referent(self):
        self.failure(program((
            m.Store(m.Local("b"), m.Address(m.Local("x"))),
            m.Store(m.Deref(m.Local("b")), m.Literal(1)),
        ), slots=(m.Slot("x", "int"), m.Slot("b", "view"))), m.Category.READ_ONLY)

    def test_read_only_owner_alias_cannot_move_or_release(self):
        for operation in (m.Store(m.Local("q"), m.Move(m.Deref(m.Local("b")))),
                          m.Release(m.Deref(m.Local("b")))):
            with self.subTest(operation=operation):
                self.failure(program((
                    m.Allocate(m.Local("p")),
                    m.Store(m.Local("b"), m.Address(m.Local("p"))), operation,
                ), slots=(m.Slot("p", "owner"), m.Slot("q", "owner"),
                          m.Slot("b", "owner_view"))), m.Category.READ_ONLY)

    def test_lend_can_drop_mutability_but_cannot_add_it(self):
        self.failure(program((
            m.Store(m.Local("v"), m.Address(m.Local("x"))),
            m.Store(m.Local("b"), m.Lend(m.Local("v"))),
        ), slots=(m.Slot("x", "int"), m.Slot("v", "view"), m.Slot("b", "borrow"))),
                     m.Category.TYPE, m.Status.INVALID)

    def test_an_immutable_local_owner_can_move_and_release(self):
        self.normal(program((m.Store(m.Local("q"), m.Move(m.Local("p"))),
                             m.Release(m.Local("p")), m.Release(m.Local("q"))),
                            slots=(m.Slot("p", "owner", False), m.Slot("q", "owner"))))

    def test_read_only_global_owner_cannot_be_emptied(self):
        self.failure(program((m.Release(m.Global("p")),),
                             globals=(m.Slot("p", "owner", False),)), m.Category.READ_ONLY)

    def test_self_ownership_cycle_fails_at_transfer(self):
        result = self.failure(program((
            m.Allocate(m.Local("p")),
            m.Store(m.Deref(m.Local("p"), ("next",)), m.Move(m.Local("p"))),
        ), slots=(m.Slot("p", "node_owner"),)), m.Category.CYCLE)
        self.assertEqual(result.failure.site, m.Site("main", "entry", 1))

    def test_two_allocation_cycle_fails_at_its_closing_transfer(self):
        result = self.failure(program((
            m.Allocate(m.Local("a")), m.Allocate(m.Local("b")),
            m.Store(m.Local("view"), m.Lend(m.Local("b"))),
            m.Store(m.Deref(m.Local("a"), ("next",)), m.Move(m.Local("b"))),
            m.Store(m.Deref(m.Local("view"), ("next",)), m.Move(m.Local("a"))),
        ), slots=(m.Slot("a", "node_owner"), m.Slot("b", "node_owner"),
                  m.Slot("view", "node_ref"))), m.Category.CYCLE)
        self.assertEqual(result.failure.site, m.Site("main", "entry", 4))

    def test_borrow_cycle_does_not_create_an_owner_cycle(self):
        self.normal(program((
            m.Allocate(m.Local("p")),
            m.Store(m.Deref(m.Local("p"), ("back",)), m.Lend(m.Local("p"))),
            m.Release(m.Local("p")),
        ), slots=(m.Slot("p", "borrow_node_owner"),)))

    def test_empty_allocated_object_has_an_identity(self):
        result = self.normal(program((m.Allocate(m.Local("p")), m.Read(m.Deref(m.Local("p"))),
                                      m.Release(m.Local("p"))),
                                     slots=(m.Slot("p", "unit_owner"),)))
        self.assertEqual(atoms(result), [{}])
        self.assertEqual(result.allocations, (m.Allocation(1, "unit", False),))


class CallBoundaryTest(ModelTest):
    def test_callee_can_release_a_moved_owner(self):
        drop = function("drop", (m.Release(m.Local("p")),), parameters=(m.Slot("p", "owner"),))
        self.normal(program((m.Allocate(m.Local("p")), m.Call("drop", (m.Move(m.Local("p")),))),
                            slots=(m.Slot("p", "owner"),), functions=(drop,)))

    def test_callee_must_release_its_own_local_owner(self):
        leak = function("leak", (m.Allocate(m.Local("p")),), slots=(m.Slot("p", "owner"),))
        result = self.failure(program((m.Call("leak"),), functions=(leak,)), m.Category.LEAK)
        self.assertEqual(result.failure.site.function, "leak")

    def test_callee_can_return_a_moved_owner(self):
        make = function("make", (m.Allocate(m.Local("p")),), slots=(m.Slot("p", "owner"),),
                        result="owner", end=m.Return(m.Move(m.Local("p"))))
        result = self.normal(program((m.Call("make", destination=m.Local("p")),
                                      m.Read(m.Local("p")), m.Release(m.Local("p"))),
                                     slots=(m.Slot("p", "owner"),), functions=(make,)))
        self.assertEqual(atoms(result)[0][()].target.identity, 1)

    def test_callee_result_can_alias_caller_storage(self):
        identity = function("identity", parameters=(m.Slot("b", "borrow"),), result="borrow",
                            end=m.Return(m.Copy(m.Local("b"))))
        result = self.normal(program((
            m.Call("identity", (m.Address(m.Local("x")),), m.Local("b")),
            m.Store(m.Deref(m.Local("b")), m.Literal(17)), m.Read(m.Local("x")),
        ), slots=(m.Slot("x", "int"), m.Slot("b", "borrow")), functions=(identity,)))
        self.assertEqual(atoms(result), [{(): 17}])

    def test_direct_borrow_return_is_live_until_owner_release(self):
        identity = function("identity", parameters=(m.Slot("b", "borrow"),), result="borrow",
                            end=m.Return(m.Copy(m.Local("b"))))
        prefix = (m.Allocate(m.Local("p")),
                  m.Call("identity", (m.Lend(m.Local("p")),), m.Local("b")))
        slots = (m.Slot("p", "owner"), m.Slot("b", "borrow"))
        good = self.normal(program(prefix + (m.Read(m.Deref(m.Local("b"))),
                                             m.Release(m.Local("p"))),
                                   slots=slots, functions=(identity,)))
        self.assertEqual(atoms(good), [{(): 0}])
        bad = self.failure(program(prefix + (m.Release(m.Local("p")),
                                              m.Read(m.Deref(m.Local("b")))),
                                   slots=slots, functions=(identity,)), m.Category.DANGLING)
        self.assertEqual(bad.failure.site, m.Site("main", "entry", 3))

    def test_callee_result_cannot_alias_callee_storage(self):
        bad = function("bad", slots=(m.Slot("x", "int"),), result="borrow",
                       end=m.Return(m.Address(m.Local("x"))))
        self.failure(program((m.Call("bad", destination=m.Local("b")),),
                             slots=(m.Slot("b", "borrow"),), functions=(bad,)),
                     m.Category.ESCAPE)

    def test_callee_result_can_alias_a_projected_caller_field(self):
        select = function("select", parameters=(m.Slot("pair", "pair_ref"),), result="borrow",
                          end=m.Return(m.Address(m.Deref(m.Local("pair"), ("tag",)))))
        result = self.normal(program((
            m.Call("select", (m.Address(m.Local("pair")),), m.Local("b")),
            m.Store(m.Deref(m.Local("b")), m.Literal(31)),
            m.Read(m.Local("pair", ("tag",))),
        ), slots=(m.Slot("pair", "pair"), m.Slot("b", "borrow")), functions=(select,)))
        self.assertEqual(atoms(result), [{(): 31}])

    def test_callee_can_replace_a_caller_owner_through_a_slot_alias(self):
        replace = function("replace", (
            m.Release(m.Deref(m.Local("out"))), m.Allocate(m.Deref(m.Local("out"))),
        ), parameters=(m.Slot("out", "owner_ref"),))
        result = self.normal(program((
            m.Allocate(m.Local("p")), m.Call("replace", (m.Address(m.Local("p")),)),
            m.Read(m.Local("p")), m.Release(m.Local("p")),
        ), slots=(m.Slot("p", "owner"),), functions=(replace,)))
        self.assertEqual(atoms(result)[0][()].target.identity, 2)

    def test_call_holds_destination_when_callee_changes_the_selecting_pointer(self):
        redirect = function("redirect", (
            m.Store(m.Deref(m.Local("slot")), m.Copy(m.Local("replacement"))),
        ), parameters=(m.Slot("slot", "borrow_ref"), m.Slot("replacement", "borrow")),
                            result="int", end=m.Return(m.Literal(23)))
        result = self.normal(program((
            m.Store(m.Local("b"), m.Address(m.Local("x"))),
            m.Call("redirect", (m.Address(m.Local("b")), m.Address(m.Local("y"))),
                   m.Deref(m.Local("b"))),
            m.Read(m.Local("x")), m.Read(m.Local("y")), m.Read(m.Deref(m.Local("b"))),
        ), slots=(m.Slot("x", "int"), m.Slot("y", "int"), m.Slot("b", "borrow")),
            functions=(redirect,)))
        self.assertEqual(atoms(result), [{(): 23}, {(): 0}, {(): 0}])

    def test_call_rechecks_a_held_destination_that_the_callee_releases(self):
        drop = function("drop", (m.Release(m.Local("p")),),
                        parameters=(m.Slot("p", "owner"),), result="int",
                        end=m.Return(m.Literal(3)))
        result = self.failure(program((
            m.Allocate(m.Local("p")),
            m.Call("drop", (m.Move(m.Local("p")),), m.Deref(m.Local("p"))),
        ), slots=(m.Slot("p", "owner"),), functions=(drop,)), m.Category.DANGLING)
        self.assertEqual(result.failure.site, m.Site("main", "entry", 1))

    def test_call_rechecks_destination_emptiness_after_callee_write(self):
        fill = function("fill", (m.Allocate(m.Deref(m.Local("out"))),
                                 m.Allocate(m.Local("p"))),
                        parameters=(m.Slot("out", "owner_ref"),), slots=(m.Slot("p", "owner"),),
                        result="owner", end=m.Return(m.Move(m.Local("p"))))
        self.failure(program((m.Call("fill", (m.Address(m.Local("p")),), m.Local("p")),),
                             slots=(m.Slot("p", "owner"),), functions=(fill,)),
                     m.Category.OVERWRITE)

    def test_scalar_result_replaces_its_temporary_outward_frame_borrow(self):
        replace = function("replace", (
            m.Store(m.Deref(m.Local("out")), m.Address(m.Local("temporary"))),
        ), parameters=(m.Slot("out", "borrow_ref"), m.Slot("final", "borrow")),
                           slots=(m.Slot("temporary", "int"),), result="borrow",
                           end=m.Return(m.Copy(m.Local("final"))))
        result = self.normal(program((
            m.Call("replace", (m.Address(m.Local("b")), m.Address(m.Local("x"))), m.Local("b")),
            m.Store(m.Deref(m.Local("b")), m.Literal(37)), m.Read(m.Local("x")),
        ), slots=(m.Slot("b", "borrow"), m.Slot("x", "int")), functions=(replace,)))
        self.assertEqual(atoms(result), [{(): 37}])

    def test_scalar_result_replaces_its_temporary_outward_dead_heap_borrow(self):
        replace = function("replace", (
            m.Allocate(m.Local("p")),
            m.Store(m.Deref(m.Local("out")), m.Lend(m.Local("p"))),
            m.Release(m.Local("p")),
        ), parameters=(m.Slot("out", "borrow_ref"), m.Slot("final", "borrow")),
                           slots=(m.Slot("p", "owner"),), result="borrow",
                           end=m.Return(m.Copy(m.Local("final"))))
        result = self.normal(program((
            m.Call("replace", (m.Address(m.Local("b")), m.Address(m.Local("x"))), m.Local("b")),
            m.Read(m.Deref(m.Local("b"))),
        ), slots=(m.Slot("b", "borrow"), m.Slot("x", "int")), functions=(replace,)))
        self.assertEqual(atoms(result), [{(): 0}])

    def test_scalar_result_does_not_replace_an_unrelated_outward_frame_borrow(self):
        leave = function("leave", (
            m.Store(m.Deref(m.Local("out")), m.Address(m.Local("temporary"))),
        ), parameters=(m.Slot("out", "borrow_ref"), m.Slot("final", "borrow")),
                         slots=(m.Slot("temporary", "int"),), result="borrow",
                         end=m.Return(m.Copy(m.Local("final"))))
        self.failure(program((
            m.Call("leave", (m.Address(m.Local("other")), m.Address(m.Local("x"))), m.Local("b")),
        ), slots=(m.Slot("b", "borrow"), m.Slot("other", "borrow"), m.Slot("x", "int")),
            functions=(leave,)), m.Category.ESCAPE)

    def test_scalar_result_does_not_replace_an_unrelated_outward_dead_heap_borrow(self):
        leave = function("leave", (
            m.Allocate(m.Local("p")),
            m.Store(m.Deref(m.Local("out")), m.Lend(m.Local("p"))),
            m.Release(m.Local("p")),
        ), parameters=(m.Slot("out", "borrow_ref"), m.Slot("final", "borrow")),
                         slots=(m.Slot("p", "owner"),), result="borrow",
                         end=m.Return(m.Copy(m.Local("final"))))
        self.failure(program((
            m.Call("leave", (m.Address(m.Local("other")), m.Address(m.Local("x"))), m.Local("b")),
        ), slots=(m.Slot("b", "borrow"), m.Slot("other", "borrow"), m.Slot("x", "int")),
            functions=(leave,)), m.Category.DANGLING)

    def test_scalar_result_replacement_rejects_ending_frame_result_provenance(self):
        bad = function("bad", (
            m.Store(m.Deref(m.Local("out")), m.Copy(m.Local("valid"))),
        ), parameters=(m.Slot("out", "borrow_ref"), m.Slot("valid", "borrow")),
                       slots=(m.Slot("temporary", "int"),), result="borrow",
                       end=m.Return(m.Address(m.Local("temporary"))))
        result = self.failure(program((
            m.Call("bad", (m.Address(m.Local("b")), m.Address(m.Local("x"))), m.Local("b")),
        ), slots=(m.Slot("b", "borrow"), m.Slot("x", "int")), functions=(bad,)), m.Category.ESCAPE)
        self.assertEqual(result.failure.site, m.Site("bad", "entry", 1))

    def test_call_arguments_use_left_to_right_order(self):
        take = function("take", (m.Read(m.Local("q")), m.Release(m.Local("p"))),
                        parameters=(m.Slot("p", "owner"), m.Slot("q", "owner")))
        result = self.normal(program((
            m.Allocate(m.Local("p")),
            m.Call("take", (m.Move(m.Local("p")), m.Move(m.Local("p")))),
        ), slots=(m.Slot("p", "owner"),), functions=(take,)))
        self.assertEqual(atoms(result), [{(): m.OwnerValue()}])

    def test_outward_stack_borrow_can_be_cleared_before_return(self):
        temporary = function("temporary", (
            m.Store(m.Global("b"), m.Address(m.Local("x"))),
            m.Read(m.Global("b")), m.Store(m.Global("b"), m.Zero()),
        ), slots=(m.Slot("x", "int"),))
        self.normal(program((m.Call("temporary"),), globals=(m.Slot("b", "borrow"),),
                            functions=(temporary,)))

    def test_outward_stack_borrow_cannot_survive_return(self):
        escape = function("escape", (m.Store(m.Global("b"), m.Address(m.Local("x"))),),
                          slots=(m.Slot("x", "int"),))
        self.failure(program((m.Call("escape"),), globals=(m.Slot("b", "borrow"),),
                             functions=(escape,)), m.Category.ESCAPE)

    def test_outward_heap_borrow_must_be_live_on_return(self):
        expire = function("expire", (
            m.Allocate(m.Local("p")),
            m.Store(m.Deref(m.Local("out")), m.Lend(m.Local("p"))),
            m.Release(m.Local("p")),
        ), parameters=(m.Slot("out", "borrow_ref"),), slots=(m.Slot("p", "owner"),))
        result = self.failure(program((m.Call("expire", (m.Address(m.Local("b")),)),),
                                     slots=(m.Slot("b", "borrow"),), functions=(expire,)),
                              m.Category.DANGLING)
        self.assertEqual(result.failure.site, m.Site("expire", "entry", 3))

    def test_outward_heap_field_borrow_must_be_live_on_return(self):
        expire = function("expire", (
            m.Allocate(m.Local("p")),
            m.Store(m.Deref(m.Local("out")), m.Lend(m.Local("p"))),
            m.Release(m.Local("p")),
        ), parameters=(m.Slot("out", "borrow_ref"),), slots=(m.Slot("p", "owner"),))
        self.failure(program((
            m.Allocate(m.Local("box")),
            m.Call("expire", (m.Address(m.Deref(m.Local("box"), ("saved",))),)),
        ), slots=(m.Slot("box", "record_owner"),), functions=(expire,)), m.Category.DANGLING)

    def test_unchanged_dead_caller_borrow_does_not_fail_a_call(self):
        noop = function("noop")
        self.normal(program((
            m.Allocate(m.Local("p")), m.Store(m.Local("b"), m.Lend(m.Local("p"))),
            m.Release(m.Local("p")), m.Call("noop"),
        ), slots=(m.Slot("p", "owner"), m.Slot("b", "borrow")), functions=(noop,)))

    def test_nested_callee_write_remains_an_outward_obligation(self):
        publish = function("publish", (
            m.Store(m.Global("b"), m.Lend(m.Local("p"))),
        ), parameters=(m.Slot("p", "borrow"),))
        expire = function("expire", (
            m.Allocate(m.Local("p")), m.Call("publish", (m.Lend(m.Local("p")),)),
            m.Release(m.Local("p")),
        ), slots=(m.Slot("p", "owner"),))
        self.failure(program((m.Call("expire"),), globals=(m.Slot("b", "borrow"),),
                             functions=(publish, expire)), m.Category.DANGLING)

    def test_a_callee_can_clear_an_outward_borrow_before_releasing(self):
        clear = function("clear", (
            m.Allocate(m.Local("p")), m.Store(m.Global("b"), m.Lend(m.Local("p"))),
            m.Store(m.Global("b"), m.Zero()), m.Release(m.Local("p")),
        ), slots=(m.Slot("p", "owner"),))
        self.normal(program((m.Call("clear"),), globals=(m.Slot("b", "borrow"),),
                            functions=(clear,)))

    def test_a_callee_cannot_hide_a_stack_borrow_in_a_returned_allocation(self):
        hide = function("hide", (
            m.Allocate(m.Local("p")),
            m.Store(m.Deref(m.Local("p"), ("saved",)), m.Address(m.Local("x"))),
        ), slots=(m.Slot("p", "record_owner"), m.Slot("x", "int")), result="record_owner",
                        end=m.Return(m.Move(m.Local("p"))))
        self.failure(program((m.Call("hide", destination=m.Local("p")),),
                             slots=(m.Slot("p", "record_owner"),), functions=(hide,)),
                     m.Category.ESCAPE)

    def test_returned_owner_cannot_expose_a_preexisting_dead_borrow(self):
        identity = function("identity", parameters=(m.Slot("p", "record_owner"),),
                            result="record_owner", end=m.Return(m.Move(m.Local("p"))))
        self.failure(program((
            m.Allocate(m.Local("p")), m.Allocate(m.Local("q")),
            m.Store(m.Deref(m.Local("p"), ("saved",)), m.Lend(m.Local("q"))),
            m.Release(m.Local("q")),
            m.Call("identity", (m.Move(m.Local("p")),), m.Local("p")),
        ), slots=(m.Slot("p", "record_owner"), m.Slot("q", "owner")), functions=(identity,)),
                     m.Category.DANGLING)

    def test_returned_owned_subtree_checks_deep_borrowed_leaves(self):
        identity = function("identity", parameters=(m.Slot("p", "outer_owner"),),
                            result="outer_owner", end=m.Return(m.Move(m.Local("p"))))
        child = m.Deref(m.Local("p"), ("child",))
        self.failure(program((
            m.Allocate(m.Local("p")), m.Allocate(child), m.Allocate(m.Local("q")),
            m.Store(m.Deref(child, ("saved",)), m.Lend(m.Local("q"))),
            m.Release(m.Local("q")),
            m.Call("identity", (m.Move(m.Local("p")),), m.Local("p")),
        ), slots=(m.Slot("p", "outer_owner"), m.Slot("q", "owner")), functions=(identity,)),
                     m.Category.DANGLING)

    def test_returned_owned_subtree_can_keep_a_live_caller_borrow(self):
        identity = function("identity", parameters=(m.Slot("p", "outer_owner"),),
                            result="outer_owner", end=m.Return(m.Move(m.Local("p"))))
        child = m.Deref(m.Local("p"), ("child",))
        self.normal(program((
            m.Allocate(m.Local("p")), m.Allocate(child),
            m.Store(m.Deref(child, ("saved",)), m.Address(m.Local("x"))),
            m.Call("identity", (m.Move(m.Local("p")),), m.Local("p")),
            m.Release(child), m.Release(m.Local("p")),
        ), slots=(m.Slot("p", "outer_owner"), m.Slot("x", "int")), functions=(identity,)))

    def test_retained_outward_owner_checks_its_preexisting_borrow(self):
        retain = function("retain", (m.Store(m.Global("saved"), m.Move(m.Local("p"))),),
                          parameters=(m.Slot("p", "record_owner"),))
        self.failure(program((
            m.Allocate(m.Local("p")), m.Allocate(m.Local("q")),
            m.Store(m.Deref(m.Local("p"), ("saved",)), m.Lend(m.Local("q"))),
            m.Release(m.Local("q")), m.Call("retain", (m.Move(m.Local("p")),)),
        ), slots=(m.Slot("p", "record_owner"), m.Slot("q", "owner")),
            globals=(m.Slot("saved", "record_owner"),), functions=(retain,)), m.Category.DANGLING)

    def test_callee_can_release_an_owner_with_an_unread_dead_borrow(self):
        drop = function("drop", (m.Release(m.Local("p")),),
                        parameters=(m.Slot("p", "record_owner"),))
        self.normal(program((
            m.Allocate(m.Local("p")), m.Allocate(m.Local("q")),
            m.Store(m.Deref(m.Local("p"), ("saved",)), m.Lend(m.Local("q"))),
            m.Release(m.Local("q")), m.Call("drop", (m.Move(m.Local("p")),)),
        ), slots=(m.Slot("p", "record_owner"), m.Slot("q", "owner")), functions=(drop,)))


class ControlFlowTest(ModelTest):
    def test_each_concrete_branch_runs_its_own_edge_operations(self):
        for condition, expected in ((0, 5), (1, 8)):
            with self.subTest(condition=condition):
                result = self.normal(program(slots=(m.Slot("c", "int"), m.Slot("x", "int")),
                    blocks=(
                        m.Block("entry", (m.Store(m.Local("c"), m.Literal(condition)),),
                                m.Branch(m.Local("c"),
                                         m.Edge("done", (m.Store(m.Local("x"), m.Literal(8)),)),
                                         m.Edge("done", (m.Store(m.Local("x"), m.Literal(5)),)))),
                        m.Block("done", (m.Read(m.Local("x")),), m.Return()),
                    )))
                self.assertEqual(atoms(result), [{(): expected}])

    def test_deferred_edge_release_runs_before_normal_return(self):
        self.normal(program(slots=(m.Slot("p", "owner"),), blocks=(
            m.Block("entry", (m.Allocate(m.Local("p")),),
                    m.Jump(m.Edge("done", (m.Release(m.Local("p")),)))),
            m.Block("done", (), m.Return()),
        )))

    def test_deferred_operations_keep_their_given_order(self):
        result = self.failure(program(slots=(m.Slot("p", "owner"), m.Slot("b", "borrow")),
            blocks=(
                m.Block("entry", (m.Allocate(m.Local("p")),
                                  m.Store(m.Local("b"), m.Lend(m.Local("p")))),
                        m.Jump(m.Edge("done", (m.Release(m.Local("p")), m.Read(m.Local("b")))))),
                m.Block("done", (), m.Return()),
            )), m.Category.DANGLING)
        self.assertEqual(result.failure.site, m.Site("main", "entry->done", 1))

    def test_abort_has_no_owner_cleanup_obligation(self):
        result = m.run(program((m.Allocate(m.Local("p")),), slots=(m.Slot("p", "owner"),),
                               end=m.Abort()))
        self.assertEqual(result.status, m.Status.ABORT)
        self.assertIsNone(result.failure)
        self.assertTrue(result.allocations[0].live)

    def test_abort_in_callee_ends_the_whole_run(self):
        stop = function("stop", (m.Allocate(m.Local("p")),), slots=(m.Slot("p", "owner"),),
                        end=m.Abort())
        result = m.run(program((m.Allocate(m.Local("p")), m.Call("stop"),
                                m.Read(m.Local("p"))), slots=(m.Slot("p", "owner"),),
                               functions=(stop,)))
        self.assertEqual(result.status, m.Status.ABORT)
        self.assertEqual(result.observations, ())
        self.assertEqual([a.live for a in result.allocations], [True, True])

    def test_violation_before_abort_still_fails(self):
        self.failure(program((m.Read(m.Deref(m.Local("p"))),), slots=(m.Slot("p", "owner"),),
                             end=m.Abort()), m.Category.NULL)

    def test_loop_fuel_exhaustion_is_inconclusive(self):
        value = program(blocks=(m.Block("entry", (), m.Jump(m.Edge("entry"))),))
        result = m.run(value, fuel=7)
        self.assertEqual(result.status, m.Status.INCONCLUSIVE)
        self.assertEqual(result.failure.category, m.Category.FUEL)
        self.assertEqual(result.steps, 7)

    def test_recursive_calls_use_the_same_fuel_without_host_recursion(self):
        recurse = function("recurse", (m.Call("recurse"),))
        result = m.run(program((m.Call("recurse"),), functions=(recurse,)), fuel=1200)
        self.assertEqual(result.status, m.Status.INCONCLUSIVE)
        self.assertEqual(result.steps, 1200)

    def test_zero_fuel_does_not_report_success(self):
        result = m.run(program(), fuel=0)
        self.assertEqual(result.status, m.Status.INCONCLUSIVE)
        self.assertEqual(result.steps, 0)

    def test_exact_fuel_for_the_return_reports_normal_exit(self):
        result = m.run(program(), fuel=1)
        self.assertEqual(result.status, m.Status.NORMAL)
        self.assertEqual(result.steps, 1)


class AggregateResultTest(ModelTest):
    layouts = LAYOUTS + (
        m.Layout("box", (m.Leaf(("view",), m.Kind.BORROW, "int"),)),
        m.Layout("box_ref", (m.Leaf((), m.Kind.BORROW, "box", True),)),
        m.Layout(
            "owned_box",
            (m.Leaf(("item",), m.Kind.OWNER, "int", True), m.Leaf(("view",), m.Kind.BORROW, "int")),
        ),
    )

    def borrowed_result(self, case):
        left, right = m.Local("left"), m.Local("right")
        result, other = m.Local("result"), m.Local("other")
        saved_view = m.Local("saved", ("view",))
        operations = [
            m.Allocate(left),
            m.Allocate(right),
            m.Store(m.Deref(left), m.Literal(13)),
            m.Store(m.Deref(right), m.Literal(17)),
        ]
        if case in ("same_output", "separate_output"):
            parameters = (
                m.Slot("out", "box_ref"),
                m.Slot("value", "view"),
                m.Slot("replacement", "view"),
            )
            out = result if case == "same_output" else other
            arguments = (m.Address(out), m.Lend(left), m.Lend(right))
            deferred = m.Store(m.Deref(m.Local("out"), ("view",)), m.Copy(m.Local("replacement")))
            operations.extend((m.Call("select", arguments, result), m.Release(right)))
            read_from = result if case == "same_output" else other
            operations.append(m.Read(m.Deref(m.Local(read_from.name, ("view",)))))
        else:
            parameters = (m.Slot("value", "view"), m.Slot("owned", "owner"))
            source = left if case == "different_source" else right
            arguments = (m.Lend(source), m.Move(right))
            deferred = m.Release(m.Local("owned"))
            operations.append(m.Call("select", arguments, result))
            if case == "different_source":
                operations.append(m.Read(m.Deref(m.Local("result", ("view",)))))
        operations.append(m.Release(left))
        callee = m.Function(
            "select",
            (
                m.Block(
                    "entry",
                    (m.Store(saved_view, m.Copy(m.Local("value"))),),
                    m.Jump(m.Edge("return", (deferred,))),
                ),
                m.Block("return", (), m.Return(m.Copy(m.Local("saved")))),
            ),
            parameters=parameters,
            locals=(m.Slot("saved", "box"),),
            result="box",
        )
        main = function(
            "main",
            operations,
            slots=(
                m.Slot("left", "owner"),
                m.Slot("right", "owner"),
                m.Slot("result", "box"),
                m.Slot("other", "box"),
            ),
        )
        return m.Program(self.layouts, (main, callee))

    def owning_result(self, case):
        saved_owner = m.Local("saved", ("item",))
        result_owner = m.Local("result", ("item",))
        if case == "owned_view_escapes":
            view_source = m.Address(m.Local("temporary"))
        else:
            view_source = m.Lend(saved_owner)
        callee = function(
            "make",
            (
                m.Allocate(saved_owner),
                m.Store(m.Deref(saved_owner), m.Literal(13)),
                m.Store(m.Local("saved", ("view",)), view_source),
            ),
            slots=(m.Slot("saved", "owned_box"), m.Slot("temporary", "int")),
            result="owned_box",
            end=m.Return(m.Move(m.Local("saved"))),
        )
        operations = [m.Allocate(result_owner)] if case == "owned_leaf_overwrite" else []
        operations.extend(
            (
                m.Call("make", destination=m.Local("result")),
                m.Read(m.Deref(m.Local("result", ("view",)))),
                m.Release(result_owner),
            )
        )
        main = function("main", operations, slots=(m.Slot("result", "owned_box"),))
        return m.Program(self.layouts, (main, callee))

    def test_result_replaces_the_deferred_write_to_the_same_output(self):
        result = self.normal(self.borrowed_result("same_output"))
        self.assertEqual(atoms(result), [{(): 13}])
        self.assertEqual(
            result.allocations, (m.Allocation(1, "int", False), m.Allocation(2, "int", False))
        )

    def test_separate_output_keeps_the_deferred_write_origin(self):
        result = self.failure(self.borrowed_result("separate_output"), m.Category.DANGLING)
        self.assertEqual(result.failure.site, m.Site("main", "entry", 6))

    def test_deferred_release_of_a_different_source_keeps_the_result_live(self):
        result = self.normal(self.borrowed_result("different_source"))
        self.assertEqual(atoms(result), [{(): 13}])
        self.assertEqual(
            result.allocations, (m.Allocation(1, "int", False), m.Allocation(2, "int", False))
        )

    def test_deferred_release_invalidates_the_saved_result_at_outward_transfer(self):
        result = self.failure(self.borrowed_result("retired_source"), m.Category.DANGLING)
        self.assertEqual(result.failure.site, m.Site("select", "return", 0))
        self.assertEqual(result.observations, ())

    def test_moved_result_keeps_its_owned_allocation_and_borrowed_field(self):
        result = self.normal(self.owning_result("owned_view_lives"))
        self.assertEqual(atoms(result), [{(): 13}])
        self.assertEqual(result.allocations, (m.Allocation(1, "int", False),))

    def test_result_store_rejects_a_live_owner_in_the_destination(self):
        result = self.failure(self.owning_result("owned_leaf_overwrite"), m.Category.OVERWRITE)
        self.assertEqual(result.failure.site, m.Site("main", "entry", 1))

    def test_moved_result_cannot_borrow_the_ending_frame(self):
        result = self.failure(self.owning_result("owned_view_escapes"), m.Category.ESCAPE)
        self.assertEqual(result.failure.site, m.Site("make", "entry", 3))


class InputBoundaryTest(ModelTest):
    def test_equal_leaf_count_with_a_different_result_layout_rejects_before_the_call(self):
        aggregate = function(
            "aggregate",
            (m.Read(m.Local("value")),),
            parameters=(m.Slot("owner", "owner"),),
            slots=(m.Slot("value", "borrow_record"),),
            result="borrow_record",
            end=m.Return(m.Copy(m.Local("value"))),
        )
        result = self.failure(
            program(
                (m.Call("aggregate", (m.Copy(m.Local("owner")),), m.Local("out")),),
                slots=(m.Slot("out", "view"), m.Slot("owner", "owner")),
                functions=(aggregate,),
            ),
            m.Category.TYPE,
            m.Status.INVALID,
        )
        self.assertEqual(result.failure.site, m.Site("main", "entry", 0))
        self.assertEqual(result.failure.detail, "call result layout differs")
        self.assertEqual(result.steps, 1)
        self.assertEqual(result.observations, ())

    def test_zero_leaf_result_uses_caller_storage(self):
        aggregate = function("aggregate", result="unit", end=m.Return(m.Zero()))
        result = self.normal(
            program(
                (m.Call("aggregate", destination=m.Local("out")), m.Read(m.Local("out"))),
                slots=(m.Slot("out", "unit"),),
                functions=(aggregate,),
            )
        )
        self.assertEqual(atoms(result), [{}])
        self.assertEqual(result.allocations, ())

    def test_aggregate_out_parameter_keeps_field_and_move_operations(self):
        fill = function("fill", (
            m.Allocate(m.Local("value", ("left",))),
            m.Store(m.Local("value", ("tag",)), m.Literal(41)),
            m.Store(m.Deref(m.Local("out")), m.Move(m.Local("value"))),
        ), parameters=(m.Slot("out", "pair_ref"),), slots=(m.Slot("value", "pair"),))
        result = self.normal(program((
            m.Call("fill", (m.Address(m.Local("value")),)),
            m.Read(m.Local("value", ("tag",))), m.Release(m.Local("value", ("left",))),
        ), slots=(m.Slot("value", "pair"),), functions=(fill,)))
        self.assertEqual(atoms(result), [{(): 41}])

    def test_unknown_operations_are_unsupported_even_in_an_unvisited_block(self):
        value = program(blocks=(m.Block("entry", (), m.Return()),
                                m.Block("unused", (object(),), m.Return())))
        self.failure(value, m.Category.UNSUPPORTED, m.Status.UNSUPPORTED)

    def test_unknown_operands_are_unsupported_even_in_an_unvisited_block(self):
        value = program(slots=(m.Slot("x", "int"),), blocks=(
            m.Block("entry", (), m.Return()),
            m.Block("unused", (m.Store(m.Local("x"), object()),), m.Return()),
        ))
        self.failure(value, m.Category.UNSUPPORTED, m.Status.UNSUPPORTED)

    def test_unknown_terminator_is_unsupported(self):
        self.failure(program(end=object()), m.Category.UNSUPPORTED, m.Status.UNSUPPORTED)

    def test_unknown_place_is_unsupported(self):
        self.failure(program((m.Read(object()),)), m.Category.UNSUPPORTED, m.Status.UNSUPPORTED)

    def test_raw_byte_or_extern_operations_have_no_success_route(self):
        for operation in ("raw-byte-store", {"extern": "foreign_function"}):
            with self.subTest(operation=operation):
                self.failure(program((operation,)), m.Category.UNSUPPORTED, m.Status.UNSUPPORTED)

    def test_missing_cfg_target_is_invalid(self):
        self.failure(program(end=m.Jump(m.Edge("absent"))), m.Category.PROGRAM, m.Status.INVALID)

    def test_transfer_requires_the_exact_projected_type(self):
        self.failure(program((m.Store(m.Local("x"), m.Copy(m.Local("b"))),),
                             slots=(m.Slot("x", "int"), m.Slot("b", "borrow"))),
                     m.Category.TYPE, m.Status.INVALID)

    def test_bad_projection_is_invalid(self):
        self.failure(program((m.Read(m.Local("a", ("absent",))),), slots=(m.Slot("a", "pair"),)),
                     m.Category.PROGRAM, m.Status.INVALID)

    def test_overlapping_layout_leaves_are_invalid(self):
        bad = m.Layout("bad", (m.Leaf(("field",), m.Kind.SCALAR),
                               m.Leaf(("field", "inside"), m.Kind.SCALAR)))
        value = m.Program(LAYOUTS + (bad,), (function("main"),))
        self.failure(value, m.Category.PROGRAM, m.Status.INVALID)

    def test_unknown_reference_layout_is_invalid(self):
        bad = m.Layout("bad", (m.Leaf((), m.Kind.BORROW, "absent"),))
        self.failure(m.Program(LAYOUTS + (bad,), (function("main"),)),
                     m.Category.PROGRAM, m.Status.INVALID)

    def test_negative_fuel_is_invalid(self):
        result = m.run(program(), fuel=-1)
        self.assertEqual(result.status, m.Status.INVALID)

    def test_missing_callee_is_invalid(self):
        self.failure(program((m.Call("absent"),)), m.Category.PROGRAM, m.Status.INVALID)

    def test_void_call_cannot_have_a_result_destination(self):
        noop = function("noop")
        self.failure(program((m.Call("noop", destination=m.Local("x")),),
                             slots=(m.Slot("x", "int"),), functions=(noop,)),
                     m.Category.PROGRAM, m.Status.INVALID)


if __name__ == "__main__":
    unittest.main()
