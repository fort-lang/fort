#!/usr/bin/env python3
"""Test local storage instances and scope exit order in the concrete ownership model."""

import unittest

from ownership_model_test import ModelTest, atoms, function, m, program


class LocalStorageTest(ModelTest):
    def scope_program(self, operations=(), *, blocks=None, slots=(), functions=(), globals=()):
        read = function(
            "read",
            parameters=(m.Slot("in", "view"),),
            result="int",
            end=m.Return(m.Copy(m.Deref(m.Local("in")))),
        )
        return program(
            operations,
            blocks=blocks,
            slots=(
                m.Slot("current", "int", scoped=True),
                m.Slot("held", "view"),
                m.Slot("value", "int"),
                m.Slot("second", "int"),
            )
            + slots,
            functions=(read,) + functions,
            globals=globals,
        )

    @staticmethod
    def start():
        return (m.Live("current"), m.Store(m.Local("current"), m.Literal(23)))

    @staticmethod
    def bind():
        return m.Store(m.Local("held"), m.Address(m.Local("current")))

    @staticmethod
    def read():
        return m.Call("read", (m.Copy(m.Local("held")),), m.Local("value"))

    def loop(self, *, fresh=False, continued=False):
        latch = "continue" if continued else "latch"
        return self.scope_program(
            blocks=(
                m.Block("entry", (), m.Jump(m.Edge("body"))),
                m.Block(
                    "body",
                    self.start(),
                    m.Branch(m.Local("second"), m.Edge("second"), m.Edge("first")),
                ),
                m.Block(
                    "first",
                    (self.bind(), self.read()) if fresh else (self.bind(),),
                    m.Jump(m.Edge(latch, (m.Dead("current"),))),
                ),
                m.Block(
                    latch,
                    (m.Store(m.Local("second"), m.Literal(True)),),
                    m.Jump(m.Edge("body")),
                ),
                m.Block(
                    "second",
                    (self.bind(), self.read()) if fresh else (self.read(), self.bind()),
                    m.Jump(m.Edge("result", (m.Dead("current"),))),
                ),
                m.Block("result", (m.Read(m.Local("value")),), m.Return()),
            )
        )

    def test_fresh_iteration_reads_23(self):
        self.assertEqual(atoms(self.normal(self.loop(fresh=True))), [{(): 23}])

    def test_stale_iteration_rejects_old_borrow_after_new_live(self):
        result = self.failure(self.loop(), m.Category.DANGLING)
        self.assertEqual(result.failure.site, m.Site("main", "second", 0))

    def test_after_continue_rejects_old_borrow(self):
        result = self.failure(self.loop(continued=True), m.Category.DANGLING)
        self.assertEqual(result.failure.site, m.Site("main", "second", 0))

    def test_after_break_rejects_ended_local(self):
        result = self.failure(
            self.scope_program(
                blocks=(
                    m.Block(
                        "entry",
                        self.start() + (self.bind(),),
                        m.Jump(m.Edge("exit", (m.Dead("current"),))),
                    ),
                    m.Block("exit", (self.read(),), m.Return()),
                )
            ),
            m.Category.DANGLING,
        )
        self.assertEqual(result.failure.site, m.Site("main", "exit", 0))

    def test_deferred_read_before_dead_reads_23(self):
        result = self.normal(
            self.scope_program(
                blocks=(
                    m.Block(
                        "entry",
                        self.start() + (self.bind(),),
                        m.Jump(m.Edge("result", (self.read(), m.Dead("current")))),
                    ),
                    m.Block("result", (m.Read(m.Local("value")),), m.Return()),
                )
            )
        )
        self.assertEqual(atoms(result), [{(): 23}])

    def test_scope_end_rejects_live_owner_before_frame_return(self):
        result = self.failure(
            self.scope_program(
                (m.Live("owner"), m.Allocate(m.Local("owner")), m.Dead("owner")),
                slots=(m.Slot("owner", "owner", scoped=True),),
            ),
            m.Category.LEAK,
        )
        self.assertEqual(result.failure.site, m.Site("main", "entry", 2))
        self.assertEqual(result.allocations, (m.Allocation(1, "int", True),))

    def test_start_creates_new_identity_and_zeroed_value(self):
        result = self.normal(
            self.scope_program(
                self.start()
                + (
                    self.bind(),
                    m.Read(m.Local("held")),
                    m.Dead("current"),
                    m.Live("current"),
                    self.bind(),
                    m.Read(m.Local("held")),
                    m.Read(m.Local("current")),
                    m.Dead("current"),
                )
            )
        )
        first, second, zero = (value[()] for value in atoms(result))
        self.assertNotEqual(first.target, second.target)
        self.assertEqual(first.target.identity, second.target.identity)
        self.assertEqual(first.target.slot, second.target.slot)
        self.assertNotEqual(first.target.instance, second.target.instance)
        self.assertEqual(zero, 0)

    def test_projected_address_keeps_its_instance(self):
        slots = (m.Slot("record", "pair", scoped=True), m.Slot("ref", "borrow"))
        result = self.failure(
            program(
                (
                    m.Live("record"),
                    m.Store(m.Local("record", ("tag",)), m.Literal(23)),
                    m.Store(m.Local("ref"), m.Address(m.Local("record", ("tag",)))),
                    m.Read(m.Local("ref")),
                    m.Dead("record"),
                    m.Live("record"),
                    m.Read(m.Deref(m.Local("ref"))),
                ),
                slots=slots,
            ),
            m.Category.DANGLING,
        )
        target = atoms(result)[0][()].target
        self.assertEqual(target.path, ("tag",))
        self.assertGreater(target.instance, 0)
        self.assertEqual(result.failure.site, m.Site("main", "entry", 6))

    def test_callee_write_to_scoped_slot_keeps_caller_frame(self):
        write = function(
            "write",
            (m.Store(m.Deref(m.Local("out")), m.Copy(m.Local("source"))),),
            parameters=(m.Slot("out", "borrow_ref"), m.Slot("source", "borrow")),
        )
        result = self.normal(
            program(
                (
                    m.Live("value"),
                    m.Live("saved"),
                    m.Store(m.Local("value"), m.Literal(23)),
                    m.Call("write", (m.Address(m.Local("saved")), m.Address(m.Local("value")))),
                    m.Read(m.Deref(m.Local("saved"))),
                    m.Dead("saved"),
                    m.Dead("value"),
                ),
                slots=(m.Slot("value", "int", scoped=True), m.Slot("saved", "borrow", scoped=True)),
                functions=(write,),
            )
        )
        self.assertEqual(atoms(result), [{(): 23}])

    def test_callee_cannot_export_scoped_local(self):
        give = function(
            "give",
            (m.Live("value"),),
            slots=(m.Slot("value", "int", scoped=True),),
            result="borrow",
            end=m.Return(m.Address(m.Local("value"))),
        )
        result = self.failure(
            program(
                (m.Call("give", destination=m.Local("held")),),
                slots=(m.Slot("held", "borrow"),),
                functions=(give,),
            ),
            m.Category.ESCAPE,
        )
        self.assertEqual(result.failure.site, m.Site("give", "entry", 1))

    def test_deferred_read_after_dead_rejects_at_edge_operation(self):
        result = self.failure(
            self.scope_program(
                blocks=(
                    m.Block(
                        "entry",
                        self.start() + (self.bind(),),
                        m.Jump(m.Edge("exit", (m.Dead("current"), self.read()))),
                    ),
                    m.Block("exit", (), m.Return()),
                )
            ),
            m.Category.DANGLING,
        )
        self.assertEqual(result.failure.site, m.Site("main", "entry->exit", 1))

    def test_unselected_edge_does_not_end_storage(self):
        result = self.normal(
            self.scope_program(
                blocks=(
                    m.Block(
                        "entry",
                        self.start() + (self.bind(),),
                        m.Branch(
                            m.Local("second"),
                            m.Edge("exit", (m.Dead("current"),)),
                            m.Edge("read", (self.read(),)),
                        ),
                    ),
                    m.Block(
                        "read",
                        (m.Read(m.Local("value")), m.Dead("current")),
                        m.Jump(m.Edge("exit")),
                    ),
                    m.Block("exit", (), m.Return()),
                )
            )
        )
        self.assertEqual(atoms(result), [{(): 23}])

    def test_released_owner_can_end_and_restart_empty(self):
        result = self.normal(
            program(
                (
                    m.Live("owner"),
                    m.Allocate(m.Local("owner")),
                    m.Release(m.Local("owner")),
                    m.Dead("owner"),
                    m.Live("owner"),
                    m.Read(m.Local("owner")),
                    m.Dead("owner"),
                ),
                slots=(m.Slot("owner", "owner", scoped=True),),
            )
        )
        self.assertEqual(atoms(result), [{(): m.OwnerValue()}])
        self.assertEqual(result.allocations, (m.Allocation(1, "int", False),))

    def test_scope_end_checks_nested_owners(self):
        result = self.failure(
            program(
                (m.Live("record"), m.Allocate(m.Local("record", ("left",))), m.Dead("record")),
                slots=(m.Slot("record", "pair", scoped=True),),
            ),
            m.Category.LEAK,
        )
        self.assertEqual(result.failure.site, m.Site("main", "entry", 2))

    def test_frame_return_checks_active_scoped_owner(self):
        result = self.failure(
            program(
                (m.Live("owner"), m.Allocate(m.Local("owner"))),
                slots=(m.Slot("owner", "owner", scoped=True),),
            ),
            m.Category.LEAK,
        )
        self.assertEqual(result.failure.site, m.Site("main", "entry", 2))

    def test_second_start_without_end_is_invalid(self):
        result = self.failure(
            self.scope_program((m.Live("current"), m.Live("current"))),
            m.Category.PROGRAM,
            m.Status.INVALID,
        )
        self.assertEqual(result.failure.site, m.Site("main", "entry", 1))

    def test_end_without_start_is_invalid(self):
        for operations in (
            (m.Dead("current"),),
            (m.Live("current"), m.Dead("current"), m.Dead("current")),
        ):
            with self.subTest(operations=operations):
                self.failure(self.scope_program(operations), m.Category.PROGRAM, m.Status.INVALID)

    def test_access_without_live_is_invalid(self):
        for operations in (
            (m.Read(m.Local("current")),),
            (m.Live("current"), m.Dead("current"), m.Read(m.Local("current"))),
        ):
            with self.subTest(operations=operations):
                self.failure(self.scope_program(operations), m.Category.PROGRAM, m.Status.INVALID)

    def test_scope_operation_requires_scoped_local(self):
        for operation in (m.Live, m.Dead):
            for name in ("held", "global", "absent"):
                with self.subTest(operation=operation, name=name):
                    self.failure(
                        self.scope_program((operation(name),), globals=(m.Slot("global", "int"),)),
                        m.Category.PROGRAM,
                        m.Status.INVALID,
                    )

    def test_parameter_cannot_have_scope_operations(self):
        for operation in (m.Live, m.Dead):
            with self.subTest(operation=operation):
                callee = function("callee", (operation("in"),), parameters=(m.Slot("in", "int"),))
                self.failure(
                    program((m.Call("callee", (m.Literal(23),)),), functions=(callee,)),
                    m.Category.PROGRAM,
                    m.Status.INVALID,
                )

    def test_global_and_parameter_cannot_be_scoped(self):
        values = (
            program(globals=(m.Slot("global", "int", scoped=True),)),
            program(
                functions=(function("callee", parameters=(m.Slot("in", "int", scoped=True),)),)
            ),
        )
        for value in values:
            with self.subTest(value=value):
                self.failure(value, m.Category.PROGRAM, m.Status.INVALID)

    def test_scope_name_and_flag_must_have_valid_types(self):
        for value in (
            self.scope_program((m.Live(""),)),
            self.scope_program((m.Dead(m.Local("current")),)),
            program(slots=(m.Slot("bad", "int", scoped=1),)),
        ):
            with self.subTest(value=value):
                self.failure(value, m.Category.PROGRAM, m.Status.INVALID)


if __name__ == "__main__":
    unittest.main()
