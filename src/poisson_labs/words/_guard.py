"""The guard: a model's sentences are shown only when every number, bound, verdict word and name
in them is in the tool's output.

It is strict and deterministic. It reads the answer's allowed set and nothing else of the
answer; it reads no file, no clock and no network; it drops what a model wrote whole and never
repairs it. It checks tokens, not meaning: a sentence built only from allowed tokens
passes, whatever it pairs with what.

Two entries share one reading of a sentence:

- `guard`: a number passes when the tool gave it, in its class.
- `guard_no_numbers`: the same with check 2 as "no number": any number drops the sentence.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from . import _text as text
from ._clean import is_control
from ._objects import Guarded

# --- matching is on lowercase, NFKC, with curly quotes made straight ------------------------------

_QUOTES = str.maketrans({"“": '"', "”": '"', "„": '"', "‟": '"', "«": '"', "»": '"', "‘": "'", "’": "'", "‚": "'", "‛": "'"})


def normal(sentence: str) -> str:
    return unicodedata.normalize("NFKC", sentence).translate(_QUOTES)


# --- check 1: shape -------------------------------------------------------------------------------

_MARKDOWN = re.compile(
    r"\*"  # bold, emphasis, a starred list item
    r"|```"  # a code fence
    r"|\[[^\]]*\]\([^)]*\)"  # a link
    r"|^\s*#{1,6}\s"  # a heading
    r"|^\s*[-+]\s"  # a list item
    r"|^\s*>\s"  # a quotation
)


def _plain(sentence: Any) -> bool:
    """One plain sentence: text, not blank, at most 240 characters, with no line break, no
    control character, no Markdown and no escape sequence."""
    if not isinstance(sentence, str) or not sentence.strip() or len(sentence) > text.SENTENCE_CAP:
        return False
    if any(is_control(ch) for ch in sentence):
        return False
    return _MARKDOWN.search(sentence) is None


# --- what a sentence is broken into ---------------------------------------------------------------


@dataclass
class _Token:
    kind: str  # "word", "number", "name"
    text: str  # a word in lowercase; a name as written; a number's digits
    #: Punctuation stands between this token and the next: a phrase does not run across it.
    stop: bool = False
    value: Decimal | None = None  # a number's value; `None` for a share or a multiple
    cls: str = "count"
    approximate: bool = False  # `~24`


#: A span in backticks or in quotes is a name. An apostrophe inside a word opens no quote.
_QUOTED = re.compile(r"`([^`]*)`|\"([^\"]*)\"|(?<![\w'])'([^']+)'(?![\w'])")
_NUMBER = re.compile(r"^(?P<lead>[~$]{0,2})(?P<digits>\d[\d,]*(?:\.\d+)?|\.\d+)(?P<unit>%|pts)?$")
_GROUPED = re.compile(r"^\d{1,3}(?:,\d{3})+(?:\.\d+)?$")
_NAME_MARK = re.compile(r"[_/:#@\\]|\.[^\W\d_]")
#: Marks inside a token: the odd pieces of a split are the marks, the even ones the text.
_JOINED = re.compile(r"([^\w$%~.,]+|[.,](?!\d)|(?<!\d)[.,])")
_JOINS = re.compile(r"[-'‐‑]+")
_LEAD = "([{<\"'`“‘—–-,;:!?…"
_TRAIL = ".,;:!?)]}>\"'`”’—–-…"
_STOPS = frozenset(".,;:!?()[]{}—–…")


def number_value(digits: str) -> Decimal | None:
    """The value of a number as written: `1,746` and `1746` are one number. Separators that
    group nothing (`17,46`) name no number."""
    if "," in digits:
        if not _GROUPED.match(digits):
            return None
        digits = digits.replace(",", "")
    try:
        return Decimal(digits)
    except InvalidOperation:
        return None


def _number_word(word: str) -> tuple[bool, Decimal | None]:
    """Whether a word is a number word or an ordinal (or two joined by a hyphen, `twenty-one`),
    and the number it names."""
    if word in text.NUMBER_WORDS:
        named = text.NUMBER_WORDS[word]
        return True, None if named is None else Decimal(named)
    parts = word.split("-")
    if len(parts) == 2 and all(part in text.NUMBER_WORDS for part in parts):
        tens, unit = (text.NUMBER_WORDS[part] for part in parts)
        if tens is not None and unit is not None and tens in range(20, 100, 10) and 0 < unit < 10:
            return True, Decimal(tens + unit)
        return True, None
    return False, None


def _strip(raw: str) -> tuple[str, bool, bool]:
    """A token without the punctuation round it, and whether punctuation stood before it and
    after it."""
    start, end = 0, len(raw)
    while start < end and raw[start] in _LEAD:
        start += 1
    while end > start and raw[end - 1] in _TRAIL:
        end -= 1
    # A full stop that starts a decimal (`.5`) is the number's.
    if start > 0 and raw[start - 1] == "." and start < end and raw[start].isdigit():
        start -= 1
    before = any(ch in _STOPS for ch in raw[:start])
    after = any(ch in _STOPS for ch in raw[end:])
    return raw[start:end], before, after


def _tokens(sentence: str) -> list[_Token]:
    """A sentence's tokens, in order. Names are kept as written; words are lowercase."""
    out: list[_Token] = []

    def stop_last() -> None:
        if out:
            out[-1].stop = True

    def one(core: str, after: bool) -> None:
        """One piece of text with no space in it and no punctuation round it."""
        found = _NUMBER.match(core)
        if found:
            lead, unit = found["lead"], found["unit"]
            cls = "money" if "$" in lead else "percent" if unit == "%" else "points" if unit == "pts" else "count"
            out.append(_Token("number", found["digits"], stop=after, value=number_value(found["digits"]), cls=cls, approximate="~" in lead))
            return
        lowered = core.lower()
        for ending in ("'s", "'"):
            if lowered.endswith(ending) and len(lowered) > len(ending):
                core, lowered = core[: -len(ending)], lowered[: -len(ending)]
                break
        is_number, value = _number_word(lowered)
        if is_number:
            out.append(_Token("number", lowered, stop=after, value=value))
            return
        if _NAME_MARK.search(core) or (any(ch.isalpha() for ch in core) and any(ch.isdigit() for ch in core)):
            out.append(_Token("name", core, stop=after))
            return
        # What is left is words, joined by punctuation or not. Each is read as a word of its
        # own, so no word and no number hides behind a dash. A hyphen or an apostrophe joins
        # (`very-sure` is `very sure`); any other mark stands between, as a comma would.
        pieces = _JOINED.split(core)
        if len(pieces) == 1:
            if any(ch.isdigit() for ch in core):
                # Digits that are no number as written (`24.31.7`): a number no tool gave.
                out.append(_Token("number", core, stop=after, value=None))
            else:
                out.append(_Token("word", lowered, stop=after))
            return
        for index in range(0, len(pieces), 2):
            last = index == len(pieces) - 1
            joins = last or _JOINS.fullmatch(pieces[index + 1]) is not None
            if pieces[index]:
                one(pieces[index], after if last else not joins)
            elif not last and not joins and out:
                out[-1].stop = True

    def plain(piece: str) -> None:
        for raw in piece.split():
            core, before, after = _strip(raw)
            if before:
                stop_last()
            if not core:
                if raw.strip(_LEAD + _TRAIL) == "" and any(ch in _STOPS for ch in raw):
                    stop_last()
                continue
            if core == "%":
                # `16.9 %`: the sign is the number's.
                if out and out[-1].kind == "number" and out[-1].cls == "count":
                    out[-1].cls = "percent"
                continue
            if core == "~":
                out.append(_Token("word", "~", stop=after))
                continue
            while core.startswith("~") and len(core) > 1 and not _NUMBER.match(core):
                # A tilde before a word (`~twenty`) approximates as one before digits does.
                out.append(_Token("word", "~"))
                core = core[1:]
            one(core, after)
        return

    at = 0
    for found in _QUOTED.finditer(sentence):
        plain(sentence[at : found.start()])
        name = next(group for group in found.groups() if group is not None)
        out.append(_Token("name", name))
        at = found.end()
    plain(sentence[at:])
    _classes(out)
    return out


