"""Pure logic shared by sfmod.py and its tests (no file writes, no network).

    normalize(man)                 a manifest read the v2 way (v1 back-compat, SPEC 1.3)
    validate(man, ...)             manifest v2 rules (SPEC 1.1, 1.2) -> (errors, warnings)
    load_order(mods)               relative load order (SPEC 6.1); raises OrderError
    autoload_plan(order, vanilla)  override.cfg autoload plan (SPEC 6.4); raises PlanError
    override_cfg_text(...)         the override.cfg file text
    func_info(source)              functions a link defines and whether each calls super
    overlap_report(links, ...)     the overlap object (SPEC 5.1, 5.2)

The manager (TypeScript, sf-mod-manager/src/core) implements the same
load order, autoload plan and overlap format; the test vectors in
sf-sdk/tests/ are the ones SPEC 6.2 gives both.
"""
from __future__ import annotations

import re

ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,40}$")
VER_RE = re.compile(r"^\d+\.\d+\.\d+$")
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
RANGE_PART_RE = re.compile(r"^(\*|(\^|~|>=|<=|>|<|=)?\d+\.\d+\.\d+)$")

STEAM_SCRIPT = "res://singletons/steam.gd"
RETIRED = {"bhop_fix": "Now part of Sir Fallen Mod API."}
CORE_NAME = "Sir Fallen Mod API"

KNOWN_HOOKS = {
    "input_provider", "player_tick", "mode", "respawn_handler", "board_provider",
    "local_boards", "settings_rows", "pause_button", "exclusive",
    # signals (SPEC 3.2)
    "scene_changed", "save_ready", "level_loaded", "player_respawned",
    "before_player_tick", "after_player_tick", "pause_menu_opened",
    "hud_visibility_changed", "exclusive_changed", "stop_modes_requested",
}
KNOWN_CLAIMS = {"player_tick", "dev_console_key"}
KNOWN_FLAGS = {"hud_toggle"}
# v1 flags that turn into v2 fields (SPEC 1.3)
TAS_KEYS_ACTIONS = ["ghost_online", "controller_ghost_online", "countdown", "controller_countdown"]

TOP_FIELDS = {
    "manifest", "id", "name", "version", "type", "description", "authors", "licence", "license",
    "source", "sf_api", "game_builds", "requires", "conflicts", "load_after", "load_before",
    "order", "autoloads", "extensions", "hooks", "claims", "reserved_actions",
    "marks_runs_assisted", "flags", "help", "config", "hidden", "required", "protected",
    "pack", "built",
}
EXT_FIELDS = {"target", "script", "autoload", "overrides", "replaces", "vanilla_methods", "depth", "replace", "manual"}
PACK_FORBIDDEN = ["autoloads", "extensions", "hooks", "claims", "reserved_actions", "flags", "config",
                  "marks_runs_assisted", "load_after", "load_before", "protected"]
CORE_ONLY = ["hidden", "required", "protected"]
# Functions Godot calls on every level itself: a link never calls super in them.
NEVER_SUPER = {"_init", "_static_init", "_notification"}


class OrderError(Exception):
    pass


class PlanError(Exception):
    pass


# ---------------------------------------------------------------------------
# manifests
# ---------------------------------------------------------------------------

def manifest_version(man) -> int:
    return 2 if man.get("manifest") == 2 else 1


def normalize(man: dict) -> dict:
    """The manifest as every reader sees it (SPEC 1.3). Adds `_v` (1 or 2) and
    `_ignored_flags`; v1 flags become reserved_actions / claims."""
    v = dict(man)
    ver = manifest_version(man)
    v["_v"] = ver
    # Mod API's id before the rename ("core"): older mods still name it.
    if isinstance(v.get("requires"), dict) and "core" in v["requires"]:
        req = dict(v["requires"])
        req.setdefault("modapi", req.pop("core"))
        v["requires"] = req
    for k in ("load_after", "load_before"):
        if isinstance(v.get(k), list):
            v[k] = ["modapi" if x == "core" else x for x in v[k]]
    v.setdefault("type", "code")
    if "licence" not in v and "license" in v:
        v["licence"] = v["license"]
    if ver == 1:
        v.setdefault("sf_api", 1)
    for k in ("requires",):
        if not isinstance(v.get(k), dict):
            v[k] = {}
    for k in ("conflicts", "load_after", "load_before", "autoloads", "extensions", "hooks",
              "claims", "reserved_actions", "game_builds", "protected"):
        if not isinstance(v.get(k), list):
            v[k] = []
    v["claims"] = list(v["claims"])
    v["reserved_actions"] = list(v["reserved_actions"])
    flags = man.get("flags") if isinstance(man.get("flags"), dict) else {}
    kept, ignored = {}, []
    for name, on in flags.items():
        if name in KNOWN_FLAGS:
            kept[name] = bool(on)
        elif ver == 1 and name == "tas_keys":
            if on:
                for a in TAS_KEYS_ACTIONS:
                    if a not in v["reserved_actions"]:
                        v["reserved_actions"].append(a)
        elif ver == 1 and name == "practice_keys":
            if on and "dev_console_key" not in v["claims"]:
                v["claims"].append("dev_console_key")
        else:
            ignored.append(name)
    v["flags"] = kept
    v["_ignored_flags"] = ignored
    return v


