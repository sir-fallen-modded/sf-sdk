"""What sfmod knows about the game, from the decompile or from game_api.json.

Outside modders don't have the decompiled game. `sfmod check`, `build` and
`pack` still need to know which files are the game's, each script's functions
and parents, and which pictures, sounds and fonts a pack may replace.
`sfmod game-api` writes that (and only that) into sf-sdk/game_api/game_api.json
from the decompile: no function bodies, no code.

    g = from_decompile(path)   # Frogorian's PC: reads the decompile
    g = from_json(path)        # everyone else: reads game_api.json
    data = generate(path)      # the game_api.json contents (sfmod game-api)

Both give a GameInfo, and every question sfmod asks goes through it, so the
answers are the same whichever one is used (tests/test_game_api.py checks it
on every mod in the workspace).

Stdlib only. Never starts Godot or the game.
"""
from __future__ import annotations

import hashlib
import json
import os
import re

from gdsplit import split, extends_of

FORMAT = 1
ABOUT = ("What sfmod needs to know about Sir Fallen's files, made by `sfmod game-api` from the "
         "decompiled game: script paths, parents, class names, autoloads, function signatures, "
         "signals, variable names, and the pictures/sounds/fonts a pack may replace. No code.")
# Pack-replaceable file types (SPEC 7.2; the same lists as sfpack.py and packs.gd).
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")
AUDIO_EXT = (".ogg", ".wav", ".mp3")
FONT_EXT = (".ttf", ".otf", ".woff", ".woff2")
PACK_EXT = IMAGE_EXT + AUDIO_EXT + FONT_EXT
# Files in the decompile folder that aren't the game's (GDRE's own log).
NOT_GAME = ("gdre_export.log",)
CLASS_RE = re.compile(r"^class_name\s+(\w+)", re.M)


def _ext(rel):
    i = rel.rfind(".")
    return rel[i:].lower() if i > rel.rfind("/") else ""


# ---------------------------------------------------------------------------
# signatures
# ---------------------------------------------------------------------------

def _split_top(text, sep=","):
    """Split at top-level sep (outside brackets and strings)."""
    out, depth, q, cur, i = [], 0, None, "", 0
    while i < len(text):
        c = text[i]
        if q:
            cur += c
            if c == "\\" and i + 1 < len(text):
                cur += text[i + 1]
                i += 2
                continue
            if c == q:
                q = None
        elif c in "\"'":
            q = c
            cur += c
        elif c in "([{":
            depth += 1
            cur += c
        elif c in ")]}":
            depth -= 1
            cur += c
        elif c == sep and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += c
        i += 1
    if cur.strip():
        out.append(cur)
    return out


def _squash(s):
    return re.sub(r"\s+", " ", s).strip()


def parse_param(text):
    """'a: int = 5' -> {"name": "a", "type": "int", "default": "5"}. ':=' and ': =' give "infer": true."""
    t = _squash(text)
    m = re.match(r"(\w+)\s*(.*)$", t)
    if not m:
        return {"name": t}
    p, rest = {"name": m.group(1)}, m.group(2).strip()
    im = re.match(r":\s*=(?!=)\s*(.*)$", rest)
    if im:
        p["infer"] = True
        p["default"] = im.group(1).strip()
    elif rest.startswith(":"):
        parts = _split_top(rest[1:], "=")
        # '==' can't appear in a type; a default may hold one (rare): join the rest back.
        p["type"] = parts[0].strip() if parts else ""
        if len(parts) > 1:
            p["default"] = "=".join(parts[1:]).strip()
    elif rest.startswith("="):
        p["default"] = rest[1:].strip()
    return p


def _params_and_rest(code, start):
    """code[start] is just after '('. Returns (inside of the brackets, text after ')')."""
    depth, q, i = 1, None, start
    while i < len(code) and depth:
        c = code[i]
        if q:
            if c == "\\":
                i += 2
                continue
            if c == q:
                q = None
        elif c in "\"'":
            q = c
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        i += 1
    return code[start:i - 1], code[i:]


def func_signature(member):
    """{"name", "params", "return", "static"} of a gdsplit func Member."""
    code = member.code.replace("\\\n", " ")
    m = re.search(r"\bfunc\s+(\w+)\s*\(", code)
    sig = {"name": member.name, "params": [], "return": "", "static": bool(member.static)}
    if not m:
        return sig
    inner, rest = _params_and_rest(code, m.end())
    sig["params"] = [parse_param(x) for x in _split_top(inner) if x.strip()]
    rm = re.match(r"\s*->\s*([^:\n]+?)\s*:", rest)
    if rm:
        sig["return"] = _squash(rm.group(1))
    return sig


