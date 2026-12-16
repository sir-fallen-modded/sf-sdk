extends Node
# Test autoload (SPEC 15.2): Stats.chain_test_stats_ping() only type-checks if
# the Stats autoload is this mod's link, and dev_mode only if Mod API's is under it.

func _ready() -> void:
	print("[chain_test_stats] ", Stats.chain_test_stats_ping())