def display_name(man) -> str:
    if man.get("id") == "modapi":
        return CORE_NAME
    return str(man.get("name") or man.get("id") or "?")


def _semver_range_ok(r) -> bool:
    if not isinstance(r, str) or not r.strip():
        return False
    return all(RANGE_PART_RE.match(p) for p in r.split())


def validate(man: dict, folder_id: str = None, core_api: int = 2) -> tuple:
    """SPEC 1.1/1.2 rules on one raw manifest. Returns (errors, warnings).
    File-level checks (paths exist, extends lines) are sfmod.py's."""
    errs, warns = [], []
    ver = manifest_version(man)
    mid = man.get("id")
    is_core = mid == "modapi"
    if folder_id is not None and mid != folder_id:
        errs.append("manifest id %r is not the folder name %r" % (mid, folder_id))
    if not isinstance(mid, str) or not ID_RE.match(mid):
        errs.append("id must match ^[a-z][a-z0-9_]{1,40}$")
    if mid in RETIRED:
        errs.append("the id %s is retired (%s)" % (mid, RETIRED[mid]))
    name = man.get("name")
    if not isinstance(name, str) or not (1 <= len(name) <= 40):
        errs.append("name must be 1-40 characters")
    if not isinstance(man.get("version"), str) or not VER_RE.match(man["version"]):
        errs.append("version must be MAJOR.MINOR.PATCH")
    desc = man.get("description")
    if ver == 2 and (not isinstance(desc, str) or not (1 <= len(desc) <= 300) or "\n\n" in desc):
        errs.append("description must be one paragraph of 1-300 characters")
    elif ver == 1 and not desc:
        errs.append("manifest needs description")
    typ = man.get("type", "code")
    if typ not in ("code", "pack"):
        errs.append("type must be \"code\" or \"pack\"")

    if ver == 1:
        if man.get("extensions") and not is_core:
            errs.append("only Mod API may extend game scripts in a v1 manifest (use manifest 2)")
        warns.append("v1 manifest (no \"manifest\": 2); the index only lists v2")
        return errs, warns

    # --- v2
    authors = man.get("authors")
    if not isinstance(authors, list) or not authors or not all(isinstance(a, str) and a.strip() for a in authors):
        errs.append("authors must list at least one name")
    if "licence" not in man and "license" not in man:
        warns.append("no licence (required for the index)")
    src = man.get("source")
    if src is None:
        warns.append("no source repo URL (required for the index)")
    elif not isinstance(src, str) or not src.startswith("https://"):
        errs.append("source must be an https:// URL")
    api = man.get("sf_api")
    if not isinstance(api, int) or isinstance(api, bool):
        errs.append("sf_api must be an integer (2 for this Mod API)")
    elif not is_core and api > core_api:
        errs.append("sf_api %d is newer than Mod API provides (%d)" % (api, core_api))
    gb = man.get("game_builds", [])
    if not isinstance(gb, list) or not all(isinstance(x, str) for x in gb):
        errs.append("game_builds must be a list of strings")
    req = man.get("requires", {})
    if not isinstance(req, dict):
        errs.append("requires must be {id: range}")
    else:
        for k, r in req.items():
            if not ID_RE.match(str(k)):
                errs.append("requires: bad id %r" % k)
            if not _semver_range_ok(r):
                errs.append("requires %s: bad version range %r" % (k, r))
        if typ == "code" and not is_core and "modapi" not in req:
            warns.append("code mods should require \"core\": \">=1.0.0\"")
    for k in ("conflicts", "load_after", "load_before"):
        lst = man.get(k, [])
        if not isinstance(lst, list) or not all(isinstance(x, str) and ID_RE.match(x) for x in lst):
            errs.append("%s must be a list of mod ids" % k)
    if "modapi" in (man.get("load_before") or []):
        errs.append("%s can't load before %s." % (display_name(man), CORE_NAME))
    if "order" in man:
        warns.append("\"order\" is a v1 field (only a tiebreak); use load_after / load_before")
        if not isinstance(man["order"], (int, float)) or isinstance(man["order"], bool):
            errs.append("order must be a number")
    for k in man:
        if k.startswith("_"):
            continue
        if k not in TOP_FIELDS:
            warns.append("unknown field %r (ignored)" % k)
    if "built" in man:
        warns.append("\"built\" is written by sfmod build, not by hand")
    if not is_core:
        for k in CORE_ONLY:
            if k in man:
                errs.append("%s is for Mod API only" % k)
    if typ == "pack":
        for k in PACK_FORBIDDEN:
            if k in man and man[k] not in ([], {}, None, False):
                errs.append("a resource pack can't have %s" % k)
        for k in (man.get("requires") or {}):
            if k != "modapi":
                errs.append("a resource pack can only require core")
        p = man.get("pack")
        if p is not None and not isinstance(p, dict):
            errs.append("pack must be an object")
    elif "pack" in man:
        errs.append("pack is for resource packs only")

    for a in man.get("autoloads", []) or []:
        if not isinstance(a, dict) or not isinstance(a.get("name"), str) or not isinstance(a.get("path"), str):
            errs.append("autoloads entries need name and path")
            continue
        if not NAME_RE.match(a["name"]):
            errs.append("autoload name %r isn't an identifier" % a["name"])
        if a["name"] in ("SFBoot", "ModAPI") and not (is_core and a["name"] == "ModAPI"):
            errs.append("autoload name %s belongs to the loader" % a["name"])
        if a.get("early") and not is_core:
            errs.append("autoload %s: early is for Mod API only" % a["name"])
        if a.get("stub"):
            if is_core:
                warns.append("autoload %s is a v1 stub (Wave 2 removes it)" % a["name"])
            else:
                errs.append("autoload %s: stub is v1 only" % a["name"])
    for e in man.get("extensions", []) or []:
        if not isinstance(e, dict) or not isinstance(e.get("target"), str):
            errs.append("extensions entries need a target")
            continue
        for k in e:
            if k not in EXT_FIELDS:
                warns.append("extension %s: unknown field %r" % (e["target"], k))
        if (e.get("replace") or e.get("manual")) and not is_core:
            errs.append("extension %s: replace/manual are Mod API only" % e["target"])
        if not e.get("replace"):
            if not isinstance(e.get("script"), str):
                errs.append("extension %s needs script" % e["target"])
            if not isinstance(e.get("overrides"), list):
                errs.append("extension %s needs overrides (may be [])" % e["target"])
        if e.get("target") == STEAM_SCRIPT and not is_core:
            errs.append("only Mod API may extend steam.gd")
        if not is_core and isinstance(e.get("script"), str):
            want = "res://sfmods/%s/ext/%s" % (mid, e["target"][len("res://"):])
            if e["script"] != want:
                warns.append("extension script should be %s" % want)
    hooks = man.get("hooks", [])
    if not isinstance(hooks, list):
        errs.append("hooks must be a list")
    else:
        for h in hooks:
            if h not in KNOWN_HOOKS:
                warns.append("unknown hook name %r" % h)
    claims = man.get("claims", [])
    if not isinstance(claims, list):
        errs.append("claims must be a list")
    else:
        for c in claims:
            if c not in KNOWN_CLAIMS:
                errs.append("unknown claim %r (known: %s)" % (c, ", ".join(sorted(KNOWN_CLAIMS))))
    ra = man.get("reserved_actions", [])
    if not isinstance(ra, list) or not all(isinstance(x, str) for x in ra):
        errs.append("reserved_actions must be a list of action names")
    if "marks_runs_assisted" in man and not isinstance(man["marks_runs_assisted"], bool):
        errs.append("marks_runs_assisted must be true or false")
    flags = man.get("flags", {})
    if not isinstance(flags, dict):
        errs.append("flags must be an object")
    else:
        for f in flags:
            if f not in KNOWN_FLAGS:
                warns.append("flag %r is ignored (the only flag is hud_toggle)" % f)
    for k in ("help", "config"):
        if k in man and not isinstance(man[k], dict):
            errs.append("%s must be an object" % k)
    for p in man.get("protected", []) or []:
        if not isinstance(p, str) or ":" not in p or not p.startswith("res://"):
            errs.append("protected entries are \"<target>:<method>\" (%r)" % p)
    return errs, warns


