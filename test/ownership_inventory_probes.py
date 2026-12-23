"""Check changes to ownership inputs on temporary copies of the test files.

Run python3 test/ownership_inventory_probes.py. No probe runs a fort program.
"""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import ownership_inventory_test as inventory


class InventoryProbes(unittest.TestCase):
    def probe(
        self,
        relative,
        old,
        new="",
        *,
        preceded_by="",
        unrelated=False,
        siblings=(),
        records_lost=(),
    ):
        """Change one input. The old result must lose a record unless the input is unrelated."""
        root = inventory.ROOT / "test"
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / "test"
            for name in (relative, *siblings):
                path = copy / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((root / name).read_bytes())
            path = copy / relative
            original = path.read_text()
            # A repeated line can occur in a different table with its own inventory record.
            anchor = preceded_by + old
            self.assertEqual(original.count(anchor), 1, (relative, anchor))

            def records():
                return sorted(
                    [*inventory.module_tests(), *inventory.corpus_checks(), *inventory.fixtures()]
                )

            with patch.object(inventory, "ROOT", copy.parent):
                before = records()
                path.write_text(original.replace(anchor, preceded_by + new))
                after = records()
            if unrelated:
                self.assertEqual(before, after)
            else:
                lost = set(before) - set(after)
                self.assertTrue(lost, (relative, old))
                for prefix in records_lost:
                    self.assertTrue(any(row.startswith(prefix) for row in lost), (relative, prefix))

    def test_generated_programs(self):
        generator = "fort/support/generator.ft"
        record = (f"support-source test/{generator} ",)
        self.probe(generator, '"del(*p);"', '"del(x);"', records_lost=record)
        self.probe(
            generator,
            '"    del(*s);"',
            '"    del(s);"',
            preceded_by=(
                "string[4] SEEDED_PRELUDE = {\n"
                '    "fn seeded_put(i32 mut* own mut* s) void {",\n    '
            ),
            records_lost=record,
        )
        self.probe(
            generator,
            '.release = "del(%P);"',
            '.release = "";',
            preceded_by='.fresh = "new(i32)",\n        ',
            records_lost=record,
        )

    def test_interpreter_tables(self):
        release = '    "        del(move _1);",\n'
        read = '    "        _0 = copy (*_2) #6:9;",\n'
        self.probe("fort/fir/interpreter_test.ft", release + read, read + release)
        self.probe(
            "fort/fir/interpreter_source_test.ft",
            '"    return *q; // after del"',
            '"    return 7;"',
        )
        self.probe(
            "fort/fir/interpreter_source_test.ft", "del(move _1) #83:5", "del(move _2) #83:5"
        )

    def test_short_annotation(self):
        self.probe(
            "lang/fail/strings/001_del_string.stderr",
            "owning operand",
            "operand",
            siblings=("lang/fail/strings/001_del_string.ft",),
        )

        self.probe(
            "lang/fail/strings/001_del_string.stderr",
            "^",
            " ^",
            siblings=("lang/fail/strings/001_del_string.ft",),
        )
        # Neither the name nor the annotation identifies the ownership diagnostic.
        self.probe(
            "lang/fail/builtins/002_builtin_as_value.stderr",
            "'del' has no value",
            "no value",
            siblings=("lang/fail/builtins/002_builtin_as_value.ft",),
        )

    def test_mixed_groups(self):
        self.probe(
            "fort/fir_statement_test.ft", "    a_move_and_a_del_empty_the_place_they_read();"
        )
        self.probe("fort/fir_operand_test.ft", "assert(fir.operand_moves(fir.operand_move(p)));")

    def test_helper_callers(self):
        with self.subTest(helper="sample"):
            self.probe(
                "fort/fir_rvalue_test.ft",
                "fir_env.expect(e, fir.rvalue_type(&x->f, r), want);",
                records_lost=("activate test/fort/fir_rvalue_test.ft main every_kind_has_",),
            )
        with self.subTest(helper="rvalue_probe"):
            self.probe(
                "fort/check_expr_test.ft",
                "check_env.run(the_five_rvalue_forms_carry_no_lvalue_mark);",
                records_lost=("activate ", "callback "),
            )

    def test_enum_members(self):
        with self.subTest(member="chk_overwrite"):
            self.probe(
                "fort/fir_terminator_test.ft",
                "    the_build_modes_remove_their_checks();",
                records_lost=("activate ",),
            )
        with self.subTest(member="rt_regrow"):
            self.probe(
                "fort/runtime_sig_test.ft",
                "assert(runtime_sig.rt_entry_param_count(runtime_sig.rt_entry.rt_regrow) == 8);",
                records_lost=("activate ",),
            )
            # The same group also checks rt_release and rt_alloc.
            self.assertTrue(inventory.ownership_api("runtime_sig.rt_entry.rt_regrow"))
        with self.subTest(member="rt_release"):
            self.probe(
                "fort/gen_rt_call_check_panic_test.ft",
                "panic: gen.rt_call_check",
                "panic: wrong",
                records_lost=("panic ",),
            )

    def test_programs(self):
        source = "fort/fir/interpreter_source_test.ft"
        with self.subTest(input="activation"):
            self.probe(source, "    programs(e);", records_lost=("activate ",))
        for table, line in (
            ("PROGRAM", "return 300;"),
            ("QUIET", "return 4;"),
            ("EXITS", "libc.exit(9);"),
            ("FAILS", "println(args[1]);"),
        ):
            with self.subTest(input=table):
                self.probe(source, line, records_lost=(f"group-input test/{source} {table} ",))
        for value, context in (
            ('"prog", "a b", ""', ""),
            ('"exit 44"', r'"stdout \"3\\x0Aprog\\x0Aa b\\x0A\\x0A\"",' + "\n        "),
        ):
            with self.subTest(input=value):
                self.probe(
                    source,
                    value,
                    '"changed"',
                    preceded_by=context,
                    records_lost=(
                        "runtime-case interpreter_source_test.ft programs "
                        "run_env.expect(run_env.run_program(e, PROGRAM[..], argv[..]), w98[..])",
                    ),
                )
        cases = inventory.runtime_cases(
            Path(source).name, (inventory.ROOT / "test" / source).read_text()
        )
        self.assertEqual(sum("run_env.run_program(" in row for row in cases), 6)

    def test_boundary_diagnostics(self):
        for case, source, site, message in (
            (
                "functions/018_grouped_allocation",
                "new((string own));",
                "9:30",
                "inside new an own follows a '*'",
            ),
            (
                "stdlib/007_args_init_belongs_to_the_start",
                "rt.args_init(0, &raw[0]);",
                "9:8",
                "'std.rt.args_init' belongs to",
            ),
            (
                "stdlib/010_args_init_symbol_import",
                "import std.rt.args_init;",
                "2:15",
                "'std.rt.args_init' belongs to",
            ),
            (
                "stdlib/011_heap_drop_is_a_boundary_function",
                "import std.rt.release;",
                "6:15",
                "'std.rt.release' is a boundary",
            ),
        ):
            path = "lang/fail/" + case
            with self.subTest(annotation=case):
                self.probe(
                    path + ".ft",
                    message,
                    "changed",
                    preceded_by=source + " //! error: ",
                    records_lost=(f"error fail/{case}.ft:{site.split(':')[0]} ",),
                )
            with self.subTest(golden=case):
                self.probe(
                    path + ".stderr",
                    message,
                    "changed",
                    preceded_by=f".ft:{site}: error: ",
                    siblings=(path + ".ft",),
                    records_lost=(f"golden fail/{case}.ft ", f"golden-file fail/{case}.stderr "),
                )
        for symbol in ("heap.drop", "heap.is_start", "rt.free", "rt.release"):
            self.assertRegex(f"'std.{symbol}' is a boundary function", inventory.OWNER_ERROR)

    def test_program_boundaries(self):
        with self.subTest(call="rt.alloc"):
            self.probe(
                "lang/run/stdlib/086_rt_alloc_size_overflow.ft",
                "count = 1152921504606846976;",
                "count = 1152921504606846975;",
                records_lost=("program ",),
            )
        with self.subTest(call="main"):
            self.probe(
                "lang/run/functions/004_main_args.ft",
                "exit: 3",
                "exit: 2",
                records_lost=("run ",),
            )

    def test_unrelated_moves(self):
        with self.subTest(subject="shift"):
            self.probe(
                "fort/flt_bignum_test.ft", 'want_u64("1 << 0", value_of(&n), 1);', unrelated=True
            )
        with self.subTest(subject="tab"):
            self.probe(
                "fort/lexer_dump_test.ft", r'assert(dumps_as(f, "\ta", want[..]));', unrelated=True
            )

    def test_native_shutdown(self):
        self.probe("lang/run/stdlib/196_rt_shutdown.ft", "//| repeated 0 0")
        self.probe("lang/run/stdlib/197_rt_shutdown_return.ft", "exit: 11", "exit: 12")
        self.probe("lang/run/stdlib/198_rt_shutdown_explicit.ft", "//| cleanup")
        self.probe("lang/run/stdlib/199_rt_shutdown_abort.ft", "signal: ABRT", "signal: SEGV")
        self.probe(
            "lang/ffi/runtime_exit.c",
            "*live_bytes != 0",
            "*live_bytes != 1",
            siblings=("lang/run/stdlib/197_rt_shutdown_return.ft",),
        )

    def test_interpreter_exit(self):
        self.probe("fort/fir/runtime_exit_test.ft", "48, aborted", "0, aborted")

    def test_summaries(self):
        self.probe(
            "fort/gen_fir_summary_test.ft",
            "    a_function_with_a_proof_charges_the_work_of_the_proof();",
        )
        self.probe(
            "fort/driver_summary_test.ft",
            "    the_check_adds_each_proved_function_and_solves_the_graph();",
        )
        self.probe(
            "fort/library/artifact_reading_test.ft",
            "    a_summary_file_with_each_kind_reads_through_the_artifact();",
        )
        self.probe("fort/driver_library_test.ft", '"    del(c.p);"', '"    del(c);"')

    def test_ownership_panics(self):
        for case in (
            "fir_lower_deref_place_owning",
            "fir_lower_string_eq_owning",
            "fir_lower_string_operand_owning",
            "fir_passes_proof",
            "types_owned_base",
            "types_owning_query",
        ):
            with self.subTest(case=case):
                self.probe(f"fort/{case}_panic_test.ft", "stderr: panic:", "stderr: changed:")

    def test_fir_expectations(self):
        self.probe("fir/build_mode/017_dead_kept_kinds.fir", "//|         _7 = move _1;")
        self.probe("fir/none/001_worked_example.fir", "//|         del(move _2) #3:11 exit 5:9 s5;")

    def test_borrows_and_slot_reuse(self):
        self.probe(
            "lang/run/stdlib/038_vec_node_borrows.ft",
            "//| 5 6",
            preceded_by="//| 0 0 true\n",
            records_lost=("run run/stdlib/038_vec_node_borrows.ft ",),
        )
        self.probe("lang/run/stdlib/049_strmap_keys_borrowed.ft", "//| owned sub")
        self.probe("lang/run/stdlib/059_io_slot_reuse.ft", "//| true 6 second")

    def test_accepted_output(self):
        readme = "ownership_proof/programs/README.md"
        self.probe(readme, "sum=394", "sum=395")
        self.probe(readme, "accepted programs exit 0", "accepted programs exit 1")

    def test_script_cases(self):
        self.probe("ir_flags_test.py", 'self.assertEqual(counts["global words"], 1)', "pass")
        self.probe("highlight_test.py", "self.check_directory(OWNERSHIP_REGROW_DIR)", "pass")
        self.probe("highlight_test.py", "    OWNERSHIP_PROOF_DIR,\n")

    def test_multiline_constant(self):
        self.probe(
            "fort/driver_library_test.ft",
            r"del(*out);\n    *out = new(i32);",
            "del(*out);",
            records_lost=(
                "driver-source ",
                "group-input test/fort/driver_library_test.ft FIXED_CELL ",
            ),
        )

    def test_language_programs(self):
        self.probe(
            "lang/programs/hashmap.ft",
            "    del(m->slots);",
            preceded_by="fn map_init(map mut* m, u64 cap) void {\n",
            records_lost=("program programs/hashmap.ft ",),
        )
        self.probe("lang/programs/expr_eval.ft", "//| 1 + 2 * 3 => (1 + (2 * 3)) = 7")

    def test_direct_predicates(self):
        self.probe("fort/fir_rvalue_test.ft", "    other_forms_do_not_own();")
        self.probe("fort/fir_statement_test.ft", " && fir.operand_moves(o)")

    def test_python_controls(self):
        self.probe("leak_sites_test.py", "self.assertEqual(names, CONTROL_SITES)", "pass")
        self.probe(
            "fir_run_rules_test.py",
            "self.assertFalse(self.holds(got, want._replace(returncode=0)))",
            "pass",
        )

    def test_python_call_and_summary(self):
        self.probe(
            "library/cache_test.py",
            "        check_summary_edit(rig)",
            records_lost=(
                "script-source ",
                "script-call test/library/cache_test.py check_summary_edit",
            ),
        )
        self.probe(
            "library/cache_test.py",
            '(artifact / "summaries" / "ownership").read_bytes() != summaries',
            "False",
            records_lost=(
                "script-source ",
                "script-case test/library/cache_test.py check_body_edit ",
            ),
        )

    def test_argument_storage(self):
        self.probe("fir/run/009_args_init_again.fir", r'//| stdout "1 0 0\x0A"')
        self.probe(
            "fort/gen_function_test.ft", "    the_c_main_calls_a_main_that_takes_no_argument();"
        )
        self.probe("fort/fir_llvm_call_test.ft", "    the_module_writes_the_c_main();")

    def test_input_of_a_panic_suite(self):
        self.probe(
            "fort/support/types_env.ft",
            "types.type_span(&e->tt, i32t, true, true)",
            "types.type_span(&e->tt, i32t, true, false)",
            siblings=("fort/types_owning_query_panic_test.ft",),
            records_lost=("support-source test/fort/support/types_env.ft ",),
        )

    def test_other_interpreter_groups(self):
        source = "fort/fir/interpreter_source_test.ft"
        self.probe(
            source,
            'run_env.expect_line(run_env.run_in(e, m, "count", a60[..1]), "return u64 2");',
            records_lost=("runtime-case interpreter_source_test.ft checks ",),
        )
        self.probe(
            source,
            '"    del(b);"',
            '"    del(null);"',
            preceded_by='"    u64 n = libc.strlen(cast(&b[0], char*)); // no NUL",\n    ',
            records_lost=(f"group-input test/{source} EXTERNS ",),
        )

    def test_builtin_with_a_local_shadow(self):
        self.probe(
            "lang/run/builtins/018_regrow_shadowed_by_a_local.ft", "regrow(move(s), 2)", "move(s)"
        )
        self.probe(
            "lang/run/builtins/019_regrow_shadowed_by_a_function.ft",
            "//| 7",
            "//| 8",
            unrelated=True,
        )

    def test_callback_inputs(self):
        source = "fort/fir_llvm_copy_test.ft"
        for case in ("a_held_place_and_a_held_slot", "a_held_temporary_gets_no_second_slot"):
            self.probe(source, f"    with_holds({case});", records_lost=("callback ",))
        self.probe(source, "let _3 (x): pair;", "let _3 (y): pair;", records_lost=("group-input ",))
        prelude = 'string[4] PRELUDE = {\n    "struct pair {",\n    "    i32 a;"'
        self.probe(
            source,
            prelude,
            prelude.replace("i32 a;", "i32 c;"),
            records_lost=("group-input test/fort/fir_llvm_copy_test.ft PRELUDE ",),
        )

    def test_driver_via_support(self):
        self.probe(
            "fort/driver_lifetime_index_test.ft",
            "    assert(lifetime.measure_rounds(indexed[0..3], INDEX_ROUNDS) < lifetime.BOUND);",
            siblings=("fort/support/lifetime.ft",),
            records_lost=("driver-source ",),
        )

    def test_heap_probes(self):
        self.probe(
            "fort/types_table_test.ft",
            "    assert(moved(live_at[0], live_at[1], live_at[2]) < LEAK_BOUND);",
            records_lost=("driver-source ",),
        )
        self.probe(
            "lsp/lsp_docs_test.ft",
            "    assert(live_moved < BOUND);",
            records_lost=("driver-source ",),
        )

    def test_emptiability(self):
        self.probe(
            "fort/check_expr_test.ft",
            "    check_env.run(an_immutable_indirection_is_not_emptiable);",
            records_lost=("activate ",),
        )
        for case in ("both_bits", "rvalue"):
            self.probe(
                f"fort/check_empty_of_{case}_panic_test.ft",
                "panic: check.empty_of",
                "panic: wrong",
                records_lost=("panic ",),
            )

    def test_moved_values(self):
        self.probe("lang/run/operators/017_ternary_aggregates.ft", "big.data.len", "0")
        for case in ("028_store_padding", "029_store_padding_o0", "030_store_padding_o2"):
            self.probe(
                f"lang/run/structs/{case}.ft",
                'move(keep);\n    print(first_word(&keep), " ");',
                'move(keep);\n    print(0, " ");',
            )

    def test_hidden_owner(self):
        self.probe(
            "lang/fail/casts/017_mut_cast_hides_a_field.stderr",
            "hides the pointer u64* own",
            "hides the pointer u64*",
            preceded_by=":42:19: error: cannot cast holder mut* to void mut*: a 'mut' cast ",
            siblings=("lang/fail/casts/017_mut_cast_hides_a_field.ft",),
            records_lost=("golden fail/casts/017_mut_cast_hides_a_field.ft 00 ",),
        )
        self.assertIsNone(inventory.OWNER_ERROR.search("expected u8*, got u8* own"))

    def test_argument_identity(self):
        self.probe("lang/run/stdlib/071_rt_args.ft", "mine[i].ptr == argv[i].ptr", "true")
        self.probe("lang/run/stdlib/019_sys_args_env.ft", "sys.args().ptr == from_sys.ptr", "true")

    def test_qualifier_in_name(self):
        self.probe(
            "fort/fir_verify_test.ft",
            "    types_agree_after_mut_and_own_are_removed();",
            records_lost=("activate ",),
        )

    def test_checkout_location(self):
        with tempfile.TemporaryDirectory() as directory:
            rows = []
            for parent in ("plain", "library"):
                checkout = Path(directory) / parent / "checkout"
                suite = Path("test/fort/fir_operand_test.ft")
                path = checkout / suite
                path.parent.mkdir(parents=True)
                path.write_bytes((inventory.ROOT / suite).read_bytes())
                with patch.object(inventory, "ROOT", checkout):
                    rows.append(sorted(inventory.module_tests()))
            self.assertTrue(rows[0])
            self.assertEqual(*rows)

    def test_source_coverage(self):
        # The input sets also apply to new suites and helpers.
        rows = [*inventory.module_tests(), *inventory.other_checks()]

        def paths(*kinds):
            return {row.split()[1] for row in rows if row.split()[0] in kinds}

        self.assertEqual(paths("script"), paths("script-source"))
        self.assertEqual(paths("support"), paths("support-source"))
        inputs = paths("suite", "activate", "group-input", "support", "driver-source")
        complete = paths("suite", "driver-source", "support-source")
        for family in ("fort", "lsp"):
            for suite in (inventory.ROOT / "test" / family).rglob("*_test.ft"):
                text = suite.read_text()
                if "heap.live_view(" in text or "lifetime.measure" in text:
                    self.assertIn(suite.relative_to(inventory.ROOT).as_posix(), complete)
        for name in inputs:
            path = inventory.ROOT / name
            text = path.read_text()
            imports = inventory.IMPORT.findall(text)
            for module in imports:
                support = f"test/fort/support/{module}.ft"
                if (inventory.ROOT / support).is_file():
                    self.assertIn(support, inputs, name)
            if "fort.driver" in imports or "library" in Path(name).parts:
                self.assertIn(name, complete)

    def test_unrelated_changes(self):
        self.probe(
            "fort/fir/interpreter_test.ft", "fn main.add_i8", "fn main.other", unrelated=True
        )
        self.probe(
            "fort/fir/interpreter_test.ft",
            "return i8 -128",
            "return i8 0",
            preceded_by='"main.add_i8", a1[..2]), "',
            unrelated=True,
        )
        self.probe(
            "fort/fir_operand_test.ft", "    a_copy_has_the_type_of_its_place();", unrelated=True
        )


if __name__ == "__main__":
    unittest.main()
