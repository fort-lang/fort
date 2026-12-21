# Static ownership proof

**Status: Superseded (2026-12-21).** D17.22 and this document are superseded after the un-wired
Wave 3 proof engine was reverted (`fc0587c05`). The active static analysis specification lives in
`spec/decisions.md` (D5.1, D5.9, D6.7 to D6.9, D10.5 to D10.7, D17.9 to D17.14, D17.20 to D17.22,
D19.8), `spec/memory-model.md`, `spec/type-system.md`, `spec/fir.md`, and `spec/toolchain.md`.
The historical text below stays as a record only.

D17.22 gave the superseded rule. This document specified the inputs and obligations of the proof.
It did not specify a language extension or a new runtime representation.

## 1. State

Each instance of a local, global, or allocation has a storage identity. A frame that runs twice
creates two sets of local identities. A proof never derives identity from address bits.

A *slot* is a typed part of one storage instance. It has a storage identity and a position in
that storage. A field or array projection can select a slot. An indirect place uses the storage
identity in its reference. Two paths that select the same identity and position select one slot.
The slot of a span header and the storage that the span designates are separate.

An allocation starts live. Its owner is a slot or a temporary value in transit. A move changes
that location. An owner inside an allocation creates an owning edge from its container. These
edges form a forest. A borrowed edge has no release obligation and imposes no acyclicity rule.
A release ends one allocation identity. Storage end retires a local identity. A later allocation
or local cannot revive a retired identity.

A data borrow is empty or names a source identity and a permitted byte window. A source can be local
storage, global storage, an allocation, a static literal, or trusted foreign storage. A copy
keeps the source and window. Fixed arrays and structs contain typed slots. Their borrowed leaves
keep independent sources. Zero initialization creates empty reference slots. A function pointer
is empty or names a code target. It gives no right to access data storage.

## 2. Operations

Trace operations in evaluation order. Include implicit loads, result writes, temporary ends, and
deferred operations. Check an access to a containing object before loading a reference from it.
Check the loaded reference separately before accessing the storage that it designates.

- **Allocate.** Create one fresh live allocation with initialized storage. Give its owner to the
  result. The allocation can have zero accessible bytes.
- **Select a place.** Prove each required access to its base. Evaluate each index at its specified
  position. Preserve its value for that selection.
- **Read or copy.** For an access through a reference, prove the source live. Prove that the
  access stays inside its current window. For a copied borrow, prove its source live if it has
  one. Preserve its origin in the result. An owning leaf cannot be copied.
- **Lend, slice, or cast.** Preserve provenance. A slice can narrow its window. A cast cannot
  enlarge that window, add ownership, or create foreign trust. A null test and a read of an
  available header's length do not access its designated storage.
- **Store.** Select the destination before evaluating the right side (D6.3). Before the write,
  prove that the selected destination is still live and that each old owner is empty. A store
  does not read a replaced borrow.
- **Move.** Read the source value and empty its owning slots once. Install its owned allocations
  at the destination with the same identities. Prove that the new owner is outside the subtree it
  receives.
- **Release.** Select the owning slot. If it is empty, leave it empty. Otherwise prove that the
  slot owns a live allocation and that the allocation holds no owned children. Empty the slot and
  retire the allocation.
- **End storage.** Prove that the ending storage has no remaining owning leaf. Retire its identity.

For a write to a reference slot, prove the selected storage and slot for each reaching
alternative. Two aliases to the same slot share the update. Two different execution alternatives
can choose different slots. A symbolic index can name one slot if the proof establishes its value
for the update as an expression over the current state. It can name the same slot later only if
the proof establishes equality of the selected indices and storage. A type match alone cannot
prove identity or disjointness. Apply the same rule to owner-slot writes by `move` and `del`.

An aggregate operation applies the leaf obligations in source order. It includes every reference
leaf of the selected subobject. Evaluate the sources and apply replacements in the order that
the source form specifies. A destructive operation must neither duplicate nor discard any owner
in transit. A held address never exempts the final store from its access obligations.
Model special primitives by their source-defined effects. For example, `regrow` retires the old
allocation after transferring its owning elements. It does not change the source of an old view.

