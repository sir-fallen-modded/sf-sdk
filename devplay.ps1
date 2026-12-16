# Test the loader and mods in the Steam game WITHOUT the mod manager.
#
#   .\devplay.ps1 modapi                      Mod API only (loader + gate + Mod API's extensions)
#   .\devplay.ps1 tas practice              Mod API + those mods (+ whatever they need)
#   .\devplay.ps1 -Report                   after quitting: what the loader reported
#
# It builds the mods (sfmod build), assembles dist\devplay\ the way the manager
# would (override.cfg, sf_launch.json, sfboot\*.gd, mods\*.zip), copies the
# Steam game's exe + DLLs into it (the Steam folder is only read), and starts it.
#
# This is the public workspace: it only ever runs the NEXT edition. Mods' files
# (levels, TAS movies, mod settings, logs) go in %APPDATA%\SirFallenModsNext
# (the game's user://); the game's own save is your REAL one, %APPDATA%\SirFallen,
# like with the manager: progress and achievements count, leaderboards are off.
# Before it starts, your save is backed up the way the Next manager does it
# (%LOCALAPPDATA%\SirFallenModManagerNext\save_backups: its Settings > Save backups
# lists them and restores them). The friends' manager's mods' folder
# (%APPDATA%\SirFallenModded, SirFallenMods once they update) is checked to be
# untouched.
#
# Run by an agent (Claude Code sets CLAUDECODE=1), everything stays in the
# agent's own test folder, %APPDATA%\SirFallenModdedAgent (a fresh save, no
# achievements), and SirFallen, the friends' folders and your Next mods' folder
# are all checked to be untouched.

param([switch]$Report, [switch]$NoBuild, [Parameter(ValueFromRemainingArguments = $true)][string[]]$Mods)

$ErrorActionPreference = 'Stop'
$sdk = $PSScriptRoot
$dev = Join-Path $sdk 'dist\devplay'
$appId = '2880990'
$agent = $env:CLAUDECODE -eq '1' -or $env:SF_AGENT -eq '1'
$nextDir = if ($agent) { 'SirFallenModdedAgent' } else { 'SirFallenModsNext' }

$save = Join-Path $env:APPDATA 'SirFallen'
# The folders that must never change: the friends' manager's mods' folder
# (SirFallenModded until they update, SirFallenMods after), and for an agent
# also your real save and your Next mods' folder (under its old and new name).
$guardedNames = if ($agent) { @('SirFallen', 'SirFallenModded', 'SirFallenMods', 'SirFallenModdedNext', 'SirFallenModsNext') } else { @('SirFallenModded', 'SirFallenMods') }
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

# The Next folders' old names (before 2026-12-16) -> the new ones, the way the
# Next manager does it at start. Yours only; an agent never moves them.
if (-not $agent) {
    foreach ($pair in @(@($env:LOCALAPPDATA, 'SirFallenModsNext', 'SirFallenModManagerNext'), @($env:APPDATA, 'SirFallenModdedNext', 'SirFallenModsNext'))) {
        $from = Join-Path $pair[0] $pair[1]; $to = Join-Path $pair[0] $pair[2]
        if ((Test-Path $from) -and -not (Test-Path $to)) { Rename-Item $from $pair[2]; Write-Host "Renamed $from to $($pair[2])" }
        elseif ((Test-Path $from) -and (Test-Path $to)) { Write-Host "Note: $from is still there next to $to (used now). Copy anything you need from it, then delete it." -ForegroundColor Yellow }
    }
}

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

# Next edition only: never the live SirFallenMods from this workspace.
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

# Your real save, backed up like the Next manager does (same folder, same
# backup.json): its account folders, custom_player_texture and settings.cfg.
# The last 20 are kept, and the very first one for good. Never for an agent.
if (-not $agent -and (Test-Path $save)) {
    $parts = @(Get-ChildItem $save | Where-Object { ($_.PSIsContainer -and ($_.Name -match '^\d+$' -or $_.Name -eq 'custom_player_texture')) -or (-not $_.PSIsContainer -and $_.Name -eq 'settings.cfg') })
    $accounts = @($parts | Where-Object { $_.PSIsContainer -and $_.Name -match '^\d+$' } | ForEach-Object { $_.Name })
    if ($accounts.Count -gt 0) {
        $root = Join-Path $env:LOCALAPPDATA 'SirFallenModManagerNext\save_backups'
        function Get-Backups {
            @(Get-ChildItem $root -Directory -ErrorAction SilentlyContinue | ForEach-Object {
                $info = Join-Path $_.FullName 'backup.json'
                if (Test-Path $info) {
                    $j = Get-Content $info -Raw | ConvertFrom-Json
                    if ($j.save -eq 'SirFallen') { [pscustomobject]@{ Name = $_.Name; Path = $_.FullName; First = [bool]$j.first } }
                }
            })
        }
        $first = (Get-Backups).Count -eq 0
        $name = Get-Date -Format 'yyyyMMdd_HHmmss'
        $dest = Join-Path $root $name
        for ($i = 2; Test-Path $dest; $i++) { $dest = Join-Path $root "$name-$i" }
        New-Item -ItemType Directory -Force $dest | Out-Null
        foreach ($p in $parts) { Copy-Item $p.FullName (Join-Path $dest $p.Name) -Recurse }
        $info = [ordered]@{ save = 'SirFallen'; made = (Get-Date).ToUniversalTime().ToString('o'); reason = 'launch'; first = $first; accounts = $accounts }
        # UTF-8 without a byte-order mark (the manager reads it with JSON.parse)
        [IO.File]::WriteAllText((Join-Path $dest 'backup.json'), ($info | ConvertTo-Json), (New-Object Text.UTF8Encoding($false)))
        Get-Backups | Where-Object { -not $_.First } | Sort-Object Name -Descending | Select-Object -Skip 20 | ForEach-Object { Remove-Item $_.Path -Recurse -Force }
        Write-Host "Backed up your save: $dest"
    }
}

(Get-SaveHashes) | ConvertTo-Json | Set-Content $hashFile -Encoding UTF8
Write-Host "Starting the modded copy: $dev\sir_fallen.exe"
# Started through Explorer, like a double-click: a game started from some
# tool shells (agents') can't reach Steam ("Error: Steam Not Running").
Start-Process explorer.exe -ArgumentList ('"' + (Join-Path $dev 'sir_fallen.exe') + '"')
Write-Host 'When you have quit, run: .\devplay.ps1 -Report'
