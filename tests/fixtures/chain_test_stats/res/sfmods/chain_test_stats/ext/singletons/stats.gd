extends "res://singletons/stats.gd"
# Test link (SPEC 15.2): the top of the Stats chain (game -> Core -> this).
# override.cfg points the Stats autoload here; Core's link took over the game's path.

func chain_test_stats_ping() -> String:
	return "on top of Core's Stats link (dev_mode = %s)" % str(dev_mode)
