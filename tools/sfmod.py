#!/usr/bin/env python3
"""Sir Fallen mod SDK tool (the public workspace: SPEC.md section 13).

Run from Windows with .\\sfmod.ps1 <command> (it runs this in WSL), or with
python3 in WSL from sf-sdk: python3 tools/sfmod.py <command>.

    convert              fork scripts -> Mod API's extensions (convert_rules.json), into mods/modapi
    sync [mod]           copy the fork's new files into the feature mods (mods/<id>/sync.json)
    check [ids] [--json] manifest v2 rules, the scanner, and the overlap report of the mods together
    order [ids]          the load order of these mods (plus Mod API and what they require)
    build [ids|all]      check, then zip each mod into sf-sdk/dist/<id>-<version>.zip
    pack <id>            build a resource pack (tools/sfpack.py)
    pack-template        the template pack (tools/sfpack.py)
    keygen               make TEST signing keys in sf-sdk/keys (refuses to overwrite)
    index                sign dist/ into _local_publish/mods/index-v2.json (+ v1 index.json), test key
    publish              copy the blobs next to the index in _local_publish/mods (local; no network)
    publish-manager      the built manager's update into _local_publish/manager (local)
    vendor-scanner       copy sf-mod-manager/index/scanner into tools/sfscan (with its source hash)
    game-api             write game_api/game_api.json from the decompile (no code in it)
    devprep [mods]       dist/devplay/: override.cfg, sf_launch.json, sfboot/, mod zips
    devreport            read dist/devplay/sf_report.json
    status               what's built, what's in the local index

publish and publish-manager never reach the Pi before the launch (PI_PUBLISH_BLOCKED);
after it, only with --target pi AND SF_ALLOW_PI=1.
Paths: SF_WORKSPACE, SF_MODS, SF_BASE, SF_VANILLA, SF_FORK, SF_MANAGER,
SF_PUBLISH_DIR, SF_INDEX_REPO, SF_EDITION (next|live), SF_GAME (api|decompile).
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
from gdsplit import split, index as gd_index, Member, extends_of  # noqa: E402
import sfmodlib as L  # noqa: E402
import gameapi as G  # noqa: E402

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
# What check/build/pack know about the game: the decompile when it's here,
# otherwise sf-sdk/game_api/game_api.json (made by `sfmod game-api`; outside
# modders have only this). SF_GAME=api or SF_GAME=decompile picks one.
GAME_API = os.path.join(SDK, "game_api", "game_api.json")
HAVE_DECOMP = os.path.isdir(VANILLA) and ("SF_VANILLA" in os.environ or VANILLA == _CURRENT)
FORK = os.environ.get("SF_FORK", os.path.join(CODING, "sir-fallen-level-editor"))
MODS = os.path.abspath(os.environ.get("SF_MODS", os.path.join(WORKSPACE, "mods")))
DIST = os.path.join(SDK, "dist")
KEYS = os.path.join(SDK, "keys")          # TEST keys in the workspace (git-ignored)
PRIVATE = os.path.join(KEYS, "mods_private.pem")
PUBLIC = os.path.join(KEYS, "mods_public.pem")
RULES = os.path.join(HERE, "convert_rules.json")
RESOLVED = os.path.join(HERE, "resolved")     # hand-merged members, one file each
CONFLICTS = os.path.join(HERE, "conflicts")   # written by convert when a merge needs a hand
CORE_EXT = os.path.join(MODS, "modapi", "res", "sfmods", "modapi", "ext")
MANAGER_DIR = os.path.abspath(os.environ.get("SF_MANAGER", os.path.join(WORKSPACE, "sf-mod-manager")))
PUBLISH = os.path.abspath(os.environ.get("SF_PUBLISH_DIR", os.path.join(WORKSPACE, "_local_publish")))
INDEX_REPO = os.path.abspath(os.environ.get("SF_INDEX_REPO", os.path.join(WORKSPACE, "sf-mod-manager", "index")))
# next = this workspace (SirFallenModdedNext, local server); live = the real names at launch.
EDITION = os.environ.get("SF_EDITION", "next")
USER_DIRS = {"next": "SirFallenModdedNext", "live": "SirFallenModded"}
# An agent (Claude Code sets CLAUDECODE=1; sfmod.ps1 passes it on as SF_AGENT=1)
# gets a save folder of its own, so SirFallenModdedNext is only ever Frogorian's.
AGENT_USER_DIR = "SirFallenModdedAgent"
AGENT = os.environ.get("SF_AGENT") == "1" or os.environ.get("CLAUDECODE") == "1"
LOCAL_SERVER = "http://127.0.0.1:8790"

# --- the old Pi route: only with `--target pi` AND SF_ALLOW_PI=1 (never from an agent)
# Switched off entirely until the public launch (Frogorian, 2026-12-13): from this
# workspace it would upload a test-key index that friends' managers refuse.
# LAUNCH_PLAN.md says when to set it to False.
PI_PUBLISH_BLOCKED = True
PI = os.environ.get("SF_PI", "")  # user@address of the Pi; set it on the PC that publishes
SSH_OPTS = ["-o", "BatchMode=yes", "-o", "HostKeyAlias=10.0.0.17"]
PI_MODS_DIR = "sirfallen-levels/mods"
PI_MANAGER_DIR = "sirfallen-levels/manager"
# The level server's public address, as the manager and the level editor use it
# (sf-mod-manager/src/core/edition.ts LIVE_SERVER, le_online.gd SERVER).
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
# convert: fork -> Mod API extension scripts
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


CORE_REPLACE = os.path.join(MODS, "modapi", "res", "sfmods", "modapi", "replace")

REPLACE_HEADER = """# GENERATED by sir-fallen-sdk/tools/sfmod.py convert -- do not edit by hand.
# A FULL REPLACEMENT of res://{rel}: the game's current script ({van_rel}) with the
# level editor fork's changes applied (tools/convert_rules.json). Mod API's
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
        parts.append("# --- added by the level editor fork / Mod API ---")
        parts.extend(extra)
    return REPLACE_HEADER.format(rel=rel, van_rel=os.path.relpath(VANILLA, CODING)) + "\n" + "\n\n".join(parts) + "\n"


