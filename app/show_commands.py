"""The show commands of the Commands page (#168), and the builder that walks them.

``app/show_commands.txt.gz`` holds every ``show`` command the switch lists in exec mode
(NX-OS 9.3(16), ``show cli list``), one form per line, the value of each argument written
as ``<int:1-4094>``, ``<str>``, ``<if>`` and so on (``scripts/build_show_commands.py``
makes it). This module reads that file and answers one question the page asks again and
again: given the words chosen so far, what may come next, and is what is chosen already a
whole command?

Nothing here sends a free-typed command. A command is built from words of the switch's
own list and from values that each passed the check of the slot they fill (a number
inside the slot's range, an address, an interface name, a plain word), so the line that
reaches ``NxapiClient`` can only be one the switch lists. A word is never shortened: the
switch accepts ``sh int br``, NXray only sends whole words.

Not tried on a switch for every line (there are 17 815): the lines are the switch's own
list, and a line the switch refuses is shown with its reason.
"""

from __future__ import annotations

import gzip
import ipaddress
import re
from dataclasses import dataclass
from functools import cache, cached_property
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent / "show_commands.txt.gz"

# How much of a command's printed answer the page shows (the rest is cut, and the page says so).
MAX_OUTPUT = 1_000_000
# The longest command the page accepts: far more than any listed form takes.
MAX_WORDS = 40
MAX_WORD = 255
MAX_LINE = 1024

_INT_MAX = 2**31 - 1
_UINT_MAX = 2**32 - 1
_NAME = re.compile(r"[A-Za-z0-9_.:/@+=#%~^*,-]{1,128}")
_URI = re.compile(r"[A-Za-z0-9_.:/@+=%~-]{1,255}")
_MAC = re.compile(
    r"[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}|(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}"
)
_HEX = re.compile(r"(?:0[xX])?[0-9A-Fa-f]{1,16}")
_INTERFACE = re.compile(r"[A-Za-z][A-Za-z-]{0,30}[0-9]+(?:[/.:][0-9]+)*")
_NUMBER = re.compile(r"-?[0-9]{1,10}")
_RANGE = re.compile(r"(-?[0-9]{1,10})-(-?[0-9]{1,10})")
_TYPED_INT = re.compile(r"(u?int)(-mr|-r)?:(-?\d+)-(-?\d+)")


@dataclass(frozen=True)
class Slot:
    """A value the switch's list asks for at one place, and what may fill it.

    ``kind`` is ``int`` (one whole number from ``low`` to ``high``), ``range`` (``a-b``) and
    ``ranges`` (``a-b,c``) of such numbers, ``ip``, ``ipv6``, ``prefix4``, ``prefix6``,
    ``mac``, ``hex``, ``if`` (an interface name), ``ifs`` (interface names, ranges and commas),
    ``str`` (one plain word) or ``uri`` (a file or address).
    """

    kind: str
    low: int = 0
    high: int = 0

    def accepts(self, word: str) -> bool:
        """True when ``word`` is a value this slot takes; a value is never changed."""
        if len(word) > MAX_WORD:
            return False
        match self.kind:
            case "int":
                return self._number(word)
            case "range":
                return self._range(word)
            case "ranges":
                return all(self._range(part) for part in word.split(","))
            case "ip":
                return _address(ipaddress.IPv4Address, word)
            case "ipv6":
                return _address(ipaddress.IPv6Address, word)
            case "prefix4":
                return _address(ipaddress.IPv4Interface, word) and "/" in word
            case "prefix6":
                return _address(ipaddress.IPv6Interface, word) and "/" in word
            case "mac":
                return _MAC.fullmatch(word) is not None
            case "hex":
                return _HEX.fullmatch(word) is not None
            case "if":
                return _INTERFACE.fullmatch(word) is not None
            case "ifs":
                return all(_interface_part(part) for part in word.split(","))
            case "uri":
                return _URI.fullmatch(word) is not None
            case _:
                return _NAME.fullmatch(word) is not None

    def _number(self, word: str) -> bool:
        return _NUMBER.fullmatch(word) is not None and self.low <= int(word) <= self.high

    def _range(self, word: str) -> bool:
        if self._number(word):
            return True
        found = _RANGE.fullmatch(word)
        if found is None:
            return False
        first, last = int(found.group(1)), int(found.group(2))
        return self.low <= first <= last <= self.high

    @property
    def hint(self) -> str:
        """What the slot takes, in plain words, for the field's label."""
        match self.kind:
            case "int":
                if self.high == _INT_MAX and self.low == -_INT_MAX - 1:
                    return "a whole number"
                if self.high >= _UINT_MAX and self.low == 0:
                    return "a whole number, 0 or more"
                return f"a whole number from {self.low} to {self.high}"
            case "range":
                return f"a number or a range, such as {self._sample_range()}"
            case "ranges":
                return f"numbers and ranges, such as {self._sample_range()},{self.high}"
            case "ip":
                return "an IPv4 address, such as 10.0.0.1"
            case "ipv6":
                return "an IPv6 address, such as 2001:db8::1"
            case "prefix4":
                return "an IPv4 prefix, such as 10.0.0.0/8"
            case "prefix6":
                return "an IPv6 prefix, such as 2001:db8::/32"
            case "mac":
                return "a MAC address, such as 0011.2233.4455"
            case "hex":
                return "hexadecimal digits, such as 1f3a"
            case "if":
                return "an interface, such as Ethernet1/1 or port-channel41"
            case "ifs":
                return "interfaces, such as Ethernet1/1-4,Ethernet1/7"
            case "uri":
                return "a file or address, such as bootflash:name"
            case _:
                return "a name: one word of letters, digits and . _ - : / @ + = # % ~ ^ * ,"

    def _sample_range(self) -> str:
        first = max(self.low, 0)
        return f"{first}-{min(first + 4, self.high)}"