# ---------------------------------------------------------------------------
# load order (SPEC 6.1)
# ---------------------------------------------------------------------------

def _num(x, default):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return float(default)
    return float(x)


def load_order(mods: list) -> list:
    """mods: the chosen code mods (dicts with id, name, requires, load_after,
    load_before, order). Returns the mods in load order. Raises OrderError."""
    by_id = {}
    for m in mods:
        by_id[m["id"]] = m
    ids = list(by_id)
    edges = set()
    for m in mods:
        mid = m["id"]
        if mid != "modapi" and "modapi" in by_id:
            edges.add(("modapi", mid))
        for d in (m.get("requires") or {}):
            if d in by_id and d != mid:
                edges.add((d, mid))
        for x in (m.get("load_after") or []):
            if x in by_id and x != mid:
                edges.add((x, mid))
        for x in (m.get("load_before") or []):
            if x == "modapi":
                raise OrderError("%s can't load before %s." % (display_name(m), CORE_NAME))
            if x in by_id and x != mid:
                edges.add((mid, x))
    preds = {i: set() for i in ids}
    for a, b in edges:
        preds[b].add(a)

    def key(i):
        return (0 if i == "modapi" else 1, _num(by_id[i].get("order"), 1e9), i)

    placed, out = set(), []
    while True:
        ready = [i for i in ids if i not in placed and preds[i] <= placed]
        if not ready:
            break
        nxt = min(ready, key=key)
        placed.add(nxt)
        out.append(by_id[nxt])
    remaining = [i for i in ids if i not in placed]
    if remaining:
        rem = set(remaining)
        cur = min(remaining)
        walk, seen = [], {}
        while cur not in seen:
            seen[cur] = len(walk)
            walk.append(cur)
            cur = min(p for p in preds[cur] if p in rem)
        cycle = walk[seen[cur]:]
        cycle.reverse()                       # predecessors walked -> "loads before" direction
        start = cycle.index(min(cycle))
        cycle = cycle[start:] + cycle[:start]
        raise OrderError("Mods must load in a circle: %s. Remove one of their load_after / load_before / requires."
                         % " -> ".join(cycle + [cycle[0]]))
    return out