def gen_game_levels():
    """mods/modapi/.../game_levels.json: {scene path: level_name} for every game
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
    dest = os.path.join(MODS, "modapi", "res", "sfmods", "modapi", "game_levels.json")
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
            fp = os.path.join(MODS, "modapi", "res", f)
            if os.path.exists(fp):
                remove(fp)
    for rel in sorted(files, key=lambda r: (order.index(r) if r in order else len(order), r)):
        out, overridden, vmethods, rep = convert_file(rel, rules, rules.get("global_regex", []))
        if rel in replace:
            # The replacement sits at the game script's OWN path, and the .remap
            # points that path at itself: Godot checks a class_name against the
            # path the code was loaded from (stage 3, 2026-12-06), and follows a
            # .remap only once.
            write(os.path.join(MODS, "modapi", "res", rel), merge_file(rel, out))
            write(os.path.join(MODS, "modapi", "res", rel + ".remap"),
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
        # Every function the link defines that the game script (or a script it
        # extends) has is an override, also ones the fork only added in a child.
        inherited = set(L.func_info(out)) & game_methods("res://" + rel)
        overridden += sorted(inherited - set(overridden) - L.NEVER_SUPER)
        dest = os.path.join(CORE_EXT, rel)
        write(dest, out)
        entry = {
            "target": "res://" + rel,
            "script": "res://sfmods/modapi/ext/" + rel,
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
    man_path = os.path.join(MODS, "modapi", "manifest.json")
    man = load_json(man_path)
    man["extensions"] = [e for e in man.get("extensions", []) if e.get("manual")] + entries
    save_json(man_path, man)
    write(os.path.join(MODS, "modapi", "CONVERT_REPORT.md"), "\n".join(lines) + "\n")
    print("Wrote %d extensions into mods/modapi (manifest updated, CONVERT_REPORT.md)." % len(entries))
    print("Game level names for the exported game: %d (mods/modapi/res/sfmods/modapi/game_levels.json)" % gen_game_levels())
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
# reading mods and the game
# ---------------------------------------------------------------------------

def mod_ids():
    if not os.path.isdir(MODS):
        return []
    return [d for d in sorted(os.listdir(MODS)) if os.path.exists(os.path.join(MODS, d, "manifest.json"))]


def raw_manifest(mod_id):
    return load_json(os.path.join(MODS, mod_id, "manifest.json"))


def _skipped(rel):
    """Files a zip never gets: names starting with '.' (except the imported
    assets under .godot/imported/) and Godot's editor-only *.uid files."""
    if rel.startswith(".godot/imported/"):
        return False
    return any(p.startswith(".") for p in rel.split("/")) or rel.endswith(".uid")


def mod_files(mod_id, sub="res", everything=False):
    root = os.path.join(MODS, mod_id, sub)
    out = []
    for d, dirs, fs in os.walk(root):
        dirs.sort()
        for f in fs:
            rel = os.path.relpath(os.path.join(d, f), root).replace("\\", "/")
            if everything or not _skipped(rel):
                out.append(rel)
    return sorted(out)


def core_api():
    p = os.path.join(MODS, "modapi", "manifest.json")
    if os.path.exists(p):
        api = load_json(p).get("sf_api")
        if isinstance(api, int):
            return api
    return 2


_GAME = []


def game():
    """The game's files and scripts (gameapi.GameInfo): the decompile when it's
    here, else game_api.json. Same answers either way (tests/test_game_api.py)."""
    if _GAME:
        return _GAME[0]
    want = os.environ.get("SF_GAME", "")
    if want not in ("", "api", "decompile"):
        die("SF_GAME is api or decompile")
    if want == "decompile" or (want == "" and HAVE_DECOMP):
        if not os.path.isdir(VANILLA):
            die("SF_GAME=decompile, but there is no decompile at %s (SF_VANILLA)" % VANILLA)
        g = G.from_decompile(VANILLA)
    elif os.path.isfile(GAME_API):
        g = G.from_json(GAME_API)
    else:
        die("no decompile and no %s: sfmod can't tell game files apart (get game_api.json from the SDK repo)" % GAME_API)
    _GAME.append(g)
    return g


def use_game(g):
    """Switch what sfmod knows about the game (tests)."""
    _GAME[:] = [g]


def game_classes():
    """{res path: class_name} of the game's scripts."""
    return game().classes()


def game_methods(target):
    """Function names of a game script and the scripts it extends."""
    return game().methods(target)


def game_parent(target):
    """The game script a game script extends (res path), or None (a native class)."""
    return game().parent(target)


def game_depth(target):
    """How many scripts a game script sits on, itself included.
    The loader extends parents before children by it (built manifests' "depth")."""
    return game().depth(target)


def vanilla_methods(target):
    return game().own_funcs(target)


def link_source(mod_id, script_path):
    if not isinstance(script_path, str) or not script_path.startswith("res://"):
        return None
    p = os.path.join(MODS, mod_id, "res", script_path[len("res://"):])
    return read(p) if os.path.isfile(p) else None


