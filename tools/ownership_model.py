#!/usr/bin/env python3
"""Execute a typed ownership program with concrete storage and allocation identities.

This module uses no compiler code. It models typed leaves, rather than bytes or FIR.
Build a Program from Layout, Function, Block, and Slot values. Call run(program).
The test suite gives complete examples, including calls and projected fields.

A layout lists its scalar and reference leaves. A path selects a leaf or a record.
An array layout names its element layout and length. Element width gives its byte stride.
SpanValue offsets count bytes from the start of the source array. Its stop offset is exclusive.
Span creates or narrows a borrowed window. Index selects a typed element within that window.
Local and Global select fixed storage. Deref follows the reference value at execution time.
Store holds its destination before it evaluates its operand. Copy preserves its source.
Move clears its source. Lend keeps the allocation identity without its ownership.
Address borrows fixed storage. Allocate creates a fresh heap identity in an empty owner.
Release ends that identity. It does nothing when its owner is empty.
Live starts a fresh zeroed instance of a scoped local. Dead checks its owners and ends it.
Other locals and parameters keep their storage for the call.
Regrow moves its source before it evaluates its count. Its result uses a registered array layout.
It moves typed elements into fresh storage and empties old owner leaves before release (D12.2).
Allocation history records owners in slots or in transit. A missing location means transit.
Release history keeps the retired storage contents. It also names the release operation.

Call holds its destination before it evaluates arguments from left to right.
Store and Call check the held destination again before they install the value.
Function results are void or a complete typed layout, including aggregate and zero-leaf layouts.
Call checks the result layout before it evaluates arguments or enters the callee.
An Edge executes its operations before it enters its target block. These operations can
represent deferred work. Abort ends the run without cleanup checks.
ProcessExit checks all live storage after runtime cleanup. It does not run pending frame cleanup.

Normal exit checks owners and escaping frame borrows. It also checks all live allocations.
Return validates outward reference slots that the call or its nested calls change.
It also validates borrowed leaves in returned and retained owned subtrees.
It checks result provenance before the result store and retained state after that store.
Result records the first failure, its site, observations, and allocation identities.
Unsupported input and exhausted fuel cannot produce a normal outcome.
Raw bytes, extern calls, symbolic inference, and FIR integration are outside this API.
Span headers retain byte windows separately from their source storage.
Index checks bounds before it checks source liveness. Length reads only the available header.
Programs sequence calls before Index or Span to model explicit index and bound effects.
"""

from dataclasses import dataclass, field, replace
from enum import Enum


Path = tuple[str | int, ...]


class Kind(Enum):
    SCALAR = "scalar"
    OWNER = "owner"
    BORROW = "borrow"
    SPAN = "span"


class Region(Enum):
    FRAME = "frame"
    GLOBAL = "global"
    HEAP = "heap"


class Status(Enum):
    NORMAL = "normal"
    ABORT = "abort"
    VIOLATION = "violation"
    INVALID = "invalid"
    UNSUPPORTED = "unsupported"
    INCONCLUSIVE = "inconclusive"


class Category(Enum):
    OVERWRITE = "overwrite"
    LEAK = "leak"
    DANGLING = "dangling-reference"
    NULL = "null-reference"
    BOUNDS = "bounds"
    ALLOC_COUNT = "negative-allocation-count"
    REGROW_COUNT = "regrow-count-below-length"
    ALLOC_SIZE = "allocation-size-overflow"
    ESCAPE = "frame-borrow-escape"
    CYCLE = "ownership-cycle"
    INVALID_RELEASE = "invalid-release"
    READ_ONLY = "read-only-storage"
    TYPE = "type-mismatch"
    PROGRAM = "invalid-program"
    UNSUPPORTED = "unsupported-operation"
    FUEL = "fuel-exhausted"


@dataclass(frozen=True)
class Leaf:
    path: Path
    kind: Kind
    target: str | None = None
    mutable: bool = False


@dataclass(frozen=True)
class Layout:
    name: str
    leaves: tuple[Leaf, ...]
    width: int = 1
    element: str | None = None
    length: int = 0


@dataclass(frozen=True)
class Slot:
    name: str
    layout: str
    writable: bool = True
    scoped: bool = False


@dataclass(frozen=True)
class Local:
    name: str
    path: Path = ()


@dataclass(frozen=True)
class Global:
    name: str
    path: Path = ()


@dataclass(frozen=True)
class Deref:
    reference: "Place"
    path: Path = ()


@dataclass(frozen=True)
class Index:
    span: "Place"
    index: "int | Place"
    path: Path = ()


Place = Local | Global | Deref | Index


@dataclass(frozen=True)
class Copy:
    source: Place


@dataclass(frozen=True)
class Move:
    source: Place


@dataclass(frozen=True)
class Lend:
    source: Place


@dataclass(frozen=True)
class Address:
    source: Place


@dataclass(frozen=True)
class Zero:
    pass


@dataclass(frozen=True)
class Literal:
    value: int | bool


