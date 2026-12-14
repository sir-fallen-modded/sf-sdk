# Sir Fallen mod SDK tool. Runs tools/sfmod.py in WSL (Python and OpenSSL live there).
#   .\sfmod.ps1 convert | sync | check [--json] | order | build [mod|all] | keygen | index | publish | devprep | status
# Everything stays in this workspace: publish writes ..\_local_publish (no network).
# An agent (Claude Code sets CLAUDECODE=1) gets its own save folder: pass that on to WSL.
if ($env:CLAUDECODE -eq '1' -or $env:SF_AGENT -eq '1') {
    $env:SF_AGENT = '1'
    if (-not (($env:WSLENV -split ':') -contains 'SF_AGENT')) { $env:WSLENV = (@($env:WSLENV, 'SF_AGENT') | Where-Object { $_ }) -join ':' }
}
$here = (wsl.exe wslpath -a ($PSScriptRoot -replace '\\', '/')).Trim()
wsl.exe -e python3 "$here/tools/sfmod.py" @args
