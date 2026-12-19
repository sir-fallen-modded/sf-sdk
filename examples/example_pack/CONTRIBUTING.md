# Contributing

Thanks for helping with this pack. The main guide is
[sf-sdk/CONTRIBUTING.md](../../CONTRIBUTING.md): how to propose a
change, how review works, commit style, and how to test in the game safely
(modded play has its own save).

- Code of conduct: [sf-sdk/CODE_OF_CONDUCT.md](../../CODE_OF_CONDUCT.md).
- Rules every listed mod follows: [MOD_RULES.md](https://github.com/sir-fallen-modded/sf-mod-manager/blob/main/index/MOD_RULES.md).
- Making packs: [sf-sdk/docs/MAKING_A_PACK.md](../../docs/MAKING_A_PACK.md).
- Security problems: [sf-sdk/SECURITY.md](../../SECURITY.md), not a
  public issue.

In short: change `art/make_art.py` rather than the PNGs by hand, run it, then
run `.\sfmod.ps1 pack examples/example_pack` in `sf-sdk` and say how you tested it.
Only art you made yourself: never art from the game or other games. Don't
change the version: it's raised when a release is made ([VERSIONING.md](https://github.com/sir-fallen-modded/sf-sdk/blob/main/docs/VERSIONING.md)).
Add notes under `## Unreleased` at the top of `CHANGELOG.md`. Frogorian reviews and merges.
