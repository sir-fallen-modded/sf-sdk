"""Regenerates mods/unlock_everything/.../unlock.gd from the save template the
level editor fork changed (sir-fallen-level-editor vs sir-fallen-multiplayer stats.gd).
Paid DLC is left out. Run: python3 tools/gen_unlocks.py"""
import os
import re, json, sys
from gdsplit import split, index
def paths(text):
    m = index(split(text))["var:new_save_data"]
    stack=[]; out={}
    for ln in m.lines[1:]:
        s=ln.strip()
        k=re.match(r'^"([^"]+)"\s*:\s*(.*?),?\s*$', s)
        if k:
            key,val=k.group(1),k.group(2).rstrip(',').strip()
            if val.endswith('{'):
                stack.append(key); continue
            out["/".join(stack+[key])]=val
        elif s.startswith('}'):
            if stack: stack.pop()
    return out
v=paths(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../sir-fallen-multiplayer/singletons/stats.gd'),encoding='utf8').read())
f=paths(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../sir-fallen-level-editor/singletons/stats.gd'),encoding='utf8').read())
ch=sorted(k for k in f if k in v and v[k]=='false' and f[k]=='true')
other=sorted(k for k in f if k in v and v[k]!=f[k] and k not in ch)
print('unlocks changed by the fork:', len(ch), '; other changed keys:', other)

u=[k for k in ch if 'dlc' not in k.lower() and 'supporter' not in k.lower()]
dropped=[k for k in ch if k not in u]
lines=",\n".join('\t"%s"'%k for k in u)
src='''extends Node
## Unlock Everything: sets every unlock in the MODDED save (SFBoot only runs the
## game with %%APPDATA%%\\SirFallenModded, so the Steam save is never touched).
## The list is the unlocks the level editor build gave a new save, without paid
## DLC (%s). Applied on every scene change after the save has loaded; the game's
## own autosave writes it.

const UNLOCKS := [
%s,
]
const ALL_NAME_COLORS := 12        # 0..11
const ALL_STICKER_COLORS := 101    # 0..100

var _last_scene := 0


func _process(_delta: float) -> void:
	var cs = get_tree().current_scene
	if cs == null:
		return
	var id: int = cs.get_instance_id()
	if id == _last_scene:
		return
	_last_scene = id
	if str(cs.scene_file_path).contains("splash"):
		return
	_apply()


func _apply() -> void:
	var st = get_node_or_null("/root/Stats")
	if st == null:
		return
	var sd = st.get("save_data")
	if not (sd is Dictionary) or sd.is_empty():
		return
	var n := 0
	for path in UNLOCKS:
		var parts: PackedStringArray = str(path).split("/")
		var d = sd
		for i in parts.size() - 1:
			d = d.get(parts[i]) if d is Dictionary else null
		if d is Dictionary and d.get(parts[parts.size() - 1]) != true:
			d[parts[parts.size() - 1]] = true
			n += 1
	n += _fill(sd, "unlocked_name_colors", ALL_NAME_COLORS)
	n += _fill(sd, "unlocked_sticker_colors", ALL_STICKER_COLORS)
	# Several things beyond the reunion count check for one (Ctrl+R, the crypt
	# door, the dog house, some dialogue); the level editor build seeded one.
	var ld = sd.get("level_data", {})
	if ld is Dictionary:
		for lv in ["level_1", "level_2"]:
			if ld.get(lv) is Dictionary and int(ld[lv].get("_normal_reunions", 0)) < 1:
				ld[lv]["_normal_reunions"] = 1
				n += 1
	if n > 0:
		print("[UnlockEverything] unlocked %%d things in the modded save" %% n)


func _fill(sd: Dictionary, key: String, count: int) -> int:
	var a = sd.get(key)
	if not (a is Array):
		a = []
		sd[key] = a
	var added := 0
	for i in count:
		if not a.has(i):
			a.append(i)
			added += 1
	return added
''' % (", ".join(dropped) or "none", lines)
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'mods/unlock_everything/res/sfmods/unlock_everything/unlock.gd'), 'w', newline='\n').write(src)
print(len(u), "unlocks; dropped:", dropped)
