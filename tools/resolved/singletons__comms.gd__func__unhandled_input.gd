func _unhandled_input(event: InputEvent) -> void :

	# (Hand-merged 2026-12-06: the game's 3.000.009 version, which dropped the
	# FEATURES_UNLOCKED check, plus this.) The sticker loadout is bound to keys 1-9, which the TAS uses
	# for save-state slots. Stand down while either mode owns the keyboard.
	if Utils.tas_or_practice_active():
		if menu_open:
			_close()
		return



	if get_tree().paused and not menu_open:
		return

	if event.is_action_pressed("comms") or event.is_action_pressed("controller_comms"):
		if menu_open:
			_close()
		else:
			_open()
		get_viewport().set_input_as_handled()
		return
	if not menu_open:



		if event is InputEventKey and event.pressed and not event.echo:
			var n: int = int(event.keycode) - int(KEY_1)
			if n >= 0 and n < Stickers.LOADOUT_SLOTS:
				var p = _player()
				if p != null and is_instance_valid(p):
					_pick(n)
					get_viewport().set_input_as_handled()
		return

	if event.is_action_pressed("ui_cancel") or (event is InputEventJoypadButton and event.pressed and event.button_index == 1):
		_close()
		get_viewport().set_input_as_handled()
		return

	if event is InputEventKey and event.pressed and not event.echo:
		var n: int = int(event.keycode) - int(KEY_1)
		if n >= 0 and n < Stickers.LOADOUT_SLOTS:
			_pick(n)
			get_viewport().set_input_as_handled()
			return

	if event.is_action_pressed("left") or event.is_action_pressed("controller_left"):
		_sel = wrapi(_sel - 1, 0, Stickers.LOADOUT_SLOTS);_highlight();get_viewport().set_input_as_handled()
	elif event.is_action_pressed("right") or event.is_action_pressed("controller_right"):
		_sel = wrapi(_sel + 1, 0, Stickers.LOADOUT_SLOTS);_highlight();get_viewport().set_input_as_handled()
	elif event.is_action_pressed("up") or event.is_action_pressed("controller_up"):
		_sel = wrapi(_sel - GRID_COLS, 0, Stickers.LOADOUT_SLOTS);_highlight();get_viewport().set_input_as_handled()
	elif event.is_action_pressed("down") or event.is_action_pressed("controller_down"):
		_sel = wrapi(_sel + GRID_COLS, 0, Stickers.LOADOUT_SLOTS);_highlight();get_viewport().set_input_as_handled()
	elif event.is_action_pressed("action") or event.is_action_pressed("controller_action")\
	or event.is_action_pressed("jump") or event.is_action_pressed("controller_jump")\
	or (event is InputEventJoypadButton and event.pressed and event.button_index == 0):
		_pick(_sel)
		get_viewport().set_input_as_handled()
