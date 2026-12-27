"""The files of the repo an entry plainly brings in: the repo's own modules its imports reach, and
the files those modules open to read by a name written out in the code. Read with `ast`, never run.

A name counts as written out when every part of it is text in the code: a literal, a name bound
once to one, `Path(__file__).parent / "prompts" / "refunds.md"`, `os.path.join(...)` of such parts.
A part that is a parameter, a loop's variable, a value of the environment or a name bound twice is
decided at run time, so the file is not named: nothing here guesses. A relative name is counted
from the system's folder, where a run starts the agent.

What only a person's own hand runs is left out: the imports made for a type checker and the block
under `if __name__ == "__main__":`.
"""

from __future__ import annotations

import ast
import os
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from . import _python as python

#: The calls that open the file their first argument names, for the mode their second gives.
OPENS = frozenset({"open", "io.open", "codecs.open", "aiofiles.open"})
#: The calls that read the file their first argument names.
READS = frozenset(f"pandas.read_{one}" for one in ("csv", "excel", "feather", "fwf", "json", "orc", "parquet", "pickle", "table", "xml"))
FIRST_ARGUMENTS = ("file", "filename", "filepath_or_buffer", "path_or_buf", "path", "io")
#: A path's own methods that read the file it names.
READ_METHODS = ("read_text", "read_bytes")
#: The calls that give a path or a text back as it is, joined where there are several.
JOINS = frozenset({"pathlib.Path", "pathlib.PurePath", "pathlib.PosixPath", "os.path.join", "os.fspath", "str"})
WHOLE = frozenset({"os.path.abspath", "os.path.realpath"})
HERE = frozenset({"os.getcwd", "pathlib.Path.cwd"})
#: How many names a name may be bound through.
DEPTH = 20


@dataclass(frozen=True)
class Text:
    """A text or path the code writes out, and the lines its parts are written at."""

    text: str
    cited: tuple[tuple[str, int], ...] = ()


@dataclass(eq=False)
class _Class:
    """What a class binds, in its body or as `self.<name>` in a method: each value with its scope,
    `None` for one that is not a plain value."""

    held: dict[str, list[tuple[ast.expr, _Scope] | None]] = field(default_factory=dict)


@dataclass(frozen=True)
class _Import:
    source: str
    attr: str | None


@dataclass(eq=False)
class _Scope:
    parent: _Scope | None
    owner: _Class | None = None                    # the class a method belongs to
    bound: dict[str, list[Any]] = field(default_factory=dict)     # an expression, an _Import, a _Class, or None
    outer: set[str] = field(default_factory=set)   # the names a `global` line gives to the file's top

    def bind(self, name: str, value: Any) -> None:
        at = self
        if name in self.outer:
            while at.parent is not None:
                at = at.parent
        at.bound.setdefault(name, []).append(value)

    def find(self, name: str) -> tuple[Any, _Scope] | None:
        """What a name is bound to and where, `(None, ...)` when that is not one plain thing, and
        `None` for a name the file binds nowhere."""
        at: _Scope | None = self
        while at is not None:
            if name in at.bound:
                held = at.bound[name]
                return (held[0] if len(held) == 1 else None), at
            at = at.parent
        return None


def a_test(rel: str) -> bool:
    """Whether a file is a test, or stands with the tests, by its name."""
    *folders, base = rel.split("/")
    return base == "conftest.py" or base.startswith("test_") or base.endswith("_test.py") or bool({"test", "tests"} & set(folders))


def by_hand_only(node: ast.If) -> bool:
    """`if __name__ == "__main__":`, or a block for a type checker alone."""
    test = node.test
    if isinstance(test, ast.Compare):
        return isinstance(test.left, ast.Name) and test.left.id == "__name__" and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq)
    return (test.id if isinstance(test, ast.Name) else test.attr if isinstance(test, ast.Attribute) else "") == "TYPE_CHECKING"


