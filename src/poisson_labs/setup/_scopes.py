"""What each name of one Python file is bound to where it is used, read with `ast` and never run.

A name is looked up as Python looks it up: in the function it stands in, then in those around it,
then at the file's top. Of the bindings there, the ones that can still hold where the name is used
are taken. A binding in one branch of an `if` does not reach the other branch, a later binding at the
file's top replaces an earlier one, and one inside an `if`, a `try` or a loop may or may not have
been made, so the one before it can hold too.

The address of a model client is read by these bindings (`Scopes.address`). Some branches never run
in a run, which sets the variable a client reads: `if not URL:` after `URL` was read from that
variable, and what only a person's own hand runs (`if __name__ == "__main__":`).
"""

from __future__ import annotations

import ast
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any, NamedTuple

#: The calls that read one environment variable, by their full dotted names.
ENV_GETS = ("os.getenv", "os.environ.get")
#: Why a client's address keeps it from being recorded, in the order one is named before another.
ADDRESS_WORDS = ("fixed_address", "unset_address")
#: How many bindings one name is followed through.
DEPTH = 20
#: The methods of a text that leave an address where it points.
TRIMS = ("strip", "rstrip", "lstrip", "removesuffix")
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
_LOOPS = (ast.For, ast.AsyncFor, ast.While)
_COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
#: The nodes that bind nothing and hold nothing: passed over, since they are most of a file.
_LEAVES = frozenset({ast.Name, ast.Constant, ast.Load, ast.Store, ast.Del, ast.Add, ast.Eq, ast.And, ast.Or, ast.Not, ast.Pass})
_APART = (*_FUNCTIONS, *_LOOPS, *_COMPREHENSIONS, ast.ClassDef, ast.If, ast.Try, ast.TryStar, ast.Match)


def dotted_parts(node: ast.AST) -> list[str] | None:
    """`a.b.c` as `["a", "b", "c"]`, for names and attributes only."""
    out: list[str] = []
    while isinstance(node, ast.Attribute):
        out.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        out.append(node.id)
        return out[::-1]
    return None


def keyword(call: ast.Call, name: str | None) -> ast.keyword | None:
    if name is None:
        return None
    return next((k for k in call.keywords if k.arg == name), None)


def string(node: ast.AST | None) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def unpacks(call: ast.Call) -> ast.keyword | None:
    """The first `**` argument of a call, whose keys are not read."""
    return next((k for k in call.keywords if k.arg is None), None)


def worst(words: list[str | None]) -> str | None:
    """Of several answers on one address, the one named first; `None` when each is right."""
    return min((one for one in words if one is not None), key=ADDRESS_WORDS.index, default=None)


class Arm(NamedTuple):
    """One block of a statement that may not run: the statement, which of its blocks, and where the
    statement stands."""

    node: ast.AST
    block: str
    at: "Place"


class Place(NamedTuple):
    """Where a node stands: its scope, its turn in the order the file is written, and the blocks
    around it in that scope."""

    scope: "Scope"
    order: float
    arms: tuple[Arm, ...] = ()


@dataclass(eq=False)
class Bind:
    """One binding of a name. `kind` is `value` (an expression), `import`, `class`, `function`,
    `parameter` or `part` (a loop's name, a part of another value); `node` the expression, the
    `import` line, the definition or the parameter, and `name` what an import takes."""

    kind: str
    node: ast.AST | None
    place: Place
    name: str | None = None

    @property
    def full(self) -> str:
        """An import's full dotted name, with a leading dot for each level of a relative one."""
        if isinstance(self.node, ast.ImportFrom):
            return "." * self.node.level + ".".join(one for one in (self.node.module, self.name) if one)
        return self.name or ""


@dataclass(eq=False)
class Scope:
    """A module's top, a function's body, a class's or a comprehension's. `at` is where the last two
    stand, since their code runs there; a function's runs later, when it is called."""

    node: ast.AST
    parent: Scope | None = None
    at: Place | None = None
    bound: dict[str, list[Bind]] = field(default_factory=dict)
    #: The names a `global` or a `nonlocal` line gives to a scope outside.
    outer: set[str] = field(default_factory=set)
    #: The names this scope's code adds to, and at a file's top those a function binds again.
    changed: set[str] = field(default_factory=set)


