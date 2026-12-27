"""What the chat prints, and how it is read.

Two outputs with one shape of line between them:

- `Plain`: plain lines. No escape sequence of any kind, no menu, nothing redrawn in place. It
  is what a pipe gets, what a terminal that takes no colour gets, and what script mode writes.
- `Drawn`: the chat on a terminal. It prints into the terminal's own scrollback and keeps an
  input area under what it printed: a hairline, the prompt, and one status line. It never
  switches to the alternate screen and never erases what it printed above the input area.

A line is an `Item`: a prefix (the word column, a row's label, or an indent), its text, and
whether the text is prose, which wraps at the window's width with a hanging indent, or a value
(a command, a path, a name, an address), which is never broken.
"""

from __future__ import annotations

import contextlib
import os
import re
import select
import sys
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from threading import Event, Thread
from typing import Any

from . import _text as text
from ._text import cells, clean

WORD_COLUMN = 12
ROW_COLUMN = 12
#: The fish stands one column in, and what is beside it starts two columns after it.
FISH_LEFT = 1
BESIDE = FISH_LEFT + 16 + 2


@dataclass(frozen=True)
class Item:
    """One printed line. `style` is the text's (`dim` or nothing); `lead` is the prefix's
    (`dim`, `bold`, `red`, `yellow` or nothing). `tool` is the name of the tool whose line this
    is, shown dim at the right edge of a wide terminal, on the line's last row."""

    prefix: str = ""
    text: str = ""
    value: bool = False
    #: A value that stays on its prefix's row, and runs past the edge when it must.
    whole: bool = False
    style: str = ""
    lead: str = ""
    tool: str | None = None
    #: A phrase of the text drawn bold: a verdict word or a comparison phrase of a tool's.
    strong: str = ""

    @property
    def plain(self) -> str:
        return (self.prefix + self.text).rstrip()


BLANK = Item()
_LABELLED = re.compile(r"(\s*\S+(?: \S+)*\s{2,})(\S.*)")
_INDENTED = re.compile(r"(\s*)(.*)")


def word(name: str, body: str, **more: Any) -> Item:
    """A line with a word in the word column."""
    return Item(prefix=clean(name).ljust(WORD_COLUMN - 2) + "  ", text=clean(body), **more)


def under(body: str, **more: Any) -> Item:
    """A line under the word column."""
    return Item(prefix=" " * WORD_COLUMN, text=clean(body), **more)


def rows(label: str, values: Sequence[str]) -> list[Item]:
    """A data row: the label on the first printed row only, one value to a row."""
    lead = " " * WORD_COLUMN + clean(label).ljust(ROW_COLUMN - 2) + "  "
    return [Item(prefix=lead if at == 0 else " " * len(lead), text=clean(value), value=True) for at, value in enumerate(values)]


def as_given(line: str, **more: Any) -> Item:
    """A line another module wrote, printed as it is. On a terminal it wraps under its own
    value column when it has a label, and under its indent when it has none."""
    line = clean(line)
    found = _LABELLED.fullmatch(line) or _INDENTED.fullmatch(line)
    assert found is not None
    return Item(prefix=found.group(1), text=found.group(2), **more)


def wrap(body: str, first: int, rest: int) -> list[str]:
    """Prose in rows of at most `first` and then `rest` columns, broken only at a space. A word
    wider than a row stands alone on its row and runs past the edge."""
    out: list[str] = []
    row = ""
    started = False
    for token in body.split(" "):
        limit = first if not out else rest
        candidate = token if not started else row + " " + token
        if not started or cells(candidate) <= limit:
            row, started = candidate, True
        else:
            out.append(row.rstrip())
            row = token
    out.append(row.rstrip())
    return out


# --- writing ----------------------------------------------------------------------------------------