# ---------------------------------------------------------------------------
# override.cfg (SPEC 6.4)
# ---------------------------------------------------------------------------

BOOT_PATH = "res://sfboot/boot.gd"


def autoload_plan(order: list, vanilla: list) -> list:
    """order: manifests in load order. vanilla: [(name, path)] game autoloads.
    Returns [(name, path)]. Raises PlanError."""
    vanilla_names = {n for n, _ in vanilla}
    early, late, top = [], {}, {}
    owner = {}   # late name -> mod id of the non-stub entry
    for m in order:
        mid = m["id"]
        for e in m.get("extensions") or []:
            if e.get("autoload"):
                top[e["autoload"]] = e["script"]
        for a in m.get("autoloads") or []:
            name = a["name"]
            if name in vanilla_names or name == "SFBoot":
                raise PlanError("%s declares autoload %s, which is the game's or the loader's" % (mid, name))
            if a.get("early"):
                if mid != "modapi":
                    raise PlanError("%s declares an early autoload (%s); only Mod API may" % (mid, name))
                early.append((name, a["path"]))
                continue
            if name == "ModAPI":
                raise PlanError("%s declares autoload ModAPI, which is Mod API's" % mid)
            prev = late.get(name)
            if not a.get("stub"):
                if name in owner and owner[name] != mid:
                    raise PlanError("%s and %s both add the autoload %s" % (owner[name], mid, name))
                owner[name] = mid
            # v1 stub rule: a real one replaces the stub, and is added at the end.
            if prev and not a.get("stub"):
                del late[name]
            if not prev or not a.get("stub"):
                late[name] = (name, a["path"])
    plan = [("SFBoot", BOOT_PATH)] + early
    plan += [(n, top.get(n, p)) for n, p in vanilla]
    plan += list(late.values())
    return plan


