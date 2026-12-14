# Test the loader and mods in the Steam game WITHOUT the mod manager.
#
#   .\devplay.ps1 core                      Core only (loader + gate + Core's extensions)
#   .\devplay.ps1 tas practice              Core + those mods (+ whatever they need)
#   .\devplay.ps1 -Report                   after quitting: what the loader reported
#
# It builds the mods (sfmod build), assembles dist\devplay\ the way the manager
# would (override.cfg, sf_launch.json, sfboot\*.gd, mods\*.zip), copies the
# Steam game's exe + DLLs into it (the Steam folder is only read), and starts it.
#
# This is the public workspace: it only ever runs the NEXT edition. The modded
# game saves in %APPDATA%\SirFallenModdedNext; on first use that is made from a
# copy of your Steam save. It refuses to run if devprep wrote anything else, so
# it can never seed or touch the friends-test %APPDATA%\SirFallenModded.
# Your Steam save is never written.
#
# Run by an agent (Claude Code sets CLAUDECODE=1), it uses the agent's own save,
# %APPDATA%\SirFallenModdedAgent (fresh, not seeded), and SirFallenModdedNext
# (Frogorian's) is checked to be untouched like the others.

param([switch]$Report, [switch]$NoBuild, [Parameter(ValueFromRemainingArguments = $true)][string[]]$Mods)

$ErrorActionPreference = 'Stop'
$sdk = $PSScriptRoot
$dev = Join-Path $sdk 'dist\devplay'
$appId = '2880990'
$agent = $env:CLAUDECODE -eq '1' -or $env:SF_AGENT -eq '1'
$nextDir = if ($agent) { 'SirFallenModdedAgent' } else { 'SirFallenModdedNext' }

$save = Join-Path $env:APPDATA 'SirFallen'
# The saves that must never change: the Steam save and the friends-test modded
# save, and for an agent also Frogorian's own test save.
$guardedNames = @('SirFallen', 'SirFallenModded') + $(if ($agent) { @('SirFallenModdedNext') } else { @() })
$guarded = @($guardedNames | ForEach-Object { Join-Path $env:APPDATA $_ })
$guardLabel = 'Saves untouched (' + ($guardedNames -join ', ') + ')'
$hashFile = Join-Path $dev 'steam_save_hashes.json'
function Get-SaveHashes {
    $h = @{}
    foreach ($dir in $guarded) {
        if (Test-Path $dir) { Get-ChildItem $dir -Recurse -File | ForEach-Object { $h[$_.FullName] = (Get-FileHash $_.FullName).Hash } }
    }
    return $h
}

if ($Report) {
    & (Join-Path $sdk 'sfmod.ps1') devreport
    if (Test-Path $hashFile) {
        $before = @{}; (Get-Content $hashFile -Raw | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $before[$_.Name] = $_.Value }
        $now = Get-SaveHashes
        $changed = @($now.Keys | Where-Object { $before[$_] -ne $now[$_] }) + @($before.Keys | Where-Object { -not $now.ContainsKey($_) })
        if ($changed.Count -eq 0) { Write-Host ('{0,-44} PASS  {1} files identical' -f $guardLabel, $before.Count) }
        else { Write-Host ('{0,-44} FAIL  {1}' -f $guardLabel, ($changed -join ', ')) -ForegroundColor Red }
    }
    Write-Host "Game log: $env:APPDATA\$nextDir\logs\godot.log"
    exit
}

if (Get-Process -Name 'sir_fallen' -ErrorAction SilentlyContinue) { throw 'Sir Fallen is running. Close it first.' }
if (-not (Get-Process -Name 'steam' -ErrorAction SilentlyContinue)) { throw 'Steam is not running. Start Steam first.' }

if (-not $NoBuild) {
    & (Join-Path $sdk 'sfmod.ps1') build all
    if ($LASTEXITCODE -ne 0) { throw 'sfmod build failed' }
}
& (Join-Path $sdk 'sfmod.ps1') devprep @Mods
if ($LASTEXITCODE -ne 0) { throw 'sfmod devprep failed' }

