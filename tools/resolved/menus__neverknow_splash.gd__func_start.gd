func start():
	await SaveAndLoad.load_settings()
	utils.set_volume()
	if await SaveAndLoad.load_data():
		utils.set_keybindings()


		stats.check_basketball_skin()


		stats.validate_name_color()

		# Mod API: no auto-connect while modded (multiplayer is off). Hand-merged 2026-12-06:
		# the game's 3.000.009 start() without its GlobalSteam.auto_online_connect() call.
		stats["save_data"]["stats"]["Power On Count"] += 1
		await SaveAndLoad.save_all()
		await check_achievements()

		check_dlc()
