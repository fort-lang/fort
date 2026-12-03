#!/usr/bin/env python3
"""Check normal process exit without returning through active caller frames."""

import unittest

import ownership_model_test as support

m = support.m


def nested_exit(
    *,
    main_operations=(),
    main_slots=(),
    middle_operations=(),
    middle_slots=(),
    final_operations=(),
    final_slots=(),
    globals=(),
    end=None,
    main_blocks=None,
):
    finish = support.function(
        "finish", final_operations, slots=final_slots, end=end or m.ProcessExit()
    )
    stop = support.function(
        "stop",
        (*middle_operations, m.Call("finish"), m.Read(m.Local("unreachable"))),
        slots=middle_slots,
    )
    return support.program(
        (*main_operations, m.Call("stop"), m.Read(m.Local("unreachable"))),
        slots=main_slots,
        functions=(stop, finish),
        globals=globals,
        blocks=main_blocks,
    )


class ProcessExitTest(unittest.TestCase):
    def normal(self, value):
        result = m.run(value)
        self.assertEqual(result.status, m.Status.NORMAL, result.failure)
        self.assertIsNone(result.failure)
        return result

    def leak(self, value, slot, *, operation=0):
        result = m.run(value)
        self.assertEqual(result.status, m.Status.VIOLATION, result.failure)
        self.assertEqual(result.failure.category, m.Category.LEAK)
        self.assertEqual(result.failure.site, m.Site("finish", "entry", operation))
        self.assertIn(f"slot='{slot}'", result.failure.detail)
        self.assertIn("allocation 1", result.failure.detail)
        self.assertEqual(result.allocations, (m.Allocation(1, "int", True),))
        self.assertEqual(result.observations, ())
        return result

    def test_clean_nested_exit_skips_pending_results_and_caller_continuations(self):
        finish = support.function(
            "finish",
            (m.Release(m.Deref(m.Local("slot"))),),
            parameters=(m.Slot("slot", "owner_ref"),),
            result="int",
            end=m.ProcessExit(),
        )
        stop = support.function(
            "stop",
            (
                m.Call("finish", (m.Copy(m.Local("slot")),), m.Local("result")),
                m.Read(m.Local("unreachable")),
            ),
            parameters=(m.Slot("slot", "owner_ref"),),
            slots=(m.Slot("result", "int"),),
            result="int",
            end=m.Return(m.Copy(m.Local("result"))),
        )
        value = support.program(
            (
                m.Allocate(m.Local("item")),
                m.Call("stop", (m.Address(m.Local("item")),), m.Deref(m.Local("item"))),
                m.Read(m.Deref(m.Local("item"))),
            ),
            slots=(m.Slot("item", "owner"),),
            functions=(stop, finish),
        )
        result = self.normal(value)
        self.assertEqual(result.allocations, (m.Allocation(1, "int", False),))
        self.assertEqual(result.observations, ())
        self.assertEqual(result.steps, 5)

    def test_exit_checks_a_live_global(self):
        result = self.leak(
            nested_exit(
                main_operations=(m.Allocate(m.Global("stored")),),
                globals=(m.Slot("stored", "owner"),),
            ),
            "stored",
        )
        self.assertIn("Region.GLOBAL", result.failure.detail)

    def test_exit_checks_an_owner_in_the_entry_frame(self):
        result = self.leak(
            nested_exit(
                main_operations=(m.Allocate(m.Local("entry_item")),),
                main_slots=(m.Slot("entry_item", "owner"),),
            ),
            "entry_item",
        )
        self.assertIn("identity=1", result.failure.detail)

    def test_exit_checks_an_owner_in_a_suspended_callee(self):
        result = self.leak(
            nested_exit(
                middle_operations=(m.Allocate(m.Local("middle_item")),),
                middle_slots=(m.Slot("middle_item", "owner"),),
            ),
            "middle_item",
        )
        self.assertIn("identity=2", result.failure.detail)

    def test_exit_checks_an_owner_in_the_terminating_frame(self):
        result = self.leak(
            nested_exit(
                final_operations=(m.Allocate(m.Local("final_item")),),
                final_slots=(m.Slot("final_item", "owner"),),
            ),
            "final_item",
            operation=1,
        )
        self.assertIn("identity=3", result.failure.detail)

    def test_exit_does_not_run_a_pending_deferred_release(self):
        value = nested_exit(
            main_slots=(m.Slot("pending_item", "owner"),),
            main_blocks=(
                m.Block(
                    "entry",
                    (m.Allocate(m.Local("pending_item")), m.Call("stop")),
                    m.Jump(m.Edge("done", (m.Release(m.Local("pending_item")),))),
                ),
                m.Block("done", (), m.Return()),
            ),
        )
        self.leak(value, "pending_item")

    def test_exit_keeps_a_deferred_release_from_a_completed_return(self):
        prep = m.Function(
            "prep",
            (
                m.Block(
                    "entry",
                    (m.Allocate(m.Local("item")),),
                    m.Jump(m.Edge("done", (m.Release(m.Local("item")), m.Read(m.Local("item"))))),
                ),
                m.Block("done", (), m.Return()),
            ),
            locals=(m.Slot("item", "owner"),),
        )
        value = nested_exit(main_operations=(m.Call("prep"),))
        value = m.Program(value.layouts, (*value.functions, prep))
        result = self.normal(value)
        self.assertEqual(result.allocations, (m.Allocation(1, "int", False),))
        self.assertEqual(
            result.observations,
            (m.Observation(m.Site("prep", "entry->done", 1), (((), m.OwnerValue()),)),),
        )

    def test_abort_keeps_live_owners_in_three_frames_and_a_global(self):
        result = m.run(
            nested_exit(
                main_operations=(m.Allocate(m.Global("stored")), m.Allocate(m.Local("entry_item"))),
                main_slots=(m.Slot("entry_item", "owner"),),
                middle_operations=(m.Allocate(m.Local("middle_item")),),
                middle_slots=(m.Slot("middle_item", "owner"),),
                final_operations=(m.Allocate(m.Local("final_item")),),
                final_slots=(m.Slot("final_item", "owner"),),
                globals=(m.Slot("stored", "owner"),),
                end=m.Abort(),
            )
        )
        self.assertEqual(result.status, m.Status.ABORT)
        self.assertIsNone(result.failure)
        self.assertEqual(result.observations, ())
        self.assertEqual(
            result.allocations, tuple(m.Allocation(i, "int", True) for i in range(1, 5))
        )


if __name__ == "__main__":
    unittest.main()
