extends "res://items/moving_platform.gd"
# Test link (SPEC 15.1): sits on Core's link. Core's _ready runs first (super),
# then this turns the platform reset key on, as Unlock Everything's link will.

func _ready():
	super()
	reset_unlocked = true
	print("[chain_test] moving_platform._ready ran on top of Core's")