Keep offset, byte window, alignment, and source liveness as separate facts. Prove a typed access
with the access width and alignment of that operation. An empty span has no accessible element.
A one-past pointer has no accessible byte in its window. An ordinary bounds check can establish
a range fact on the edge where it passes. It does not establish source liveness.

A raw operation on fort storage must prove its original source, required access range, and
alignment. A store that writes non-reference data must also prove that its bytes do not overlap
reference slots. This includes a scalar store through a cast. The original storage layout applies
through type erasure. Use a typed operation to copy a reference value. An integer conversion
cannot supply storage provenance on its own.

## 3. Calls and boundaries

Use a checked fort body to infer caller requirements and results. A summary case states its input
conditions, reference identities, write footprint, and outcome. It names the new contents and
ownership facts for affected storage. It describes each returned or retained reference's source.
An unmodified location keeps its facts only if the case proves that it is outside the footprint.

Bind argument values and their designated storage separately. Keep callee parameter slots distinct
from both. Include globals and the actual result destination when determining which places alias.
For a given input case, prove the callee's operations in order under that case's alias conditions.
The caller must establish the conditions before applying the case. Apply the resulting facts
together, with one update for each affected slot. A borrowed result from one of two inputs keeps
the origin for each applicable case. An indirect call needs a proof for each possible fort target.

On normal return, apply deferred effects in their specified order. Prove that returned borrows and
borrows retained by the call in outward storage have live sources. None can designate a local in
the ending frame. Account for borrows inside returned or retained aggregates and owned subtrees.
An unchanged slot that contains a dead borrow keeps that fact. A subsequent use still needs proof.
An owner passed to a callee or returned to a caller changes location once. A temporary that holds
the owner in transit is subject to the same obligation as an owning slot.

At normal process exit, after runtime cleanup, check the executable's globals and active fort
frames. The emitted entry and `std.rt.exit` call `std.rt.shutdown` at their normal exit boundary.
Shutdown flushes output, then releases the runtime's owning argument header. No remaining fort
allocation can require release. Proved abort ends the path without a cleanup obligation. A
possible normal exit still requires cleanup when the call cannot return to its caller. An
unresolved outcome supplies no evidence that a continuation is unreachable.

A library summary describes its global state at each call. It can retain owners after a call.
Its explicit cleanup must empty the owning globals from the supported library states. A foreign
host must follow that protocol and satisfy the inferred requirements of its fort calls.
For a precompiled fort library (D9.11), require a checked summary bound to its code, interface, and
build configuration. An interface without bodies and an unchecked summary supply no proof. A
source-only implementation reports incomplete proof for such an import. It does not treat the
import as `extern`.

Foreign calls use D9.8 and D17.13. The proof checks the known fort arguments. Apply each declared
owner transfer at the boundary. A live owning result creates an obligation under the foreign
uniqueness premise. A borrowed result without a known fort origin relies on foreign validity.
The foreign premise covers hidden retention, aliases, writes, releases, and reentrant callbacks.
Foreign code must preserve fort facts the proof relies on after the call. For example, a hidden
foreign alias of a fort allocation must remain valid wherever fort uses it. A foreign call does
not revive a known dead fort source. Missing foreign bodies never require fort summaries.
The foreign premise excludes hidden normal process termination. Check the normal exit obligation
at each known normal termination boundary, including a call of the C `exit` function. The absence
of a caller return alone proves neither abort nor cleanup.

## 4. Proof and diagnostics

An inference pass proposes entry facts, edge facts, and summaries. A separate checker validates
the proposals. It checks that the entry facts follow from the inputs and that each applicable
edge establishes its destination facts. At an operation it checks all applicable alternatives.
A join can forget a fact. It cannot forget a possible allocation obligation or revive a source.

A loop invariant must hold at entry and remain true across each back edge. Check all loop exits,
including zero iterations. A recursive component can use candidate summaries as induction
hypotheses. Check all bodies before publishing any candidate. The hypotheses cannot establish
termination or absence of normal return. Unsupported heap shapes can give incomplete proof.

The compiler validates the correspondence between proof operations and the checked program. An
operation that can affect an obligation and has no model prevents proof. Work or precision limits
cannot convert that result into success. On a validated reaching path with a violation, report
the failing operation and its source or owner history. Otherwise report the missing proof at the
first operation that requires it. Keep the diagnostic tied to fort source positions.
