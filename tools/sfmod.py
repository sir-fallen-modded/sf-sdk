#!/usr/bin/env python3
"""Sir Fallen mod SDK tool.

Run from Windows with .\\sfmod.ps1 <command> (it runs this in WSL, like the
level editor's release tool), or directly with python3 in WSL.

    convert            fork scripts -> Core's extension scripts (see convert_rules.json)
    sync [mod]         copy the fork's new files into the feature mods (see mods/<id>/sync.json)
    check [mod]        rule checks (no class_name, no vanilla paths, manifest valid, ...)
    build [mod|all]    check, then zip each mod into dist/<id>-<version>.zip
    keygen             make the mod-index signing key (keys/mods_private.pem)
    index              sign dist/ into dist/index.json for the manager (all but Core, which ships inside it)
    publish            send dist/ blobs + index.json to the Pi (asks first)
    publish-manager    send the built mod manager installer to the Pi as its update (asks first)
    status             what's built, what's published

Nothing here starts Godot or the game.
"""
from __future__ import annotations

import base64
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gdsplit import split, index as gd_index, Member  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SDK = os.path.dirname(HERE)
# The public workspace: sf-sdk sits in it, and each mod is its own repo in
# WORKSPACE/mods/<id>. The originals (the friends-test build, the decompile,
# the forks) are one level up, and are only ever READ (SPEC 13.1).
WORKSPACE = os.path.abspath(os.environ.get("SF_WORKSPACE", os.path.dirname(SDK)))
CODING = os.path.dirname(WORKSPACE)
# Three copies of the game's scripts (3-way merge, like git):
#   BASE     what the level editor fork started from (3.000.007, August 2026)
#   VANILLA  the game as it is now on Steam (decompiled with the developer's OK)
#   FORK     the level editor fork
BASE = os.environ.get("SF_BASE", os.path.join(CODING, "sir-fallen-multiplayer"))
_CURRENT = os.path.join(CODING, "SIR FALLEN DECEMBER DECOMP")
VANILLA = os.environ.get("SF_VANILLA", _CURRENT if os.path.isdir(_CURRENT) else BASE)
FORK = os.environ.get("SF_FORK", os.path.join(CODING, "sir-fallen-level-editor"))
MODS = os.path.abspath(os.environ.get("SF_MODS", os.path.join(WORKSPACE, "mods")))
DIST = os.path.join(SDK, "dist")
KEYS = os.path.join(SDK, "keys")          # TEST keys in the workspace (git-ignored)
PRIVATE = os.path.join(KEYS, "mods_private.pem")
PUBLIC = os.path.join(KEYS, "mods_public.pem")
RULES = os.path.join(HERE, "convert_rules.json")
RESOLVED = os.path.join(HERE, "resolved")     # hand-merged members, one file each
CONFLICTS = os.path.join(HERE, "conflicts")   # written by convert when a merge needs a hand
CORE_EXT = os.path.join(MODS, "core", "res", "sfmods", "core", "ext")
MANAGER_DIR = os.path.abspath(os.environ.get("SF_MANAGER", os.path.join(WORKSPACE, "sf-mod-manager")))
PUBLISH = os.path.abspath(os.environ.get("SF_PUBLISH_DIR", os.path.join(WORKSPACE, "_local_publish")))
INDEX_REPO = os.path.abspath(os.environ.get("SF_INDEX_REPO", os.path.join(WORKSPACE, "sf-mods-index")))
# next = this workspace (SirFallenModdedNext, local server); live = the real names at launch.
EDITION = os.environ.get("SF_EDITION", "next")
USER_DIRS = {"next": "SirFallenModdedNext", "live": "SirFallenModded"}
LOCAL_SERVER = "http://127.0.0.1:8790"

# --- the old Pi route: only with `--target pi` AND SF_ALLOW_PI=1 (never from an agent)
PI = os.environ.get("SF_PI", "<pi-user>@100.106.153.107")
SSH_OPTS = ["-o", "BatchMode=yes", "-o", "HostKeyAlias=10.0.0.17"]
PI_MODS_DIR = "sirfallen-levels/mods"
PI_MANAGER_DIR = "sirfallen-levels/manager"
# The level server's public address, as the manager and the level editor use it
# (sf-mod-manager/src/core/server.ts, le_online.gd SERVER).
PUBLIC_SERVER = "https://computa.taildbdf60.ts.net:8443"


def _real(p):
    return os.path.normcase(os.path.realpath(p))


def _inside(p, root):
    p, root = _real(p), _real(root)
    return p == root or p.startswith(root.rstrip(os.sep) + os.sep)


def _originals():
    """Folders sfmod must never write to: the friends-test build and the decompile."""
    out = [BASE, VANILLA, FORK]
    if os.path.isdir(CODING):
        for d in os.listdir(CODING):
            if d.startswith("sir-fallen-") or d in ("sf-mod-manager", "SIR FALLEN DECEMBER DECOMP"):
                out.append(os.path.join(CODING, d))
    return out


def guard_write(path):
    """Every write goes through here: inside WORKSPACE, never in an original (SPEC 13.1)."""
    if not _inside(path, WORKSPACE):
        die("refusing to write outside the workspace (%s): %s" % (WORKSPACE, path))
    for o in _originals():
        if _inside(path, o):
            die("refusing to write into a read-only original (%s): %s" % (o, path))
    return path

ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,40}$")
VER_RE = re.compile(r"^\d+\.\d+\.\d+$")
ZIP_TIME = (2026, 1, 1, 0, 0, 0)


def die(msg):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(1)


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        if default is None:
            die("Missing " + path)
        return default


