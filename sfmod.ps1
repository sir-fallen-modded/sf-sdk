# Sir Fallen mod SDK tool. Runs tools/sfmod.py in WSL (Python, OpenSSL, rsync and
# the Pi's SSH setup live there, as for the level editor's release tool).
#   .\sfmod.ps1 convert | sync | check | build [mod|all] | keygen | index | publish | status
$here = (wsl.exe wslpath -a ($PSScriptRoot -replace '\\', '/')).Trim()
wsl.exe -e python3 "$here/tools/sfmod.py" @args
