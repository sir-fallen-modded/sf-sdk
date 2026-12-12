# Sir Fallen mod SDK tool. Runs tools/sfmod.py in WSL (Python and OpenSSL live there).
#   .\sfmod.ps1 convert | sync | check [--json] | order | build [mod|all] | keygen | index | publish | devprep | status
# Everything stays in this workspace: publish writes ..\_local_publish (no network).
$here = (wsl.exe wslpath -a ($PSScriptRoot -replace '\\', '/')).Trim()
wsl.exe -e python3 "$here/tools/sfmod.py" @args
