"""The model clients a folder's Python builds, by the class each is and not by how a file spells it,
with whether each takes its address from the variable a run sets to the gateway.

A client is known under every name the code reaches it by: imported under another name, from one of
the repo's own modules or by `from openai import *`, bound to a name, written as `getattr(openai,
"OpenAI")`, wrapped in `functools.partial`, or the base of a class of the repo's. A name is read in
the scope it stands in (`poisson_labs.setup._scopes`), so another package's `Client` is never taken
for it.

An address is read where the client is given it: as it is built, in the `__init__` of a class built
on it, by `client.with_options(base_url=...)`, and by `client.base_url = ...` or
`openai.base_url = ...`. Files are parsed and nothing of them is run.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterable, Iterator, Mapping
from typing import NamedTuple

from poisson_labs.setup._python import SHAPE_MODULES, SHAPES
from poisson_labs.setup._scopes import DEPTH, Bind, Place, Scope, Scopes, client_address, dotted_parts, keyword, string, unpacks

#: The clients known by their own names, wherever they are imported from, each with the variable a
#: run sets to the gateway: the OpenAI and Anthropic clients, and the Agents SDK's provider, which
#: builds an OpenAI client.
CLIENTS = {"OpenAI": "OPENAI_BASE_URL", "AsyncOpenAI": "OPENAI_BASE_URL", "OpenAIProvider": "OPENAI_BASE_URL",
           "Anthropic": "ANTHROPIC_BASE_URL", "AsyncAnthropic": "ANTHROPIC_BASE_URL"}
ADDRESS = "base_url"
#: The methods of a client that give another like it, with what they are given changed.
COPIES = ("with_options", "copy")
#: What another package's `import *` brings under a model client's name.
OTHERS = {"httpx": ("Client", "AsyncClient")}
#: The package whose own module is a client, given its address by `openai.base_url = ...`.
MODULE_CLIENT = {"openai": "OPENAI_BASE_URL"}
NONE: frozenset[str] = frozenset()
#: The words every way to a model client starts from, in any case.
PACKAGES = ("openai", "anthropic")
#: What an import line names, the lines it goes on over included.
IMPORTS = re.compile(r"(?:^|[;:])[ \t]*(?:from\b[^\n(]*?\bimport\s*\([^)]*\)|(?:from|import)\b(?:[^\n\\]|\\\n|\\)*)", re.MULTILINE)
WORD = re.compile(r"\w+")


def near(texts: Mapping[str, str]) -> list[str]:
    """The files that can reach a model client, in the order given: each that names a client's
    package, and each that imports from one of them, whatever it is called there."""
    def called(rel: str) -> str:
        *folders, base = rel[:-3].split("/")
        return folders[-1] if base == "__init__" and folders else base

    held = {rel for rel, text in texts.items() if any(one in text.lower() for one in PACKAGES)}
    left = {rel: set(WORD.findall(" ".join(IMPORTS.findall(text)))) for rel, text in texts.items() if rel not in held} if held else {}
    names = {called(rel) for rel in held}
    while more := {rel for rel, words in left.items() if words & names}:
        held |= more
        names = {called(rel) for rel in more}
        left = {rel: words for rel, words in left.items() if rel not in more}
    return [rel for rel in texts if rel in held]


class Found(NamedTuple):
    """One client on an address a run does not give it: the line that says so, the word and the
    variable it should read."""

    rel: str
    line: int
    why: str
    variable: str


class Passed(NamedTuple):
    """What a class built on a client gives it as its address in its own `__init__`, when that is an
    argument the caller gives: the argument's name, its place among those given by position, and what
    stands in for it, first to last, when the caller gives none."""

    rel: str
    name: str
    position: int | None
    instead: tuple[ast.expr, ...]
    place: Place


class Clients:
    """Every file of a folder that parses, as its path and its tree."""

    def __init__(self, trees: Mapping[str, ast.Module]) -> None:
        self._trees = trees
        self._scopes: dict[str, Scopes] = {}
        #: Each file by every dotted tail of its path: `agent/clients.py` is `agent.clients` and `clients`.
        self._tails: dict[str, list[str]] = {}
        for rel in trees:
            parts = rel[:-3].split("/")
            parts = parts[:-1] if parts[-1] == "__init__" else parts
            for cut in range(len(parts)):
                self._tails.setdefault(".".join(parts[cut:]), []).append(rel)

    def scopes(self, rel: str) -> Scopes:
        if rel not in self._scopes:
            self._scopes[rel] = Scopes(self._trees[rel])
        return self._scopes[rel]

    def _module(self, rel: str, dotted: str) -> str | None:
        """The repo's file an import in `rel` names, when it is one file and no model package."""
        level = len(dotted) - len(dotted.lstrip("."))
        name = dotted[level:]
        if level:
            above = rel.split("/")[:-level]
            name = ".".join([*above, *([name] if name else [])])
        elif name.split(".")[0] in SHAPE_MODULES:
            return None
        held = [one for one in self._tails.get(name, []) if one != rel]
        whole = [one for one in held if one in (f"{name.replace('.', '/')}.py", f"{name.replace('.', '/')}/__init__.py")]
        return whole[0] if whole else held[0] if len(held) == 1 and not level else None

    # ---- which client a class is

    def _classes(self, rel: str, node: ast.AST | None, place: Place, depth: int = 0) -> frozenset[str]:
        """The variables of the clients an expression may be the class of; none when it is none."""
        scopes = self.scopes(rel)
        if depth > DEPTH:
            return NONE
        if isinstance(node, ast.Name):
            return self._named(rel, node.id, place, depth)
        if isinstance(node, ast.Attribute):
            full = scopes.full(node, place)
            return (self._at(rel, full, depth) if full is not None else NONE) or _written(node.attr)
        if isinstance(node, ast.Call):
            reached = _reached(scopes, node, place)
            return self._classes(rel, reached, place, depth + 1) if reached is not None else NONE
        each = _either(node)
        return NONE.union(*[self._classes(rel, one, place, depth + 1) for one in each])

    def _named(self, rel: str, name: str, place: Place, depth: int) -> frozenset[str]:
        found = self.scopes(rel).find(name, place)
        if found is None:
            return self._starred(rel, name, depth) or _written(name)
        out = NONE
        for bind in found[1]:
            if bind.kind == "import":
                out |= self._at(rel, bind.full, depth)
                continue
            held = NONE
            if bind.kind == "value":
                held = self._classes(rel, bind.code, bind.place, depth + 1)
            elif isinstance(bind.code, ast.ClassDef):
                held = NONE.union(*[self._classes(rel, base, bind.place, depth + 1) for base in bind.code.bases])
            out |= held or _written(name)
        return out

    def _at(self, rel: str, full: str, depth: int) -> frozenset[str]:
        """The client a full dotted name is: one of its package's own, one by its name wherever it is
        imported from, or what the repo's module of that name holds."""
        source, dot, name = full.rpartition(".")
        if not dot:
            return NONE
        root = source.split(".")[0]
        for row in SHAPES:
            if "client" in row and root == row["module"] and name in row["client"]:
                return frozenset({str(row["address_env"])})
        if name in CLIENTS:
            return _written(name)
        other = self._module(rel, source if source.strip(".") else full[: len(full) - len(name)])
        return self._named(other, name, self.scopes(other).end, depth + 1) if other is not None and depth < DEPTH else NONE

    def _starred(self, rel: str, name: str, depth: int) -> frozenset[str]:
        """What the last `import *` known to bring a name brings."""
        for star in reversed(self.scopes(rel).stars):
            source = star.full.removesuffix(".*")
            if name in OTHERS.get(source, ()):
                return NONE
            for row in SHAPES:
                if "client" in row and source == row["module"] and name in row["client"]:
                    return frozenset({str(row["address_env"])})
            other = self._module(rel, source) if depth < DEPTH else None
            held = self._named(other, name, self.scopes(other).end, depth + 1) if other is not None else NONE
            if held:
                return held
        return NONE

    # ---- which client an object is

    def _objects(self, rel: str, node: ast.AST | None, place: Place, depth: int = 0) -> frozenset[str] | None:
        """The variables of the clients an expression may be; `None` where the code does not say."""
        scopes = self.scopes(rel)
        if depth > DEPTH or node is None:
            return None
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute) and node.func.attr in COPIES:
                return self._objects(rel, node.func.value, place, depth + 1)
            if _reached(scopes, node, place) is not None:
                return None
            held = self._classes(rel, node.func, place, depth + 1)
            if held:
                return held
            found = scopes.find(node.func.id, place) if isinstance(node.func, ast.Name) else None
            if found is not None and found[1][0].kind == "function":
                return self._given_back(rel, found[1][0], depth)
            full = scopes.full(node.func, place)
            return NONE if full is not None and found is not None and self._module(rel, full.rpartition(".")[0]) is None else None
        if isinstance(node, ast.Name):
            found = scopes.find(node.id, place)
            return None if found is None else _any([self._bound_object(rel, bind, depth) for bind in found[1]])
        if isinstance(node, ast.Attribute):
            full = scopes.full(node, place)
            if full is not None:
                return self._held_by(rel, full, depth)
            return self._attribute(rel, node, place, depth)
        each = _either(node)
        return _any([self._objects(rel, one, place, depth + 1) for one in each])

    def _bound_object(self, rel: str, bind: Bind, depth: int) -> frozenset[str] | None:
        if bind.kind == "value":
            return self._objects(rel, bind.code, bind.place, depth + 1)
        if bind.kind == "import":
            return self._held_by(rel, bind.full, depth)
        if isinstance(bind.code, ast.arg) and bind.code.annotation is not None:
            return self._said(rel, bind.code.annotation, bind.place, depth)
        return None

    def _held_by(self, rel: str, full: str, depth: int) -> frozenset[str] | None:
        """What a name of another of the repo's modules is bound to."""
        source, _, name = full.rpartition(".")
        other = self._module(rel, source if source.strip(".") else full[: len(full) - len(name)]) if source or full.startswith(".") else None
        if other is None:
            return None
        found = self.scopes(other).find(name, self.scopes(other).end)
        return None if found is None else _any([self._bound_object(other, bind, depth + 1) for bind in found[1]])

    def _said(self, rel: str, annotation: ast.AST, place: Place, depth: int) -> frozenset[str]:
        """The client a type names: `OpenAI`, `"OpenAI"`, `OpenAI | None`, `Optional[OpenAI]`."""
        text = string(annotation)
        if text is not None:
            try:
                annotation = ast.parse(text, mode="eval").body
            except (SyntaxError, ValueError, RecursionError):
                return NONE
        return NONE.union(*[self._classes(rel, one, place, depth + 1) for one in ast.walk(annotation) if isinstance(one, (ast.Name, ast.Attribute))])

    def _given_back(self, rel: str, bind: Bind, depth: int) -> frozenset[str] | None:
        """The client a function of the file gives back, by its type or by what it returns."""
        node = bind.code
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return None
        if node.returns is not None and (held := self._said(rel, node.returns, bind.place, depth)):
            return held
        scopes = self.scopes(rel)
        end = Place(scopes.inner[id(node)], float("inf"))
        return _any([self._objects(rel, one.value, scopes.places.get(id(one.value), end), depth + 1)
                     for one in ast.walk(node) if isinstance(one, ast.Return) and one.value is not None])

    def _attribute(self, rel: str, node: ast.Attribute, place: Place, depth: int) -> frozenset[str] | None:
        """What an object's attribute holds: for `self`, what its own class binds it to; for any
        other object, what every class of the file that binds it binds it to."""
        scopes = self.scopes(rel)
        owner = _own_class(scopes, node.value, place)
        each = [(value, at) for target, value, at in scopes.sets if target.attr == node.attr
                and (owner is None or _own_class(scopes, target.value, at) is owner)]
        for scope in [owner] if owner is not None else [one for one in scopes.inner.values() if isinstance(one.code, ast.ClassDef)]:
            each += [(bind.code, bind.place) for bind in scope.bound.get(node.attr, []) if bind.kind == "value" and isinstance(bind.code, ast.expr)]
        held = [self._objects(rel, value, at, depth + 1) for value, at in each]
        if owner is None and (None in held or len(set(held)) > 1):
            return None
        return _any(held)

    # ---- where each is given its address

    def found(self, rel: str) -> list[Found]:
        """The clients of one file on an address a run does not give them, by line."""
        scopes = self.scopes(rel)
        out: list[Found] = []
        for call, place in scopes.calls:
            out += self._call(rel, call, place)
        for target, value, place in scopes.sets:
            if target.attr != ADDRESS or any(isinstance(one, ast.Attribute) and one.attr == ADDRESS for one in ast.walk(value)):
                continue                           # its own address, with something put after it
            module = MODULE_CLIENT.get(scopes.full(target.value, place) or "")
            owner = _own_class(scopes, target.value, place)
            held = frozenset({module}) if module is not None else self._bases(rel, owner) if owner is not None else \
                self._objects(rel, target.value, place)
            out += self._told(rel, held or NONE, value, place)
        return sorted(out, key=lambda one: (one.line, one.why, one.variable))

    def _told(self, rel: str, variables: Iterable[str], value: ast.AST | None, place: Place) -> Iterator[Found]:
        """One client given `value` as its address."""
        for variable in sorted(variables):
            why = self.scopes(rel).address(value, variable, place)
            if why is not None and value is not None:
                yield Found(rel, getattr(value, "lineno", 0), why, variable)

    def _call(self, rel: str, call: ast.Call, place: Place) -> Iterator[Found]:
        scopes, func = self.scopes(rel), call.func
        if isinstance(func, ast.Attribute) and func.attr == "__init__":
            yield from self._own_init(rel, call, place)
            return
        given = keyword(call, ADDRESS)
        if isinstance(func, ast.Attribute) and func.attr in COPIES and given is not None:
            held = self._objects(rel, func.value, place)
            if held is None and func.attr == COPIES[0]:
                held = self._imported(rel)
            yield from self._told(rel, held or NONE, given.value, place)
            return
        made = _reached(scopes, call, place)
        if made is None:
            made, passed = func, self._passes(rel, func, place)
        elif scopes.full(func, place) == "getattr":
            return
        else:
            passed = None                          # `partial(OpenAI, base_url=...)`, given as the client is
        if passed is False:
            return
        for variable in sorted(self._classes(rel, made, place)):
            if isinstance(passed, Passed):
                yield from self._by_argument(rel, call, place, passed, variable)
                continue
            why, line = client_address(call, variable, scopes, place)
            if why is not None and line is not None:
                yield Found(rel, line, why, variable)

    def _imported(self, rel: str) -> frozenset[str]:
        """The one model package a file imports, for a client the code does not say the class of."""
        scopes = self.scopes(rel)
        roots = {bind.full.split(".")[0] for scope in (scopes.top, *scopes.inner.values()) for binds in scope.bound.values()
                 for bind in binds if bind.kind == "import"}
        held = frozenset(str(row["address_env"]) for row in SHAPES if "client" in row and row["module"] in roots)
        return held if len(held) == 1 else NONE

    # ---- a class built on a client

    def _bases(self, rel: str, scope: Scope | None) -> frozenset[str]:
        """The clients a class is built on."""
        if scope is None or not isinstance(scope.code, ast.ClassDef) or scope.at is None:
            return NONE
        return NONE.union(*[self._classes(rel, base, scope.at) for base in scope.code.bases])

    def _own_init(self, rel: str, call: ast.Call, place: Place) -> Iterator[Found]:
        """`super().__init__(base_url=...)` in a class built on a client, where the address is not the
        caller's to give."""
        variables, _, given = self._inner_init(rel, call, place)
        if given is None:
            unpacked = unpacks(call)
            own = _keywords_of(place)
            if unpacked is not None and variables and not (isinstance(unpacked.value, ast.Name) and unpacked.value.id == own):
                for variable in sorted(variables):
                    yield Found(rel, unpacked.value.lineno, "unset_address", variable)
            return
        found = self.scopes(rel).find(given.id, place) if isinstance(given, ast.Name) else None
        if found is not None and found[0] is place.scope:
            for bind in found[1]:                  # what the caller gives is read where a client is made
                if bind.kind != "parameter":
                    yield from self._told(rel, variables, bind.code if bind.kind == "value" else given, bind.place)
        elif self._argument(rel, given, place) is None:
            yield from self._told(rel, variables, given, place)

    def _inner_init(self, rel: str, call: ast.Call, place: Place) -> tuple[frozenset[str], Scope | None, ast.expr | None]:
        """For a call to an `__init__`: the clients it builds, the class it stands in, and the
        address it gives."""
        scope = next((one for one in self.scopes(rel).around(place) if isinstance(one.code, ast.ClassDef)), None)
        above = call.func.value if isinstance(call.func, ast.Attribute) else None
        if scope is None:
            return NONE, None, None
        by_super = isinstance(above, ast.Call) and isinstance(above.func, ast.Name) and above.func.id == "super"
        variables = self._bases(rel, scope) if by_super else self._classes(rel, above, place)
        given = keyword(call, ADDRESS)
        return variables, scope, given.value if given is not None else None

    def _argument(self, rel: str, given: ast.expr, place: Place) -> Passed | None:
        """The caller's argument an `__init__` gives on as the address, if it is one."""
        first, *rest = given.values if isinstance(given, ast.BoolOp) and isinstance(given.op, ast.Or) else [given]
        node = place.scope.code
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return None
        args = node.args
        if isinstance(first, ast.Call) and isinstance(first.func, ast.Attribute) and first.func.attr in ("get", "pop") and first.args \
                and isinstance(first.func.value, ast.Name) and first.func.value.id == _keywords_of(place) and string(first.args[0]) is not None:
            return Passed(rel, string(first.args[0]) or "", None, (*first.args[1:2], *rest), place)
        if not isinstance(first, ast.Name):
            return None
        found = self.scopes(rel).find(first.id, place)
        if found is None or found[0] is not place.scope or all(bind.kind != "parameter" for bind in found[1]):
            return None
        by_place = [one.arg for one in (*args.posonlyargs, *args.args)]
        defaults = dict(zip(reversed(by_place), reversed(args.defaults))) | {one.arg: held for one, held in zip(args.kwonlyargs, args.kw_defaults) if held}
        return Passed(rel, first.id, by_place.index(first.id) - 1 if first.id in by_place else None,
                      (*([defaults[first.id]] if first.id in defaults else []), *rest), place)

    def _passes(self, rel: str, func: ast.AST, place: Place, depth: int = 0) -> Passed | bool | None:
        """How a class of the repo's built on a client is given its address by who makes one: the
        argument it gives on, `False` when its own `__init__` leaves the caller no way to, and `None`
        for the client's own way."""
        for other, scope in self._definitions(rel, func, place, depth):
            init = next((bind.code for bind in scope.bound.get("__init__", []) if bind.kind == "function"), None)
            if init is None:
                at = scope.at
                for base in scope.code.bases if isinstance(scope.code, ast.ClassDef) and at is not None else []:
                    if at is not None and depth < DEPTH and (held := self._passes(other, base, at, depth + 1)) is not None:
                        return held
                continue
            inner = self.scopes(other).inner[id(init)]
            for call, at in self.scopes(other).calls:
                if at.scope is inner and isinstance(call.func, ast.Attribute) and call.func.attr == "__init__":
                    given = self._inner_init(other, call, at)[2]
                    if given is not None:
                        return self._argument(other, given, at) or False
                    return None if unpacks(call) is not None else False
        return None

    def _definitions(self, rel: str, node: ast.AST, place: Place, depth: int) -> Iterator[tuple[str, Scope]]:
        """The classes of the repo's an expression names, each with its file."""
        scopes = self.scopes(rel)
        full = scopes.full(node, place)
        found = scopes.find(node.id, place) if isinstance(node, ast.Name) else None
        if full is not None and "." in full:
            source, _, name = full.rpartition(".")
            other = self._module(rel, source if source.strip(".") else full[: len(full) - len(name)])
            if other is not None and depth < DEPTH:
                yield from self._definitions(other, ast.Name(id=name), self.scopes(other).end, depth + 1)
        for bind in found[1] if found is not None else []:
            if isinstance(bind.code, ast.ClassDef):
                yield rel, scopes.inner[id(bind.code)]
            elif bind.kind == "value" and isinstance(bind.code, (ast.Name, ast.Attribute)) and depth < DEPTH:
                yield from self._definitions(rel, bind.code, bind.place, depth + 1)

    def _by_argument(self, rel: str, call: ast.Call, place: Place, passed: Passed, variable: str) -> Iterator[Found]:
        """A class of the repo's made with the address it gives on, or with none."""
        given = keyword(call, passed.name)
        value = given.value if given is not None else None
        if value is None and passed.position is not None and len(call.args) > passed.position \
                and not any(isinstance(one, ast.Starred) for one in call.args):
            value = call.args[passed.position]
        if value is not None and not (isinstance(value, ast.Constant) and value.value is None):
            yield from self._told(rel, [variable], value, place)
        elif value is None and (unpacked := unpacks(call)) is not None:
            yield Found(rel, unpacked.value.lineno, "unset_address", variable)
        else:
            for one in passed.instead:             # the first that is an address is the one called
                if not (isinstance(one, ast.Constant) and one.value is None):
                    yield from self._told(passed.rel, [variable], one, passed.place)
                    return