def _classes(tokens: list[_Token]) -> None:
    """A number's class from the word after it: `percent`; `points`, `pts`, `percentage
    points`. `$`, `%` and `pts` written on the number were read with it."""
    for index, token in enumerate(tokens):
        if token.kind != "number" or token.cls != "count":
            continue
        after = [later.text if later.kind == "word" else None for later in tokens[index + 1 : index + 3]] + [None, None]
        if after[0] == "percent":
            token.cls = "percent"
        elif after[0] in ("points", "pts") or (after[0] == "percentage" and after[1] == "points"):
            token.cls = "points"


def _phrase_at(tokens: list[_Token], at: int, phrase: tuple[str, ...]) -> bool:
    """Whether the words of `phrase` stand at `at`, one after another with nothing between."""
    if at < 0 or at + len(phrase) > len(tokens):
        return False
    for offset, word in enumerate(phrase):
        token = tokens[at + offset]
        if token.kind != "word" or token.text != word:
            return False
        if token.stop and offset < len(phrase) - 1:
            return False
    return True


def _split(phrases: Iterable[str]) -> list[tuple[str, ...]]:
    """Phrases as tuples of words, the longest first, so `very sure` is found before `sure`."""
    return sorted((tuple(phrase.split()) for phrase in phrases), key=len, reverse=True)


