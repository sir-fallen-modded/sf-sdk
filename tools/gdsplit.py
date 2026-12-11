"""Split a GDScript file into its top-level members.

Good enough for the decompiled Sir Fallen sources and the forks built on them:
it understands functions, vars (with annotations), consts, signals, enums,
inner classes, class_name / extends, and multi-line brackets whose closing
bracket sits in column 0 (common in GDRE output).

    members = split(text)   # -> list[Member] in file order
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

KIND_RE = [
    ("func", re.compile(r"^(?:@\w+(?:\([^)]*\))?\s+)*(static\s+)?func\s+(\w+)")),
    ("var", re.compile(r"^(?:@\w+(?:\([^)]*\))?\s+)*(static\s+)?var\s+(\w+)")),
    ("const", re.compile(r"^()const\s+(\w+)")),
    ("signal", re.compile(r"^()signal\s+(\w+)")),
    ("enum", re.compile(r"^()enum\s*(\w*)")),
    ("class", re.compile(r"^()class\s+(\w+)")),
    ("class_name", re.compile(r"^()class_name\s+(\w+)")),
    ("extends", re.compile(r"^()extends\s+(.+?)\s*$")),
]
ANNOT_ONLY = re.compile(r"^@\w+(\([^)]*\))?\s*$")


@dataclass
class Member:
    kind: str           # func var const signal enum class class_name extends other
    name: str
    lines: list[str] = field(default_factory=list)   # full text incl. leading comments/annotations
    static: bool = False

    @property
    def key(self) -> str:
        return f"{self.kind}:{self.name}"

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    @property
    def code(self) -> str:
        """Normalised code, for comparing two versions: comments and blank lines dropped."""
        out = []
        for ln in self.lines:
            s = strip_comment(ln).rstrip()
            if s.strip():
                out.append(s)
        return "\n".join(out)

    @property
    def header(self) -> str:
        """The declaration line (first code line)."""
        for ln in self.lines:
            s = ln.strip()
            if s and not s.startswith("#") and not ANNOT_ONLY.match(s):
                return ln
        return ""

    def args(self) -> list[str]:
        """Argument names for a func."""
        m = re.search(r"func\s+\w+\s*\((.*)\)", self.code.split("\n")[0] if self.code else "")
        if not m:
            # Signature may span lines
            joined = " ".join(self.code.split("\n"))
            m = re.search(r"func\s+\w+\s*\((.*?)\)\s*(->[^:]*)?:", joined)
            if not m:
                return []
        inner = m.group(1)
        out, depth, cur = [], 0, ""
        for ch in inner:
            if ch in "([{":
                depth += 1
            elif ch in ")]}":
                depth -= 1
            if ch == "," and depth == 0:
                out.append(cur)
                cur = ""
            else:
                cur += ch
        if cur.strip():
            out.append(cur)
        return [re.split(r"[:=]", a.strip())[0].strip() for a in out if a.strip()]


def strip_comment(line: str) -> str:
    """Drop a trailing # comment, ignoring # inside strings."""
    q = None
    i = 0
    while i < len(line):
        c = line[i]
        if q:
            if c == "\\":
                i += 2
                continue
            if c == q:
                q = None
        elif c in "\"'":
            q = c
        elif c == "#":
            return line[:i]
        i += 1
    return line


def _depth_delta(line: str) -> int:
    s = strip_comment(line)
    d = 0
    q = None
    i = 0
    while i < len(s):
        c = s[i]
        if q:
            if c == "\\":
                i += 2
                continue
            if c == q:
                q = None
        elif c in "\"'":
            q = c
        elif c in "([{":
            d += 1
        elif c in ")]}":
            d -= 1
        i += 1
    return d


def _classify(line: str) -> tuple[str, str, bool]:
    for kind, rx in KIND_RE:
        m = rx.match(line)
        if m:
            return kind, m.group(2) or "", bool(m.group(1))
    return "other", "", False


def split(text: str) -> list[Member]:
    lines = text.replace("\r\n", "\n").split("\n")
    members: list[Member] = []
    pending: list[str] = []      # comments / annotations waiting for the next member
    cur: Member | None = None
    depth = 0
    cont = False                 # previous line ended with a backslash
    others = 0

    def next_code_indented(i: int) -> bool:
        for j in range(i + 1, len(lines)):
            t = lines[j]
            if not t.strip():
                continue
            if t.startswith("#"):
                continue
            return t[0] in " \t"
        return False

    for i, ln in enumerate(lines):
        starts_top = (
            depth == 0 and not cont and ln and ln[0] not in " \t" and not ln.startswith("#")
        )
        if depth == 0 and not cont and ln.startswith("#"):
            # Column-0 comment: part of the current body if code continues indented.
            if cur is not None and cur.kind in ("func", "class") and next_code_indented(i):
                cur.lines.append(ln)
            else:
                pending.append(ln)
        elif starts_top and ANNOT_ONLY.match(ln.strip()) and not ln.startswith("@tool"):
            pending.append(ln)
        elif starts_top:
            kind, name, static = _classify(ln)
            if kind == "other":
                others += 1
                name = f"_other{others}"
            cur = Member(kind, name, pending + [ln], static)
            pending = []
            members.append(cur)
        else:
            if not ln.strip() and cur is None:
                pending.append(ln)
            elif cur is not None:
                cur.lines.append(ln)
            else:
                pending.append(ln)
        depth += _depth_delta(ln)
        if depth < 0:
            depth = 0
        cont = strip_comment(ln).rstrip().endswith("\\")
    if pending and members:
        members[-1].lines.extend(pending)
    # Trailing blank lines belong to nobody.
    for m in members:
        while m.lines and not m.lines[-1].strip():
            m.lines.pop()
    return members


def index(members: list[Member]) -> dict[str, Member]:
    return {m.key: m for m in members}


def extends_of(text: str) -> str:
    for m in split(text):
        if m.kind == "extends":
            return m.name.strip()
    return ""


def class_name_of(text: str) -> str:
    for m in split(text):
        if m.kind == "class_name":
            return m.name
    return ""
