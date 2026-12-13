"""A small terminal, for F4's tests: it reads what the chat writes to a pseudo-terminal and keeps
what a person would see.

It keeps a window of rows and columns, the rows that have scrolled off its top (the scrollback),
each cell's character with its colours, bold, dim and reverse, which rows ran on into the next
by reaching the right edge, the window titles asked for, the links, and every request to switch
to the alternate screen. It answers the two questions a program may ask a terminal: where the
cursor is, and what kind of terminal this is.

It understands the sequences an inline terminal program uses: cursor moves, erasing, inserting
and deleting, scrolling, colours, and the private modes. A sequence it does not know is kept in
`unknown` and otherwise ignored. It never resizes.

Nothing here imports `poisson_labs`.
"""

from __future__ import annotations

import codecs
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, replace

Colour = tuple[object, ...] | None  # None, ("named", n), ("cube", n) or ("rgb", r, g, b)


@dataclass(frozen=True)
class Look:
    fg: Colour = None
    bg: Colour = None
    bold: bool = False
    dim: bool = False
    reverse: bool = False
    link: str | None = None


PLAIN = Look()


@dataclass
class Cell:
    ch: str = " "
    look: Look = PLAIN

    @property
    def blank(self) -> bool:
        return self.ch == " " and self.look.bg is None and not self.look.reverse


ALT_SCREEN_MODES = ("47", "1047", "1049")