# override.cfg must be plain UTF-8 without a byte-order mark: with one, Godot
# skips the first section, so the save-folder setting is lost and the game
# (and its engine log, which starts before the loader) uses the Steam save
# folder. The loader then stops the game, but the log was already written.
$cfgBytes = [IO.File]::ReadAllBytes((Join-Path $dev 'override.cfg'))
if ($cfgBytes.Length -ge 3 -and $cfgBytes[0] -eq 0xEF -and $cfgBytes[1] -eq 0xBB -and $cfgBytes[2] -eq 0xBF) {
    throw 'dist\devplay\override.cfg starts with a byte-order mark; Godot would ignore its save folder. Run devprep again (never edit it with Set-Content).'
}

# Next edition only: never the live SirFallenModded from this workspace.
$launch = Get-Content (Join-Path $dev 'sf_launch.json') -Raw | ConvertFrom-Json
$cfg = Get-Content (Join-Path $dev 'override.cfg') -Raw
if ([string]$launch.user_dir -ne $nextDir -or -not $cfg.Contains("custom_user_dir_name=""$nextDir""")) {
    throw "devplay runs only with $nextDir, but dist\devplay says '$($launch.user_dir)'. Run devprep again through sfmod.ps1 (an agent's devprep must say SirFallenModdedAgent) and without SF_EDITION=live. Stopping before the game starts."
}

# The Steam install (read only)
$steamPath = (Get-ItemProperty 'HKCU:\Software\Valve\Steam').SteamPath -replace '/', '\'
$libs = @($steamPath)
$vdf = Join-Path $steamPath 'steamapps\libraryfolders.vdf'
if (Test-Path $vdf) { foreach ($m in [regex]::Matches((Get-Content $vdf -Raw), '"path"\s+"([^"]+)"')) { $libs += ($m.Groups[1].Value -replace '\\\\', '\') } }
$game = $null
foreach ($lib in ($libs | Select-Object -Unique)) {
    $acf = Join-Path $lib "steamapps\appmanifest_$appId.acf"
    if (Test-Path $acf) { $game = Join-Path $lib ("steamapps\common\" + [regex]::Match((Get-Content $acf -Raw), '"installdir"\s+"([^"]+)"').Groups[1].Value); break }
}
if (-not $game) { throw 'Could not find Sir Fallen in your Steam libraries.' }
Get-ChildItem $game -File | Where-Object { $_.Extension -in '.exe', '.dll' } | ForEach-Object {
    $dst = Join-Path $dev $_.Name
    if (-not (Test-Path $dst) -or (Get-FileHash $dst).Hash -ne (Get-FileHash $_.FullName).Hash) { Copy-Item $_.FullName $dst -Force }
}

# The modded save: made once from a copy of the Steam save.
$modSave = Join-Path $env:APPDATA $nextDir
$hasAccount = (Test-Path $modSave) -and (Get-ChildItem $modSave -Directory | Where-Object { $_.Name -match '^\d+$' })
# An agent's save is never seeded: it starts as a fresh profile.
if (-not $agent -and -not $hasAccount -and (Test-Path $save)) {
    New-Item -ItemType Directory -Force $modSave | Out-Null
    Get-ChildItem $save -Directory | Where-Object { $_.Name -match '^\d+$' } | ForEach-Object { Copy-Item $_.FullName (Join-Path $modSave $_.Name) -Recurse }
    if ((Test-Path "$save\settings.cfg") -and -not (Test-Path "$modSave\settings.cfg")) { Copy-Item "$save\settings.cfg" $modSave }
    Write-Host "Made the modded save from a copy of your Steam save: $modSave"
}

(Get-SaveHashes) | ConvertTo-Json | Set-Content $hashFile -Encoding UTF8
Write-Host "Starting the modded copy: $dev\sir_fallen.exe"
# Started through Explorer, like a double-click: a game started from some
# tool shells (agents') can't reach Steam ("Error: Steam Not Running").
Start-Process explorer.exe -ArgumentList ('"' + (Join-Path $dev 'sir_fallen.exe') + '"')
Write-Host 'When you have quit, run: .\devplay.ps1 -Report'