_VERDICTS = _split(text.VERDICT_WORDS)
_BOUNDS = _split(text.BOUND_PHRASES)
_APPROXIMATIONS = _split(text.APPROXIMATIONS)
_UNUSED = _split(tuple(text.FORBIDDEN) + text.JUDGEMENT_WORDS)
_QUANTIFIERS = frozenset(text.QUANTIFIERS)
_COUNTED_AS = {"count": ("count", "seed", "step")}


# --- what an answer allows --------------------------------------------------------------------------


class _Held:
    """An answer's allowed set, read once. A pair that is not a pair, or a number that is not
    one, allows nothing."""

    def __init__(self, allowed: Any) -> None:
        self.numbers: set[tuple[Decimal, str]] = set()
        self.bounds: set[tuple[Decimal, str]] = set()
        for held, pairs in ((self.numbers, getattr(allowed, "numbers", ())), (self.bounds, getattr(allowed, "bounds", ()))):
            for pair in pairs or ():
                try:
                    printed, cls = pair
                    value = number_value(normal(printed).strip()) if isinstance(printed, str) else None
                except (TypeError, ValueError):
                    continue
                if value is not None and isinstance(cls, str):
                    held.add((value, cls))
        self.verdict_words = {" ".join(normal(word).lower().split()) for word in getattr(allowed, "verdict_words", ()) or () if isinstance(word, str)}
        self.names = {normal(name) for name in getattr(allowed, "names", ()) or () if isinstance(name, str)}


# --- the checks -----------------------------------------------------------------------------------


def _failing(sentence: str, held: _Held, *, numbers: bool) -> set[int]:
    """The checks, 2 to 8, that one sentence fails."""
    tokens = _tokens(normal(sentence))
    failed: set[int] = set()
    used: set[int] = set()  # words that are part of a verdict phrase or a bound's phrase

    for index, token in enumerate(tokens):
        if token.kind == "name":
            # 7. Names: case for case.
            if token.text not in held.names:
                failed.add(7)
            continue
        if token.kind != "number":
            continue
        # 2. Numbers: with its class, equal to an allowed number of that class. A count may be
        #    a count, a seed or a step. No arithmetic: nothing is worked out here.
        if not numbers:
            failed.add(2)
        elif token.value is None or not any((token.value, cls) in held.numbers for cls in _COUNTED_AS.get(token.cls, (token.cls,))):
            failed.add(2)
        if token.approximate:
            failed.add(5)
        # 4. Bounds: a comparison phrase directly before a number. The number is one of the
        #    answer's bounds, and the phrase one of that bound's directions.
        for phrase in _BOUNDS:
            start = index - len(phrase)
            if _phrase_at(tokens, start, phrase) and not tokens[index - 1].stop:
                used.update(range(start, index))
                said = " ".join(phrase)
                if not any(token.value == value and said in text.DIRECTIONS.get(kind, ()) for value, kind in held.bounds):
                    failed.add(4)
                break

    index = 0
    while index < len(tokens):
        # 3. Verdict words: the longest phrase first, so `not resolved` is not `resolved`.
        for phrase in _VERDICTS:
            if _phrase_at(tokens, index, phrase):
                if " ".join(phrase) not in held.verdict_words:
                    failed.add(3)
                used.update(range(index, index + len(phrase)))
                index += len(phrase) - 1
                break
        index += 1

    for index, token in enumerate(tokens):
        if token.kind != "word":
            continue
        # 5. Approximations: none. `just over` and `just under` are found though a bound's
        #    phrase holds their second word.
        if token.text == "~" or any(_phrase_at(tokens, index, phrase) for phrase in _APPROXIMATIONS):
            failed.add(5)
        if index in used:
            continue
        # 6. Quantifiers: none. `no` before a noun is one; `no` inside `no significant change`
        #    is the verdict phrase, and `most` inside a bound's `at most` is the bound's.
        if token.text in _QUANTIFIERS:
            failed.add(6)
        if token.text == "no" and not token.stop and index + 1 < len(tokens):
            failed.add(6)
        # 8. Words: none of the forbidden words, none of the judgement words, each matched whole.
        if any(_phrase_at(tokens, index, phrase) for phrase in _UNUSED):
            failed.add(8)
    # `half of` is a quantifier as well as a number word.
    for index, token in enumerate(tokens[:-1]):
        if token.kind == "number" and token.text == "half" and not token.stop and tokens[index + 1].kind == "word" and tokens[index + 1].text == "of":
            failed.add(6)
    return failed


