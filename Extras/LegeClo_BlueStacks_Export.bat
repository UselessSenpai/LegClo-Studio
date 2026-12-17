<# : batch part
@echo off
title LegeClo - BlueStacks game data export
powershell -NoProfile -ExecutionPolicy Bypass -Command "$env:LC_SELF='%~f0'; iex ([IO.File]::ReadAllText('%~f0'))"
echo.
pause
exit /b
#>
# LegeClo BlueStacks Export 1.3 - copies the game data of legend clover X from BlueStacks to your Downloads folder.
# Only READS from BlueStacks. Copies only files\resource (game files), no account or save data.
# Result: Downloads\LegeClo_GameData\<package>\files\resource  ->  copy the <package> folder into LegeClo\GameData.
$ErrorActionPreference = 'Continue'
$dry = $env:LC_DRYRUN -eq '1'
function Say($t, $c = 'Gray') { Write-Host $t -ForegroundColor $c }
Say "LegeClo - BlueStacks game data export" 'Cyan'
Say "-------------------------------------`n" 'Cyan'

# 1. find adb (BlueStacks' own HD-Adb.exe, else adb in PATH, else download Google platform-tools)
$roots = @()
foreach ($k in Get-ChildItem 'HKLM:\SOFTWARE' -ErrorAction SilentlyContinue | Where-Object { $_.PSChildName -like 'BlueStacks*' }) {
    $p = Get-ItemProperty $k.PSPath -ErrorAction SilentlyContinue
    foreach ($n in 'InstallDir', 'UserDefinedDir', 'DataDir') { if ($p.$n) { $roots += $p.$n } }
}
foreach ($pf in $env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:ProgramData) {
    if ($pf) { Get-ChildItem $pf -Directory -Filter 'BlueStacks*' -ErrorAction SilentlyContinue | ForEach-Object { $roots += $_.FullName } }
}
$roots = $roots | Where-Object { $_ -and (Test-Path $_) } | Select-Object -Unique
$adb = $null
$players = (Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -like '*BlueStacks*' })
foreach ($pl in $players) {
    try { $pd = Split-Path $pl.Path -Parent } catch { continue }
    foreach ($n in 'HD-Adb.exe', 'adb.exe') { if (-not $adb -and (Test-Path (Join-Path $pd $n))) { $adb = Join-Path $pd $n } }
}
foreach ($r in $roots) {
    if ($adb) { break }
    $hit = Get-ChildItem $r -Recurse -Depth 2 -Include 'HD-Adb.exe', 'adb.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($hit) { $adb = $hit.FullName; break }
}
if (-not $adb) { $c = Get-Command adb.exe -ErrorAction SilentlyContinue; if ($c) { $adb = $c.Source } }
if (-not $adb) {
    Say "BlueStacks' adb not found - downloading Android platform-tools from Google (about 7 MB) ..." 'Yellow'
    $tmp = Join-Path $env:TEMP 'LegeClo_platform-tools'
    try {
        $ProgressPreference = 'SilentlyContinue'
        Invoke-WebRequest -UseBasicParsing 'https://dl.google.com/android/repository/platform-tools-latest-windows.zip' -OutFile "$tmp.zip"
        Expand-Archive -Force "$tmp.zip" $tmp; Remove-Item "$tmp.zip"
        $adb = Join-Path $tmp 'platform-tools\adb.exe'
    } catch { Say "Download failed: $_" 'Red'; return }
}
Say "adb: $adb"
if ($roots) { Say ("BlueStacks folders: " + ($roots -join '; ')) }

# 2. connect to the BlueStacks instances (ports from bluestacks.conf + the usual ones)
$ports = @(5555, 5565, 5575, 5585, 5595) + (0..9 | ForEach-Object { 6610 + 10 * $_ })      # BlueStacks 5 / BlueStacks Desktop (e.g. 6610)
foreach ($r in $roots) {
    foreach ($conf in @((Join-Path $r 'bluestacks.conf'), (Join-Path (Split-Path $r -Parent) 'bluestacks.conf'))) {
        if (Test-Path $conf) {
            Select-String -Path $conf -Pattern 'adb_port="(\d+)"' -AllMatches | ForEach-Object { $_.Matches } | ForEach-Object { $ports += [int]$_.Groups[1].Value }
        }
    }
}
& $adb start-server 2>$null | Out-Null
$devs = $null; $tried = @{}
for ($try = 0; $try -lt 24 -and -not $devs; $try++) {      # up to 2 minutes: BlueStacks may still be starting
    $all = @($ports)
    foreach ($pl in (Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -like '*BlueStacks*' })) {      # ports the running BlueStacks really listens on
        Get-NetTCPConnection -State Listen -OwningProcess $pl.Id -ErrorAction SilentlyContinue | Where-Object { $_.LocalAddress -in '127.0.0.1', '0.0.0.0', '::' } | ForEach-Object { $all += $_.LocalPort }
    }
    foreach ($p in ($all | Select-Object -Unique)) {      # default ports every round, other ports only once
        if ($tried[$p] -and $ports -notcontains $p) { continue }
        $tried[$p] = 1; & $adb connect "127.0.0.1:$p" 2>$null | Out-Null
    }
    $devs = & $adb devices | Select-Object -Skip 1 | Where-Object { $_ -match '\tdevice$' } | ForEach-Object { ($_ -split "`t")[0] }
    if (-not $devs) {
        if ($try -eq 0) { Say "`nWaiting for BlueStacks (start it now if it is not running, and switch on ADB) ..." 'Yellow' }
        Start-Sleep -Seconds 5
    }
}
if (-not $devs) {
    Say "`nNo BlueStacks instance reachable." 'Red'
    Say "  1. Start BlueStacks (the instance with legend clover X)."
    Say "  2. In BlueStacks: Settings -> Advanced -> switch ON 'Android Debug Bridge (ADB)' -> Save changes (then restart BlueStacks)."
    Say "     If BlueStacks shows a port there (e.g. 127.0.0.1:6610) and it still does not work, tell the LegeClo developer that port."
    Say "  3. Wait until BlueStacks shows its home screen, then start this file again."
    if ((Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -like '*BlueStacks*' })) { Say "  (BlueStacks is running - ADB is most likely switched off.)" 'Yellow' }
    return
}