def signal_signature(member):
    code = _squash(member.code)
    m = re.match(r"signal\s+\w+\s*\((.*)\)\s*$", code)
    params = [parse_param(x) for x in _split_top(m.group(1)) if x.strip()] if m else []
    return {"name": member.name, "params": params}


def script_record(text):
    """Everything game_api.json keeps about one script. No code."""
    members = split(text)
    cm = CLASS_RE.search(text)
    return {
        "extends": extends_of(text),
        "class_name": cm.group(1) if cm else "",
        "autoload": "",
        "methods": [func_signature(x) for x in members if x.kind == "func"],
        "signals": [signal_signature(x) for x in members if x.kind == "signal"],
        "vars": [x.name for x in members if x.kind == "var"],
    }


# ---------------------------------------------------------------------------
# project.godot autoloads
# ---------------------------------------------------------------------------

def read_project(root):
    """(autoloads [(name, res path)], version) from project.godot."""
    autoloads, version, section = [], "", ""
    try:
        with open(os.path.join(root, "project.godot"), encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return autoloads, version
    for ln in lines:
        s = ln.strip()
        if s.startswith("[") and s.endswith("]"):
            section = s[1:-1]
            continue
        if "=" not in s or s.startswith(";"):
            continue
        k, v = s.split("=", 1)
        v = v.strip().strip('"')
        if section == "autoload":
            autoloads.append((k.strip(), v.lstrip("*")))
        elif section == "application" and k.strip() == "config/version":
            version = v
    return autoloads, version


def scene_root_script(path):
    """res path of the script on a .tscn's root node, or ""."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return ""
    ext = dict((m.group(2), m.group(1)) for m in re.finditer(
        r'^\[ext_resource[^\]]*?path="([^"]+)"[^\]]*?id="([^"]+)"', text, re.M))
    m = re.search(r"^\[node [^\]]*\]\n((?:(?!\[).*\n?)*)", text, re.M)
    if m and "parent=" not in text[m.start():text.index("\n", m.start())]:
        sm = re.search(r'^script\s*=\s*ExtResource\(\s*"([^"]+)"\s*\)', m.group(1), re.M)
        if sm:
            return ext.get(sm.group(1), "")
    return ""


# ---------------------------------------------------------------------------
# GameInfo: one object, two sources
# ---------------------------------------------------------------------------

class GameInfo:
    """Answers about the game. files: rel paths ("player/player.gd");
    scripts: {res path: script_record}; assets: {rel: info or None}."""

    def __init__(self, source, files, scripts, assets, autoloads, version="", root=None):
        self.source = source            # "decompile" or "game_api.json"
        self.where = root               # the decompile folder or the json's path
        self.root = root if source == "decompile" else None
        self.files = set(files)
        self.scripts = scripts
        self.assets = assets            # rel -> {"sha256","bytes","size"?,"loops"?} (None = not read yet)
        self.autoloads = autoloads
        self.version = version
        self._methods = {}
        self._by_class = None

    def label(self):
        return "%s (%s)" % (self.source, self.where)

    # --- files and scripts
    def has_file(self, rel):
        return rel in self.files

    def classes(self):
        """{res path: class_name} for scripts that declare one."""
        return {p: r["class_name"] for p, r in self.scripts.items() if r["class_name"]}

    def own_funcs(self, target):
        r = self.scripts.get(target)
        return sorted({m["name"] for m in r["methods"]}) if r else []

    def parent(self, target):
        """The game script a game script extends (res path), or None (a native class)."""
        r = self.scripts.get(target)
        if r is None:
            return None
        ext = r["extends"]
        if ext[:1] in "\"'":
            return ext.strip("\"'")
        if self._by_class is None:
            self._by_class = {c: p for p, c in self.classes().items()}
        return self._by_class.get(ext)

    def methods(self, target):
        """Function names of a game script and the scripts it extends."""
        if target in self._methods:
            return self._methods[target]
        self._methods[target] = set()
        if not target.startswith("res://") or target not in self.scripts:
            return set()
        names = set(self.own_funcs(target))
        p = self.parent(target)
        if p:
            names |= self.methods(p)
        self._methods[target] = names
        return names

    def depth(self, target):
        """How many scripts a game script sits on, itself included."""
        d, seen, t = 0, set(), target
        while t and t not in seen and t.startswith("res://") and self.has_file(t[6:]):
            seen.add(t)
            d += 1
            t = self.parent(t)
        return d

    # --- pack-replaceable files
    def asset_paths(self):
        return sorted(self.assets)

    def asset(self, rel):
        """{"sha256", "bytes", "size": [w, h] (pictures), "loops" (sounds)} or None."""
        if rel not in self.assets:
            return None
        if self.assets[rel] is None and self.root:
            self.assets[rel] = asset_info(os.path.join(self.root, rel))
        return self.assets[rel]

    def asset_file(self, rel):
        """The game's own file (decompile only), else None."""
        return os.path.join(self.root, rel) if self.root and rel in self.assets else None


def import_params(path):
    """The [params] of a .import file as {key: text}."""
    out, on = {}, False
    try:
        with open(path + ".import", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if line.startswith("["):
                    on = line == "[params]"
                elif on and "=" in line:
                    k, v = line.split("=", 1)
                    out[k.strip()] = v.strip()
    except OSError:
        pass
    return out


def loops(path):
    """True/False if the game's sound loops (from its .import), None if unknown."""
    p = import_params(path)
    if "loop" in p:
        return p["loop"] == "true"
    if "edit/loop_mode" in p:
        # The decompile writes AudioStreamWAV's own loop_mode (0 = no loop).
        return p["edit/loop_mode"] not in ("0", "")
    return None


def asset_info(path):
    from sfpack import image_size  # late: sfpack imports this module
    with open(path, "rb") as f:
        data = f.read()
    info = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    e = _ext(path)
    if e in IMAGE_EXT:
        s = image_size(data)
        info["size"] = list(s) if s else None
    elif e in AUDIO_EXT:
        info["loops"] = loops(path)
    return info


_DECOMP = {}


def from_decompile(root):
    """Read the decompile (cached per folder). Asset checksums are read when asked."""
    key = os.path.abspath(root)
    if key in _DECOMP:
        return _DECOMP[key]
    files, scripts, assets = [], {}, {}
    if os.path.isdir(root):
        for d, dirs, fs in os.walk(root):
            dirs[:] = sorted(x for x in dirs if not x.startswith("."))
            names = set(fs)
            for f in sorted(fs):
                rel = os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/")
                if rel in NOT_GAME:
                    continue
                files.append(rel)
                if f.endswith(".gd"):
                    with open(os.path.join(d, f), encoding="utf-8", errors="replace") as fh:
                        scripts["res://" + rel] = script_record(fh.read())
                if _ext(f) in PACK_EXT and (f + ".import") in names:
                    assets[rel] = None
    autoloads, version = read_project(root)
    for name, path in autoloads:
        script = path
        if path.endswith(".tscn"):
            script = scene_root_script(os.path.join(root, path[6:])) or path
        if script in scripts and not scripts[script]["autoload"]:
            scripts[script]["autoload"] = name
    g = GameInfo("decompile", files, scripts, assets, [list(a) for a in autoloads], version, root)
    _DECOMP[key] = g
    return g


def from_json(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if data.get("format") != FORMAT:
        raise ValueError("%s: format %r, this sfmod reads format %d" % (path, data.get("format"), FORMAT))
    return GameInfo("game_api.json", data["files"], data["scripts"], dict(data["assets"]),
                    data.get("autoloads", []), data.get("game_version", ""), path)


def generate(root):
    """The contents of game_api.json, from the decompile. Reads every asset (about 1 GB)."""
    g = from_decompile(root)
    return {
        "format": FORMAT,
        "about": ABOUT,
        "generated_from": os.path.basename(os.path.normpath(root)),
        "game_version": g.version,
        "autoloads": g.autoloads,
        "scripts": {p: g.scripts[p] for p in sorted(g.scripts)},
        "assets": {rel: g.asset(rel) for rel in g.asset_paths()},
        "files": sorted(g.files),
    }


def dumps(obj, width=200):
    """JSON with short objects and lists on one line, so diffs stay readable."""
    def go(o, ind):
        flat = json.dumps(o, ensure_ascii=False, sort_keys=False)
        if not isinstance(o, (dict, list)) or (ind and len(flat) + len(ind) <= width):
            return flat
        pad = ind + " "
        if isinstance(o, dict):
            if not o:
                return "{}"
            body = (",\n").join("%s%s: %s" % (pad, json.dumps(k, ensure_ascii=False), go(v, pad)) for k, v in o.items())
            return "{\n" + body + "\n" + ind + "}"
        if not o:
            return "[]"
        return "[\n" + ",\n".join(pad + go(v, pad) for v in o) + "\n" + ind + "]"
    return go(obj, "") + "\n"
