extends "res://singletons/stats.gd"
# Test link (SPEC 15.2): the top of the Stats chain (game -> Mod API -> this).
# override.cfg points the Stats autoload here; Mod API's link took over the game's path.

func chain_test_stats_ping() -> String:
	# dev_mode is Mod API's (its Stats link adds it). The type checker only sees the
	# game's members and this link's own, never what a lower link adds, so it is
	# read by name (DESIGN.md, "What a link can see").
	return "on top of Mod API's Stats link (dev_mode = %s)" % str(get("dev_mode"))