class Scopes:
    """One file's names. `calls` are its calls, and `sets` the values it gives to an attribute, each
    with its place, in the order written."""

    def __init__(self, tree: ast.Module) -> None:
        self.top = Scope(tree)
        self.end = Place(self.top, float("inf"))
        self.calls: list[tuple[ast.Call, Place]] = []
        self.sets: list[tuple[ast.Attribute, ast.expr, Place]] = []
        self.stars: list[Bind] = []
        #: The scope of each function and class, and the place of each call, by the node's `id`.
        self.inner: dict[int, Scope] = {}
        self.places: dict[int, Place] = {}
        self._walk(tree)

    # ---- the walk

    def _walk(self, tree: ast.Module) -> None:
        """Each node in the order it is written, with no recursion: a long expression is deep."""
        stack: list[tuple[Any, Scope, tuple[Arm, ...]]] = []
        apart = frozenset(_APART)

        def then(nodes: list[Any], scope: Scope, arms: tuple[Arm, ...]) -> None:
            stack.extend([(one, scope, arms) for one in reversed(nodes) if type(one) not in _LEAVES])

        then(list(tree.body), self.top, ())
        order = 0
        while stack:
            node, scope, arms = stack.pop()
            order += 1
            at = Place(scope, order, arms)
            if callable(node):                     # a binding, made once its value was met
                node(at)
                continue
            if type(node) in apart:
                self._block(node, at, then)
            else:
                then(self._parts(node, at), scope, arms)

    def _block(self, node: Any, at: Place, then: Callable[[list[Any], Scope, tuple[Arm, ...]], None]) -> None:
        """A node whose parts stand in another scope, or in blocks that may not run."""
        scope, arms = at.scope, at.arms

        def arm(block: str) -> tuple[Arm, ...]:
            return (*arms, Arm(node, block, at))

        if isinstance(node, _FUNCTIONS):
            inner = self.inner[id(node)] = Scope(node, scope)
            args = node.args
            given = [*args.posonlyargs, *args.args, *args.kwonlyargs, *[a for a in (args.vararg, args.kwarg) if a is not None]]
            for one in given:
                inner.bound[one.arg] = [Bind("parameter", one, Place(inner, 0))]
            then(node.body if isinstance(node.body, list) else [node.body], inner, ())
            if not isinstance(node, ast.Lambda):
                then([lambda here: self._bind(node.name, "function", node, here)], scope, arms)
            said = [*[one.annotation for one in given], getattr(node, "returns", None), *args.defaults, *args.kw_defaults]
            then([*getattr(node, "decorator_list", []), *[one for one in said if one is not None]], scope, arms)
        elif isinstance(node, ast.ClassDef):
            inner = self.inner[id(node)] = Scope(node, scope, at)
            then([lambda here: self._bind(node.name, "class", node, here)], scope, arms)
            then(list(node.body), inner, ())
            then([*node.decorator_list, *node.bases, *node.keywords], scope, arms)
        elif isinstance(node, ast.If):
            then(node.orelse, scope, arm("else"))
            then(node.body, scope, arm("body"))
            then([node.test], scope, arms)
        elif isinstance(node, _LOOPS):
            then(node.orelse, scope, arm("else"))
            then(node.body, scope, arm("body"))
            if isinstance(node, ast.While):
                then([node.test], scope, arms)
            else:
                then([lambda here: self._give(node.target, None, here), node.target], scope, arm("body"))
                then([node.iter], scope, arms)
        elif isinstance(node, ast.Match):
            for number, case in reversed(list(enumerate(node.cases))):
                named = [one for sub in ast.walk(case.pattern) for one in (getattr(sub, "name", None), getattr(sub, "rest", None)) if isinstance(one, str)]
                then([lambda here, named=named: [self._bind(one, "part", None, here) for one in named],
                      *([case.guard] if case.guard is not None else []), *case.body], scope, arm(str(number)))
            then([node.subject], scope, arms)
        elif hasattr(node, "handlers"):
            then(node.finalbody, scope, arms)
            for number, handler in reversed(list(enumerate(node.handlers))):
                then([*([handler.type] if handler.type is not None else []),
                      *([lambda here, name=handler.name: self._bind(name, "part", None, here)] if handler.name else []),
                      *handler.body], scope, arm(str(number)))
            then([*node.body, *node.orelse], scope, arm("body"))
        else:                                      # a comprehension
            inner = Scope(node, scope, at)
            for one in node.generators:
                then(one.ifs, inner, ())
                then([lambda here, target=one.target: self._give(target, None, here), one.target], inner, ())
                then([one.iter], inner, ())
            # What is made stands first as written and is worked out last.
            made = [node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]
            then(made, inner, ())

    def _parts(self, node: Any, at: Place) -> list[Any]:
        """The parts of any other node in the order they run, with the bindings it makes."""
        scope = at.scope
        if isinstance(node, ast.Assign):
            return [node.value, *[lambda here, one=one: self._give(one, node.value, here) for one in node.targets], *node.targets]
        if isinstance(node, (ast.AnnAssign, ast.NamedExpr)):
            said = [node.annotation] if isinstance(node, ast.AnnAssign) else []
            if node.value is None:
                return said
            return [*said, node.value, lambda here: self._give(node.target, node.value, here), node.target]
        if isinstance(node, ast.AugAssign):
            if isinstance(node.target, ast.Name):
                (self.top if node.target.id in scope.outer else scope).changed.add(node.target.id)
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            out: list[Any] = []
            for item in node.items:
                out.append(item.context_expr)
                if item.optional_vars is not None:
                    out += [lambda here, one=item: self._give(one.optional_vars, one.context_expr, here), item.optional_vars]
            return [*out, *node.body]
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            scope.outer |= set(node.names)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                first = alias.name.split(".")[0]
                self._bind(alias.asname or first, "import", node, at, alias.name if alias.asname else first)
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "*":
                    self.stars.append(Bind("import", node, at))
                else:
                    self._bind(alias.asname or alias.name, "import", node, at, alias.name)
        elif isinstance(node, ast.Call):
            self.calls.append((node, at))
            self.places[id(node)] = at
        return list(ast.iter_child_nodes(node))

    def _bind(self, name: str, kind: str, node: ast.AST | None, at: Place, taken: str | None = None) -> None:
        scope = at.scope
        while isinstance(scope.node, _COMPREHENSIONS) and kind == "value" and scope.parent is not None:
            at = scope.at or at                    # `:=` in a comprehension binds outside it
            scope = scope.parent
        if name in scope.outer:                    # another scope's name, given a value when this one runs
            self.top.changed.add(name)
            return
        scope.bound.setdefault(name, []).append(Bind(kind, node, at._replace(scope=scope), taken))

    def _give(self, target: ast.AST, value: ast.expr | None, at: Place) -> None:
        """What a target is given: each part of a written-out tuple its own, where they match."""
        if isinstance(target, ast.Name):
            self._bind(target.id, "value" if value is not None else "part", value, at)
        elif isinstance(target, ast.Attribute):
            if value is not None:
                self.sets.append((target, value, at))
        elif isinstance(target, ast.Starred):
            self._give(target.value, None, at)
        elif isinstance(target, (ast.Tuple, ast.List)):
            matched = isinstance(value, (ast.Tuple, ast.List)) and len(value.elts) == len(target.elts) \
                and not any(isinstance(one, ast.Starred) for one in [*value.elts, *target.elts])
            for number, one in enumerate(target.elts):
                self._give(one, value.elts[number] if matched and isinstance(value, (ast.Tuple, ast.List)) else None, at)

    # ---- what a name is bound to

    def around(self, place: Place) -> Iterator[Scope]:
        """The scope a place stands in and those around it, from the inside out."""
        scope: Scope | None = place.scope
        while scope is not None:
            yield scope
            scope = scope.parent

    def find(self, name: str, place: Place, variable: str = "") -> tuple[Scope, list[Bind]] | None:
        """The scope a name is bound in and the bindings that can hold at `place`, the latest first;
        `None` for a name the file binds nowhere. `variable` is the one a run sets."""
        at: Place | None = place                   # where the code runs; `None` once it runs later
        for scope in self.around(place):
            binds = scope.bound.get(name)
            if binds and (scope is place.scope or not isinstance(scope.node, ast.ClassDef)):
                use = at if at is not None else Place(scope, float("inf"))
                return scope, self._reaching(binds, use, variable) or binds[::-1]
            at = scope.at if at is not None and scope.at is not None else None
        return None

    def _reaching(self, binds: list[Bind], use: Place, variable: str) -> list[Bind]:
        out: list[Bind] = []
        around = {(id(arm.node), arm.block) for arm in use.arms}
        for bind in reversed(binds):
            arms = [arm for arm in bind.place.arms if (id(arm.node), arm.block) not in around]
            later = bind.place.order >= use.order
            if later and not any(isinstance(arm.node, _LOOPS) and (id(arm.node), arm.block) in around for arm in bind.place.arms):
                continue
            if any(isinstance(arm.node, (ast.If, ast.Match)) and any(arm.node is one.node for one in use.arms) for arm in arms):
                continue                           # the other branch
            run = [self._runs(arm, variable) for arm in arms]
            if False in run:
                continue
            out.append(bind)
            if not later and None not in run:      # always made, so none before it holds
                break
        return out

    def _runs(self, arm: Arm, variable: str) -> bool | None:
        """Whether a block runs in a run, which sets `variable`; `None` where that is not known."""
        node = arm.node
        if isinstance(node, ast.If):
            held = self._truth(node.test, arm.at, variable)
            return held if held is None or arm.block == "body" else not held
        if hasattr(node, "handlers"):              # a `try` that only reads the variable never fails
            sure = bool(variable) and all(isinstance(one, (ast.Assign, ast.AnnAssign)) and self.reads(one.value, variable, arm.at) for one in node.body)
            return (arm.block == "body") if sure else None
        return None

    def _truth(self, test: ast.AST, at: Place, variable: str, depth: int = 0) -> bool | None:
        """What a condition comes to in a run, where the code alone says it."""
        if depth > DEPTH:
            return None
        if isinstance(test, ast.Constant):
            return bool(test.value)
        if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
            held = self._truth(test.operand, at, variable, depth + 1)
            return None if held is None else not held
        if isinstance(test, ast.BoolOp):
            each = [self._truth(one, at, variable, depth + 1) for one in test.values]
            settles = isinstance(test.op, ast.Or)
            return settles if settles in each else None if None in each else not settles
        if (dotted_parts(test) or [""])[-1] == "TYPE_CHECKING":
            return False
        if isinstance(test, ast.Compare) and len(test.ops) == 1:
            left, op, right = test.left, test.ops[0], test.comparators[0]
            if isinstance(left, ast.Name) and left.id == "__name__" and string(right) == "__main__":
                return not isinstance(op, ast.Eq)
            if isinstance(op, (ast.In, ast.NotIn)):
                there = bool(variable) and string(left) == variable and self.full(right, at) == "os.environ"
                return isinstance(op, ast.In) if there else None
            empty = isinstance(right, ast.Constant) and not right.value
            if empty and isinstance(op, (ast.Is, ast.IsNot, ast.Eq, ast.NotEq)) and self._is_set(left, at, variable):
                return isinstance(op, (ast.IsNot, ast.NotEq))
            return None
        return True if self._is_set(test, at, variable) else None

    def _is_set(self, node: ast.AST, at: Place, variable: str) -> bool:
        """Whether an expression is the run's own variable, read here or bound to a name."""
        if not isinstance(node, ast.Name):
            return self.reads(node, variable, at)
        found = self.find(node.id, at) if variable else None
        return found is not None and all(one.kind == "value" and self.reads(one.node, variable, one.place) for one in found[1])

    def full(self, node: ast.AST, place: Place) -> str | None:
        """A node's full dotted name through the imports that hold at `place`, as written where the
        file binds its first name nowhere, and `None` where that is bound to something else."""
        parts = dotted_parts(node)
        if not parts:
            return None
        found = self.find(parts[0], place)
        if found is None:
            return ".".join(parts)
        return ".".join([found[1][0].full, *parts[1:]]) if found[1][0].kind == "import" else None

    def once(self, name: str) -> str | None:
        """The text a name of the file's top is bound to, when that is its only binding in the file
        and nothing adds to it."""
        binds = self.top.bound.get(name, [])
        return string(binds[0].node) if len(binds) == 1 and name not in self.top.changed else None

    # ---- a client's address

    def reads(self, node: ast.AST | None, variable: str, place: Place) -> bool:
        """Whether an expression is a read of this environment variable, with or without a fallback
        after it."""
        if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
            node = node.values[0]
        if isinstance(node, ast.Subscript):
            return string(node.slice) == variable and self.full(node.value, place) == "os.environ"
        if isinstance(node, ast.Call) and node.args:
            return string(node.args[0]) == variable and self.full(node.func, place) in ENV_GETS
        return False

    def address(self, value: ast.AST | None, variable: str, place: Place,
                imported: Callable[[Bind], str | None] | None = None, depth: int = 0) -> str | None:
        """Whether a client given `value` as its address argument calls the address a run gives it.

        A run sets one variable to the gateway's address (`variable`: `OPENAI_BASE_URL` for the
        OpenAI client, `ANTHROPIC_BASE_URL` for the Anthropic client). The answer is `None` when the
        client reads it: no argument, `None`, or a bare read of that variable (`os.environ[...]`,
        `os.environ.get(...)`, `os.getenv(...)`), with or without a fallback after it, since a
        fallback is never what runs once the variable is set. Otherwise it is `"fixed_address"`
        for an address written in the code (a text, or a name bound to one), and `"unset_address"`
        for anything else: another variable, a fallback that comes first, an attribute, a call, a
        formatted text. The run does not set those, so the client would call wherever they say.

        A name of the file's top is as wrong as the worst of the bindings that can hold where the
        client is made. One a function binds itself is not known to be the run's. `imported` answers
        for a name the file imports."""
        if isinstance(value, ast.Name):
            return self._named(value.id, variable, place, imported, depth)
        if value is None or (isinstance(value, ast.Constant) and value.value is None):
            return None
        if string(value) is not None:
            return "fixed_address"
        return None if self.reads(value, variable, place) else "unset_address"

    def _named(self, name: str, variable: str, place: Place, imported: Callable[[Bind], str | None] | None, depth: int) -> str | None:
        found = self.find(name, place, variable) if depth <= DEPTH else None
        if found is None:
            return "unset_address"
        scope, binds = found
        words: list[str | None] = []
        for bind in binds:
            if bind.kind == "import":
                words.append(imported(bind) if imported is not None else "unset_address")
            elif bind.kind != "value" or isinstance(bind.node, ast.Name):
                words.append("unset_address")
            elif _trimmed(bind.node) == name:
                words.append(self._named(name, variable, bind.place, imported, depth + 1))
            else:
                words.append(self.address(bind.node, variable, bind.place, imported, depth + 1))
        if scope is self.top:
            return worst(words)
        return None if name in self.top.bound and worst(words) is None else "unset_address"