def git_out(repo, *args):
    p = subprocess.run(["git", "-C", repo] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return p.stdout.decode("utf-8", "replace").strip() if p.returncode == 0 else ""


# ---------------------------------------------------------------------------
# scanner (canonical copy in sf-mod-manager/index/scanner, vendored into tools/sfscan)
# ---------------------------------------------------------------------------

_SCANNER = []


SCANNER_FILES = ("sfscan.py", "rules.json")
VENDORED_SCANNER = os.path.join(HERE, "sfscan")


def scanner_dirs():
    """Where check looks for the scanner, in order: the index repo next door
    (the canonical copy), then the copy vendored into tools/sfscan."""
    return [os.path.join(INDEX_REPO, "scanner"), VENDORED_SCANNER]


def scanner():
    """The sfscan module, or None ("scanner not available")."""
    if _SCANNER:
        return _SCANNER[0]
    mod = None
    for d in scanner_dirs():
        if os.path.isfile(os.path.join(d, "sfscan.py")):
            sys.path.insert(0, d)
            try:
                import sfscan  # noqa: F401
                mod = sys.modules["sfscan"]
            except Exception as e:  # noqa: BLE001
                print("  ! the scanner in %s failed to load: %s" % (d, e), file=sys.stderr)
            break
    _SCANNER.append(mod)
    return mod


def scan_mod(mod_id, version=2):
    """(problems, warnings) from the scanner (SPEC 11). A repo's scan_allow.json
    is the author's proposal: its findings show as "needs review", never pass.
    Mod API's own scan_allow.json is Frogorian's (Mod API ships inside the manager), so it
    counts as reviewed. Only warnings for v1 manifests: the v2 index can't list
    them anyway; moving a mod to v2 makes them errors."""
    sc = scanner()
    if sc is None:
        return [], ["scanner not available (sf-mod-manager/index/scanner or tools/sfscan): not scanned"]
    folder = os.path.join(MODS, mod_id)
    allow = None
    if mod_id == "modapi" and os.path.exists(os.path.join(folder, "scan_allow.json")):
        allow = sc.read_allow_file(os.path.join(folder, "scan_allow.json"))
    try:
        r = sc.scan_path(folder, allow=allow)
    except Exception as e:  # noqa: BLE001
        return [], ["scanner failed: %s" % e]
    probs, warns, minor = [], [], 0
    for f in r.get("findings", []):
        if f.get("allowed_by"):
            continue
        line = "scan %s %s:%s %s" % (f.get("rule"), f.get("file"), f.get("line"), str(f.get("text", "")).strip()[:80])
        if f.get("severity") == "error":
            if f.get("author_allowed"):
                warns.append(line + " (allowed by the author's scan_allow.json: needs review)")
            elif version < 2 or mod_id == "modapi":
                warns.append(line + (" (an error once this mod is v2)" if version < 2 else ""))
            else:
                probs.append(line)
        elif f.get("severity") == "warn":
            if VERBOSE:
                warns.append(line)
            else:
                minor += 1
    if minor:
        warns.append("scanner: %d warning(s) (--verbose lists them)" % minor)
    return probs, warns


# ---------------------------------------------------------------------------
# check
# ---------------------------------------------------------------------------

LOAD_RE = re.compile(r"\b(?:pre)?load\s*\(\s*[\"'](res://[^\"']+)[\"']")


def _code_text(text):
    """GDScript with comments and string contents removed (for name searches)."""
    return "\n".join(L._strip_comments_and_strings(ln) for ln in text.split("\n"))


def check_mod(mod_id, ctx):
    """(normalized manifest, problems, warnings) for one mod repo."""
    raw = raw_manifest(mod_id)
    errs, warns = L.validate(raw, mod_id, core_api=ctx["api"])
    man = L.normalize(raw)
    problems, warnings = list(errs), list(warns)
    for f in man["_ignored_flags"]:
        warnings.append("flag %s is ignored now (SPEC 1.3)" % f)
    is_core = mod_id == "modapi"
    if man["type"] == "pack":
        if not os.path.isdir(os.path.join(MODS, mod_id, "pack")):
            problems.append("a resource pack keeps its files in pack/")
        return man, problems, warnings
    files = mod_files(mod_id, everything=True)
    res_set = set(files)
    replaced = {e["replace"][6:] for e in man["extensions"] if e.get("replace")} if is_core else set()
    classes = game_classes()
    other_autoloads = ctx["autoloads"]        # name -> mod id, every mod's
    requires = set(man["requires"])
    for rel in files:
        p = os.path.join(MODS, mod_id, "res", rel)
        if rel.startswith(".godot/") and not rel.startswith(".godot/imported/"):
            problems.append("%s: only .godot/imported/ may ship" % rel)
            continue
        if _skipped(rel):
            continue
        if not rel.startswith(".godot/") and game().has_file(rel) and rel not in replaced:
            problems.append("%s replaces a game file (extend it instead)" % rel)
        owner = ctx["paths"].setdefault(rel, mod_id)
        if owner != mod_id and not rel.startswith(".godot/imported/"):
            problems.append("%s is also shipped by %s" % (rel, owner))
        if not rel.endswith(".gd"):
            continue
        text = read(p)
        m = re.search(r"^class_name\s+(\w+)", text, re.M)
        if m and rel in replaced:
            # A full replacement keeps the game's own class name, and only that.
            if classes.get("res://" + rel) == m.group(1):
                m = None
        if m:
            problems.append("%s declares class_name %s (mods can't add global classes; use a preload const)" % (rel, m.group(1)))
        code = _code_text(text)
        for lm in LOAD_RE.finditer(text):
            if lm.group(1) in ctx["ext_scripts"]:
                problems.append("%s loads the extension script %s (only the loader may: SPEC 2.2)" % (rel, lm.group(1)))
        if is_core:
            # Mod API is always on and requires nothing: naming a mod's autoload
            # (TASManager, PracticeMode, SFUncappedFps, ...) breaks it when that mod is off.
            for name, owner_id in other_autoloads.items():
                if owner_id != "modapi" and re.search(r"\b%s\b" % re.escape(name), code):
                    problems.append("%s names %s's autoload %s; Mod API goes through the SF API (SPEC 3.10)" % (rel, owner_id, name))
        if not is_core:
            for name, owner_id in other_autoloads.items():
                if owner_id in (mod_id, "modapi") or owner_id in requires:
                    continue
                if re.search(r"\b%s\b" % re.escape(name), code):
                    msg = "%s names %s's autoload %s without requiring %s (use get_node_or_null(\"/root/%s\"))" % (
                        rel, owner_id, name, owner_id, name)
                    (problems if man["_v"] >= 2 else warnings).append(msg)
    for a in man["autoloads"]:
        path = a.get("path", "")
        if not path.startswith("res://") or path[6:] not in res_set:
            problems.append("autoload %s: %s is not in the mod" % (a.get("name"), path))
    for e in man["extensions"]:
        t = e.get("target", "")
        if not (t.startswith("res://") and game().has_file(t[6:])):
            problems.append("extension target is not a game file: %s" % t)
        if e.get("replace"):
            if e["replace"][6:] not in res_set or (t[6:] + ".remap") not in res_set:
                problems.append("replacement of %s is incomplete (needs %s and %s.remap)" % (t, e["replace"], t))
            continue
        s = e.get("script", "")
        if not isinstance(s, str) or s[6:] not in res_set:
            problems.append("extension script missing: %s" % s)
            continue
        src = read(os.path.join(MODS, mod_id, "res", s[6:]))
        if L.first_code_line(src) != 'extends "%s"' % t:
            problems.append("%s must start with exactly: extends \"%s\"" % (s, t))
        if not is_core and t in classes and t != L.STEAM_SCRIPT:
            problems.append("%s has a class_name (%s): mods can't extend it (SPEC 2.5)" % (t, classes[t]))
        if is_core or man["_v"] < 2:
            continue
        below = game_methods(t) | ctx["core_funcs"].get(t, set())
        info = L.func_info(src)
        for f, fi in info.items():
            if fi["static"] and f in below:
                problems.append("%s: static func %s overrides; static overrides aren't reached (SPEC 2.3)" % (s, f))
            if f in (e.get("replaces") or []) and f not in below:
                warnings.append("%s: %s is in replaces but there is nothing below to replace" % (s, f))
        for kind, n in L.added_members(src):
            if kind == "func" and n in below:
                continue
            if not (n.startswith(mod_id + "_") or n.startswith("_" + mod_id + "_")):
                problems.append("%s adds %s %s: names a link adds must start with %s_ or _%s_ (SPEC 2.3)" % (
                    s, kind, n, mod_id, mod_id))
    probs, warns2 = scan_mod(mod_id, man["_v"])
    return man, problems + probs, warnings + warns2


def _closure(ids, all_ids):
    """ids plus core plus everything they require (that exists)."""
    out, todo, missing = [], ["modapi"] + list(ids), []
    while todo:
        i = todo.pop(0)
        if i in out:
            continue
        if i not in all_ids:
            missing.append(i)
            continue
        out.append(i)
        for d in (raw_manifest(i).get("requires") or {}):
            todo.append(d)
    return out, missing


def run_checks(ids=None):
    """Checks the given mods (default: every mod in MODS) as if all were on together."""
    all_ids = mod_ids()
    want = list(ids) if ids else all_ids
    chosen, missing = _closure(want, all_ids)
    ctx = {"api": core_api(), "paths": {}, "autoloads": {}, "ext_scripts": set(), "core_funcs": {}}
    raws = {i: raw_manifest(i) for i in all_ids}
    for i, r in raws.items():
        for a in r.get("autoloads", []) or []:
            if isinstance(a, dict) and not a.get("stub") and a.get("name"):
                ctx["autoloads"].setdefault(a["name"], i)
        for e in r.get("extensions", []) or []:
            if isinstance(e, dict) and isinstance(e.get("script"), str):
                ctx["ext_scripts"].add(e["script"])
    if "modapi" in raws:
        for e in raws["modapi"].get("extensions", []):
            src = link_source("modapi", e.get("script"))
            if src is not None:
                ctx["core_funcs"][e["target"]] = set(L.func_info(src))
    out = {"mods": {}, "order": [], "general": [], "overlaps": None}
    for i in missing:
        out["general"].append("no mod %s (required by a mod being checked)" % i)
    mans = {}
    for i in chosen:
        man, p, w = check_mod(i, ctx)
        mans[i] = man
        out["mods"][i] = {"problems": p, "warnings": w}
    code = [mans[i] for i in chosen if mans[i]["type"] == "code"]
    try:
        order = L.load_order(code)
        out["order"] = [m["id"] for m in order]
    except L.OrderError as e:
        out["general"].append(str(e))
        order = code
    try:
        L.autoload_plan(order, VANILLA_AUTOLOADS)
    except L.PlanError as e:
        out["general"].append(str(e))
    on = set(chosen)
    for m in code:
        for c in m["conflicts"]:
            if c in on:
                out["mods"][m["id"]]["warnings"].append("conflicts with %s (both are being checked together)" % c)
    out["overlaps"] = L.overlap_report(order, link_source, game_methods, frozenset(game_classes()))
    bad = sum(len(v["problems"]) for v in out["mods"].values()) + len(out["general"])
    bad += sum(1 for f in out["overlaps"]["findings"] if f["severity"] == "error")
    out["bad"] = bad
    return out


def print_checks(res, show_ok=True):
    for i, v in res["mods"].items():
        if v["problems"] or show_ok:
            print("%-18s %s" % (i, "ok" if not v["problems"] else "%d problem(s)" % len(v["problems"])))
        for p in v["problems"]:
            print("    - " + p)
        for w in v["warnings"]:
            print("    ~ " + w)
    for g in res["general"]:
        print("  ! " + g)
    if res["order"]:
        print("Load order: " + ", ".join(res["order"]))
    f = res["overlaps"]["findings"]
    print("Overlaps: %d finding(s)" % len(f))
    for x in f:
        print("  [%s] %s (%s)" % (x["severity"], x["text"], x["kind"]))


VERBOSE = False


def cmd_check(args):
    """check [ids] [--json] [--verbose]: v2 rules, the scanner, and the overlap report of the mods together."""
    global VERBOSE
    VERBOSE = "--verbose" in args
    as_json = "--json" in args
    ids = [a for a in args if not a.startswith("--")]
    res = run_checks(ids)
    if as_json:
        print(json.dumps(res["overlaps"], indent=2))
        if res["bad"]:
            sys.stderr.write("%d problem(s); run without --json to see them\n" % res["bad"])
    else:
        print_checks(res)
    if res["bad"]:
        sys.exit(1)


def cmd_order(args):
    """order [ids]: the load order of these mods (plus Mod API and what they require)."""
    chosen, missing = _closure([a for a in args if not a.startswith("--")], mod_ids())
    if missing:
        die("no mod " + ", ".join(missing))
    code = [L.normalize(raw_manifest(i)) for i in chosen]
    code = [m for m in code if m["type"] == "code"]
    try:
        print("\n".join(m["id"] for m in L.load_order(code)))
    except L.OrderError as e:
        die(str(e))


# ---------------------------------------------------------------------------
# build
# ---------------------------------------------------------------------------

def built_date(mod_id):
    """The mod repo's last commit date, so the same commit gives the same zip (SPEC 13.4)."""
    return built_date_of(os.path.join(MODS, mod_id))


def built_date_of(folder):
    """The last commit date of a folder (its own repo, or inside another one)."""
    d = git_out(folder, "log", "-1", "--format=%cs", "--", ".")
    return d if re.match(r"^\d{4}-\d{2}-\d{2}$", d) else time.strftime("%Y-%m-%d")


def build_mod(mod_id):
    man = raw_manifest(mod_id)
    os.makedirs(guard_write(DIST), exist_ok=True)
    out = os.path.join(DIST, "%s-%s.zip" % (mod_id, man["version"]))
    if os.path.exists(out):
        print("  (rebuilding %s at the same version: managers tell builds apart by checksum)" % os.path.basename(out))
    man_out = dict(man)
    man_out["built"] = built_date(mod_id)
    exts = []
    for e in man.get("extensions", []) or []:
        e = dict(e)
        if not e.get("manual") and e.get("target", "").startswith("res://"):
            vm = vanilla_methods(e["target"])
            if vm:
                e["vanilla_methods"] = vm
            if not e.get("replace"):
                dp = game_depth(e["target"])
                if dp:
                    e["depth"] = dp
        exts.append(e)
    if "extensions" in man:
        man_out["extensions"] = exts
    entries = {"sfmods/%s/manifest.json" % mod_id: json.dumps(man_out, indent=2).encode("utf-8")}
    for rel in mod_files(mod_id):
        with open(os.path.join(MODS, mod_id, "res", rel), "rb") as f:
            entries[rel] = f.read()
    tmp = guard_write(out + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for arc in sorted(entries):
            zi = zipfile.ZipInfo(arc, ZIP_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            z.writestr(zi, entries[arc])
    os.replace(tmp, guard_write(out))
    sha = sha256_file(out)
    print("%-18s %-8s %8.1f KB  %s" % (mod_id, man["version"], os.path.getsize(out) / 1024, sha[:16]))
    return out, sha, man_out


def _sfpack():
    p = os.path.join(HERE, "sfpack.py")
    if not os.path.isfile(p):
        return None
    import importlib
    return importlib.import_module("sfpack")


def cmd_build(args):
    """build [ids|all]: check everything they need together, then zip each into dist/."""
    ids = mod_ids() if (not args or args == ["all"]) else args
    res = run_checks([] if (not args or args == ["all"]) else ids)
    if res["bad"]:
        print_checks(res, show_ok=False)
        die("fix the problems above first")
    for i in ids:
        if raw_manifest(i).get("type", "code") == "pack":
            sp = _sfpack()
            if sp is None:
                print("%-18s skipped: a resource pack (tools/sfpack.py builds packs; not there yet)" % i)
            else:
                sp.cmd_pack([i])
            continue
        build_mod(i)
    if "modapi" in ids:
        print("Mod API ships inside the mod manager: run `npm run sync-sdk` in sf-mod-manager to take this build.")


def cmd_pack(args):
    sp = _sfpack()
    if sp is None:
        die("tools/sfpack.py isn't there yet (resource packs: Wave 2)")
    sp.cmd_pack(args)


def cmd_pack_template(args):
    sp = _sfpack()
    if sp is None:
        die("tools/sfpack.py isn't there yet (resource packs: Wave 2)")
    sp.cmd_template(args)


# ---------------------------------------------------------------------------
# keys / index / publish (all local unless --target pi)
# ---------------------------------------------------------------------------

PUB_MODS = os.path.join(PUBLISH, "mods")
PUB_MANAGER = os.path.join(PUBLISH, "manager")


def sign(data: bytes) -> str:
    p = subprocess.run(["openssl", "dgst", "-sha256", "-sign", PRIVATE], input=data,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        die("signing failed: " + p.stderr.decode(errors="replace"))
    return base64.b64encode(p.stdout).decode("ascii")


def cmd_keygen(_args):
    if os.path.exists(PRIVATE):
        die("keys/mods_private.pem already exists; a new key would orphan every manager that trusts the old one.")
    os.makedirs(guard_write(KEYS), exist_ok=True)
    subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:3072", "-out", guard_write(PRIVATE)], check=True)
    subprocess.run(["openssl", "pkey", "-in", PRIVATE, "-pubout", "-out", guard_write(PUBLIC)], check=True)
    print("Made TEST keys: keys/mods_private.pem (keep it on this PC) and keys/mods_public.pem.")
    print("The next-edition manager takes the public one with `npm run set-keys`.")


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


def _wrap(obj):
    text = json.dumps(obj, separators=(",", ":"), sort_keys=True)
    return {"index": text, "sig": sign(text.encode("utf-8"))}


def cmd_index(_args):
    """index: sign dist/ into PUBLISH/mods/index-v2.json (v2, SPEC 9) and index.json (v1), test key."""
    if not os.path.exists(PRIVATE):
        die("no signing key; run `sfmod keygen` (makes TEST keys in sf-sdk/keys)")
    v1, v2, skipped = [], [], []
    sc = scanner()
    for mid, (ver, path) in sorted(latest_dist().items()):
        if mid == "modapi":
            continue  # Mod API ships inside the manager, never through the mod list
        with zipfile.ZipFile(path) as z:
            man = json.loads(z.read("sfmods/%s/manifest.json" % mid))
        sha, size = sha256_file(path), os.path.getsize(path)
        v1.append({"id": mid, "version": ver, "sha256": sha, "size": size, "manifest": man,
                   "changelog": changelog(mid, ver)})
        if man.get("manifest") != 2:
            skipped.append(mid)
            continue
        repo = os.path.join(MODS, mid)
        v2.append({
            "id": mid, "version": ver, "type": man.get("type", "code"), "sha256": sha, "size": size,
            "urls": ["%s/api/mods/blob/%s" % (LOCAL_SERVER, sha)],
            "source": {"repo": man.get("source", ""), "commit": git_out(repo, "rev-parse", "HEAD"), "tag": "v" + ver},
            "manifest": man, "changelog": changelog(mid, ver),
            "reviewed_by": [], "reviewed_at": "",
            "scan": {"scanner": getattr(sc, "VERSION", "") if sc else "", "allowed": []},
        })
    prev = os.path.join(PUB_MODS, "index-v2.json")
    seq = 0
    if os.path.exists(prev):
        try:
            seq = int(json.loads(load_json(prev)["index"]).get("seq", 0))
        except (ValueError, KeyError, TypeError):
            seq = 0
    idx2 = {"format": 2, "seq": seq + 1, "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "mods": v2, "revoked": [], "retired": [{"id": k, "note": v} for k, v in sorted(L.RETIRED.items())]}
    save_json(prev, _wrap(idx2))
    save_json(os.path.join(PUB_MODS, "index.json"), _wrap({"format": 1, "generated": int(time.time()), "mods": v1}))
    print("Signed (test key) %s: seq %d, %s" % (os.path.relpath(prev, WORKSPACE), seq + 1,
                                                ", ".join("%s %s" % (m["id"], m["version"]) for m in v2) or "no v2 mods"))
    if skipped:
        print("  v1 manifests, only in the v1 index.json: " + ", ".join(skipped))


def ssh(cmd):
    return subprocess.run(["ssh"] + SSH_OPTS + [PI, cmd])


def confirm(question, args):
    """Ask before publishing to the Pi. `--yes` answers it, for when a script
    runs the command and can't type. Only use --yes when Frogorian has said to."""
    if "--yes" in args:
        print(question + "yes (--yes)")
        return True
    try:
        return input(question).strip().lower() == "y"
    except EOFError:
        print("\n(no answer: nothing to read the y/N from; pass --yes if Frogorian said to publish)")
        return False


def _target(args):
    t = "local"
    for i, a in enumerate(args):
        if a == "--target" and i + 1 < len(args):
            t = args[i + 1]
        elif a.startswith("--target="):
            t = a.split("=", 1)[1]
    if t not in ("local", "pi"):
        die("--target is local (default) or pi")
    if t == "pi" and PI_PUBLISH_BLOCKED:
        die("--target pi is switched off until the public launch (PI_PUBLISH_BLOCKED in tools/sfmod.py; see LAUNCH_PLAN.md).")
    if t == "pi" and os.environ.get("SF_ALLOW_PI") != "1":
        die("--target pi also needs SF_ALLOW_PI=1. It changes what every friend's manager gets; only Frogorian does it.")
    if t == "pi" and not PI:
        die("--target pi needs SF_PI=<user>@<address> (the Pi's login).")
    return t


def cmd_publish(args):
    """publish [--target local|pi]: local (default) copies the blobs next to the
    signed index in PUBLISH/mods for the local server. No network."""
    if _target(args) == "pi":
        return _publish_pi(args)
    idx_files = [p for p in (os.path.join(PUB_MODS, "index-v2.json"), os.path.join(PUB_MODS, "index.json")) if os.path.exists(p)]
    if not idx_files:
        die("no signed index in %s; run `sfmod index` first" % PUB_MODS)
    sent = {}
    for p in idx_files:
        for m in json.loads(load_json(p)["index"])["mods"]:
            src = os.path.join(DIST, "%s-%s.zip" % (m["id"], m["version"]))
            if not os.path.exists(src) or sha256_file(src) != m["sha256"]:
                die("%s changed since `sfmod index`; run index again" % src)
            dest = os.path.join(PUB_MODS, "blobs", m["sha256"])
            if not os.path.exists(dest):
                copy_file(src, dest)
            sent[m["id"]] = m["version"]
    print("Published locally to %s: %s" % (os.path.relpath(PUB_MODS, WORKSPACE), ", ".join("%s %s" % kv for kv in sorted(sent.items()))))


def _publish_pi(args):
    idx_path = os.path.join(PUB_MODS, "index.json")
    index = json.loads(load_json(idx_path)["index"])
    print("Publishing to the Pi (the friends' live mod list!):")
    for m in index["mods"]:
        print("  %-16s %s" % (m["id"], m["version"]))
    if not confirm("Everyone with the mod manager will be offered these. Go ahead? [y/N] ", args):
        die("nothing sent")
    if ssh("mkdir -p %s/blobs" % PI_MODS_DIR).returncode != 0:
        die("couldn't reach the Pi")
    staging = os.path.join(DIST, ".blobs")
    if os.path.isdir(staging):
        rmtree(staging)
    for m in index["mods"]:
        src = os.path.join(DIST, "%s-%s.zip" % (m["id"], m["version"]))
        if sha256_file(src) != m["sha256"]:
            die("%s changed since `sfmod index`; run index again" % src)
        copy_file(src, os.path.join(staging, m["sha256"]))
    p = subprocess.run(["rsync", "-a", "--ignore-existing", "-e", "ssh " + " ".join(SSH_OPTS),
                        staging + "/", "%s:%s/blobs/" % (PI, PI_MODS_DIR)])
    rmtree(staging)
    if p.returncode != 0:
        die("sending the zips failed; the Pi still offers the previous index")
    p = subprocess.run(["scp", "-q"] + SSH_OPTS + [idx_path, "%s:%s/index.json.new" % (PI, PI_MODS_DIR)])
    if p.returncode != 0 or ssh("mv %s/index.json.new %s/index.json" % (PI_MODS_DIR, PI_MODS_DIR)).returncode != 0:
        die("sending the index failed; the Pi still offers the previous one")
    print("Published.")


# ---------------------------------------------------------------------------
# publish-manager: the mod manager's own update (Tauri updater format)
# ---------------------------------------------------------------------------
# The manager checks <server>/api/manager/latest (server.py serves
# manager/latest.json) and installs the installer it names, but only if that
# installer carries a signature from the updater key (made by
# `npm run tauri signer generate`, built in by scripts/release.ps1).
# The next-edition manager has no updater; the local copy is for the server tests.

def manager_release():
    """(version, installer path, signature text, notes, build time) of the built manager."""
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


def _manager_latest(ver, notes, sig, build_time, server, sha):
    return {
        "version": ver,
        "notes": notes,
        # pub_date is this build's build time, which the manager compares with its own
        "pub_date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(build_time)),
        "build": build_time,
        "platforms": {"windows-x86_64": {"signature": sig, "url": "%s/api/manager/blob/%s" % (server, sha)}},
    }


def cmd_publish_manager(args):
    """publish-manager [--target local|pi]: local (default) writes PUBLISH/manager/."""
    target = _target(args)
    ver, exe, sig, notes, build_time = manager_release()
    sha = sha256_file(exe)
    if target == "local":
        copy_file(exe, os.path.join(PUB_MANAGER, "blobs", sha))
        save_json(os.path.join(PUB_MANAGER, "latest.json"), _manager_latest(ver, notes, sig, build_time, LOCAL_SERVER, sha))
        print("Published the manager %s locally to %s" % (ver, os.path.relpath(PUB_MANAGER, WORKSPACE)))
        return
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
    # updater compares the same way: src-tauri/src/lib.rs).
    if live and ver_tuple(ver) < ver_tuple(live):
        die("the Pi already offers %s, newer than this %s" % (live, ver))
    if live and ver_tuple(ver) == ver_tuple(live) and build_time <= live_build:
        die("the Pi already has this build of %s (or a newer one); build again with .\\scripts\\release.ps1" % ver)
    latest = _manager_latest(ver, notes, sig, build_time, PUBLIC_SERVER, sha)
    print("Publishing Sir Fallen Mod Manager %s to the Pi (now there: %s)" % (ver, live or "none"))
    if not confirm("Every installed manager will update itself to this. Go ahead? [y/N] ", args):
        die("nothing sent")
    if ssh("mkdir -p %s/blobs" % PI_MANAGER_DIR).returncode != 0:
        die("couldn't reach the Pi")
    p = subprocess.run(["rsync", "-a", "--ignore-existing", "-e", "ssh " + " ".join(SSH_OPTS),
                        exe, "%s:%s/blobs/%s" % (PI, PI_MANAGER_DIR, sha)])
    if p.returncode != 0:
        die("sending the installer failed; the Pi still offers the previous version")
    out = os.path.join(DIST, "manager_latest.json")
    save_json(out, latest)
    p = subprocess.run(["scp", "-q"] + SSH_OPTS + [out, "%s:%s/latest.json.new" % (PI, PI_MANAGER_DIR)])
    if p.returncode != 0 or ssh("mv %s/latest.json.new %s/latest.json" % (PI_MANAGER_DIR, PI_MANAGER_DIR)).returncode != 0:
        die("sending latest.json failed; the Pi still offers the previous version")
    print("Published. Managers pick it up the next time they start.")


def cmd_status(_args):
    for mid in mod_ids():
        man = raw_manifest(mid)
        built = latest_dist().get(mid)
        print("%-18s v%d source %-8s built %s" % (mid, L.manifest_version(man), man["version"], built[0] if built else "-"))
    p = os.path.join(PUB_MODS, "index-v2.json")
    if os.path.exists(p):
        idx = json.loads(load_json(p)["index"])
        print("index-v2.json seq %s: %s" % (idx.get("seq"), ", ".join("%s %s" % (m["id"], m["version"]) for m in idx["mods"]) or "-"))


# ---------------------------------------------------------------------------
# vendor-scanner (SPEC 11.1; Wave 3 runs it)
# ---------------------------------------------------------------------------

def scanner_source(name):
    """Bytes of sf-mod-manager/index/scanner/<name> as committed (HEAD), or the file
    itself when the index isn't a git repo. Committed, so another person's
    unfinished edits in the index never get vendored."""
    rel = "scanner/" + name
    if git_out(INDEX_REPO, "rev-parse", "--is-inside-work-tree") == "true":
        p = subprocess.run(["git", "-C", INDEX_REPO, "show", "HEAD:./" + rel], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if p.returncode == 0:
            return p.stdout
        return None
    path = os.path.join(INDEX_REPO, rel)
    if os.path.isfile(path):
        with open(path, "rb") as f:
            return f.read()
    return None


def vendored_hashes():
    """{file: sha256} recorded in tools/sfscan/VENDORED.txt."""
    out = {}
    p = os.path.join(VENDORED_SCANNER, "VENDORED.txt")
    if os.path.isfile(p):
        for ln in read(p).splitlines():
            m = re.match(r"^(\S+) sha256 ([0-9a-f]{64})$", ln)
            if m:
                out[m.group(1)] = m.group(2)
    return out


def cmd_vendor_scanner(args):
    """vendor-scanner [--check]: copy sf-mod-manager/index/scanner (sfscan.py, rules.json,
    as committed) into tools/sfscan with VENDORED.txt (source commit, sha256s).
    --check: only say whether the vendored copy matches the source."""
    src = {}
    for f in SCANNER_FILES:
        data = scanner_source(f)
        if data is None:
            die("no committed scanner/%s in %s (set SF_INDEX_REPO)" % (f, INDEX_REPO))
        src[f] = data
    commit = git_out(INDEX_REPO, "rev-parse", "HEAD") or "?"
    hashes = {f: hashlib.sha256(d).hexdigest() for f, d in src.items()}
    same = vendored_hashes() == hashes and all(
        os.path.isfile(os.path.join(VENDORED_SCANNER, f)) and sha256_file(os.path.join(VENDORED_SCANNER, f)) == h
        for f, h in hashes.items())
    if "--check" in args:
        if not same:
            die("tools/sfscan differs from sf-mod-manager/index/scanner at %s: run `sfmod vendor-scanner`" % commit[:12])
        print("tools/sfscan matches sf-mod-manager/index/scanner (%s)." % commit[:12])
        return
    dirty = git_out(INDEX_REPO, "status", "--porcelain", "--", "scanner")
    for f, data in src.items():
        dest = guard_write(os.path.join(VENDORED_SCANNER, f))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as fh:
            fh.write(data)
    lines = ["Vendored by `sfmod vendor-scanner`. Don't edit here: change sf-mod-manager/index/scanner,",
             "commit it there, then run `sfmod vendor-scanner` again.",
             "source: sf-mod-manager/index/scanner", "commit: %s" % commit]
    lines += ["%s sha256 %s" % (f, hashes[f]) for f in SCANNER_FILES]
    write(os.path.join(VENDORED_SCANNER, "VENDORED.txt"), "\n".join(lines) + "\n")
    print("Vendored the scanner into tools/sfscan/ from commit %s" % commit[:12])
    if dirty:
        print("  (sf-mod-manager/index/scanner has uncommitted changes; those were NOT vendored)")


# ---------------------------------------------------------------------------
# game-api: what check/build/pack need to know about the game, for people
# without the decompile
# ---------------------------------------------------------------------------

def cmd_game_api(args):
    """game-api [--check]: write game_api/game_api.json from the decompile.
    Paths, parents, class names, autoloads, signatures, signals, variable names,
    and the pictures/sounds/fonts a pack may replace (checksum, size). No code.
    --check: only say whether the committed file matches the decompile."""
    if not HAVE_DECOMP:
        die("game-api reads the decompile, and there is none at %s (SF_VANILLA)" % VANILLA)
    text = G.dumps(G.generate(VANILLA))
    old = read(GAME_API) if os.path.isfile(GAME_API) else None
    if "--check" in args:
        if old != text:
            die("%s is out of date: run `sfmod game-api`" % os.path.relpath(GAME_API, SDK))
        print("game_api.json matches the decompile.")
        return
    if old == text:
        print("game_api.json is already up to date.")
        return
    write(GAME_API, text)
    g = G.from_json(GAME_API)
    print("Wrote %s: %d scripts, %d files, %d pictures/sounds/fonts (%.0f KB) from %s" % (
        os.path.relpath(GAME_API, SDK), len(g.scripts), len(g.files), len(g.assets),
        len(text.encode("utf-8")) / 1024, os.path.basename(os.path.normpath(VANILLA))))


# ---------------------------------------------------------------------------
# devprep / devreport: the loader's input files without the manager
# ---------------------------------------------------------------------------
# Mirrors sf-mod-manager/src/core/overridecfg.ts (autoloadPlan / overrideCfg);
# keep the two in step. devprep never starts the game.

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


def user_dir():
    if EDITION not in USER_DIRS:
        die("SF_EDITION is next or live")
    if AGENT:
        if EDITION != "next":
            die("An agent only runs the next edition, with its own save (%s)." % AGENT_USER_DIR)
        return AGENT_USER_DIR
    return USER_DIRS[EDITION]


def override_cfg(profile, order):
    """(override.cfg text, planned autoload names) for code mods in load order."""
    try:
        plan = L.autoload_plan(order, VANILLA_AUTOLOADS)
    except L.PlanError as e:
        die(str(e))
    text = L.override_cfg_text("; Written by sfmod devprep for %s. Rewritten each time." % profile,
                               plan, VANILLA_AUTOLOADS, user_dir())
    return text, [n for n, _ in plan]


def cmd_devprep(args):
    """devprep [mod ...]: dist/devplay/ = override.cfg, sf_launch.json (v2), sfboot/*.gd, mods/ (built zips)."""
    all_ids = mod_ids()
    chosen, missing = _closure(args, all_ids)
    if missing:
        die("no mod " + ", ".join(missing))
    mans = {i: L.normalize(raw_manifest(i)) for i in chosen}
    code = [mans[i] for i in chosen if mans[i]["type"] == "code"]
    packs = [mans[i] for i in args if i in mans and mans[i]["type"] == "pack"]
    try:
        order = L.load_order(code)
    except L.OrderError as e:
        die(str(e))
    on = {m["id"] for m in order}
    for m in order:
        for c in m["conflicts"]:
            if c in on:
                die("%s conflicts with %s" % (m["id"], c))
    built = latest_dist()
    mods_dir = os.path.join(DEVPLAY, "mods")
    os.makedirs(guard_write(mods_dir), exist_ok=True)
    for f in os.listdir(mods_dir):
        remove(os.path.join(mods_dir, f))
    entries = []
    for m in order + packs:
        b = built.get(m["id"])
        if not b or b[0] != m["version"]:
            die("%s %s isn't built; run `sfmod build %s`" % (m["id"], m["version"], m["id"]))
        name = os.path.basename(b[1])
        copy_file(b[1], os.path.join(mods_dir, name))
        entries.append({"id": m["id"], "version": m["version"], "type": m["type"],
                        "source": "builtin" if m["id"] == "modapi" else "dev",
                        "zip": "mods/" + name, "sha256": sha256_file(b[1])})
    boot_dir = os.path.join(SDK, "loader", "sfboot")
    for f in sorted(os.listdir(boot_dir)):
        if f.endswith(".gd"):
            copy_file(os.path.join(boot_dir, f), os.path.join(DEVPLAY, "sfboot", f))
    profile = "devplay: " + ", ".join(e["id"] for e in entries)
    cfg, planned = override_cfg(profile, order)
    write(os.path.join(DEVPLAY, "override.cfg"), cfg)
    save_json(os.path.join(DEVPLAY, "sf_launch.json"), {
        "format": 2, "profile": profile, "edition": EDITION, "user_dir": user_dir(), "game_build": "",
        # The game's own save: the player's real one (SirFallen), with
        # achievements and stats; an agent's test launch keeps it in user://
        # (SirFallenModdedAgent) and never reaches achievements.
        "game_save": "" if AGENT else "SirFallen", "steam_progress": not AGENT,
        "server": LOCAL_SERVER if EDITION == "next" else PUBLIC_SERVER,
        "mods": entries, "configs": {}, "report": "", "planned_autoloads": planned})
    p = os.path.join(DEVPLAY, "sf_report.json")
    if os.path.exists(p):
        remove(p)
    print("dist/devplay ready (%s edition, mods' folder %s, game save %s): %s" % (
        EDITION, user_dir(), "kept there (agent test)" if AGENT else "the real one (SirFallen)", ", ".join("%s %s" % (e["id"], e["version"]) for e in entries)))


def cmd_devreport(_args):
    p = os.path.join(DEVPLAY, "sf_report.json")
    if not os.path.exists(p):
        die("no dist/devplay/sf_report.json: the game ignored override.cfg, or never started")
    r = load_json(p)
    launch = load_json(os.path.join(DEVPLAY, "sf_launch.json"), {})
    ok = lambda b: "PASS" if b else "FAIL"  # noqa: E731
    want_dir = str(launch.get("user_dir") or user_dir())
    print("%-44s %s" % ("Loader finished", ok(r.get("boot") == "ok" and not r.get("fail"))))
    if r.get("fail"):
        print("    " + r["fail"].replace("\n", "\n    "))
    print("%-44s %s" % ("Loader ran first", ok(r.get("boot_first"))))
    print("%-44s %s  %s" % ("Mods' folder, user:// (%s)" % want_dir, ok(str(r.get("user_dir", "")).replace("\\", "/").endswith("/" + want_dir)), r.get("user_dir")))
    print("%-44s %s  %s" % ("Mods mounted", ok(len(r.get("mods", [])) == len(launch.get("mods", []))),
                            ", ".join("%s %s" % (m["id"], m["version"]) for m in r.get("mods", []))))
    print("%-44s %s  %d methods" % ("Steam gate installed", ok(r.get("gate_took_over_path")), len(r.get("gated", []))))
    print("%-44s %s  %s" % ("Game save", ok(r.get("game_save", "") == launch.get("game_save", "")),
                            r.get("game_save") or "in the mods' folder (test save)"))
    print("%-44s %s" % ("Achievements and stats reach Steam", "yes" if r.get("steam_progress") else "no (logged only)"))
    print("%-44s %s  %d" % ("Extensions installed", ok(not r.get("extension_failures")), len(r.get("extensions", []))))
    for f in r.get("extension_failures", []):
        print("    - %s %s: %s" % (f["mod"], f["script"], f["why"]))
    for t, links in sorted((r.get("chains") or {}).items()):
        if len(links) > 1:
            print("    chain %s: %s" % (t, " -> ".join(x["mod"] for x in links)))
    for f in (r.get("overlaps") or {}).get("findings", []):
        print("    [%s] %s" % (f["severity"], f["text"]))
    pk = r.get("packs") or {}
    want_packs = [m["id"] for m in launch.get("mods", []) if m.get("type") == "pack"]
    if pk or want_packs:
        applied, inplace, skipped = pk.get("applied") or [], pk.get("in_place") or [], pk.get("skipped") or []
        print("%-44s %s  %d applied, %d changed in place, %d skipped%s" % (
            "Resource packs (%s)" % (", ".join(want_packs) or "none on"),
            ok(bool(pk.get("ok", not want_packs)) and not pk.get("error")),
            len(applied), len(inplace), len(skipped), "  (node swap fallback ON)" if pk.get("node_swap") else ""))
        if pk.get("error"):
            print("    " + str(pk["error"]).replace("\n", "\n    "))
        for x in applied[:20]:
            print("    %s  <- %s" % (x.get("path"), x.get("pack")))
        if len(applied) > 20:
            print("    ... and %d more" % (len(applied) - 20))
        for x in inplace:
            print("    in place: %s  <- %s" % (x.get("path"), x.get("pack")))
        for x in skipped:
            print("    skipped: %s (%s): %s" % (x.get("path"), x.get("pack"), x.get("why")))
        for w in pk.get("warnings") or []:
            print("    ~ " + str(w))
    a = r.get("after_startup") or {}
    print("%-44s %s" % ("Mod API reported after startup", ok(bool(a))))
    if a:
        print("%-44s %s" % ("GlobalSteam runs through the gate", ok(a.get("global_steam_uses_gate"))))
        print("%-44s %s  id %s" % ("Steam connected", ok(a.get("steam_running")), a.get("steam_id")))
        for mid, hooks in sorted((a.get("registrations") or {}).items()):
            print("    %s registered: %s" % (mid, ", ".join(hooks)))
        for w in a.get("warnings") or []:
            print("    ~ " + w)
    planned = set(launch.get("planned_autoloads", []))
    extra = [x["name"] for x in r.get("autoloads", []) if x["name"] not in planned]
    if extra:
        print("%-44s FAIL  %s (add them to VANILLA_AUTOLOADS here and in the manager)" % ("Autoloads the game has that we didn't list", ", ".join(extra)))
    drift = r.get("drift", {})
    print("%-44s %d script(s)" % ("Drift (live game vs the code Mod API was built on)", len(drift)))
    for t, d in sorted(drift.items()):
        bad = (" OVERRIDDEN BUT GONE: " + ", ".join(d["overrides_of_gone"])) if d["overrides_of_gone"] else ""
        print("    %s  new: %s  gone: %s%s" % (t, ", ".join(d["new_in_game"]) or "-", ", ".join(d["gone_from_game"]) or "-", bad))
    print("%-44s %d" % ("Steam writes blocked", r.get("blocked_total", 0)))
    for c in r.get("blocked_calls", [])[-15:]:
        print("    " + c)


COMMANDS = {
    "convert": cmd_convert, "sync": cmd_sync, "check": cmd_check, "build": cmd_build, "order": cmd_order,
    "keygen": cmd_keygen, "index": cmd_index, "publish": cmd_publish, "publish-manager": cmd_publish_manager,
    "status": cmd_status, "devprep": cmd_devprep, "devreport": cmd_devreport,
    "vendor-scanner": cmd_vendor_scanner, "pack": cmd_pack, "pack-template": cmd_pack_template,
    "game-api": cmd_game_api,
}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(2)
    COMMANDS[sys.argv[1]](sys.argv[2:])