# 3. look for the game folder on every instance: any app folder that contains files/resource/fileInfo (whatever the package is called)
$found = @(); $diag = @()
foreach ($d in $devs) {
    foreach ($base in '/sdcard/Android/data', '/storage/emulated/0/Android/data', '/data/media/0/Android/data') {
        $dirs = & $adb -s $d shell ('for x in ' + $base + '/*; do [ -f $x/files/resource/fileInfo ] && echo $x; done 2>/dev/null') 2>$null
        foreach ($dir in $dirs) {
            $dir = "$dir".Trim(); if (-not $dir -or $dir -match '\*') { continue }
            $size = (& $adb -s $d shell ('du -sm ' + $dir + '/files/resource 2>/dev/null')) -split '\s+' | Select-Object -First 1
            $found += [pscustomobject]@{ Device = $d; Dir = $dir; Package = (Split-Path $dir -Leaf); MB = $size }
        }
        if ($found) { break }
    }
    if (-not ($found | Where-Object { $_.Device -eq $d })) {
        $ls = & $adb -s $d shell 'ls /sdcard/Android/data/ 2>&1' 2>&1
        $hint = @($ls | Where-Object { "$_" -match 'clover|legeclo|johren|nutaku|erolabs|dmm' })
        $diag += "  ${d}: $(@($ls).Count) app folders in Android/data" + $(if ("$ls" -match 'denied') { ' (PERMISSION DENIED)' } else { '' }) + $(if ($hint) { '; possible game folders: ' + ($hint -join ', ') } else { '' })
    }
}
if (-not $found) {
    Say "`nNo legend clover X game data found (no app folder with files/resource/fileInfo)." 'Red'
    $diag | ForEach-Object { Say $_ 'Yellow' }
    Say "Start the game once in this BlueStacks instance and let it download its data, then try again."
    Say "If the game is in another BlueStacks instance, start that instance instead (Multi-Instance Manager)."
    return
}
$sel = $found[0]
if ($found.Count -gt 1) {
    Say "`nFound more than one:" 'Yellow'
    for ($i = 0; $i -lt $found.Count; $i++) { Say ("  [{0}] {1}  ({2} MB, instance {3})" -f ($i + 1), $found[$i].Package, $found[$i].MB, $found[$i].Device) }
    $n = Read-Host "Which one? (number)"
    if ($n -match '^\d+$' -and [int]$n -ge 1 -and [int]$n -le $found.Count) { $sel = $found[[int]$n - 1] }
}
Say ("`nGame data: {0}  ({1} MB, instance {2})" -f $sel.Package, $sel.MB, $sel.Device) 'Green'

# 4. copy to Downloads
try { $dl = (New-Object -ComObject Shell.Application).NameSpace('shell:Downloads').Self.Path } catch { $dl = $null }
if (-not $dl -or -not (Test-Path $dl)) { $dl = Join-Path $env:USERPROFILE 'Downloads' }
$target = Join-Path $dl ("LegeClo_GameData\" + $sel.Package + "\files")
$drive = (Get-Item $dl).PSDrive
if ($drive -and $sel.MB -match '^\d+$' -and $drive.Free -lt ([int64]$sel.MB * 1MB * 1.1)) {
    Say ("Not enough free space on {0}: ({1} MB free, {2} MB needed)." -f $drive.Name, [int]($drive.Free / 1MB), $sel.MB) 'Red'; return
}
New-Item -ItemType Directory -Force $target | Out-Null
Say "Copying to $target ..."
if ($dry) { Say "(test mode - nothing copied)" 'Yellow'; return }
& $adb -s $sel.Device pull "$($sel.Dir)/files/resource" "$target"
$fi = Join-Path $target 'resource\fileInfo'
if (Test-Path $fi) {
    $cnt = (Get-ChildItem (Join-Path $target 'resource') -Recurse -File -ErrorAction SilentlyContinue | Measure-Object).Count
    Say "`nDone: $cnt files." 'Green'
    Say "Folder: $(Join-Path $dl ('LegeClo_GameData\' + $sel.Package))"
    Say "Copy the folder '$($sel.Package)' into the GameData folder of LegeClo (or send it to whoever uses LegeClo)."
    Start-Process explorer.exe (Join-Path $dl 'LegeClo_GameData')
} else {
    Say "`nCopy failed - see the messages above. Keep BlueStacks open and try again." 'Red'
}