class Writer:
    """Standard output, written in whole pieces. Where the output cannot write a character,
    the chat's plain stand-ins are used, and the rest is still said."""

    def __init__(self) -> None:
        self.stream = sys.stdout
        self.encoding = getattr(self.stream, "encoding", None) or "ascii"
        try:
            "·›─▄█→…".encode(self.encoding)
            self.unicode = True
        except (UnicodeError, LookupError):
            self.unicode = False

    def write(self, data: str) -> None:
        if not self.unicode:
            data = text.ascii_only(data, self.encoding)
        try:
            self.stream.write(data)
        except UnicodeEncodeError:
            self.stream.write(text.ascii_only(data, self.encoding))
        self.stream.flush()

    def write_lines(self, data: str) -> None:
        """Whole lines for a terminal that is given plain lines: one line at a time, each let
        out before the next. A terminal turns each line break into a return and a line break,
        and one that is given more than it can hold at once may write that return twice."""
        try:
            import termios

            handle = self.stream.fileno()
        except (ImportError, OSError, ValueError, AttributeError):
            self.write(data)
            return
        for line in data.splitlines(keepends=True):
            self.write(line)
            try:
                termios.tcdrain(handle)
            except (termios.error, OSError):
                pass


class Leave(Exception):
    """The developer left: `code` is the exit code."""

    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = code


def _is_terminal(stream: Any) -> bool:
    try:
        return bool(stream.isatty())
    except (AttributeError, ValueError):
        return False


# --- plain lines ------------------------------------------------------------------------------------