def override_cfg_text(header: str, plan: list, vanilla: list, user_dir: str) -> str:
    def q(s):
        return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'
    lines = [header, "", "[application]", "", "config/use_custom_user_dir=true",
             "config/custom_user_dir_name=%s" % q(user_dir), "",
             "[debug]", "", "file_logging/enable_file_logging=true", "file_logging/enable_file_logging.pc=true", "",
             "[autoload]", "", "; the game's autoloads, erased so they can be added again after SFBoot"]
    lines += ["%s=null" % n for n, _ in vanilla] + [""]
    lines += ["%s=%s" % (n, q("*" + p)) for n, p in plan] + [""]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# link scripts
# ---------------------------------------------------------------------------

FUNC_RE = re.compile(r"^(static\s+)?func\s+(\w+)", re.M)


def _strip_comments_and_strings(line: str) -> str:
    out, i, q = [], 0, None
    while i < len(line):
        c = line[i]
        if q:
            if c == "\\":
                i += 2
                continue
            if c == q:
                q = None
            i += 1
            continue
        if c in "\"'":
            q = c
            out.append(" ")
            i += 1
            continue
        if c == "#":
            break
        out.append(c)
        i += 1
    return "".join(out)


def func_info(source: str) -> dict:
    """{name: {"static": bool, "super": bool}} for each top-level func in a link
    (split with gdsplit, which knows GDRE's column-0 closing brackets)."""
    from gdsplit import split
    out = {}
    for m in split(source):
        if m.kind != "func":
            continue
        body = "\n".join(_strip_comments_and_strings(x) for x in m.lines)
        name = m.name
        calls = bool(re.search(r"\bsuper\s*\(", body) or re.search(r"\bsuper\s*\.\s*%s\s*\(" % re.escape(name), body))
        out[name] = {"static": bool(m.static), "super": calls}
    return out


def added_members(source: str) -> list:
    """(kind, name) of every top-level member a link declares (for the name-prefix rule)."""
    from gdsplit import split
    return [(m.kind, m.name) for m in split(source) if m.kind in ("func", "var", "const", "signal", "enum", "class")]


def first_code_line(source: str) -> str:
    for ln in source.split("\n"):
        s = ln.strip()
        if s and not s.startswith("#"):
            return s
    return ""


# ---------------------------------------------------------------------------
# the overlap report (SPEC 5)
# ---------------------------------------------------------------------------

SEV_RANK = {"error": 0, "warn": 1, "info": 2}


def _stem(target: str) -> str:
    base = target.rsplit("/", 1)[-1]
    return base[:-3] if base.endswith(".gd") else base