def _trimmed(node: ast.AST | None) -> str | None:
    """The name whose own text an expression is, with something taken off its end or a path put
    after it: `URL.rstrip("/")`, `URL + "/v1"`, `f"{URL}/v1"`."""
    while True:
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in TRIMS:
            node = node.func.value
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) and (string(node.right) or "").startswith("/"):
            node = node.left
        elif isinstance(node, ast.JoinedStr) and len(node.values) == 2 and isinstance(node.values[0], ast.FormattedValue) \
                and (string(node.values[1]) or "").startswith("/"):
            node = node.values[0].value
        else:
            return node.id if isinstance(node, ast.Name) else None


def client_address(call: ast.Call, variable: str, scopes: Scopes, place: Place,
                   imported: Callable[[Bind], str | None] | None = None, address: str = "base_url") -> tuple[str | None, int | None]:
    """Whether a client built by `call` calls the address a run gives it, and the line that
    says so: `Scopes.address` of its `address` argument, at that argument's line. A client built
    with `**` arguments and no `address` argument of its own may be given any address by them,
    so it is `"unset_address"`, at the line of what is unpacked. `(None, None)` for a client
    given neither."""
    given = keyword(call, address)
    if given is not None:
        return scopes.address(given.value, variable, place, imported), given.value.lineno
    unpacked = unpacks(call)
    if unpacked is not None:
        return "unset_address", unpacked.value.lineno
    return None, None