class Plain:
    """Plain lines. With `script`, standard input is not a terminal: each line read is
    a turn, nothing is asked, and no prompt is written."""

    drawn = False

    def __init__(self, writer: Writer, *, script: bool) -> None:
        self.writer = writer
        self.script = script
        self._on_terminal = _is_terminal(sys.stdout)
        self._prompt = not script and self._on_terminal
        self._lines: Iterator[bytes] | None = None
        self._last_ctrl_c = 0.0
        #: The rows shown while a run goes, and what Ctrl-C asks first while one does.
        self.above: Callable[[], list[str]] = list
        self.on_interrupt: Callable[[], bool] | None = None
        self._above_shown: list[str] = []
        #: Whether the prompt was written and nothing has been printed after it.
        self._at_prompt = False

    # printing

    def banner(self, *, first: bool, version: str, tools: str | None) -> None:
        del first
        self.writer.write(f"poisson labs  {version}\n" + (f"{tools}\n" if tools else ""))

    def emit(self, items: Sequence[Item]) -> list[str]:
        """Print these lines. Gives back the tools' names that were not shown at the edge."""
        if items:
            lines = "".join(item.plain + "\n" for item in items)
            if self._at_prompt:
                # A run's answer printed while the prompt waits starts on a line of its own.
                lines, self._at_prompt = "\n" + lines, False
            if self._on_terminal:
                self.writer.write_lines(lines)
            else:
                self.writer.write(lines)
        return [item.tool for item in items if item.tool]

    def echo(self, mark: str, line: str) -> Item:
        return Item(text=f"{mark} {clean(line)}", style="dim")

    def close(self) -> None:
        pass

    # reading

    def _read(self) -> str | None:
        """One line of standard input, without its line break; `None` at its end, whatever was typed
        there with no Enter after it. A script's last line needs none."""
        raw = self._next()
        return None if raw is None or not (self.script or raw.endswith(b"\n")) else raw.decode("utf-8", "replace").rstrip("\n").rstrip("\r")

    def _answered(self) -> str | None:
        """One line typed at a question; `None` where Ctrl-C or the end of input came before its Enter."""
        try:
            return self._read()
        except KeyboardInterrupt:
            return None

    def _next(self) -> bytes | None:
        if self._lines is None:
            source = getattr(sys.stdin, "buffer", None)
            self._lines = iter(source.readline, b"") if source is not None else iter(lambda: sys.stdin.readline().encode("utf-8", "replace"), b"")
        return next(self._lines, None)

    def struck(self) -> bool:
        """Whether Ctrl-C was typed while the chat did something else: never here, where it is a signal."""
        return False

    def prompt(self, hint: Callable[[], str], status: Callable[[], str], recall: Sequence[str], idle: Callable[[], None]) -> str:
        """The next line typed. Raises `Leave` at the end of input, and on a second Ctrl-C
        within two seconds of the first. Before each prompt, a run's line is printed again when
        it has changed: plain lines are never redrawn in place."""
        del hint, status, recall
        while True:
            try:
                if not self.script:
                    idle()
                    shown = self.above()
                    if shown and shown != self._above_shown:
                        self.emit([Item(text=row, value=True, whole=True) for row in shown])
                    self._above_shown = shown
                if self._prompt:
                    self.writer.write("› ")
                    self._at_prompt = True
                if not self.script and self.above() and _is_terminal(sys.stdin):
                    # While a run is followed, the prompt waits a second at a time, so the run's
                    # answer is printed when it ends, not at the next line typed.
                    self._wait(idle)
                    if not self._at_prompt and self._prompt:
                        self.writer.write("› ")
                        self._at_prompt = True
                line = self._read()
                self._at_prompt = False
            except KeyboardInterrupt:
                self._at_prompt = False
                if self.on_interrupt is not None and self.on_interrupt():
                    continue
                self.interrupted()
                continue
            if line is None:
                raise Leave(0)
            return line

    def interrupted(self) -> None:
        """Ctrl-C at the prompt: once says how to leave, twice within two seconds leaves."""
        now = time.monotonic()
        if now - self._last_ctrl_c <= 2.0:
            raise Leave(130)
        self._last_ctrl_c = now
        self.writer.write(("\n" if self._prompt else "") + text.CTRL_C_AGAIN + "\n")

    def _wait(self, idle: Callable[[], Any]) -> None:
        """Until a line is begun or the followed run ends: the run read again each second."""
        try:
            fd = sys.stdin.fileno()
        except (AttributeError, ValueError, OSError):
            return
        while self.above():
            try:
                ready, _, _ = select.select([fd], [], [], 1.0)
            except (OSError, ValueError):
                return
            if ready:
                return
            idle()

    def ask(self, question: str) -> bool:
        """A `[y/N]` question, printed as a line ending in `? [y/N] `, and its answer read as a
        line. Only `y` is yes. A script is asked nothing."""
        self.answered = self.answer(question)
        return self.answered == "y"

    def answer(self, question: str) -> str:
        """What was typed at a question, as a line; `""` for nothing typed, the end of input and
        Ctrl-C. A script is asked nothing."""
        if self.script:
            return ""
        self.writer.write(clean(question) + " ")
        answer = self._answered()
        if not _is_terminal(sys.stdout) or answer is None:
            self.writer.write("\n")
        return answer.strip() if answer is not None else ""

    def choose(self, question: str, allowed: str) -> str:
        """One of `allowed`, answered as a line holding that key alone; anything else, and the end
        of input, is `""`. A script is asked nothing."""
        if self.script:
            return ""
        self.writer.write(clean(question))
        answer = self._answered()
        if not _is_terminal(sys.stdout) or answer is None:
            self.writer.write("\n")
        return answer if answer is not None and len(answer) == 1 and answer in allowed else ""

    def read_line(self, question: str) -> str | None:
        """A line typed after the question, or `None` at the end of input. A script is asked
        nothing."""
        if self.script:
            return None
        self.writer.write(clean(question) + " ")
        return self._answered()

    def secret(self, question: str) -> str | None:
        """A line typed after the question with the terminal's echo off, so nothing typed is
        shown; `None` at the end of input or on Ctrl-C. Where the echo cannot be turned off,
        nothing is asked and `None` is given. A script is asked nothing."""
        if self.script:
            return None
        try:
            import termios
        except ImportError:
            return None
        try:
            handle = sys.stdin.fileno()
            saved = termios.tcgetattr(handle)
            quiet = termios.tcgetattr(handle)
            quiet[3] &= ~(termios.ECHO | termios.ECHONL)
            termios.tcsetattr(handle, termios.TCSADRAIN, quiet)
        except (termios.error, OSError, ValueError, AttributeError):
            return None
        self.writer.write(clean(question) + " ")
        try:
            return self._answered()
        finally:
            try:
                termios.tcsetattr(handle, termios.TCSADRAIN, saved)
            except (termios.error, OSError):
                pass
            self.writer.write("\n")

    @contextlib.contextmanager
    def outside(self) -> Iterator[None]:
        """A program of the person's own (an editor) runs on the terminal as it is."""
        yield

    def wait(self, worker: Thread, cancel: Event, limit: float) -> bool:
        """Wait for a model call. Gives back whether it was cancelled."""
        deadline = time.monotonic() + limit
        try:
            while worker.is_alive() and time.monotonic() < deadline:
                worker.join(0.05)
        except KeyboardInterrupt:
            cancel.set()
            worker.join(2.0)
            return True
        if worker.is_alive():
            cancel.set()
        return False