class _File:
    """One module, walked once: what each scope binds, its imports and its calls."""

    def __init__(self, module: Any, target: Any) -> None:
        self.module = module
        self._target = target
        self.top = _Scope(None)
        self.imports: list[tuple[str, int, bool]] = []        # (dotted name, line, whether it is relative)
        self.calls: list[tuple[ast.Call, _Scope]] = []
        try:
            for node in module.tree.body:
                self._walk(node, self.top)
        except RecursionError:                                # what was met before stands
            pass

    def _walk(self, node: ast.AST, scope: _Scope, inside: _Class | None = None) -> None:
        """`inside` is the class whose body the node stands in, for what the class itself binds."""
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            self._function(node, scope, inside)
            return
        if isinstance(node, ast.ClassDef):
            held = _Class()
            scope.bind(node.name, held)
            for one in [*node.decorator_list, *node.bases, *[k.value for k in node.keywords]]:
                self._walk(one, scope)
            body = _Scope(scope)
            for one in node.body:
                self._walk(one, body, held)
            # An annotated name of a class that is decorated or has a base may be a field, whose value
            # is what an object was made with.
            fields = {one.target.id for one in node.body if isinstance(one, ast.AnnAssign) and isinstance(one.target, ast.Name)} \
                if node.decorator_list or node.bases else set()
            for name, values in body.bound.items():
                held.held.setdefault(name, []).extend((v, body) if isinstance(v, ast.expr) and name not in fields else None for v in values)
            return
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            scope, inside = _Scope(scope, scope.owner), None
        elif isinstance(node, ast.If) and by_hand_only(node):
            for one in node.orelse:
                self._walk(one, scope, inside)
            return
        elif isinstance(node, ast.Global):
            scope.outer |= set(node.names)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                scope.bind(alias.asname or alias.name.split(".")[0], _Import(alias.name if alias.asname else alias.name.split(".")[0], None))
                self.imports.append((alias.name, node.lineno, False))
        elif isinstance(node, ast.ImportFrom):
            source = self._target(self.module, node)
            for alias in node.names:
                scope.bind(alias.asname or alias.name, _Import(source, alias.name))
                self.imports.append((f"{source}.{alias.name}" if source else alias.name, node.lineno, node.level > 0))
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and self._bind(node.targets[0], node.value, scope):
            self._walk(node.value, scope)
            return
        elif isinstance(node, ast.AnnAssign):
            if node.value is not None and self._bind(node.target, node.value, scope):
                self._walk(node.value, scope)
            return
        elif isinstance(node, ast.ExceptHandler) and node.name:
            scope.bind(node.name, None)
        elif isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            scope.bind(node.id, None)
        elif isinstance(node, ast.Attribute) and not isinstance(node.ctx, ast.Load):
            self._bind(node, None, scope)
        elif isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name:
            scope.bind(node.name, None)
        elif isinstance(node, ast.Call):
            self.calls.append((node, scope))
        for one in ast.iter_child_nodes(node):
            self._walk(one, scope, inside)

    def _bind(self, target: ast.expr, value: ast.expr | None, scope: _Scope) -> bool:
        """Bind a plain name, or `self.<name>` in a method; whether the target was one of the two."""
        if isinstance(target, ast.Name):
            scope.bind(target.id, value)
            return True
        if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id in ("self", "cls") and scope.owner:
            scope.owner.held.setdefault(target.attr, []).append(None if value is None else (value, scope))
            return True
        return False

    def _function(self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda, scope: _Scope, inside: _Class | None) -> None:
        # A class's own names are not seen from its methods, but through `self`.
        inner = _Scope(scope.parent if inside is not None else scope, inside or scope.owner)
        args = node.args
        for one in [*args.defaults, *[d for d in args.kw_defaults if d is not None], *getattr(node, "decorator_list", [])]:
            self._walk(one, scope)
        for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs, *[a for a in (args.vararg, args.kwarg) if a is not None]]:
            inner.bind(arg.arg, None)
        if not isinstance(node, ast.Lambda):
            scope.bind(node.name, None)
        for one in [node.body] if isinstance(node, ast.Lambda) else node.body:
            self._walk(one, inner)