@dataclass(frozen=True)
class Keywords:
    """The words a listed form may have at one place: one keyword, or the alternatives of
    ``<a|b>``. The switch reads keywords in any case (its own list writes ``engineID`` and
    ``dot1Q``), so a word is matched without regard to case and sent as the list spells it."""

    words: tuple[str, ...]

    @cached_property
    def _spelling(self) -> dict[str, str]:
        return {word.lower(): word for word in self.words}

    def find(self, word: str) -> str | None:
        """The list's spelling of ``word``, or None when it is not one of the words."""
        return self._spelling.get(word.lower())


# One word of a listed form: the keywords it may be, or a value slot.
Token = Keywords | Slot

_PLAIN_SLOTS = {
    "int": Slot("int", -_INT_MAX - 1, _INT_MAX),
    "uint": Slot("int", 0, _UINT_MAX),
    "longlong": Slot("int", 0, 2**63 - 1),
    "BD": Slot("int", 1, 16777215),
    "vsan": Slot("int", 1, 4094),
    "vsan-r": Slot("range", 1, 4094),
    "BD-LIST": Slot("ranges", 1, 16777215),
    "int-r": Slot("range", 0, _INT_MAX),
    "int-mr": Slot("ranges", 0, _INT_MAX),
    "str": Slot("str"),
    "userdef": Slot("str"),
    "lun": Slot("str"),
    "ip": Slot("ip"),
    "ipv6": Slot("ipv6"),
    "ip/len": Slot("prefix4"),
    "ipv6/len": Slot("prefix6"),
    "mac": Slot("mac"),
    "hex": Slot("hex"),
    "if": Slot("if"),
    "if-mr": Slot("ifs"),
    "uri": Slot("uri"),
}


def _address(kind: type, word: str) -> bool:
    try:
        kind(word)
    except ValueError:
        return False
    return True


def _interface_part(part: str) -> bool:
    """One piece of an interface list: a name, or a name with a range at its end."""
    if _INTERFACE.fullmatch(part):
        return True
    name, _, last = part.rpartition("-")
    return bool(_INTERFACE.fullmatch(name) and last.isdigit() and len(last) <= 6)


def parse_token(word: str) -> Token:
    """The meaning of one word of a listed form.

    ``<int:1-4094>`` and the other typed values become a ``Slot``; ``<brief|detail>``, and a
    lone ``<summary>``, the ``Keywords`` they list; anything else is one keyword. ``<uint:0--1>``
    runs to the top of an unsigned number (``--n`` is that top less ``n - 1``).
    """
    if not (word.startswith("<") and word.endswith(">")):
        return Keywords((word,))
    body = word[1:-1]
    if body in _PLAIN_SLOTS:
        return _PLAIN_SLOTS[body]
    if (typed := _TYPED_INT.fullmatch(body)) is not None:
        kind, shape, low, high = typed.groups()
        top = int(high)
        if top < 0:  # "0--1": up to the largest unsigned number
            top += 2**32
        return Slot({None: "int", "-r": "range", "-mr": "ranges"}[shape], int(low), top)
    return Keywords(tuple(body.split("|")))


@dataclass(frozen=True)
class Step:
    """Where the builder stands after some words: what may follow, and whether it is whole."""

    words: tuple[str, ...]
    literals: tuple[str, ...]  # keywords that may come next
    slots: tuple[Slot, ...]  # values that may come next
    complete: bool  # the words alone are a command the switch lists