# --- the terminal -------------------------------------------------------------------------------------

_SGR = {"dim": "2", "bold": "1", "red": "31", "yellow": "33"}
_ADDRESS = re.compile(r"https?://[^\s<>\"']+")
_KEYS = {
    b"\r": "enter",
    b"\n": "enter",
    b"\x7f": "backspace",
    b"\x08": "backspace",
    b"\x03": "ctrl-c",
    b"\x04": "ctrl-d",
    b"\t": "tab",
    b"\x12": "ctrl-r",
    b"\x01": "home",
    b"\x05": "end",
    b"\x0b": "ctrl-k",
    b"\x15": "ctrl-u",
    b"\x17": "ctrl-w",
}
_CSI = {"A": "up", "B": "down", "C": "right", "D": "left", "H": "home", "F": "end", "1~": "home", "7~": "home", "4~": "end", "8~": "end", "3~": "delete"}


def colours(environ: Any) -> int:
    """How many colours the terminal takes, as its environment says."""
    if environ.get("COLORTERM", "") in ("truecolor", "24bit"):
        return 1 << 24
    if environ.get("TERM", "").endswith("256color"):
        return 256
    return 8


class Drawn:
    """The chat on a terminal: inline, with the input area under what was printed."""

    drawn = True
    script = False

    def __init__(self, writer: Writer, environ: Any) -> None:
        self.writer = writer
        self._in = sys.stdin.fileno()
        self._out = sys.stdout.fileno()
        self._depth = colours(environ)
        self._held = bytearray()
        self._saved: Any = None
        self._above = 0
        self._shown = False
        self._last_ctrl_c = 0.0
        #: The rows drawn above the input area while a run goes, redrawn in place, and what
        #: Ctrl-C asks first while one does.
        self.above: Callable[[], list[str]] = list
        self.on_interrupt: Callable[[], bool] | None = None
        self._raw()

    # the terminal itself

    def _raw(self) -> None:
        """Keys one at a time, with no echo, and Ctrl-C as a key. Output is left as it was."""
        import termios

        self._saved = termios.tcgetattr(self._in)
        mode = termios.tcgetattr(self._in)
        mode[0] &= ~(termios.BRKINT | termios.ICRNL | termios.INPCK | termios.ISTRIP | termios.IXON)
        mode[1] |= termios.OPOST | termios.ONLCR
        mode[3] &= ~(termios.ECHO | termios.ICANON | termios.IEXTEN | termios.ISIG)
        mode[6][termios.VMIN] = 1
        mode[6][termios.VTIME] = 0
        termios.tcsetattr(self._in, termios.TCSADRAIN, mode)

    def close(self) -> None:
        self._erase()
        if self._saved is not None:
            import termios

            try:
                termios.tcsetattr(self._in, termios.TCSADRAIN, self._saved)
            except (termios.error, OSError):
                pass
            self._saved = None

    @property
    def cols(self) -> int:
        try:
            return max(20, os.get_terminal_size(self._out).columns)
        except OSError:
            return 80

    # styles

    def _fg(self, rgb: tuple[int, int, int]) -> str:
        return f"38;2;{rgb[0]};{rgb[1]};{rgb[2]}" if self._depth > 256 else f"38;5;{text.cube(rgb)}"

    def _bg(self, rgb: tuple[int, int, int]) -> str:
        return f"48;2;{rgb[0]};{rgb[1]};{rgb[2]}" if self._depth > 256 else f"48;5;{text.cube(rgb)}"

    @staticmethod
    def _styled(body: str, style: str) -> str:
        if not body or not style:
            return body
        return f"\x1b[{_SGR[style]}m{body}\x1b[0m"

    def _linked(self, body: str, style: str) -> str:
        """Text in its style, with each address also a link a click opens."""
        out, at = "", 0
        for found in _ADDRESS.finditer(body):
            address = found.group(0).rstrip(".,;:)")
            out += self._styled(body[at : found.start()], style)
            out += f"\x1b]8;;{address}\x1b\\" + self._styled(address, style) + "\x1b]8;;\x1b\\"
            at = found.start() + len(address)
        return out + self._styled(body[at:], style)

    def _strong(self, row: str, item: Item) -> str:
        """A row of prose, with the item's bold phrase bold where the row holds it whole."""
        if not item.strong or item.strong not in row:
            return self._linked(row, item.style)
        before, _, after = row.partition(item.strong)
        return self._linked(before, item.style) + self._styled(item.strong, "bold") + self._linked(after, item.style)

    # printing

    def _render(self, item: Item, cols: int, unplaced: list[str]) -> list[str]:
        """An item as the rows written for it."""
        if item == BLANK or not (item.prefix or item.text):
            return [""]
        lead = self._styled(item.prefix, item.lead) if item.prefix.strip() else item.prefix
        indent = " " * cells(item.prefix)
        room = cols - cells(item.prefix)
        if item.value:
            if item.whole or cells(item.text) <= room or not item.prefix.strip():
                return [lead + self._linked(item.text, item.style)]
            # one that does not fit starts on the row below its label, at the value column
            return [self._styled(item.prefix.rstrip(), item.lead), indent + self._linked(item.text, item.style)]
        # A tool's name stands dim at the right edge of its line, on the line's last row, so
        # that the sentence itself is never parted. Where it does not fit, and under 80
        # columns, it goes on the line after the answer.
        held = wrap(item.text, room, room)
        tool = item.tool if item.tool and cols >= 80 and cells(held[-1]) + cells(item.tool) + 2 <= room else None
        if item.tool and tool is None:
            unplaced.append(item.tool)
        out = []
        for at, row in enumerate(held):
            written = (lead if at == 0 else indent) + self._strong(row, item)
            if tool and at == len(held) - 1:
                written += " " * (room - cells(row) - cells(tool)) + self._styled(tool, "dim")
            out.append(written)
        return out

    def emit(self, items: Sequence[Item]) -> list[str]:
        """Print these lines above the input area. Gives back the tools' names that were not
        shown at the right edge."""
        unplaced: list[str] = []
        if not items:
            return unplaced
        cols = self.cols
        written = ""
        for item in items:
            written += "".join(row + "\n" for row in self._render(item, cols, unplaced))
        self._erase()
        self.writer.write(written)
        return unplaced

    def echo(self, mark: str, line: str) -> Item:
        return Item(text=f"{mark} {clean(line)}", style="dim", value=True)

    # the banner

    def _fish_row(self, drawing: Sequence[str], at: int) -> str:
        top, bottom = drawing[2 * at], drawing[2 * at + 1]
        out = ""
        for above, below in zip(top, bottom, strict=True):
            upper, lower = text.FISH_COLOURS[above], text.FISH_COLOURS[below]
            if upper is None and lower is None:
                out += " "
            elif lower is None:
                out += f"\x1b[{self._fg(upper)}m▀\x1b[0m"  # type: ignore[arg-type]
            elif upper is None:
                out += f"\x1b[{self._fg(lower)}m▄\x1b[0m"
            elif upper == lower:
                out += f"\x1b[{self._fg(upper)}m█\x1b[0m"
            else:
                out += f"\x1b[{self._fg(upper)};{self._bg(lower)}m▀\x1b[0m"
        return out

    def _pause(self, seconds: float) -> None:
        """Wait, unless a key is pressed first. The key is not taken."""
        if self._held:
            return
        try:
            select.select([self._in], [], [], seconds)
        except (OSError, ValueError):
            time.sleep(seconds)

    def banner(self, *, first: bool, version: str, tools: str | None) -> None:
        cols = self.cols
        name = self._styled("poisson labs", "bold") + "  " + self._styled(version, "dim")
        if not first:
            bars = f"\x1b[{self._fg(text.COBALT)}m{text.BARS}\x1b[0m\n" if self._depth >= 256 and self.writer.unicode else ""
            self.writer.write(bars + name + "\n" + (self._styled(tools, "dim") + "\n" if tools else ""))
            return
        if self._depth < 256 or cols < 40 or not self.writer.unicode:
            # without the fish: the name line and the tools line as plain text
            self.writer.write(f"poisson labs  {version}\n" + (f"{tools}\n" if tools else ""))
            return
        room = cols - BESIDE
        shown = "poisson labs  " + version
        if cells(shown) > room:
            name = self._styled(shown[:room], "bold")
        beside = tools if tools and cells(tools) <= room else None
        left = " " * FISH_LEFT
        gap = " " * (BESIDE - FISH_LEFT - 16)
        written = ""
        for at in range(5):
            right = name if at == 1 else self._styled(beside, "dim") if at == 2 and beside else ""
            written += left + self._fish_row(text.FISH, at) + (gap + right if right else "") + "\n"
        self.writer.write(written)
        # it blinks once, before anything under the banner is printed: its eyes are on the third row
        self._pause(0.25)
        self.writer.write(f"\x1b[3A\r{left}{self._fish_row(text.FISH_BLINKED, 2)}\x1b[3B\r")
        self._pause(0.15)
        self.writer.write(f"\x1b[3A\r{left}{self._fish_row(text.FISH, 2)}\x1b[3B\r")
        if tools and not beside:
            self.writer.write(self._styled(tools, "dim") + "\n")

    # keys

    def _fill(self, wait: float | None) -> bool:
        """Read what was typed, waiting at most `wait` seconds for it, or for as long as it
        takes when `wait` is `None`."""
        try:
            ready, _, _ = select.select([self._in], [], [], wait if wait is None else max(0.0, wait))
        except InterruptedError:
            return False
        if not ready:
            return False
        try:
            data = os.read(self._in, 4096)
        except InterruptedError:
            return False
        if not data:
            raise Leave(0)
        self._held += data
        return True

    def key(self, wait: float | None) -> str | None:
        """The next key: its name, or the character typed. `None` when none came in time."""
        if not self._held and not self._fill(wait):
            return None
        first = bytes(self._held[:1])
        if first == b"\x1b":
            if len(self._held) == 1:
                self._fill(0.05)  # a lone Esc is one that nothing follows
            if len(self._held) > 1 and self._held[1:2] in (b"[", b"O"):
                at = 2
                while True:
                    if at >= len(self._held) and not self._fill(0.05):
                        break
                    if 0x40 <= self._held[at] <= 0x7E:
                        at += 1
                        break
                    at += 1
                body = bytes(self._held[2:at]).decode("ascii", "replace")
                del self._held[:at]
                return _CSI.get(body, "")
            del self._held[:1]
            return "esc"
        if first in _KEYS:
            del self._held[:1]
            return _KEYS[first]
        if first[0] < 0x20:
            del self._held[:1]
            return ""
        size = 1 if first[0] < 0x80 else 2 if first[0] >> 5 == 0b110 else 3 if first[0] >> 4 == 0b1110 else 4 if first[0] >> 3 == 0b11110 else 1
        while len(self._held) < size and self._fill(0.05):
            pass
        typed = bytes(self._held[:size]).decode("utf-8", "replace")
        del self._held[:size]
        return clean(typed)

    def struck(self) -> bool:
        """Whether Ctrl-C was typed while the chat did something else. It is taken, with what was typed
        of its line before it; every line that Enter had ended, and what was typed after it, stays for
        the next question or prompt."""
        while self._fill(0.0):
            pass
        typed = re.split(rb"(?<=[\r\n])", bytes(self._held))
        self._held[:] = b"".join(line[line.rfind(b"\x03") + 1 :] for line in typed)
        return any(b"\x03" in line for line in typed)

    # the input area

    def _erase(self) -> None:
        """Take the input area off the screen. What is above it stays."""
        if not self._shown:
            return
        self.writer.write((f"\x1b[{self._above}A" if self._above else "") + "\r\x1b[J")
        self._shown = False

    def _draw(self, menu: Sequence[tuple[str, str, bool]], line: str, at: int, hint: str, status: str) -> None:
        """Draw the input area where it stands: the menu when it is open, a hairline, the
        prompt with what is typed, and the status line."""
        cols = self.cols
        written = (f"\x1b[{self._above}A" if self._shown and self._above else "") + "\r\x1b[J"
        running = []
        for row in self.above():
            # A row wider than the window is wrapped under its word, as an answer's line is.
            row = clean(row)
            if cells(row) < cols or cols <= 24:
                running.append(row[: cols - 1])
                continue
            room = cols - 1 - 12
            running += [(row[:12] if at == 0 else " " * 12) + part for at, part in enumerate(wrap(row[12:].lstrip(), room, room))]
        for row in running:
            written += row + "\n"
        widest = max((cells(name) for name, _, _ in menu), default=0)
        for name, one_line, chosen in menu:
            row = "  " + name.ljust(widest) + "  "
            written += self._styled(row, "bold" if chosen else "") + self._styled(one_line[: max(0, cols - cells(row))], "dim") + "\n"
        written += self._styled("─" * cols, "dim") + "\n"
        room = cols - 3
        start = max(0, at - room)
        seen = line[start : start + room]
        written += "› " + (seen if line else self._styled(hint[:room], "dim")) + "\n"
        written += self._styled(status[: cols - 1], "dim")
        column = 2 + cells(line[start:at])
        written += "\x1b[1A\r" + (f"\x1b[{column}C" if column else "")
        self.writer.write(written)
        self._above = len(running) + len(menu) + 1
        self._shown = True

    def prompt(self, hint: Callable[[], str], status: Callable[[], str], recall: Sequence[str], idle: Callable[[], None]) -> str:
        """The next line typed. Raises `Leave` when the developer leaves."""
        line, at = "", 0
        lines = list(recall)
        back = len(lines)  # which recalled line is shown; `len(lines)` is the line being typed
        draft = ""
        closed = False  # the menu, closed by Esc until the line changes
        search: str | None = None
        found: str | None = None
        skip = 0

        def menu() -> list[tuple[str, str, bool]]:
            if search is not None or closed or not line.startswith("/") or any(ch.isspace() for ch in line) or self.cols < 60:
                return []
            names = [name for name in text.NAMES if name.startswith(line)]
            return [(name, text.ONE_LINE[name], n == 0) for n, name in enumerate(names)]

        def look() -> str | None:
            matches = [one for one in reversed(lines) if search and search in one]
            return matches[min(skip, len(matches) - 1)] if matches else None

        def draw() -> None:
            if search is None:
                self._draw(menu(), line, at, hint(), status())
            else:
                shown = found or ""
                self._draw([], shown, len(shown), "", f"search: {search}" + ("" if found or not search else " · no match"))

        draw()
        while True:
            key = self.key(1.0)
            if key is None:
                if idle() or not self._shown:
                    draw()
                continue
            if key != "ctrl-c":
                self._last_ctrl_c = 0.0
            if search is not None:
                if key == "enter":
                    line, search = (found if found is not None else line), None
                    at = len(line)
                elif key in ("esc", "ctrl-c"):
                    search = None
                elif key == "ctrl-r":
                    skip += 1
                elif key == "backspace":
                    search, skip = search[:-1], 0
                elif key and len(key) == 1:
                    search, skip = search + key, 0
                found = look() if search is not None else None
                draw()
                continue
            before = line
            if key == "enter":
                self._erase()
                if line.strip():
                    self.writer.write("".join(row + "\n" for row in self._render(self.echo("›", line), self.cols, [])))
                return line
            if key == "ctrl-d":
                if not line:
                    raise Leave(0)
            elif key == "ctrl-c":
                if line:
                    line, at, back = "", 0, len(lines)
                elif self.on_interrupt is not None and self.on_interrupt():
                    self._last_ctrl_c = 0.0
                elif time.monotonic() - self._last_ctrl_c <= 2.0:
                    raise Leave(130)
                else:
                    self._last_ctrl_c = time.monotonic()
                    self.emit([Item(text=text.CTRL_C_AGAIN, style="dim")])
            elif key == "esc":
                if menu():
                    closed = True
                else:
                    line, at, back = "", 0, len(lines)
            elif key == "tab" or (key == "right" and at == len(line) and menu()):
                names = menu()
                if names:
                    line = names[0][0] + (" " if names[0][0] in text.TAKES_MORE else "")
                    at = len(line)
            elif key == "up":
                if back > 0:
                    if back == len(lines):
                        draft = line
                    back -= 1
                    line = lines[back]
                    at = len(line)
            elif key == "down":
                if back < len(lines):
                    back += 1
                    line = draft if back == len(lines) else lines[back]
                    at = len(line)
            elif key == "ctrl-r":
                search, found, skip = "", None, 0
            elif key == "backspace":
                if at:
                    line, at = line[: at - 1] + line[at:], at - 1
            elif key == "delete":
                line = line[:at] + line[at + 1 :]
            elif key == "left":
                at = max(0, at - 1)
            elif key == "right":
                at = min(len(line), at + 1)
            elif key == "home":
                at = 0
            elif key == "end":
                at = len(line)
            elif key == "ctrl-u":
                line, at = line[at:], 0
            elif key == "ctrl-k":
                line = line[:at]
            elif key == "ctrl-w":
                cut = len(line[:at].rstrip())
                cut = line.rfind(" ", 0, cut) + 1
                line, at = line[:cut] + line[at:], cut
            elif key and len(key) == 1:
                line, at = line[:at] + key + line[at:], at + 1
            if line != before:
                closed = False
            draw()

    def ask(self, question: str) -> bool:
        """A `[y/N]` question on its own row, answered with what is typed and Enter. Only `y`
        is yes; Esc, Ctrl-C and Ctrl-D are no."""
        self.answered = self.answer(question)
        return self.answered == "y"

    def answer(self, question: str) -> str:
        """What was typed at a question on its own row, ended with Enter; `""` for nothing typed
        and for Esc, Ctrl-C and Ctrl-D."""
        self._erase()
        self.writer.write(clean(question) + " ")
        typed = ""
        while True:
            key = self.key(None)
            if key == "enter":
                break
            if key in ("esc", "ctrl-c", "ctrl-d"):
                typed = ""
                break
            if key == "backspace":
                if typed:
                    typed = typed[:-1]
                    self.writer.write("\b \b")
            elif key and len(key) == 1:
                typed += key
                self.writer.write(key)
        self.writer.write("\n")
        return typed.strip()

    def choose(self, question: str, allowed: str) -> str:
        """One key of `allowed`, read as it is typed, with no Enter. Enter, Esc, Ctrl-C and
        Ctrl-D give `""`; any other key is passed over."""
        self._erase()
        self.writer.write(clean(question))
        while True:
            key = self.key(None)
            if key in ("enter", "esc", "ctrl-c", "ctrl-d"):
                self.writer.write("\n")
                return ""
            if key and len(key) == 1 and key in allowed:
                self.writer.write(key + "\n")
                return key

    def secret(self, question: str) -> str | None:
        """A line typed after the question and ended with Enter, with nothing typed drawn: not the
        keys, not a mark for each. `None` for Esc, Ctrl-C or Ctrl-D."""
        self._erase()
        self.writer.write(clean(question) + " ")
        typed = ""
        while True:
            key = self.key(None)
            if key == "enter":
                self.writer.write("\n")
                return typed
            if key in ("esc", "ctrl-c", "ctrl-d"):
                self.writer.write("\n")
                return None
            if key == "backspace":
                typed = typed[:-1]
            elif key == "ctrl-u":
                typed = ""
            elif key and len(key) == 1:
                typed += key

    def read_line(self, question: str) -> str | None:
        """A line typed after the question and ended with Enter; `None` for Esc, Ctrl-C or
        Ctrl-D."""
        self._erase()
        self.writer.write(clean(question) + " ")
        typed = ""
        while True:
            key = self.key(None)
            if key == "enter":
                self.writer.write("\n")
                return typed
            if key in ("esc", "ctrl-c", "ctrl-d"):
                self.writer.write("\n")
                return None
            if key == "backspace":
                if typed:
                    typed = typed[:-1]
                    self.writer.write("\b \b")
            elif key and len(key) == 1:
                typed += key
                self.writer.write(key)

    @contextlib.contextmanager
    def outside(self) -> Iterator[None]:
        """A program of the person's own (an editor) runs on the terminal as it was before the
        chat took it; the chat takes it back after."""
        import termios

        self._erase()
        saved = self._saved
        if saved is not None:
            termios.tcsetattr(self._in, termios.TCSADRAIN, saved)
        try:
            yield
        finally:
            self._raw()

    def wait(self, worker: Thread, cancel: Event, limit: float) -> bool:
        """Wait for a model call under an input area that takes no line. Esc or Ctrl-C cancels
        it; any other key is ignored. Gives back whether it was cancelled."""
        deadline = time.monotonic() + limit
        cancelled = False
        self._draw([], "", 0, "", self._waiting)
        try:
            while worker.is_alive() and time.monotonic() < deadline:
                key = self.key(0.03)
                if key in ("esc", "ctrl-c"):
                    cancel.set()
                    cancelled = True
                    worker.join(2.0)
                    break
            if worker.is_alive():
                cancel.set()
        finally:
            self._erase()
        return cancelled

    _waiting = "Esc cancels"