class Screen:
    def __init__(self, cols: int, rows: int, reply: Callable[[bytes], None] | None = None) -> None:
        self.cols, self.rows = cols, rows
        self._reply = reply or (lambda data: None)
        self.grid: list[list[Cell]] = [self._row() for _ in range(rows)]
        self.ran_on: list[bool] = [False] * rows
        #: Rows that scrolled off the top, oldest first, each with whether it ran on.
        self.scrollback: list[tuple[list[Cell], bool]] = []
        self.x = self.y = 0
        self._pending = False
        self._look = PLAIN
        self._saved = (0, 0, PLAIN)
        self._top, self._bottom = 0, rows - 1
        self._autowrap = True
        self._decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self._state = "ground"
        self._buf = ""
        #: Every request to switch to the alternate screen, as the mode's number.
        self.alt_screen: list[str] = []
        #: Every time the whole window or the scrollback was erased, or the terminal reset.
        self.cleared: list[str] = []
        self.titles: list[str] = []
        self.links: list[str] = []
        self.unknown: list[str] = []
        self.bells = 0
        self.cursor_shown = True

    # --- reading -----------------------------------------------------------------------------

    def feed(self, data: bytes) -> None:
        for ch in self._decoder.decode(data):
            self._take(ch)

    def _take(self, ch: str) -> None:
        state = self._state
        if state == "ground":
            if ch == "\x1b":
                self._state, self._buf = "esc", ""
            elif ch < " " or ch == "\x7f":
                self._control(ch)
            elif "\x80" <= ch <= "\x9f":
                if ch == "\x9b":
                    self._state, self._buf = "csi", ""
                elif ch == "\x9d":
                    self._state, self._buf = "osc", ""
            else:
                self._put(ch)
        elif state == "esc":
            if ch == "[":
                self._state, self._buf = "csi", ""
            elif ch == "]":
                self._state, self._buf = "osc", ""
            elif ch in "P_^X":
                self._state, self._buf = "string", ""
            elif ch in "()*+#%":
                self._state = "esc-one"
            else:
                self._state = "ground"
                self._escape(ch)
        elif state == "esc-one":
            self._state = "ground"
        elif state == "csi":
            if "\x40" <= ch <= "\x7e":
                self._state = "ground"
                self._csi(self._buf, ch)
            elif ch == "\x1b":
                self._state, self._buf = "esc", ""
            elif ch < " ":
                self._control(ch)
            else:
                self._buf += ch
        elif state in ("osc", "string"):
            if ch == "\x07" or ch == "\x9c":
                self._state = "ground"
                if state == "osc":
                    self._osc(self._buf)
            elif ch == "\x1b":
                self._state = state + "-esc"
            else:
                self._buf += ch
        elif state in ("osc-esc", "string-esc"):
            was = state[:-4]
            self._state = "ground"
            if was == "osc":
                self._osc(self._buf)
            if ch != "\\":
                self._take("\x1b")
                self._take(ch)

    # --- writing a character -----------------------------------------------------------------

    def _row(self) -> list[Cell]:
        return [Cell() for _ in range(self.cols)]

    def _put(self, ch: str) -> None:
        if unicodedata.combining(ch):
            at = self.x - (0 if self._pending else 1)
            if at >= 0:
                self.grid[self.y][max(0, min(at, self.cols - 1))].ch += ch
            return
        wide = unicodedata.east_asian_width(ch) in ("W", "F")
        if self._pending and self._autowrap:
            self.ran_on[self.y] = True
            self.x = 0
            self._line_feed()
        self._pending = False
        self.grid[self.y][self.x] = Cell(ch, self._look)
        step = 2 if wide else 1
        if wide and self.x + 1 < self.cols:
            self.grid[self.y][self.x + 1] = Cell("", self._look)
        if self.x + step > self.cols - 1:
            self.x = self.cols - 1
            self._pending = True
        else:
            self.x += step

    def _control(self, ch: str) -> None:
        if ch == "\r":
            self.x, self._pending = 0, False
        elif ch in "\n\x0b\x0c":
            self._pending = False
            self._line_feed()
        elif ch == "\b":
            self.x, self._pending = max(0, self.x - 1), False
        elif ch == "\t":
            self.x, self._pending = min(self.cols - 1, (self.x // 8 + 1) * 8), False
        elif ch == "\x07":
            self.bells += 1

    def _line_feed(self) -> None:
        if self.y == self._bottom:
            self._scroll_up(1)
        elif self.y < self.rows - 1:
            self.y += 1

    def _scroll_up(self, count: int) -> None:
        for _ in range(count):
            row, ran_on = self.grid.pop(self._top), self.ran_on.pop(self._top)
            if self._top == 0:
                self.scrollback.append((row, ran_on))
            self.grid.insert(self._bottom, self._row())
            self.ran_on.insert(self._bottom, False)

    def _scroll_down(self, count: int) -> None:
        for _ in range(count):
            self.grid.pop(self._bottom)
            self.ran_on.pop(self._bottom)
            self.grid.insert(self._top, self._row())
            self.ran_on.insert(self._top, False)

    # --- sequences ---------------------------------------------------------------------------

    def _escape(self, ch: str) -> None:
        if ch == "7":
            self._saved = (self.x, self.y, self._look)
        elif ch == "8":
            self.x, self.y, self._look = self._saved
            self._pending = False
        elif ch == "M":
            if self.y == self._top:
                self._scroll_down(1)
            else:
                self.y = max(0, self.y - 1)
        elif ch == "D":
            self._line_feed()
        elif ch == "E":
            self.x = 0
            self._line_feed()
        elif ch == "c":
            self.cleared.append("reset")
            self.grid = [self._row() for _ in range(self.rows)]
            self.ran_on = [False] * self.rows
            self.x = self.y = 0
            self._look = PLAIN
        elif ch in "=>\\":
            pass
        else:
            self.unknown.append("ESC " + ch)

    def _csi(self, body: str, final: str) -> None:
        private = body[:1] if body[:1] in "?<>=" else ""
        params = body[len(private) :].rstrip(" !\"#$%&'()*+,-./")
        numbers = [int(p) if p.isdigit() else 0 for p in params.replace(":", ";").split(";")] if params else []

        def n(index: int = 0, default: int = 1) -> int:
            return numbers[index] if len(numbers) > index and numbers[index] else default

        if private:
            if private == "?" and final in "hl":
                for mode in params.split(";"):
                    if mode in ALT_SCREEN_MODES and final == "h":
                        self.alt_screen.append(mode)
                    elif mode == "25":
                        self.cursor_shown = final == "h"
                    elif mode == "7":
                        self._autowrap = final == "h"
            elif private == "?" and final == "n" and params == "6":
                self._reply(f"\x1b[?{self.y + 1};{self.x + 1}R".encode())
            return
        self._pending = False if final in "ABCDEFGHfdJKLMPX@" else self._pending
        if final == "m":
            self._sgr(params)
        elif final == "A":
            self.y = max(0, self.y - n())
        elif final == "B":
            self.y = min(self.rows - 1, self.y + n())
        elif final == "C":
            self.x = min(self.cols - 1, self.x + n())
        elif final == "D":
            self.x = max(0, self.x - n())
        elif final == "E":
            self.x, self.y = 0, min(self.rows - 1, self.y + n())
        elif final == "F":
            self.x, self.y = 0, max(0, self.y - n())
        elif final == "G":
            self.x = max(0, min(self.cols - 1, n() - 1))
        elif final == "d":
            self.y = max(0, min(self.rows - 1, n() - 1))
        elif final in "Hf":
            self.y = max(0, min(self.rows - 1, n(0) - 1))
            self.x = max(0, min(self.cols - 1, n(1) - 1))
        elif final == "J":
            self._erase_display(numbers[0] if numbers else 0)
        elif final == "K":
            self._erase_line(numbers[0] if numbers else 0)
        elif final == "X":
            for at in range(self.x, min(self.cols, self.x + n())):
                self.grid[self.y][at] = Cell(" ", replace(PLAIN, bg=self._look.bg))
        elif final == "P":
            row = self.grid[self.y]
            count = min(n(), self.cols - self.x)
            del row[self.x : self.x + count]
            row.extend(Cell() for _ in range(count))
        elif final == "@":
            row = self.grid[self.y]
            count = min(n(), self.cols - self.x)
            for _ in range(count):
                row.insert(self.x, Cell())
            del row[self.cols :]
        elif final == "L":
            if self._top <= self.y <= self._bottom:
                for _ in range(n()):
                    self.grid.pop(self._bottom)
                    self.ran_on.pop(self._bottom)
                    self.grid.insert(self.y, self._row())
                    self.ran_on.insert(self.y, False)
        elif final == "M":
            if self._top <= self.y <= self._bottom:
                for _ in range(n()):
                    self.grid.pop(self.y)
                    self.ran_on.pop(self.y)
                    self.grid.insert(self._bottom, self._row())
                    self.ran_on.insert(self._bottom, False)
        elif final == "S":
            self._scroll_up(n())
        elif final == "T":
            self._scroll_down(n())
        elif final == "r":
            self._top = max(0, n(0) - 1)
            self._bottom = min(self.rows - 1, n(1, self.rows) - 1)
            self.x = self.y = 0
        elif final == "s":
            self._saved = (self.x, self.y, self._look)
        elif final == "u":
            self.x, self.y, self._look = self._saved
        elif final == "n":
            if params == "6":
                self._reply(f"\x1b[{self.y + 1};{self.x + 1}R".encode())
            elif params == "5":
                self._reply(b"\x1b[0n")
        elif final == "c":
            if not params or params == "0":
                self._reply(b"\x1b[?6c")
        elif final in "tqhl":
            pass
        else:
            self.unknown.append(f"CSI {body} {final}")

    def _erase_line(self, how: int) -> None:
        row = self.grid[self.y]
        blank = replace(PLAIN, bg=self._look.bg)
        if how == 0:
            span = range(self.x, self.cols)
            self.ran_on[self.y] = False
        elif how == 1:
            span = range(0, self.x + 1)
        else:
            span = range(0, self.cols)
            self.ran_on[self.y] = False
        for at in span:
            row[at] = Cell(" ", blank)

    def _erase_display(self, how: int) -> None:
        if how == 0:
            self._erase_line(0)
            for y in range(self.y + 1, self.rows):
                self.grid[y] = self._row()
                self.ran_on[y] = False
        elif how == 1:
            self._erase_line(1)
            for y in range(0, self.y):
                self.grid[y] = self._row()
                self.ran_on[y] = False
        elif how == 2:
            self.cleared.append("window")
            self.grid = [self._row() for _ in range(self.rows)]
            self.ran_on = [False] * self.rows
        elif how == 3:
            self.cleared.append("scrollback")
            self.scrollback.clear()

    def _sgr(self, params: str) -> None:
        codes = [int(p) if p.isdigit() else 0 for p in params.replace(":", ";").split(";")] if params else [0]
        look = self._look
        at = 0
        while at < len(codes):
            code = codes[at]
            if code == 0:
                look = replace(PLAIN, link=look.link)
            elif code == 1:
                look = replace(look, bold=True)
            elif code == 2:
                look = replace(look, dim=True)
            elif code == 22:
                look = replace(look, bold=False, dim=False)
            elif code == 7:
                look = replace(look, reverse=True)
            elif code == 27:
                look = replace(look, reverse=False)
            elif 30 <= code <= 37 or 90 <= code <= 97:
                look = replace(look, fg=("named", code))
            elif code == 39:
                look = replace(look, fg=None)
            elif 40 <= code <= 47 or 100 <= code <= 107:
                look = replace(look, bg=("named", code))
            elif code == 49:
                look = replace(look, bg=None)
            elif code in (38, 48):
                colour: Colour = None
                if codes[at + 1 : at + 2] == [5] and len(codes) > at + 2:
                    colour = ("cube", codes[at + 2])
                    at += 2
                elif codes[at + 1 : at + 2] == [2] and len(codes) > at + 4:
                    rgb = codes[at + 2 : at + 5] if ":" not in params or len(codes) <= at + 5 else codes[-3:]
                    colour = ("rgb", *rgb)
                    at = len(codes) if ":" in params else at + 4
                look = replace(look, fg=colour) if code == 38 else replace(look, bg=colour)
            at += 1
        self._look = look

    def _osc(self, body: str) -> None:
        kind, _, rest = body.partition(";")
        if kind in ("0", "1", "2"):
            self.titles.append(rest)
        elif kind == "8":
            _, _, address = rest.partition(";")
            self._look = replace(self._look, link=address or None)
            if address:
                self.links.append(address)

    # --- what a person sees ------------------------------------------------------------------

    @staticmethod
    def _text(row: list[Cell]) -> str:
        return "".join(cell.ch for cell in row).rstrip()

    def window(self) -> list[str]:
        """The rows of the window, top to bottom."""
        return [self._text(row) for row in self.grid]

    def all_rows(self) -> list[tuple[list[Cell], bool]]:
        """Every row a person could scroll to: the scrollback, then the window."""
        return [*self.scrollback, *zip(self.grid, self.ran_on, strict=True)]

    def lines(self) -> list[str]:
        """Every row a person could scroll to, as text, rows as the terminal shows them."""
        return [self._text(row) for row, _ in self.all_rows()]

    def logical(self) -> list[str]:
        """The same, with each row that ran on at the right edge joined to the row below it:
        what a person would get by copying the text."""
        out: list[str] = []
        joined = ""
        for row, ran_on in self.all_rows():
            if ran_on:
                joined += "".join(cell.ch for cell in row)
            else:
                out.append((joined + self._text(row)).rstrip())
                joined = ""
        if joined:
            out.append(joined.rstrip())
        return out

    def text(self) -> str:
        return "\n".join(self.lines())

    def cells(self) -> list[list[Cell]]:
        return [row for row, _ in self.all_rows()]

    def window_text(self) -> str:
        return "\n".join(self.window())