@dataclass(frozen=True)
class Span:
    source: Place
    lower: int | Place = 0
    upper: int | Place | None = None


@dataclass(frozen=True)
class Length:
    source: Place


@dataclass(frozen=True)
class Regrow:
    source: Move
    count: "Operand"


Operand = Copy | Move | Lend | Address | Zero | Literal | Span | Length | Regrow


@dataclass(frozen=True)
class Store:
    destination: Place
    value: Operand


@dataclass(frozen=True)
class Allocate:
    destination: Place


@dataclass(frozen=True)
class Release:
    owner: Place


@dataclass(frozen=True)
class Read:
    source: Place


@dataclass(frozen=True)
class Call:
    function: str
    arguments: tuple[Operand, ...] = ()
    destination: Place | None = None


@dataclass(frozen=True)
class Live:
    slot: str


@dataclass(frozen=True)
class Dead:
    slot: str


Operation = Store | Allocate | Release | Read | Call | Live | Dead


@dataclass(frozen=True)
class Edge:
    target: str
    operations: tuple[Operation, ...] = ()


@dataclass(frozen=True)
class Jump:
    edge: Edge


@dataclass(frozen=True)
class Branch:
    condition: Place
    yes: Edge
    no: Edge


@dataclass(frozen=True)
class Return:
    value: Operand | None = None


@dataclass(frozen=True)
class Abort:
    pass


@dataclass(frozen=True)
class ProcessExit:
    pass


Terminator = Jump | Branch | Return | Abort | ProcessExit


@dataclass(frozen=True)
class Block:
    name: str
    operations: tuple[Operation, ...]
    terminator: Terminator


@dataclass(frozen=True)
class Function:
    name: str
    blocks: tuple[Block, ...]
    parameters: tuple[Slot, ...] = ()
    locals: tuple[Slot, ...] = ()
    result: str | None = None
    entry: str = "entry"


@dataclass(frozen=True)
class Program:
    layouts: tuple[Layout, ...]
    functions: tuple[Function, ...]
    globals: tuple[Slot, ...] = ()
    entry: str = "main"


@dataclass(frozen=True)
class Target:
    region: Region
    identity: int
    slot: str = ""
    path: Path = ()
    instance: int = 0

    def storage_key(self):
        return (self.region, self.identity, self.slot, self.instance)


@dataclass(frozen=True)
class OwnerValue:
    target: Target | None = None


@dataclass(frozen=True)
class BorrowValue:
    target: Target | None = None


@dataclass(frozen=True)
class SpanValue:
    target: Target | None = None
    start: int = 0
    stop: int = 0


Atom = int | bool | OwnerValue | BorrowValue | SpanValue


@dataclass(frozen=True)
class Site:
    function: str
    block: str
    operation: int


@dataclass(frozen=True)
class Failure:
    category: Category
    site: Site | None
    detail: str


@dataclass(frozen=True)
class Observation:
    site: Site
    leaves: tuple[tuple[Path, Atom], ...]


@dataclass(frozen=True)
class Allocation:
    identity: int
    layout: str
    live: bool


@dataclass(frozen=True)
class OwnershipEvent:
    action: str
    allocation: int
    site: Site
    source: Target | None = None
    destination: Target | None = None
    contents: tuple[tuple[Path, Atom], ...] = ()


@dataclass(frozen=True)
class Result:
    status: Status
    failure: Failure | None
    steps: int
    observations: tuple[Observation, ...]
    allocations: tuple[Allocation, ...]
    history: tuple[OwnershipEvent, ...] = ()


@dataclass
class _Storage:
    target: Target
    layout: str
    leaves: dict[Path, Leaf]
    values: dict[Path, Atom]
    writable: bool = True
    live: bool = True


@dataclass
class _Access:
    storage: _Storage
    path: Path
    writable: bool
    can_empty: bool

    def target(self):
        base = self.storage.target
        return Target(base.region, base.identity, base.slot, self.path, base.instance)


@dataclass
class _Value:
    leaves: dict[Path, Leaf]
    values: dict[Path, Atom]


@dataclass
class _Frame:
    identity: int
    function: Function
    slots: dict[str, _Storage]
    destination: _Access | None
    block: str = ""
    operations: tuple[Operation, ...] = ()
    position: int = 0
    terminator: Terminator | None = None
    edge_target: str | None = None
    writes: set[Target] = field(default_factory=set)
    call_site: Site | None = None


class _Stop(Exception):
    def __init__(self, status, category, detail):
        self.status = status
        self.category = category
        self.detail = detail


def _stop(category, detail, status=Status.VIOLATION):
    raise _Stop(status, category, detail)


def _invalid(detail, category=Category.PROGRAM):
    _stop(category, detail, Status.INVALID)


def _unsupported(value):
    _stop(Category.UNSUPPORTED, type(value).__name__, Status.UNSUPPORTED)


def _zero(leaf):
    if leaf.kind is Kind.OWNER:
        return OwnerValue()
    if leaf.kind is Kind.BORROW:
        return BorrowValue()
    if leaf.kind is Kind.SPAN:
        return SpanValue()
    return 0