def _written(name: str) -> frozenset[str]:
    """The client a name is as it is written, where the code does not say what it is."""
    return frozenset({CLIENTS[name]}) if name in CLIENTS else NONE


def _any(each: list[frozenset[str] | None]) -> frozenset[str] | None:
    """What any of several says; `None` when none says anything."""
    known = [one for one in each if one is not None]
    return NONE.union(*known) if known else None


def _either(node: ast.AST | None) -> list[ast.expr]:
    """The expressions one may come to."""
    if isinstance(node, ast.IfExp):
        return [node.body, node.orelse]
    if isinstance(node, ast.BoolOp):
        return list(node.values)
    return [node.value] if isinstance(node, (ast.NamedExpr, ast.Await)) else []


def _reached(scopes: Scopes, call: ast.Call, place: Place) -> ast.expr | None:
    """The class a call gives back as it is, or with arguments held for it: `getattr(openai,
    "OpenAI")` and `functools.partial(OpenAI, ...)`. `None` for any other call."""
    full = scopes.full(call.func, place) if dotted_parts(call.func) else None
    if full == "getattr" and len(call.args) >= 2 and (name := string(call.args[1])) is not None:
        return ast.copy_location(ast.Attribute(value=call.args[0], attr=name, ctx=ast.Load()), call)
    return call.args[0] if full == "functools.partial" and call.args else None


def _own_class(scopes: Scopes, node: ast.AST, place: Place) -> Scope | None:
    """The class whose method names its own object by `node`: `self`."""
    if not isinstance(node, ast.Name):
        return None
    for scope in scopes.around(place):
        if node.id in scope.bound:
            method, above = scope.code, scope.parent
            if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)) and above is not None and isinstance(above.code, ast.ClassDef):
                first = [*method.args.posonlyargs, *method.args.args][:1]
                return above if first and first[0].arg == node.id else None
            return None
    return None


def _keywords_of(place: Place) -> str | None:
    """The name of the `**` argument of the function a place stands in."""
    args = getattr(place.scope.code, "args", None)
    return args.kwarg.arg if isinstance(args, ast.arguments) and args.kwarg is not None else None


__all__ = ["Clients", "Found", "near"]