@cache
def catalog() -> tuple[tuple[Token, ...], ...]:
    """Every listed form, as tokens."""
    seen: dict[str, Token] = {}
    forms = []
    with gzip.open(DATA_FILE, "rt", encoding="utf-8") as handle:
        for line in handle:
            words = line.split()
            if not words:
                continue
            forms.append(tuple(seen.setdefault(word, parse_token(word)) for word in words))
    return tuple(forms)


def _takes(token: Token, word: str) -> bool:
    return token.find(word) is not None if isinstance(token, Keywords) else token.accepts(word)


def _spelled(forms: list[tuple[Token, ...]], index: int, word: str) -> str:
    """``word`` as the list spells it, when a keyword of the forms still standing is it."""
    for form in forms:
        token = form[index]
        if isinstance(token, Keywords) and (spelling := token.find(word)) is not None:
            return spelling
    return word


def parse_line(text: str) -> tuple[str, ...]:
    """The words of a command line the page was sent, or ValueError saying what is wrong.

    Only the shape is checked here (``show`` first, a sane size, no control characters);
    which words may follow which is ``step``'s to decide.
    """
    if len(text) > MAX_LINE:
        raise ValueError("That command line is too long.")
    if any(ord(char) < 32 or ord(char) == 127 for char in text):
        raise ValueError("A command line holds plain characters only.")
    words = tuple(text.split())
    if not words or words[0].lower() != "show":
        raise ValueError('Every command here starts with "show".')
    if len(words) > MAX_WORDS or any(len(word) > MAX_WORD for word in words):
        raise ValueError("That command line is too long.")
    return words


def step(words: tuple[str, ...]) -> Step | None:
    """What may follow ``words``, or None when no listed form starts with them. The step's
    words are the ones to send: keywords as the list spells them."""
    forms: list[tuple[Token, ...]] = list(catalog())
    spelled: list[str] = []
    for index, word in enumerate(words):
        forms = [form for form in forms if len(form) > index and _takes(form[index], word)]
        if not forms:
            return None
        spelled.append(_spelled(forms, index, word))
    words = tuple(spelled)
    depth = len(words)
    literals: set[str] = set()
    slots: dict[Slot, None] = {}
    complete = False
    for form in forms:
        if len(form) == depth:
            complete = True
            continue
        following = form[depth]
        if isinstance(following, Slot):
            slots[following] = None
        else:
            literals.update(following.words)
    return Step(words, tuple(sorted(literals)), tuple(slots), complete)


@cache
def _heads() -> tuple[str, ...]:
    """The keywords every listed form opens with, up to its first value, without repeats
    (``show ntp peers``, ``show ip access-lists``): what a search looks through."""
    found: set[str] = set()
    for form in catalog():
        heads: list[tuple[str, ...]] = [()]
        for token in form:
            if isinstance(token, Slot) or len(token.words) > 12:
                break
            heads = [head + (word,) for head in heads for word in token.words][:60]
        found.update(" ".join(head) for head in heads if len(head) > 1)
    return tuple(sorted(found))


def find_commands(query: str, limit: int = 60) -> tuple[list[str], bool]:
    """Command openings that hold every word of ``query`` (any case, any part of a word),
    shortest first, and whether more than ``limit`` matched."""
    wanted = query.lower().split()
    if not wanted:
        return [], False
    found = [head for head in _heads() if all(word in head for word in wanted)]
    found.sort(key=lambda head: (head.count(" "), head))
    return found[:limit], len(found) > limit


_HEAVY_WORDS = frozenset({"tech-support", "internal", "consistency-checker"})
_HEAVY_OPENINGS = (
    ("show", "forwarding"),
    ("show", "routing"),
    ("show", "logging", "onboard"),
    ("show", "running-config", "all"),
)


def is_heavy(words: tuple[str, ...]) -> bool:
    """True for a command that can run for minutes, print a great deal, or load the switch
    while it runs: the page asks before it sends one."""
    words = tuple(word.lower() for word in words)
    if _HEAVY_WORDS.intersection(words):
        return True
    return any(words[: len(opening)] == opening for opening in _HEAVY_OPENINGS)


def clip_output(text: str) -> tuple[str, int]:
    """The part of a command's answer the page shows, and how many characters were cut."""
    if len(text) <= MAX_OUTPUT:
        return text, 0
    cut = text.rfind("\n", 0, MAX_OUTPUT)
    cut = MAX_OUTPUT if cut <= 0 else cut
    return text[:cut], len(text) - cut
