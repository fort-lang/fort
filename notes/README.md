# notes: the index

This directory holds the project's engineering knowledge. `spec/` holds the language
specification; start there, at `spec/project-overview.md`.

`AGENTS.md` in the repository root holds the process rules and the routing table that says which
file below takes a new fact. Read that table before you write a fact anywhere.

## Normative

`spec/decisions.md` and `spec/grammar.md` win over every other file, including this one and the
code (D1.2).

| file | holds |
|---|---|
| `spec/decisions.md` | the numbered decision log, `Dn.m`; every rule of fort is settled here |
| `spec/grammar.md` | the grammar of fort v1 |

## The specification

The files below stand in `spec/`. Each one implements the decisions it cites and loses to
`spec/decisions.md` and `spec/grammar.md`.

| file | holds |
|---|---|
| `spec/project-overview.md` | what fort is, the phases, and the reading order |
| `spec/core-language.md` | statements, expressions, functions, and the core syntax |
| `spec/type-system.md` | types, mutability, conversions and constants |
| `spec/memory-model.md` | where values live, ownership, pointers, spans and the run-time checks |
| `spec/ownership-proof.md` | the operation model for static ownership proof (D17.22) |
| `spec/module-system.md` | modules, imports, name resolution and the C foreign function interface |
| `spec/stdlib.md` | the standard library |
| `spec/toolchain.md` | the command line, the build pipeline, diagnostics, the runtime, codegen |
| `spec/fir.md` | FIR, the representation between the checker and the LLVM IR text (D19.8) |

## Designs

A design in `spec/` proposes rules and has no force until its decisions land. The user rules on its
open questions first.

| file | holds |
|---|---|
| `spec/ownership-design.md` | ownership checks: an oracle, a coarse analysis on FIR, refinements |

## Engineering knowledge

These four files describe the machine, the tests, the compiler and the conventions. They describe
the implementation; a difference between one of them and the code is a bug in one of the two.

| file | holds |
|---|---|
| `environment.md` | the VM, `tools/vm`, the shared folder, the cross toolchain, the build |
| `testing.md` | the merge gate, each test corpus, how to write a test, what a test cannot see |
| `compiler.md` | the invariant of each pass, the port to fort, the census of undefined states |
| `style.md` | comments, C and fort conventions, markdown, shell, commit messages |

T-098 created `environment.md`, `testing.md`, `compiler.md` and `style.md`; T-099 moved the text
of the `## Environment`, `## Build and test` and `## Technical Standards` sections of `AGENTS.md`
into them, and moved the nine specification files into `spec/`. `style.md` 1, the comment policy,
is in force now and T-103 lints it.

## Retrospectives

[The ownership wave](ownership-retrospective.md) records why the ownership work of 2026-10-02 to
2026-10-18 failed, in 8 measured points, and the rules for the next design.
