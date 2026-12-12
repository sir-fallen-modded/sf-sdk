"""Regenerates Unlock Everything's list of unlocks (const UNLOCKS in
mods/unlock_everything/res/sfmods/unlock_everything/unlock.gd).

The list is every unlock the level editor fork gave a new save (its stats.gd
new_save_data against the base 3.000.007 one: SF_FORK vs SF_BASE). Paid DLC is
left out. Only the UNLOCKS block and the "DLC (...)" note in the header change;
the rest of unlock.gd is the mod's own code.

Run in WSL from sf-sdk:
    python3 tools/gen_unlocks.py           write the new list (through sfmod's write guard)
    python3 tools/gen_unlocks.py --check   only say whether the list would change
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sfmod as S  # noqa: E402
from gdsplit import split, index  # noqa: E402

TARGET = os.path.join(S.MODS, "unlock_everything", "res", "sfmods", "unlock_everything", "unlock.gd")
BLOCK = re.compile(r"^const UNLOCKS := \[\n.*?^\]\n", re.M | re.S)


def paths(text):
    m = index(split(text))["var:new_save_data"]
    stack, out = [], {}
    for ln in m.lines[1:]:
        s = ln.strip()
        k = re.match(r'^"([^"]+)"\s*:\s*(.*?),?\s*$', s)
        if k:
            key, val = k.group(1), k.group(2).rstrip(",").strip()
            if val.endswith("{"):
                stack.append(key)
                continue
            out["/".join(stack + [key])] = val
        elif s.startswith("}"):
            if stack:
                stack.pop()
    return out


def unlocks():
    """(unlocks without paid DLC, the paid-DLC ones left out, other keys the fork changed)."""
    for root in (S.BASE, S.FORK):
        if not os.path.isfile(os.path.join(root, "singletons", "stats.gd")):
            S.die("no singletons/stats.gd in %s (SF_BASE / SF_FORK)" % root)
    v = paths(S.read(os.path.join(S.BASE, "singletons", "stats.gd")))
    f = paths(S.read(os.path.join(S.FORK, "singletons", "stats.gd")))
    ch = sorted(k for k in f if k in v and v[k] == "false" and f[k] == "true")
    other = sorted(k for k in f if k in v and v[k] != f[k] and k not in ch)
    u = [k for k in ch if "dlc" not in k.lower() and "supporter" not in k.lower()]
    return u, [k for k in ch if k not in u], other


def new_text(old, u, dropped):
    if not BLOCK.search(old):
        S.die("%s has no `const UNLOCKS := [` block to replace" % TARGET)
    block = "const UNLOCKS := [\n" + "".join('\t"%s",\n' % k for k in u) + "]\n"
    text = BLOCK.sub(lambda _m: block, old, count=1)
    return re.sub(r"DLC \([^)]*\)", "DLC (%s)" % (", ".join(dropped) or "none"), text, count=1)


def main(args):
    u, dropped, other = unlocks()
    print("unlocks changed by the fork: %d; other changed keys: %s" % (len(u) + len(dropped), other))
    old = S.read(TARGET)
    text = new_text(old, u, dropped)
    if "--check" in args:
        print("unlock.gd is up to date." if text == old else "unlock.gd would change: run without --check.")
        return 0 if text == old else 1
    if text == old:
        print("unlock.gd is already up to date (%d unlocks; left out: %s)" % (len(u), ", ".join(dropped)))
        return 0
    S.write(TARGET, text)
    print("%d unlocks written to %s; left out: %s" % (len(u), os.path.relpath(TARGET, S.WORKSPACE), dropped))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
