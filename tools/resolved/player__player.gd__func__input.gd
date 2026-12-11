func _input(event):



	if minigame_active:
		return


	if Comms.menu_open:
		return


	# TAS: respond only to the synthetic InputEventAction events TASManager fires.
	# Polling get_pressed() here instead would re-fire for mouse motion, key
	# releases and every other event delivered in the same physics frame.
	# (Hand-merged 2026-12-06: the game's 3.000.009 version, which dropped the
	# PlayerMenu check, plus the fork's TAS branch.)
	if tas.enabled:
		if not (event is InputEventAction and event.pressed):
			return
		var tas_act: bool = event.action == "action"
		var tas_pause: bool = event.action == "pause"
		if tas_act and interactable != null and interactable.type != "" and !interacting:
			interacting = true
			interacting_type = interactable.type
			self.call("open_" + interactable.type)
		elif (tas_act or tas_pause) and interactable != null and interactable.type == interacting_type and interacting:
			interacting_type = ""
			close_interactable()
			var tas_timer = get_tree().create_timer(0.1)
			await tas_timer.timeout
			interacting = false
		return


	if event.is_action_pressed("countdown") or event.is_action_pressed("controller_countdown"):
		start_countdown()
	if (event.is_action_pressed("action") or event.is_action_pressed("controller_action")) && interactable != null && interactable.type != "" && !interacting:
		interacting = true
		interacting_type = interactable.type

		self.call("open_" + interactable.type)


	elif ((event.is_action_pressed("action") and interacting_type != "wardrobe") or event.is_action_pressed("controller_action") or event.is_action_pressed("pause")) && interactable != null && interactable.type == interacting_type && interacting:
		interacting_type = ""
		close_interactable()
		var timer = get_tree().create_timer(0.1)
		await timer.timeout
		interacting = false