def _guard(sentences: Sequence[str], answer: Any, *, numbers: bool) -> Guarded:
    if isinstance(sentences, str):
        sentences = (sentences,)
    try:
        given = tuple(sentences)
    except TypeError:
        given = ()
    reasons = dict(text.REASONS)
    if not numbers:
        reasons[2] = text.NO_NUMBER_REASON
    # 1. Shape: one or two plain sentences. Nothing else is read of text that is not.
    if not 1 <= len(given) <= 2 or not all(_plain(sentence) for sentence in given):
        return Guarded(shown=None, reason=reasons[1])
    held = _Held(getattr(answer, "allowed", None))
    # A line of the answer itself, word for word, says what the answer says: "at least 4 times in 5"
    # in the limit's own sentence is no bound a model made up.
    own = {line.text for line in getattr(answer, "lines", ())} if numbers else set()
    failed: set[int] = set()
    for sentence in given:
        if sentence not in own:
            failed |= _failing(sentence, held, numbers=numbers)
    if failed:
        # The first failing check's phrase, over all the sentences. The whole is dropped.
        return Guarded(shown=None, reason=reasons[min(failed)])
    return Guarded(shown=given, reason=None)


def guard(sentences: Sequence[str], answer: Any) -> Guarded:
    """Whether a model's sentences may be shown under `answer`.

    When every check holds, `shown` is the sentences exactly as given, and a line of the answer's
    own, quoted word for word, is held to none of them. When any fails, `shown` is `None`: the whole of what the model wrote is dropped, never cut or repaired, and
    `reason` is the first failing check's phrase, for the guard's note."""
    return _guard(sentences, answer, numbers=True)


def guard_no_numbers(sentences: Sequence[str], answer: Any) -> Guarded:
    """The guard with the ban on numbers: `guard`'s checks in `guard`'s
    order, but a sentence holding any number (digits, with or without `$`, `%` or `pts`; a
    number word; an ordinal) is dropped whole, whatever its class and whether or not the tool
    gave it, with the reason `it held a number`. A name holding digits is still a name. Every
    number is in the fixed lines above the sentence."""
    return _guard(sentences, answer, numbers=False)


# --- for the functions that build an allowed set ----------------------------------------------------


def numbers_in(line: str) -> list[tuple[str, str]]:
    """The numbers written in digits in a fixed line, each as printed, with the class the
    guard would read it with: what a line prints is what the guard compares."""
    return [(token.text, token.cls) for token in _tokens(normal(line)) if token.kind == "number" and token.value is not None and token.text[:1].isdigit()]


def verdict_words_in(lines: Iterable[str], words: Iterable[str] = text.VERDICT_WORDS) -> list[str]:
    """Those of `words` that occur whole in the lines, whatever their case."""
    said = " ".join(lines).lower()
    return [word for word in words if re.search(rf"(?<!\w){re.escape(word)}(?!\w)", said)]
