"""Check selected SVG path data without flattening or rendering curves."""

import re

from .svg import NUMBER, number


_ARITY = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7}
_NUMBER = re.compile(NUMBER)
_SPACE = re.compile(r"[ \t\r\n]*")


def validate_path(data):
    """Require complete command groups and at least one nonconstant segment."""
    if not data.startswith(("M", "m")):
        raise ValueError("mapped path must start with M or m")
    pos = 0
    command = None
    drawn = False
    x = y = 0
    while pos < len(data):
        explicit = data[pos] in "MmLlHhVvCcSsQqTtAaZz"
        if explicit:
            command = data[pos]
            pos = _SPACE.match(data, pos + 1).end()
            if command in "Zz":
                # Closing only adds length if this subpath already moved.
                command = None
                continue
        if command is None:
            raise ValueError(f"mapped path needs a command at character {pos + 1}")

        kind = command.upper()
        args = []
        for index in range(_ARITY[kind]):
            if (index or not explicit) and data.startswith(",", pos):
                pos = _SPACE.match(data, pos + 1).end()
            if kind == "A" and index in (3, 4):
                # Adjacent flags and the following x coordinate may be packed.
                if not data.startswith(("0", "1"), pos):
                    raise ValueError(f"mapped path needs arc flag 0 or 1 at character {pos + 1}")
                pos += 1
            else:
                token = _NUMBER.match(data, pos)
                if not token:
                    raise ValueError(f"mapped path needs a number for {command} at character {pos + 1}")
                try:
                    args.append(number(token[0]))
                except ValueError as exc:
                    raise ValueError(f"mapped path at character {pos + 1}: {exc}") from exc
                pos = token.end()
            pos = _SPACE.match(data, pos).end()

        # Until the first real segment, the current point changes only on M.
        # An S or T reflecting a nontrivial control follows a real segment.
        if kind == "M":
            dx, dy = args
            x, y = (x + dx, y + dy) if command == "m" else (dx, dy)
            command = "l" if command == "m" else "L"
        elif not drawn:
            origin = (0, 0) if command.islower() else (x, y)
            if kind in ("H", "V"):
                drawn = args[0] != origin[0 if kind == "H" else 1]
            elif kind == "A":
                drawn = tuple(args[-2:]) != origin
            else:
                # A curve can return to its origin via a distinct control point.
                drawn = any(pair != origin for pair in zip(args[::2], args[1::2]))
    if not drawn:
        raise ValueError("mapped path needs a nonzero line or curve segment")