def _names(mods_by_id, ids):
    names = [display_name(mods_by_id.get(i, {"id": i})) for i in ids]
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def overlap_report(order: list, link_source, game_methods, class_name_targets=frozenset(),
                   core_protected=None) -> dict:
    """The SPEC 5.1 object for the code mods `order` (normalized manifests, in
    load order).
      link_source(mod_id, script_path) -> the link's text, or None if unreadable
      game_methods(target) -> set of the game script's function names (with its parents')
      class_name_targets: game script paths that have a class_name
      core_protected: ["<target>:<method>"] (default: Mod API's manifest "protected")"""
    mods_by_id = {m["id"]: m for m in order}
    if core_protected is None:
        core_protected = (mods_by_id.get("modapi") or {}).get("protected", []) or []
    protected = set(core_protected)
    findings, targets = [], {}

    def find(sev, kind, text, mods, target="", method=""):
        findings.append({"severity": sev, "kind": kind, "target": target, "method": method,
                         "mods": list(mods), "text": text})

    groups = {}
    for m in order:
        if m.get("type", "code") != "code":
            continue
        for e in m.get("extensions") or []:
            t = e.get("target", "")
            if e.get("replace"):
                continue
            if m["id"] != "modapi":
                if t in class_name_targets:
                    find("error", "class_name_target",
                         "%s extends %s, which has a class_name; mods can only reach it through the SF API." % (display_name(m), _stem(t) + ".gd"),
                         [m["id"]], t)
                    continue
                if t == STEAM_SCRIPT:
                    find("error", "steam_target", "%s extends steam.gd; only %s may." % (display_name(m), CORE_NAME), [m["id"]], t)
                    continue
            elif t == STEAM_SCRIPT:
                continue      # Mod API's steam link sits under the gate, outside the chains
            groups.setdefault(t, []).append((m, e))

    for t in sorted(groups):
        links = groups[t]
        below = set(game_methods(t) or set())
        chain, methods = [], {}
        for m, e in links:
            mid = m["id"]
            chain.append(mid)
            src = link_source(mid, e.get("script", ""))
            info = func_info(src) if src is not None else {}
            defined = set(info)
            declared_over = set(e.get("overrides") or [])
            declared_rep = set(e.get("replaces") or [])
            actual = defined & below
            for f in sorted(actual):
                if f in NEVER_SUPER:
                    continue
                how = "replace" if (f in declared_rep and mid != "modapi") else "override"
                methods.setdefault(f, []).append({"mod": mid, "how": how})
                if f not in declared_over and f not in declared_rep:
                    find("warn", "undeclared_override",
                         "%s changes %s.%s but doesn't list it in overrides or replaces." % (display_name(m), _stem(t), f),
                         [mid], t, f)
                elif how == "override" and mid != "modapi" and src is not None and not info[f]["super"]:
                    find("warn", "no_super",
                         "%s lists %s.%s in overrides but it doesn't call super()." % (display_name(m), _stem(t), f),
                         [mid], t, f)
            below |= defined
        targets[t] = {"chain": chain, "methods": {k: methods[k] for k in sorted(methods)}}
        for f, entries in sorted(methods.items()):
            reps = [x["mod"] for x in entries if x["how"] == "replace"]
            if len(set(reps)) > 1:
                find("error", "replace_twice", "%s both replace %s.%s; only one can." % (_names(mods_by_id, reps), _stem(t), f),
                     reps, t, f)
            key = "%s:%s" % (t, f)
            for r in reps:
                if key in protected:
                    find("error", "replace_protected",
                         "%s replaces %s.%s, which %s protects (a fix everyone gets)." % (display_name(mods_by_id[r]), _stem(t), f, CORE_NAME),
                         [r], t, f)
            if len(entries) >= 2 and not reps:
                ids = [x["mod"] for x in entries]
                word = "both" if len(ids) == 2 else "all"
                find("info", "shared", "%s %s change %s.%s; %s changes run." % (_names(mods_by_id, ids), word, _stem(t), f,
                                                                               "both" if len(ids) == 2 else "all"),
                     ids, t, f)
            for idx, x in enumerate(entries):
                if x["how"] != "replace":
                    continue
                lower = [y["mod"] for y in entries[:idx]]
                upper = [y["mod"] for y in entries[idx + 1:] if y["how"] == "override"]
                if lower:
                    find("warn", "replace_hides",
                         "%s replaces %s.%s, so %s's change to it doesn't run." % (display_name(mods_by_id[x["mod"]]), _stem(t), f, _names(mods_by_id, lower)),
                         [x["mod"]] + lower, t, f)
                if upper:
                    find("info", "replace_under",
                         "%s replaces %s.%s; %s change it on top, and those changes run." % (display_name(mods_by_id[x["mod"]]), _stem(t), f, _names(mods_by_id, upper)),
                         [x["mod"]] + upper, t, f)

    claims, reserved, autoloads = {}, {}, {}
    for m in order:
        for c in m.get("claims") or []:
            claims.setdefault(c, [])
            if m["id"] not in claims[c]:
                claims[c].append(m["id"])
        for a in m.get("reserved_actions") or []:
            reserved.setdefault(a, [])
            if m["id"] not in reserved[a]:
                reserved[a].append(m["id"])
        for a in m.get("autoloads") or []:
            if a.get("stub") or not isinstance(a, dict):
                continue
            autoloads.setdefault(a.get("name"), [])
            if m["id"] not in autoloads[a.get("name")]:
                autoloads[a.get("name")].append(m["id"])
    for c, ids in sorted(claims.items()):
        if len(ids) > 1:
            find("error", "claim_twice", "%s both claim \"%s\"; only one can be on." % (_names(mods_by_id, ids), c), ids)
    for a, ids in sorted(reserved.items()):
        if len(ids) > 1:
            find("info", "reserved_shared", "%s both reserve the \"%s\" keys." % (_names(mods_by_id, ids), a), ids)
    for a, ids in sorted(autoloads.items()):
        if len(ids) > 1:
            find("error", "autoload_twice", "%s both add the autoload %s." % (_names(mods_by_id, ids), a), ids)

    findings.sort(key=lambda f: (SEV_RANK[f["severity"]], f["target"], f["method"], f["kind"]))
    return {
        "format": 1,
        "targets": targets,
        "claims": {k: v for k, v in sorted(claims.items())},
        "reserved_actions": {k: v for k, v in sorted(reserved.items())},
        "findings": findings,
    }