class _Machine:
    def __init__(self, program, fuel):
        self.program = program
        self.fuel = fuel
        self.steps = 0
        self.site = None
        self.layouts = {}
        self.functions = {}
        self.storage = {}
        self.frames = []
        self.observations = []
        self.history = []
        self.next_frame = 1
        self.next_allocation = 1
        self.next_local = 1

    def validate(self):
        if not isinstance(self.program, Program):
            _unsupported(self.program)
        if type(self.fuel) is not int or self.fuel < 0:
            _invalid("fuel must be a nonnegative integer")
        self.layouts = self._index(self.program.layouts)
        self.functions = self._index(self.program.functions)
        for layout in self.layouts.values():
            paths = []
            for leaf in layout.leaves:
                self._path(leaf.path)
                if not isinstance(leaf.kind, Kind):
                    _unsupported(leaf.kind)
                if any(p[: len(leaf.path)] == leaf.path or leaf.path[: len(p)] == p for p in paths):
                    _invalid("layout leaves overlap")
                paths.append(leaf.path)
                if leaf.kind is Kind.SCALAR:
                    if leaf.target is not None or leaf.mutable:
                        _invalid("a scalar leaf has reference qualifiers")
                elif leaf.target not in self.layouts:
                    _invalid("a reference has no target layout")
        for layout in self.layouts.values():
            if type(layout.width) is not int or layout.width <= 0:
                _invalid("layout width must be a positive integer")
            if type(layout.length) is not int or layout.length < 0:
                _invalid("array length must be a nonnegative integer")
            if layout.element is None:
                if layout.length:
                    _invalid("array length needs an element layout")
            else:
                if layout.element not in self.layouts:
                    _invalid("array element layout is absent")
                element = self.layouts[layout.element]
                if element.element is not None:
                    _stop(Category.UNSUPPORTED, "nested array layouts", Status.UNSUPPORTED)
                leaves = tuple(
                    Leaf((index,) + leaf.path, leaf.kind, leaf.target, leaf.mutable)
                    for index in range(layout.length)
                    for leaf in element.leaves
                )
                if layout.leaves != leaves:
                    _invalid("array leaves differ from the element layout")
        self._slots(self.program.globals)
        if any(slot.scoped for slot in self.program.globals):
            _invalid("global storage starts with the program")
        if self.program.entry not in self.functions:
            _invalid("entry function is absent")
        if self.functions[self.program.entry].parameters:
            _invalid("entry function has parameters")
        for function in self.functions.values():
            self._slots(function.parameters + function.locals)
            if any(slot.scoped for slot in function.parameters):
                _invalid("parameter storage starts with the call")
            if function.result is not None and function.result not in self.layouts:
                _invalid("result layout is absent")
            blocks = self._index(function.blocks)
            if function.entry not in blocks:
                _invalid("entry block is absent")
            for block in blocks.values():
                self._operations(block.operations)
                term = block.terminator
                if isinstance(term, Jump):
                    edges = (term.edge,)
                elif isinstance(term, Branch):
                    edges = (term.yes, term.no)
                elif isinstance(term, (Return, Abort, ProcessExit)):
                    edges = ()
                else:
                    _unsupported(term)
                if isinstance(term, Branch):
                    self._place(term.condition)
                if isinstance(term, Return) and term.value is not None:
                    self._operand(term.value)
                for edge in edges:
                    if edge.target not in blocks:
                        _invalid("edge target is absent")
                    self._operations(edge.operations)

    @staticmethod
    def _index(items):
        result = {}
        for item in items:
            if not item.name or item.name in result:
                _invalid("names must be nonempty and distinct")
            result[item.name] = item
        return result

    def _slots(self, slots):
        for slot in self._index(slots).values():
            if slot.layout not in self.layouts:
                _invalid("slot layout is absent")
            if type(slot.scoped) is not bool:
                _invalid("scoped must be a boolean")

    def _operations(self, operations):
        for operation in operations:
            if not isinstance(operation, (Store, Allocate, Release, Read, Call, Live, Dead)):
                _unsupported(operation)
            if isinstance(operation, (Live, Dead)) and (
                    type(operation.slot) is not str or not operation.slot):
                _invalid("scope operation needs a local name")
            if isinstance(operation, Call) and operation.function not in self.functions:
                _invalid("callee is absent")
            if isinstance(operation, Store):
                self._place(operation.destination)
                self._operand(operation.value)
            elif isinstance(operation, Allocate):
                self._place(operation.destination)
            elif isinstance(operation, Release):
                self._place(operation.owner)
            elif isinstance(operation, Read):
                self._place(operation.source)
            elif isinstance(operation, Call):
                for operand in operation.arguments:
                    self._operand(operand)
                if operation.destination is not None:
                    self._place(operation.destination)

    def _place(self, place):
        if not isinstance(place, (Local, Global, Deref, Index)):
            _unsupported(place)
        self._path(place.path)
        if isinstance(place, Deref):
            self._place(place.reference)
        elif isinstance(place, Index):
            self._place(place.span)
            self._bound(place.index)

    def _operand(self, operand):
        if isinstance(operand, (Copy, Move, Lend, Address)):
            self._place(operand.source)
        elif isinstance(operand, (Span, Length)):
            self._place(operand.source)
            if isinstance(operand, Span):
                self._bound(operand.lower)
                if operand.upper is not None:
                    self._bound(operand.upper)
        elif isinstance(operand, Regrow):
            if not isinstance(operand.source, Move):
                _invalid("regrow source needs a move", Category.TYPE)
            self._operand(operand.source)
            self._operand(operand.count)
        elif not isinstance(operand, (Zero, Literal)):
            _unsupported(operand)

    def _bound(self, bound):
        if type(bound) is not int:
            self._place(bound)

    @staticmethod
    def _path(path):
        if not isinstance(path, tuple) or any(
            not ((type(p) is str and p) or (type(p) is int and p >= 0)) for p in path
        ):
            _invalid("a path needs nonempty names or nonnegative indices")

    def _make_storage(self, target, layout, writable=True):
        leaves = {leaf.path: leaf for leaf in self.layouts[layout].leaves}
        storage = _Storage(target, layout, leaves,
                           {path: _zero(leaf) for path, leaf in leaves.items()}, writable)
        self.storage[target.storage_key()] = storage
        return storage

    def _select(self, leaves, prefix):
        self._path(prefix)
        selected = {
            path[len(prefix) :]: Leaf(path[len(prefix) :], leaf.kind, leaf.target, leaf.mutable)
            for path, leaf in leaves.items()
            if path[: len(prefix)] == prefix
        }
        if not selected and (prefix or leaves):
            _invalid("projection is absent")
        return selected

    def _schema(self, access):
        layout = self.layouts[access.storage.layout]
        if (
            layout.element is not None
            and len(access.path) == 1
            and type(access.path[0]) is int
            and 0 <= access.path[0] < layout.length
            and not self.layouts[layout.element].leaves
        ):
            return {}
        return self._select(access.storage.leaves, access.path)

    def _target(self, target):
        storage = self.storage.get(target.storage_key())
        if storage is None or not storage.live:
            detail = f"reference target is not live: {target!r}"
            releases = [
                event
                for event in self.history
                if event.action == "release"
                and event.allocation == target.identity
                and target.region is Region.HEAP
            ]
            if releases:
                detail += f"; release at {releases[-1].site!r}"
            _stop(Category.DANGLING, detail)
        access = _Access(storage, target.path, storage.writable, storage.writable)
        self._schema(access)
        return access

    def _resolve(self, place):
        if isinstance(place, Local):
            storage = self.frames[-1].slots.get(place.name)
            if storage is None:
                _invalid("local slot is absent")
            access = _Access(storage, place.path, storage.writable, True)
        elif isinstance(place, Global):
            storage = self.storage.get(Target(Region.GLOBAL, 0, place.name).storage_key())
            if storage is None:
                _invalid("global slot is absent")
            access = _Access(storage, place.path, storage.writable, storage.writable)
        elif isinstance(place, Deref):
            reference = self._load(self._resolve(place.reference))
            leaf, atom = self._reference(reference)
            if atom.target is None:
                _stop(Category.NULL, "dereference needs a nonzero reference")
            access = self._target(atom.target)
            access.path += place.path
            access.writable = access.writable and leaf.mutable
            access.can_empty = access.writable
        elif isinstance(place, Index):
            header = self._resolve(place.span)
            index = self._integer(place.index)
            leaf, atom, width = self._span_header(header)
            self._bounds(index, index + 1, (atom.stop - atom.start) // width)
            if atom.target is None:
                _stop(Category.NULL, "index needs a nonzero source")
            access = self._target(atom.target)
            access.path += (atom.start // width + index,) + place.path
            access.writable = access.writable and leaf.mutable
            header_layout = self.layouts[header.storage.layout]
            direct_array = not header.path and header_layout.element is not None
            access.can_empty = header.can_empty if direct_array else access.writable
        else:
            _unsupported(place)
        if not access.storage.live:
            _stop(Category.DANGLING, "place storage is not live")
        self._schema(access)
        return access

    @staticmethod
    def _reference(value):
        if set(value.leaves) != {()} or value.leaves[()].kind not in (Kind.OWNER, Kind.BORROW):
            _invalid("operation needs one reference leaf", Category.TYPE)
        return value.leaves[()], value.values[()]

    def _load(self, access, *, check_references=True):
        leaves = self._schema(access)
        values = {path: access.storage.values[access.path + path] for path in leaves}
        value = _Value(leaves, values)
        if check_references:
            self._check_value(value)
        return value

    def _check_value(self, value):
        for path, leaf in value.leaves.items():
            atom = value.values[path]
            if leaf.kind is Kind.SCALAR or atom.target is None:
                continue
            access = self._target(atom.target)
            if leaf.kind is Kind.SPAN:
                self._span_window(leaf, atom, access)
                continue
            expected = {part.path: part for part in self.layouts[leaf.target].leaves}
            if self._schema(access) != expected:
                _invalid("reference target layout differs", Category.TYPE)
            if leaf.kind is Kind.OWNER and (
                atom.target.region is not Region.HEAP or atom.target.path
            ):
                _stop(Category.INVALID_RELEASE, "owner does not name an allocation start")

    def _integer(self, bound):
        if type(bound) is int:
            return bound
        value = self._load(self._resolve(bound))
        if set(value.leaves) != {()} or value.leaves[()].kind is not Kind.SCALAR:
            _invalid("bound needs one scalar leaf", Category.TYPE)
        atom = value.values[()]
        if type(atom) is not int:
            _invalid("bound needs an integer", Category.TYPE)
        return atom

    @staticmethod
    def _bounds(lower, upper, length):
        if not 0 <= lower <= upper <= length:
            _stop(Category.BOUNDS, "access is outside the span window")

    def _span_window(self, leaf, atom, access):
        array = self.layouts[access.storage.layout]
        if access.path or array.element != leaf.target:
            _invalid("span source needs its array layout", Category.TYPE)
        width = self.layouts[leaf.target].width
        if (
            atom.start % width
            or atom.stop % width
            or not 0 <= atom.start <= atom.stop <= array.length * width
        ):
            _invalid("span byte window differs from its source", Category.TYPE)
        return width

    def _span_header(self, access):
        array = self.layouts[access.storage.layout]
        if not access.path and array.element is not None:
            width = self.layouts[array.element].width
            leaf = Leaf((), Kind.SPAN, array.element, access.writable)
            return leaf, SpanValue(access.target(), 0, array.length * width), width
        value = self._load(access, check_references=False)
        if set(value.leaves) != {()}:
            _invalid("span header needs one reference leaf", Category.TYPE)
        leaf, atom = value.leaves[()], value.values[()]
        if leaf.kind is Kind.SPAN:
            return leaf, atom, self.layouts[leaf.target].width
        if leaf.kind not in (Kind.OWNER, Kind.BORROW):
            _invalid("operation needs a span header", Category.TYPE)
        array = self.layouts[leaf.target]
        if array.element is None:
            _invalid("span source needs an array", Category.TYPE)
        self._check_value(value)
        width = self.layouts[array.element].width
        span = SpanValue(atom.target, 0, array.length * width if atom.target is not None else 0)
        return Leaf((), Kind.SPAN, array.element, leaf.mutable), span, width

    def _evaluate(self, operand, expected):
        if isinstance(operand, Regrow):
            return self._regrow(operand, expected)
        if isinstance(operand, Length):
            _, atom, width = self._span_header(self._resolve(operand.source))
            return self._evaluate(Literal((atom.stop - atom.start) // width), expected)
        if isinstance(operand, Span):
            source = self._resolve(operand.source)
            lower = self._integer(operand.lower)
            upper = None if operand.upper is None else self._integer(operand.upper)
            leaf, atom, width = self._span_header(source)
            length = (atom.stop - atom.start) // width
            upper = length if upper is None else upper
            self._bounds(lower, upper, length)
            if set(expected) != {()} or expected[()].kind is not Kind.SPAN:
                _invalid("slice needs a span destination", Category.TYPE)
            out = expected[()]
            if out.target != leaf.target or (out.mutable and not leaf.mutable):
                _invalid("slice type or mutability differs", Category.TYPE)
            window = SpanValue(atom.target, atom.start + lower * width, atom.start + upper * width)
            value = _Value(expected, {(): window})
            self._check_value(value)
            return value
        if isinstance(operand, Zero):
            return _Value(expected, {path: _zero(leaf) for path, leaf in expected.items()})
        if isinstance(operand, Literal):
            if type(operand.value) not in (int, bool) or len(expected) != 1 or () not in expected:
                _invalid("literal needs one scalar leaf", Category.TYPE)
            if expected[()].kind is not Kind.SCALAR:
                _invalid("literal needs a scalar destination", Category.TYPE)
            return _Value(expected, {(): operand.value})
        if isinstance(operand, (Copy, Move, Lend, Address)):
            access = self._resolve(operand.source)
        else:
            _unsupported(operand)
        if isinstance(operand, Address):
            if set(expected) != {()} or expected[()].kind is not Kind.BORROW:
                _invalid("address needs a borrow destination", Category.TYPE)
            leaf = expected[()]
            target = {part.path: part for part in self.layouts[leaf.target].leaves}
            if self._schema(access) != target or (leaf.mutable and not access.writable):
                _invalid("address type or mutability differs", Category.TYPE)
            return _Value(expected, {(): BorrowValue(access.target())})
        value = self._load(access)
        if isinstance(operand, Lend):
            leaf, atom = self._reference(value)
            if set(expected) != {()} or expected[()].kind is not Kind.BORROW:
                _invalid("lend needs a borrow destination", Category.TYPE)
            out = expected[()]
            if out.target != leaf.target or (out.mutable and not leaf.mutable):
                _invalid("lend type or mutability differs", Category.TYPE)
            return _Value(expected, {(): BorrowValue(atom.target)})
        if value.leaves != expected:
            _invalid("transfer layouts differ", Category.TYPE)
        owning = any(leaf.kind is Kind.OWNER for leaf in value.leaves.values())
        if isinstance(operand, Copy) and owning:
            _invalid("copy cannot duplicate an owner", Category.TYPE)
        if isinstance(operand, Move):
            if not owning:
                _invalid("move needs an owning value", Category.TYPE)
            if not access.can_empty:
                _stop(Category.READ_ONLY, "move needs mutable access")
            self._transfer(value, source=access.target())
            for path, leaf in value.leaves.items():
                access.storage.values[access.path + path] = _zero(leaf)
        return value

    def _transfer(self, value, *, source=None, destination=None):
        for path, leaf in value.leaves.items():
            atom = value.values[path]
            if leaf.kind is Kind.OWNER and atom.target is not None:
                before = None if source is None else replace(source, path=source.path + path)
                after = (
                    None
                    if destination is None
                    else replace(destination, path=destination.path + path)
                )
                self.history.append(
                    OwnershipEvent("transfer", atom.target.identity, self.site, before, after)
                )

    def _allocate(self, layout):
        target = Target(Region.HEAP, self.next_allocation)
        self.next_allocation += 1
        self._make_storage(target, layout)
        self.history.append(OwnershipEvent("allocate", target.identity, self.site))
        return target

    def _retire(self, storage, source=None):
        self._check_empty(storage)
        storage.live = False
        self.history.append(
            OwnershipEvent(
                "release",
                storage.target.identity,
                self.site,
                source,
                contents=tuple(storage.values.items()),
            )
        )

    def _regrow(self, operand, expected):
        source = self._resolve(operand.source.source)
        schema = self._schema(source)
        if set(schema) != {()} or schema[()].kind is not Kind.OWNER:
            _invalid("regrow needs one owning reference", Category.TYPE)
        leaf = schema[()]
        old_layout = self.layouts[leaf.target]
        if not leaf.mutable or old_layout.element is None:
            _invalid("regrow needs a mutable owned array", Category.TYPE)
        value = self._evaluate(operand.source, schema)
        old = value.values[()].target
        count_value = self._evaluate(operand.count, {(): Leaf((), Kind.SCALAR)})
        count = count_value.values[()]
        if type(count) is not int:
            _invalid("regrow count needs an integer", Category.TYPE)
        length = old_layout.length if old is not None else 0
        if count < 0:
            _stop(Category.ALLOC_COUNT, f"alloc_count {count}", Status.ABORT)
        if count < length:
            _stop(Category.REGROW_COUNT, f"regrow {count} {length}", Status.ABORT)
        width = self.layouts[old_layout.element].width
        if count * width > (1 << 64) - 1:
            _stop(Category.ALLOC_SIZE, "allocation size overflow", Status.ABORT)
        if set(expected) != {()} or expected[()].kind is not Kind.OWNER:
            _invalid("regrow needs one owning result", Category.TYPE)
        out = expected[()]
        new_layout = self.layouts[out.target]
        if (
            not out.mutable
            or new_layout.element != old_layout.element
            or new_layout.length != count
        ):
            _invalid("regrow result needs its concrete array layout", Category.TYPE)
        fresh = self._allocate(out.target)
        if old is not None:
            storage = self._target(old).storage
            for index in range(length):
                before = _Access(storage, (index,), True, True)
                element = self._load(before)
                self._transfer(element, source=before.target())
                for path, part in element.leaves.items():
                    if part.kind is Kind.OWNER:
                        storage.values[(index,) + path] = OwnerValue()
                after = _Access(self._target(fresh).storage, (index,), True, True)
                self._store(after, element)
            self._retire(storage)
        return _Value(expected, {(): OwnerValue(fresh)})

    def _store(self, destination, value):
        access = destination
        if not access.storage.live:
            _stop(Category.DANGLING, "held destination storage is not live")
        if not access.writable:
            _stop(Category.READ_ONLY, "store needs writable storage")
        if self._schema(access) != value.leaves:
            _invalid("store layouts differ", Category.TYPE)
        self._check_value(value)
        for path, leaf in value.leaves.items():
            old = access.storage.values[access.path + path]
            if leaf.kind is Kind.OWNER and old.target is not None:
                _stop(Category.OVERWRITE, "destination owner is not empty")
        if access.storage.target.region is Region.HEAP:
            self._check_cycle(access.storage.target, value)
        self._transfer(value, destination=access.target())
        for path, atom in value.values.items():
            full_path = access.path + path
            access.storage.values[full_path] = atom
            if value.leaves[path].kind in (Kind.OWNER, Kind.BORROW, Kind.SPAN):
                base = access.storage.target
                target = Target(base.region, base.identity, base.slot, full_path, base.instance)
                for frame in self.frames:
                    if base.region is not Region.FRAME or base.identity != frame.identity:
                        frame.writes.add(target)

    def _check_cycle(self, destination, value):
        pending = [
            atom.target
            for path, atom in value.values.items()
            if value.leaves[path].kind is Kind.OWNER and atom.target is not None
        ]
        seen = set()
        while pending:
            target = pending.pop()
            if target == destination:
                _stop(Category.CYCLE, "store creates an ownership cycle")
            if target in seen:
                continue
            seen.add(target)
            storage = self._target(target).storage
            pending.extend(
                atom.target
                for path, atom in storage.values.items()
                if storage.leaves[path].kind is Kind.OWNER and atom.target is not None
            )

    def _enter(self, function, arguments, destination):
        if len(arguments) != len(function.parameters):
            _invalid("call argument count differs")
        frame = _Frame(self.next_frame, function, {}, destination, call_site=self.site)
        self.next_frame += 1
        for slot in function.parameters + function.locals:
            if slot.scoped:
                continue
            target = Target(Region.FRAME, frame.identity, slot.name)
            frame.slots[slot.name] = self._make_storage(target, slot.layout, slot.writable)
        for slot, value in zip(function.parameters, arguments):
            storage = frame.slots[slot.name]
            storage.values.update(value.values)
            self._transfer(value, destination=storage.target)
        self.frames.append(frame)
        self._block(frame, function.entry)

    @staticmethod
    def _block(frame, name):
        block = next(block for block in frame.function.blocks if block.name == name)
        frame.block = block.name
        frame.operations = block.operations
        frame.position = 0
        frame.terminator = block.terminator
        frame.edge_target = None

    @staticmethod
    def _edge(frame, edge):
        frame.block += "->" + edge.target
        frame.operations = edge.operations
        frame.position = 0
        frame.edge_target = edge.target

    @staticmethod
    def _check_empty(storage):
        for path, leaf in storage.leaves.items():
            if leaf.kind is Kind.OWNER and storage.values[path].target is not None:
                atom = storage.values[path]
                _stop(
                    Category.LEAK,
                    f"storage ends with a nonempty owner at {storage.target!r}, "
                    f"leaf {path!r}, allocation {atom.target.identity}",
                )

    def _check_process_exit(self):
        for storage in self.storage.values():
            if storage.live:
                self._check_empty(storage)
        for storage in self.storage.values():
            if storage.live and storage.target.region is Region.HEAP:
                _stop(
                    Category.LEAK, f"normal exit leaves live allocation {storage.target.identity}"
                )

    def _check_return(self, frame, result):
        if result is not None:
            self._check_export(result, frame, set())
        for storage in frame.slots.values():
            self._check_empty(storage)

    def _end_frame(self, frame):
        seen = set()
        for target in sorted(frame.writes, key=lambda t: (t.region.value, t.identity, t.slot,
                                                         t.instance, repr(t.path))):
            storage = self.storage[target.storage_key()]
            if storage.live:
                value = self._load(_Access(storage, target.path, False, False))
                self._check_export(value, frame, seen)
        values = []
        for storage in self.storage.values():
            if storage.live and not (
                storage.target.region is Region.FRAME and storage.target.identity == frame.identity
            ):
                values.append(_Value(storage.leaves, storage.values))
        for value in values:
            for atom in value.values.values():
                if (
                    isinstance(atom, (BorrowValue, SpanValue))
                    and atom.target is not None
                    and (
                        atom.target.region is Region.FRAME
                        and atom.target.identity == frame.identity
                    )
                ):
                    _stop(Category.ESCAPE, "borrow survives its source frame")
        for storage in frame.slots.values():
            storage.live = False

    def _check_export(self, value, frame, seen):
        pending = [value]
        while pending:
            value = pending.pop()
            self._check_value(value)
            for atom in value.values.values():
                if (
                    isinstance(atom, (BorrowValue, SpanValue))
                    and atom.target is not None
                    and (
                        atom.target.region is Region.FRAME
                        and atom.target.identity == frame.identity
                    )
                ):
                    _stop(Category.ESCAPE, "owned subtree borrows the ending frame")
                if (
                    isinstance(atom, OwnerValue)
                    and atom.target is not None
                    and (atom.target not in seen)
                ):
                    seen.add(atom.target)
                    storage = self._target(atom.target).storage
                    pending.append(_Value(storage.leaves, storage.values))

    def _scope(self, operation):
        frame = self.frames[-1]
        name = operation.slot
        slot = next((slot for slot in frame.function.locals
                     if slot.name == name and slot.scoped), None)
        if slot is None:
            _invalid("scope operation needs a scoped local")
        active = frame.slots.get(name)
        if isinstance(operation, Live):
            if active is not None:
                _invalid("declaration already has live storage")
            target = Target(Region.FRAME, frame.identity, name, instance=self.next_local)
            self.next_local += 1
            frame.slots[name] = self._make_storage(target, slot.layout, slot.writable)
        else:
            if active is None:
                _invalid("local has no active declaration")
            self._check_empty(active)
            active.live = False
            del frame.slots[name]

    def _operation(self, operation):
        if isinstance(operation, (Live, Dead)):
            self._scope(operation)
        elif isinstance(operation, Store):
            destination = self._resolve(operation.destination)
            expected = self._schema(destination)
            value = self._evaluate(operation.value, expected)
            self._store(destination, value)
        elif isinstance(operation, Allocate):
            destination = self._resolve(operation.destination)
            expected = self._schema(destination)
            if set(expected) != {()} or expected[()].kind is not Kind.OWNER:
                _invalid("allocation needs an owner destination", Category.TYPE)
            target = self._allocate(expected[()].target)
            self._store(destination, _Value(expected, {(): OwnerValue(target)}))
        elif isinstance(operation, Release):
            access = self._resolve(operation.owner)
            if not access.can_empty:
                _stop(Category.READ_ONLY, "release needs mutable access")
            value = self._load(access)
            leaf, atom = self._reference(value)
            if leaf.kind is not Kind.OWNER:
                _invalid("release needs an owner", Category.TYPE)
            if atom.target is not None:
                target = self._target(atom.target).storage
                self._retire(target, access.target())
            access.storage.values[access.path] = OwnerValue()
        elif isinstance(operation, Read):
            value = self._load(self._resolve(operation.source))
            self.observations.append(Observation(self.site, tuple(value.values.items())))
        elif isinstance(operation, Call):
            function = self.functions[operation.function]
            if len(operation.arguments) != len(function.parameters):
                _invalid("call argument count differs")
            if (function.result is None) != (operation.destination is None):
                _invalid("call result destination differs")
            destination = None
            if operation.destination is not None:
                destination = self._resolve(operation.destination)
                expected = {leaf.path: leaf for leaf in self.layouts[function.result].leaves}
                if self._schema(destination) != expected:
                    _invalid("call result layout differs", Category.TYPE)
            arguments = []
            for operand, slot in zip(operation.arguments, function.parameters):
                expected = {leaf.path: leaf for leaf in self.layouts[slot.layout].leaves}
                arguments.append(self._evaluate(operand, expected))
            self._enter(function, arguments, destination)
        else:
            _unsupported(operation)

    def execute(self):
        self.validate()
        for slot in self.program.globals:
            self._make_storage(Target(Region.GLOBAL, 0, slot.name), slot.layout, slot.writable)
        self._enter(self.functions[self.program.entry], [], None)
        while self.frames:
            frame = self.frames[-1]
            if frame.position == len(frame.operations) and frame.edge_target is not None:
                self._block(frame, frame.edge_target)
            self.site = Site(frame.function.name, frame.block, frame.position)
            if self.steps == self.fuel:
                _stop(Category.FUEL, "execution fuel is exhausted", Status.INCONCLUSIVE)
            self.steps += 1
            if frame.position < len(frame.operations):
                operation = frame.operations[frame.position]
                frame.position += 1
                self._operation(operation)
                continue
            term = frame.terminator
            if isinstance(term, Jump):
                self._edge(frame, term.edge)
            elif isinstance(term, Branch):
                value = self._load(self._resolve(term.condition))
                if set(value.leaves) != {()} or value.leaves[()].kind is not Kind.SCALAR:
                    _invalid("branch needs one scalar leaf", Category.TYPE)
                self._edge(frame, term.yes if value.values[()] else term.no)
            elif isinstance(term, Abort):
                return Status.ABORT
            elif isinstance(term, ProcessExit):
                self._check_process_exit()
                return Status.NORMAL
            elif isinstance(term, Return):
                result = None
                if frame.function.result is not None:
                    if term.value is None:
                        _invalid("return value is absent")
                    expected = {
                        leaf.path: leaf for leaf in self.layouts[frame.function.result].leaves
                    }
                    result = self._evaluate(term.value, expected)
                elif term.value is not None:
                    _invalid("void return has a value")
                self._check_return(frame, result)
                self.frames.pop()
                return_site = self.site
                if self.frames and result is not None:
                    self.site = frame.call_site
                    self._store(frame.destination, result)
                self.site = return_site
                self._end_frame(frame)
            else:
                _unsupported(term)
        self._check_process_exit()
        return Status.NORMAL

    def result(self, status, failure=None):
        allocations = tuple(
            Allocation(storage.target.identity, storage.layout, storage.live)
            for storage in self.storage.values()
            if storage.target.region is Region.HEAP
        )
        return Result(
            status, failure, self.steps, tuple(self.observations), allocations, tuple(self.history)
        )


def run(program: Program, *, fuel: int = 10000) -> Result:
    """Execute one concrete run. Fuel counts operations and terminators, including callee work."""
    machine = _Machine(program, fuel)
    try:
        return machine.result(machine.execute())
    except _Stop as stop:
        failure = Failure(stop.category, machine.site, stop.detail)
        return machine.result(stop.status, failure)