def save_json(path, obj):
    guard_write(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=2)
        f.write("\n")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    guard_write(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def rmtree(path):
    guard_write(path)
    shutil.rmtree(path)


def copy_file(src, dest):
    guard_write(dest)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.copy2(src, dest)


def remove(path):
    guard_write(path)
    os.remove(path)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ver_tuple(v):
    return tuple(int(x) for x in v.split("."))


# ---------------------------------------------------------------------------
# convert: fork -> Core extension scripts
# ---------------------------------------------------------------------------

GENERATED_HEADER = """# GENERATED by sir-fallen-sdk/tools/sfmod.py convert -- do not edit by hand.
# Source: {fork_rel} (the level editor fork) against {van_rel} (3.000.007).
# Change tools/convert_rules.json and run `sfmod convert` again instead.
#
# Overrides only the members the fork changed; everything else is the live
# game's own code. Overridden bodies are the fork's, written against 3.000.007:
# if the Steam build changed one of them, the loader reports it as drift.
"""


def _apply_replacements(text, reps, where):
    for r in reps:
        n = text.count(r["find"])
        if n == 0:
            print("  ! rule did not match in %s: %r" % (where, r["find"][:60]))
            continue
        if r.get("count") and n != r["count"]:
            print("  ! rule matched %d times (expected %d) in %s: %r" % (n, r["count"], where, r["find"][:60]))
        text = text.replace(r["find"], r["with"])
    return text


def _key_file(rel, key):
    return rel.replace("/", "__") + "__" + key.replace(":", "_") + ".gd"


def merge3(base_text, game_text, fork_text):
    """git merge-file: (merged text, number of conflicts)."""
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        paths = []
        for name, t in (("game", game_text), ("base", base_text), ("fork", fork_text)):
            fp = os.path.join(d, name)
            with open(fp, "w", encoding="utf-8", newline="\n") as f:
                f.write(t + "\n")
            paths.append(fp)
        p = subprocess.run(["git", "merge-file", "-p", "-L", "game (now)", "-L", "base (3.000.007)", "-L", "fork",
                            paths[0], paths[1], paths[2]], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if p.returncode < 0:
            die("git merge-file failed: " + p.stderr.decode(errors="replace"))
        return p.stdout.decode("utf-8").rstrip("\n"), p.returncode


def convert_file(rel, rules, gl):
    btext = read(os.path.join(BASE, rel))
    vtext = read(os.path.join(VANILLA, rel))
    ftext = read(os.path.join(FORK, rel))
    bm = gd_index(split(btext))
    vm = gd_index(split(vtext))
    fm_list = split(ftext)
    frule = rules["files"].get(rel, {})
    drop = set(frule.get("drop", []))
    force = set(frule.get("force", []))
    report = {"changed": [], "added": [], "dropped": [], "merged": [], "resolved": [], "conflict": [], "manual": []}

    head_parts, body_parts = [], []
    overridden = []
    for m in fm_list:
        if m.kind in ("extends", "class_name", "other"):
            continue
        if m.key in drop:
            report["dropped"].append(m.key)
            continue
        b = bm.get(m.key)
        v = vm.get(m.key)
        if b is not None and b.code == m.code and m.key not in force:
            continue                                  # the fork didn't change it
        text = m.text
        if b is not None and v is None:
            report["manual"].append(m.key + " is gone from the game now; the fork's change to it is not applied")
            continue
        game_changed = (b is not None and v is not None and v.code != b.code) or (b is None and v is not None and v.code != m.code)
        if game_changed:
            res = os.path.join(RESOLVED, _key_file(rel, m.key))
            if os.path.exists(res):
                text = read(res).rstrip("\n")
                report["resolved"].append(m.key)
            else:
                merged, n = merge3(b.text if b is not None else "", v.text, m.text)
                if n == 0:
                    text = merged
                    report["merged"].append(m.key)
                else:
                    write(os.path.join(CONFLICTS, _key_file(rel, m.key)), merged + "\n")
                    report["conflict"].append(m.key)
                    continue
        elif b is None and v is not None:
            continue                                  # the game now has the fork's addition, identically
        mrep = [r for r in frule.get("replace", []) if r.get("in") == m.key]
        if mrep:
            text = _apply_replacements(text, mrep, rel + " " + m.key)
        if v is None:
            report["added"].append(m.key)
            if m.kind == "func":
                body_parts.append(text)
                if m.static:
                    report["manual"].append(m.key + " is a new static func; static calls through the class name won't see it")
            else:
                head_parts.append(text)
        else:
            if m.kind == "func":
                report["changed"].append(m.key)
                overridden.append(m.name)
                if m.static:
                    report["manual"].append(m.key + " is static: an override is not reached through the class name")
                body_parts.append(text)
            elif rel in set(rules.get("replace_targets", [])):
                report["changed"].append(m.key)       # a full replacement can redeclare it
                head_parts.append(text)
            else:
                report["manual"].append(m.key + " changed but can't be redeclared in an extension (add a drop or replace rule)")
    for key in bm:
        if key not in {m.key for m in fm_list}:
            report["manual"].append(key + " was removed in the fork (the game's is kept)")

    out = GENERATED_HEADER.format(fork_rel=os.path.relpath(FORK, CODING), van_rel=os.path.relpath(VANILLA, CODING))
    out += 'extends "res://%s"\n\n' % rel
    joined = "\n\n".join(head_parts + body_parts)
    # Class names that only exist in mods are reached through preload consts.
    consts = []
    for cname, path in rules.get("class_refs", {}).items():
        if re.search(r"\b%s\b" % re.escape(cname), joined):
            consts.append('const %s = preload("%s")' % (cname, path))
    if consts:
        out += "\n".join(consts) + "\n\n"
    out += joined + "\n"
    if frule.get("append"):
        out += "\n" + frule["append"].rstrip() + "\n"
    out = _apply_replacements(out, frule.get("replace_all", []), rel)
    for r in gl:
        out = re.sub(r["regex"], r["with"], out)

    vanilla_methods = sorted({m.name for m in split(vtext) if m.kind == "func"})
    return out, overridden, vanilla_methods, report


CORE_REPLACE = os.path.join(MODS, "core", "res", "sfmods", "core", "replace")

REPLACE_HEADER = """# GENERATED by sir-fallen-sdk/tools/sfmod.py convert -- do not edit by hand.
# A FULL REPLACEMENT of res://{rel}: the game's current script ({van_rel}) with the
# level editor fork's changes applied (tools/convert_rules.json). Core's
# {rel}.remap points that path at this file, which sits at the same path.
#
# Replaced rather than extended because this script has a class_name: in the
# game's Godot build, taking over a class_name script's path breaks every script
# compiled later that inherits from it (mod-poc lab, 2026-12-06).
"""


def merge_file(rel, ext_text):
    """The game's 3.000.007 file with the members the extension overrides or adds."""
    vanilla = split(read(os.path.join(VANILLA, rel)))
    ext = [m for m in split(ext_text) if m.kind not in ("extends", "class_name", "other")]
    ext_by_key = {m.key: m for m in ext}
    used, parts = set(), []
    for vm in vanilla:
        if vm.key in ext_by_key:
            parts.append(ext_by_key[vm.key].text)
            used.add(vm.key)
        else:
            parts.append(vm.text)
    extra = [m.text for m in ext if m.key not in used]
    if extra:
        parts.append("# --- added by the level editor fork / Core ---")
        parts.extend(extra)
    return REPLACE_HEADER.format(rel=rel, van_rel=os.path.relpath(VANILLA, CODING)) + "\n" + "\n\n".join(parts) + "\n"


def gen_game_levels():
    """mods/core/.../game_levels.json: {scene path: level_name} for every game
    scene whose root sets level_name -- read from the decompile, because in the
    exported game the scenes are binary (see core's export_compat.gd)."""
    out = {}
    for d, dirs, fs in os.walk(VANILLA):
        dirs[:] = [x for x in dirs if not x.startswith(".")]
        for f in fs:
            if not f.endswith(".tscn"):
                continue
            p = os.path.join(d, f)
            nodes = 0
            with open(p, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if line.startswith("[node "):
                        nodes += 1
                        if nodes > 1:
                            break
                    elif nodes == 1 and line.startswith('level_name = "'):
                        val = line[len('level_name = "'):].rstrip("\n").rstrip('"')
                        out["res://" + os.path.relpath(p, VANILLA).replace(os.sep, "/")] = val.replace('\\"', '"').replace("\\\\", "\\")
                        break
    dest = os.path.join(MODS, "core", "res", "sfmods", "core", "game_levels.json")
    save_json(dest, dict(sorted(out.items())))
    return len(out)


def cmd_convert(args):
    rules = load_json(RULES)
    files = rules["targets"]
    autoload_of = rules.get("autoload_targets", {})
    replace = set(rules.get("replace_targets", []))
    order = rules.get("order", [])
    entries, lines = [], ["# Convert report", "", "Generated by `sfmod convert`. Review the *manual* lines.", ""]
    conflicts = []
    for d in (CORE_EXT, CORE_REPLACE, CONFLICTS):
        if os.path.isdir(d):
            rmtree(d)
    for rel in list(replace):
        for f in (rel, rel + ".remap"):
            fp = os.path.join(MODS, "core", "res", f)
            if os.path.exists(fp):
                remove(fp)
    for rel in sorted(files, key=lambda r: (order.index(r) if r in order else len(order), r)):
        out, overridden, vmethods, rep = convert_file(rel, rules, rules.get("global_regex", []))
        if rel in replace:
            # The replacement sits at the game script's OWN path, and the .remap
            # points that path at itself: Godot checks a class_name against the
            # path the code was loaded from (stage 3, 2026-12-06), and follows a
            # .remap only once.
            write(os.path.join(MODS, "core", "res", rel), merge_file(rel, out))
            write(os.path.join(MODS, "core", "res", rel + ".remap"),
                  '[remap]\n\npath="res://%s"\n' % rel)
            entries.append({
                "target": "res://" + rel,
                "replace": "res://" + rel,
                "overrides": overridden,
                "vanilla_methods": vmethods,
            })
            lines.append("## %s (full replacement)" % rel)
            for k in ("changed", "added", "dropped", "merged", "resolved", "conflict", "manual"):
                if rep[k]:
                    lines.append("- **%s**: %s" % (k, ", ".join(rep[k])))
            lines.append("")
            conflicts += [(rel, k) for k in rep["conflict"]]
            print("%-55s replaced: %2d changed, %2d added, %d merged, %d hand-merged%s" % (rel, len(rep["changed"]), len(rep["added"]), len(rep["merged"]), len(rep["resolved"]), ("  CONFLICTS: %d" % len(rep["conflict"])) if rep["conflict"] else ""))
            continue
        dest = os.path.join(CORE_EXT, rel)
        write(dest, out)
        entry = {
            "target": "res://" + rel,
            "script": "res://sfmods/core/ext/" + rel,
            "overrides": overridden,
            "vanilla_methods": vmethods,
        }
        if rel in autoload_of:
            entry["autoload"] = autoload_of[rel]
        entries.append(entry)
        lines.append("## " + rel)
        for k in ("changed", "added", "dropped", "merged", "resolved", "conflict", "manual"):
            if rep[k]:
                lines.append("- **%s**: %s" % (k, ", ".join(rep[k])))
        lines.append("")
        conflicts += [(rel, k) for k in rep["conflict"]]
        print("%-55s %2d overridden, %2d added, %d merged, %d hand-merged%s%s" % (rel, len(rep["changed"]), len(rep["added"]), len(rep["merged"]), len(rep["resolved"]),
                                                    ("  (%d manual)" % len(rep["manual"])) if rep["manual"] else "",
                                                    ("  CONFLICTS: %d" % len(rep["conflict"])) if rep["conflict"] else ""))
    man_path = os.path.join(MODS, "core", "manifest.json")
    man = load_json(man_path)
    man["extensions"] = [e for e in man.get("extensions", []) if e.get("manual")] + entries
    save_json(man_path, man)
    write(os.path.join(MODS, "core", "CONVERT_REPORT.md"), "\n".join(lines) + "\n")
    print("Wrote %d extensions into mods/core (manifest updated, CONVERT_REPORT.md)." % len(entries))
    print("Game level names for the exported game: %d (mods/core/res/sfmods/core/game_levels.json)" % gen_game_levels())
    print("Game scripts: %s   base: %s   fork: %s" % (os.path.relpath(VANILLA, CODING), os.path.relpath(BASE, CODING), os.path.relpath(FORK, CODING)))
    if conflicts:
        print("\n%d member(s) were changed by both the game and the fork, on the same lines." % len(conflicts))
        print("Each is in tools/conflicts/ with <<<<<<< markers. Merge it by hand, save it in tools/resolved/")
        print("under the same name (no markers), and run convert again. Until then those members keep the GAME's version:")
        for rel, k in conflicts:
            print("   %s  %s" % (rel, k))
        sys.exit(1)


# ---------------------------------------------------------------------------
# sync: fork's new files -> feature mods
# ---------------------------------------------------------------------------

def _import_deps(fork_root, rel):
    """For an imported asset, the .import file and the files it produced."""
    imp = os.path.join(fork_root, rel + ".import")
    if not os.path.exists(imp):
        return []
    out = [rel + ".import"]
    for m in re.finditer(r'"(res://\.godot/imported/[^"]+)"', read(imp)):
        out.append(m.group(1)[len("res://"):])
    return out


def _walk(root, pattern):
    base = os.path.join(root, pattern.split("*")[0]).rstrip("/")
    if os.path.isfile(base):
        return [os.path.relpath(base, root).replace("\\", "/")]
    out = []
    for d, _dirs, fs in os.walk(base):
        for f in fs:
            rel = os.path.relpath(os.path.join(d, f), root).replace("\\", "/")
            if fnmatch.fnmatch(rel, pattern):
                out.append(rel)
    return sorted(out)


def sync_mod(mod_id):
    spec_path = os.path.join(MODS, mod_id, "sync.json")
    if not os.path.exists(spec_path):
        return
    spec = load_json(spec_path)
    res = os.path.join(MODS, mod_id, "res")
    for keep in spec.get("clean", []):
        p = os.path.join(res, keep)
        if os.path.isdir(p):
            rmtree(p)
        elif os.path.isfile(p):
            remove(p)
    skip = spec.get("skip", [])
    copied = 0
    for pattern in spec["include"]:
        for rel in _walk(FORK, pattern):
            if any(fnmatch.fnmatch(rel, s) for s in skip):
                continue
            if rel.endswith((".import", ".uid")):
                continue
            ext = os.path.splitext(rel)[1].lower()
            text_kinds = (".gd", ".tscn", ".tres", ".json", ".cfg", ".txt", ".md", ".gdshader", ".tas")
            deps = _import_deps(FORK, rel)
            if deps:
                for d in deps:
                    src = os.path.join(FORK, d)
                    if not os.path.exists(src):
                        print("  ! %s: imported file missing (open the fork in Godot once): %s" % (rel, d))
                        continue
                    copy_file(src, os.path.join(res, d))
                    copied += 1
                continue
            if ext not in text_kinds and ext not in (".png", ".wav", ".ogg", ".ttf"):
                continue
            copy_file(os.path.join(FORK, rel), os.path.join(res, rel))
            copied += 1
    # files taken under another name: [{"from": fork path, "to": mod path}]
    for c in spec.get("copy", []):
        src = os.path.join(FORK, c["from"])
        if not os.path.exists(src):
            print("  ! %s: no %s in the fork" % (mod_id, c["from"]))
            continue
        copy_file(src, os.path.join(res, c["to"]))
        copied += 1
    # rewrites (class_name removal and the like), applied to the copies
    for rw in spec.get("rewrite", []):
        for rel in _walk(res, rw["files"]):
            p = os.path.join(res, rel)
            text = read(p)
            new = text
            for r in rw.get("replace", []):
                new = new.replace(r["find"], r["with"])
            for r in rw.get("regex", []):
                new = re.sub(r["find"], r["with"], new, flags=re.M)
            if rw.get("prepend") and rw["prepend"] not in new:
                lines = new.split("\n")
                at = 0
                for i, ln in enumerate(lines[:5]):
                    if ln.startswith("extends ") or ln.startswith("@tool"):
                        at = i + 1
                lines.insert(at, rw["prepend"])
                new = "\n".join(lines)
            if new != text:
                write(p, new)
    print("%-16s %4d files copied from the fork" % (mod_id, copied))


def cmd_sync(args):
    ids = args or [d for d in sorted(os.listdir(MODS)) if os.path.exists(os.path.join(MODS, d, "sync.json"))]
    for i in ids:
        sync_mod(i)


# ---------------------------------------------------------------------------
# check / build
# ---------------------------------------------------------------------------

def mod_ids():
    return [d for d in sorted(os.listdir(MODS)) if os.path.exists(os.path.join(MODS, d, "manifest.json"))]


def mod_files(mod_id):
    res = os.path.join(MODS, mod_id, "res")
    out = []
    for d, _dirs, fs in os.walk(res):
        for f in fs:
            out.append(os.path.relpath(os.path.join(d, f), res).replace("\\", "/"))
    return sorted(out)


def check_mod(mod_id, all_paths=None):
    problems = []
    man = load_json(os.path.join(MODS, mod_id, "manifest.json"))
    if man.get("id") != mod_id:
        problems.append("manifest id %r is not the folder name" % man.get("id"))
    if not ID_RE.match(mod_id):
        problems.append("bad id (lowercase letters, digits, _)")
    if not VER_RE.match(str(man.get("version", ""))):
        problems.append("version must be MAJOR.MINOR.PATCH")
    for k in ("name", "description"):
        if not man.get(k):
            problems.append("manifest needs %s" % k)
    files = mod_files(mod_id)
    allowed_vanilla = set(man.get("replaces_vanilla", []))
    replaced = {e["replace"][6:] for e in man.get("extensions", []) if e.get("replace")} if mod_id == "core" else set()
    allowed_vanilla |= replaced
    for rel in files:
        p = os.path.join(MODS, mod_id, "res", rel)
        if rel.startswith(".godot/") and not rel.startswith(".godot/imported/"):
            problems.append("%s: only .godot/imported/ may ship" % rel)
        if not rel.startswith(".godot/") and os.path.exists(os.path.join(VANILLA, rel)) and rel not in allowed_vanilla:
            problems.append("%s replaces a game file (extend it in Core instead)" % rel)
        if rel.endswith(".gd"):
            text = read(p)
            m = re.search(r"^class_name\s+(\w+)", text, re.M)
            if m and rel in replaced:
                # A full replacement keeps the game's own class name, and only that.
                game = os.path.join(VANILLA, rel)
                if os.path.exists(game) and re.search(r"^class_name\s+%s\b" % m.group(1), read(game), re.M):
                    m = None
            if m:
                problems.append("%s declares class_name %s (mods can't add global classes; use a preload const)" % (rel, m.group(1)))
        if all_paths is not None:
            owner = all_paths.setdefault(rel, mod_id)
            if owner != mod_id and not rel.startswith(".godot/imported/"):
                problems.append("%s is also shipped by %s" % (rel, owner))
    res_set = set(files)
    for a in man.get("autoloads", []):
        path = a.get("path", "")
        if not path.startswith("res://") or path[6:] not in res_set:
            problems.append("autoload %s: %s is not in the mod" % (a.get("name"), path))
    for e in man.get("extensions", []):
        if e.get("replace"):
            if e["replace"][6:] not in res_set or (e["target"][6:] + ".remap") not in res_set:
                problems.append("replacement of %s is incomplete (needs %s and %s.remap)" % (e["target"], e["replace"], e["target"]))
        elif e["script"][6:] not in res_set:
            problems.append("extension script missing: %s" % e["script"])
        if not os.path.exists(os.path.join(VANILLA, e["target"][6:])):
            problems.append("extension target is not a game file: %s" % e["target"])
    if man.get("extensions") and mod_id != "core":
        problems.append("only Core extends game scripts (one owner per file); put the change behind a Core flag")
    for f in man.get("flags", {}):
        if not re.match(r"^[a-z_]+$", f):
            problems.append("bad flag name %s" % f)
    return man, problems


def cmd_check(args):
    ids = args or mod_ids()
    all_paths = {}
    bad = 0
    for i in ids:
        _man, problems = check_mod(i, all_paths)
        print("%-16s %s" % (i, "ok" if not problems else "%d problem(s)" % len(problems)))
        for p in problems:
            print("    - " + p)
        bad += len(problems)
    if bad:
        sys.exit(1)


def build_mod(mod_id):
    man, problems = check_mod(mod_id)
    if problems:
        die("%s fails its checks; run `sfmod check %s`." % (mod_id, mod_id))
    os.makedirs(DIST, exist_ok=True)
    out = os.path.join(DIST, "%s-%s.zip" % (mod_id, man["version"]))
    if os.path.exists(out):
        print("  (rebuilding %s at the same version: friends' managers take it by its checksum)" % os.path.basename(out))
    tmp = out + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        def add(arc, data: bytes):
            zi = zipfile.ZipInfo(arc, ZIP_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            z.writestr(zi, data)
        man_out = dict(man)
        man_out["built"] = time.strftime("%Y-%m-%d")
        add("sfmods/%s/manifest.json" % mod_id, json.dumps(man_out, indent=2).encode("utf-8"))
        for rel in mod_files(mod_id):
            with open(os.path.join(MODS, mod_id, "res", rel), "rb") as f:
                add(rel, f.read())
    os.replace(tmp, out)
    sha = sha256_file(out)
    print("%-16s %-8s %8.1f KB  %s" % (mod_id, man["version"], os.path.getsize(out) / 1024, sha[:16]))
    return out, sha, man


def cmd_build(args):
    ids = mod_ids() if (not args or args == ["all"]) else args
    all_paths = {}
    for i in ids:
        _m, p = check_mod(i, all_paths)
        if p:
            print("%s:" % i)
            for x in p:
                print("    - " + x)
            die("fix the problems above first")
    for i in ids:
        build_mod(i)
    if "core" in ids:
        print("Core ships inside the mod manager: run `npm run sync-sdk` in sf-mod-manager to take this build.")


# ---------------------------------------------------------------------------
# keys / index / publish
# ---------------------------------------------------------------------------

def sign(data: bytes) -> str:
    p = subprocess.run(["openssl", "dgst", "-sha256", "-sign", PRIVATE], input=data,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        die("signing failed: " + p.stderr.decode(errors="replace"))
    return base64.b64encode(p.stdout).decode("ascii")


def cmd_keygen(_args):
    if os.path.exists(PRIVATE):
        die("keys/mods_private.pem already exists; a new key would orphan every manager that trusts the old one.")
    os.makedirs(KEYS, exist_ok=True)
    subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:3072", "-out", PRIVATE], check=True)
    subprocess.run(["openssl", "pkey", "-in", PRIVATE, "-pubout", "-out", PUBLIC], check=True)
    print("Made keys/mods_private.pem (keep it on this PC only) and keys/mods_public.pem.")
    print("Put the public key into sf-mod-manager/src/core/trust.ts (MODS_PUBLIC_KEY_PEM).")


def latest_dist():
    """{id: (version, path)} for the newest zip of each mod in dist/."""
    best = {}
    for f in os.listdir(DIST) if os.path.isdir(DIST) else []:
        m = re.match(r"^([a-z][a-z0-9_]*)-(\d+\.\d+\.\d+)\.zip$", f)
        if not m:
            continue
        mid, ver = m.group(1), m.group(2)
        if mid not in best or ver_tuple(ver) > ver_tuple(best[mid][0]):
            best[mid] = (ver, os.path.join(DIST, f))
    return best


def changelog(mod_id, version):
    p = os.path.join(MODS, mod_id, "CHANGELOG.md")
    if not os.path.exists(p):
        return ""
    text = read(p)
    m = re.search(r"^##\s*%s\b.*?$(.*?)(?=^##\s|\Z)" % re.escape(version), text, re.M | re.S)
    return m.group(1).strip() if m else ""


def cmd_index(_args):
    if not os.path.exists(PRIVATE):
        die("no signing key; run `sfmod keygen` first")
    mods = []
    for mid, (ver, path) in sorted(latest_dist().items()):
        if mid == "core":
            continue  # Core ships inside the manager (npm run sync-sdk), never through the mod list
        with zipfile.ZipFile(path) as z:
            man = json.loads(z.read("sfmods/%s/manifest.json" % mid))
        mods.append({
            "id": mid, "version": ver, "sha256": sha256_file(path), "size": os.path.getsize(path),
            "manifest": man, "changelog": changelog(mid, ver),
        })
    index = {"format": 1, "generated": int(time.time()), "mods": mods}
    text = json.dumps(index, separators=(",", ":"), sort_keys=True)
    out = {"index": text, "sig": sign(text.encode("utf-8"))}
    save_json(os.path.join(DIST, "index.json"), out)
    print("Signed dist/index.json: " + ", ".join("%s %s" % (m["id"], m["version"]) for m in mods))


def ssh(cmd):
    return subprocess.run(["ssh"] + SSH_OPTS + [PI, cmd])


def confirm(question, args):
    """Ask before publishing. `--yes` answers it, for when a script or an agent
    runs the command and can't type (piping "y" in through wsl.exe from
    PowerShell doesn't arrive). Only use --yes when Frogorian has said to publish."""
    if "--yes" in args:
        print(question + "yes (--yes)")
        return True
    try:
        return input(question).strip().lower() == "y"
    except EOFError:
        print("\n(no answer: nothing to read the y/N from; pass --yes if Frogorian said to publish)")
        return False


def cmd_publish(args):
    idx_path = os.path.join(DIST, "index.json")
    upd = load_json(idx_path)
    index = json.loads(upd["index"])
    print("Publishing to the Pi:")
    for m in index["mods"]:
        print("  %-16s %s" % (m["id"], m["version"]))
    if not confirm("Everyone with the mod manager will be offered these. Go ahead? [y/N] ", args):
        die("nothing sent")
    if ssh("mkdir -p %s/blobs" % PI_MODS_DIR).returncode != 0:
        die("couldn't reach the Pi")
    staging = os.path.join(DIST, ".blobs")
    shutil.rmtree(staging, ignore_errors=True)
    os.makedirs(staging)
    for m in index["mods"]:
        src = os.path.join(DIST, "%s-%s.zip" % (m["id"], m["version"]))
        if sha256_file(src) != m["sha256"]:
            die("%s changed since `sfmod index`; run index again" % src)
        shutil.copy2(src, os.path.join(staging, m["sha256"]))
    p = subprocess.run(["rsync", "-a", "--ignore-existing", "-e", "ssh " + " ".join(SSH_OPTS),
                        staging + "/", "%s:%s/blobs/" % (PI, PI_MODS_DIR)])
    shutil.rmtree(staging, ignore_errors=True)
    if p.returncode != 0:
        die("sending the zips failed; the Pi still offers the previous index")
    p = subprocess.run(["scp", "-q"] + SSH_OPTS + [idx_path, "%s:%s/index.json.new" % (PI, PI_MODS_DIR)])
    if p.returncode != 0 or ssh("mv %s/index.json.new %s/index.json" % (PI_MODS_DIR, PI_MODS_DIR)).returncode != 0:
        die("sending the index failed; the Pi still offers the previous one")
    print("Published.")


# ---------------------------------------------------------------------------
# publish-manager: the mod manager's own update (Tauri updater format)
# ---------------------------------------------------------------------------
# The manager checks PUBLIC_SERVER/api/manager/latest (server.py serves
# manager/latest.json) and installs the installer it names, but only if that
# installer carries a signature from the updater key (made by
# `npm run tauri signer generate`, built in by scripts/release.ps1).

def manager_release():
    """(version, installer path, signature text, notes) of the built manager."""
    conf = load_json(os.path.join(MANAGER_DIR, "src-tauri", "tauri.conf.json"))
    ver = conf["version"]
    nsis = os.path.join(MANAGER_DIR, "src-tauri", "target", "release", "bundle", "nsis")
    exes = [f for f in (os.listdir(nsis) if os.path.isdir(nsis) else []) if f.endswith("_%s_x64-setup.exe" % ver)]
    if len(exes) != 1:
        die("no built installer for %s in %s; run .\\scripts\\release.ps1 in sf-mod-manager" % (ver, nsis))
    exe = os.path.join(nsis, exes[0])
    if not os.path.exists(exe + ".sig"):
        die("%s has no .sig: it was built without the updater key (use .\\scripts\\release.ps1)" % exes[0])
    sig = read(exe + ".sig").strip()
    # When this installer was built (release.ps1 writes it, and builds it into
    # the manager as SF_BUILD_TIME): same-version releases are told apart by it.
    bt = os.path.join(nsis, "build_time.txt")
    if not os.path.exists(bt) or os.path.getmtime(bt) < os.path.getmtime(exe) - 60:  # written right after the build
        die("%s has no build_time.txt from this build: build it with .\\scripts\\release.ps1" % exes[0])
    try:
        build_time = int(read(bt).strip())
    except ValueError:
        die("build_time.txt isn't a number")
    cl = os.path.join(MANAGER_DIR, "CHANGELOG.md")
    m = re.search(r"^##\s*%s\b.*?$(.*?)(?=^##\s|\Z)" % re.escape(ver), read(cl) if os.path.exists(cl) else "", re.M | re.S)
    if not m:
        die("sf-mod-manager/CHANGELOG.md has no '## %s' section (the update's notes)" % ver)
    return ver, exe, sig, m.group(1).strip(), build_time


def cmd_publish_manager(args):
    ver, exe, sig, notes, build_time = manager_release()
    p = subprocess.run(["ssh"] + SSH_OPTS + [PI, "cat %s/latest.json 2>/dev/null" % PI_MANAGER_DIR],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode not in (0, 1):
        die("couldn't reach the Pi")
    live, live_build = "", 0
    try:
        lj = json.loads(p.stdout.decode("utf-8") or "{}")
        live, live_build = lj.get("version", ""), int(lj.get("build", 0))
    except (ValueError, TypeError):
        pass
    # Newer = a higher version, or the same version built later (the manager's
    # updater compares the same way: src-tauri/src/lib.rs). While friends test,
    # everything stays 1.0.0 and only the build time moves.
    if live and ver_tuple(ver) < ver_tuple(live):
        die("the Pi already offers %s, newer than this %s" % (live, ver))
    if live and ver_tuple(ver) == ver_tuple(live) and build_time <= live_build:
        die("the Pi already has this build of %s (or a newer one); build again with .\\scripts\\release.ps1" % ver)
    sha = sha256_file(exe)
    built = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(build_time))
    latest = {
        "version": ver,
        "notes": notes,
        # pub_date is this build's build time, which the manager compares with its own
        "pub_date": built,
        "build": build_time,
        "platforms": {"windows-x86_64": {"signature": sig, "url": "%s/api/manager/blob/%s" % (PUBLIC_SERVER, sha)}},
    }
    print("Publishing Sir Fallen Mod Manager %s, built %s UTC (now on the Pi: %s)" % (
        ver, built.replace("T", " ").rstrip("Z"), (live + (" built " + time.strftime("%Y-%m-%d %H:%M", time.gmtime(live_build)) if live_build else "")) if live else "none"))
    print("  %s  %.1f MB" % (os.path.basename(exe), os.path.getsize(exe) / 1e6))
    print("  notes: " + (notes.replace("\n", "\n         ") or "-"))
    if not confirm("Every installed manager will update itself to this. Go ahead? [y/N] ", args):
        die("nothing sent")
    if ssh("mkdir -p %s/blobs" % PI_MANAGER_DIR).returncode != 0:
        die("couldn't reach the Pi")
    p = subprocess.run(["rsync", "-a", "--ignore-existing", "-e", "ssh " + " ".join(SSH_OPTS),
                        exe, "%s:%s/blobs/%s" % (PI, PI_MANAGER_DIR, sha)])
    if p.returncode != 0:
        die("sending the installer failed; the Pi still offers the previous version")
    os.makedirs(DIST, exist_ok=True)
    out = os.path.join(DIST, "manager_latest.json")
    save_json(out, latest)
    p = subprocess.run(["scp", "-q"] + SSH_OPTS + [out, "%s:%s/latest.json.new" % (PI, PI_MANAGER_DIR)])
    if p.returncode != 0 or ssh("mv %s/latest.json.new %s/latest.json" % (PI_MANAGER_DIR, PI_MANAGER_DIR)).returncode != 0:
        die("sending latest.json failed; the Pi still offers the previous version")
    print("Published. Managers pick it up the next time they start.")


def cmd_status(_args):
    for mid in mod_ids():
        man = load_json(os.path.join(MODS, mid, "manifest.json"))
        built = latest_dist().get(mid)
        print("%-16s source %-8s built %s" % (mid, man["version"], built[0] if built else "-"))
    if os.path.exists(os.path.join(DIST, "index.json")):
        idx = json.loads(load_json(os.path.join(DIST, "index.json"))["index"])
        print("index.json: " + ", ".join("%s %s" % (m["id"], m["version"]) for m in idx["mods"]))


# ---------------------------------------------------------------------------
# devprep / devreport: test the loader and mods without the manager
# ---------------------------------------------------------------------------
# Mirrors sf-mod-manager/src/core/overridecfg.ts (autoloadPlan / overrideCfg);
# keep the two in step.

VANILLA_AUTOLOADS = [
    ("Utils", "res://singletons/utils.gd"), ("Events", "res://singletons/Events.gd"),
    ("Sounds", "res://singletons/sounds.tscn"), ("Stats", "res://singletons/stats.gd"),
    ("SirDownwellStats", "res://levels/other_levels/sir_downwell/sir_downwell_stats.gd"),
    ("GlobalSteam", "res://singletons/steam.tscn"), ("SaveAndLoad", "res://save_and_load/save_and_load.gd"),
    ("GlobalTimer", "res://singletons/global_timer.tscn"), ("MPManager", "res://singletons/mp_manager.gd"),
    ("RaceManager", "res://singletons/race_manager.gd"), ("Comms", "res://singletons/comms.gd"),
    ("GhostRecorder", "res://singletons/ghost_recorder.gd"), ("DevConsole", "res://singletons/dev_console.gd"),
    ("GifRecorder", "res://singletons/gif_recorder.gd"), ("Screenshotter", "res://singletons/screenshotter.gd"),
    ("ChaosManager", "res://singletons/chaos_manager.gd"), ("Birthdays", "res://singletons/birthdays.gd"),
    ("PartyManager", "res://singletons/party_manager.gd"), ("GoldBoard", "res://singletons/gold_board.gd"),
    ("Casino", "res://singletons/casino.gd"),
    # new in the September 2026 build (Phase 0 test); they use Utils/Stats/SaveAndLoad, so last
    ("DayNight", "res://singletons/day_night.gd"), ("GhostSpectate", "res://singletons/ghost_spectate.gd"),
]
DEVPLAY = os.path.join(DIST, "devplay")


def dev_order(ids):
    mans = {i: load_json(os.path.join(MODS, i, "manifest.json")) for i in mod_ids()}
    want, order, state = ["core"] + [i for i in ids if i != "core"], [], {}

    def visit(i, path):
        if i not in mans:
            die("no mod %s (needed by %s)" % (i, " -> ".join(path) or "you"))
        if state.get(i) == 2:
            return
        if state.get(i) == 1:
            die("circular dependency: " + " -> ".join(path + [i]))
        state[i] = 1
        for d in sorted(mans[i].get("requires", {})):
            visit(d, path + [i])
        state[i] = 2
        order.append(mans[i])
    for i in want:
        visit(i, [])
    for m in order:
        for c in m.get("conflicts", []):
            if any(o["id"] == c for o in order):
                die("%s conflicts with %s" % (m["id"], c))
    return order


def override_cfg(profile, order):
    vanilla_names = {n for n, _ in VANILLA_AUTOLOADS}
    early, late, ext_for = [], {}, {}
    for m in order:
        for e in m.get("extensions", []):
            if e.get("autoload"):
                ext_for[e["autoload"]] = e["script"]
        for a in m.get("autoloads", []):
            if a["name"] in vanilla_names or a["name"] == "SFBoot":
                die("%s declares autoload %s, which is the game's or the loader's" % (m["id"], a["name"]))
            if a.get("early"):
                early.append((a["name"], a["path"]))
            else:
                prev = late.get(a["name"])
                if prev and not a.get("stub"):
                    del late[a["name"]]
                if not prev or not a.get("stub"):
                    late[a["name"]] = (a["name"], a["path"])
    plan = [("SFBoot", "res://sfboot/boot.gd")] + early
    plan += [(n, ext_for.get(n, p)) for n, p in VANILLA_AUTOLOADS] + list(late.values())
    lines = ["; Written by sfmod devprep for %s. Rewritten each time." % profile, "",
             "[application]", "", "config/use_custom_user_dir=true", 'config/custom_user_dir_name="SirFallenModded"', "",
             "[debug]", "", "file_logging/enable_file_logging=true", "file_logging/enable_file_logging.pc=true", "",
             "[autoload]", ""]
    lines += ["%s=null" % n for n, _ in VANILLA_AUTOLOADS] + [""]
    lines += ['%s="*%s"' % (n, p) for n, p in plan] + [""]
    return "\n".join(lines), [n for n, _ in plan]


def cmd_devprep(args):
    """devprep [mod ...]: dist/devplay/ = override.cfg, sf_launch.json, sfboot/, mods/ (built zips)."""
    order = dev_order(args)
    built = latest_dist()
    os.makedirs(os.path.join(DEVPLAY, "mods"), exist_ok=True)
    for f in os.listdir(os.path.join(DEVPLAY, "mods")):
        os.remove(os.path.join(DEVPLAY, "mods", f))
    mods = []
    for m in order:
        b = built.get(m["id"])
        if not b or b[0] != m["version"]:
            die("%s %s isn't built; run `sfmod build %s`" % (m["id"], m["version"], m["id"]))
        name = os.path.basename(b[1])
        shutil.copy2(b[1], os.path.join(DEVPLAY, "mods", name))
        mods.append({"id": m["id"], "version": m["version"], "zip": "mods/" + name, "sha256": sha256_file(b[1])})
    os.makedirs(os.path.join(DEVPLAY, "sfboot"), exist_ok=True)
    shutil.copy2(os.path.join(SDK, "loader", "sfboot", "boot.gd"), os.path.join(DEVPLAY, "sfboot", "boot.gd"))
    profile = "devplay: " + ", ".join(m["id"] for m in order)
    cfg, planned = override_cfg(profile, order)
    write(os.path.join(DEVPLAY, "override.cfg"), cfg)
    save_json(os.path.join(DEVPLAY, "sf_launch.json"), {
        "format": 1, "profile": profile, "mods": mods, "configs": {}, "report": "", "planned_autoloads": planned})
    for f in ("sf_report.json",):
        p = os.path.join(DEVPLAY, f)
        if os.path.exists(p):
            os.remove(p)
    print("dist/devplay ready: " + ", ".join("%s %s" % (m["id"], m["version"]) for m in order))


def cmd_devreport(_args):
    p = os.path.join(DEVPLAY, "sf_report.json")
    if not os.path.exists(p):
        die("no dist/devplay/sf_report.json: the game ignored override.cfg, or never started")
    r = load_json(p)
    launch = load_json(os.path.join(DEVPLAY, "sf_launch.json"), {})
    ok = lambda b: "PASS" if b else "FAIL"  # noqa: E731
    print("%-44s %s" % ("Loader finished", ok(r.get("boot") == "ok" and not r.get("fail"))))
    if r.get("fail"):
        print("    " + r["fail"].replace("\n", "\n    "))
    print("%-44s %s" % ("Loader ran first", ok(r.get("boot_first"))))
    print("%-44s %s  %s" % ("Modded save folder", ok(str(r.get("user_dir", "")).endswith("SirFallenModded")), r.get("user_dir")))
    print("%-44s %s  %s" % ("Mods mounted", ok(len(r.get("mods", [])) == len(launch.get("mods", []))),
                            ", ".join("%s %s" % (m["id"], m["version"]) for m in r.get("mods", []))))
    print("%-44s %s  %d methods" % ("Steam gate installed", ok(r.get("gate_took_over_path")), len(r.get("gated", []))))
    print("%-44s %s  %d" % ("Extensions installed", ok(not r.get("extension_failures")), len(r.get("extensions", []))))
    for f in r.get("extension_failures", []):
        print("    - %s %s: %s" % (f["mod"], f["script"], f["why"]))
    a = r.get("after_startup") or {}
    print("%-44s %s" % ("Core reported after startup", ok(bool(a))))
    if a:
        print("%-44s %s" % ("GlobalSteam runs through the gate", ok(a.get("global_steam_uses_gate"))))
        print("%-44s %s  id %s" % ("Steam connected", ok(a.get("steam_running")), a.get("steam_id")))
    planned = set(launch.get("planned_autoloads", []))
    extra = [x["name"] for x in r.get("autoloads", []) if x["name"] not in planned]
    if extra:
        print("%-44s FAIL  %s (add them to VANILLA_AUTOLOADS here and in the manager)" % ("Autoloads the game has that we didn't list", ", ".join(extra)))
    drift = r.get("drift", {})
    print("%-44s %d script(s)" % ("Drift (live game vs the code Core was built on)", len(drift)))
    for t, d in sorted(drift.items()):
        bad = (" OVERRIDDEN BUT GONE: " + ", ".join(d["overrides_of_gone"])) if d["overrides_of_gone"] else ""
        print("    %s  new: %s  gone: %s%s" % (t, ", ".join(d["new_in_game"]) or "-", ", ".join(d["gone_from_game"]) or "-", bad))
    print("%-44s %d" % ("Steam writes blocked", r.get("blocked_total", 0)))
    for c in r.get("blocked_calls", [])[-15:]:
        print("    " + c)


COMMANDS = {
    "convert": cmd_convert, "sync": cmd_sync, "check": cmd_check, "build": cmd_build,
    "keygen": cmd_keygen, "index": cmd_index, "publish": cmd_publish, "publish-manager": cmd_publish_manager, "status": cmd_status,
    "devprep": cmd_devprep, "devreport": cmd_devreport,
}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(2)
    COMMANDS[sys.argv[1]](sys.argv[2:])