class Used:
    """What one entry brings in, across the modules a `_python` reader holds. `root` is the
    system's folder, as an absolute path."""

    def __init__(self, reader: Any, root: str) -> None:
        self.reader = reader
        self.root = root
        self.files: dict[str, _File] = {}

    def file(self, module: Any) -> _File:
        if module.name not in self.files:
            self.files[module.name] = _File(module, self.reader.import_target)
        return self.files[module.name]

    def modules(self, start: Any) -> Iterator[tuple[Any, tuple[str, int] | None]]:
        """The module, then every module of the repo its imports reach, each with the line that
        imports it. A package's own `__init__.py` comes with whatever is inside the package."""
        seen, queue = {start.name}, [start]
        yield start, None
        while queue:
            here = queue.pop(0)
            for name, line, relative in self.file(here).imports:
                parts = name.split(".")
                if not relative and parts[0] in sys.stdlib_module_names:
                    continue
                for end in range(1, len(parts) + 1):
                    held = self.reader.module(".".join(parts[:end]))
                    if held is not None and not relative and held.root not in (None, python.SRC) \
                            and (parts[0] in python.SHAPE_MODULES or a_test(held.rel)):
                        continue                              # an installed library, and a file of the repo with its name
                    if held is not None and held.name not in seen:
                        seen.add(held.name)
                        queue.append(held)
                        yield held, (here.rel, line)

    def opened(self, module: Any) -> Iterator[tuple[str, tuple[tuple[str, int], ...]]]:
        """Each file a module opens to read by a name written out: its absolute path, and the
        lines that say so."""
        file = self.file(module)
        for call, scope in file.calls:
            given = self._read(call, file, scope)
            held = self.text(given, file, scope) if given is not None else None
            if held is not None and held.text:
                yield os.path.normpath(os.path.join(self.root, held.text)), (*held.cited, (module.rel, call.lineno))

    def _read(self, call: ast.Call, file: _File, scope: _Scope) -> ast.expr | None:
        """The expression that names the file a call reads, or `None` for any other call."""
        name = self.called(call.func, file, scope)
        if name in OPENS or name in READS:
            first = call.args[0] if call.args else next((k.value for k in call.keywords if k.arg in FIRST_ARGUMENTS), None)
            return first if name in READS or _reads(call, 1) else None
        if isinstance(call.func, ast.Attribute) and (call.func.attr in READ_METHODS or call.func.attr == "open" and _reads(call, 0)):
            return call.func.value
        return None

    # ---- what an expression says

    def called(self, node: ast.expr, file: _File, scope: _Scope) -> str | None:
        """The full dotted name of what is called, through the file's imports: `pathlib.Path`,
        `open`. `None` for anything the repo itself binds."""
        if isinstance(node, ast.Name):
            held = scope.find(node.id)
            if held is None:
                return node.id
            return _joined(held[0]) if isinstance(held[0], _Import) else None
        if isinstance(node, ast.Attribute):
            before = self.called(node.value, file, scope)
            return f"{before}.{node.attr}" if before else None
        return None

    def text(self, node: ast.expr, file: _File, scope: _Scope, depth: int = 0) -> Text | None:
        """The text an expression is, where the code writes all of it out."""
        if depth > DEPTH:
            return None

        def of(one: ast.expr) -> Text | None:
            return self.text(one, file, scope, depth + 1)

        if isinstance(node, ast.Constant):
            return Text(node.value, ((file.module.rel, node.lineno),)) if isinstance(node.value, str) else None
        if isinstance(node, ast.Name):
            return self._named(node.id, file, scope, depth)
        if isinstance(node, ast.Attribute):
            if node.attr == "parent":
                return _above(of(node.value), 1)
            return self._attribute(node, file, scope, depth)
        if isinstance(node, ast.Subscript):
            if isinstance(node.value, ast.Attribute) and node.value.attr == "parents" and isinstance(node.slice, ast.Constant) \
                    and type(node.slice.value) is int and node.slice.value >= 0:
                return _above(of(node.value.value), node.slice.value + 1)
            return None
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Div, ast.Add)):
            both = [of(node.left), of(node.right)]
            return _together(both, os.path.join if isinstance(node.op, ast.Div) else lambda *parts: "".join(parts))
        if isinstance(node, ast.JoinedStr):
            parts = [None if isinstance(one, ast.FormattedValue) and (one.conversion != -1 or one.format_spec is not None)
                     else of(one.value if isinstance(one, ast.FormattedValue) else one) for one in node.values]
            return _together(parts, lambda *held: "".join(held))
        return self._call(node, file, scope, depth) if isinstance(node, ast.Call) else None

    def _named(self, name: str, file: _File, scope: _Scope, depth: int) -> Text | None:
        held = scope.find(name)
        if held is None:
            return Text(os.path.join(self.root, file.module.rel)) if name == "__file__" else None
        value, where = held
        if isinstance(value, _Import):
            return self._imported(value.source, value.attr, depth) if value.attr is not None else None
        return self.text(value, file, where, depth + 1) if isinstance(value, ast.expr) else None

    def _imported(self, source: str, name: str, depth: int) -> Text | None:
        """What a module of the repo binds a name to at its top."""
        module = self.reader.module(source)
        return self._named(name, other, other.top, depth + 1) if module is not None and name in (other := self.file(module)).top.bound else None

    def _attribute(self, node: ast.Attribute, file: _File, scope: _Scope, depth: int) -> Text | None:
        """`self.<name>`, `<Class>.<name>`, or `<module of the repo>.<name>`."""
        owner: Any = None
        if isinstance(node.value, ast.Name):
            held = scope.find(node.value.id)
            owner = scope.owner if node.value.id in ("self", "cls") else held[0] if held is not None else None
        if isinstance(owner, _Class):
            values = owner.held.get(node.attr, [])
            if len(values) != 1 or values[0] is None:
                return None
            return self.text(values[0][0], file, values[0][1], depth + 1)
        module = self.called(node.value, file, scope)
        return self._imported(module, node.attr, depth) if module else None

    def _call(self, node: ast.Call, file: _File, scope: _Scope, depth: int) -> Text | None:
        parts = [self.text(one, file, scope, depth + 1) for one in node.args]
        name = self.called(node.func, file, scope)
        if name in JOINS and not node.keywords:
            return _together(parts, os.path.join) if parts else Text(".") if name != "str" else None
        if name in HERE:
            return Text(self.root)
        if name in WHOLE or name == "os.path.normpath":
            return None if len(parts) != 1 or parts[0] is None else \
                Text(os.path.join(self.root, parts[0].text) if name in WHOLE else parts[0].text, parts[0].cited)
        if name == "os.path.dirname":
            return _above(parts[0], 1) if len(parts) == 1 else None
        if name == "importlib.resources.files" and len(node.args) == 1:
            return self._package(node.args[0], parts[0], file)
        if not isinstance(node.func, ast.Attribute) or name is not None and name.split(".")[0] in ("os", "str"):
            return None
        method, on = node.func.attr, self.text(node.func.value, file, scope, depth + 1)
        if on is None:
            return None
        if method in ("resolve", "absolute"):
            return Text(os.path.join(self.root, on.text), on.cited)
        if method == "joinpath":
            return _together([on, *parts], os.path.join)
        return _together([_above(on, 1), parts[0]], os.path.join) if method == "with_name" and len(parts) == 1 else None

    def _package(self, node: ast.expr, given: Text | None, file: _File) -> Text | None:
        """The folder of a package of the repo, as `importlib.resources.files` gives it."""
        if isinstance(node, ast.Name) and node.id in ("__package__", "__name__"):
            return Text(os.path.join(self.root, os.path.dirname(file.module.rel)))
        module = self.reader.module(given.text) if given is not None else None
        if given is None or module is None or not module.rel.endswith("__init__.py"):
            return None
        return Text(os.path.join(self.root, os.path.dirname(module.rel)), given.cited)


def _reads(call: ast.Call, at: int) -> bool:
    """Whether the mode a call opens a file with, its argument at `at` or `mode`, reads what is
    there. One not written out is not taken to."""
    mode = call.args[at] if len(call.args) > at else next((k.value for k in call.keywords if k.arg == "mode"), None)
    if mode is None:
        return not any(isinstance(one, ast.Starred) for one in call.args) and all(k.arg is not None for k in call.keywords)
    held = mode.value if isinstance(mode, ast.Constant) else None
    return isinstance(held, str) and ("r" in held or "a+" in held.replace("b", "").replace("t", ""))


def _joined(held: _Import) -> str:
    return f"{held.source}.{held.attr}" if held.attr is not None else held.source


def _above(held: Text | None, levels: int) -> Text | None:
    if held is None:
        return None
    text = held.text
    for _ in range(levels):
        text = os.path.dirname(text.rstrip("/"))
    return Text(text, held.cited)


def _together(parts: list[Text | None], how: Any) -> Text | None:
    known = [one for one in parts if one is not None]
    if not known or len(known) != len(parts):
        return None
    return Text(how(*[one.text for one in known]), tuple(dict.fromkeys(cite for one in known for cite in one.cited)))
