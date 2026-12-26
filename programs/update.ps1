# Updates LegeClo to the newest version on GitHub. Started by Update.bat, which copies this file to the temporary folder first, so the program folder can be replaced and renamed.
# Only files that belong to the program are touched: the list of them is the file list of the installed and of the newest version on GitHub. Everything else (game files, scripts, Tools, Export, settings, own translations) is never read, changed or deleted.
# If the version is already the newest one, missing and damaged program files are found and, after a question, loaded again.
# A folder that was made with Git is updated with Git. If something goes wrong, the state before the update is restored.
param([Parameter(Mandatory = $true)][string]$Root, [string]$Api = 'https://api.github.com/repos/UselessSenpai/LegClo-Studio', [string]$Web = 'https://github.com/UselessSenpai/LegClo-Studio', [switch]$NoWait, [switch]$Yes)
$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'
$Root = [IO.Path]::GetFullPath($Root).TrimEnd('\', '/'); $Base = Split-Path $Root; $log = New-Object System.Collections.Generic.List[string]
$work = Join-Path $Root '_Temp/Update'; $journal = Join-Path $work 'journal.txt'; $marker = 'programs/commit.txt'
$ci = [StringComparer]::OrdinalIgnoreCase

function Say($t) { Write-Host $t; $log.Add("$t") }
$script:shown = ''
function Bar($what, $done, $total, $unit) {      # one line that fills up; without a known total only the amount is shown
    if ([Console]::IsOutputRedirected) { return }
    if ($total -gt 0) { $part = [Math]::Min(1.0, $done / $total); $n = [int][Math]::Floor($part * 30); $t = '  {0,-12} [{1}{2}] {3,3} %' -f $what, ('#' * $n), ('-' * (30 - $n)), [int][Math]::Floor($part * 100); if ($unit) { $t += '  {0} of {1} {2}' -f $done, $total, $unit } }
    else { $t = '  {0,-12} {1} {2}' -f $what, $done, $unit }
    if ($t -ne $script:shown) { [Console]::Write("`r" + $t.PadRight([Math]::Max($script:shown.Length, $t.Length))); $script:shown = $t }
}
function BarEnd() { if ($script:shown) { [Console]::WriteLine(); $script:shown = '' } }
function Download($url, $file) {
    $q = [Net.HttpWebRequest]::Create($url); $q.UserAgent = 'LegeClo-Update'; $q.Timeout = 60000; $q.ReadWriteTimeout = 60000
    $a = $q.GetResponse()
    try {
        $size = $a.ContentLength; $in = $a.GetResponseStream(); $out = [IO.File]::Create($file); $buf = New-Object byte[] 262144; $sum = 0L
        $mb = 0; if ($size -gt 0) { $mb = [Math]::Round($size / 1MB, 1) }
        try { while (($n = $in.Read($buf, 0, $buf.Length)) -gt 0) { $out.Write($buf, 0, $n); $sum += $n; Bar 'Download' ([Math]::Round($sum / 1MB, 1)) $mb 'MB' } } finally { $out.Dispose(); $in.Dispose() }
        if ($size -gt 0 -and $sum -ne $size) { throw 'the download was cut off' }
    } finally { $a.Dispose(); BarEnd }
}
function Full($rel) { Join-Path $Root $rel }
function VersionOf($text) { [regex]::Match($text, '(?m)^STUDIO_VERSION = "(\d+\.\d+\.\d+[-\w.]*)"').Groups[1].Value }
function IsNewer($a, $b) {      # 0.1.10 is newer than 0.1.9; 1.0.0 is newer than 1.0.0-beta
    $x = [regex]::Match($a, '^(\d+\.\d+\.\d+)(.*)$'); $y = [regex]::Match($b, '^(\d+\.\d+\.\d+)(.*)$')
    if (-not $y.Success) { return $true }
    $c = ([version]$x.Groups[1].Value).CompareTo([version]$y.Groups[1].Value); if ($c -ne 0) { return ($c -gt 0) }
    $p = $x.Groups[2].Value; $q = $y.Groups[2].Value
    if ($p -eq $q) { return $false }; if (-not $p) { return $true }; if (-not $q) { return $false }
    return ([string]::CompareOrdinal($p, $q) -gt 0)
}
function BlobSha([byte[]]$data) {      # the checksum Git uses for a file
    $h = [Text.Encoding]::ASCII.GetBytes("blob $($data.Length)`0"); $s = [Security.Cryptography.SHA1]::Create()
    try { $null = $s.TransformBlock($h, 0, $h.Length, $h, 0); $null = $s.TransformFinalBlock($data, 0, $data.Length); return ([BitConverter]::ToString($s.Hash) -replace '-', '').ToLowerInvariant() } finally { $s.Dispose() }
}
function Fetch($url, $accept) {
    $c = (Invoke-WebRequest -Uri $url -UseBasicParsing -Headers @{ Accept = $accept; 'User-Agent' = 'LegeClo-Update' } -TimeoutSec 60).Content
    if ($c -is [byte[]]) { [Text.Encoding]::UTF8.GetString($c) } else { $c }
}
function FileList($commit) {      # path -> checksum of every file of a version
    $t = Fetch "$Api/git/trees/$($commit)?recursive=1" 'application/vnd.github+json'
    if ($t -notmatch '"truncated"\s*:\s*false') { throw 'the file list from GitHub is not complete' }
    $d = New-Object 'System.Collections.Generic.Dictionary[string,string]' $ci
    foreach ($m in [regex]::Matches($t, '"path"\s*:\s*"((?:[^"\\]|\\.)*)"\s*,\s*"mode"\s*:\s*"(\d+)"\s*,\s*"type"\s*:\s*"(\w+)"\s*,\s*"sha"\s*:\s*"([0-9a-f]{40})"')) {
        if ($m.Groups[3].Value -eq 'tree') { continue }
        $p = $m.Groups[1].Value
        if ($m.Groups[2].Value -notmatch '^100' -or $p -match '[\\:*?"<>|]|^/|(^|/)\.\.?(/|$)|(^|/)\.git(/|$)') { throw "file name in the list not allowed: $p" }
        $d[$p] = $m.Groups[4].Value }
    if ($d.Count -lt 100 -or -not $d.ContainsKey('programs/version.py')) { throw 'the file list from GitHub is not usable' }
    return , $d
}
function BehindLink($rel) {      # a folder that is only a link to another place is never written into
    $p = Split-Path (Full $rel)
    while ($p.Length -gt $Root.Length) { if ((Test-Path -LiteralPath $p) -and ((Get-Item -LiteralPath $p -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) { return $true }; $p = Split-Path $p }
    return $false
}
function Put($from, $to) {
    $null = [IO.Directory]::CreateDirectory((Split-Path $to))
    for ($i = 1; ; $i++) {
        try { if ([IO.File]::Exists($to)) { [IO.File]::SetAttributes($to, 'Normal') }; [IO.File]::Copy($from, $to, $true); return } catch { if ($i -ge 4) { throw }; Start-Sleep -Milliseconds 700 } }
}
function Drop($path) { if ([IO.File]::Exists($path)) { [IO.File]::SetAttributes($path, 'Normal'); [IO.File]::Delete($path) } }
function Restore() {      # back to the state before the update; can be repeated
    foreach ($line in [IO.File]::ReadAllLines($journal)) {
        $k, $rel = $line -split "`t", 2; if (-not $rel) { continue }
        if ($k -eq 'add') { Drop (Full $rel) } else { Put (Join-Path $work "old/$rel") (Full $rel) } }
    Drop $journal
}
function ClearWork() { if ([IO.Directory]::Exists($work)) { try { [IO.Directory]::Delete($work, $true) } catch { Say "Temporary files are still in $work" } } }
function RunGit { $ErrorActionPreference = 'Continue'; $o = & git -C $Root -c gc.auto=0 -c maintenance.auto=false @args 2>&1 | ForEach-Object { "$_" }; $script:code = $LASTEXITCODE; $o }

function Ask($t) { if ($Yes) { return $true }; if ($NoWait) { return $false }; return ((Read-Host "$t [Y/N]") -match '^\s*(y|j)') }
function OwnPlace($rel) { $rel -match '^(Data|Translate)/' -and $rel -notmatch '/README\.\w+$' }      # here changed files belong to the user
function Differences($list) {      # program files that are missing, empty or not as delivered
    $d = New-Object System.Collections.Generic.List[string]; $i = 0
    foreach ($rel in $list.Keys) {
        $f = Full $rel; Bar 'Checking' (++$i) $list.Count 'files'; if ($rel -eq $marker) { continue }
        if (-not [IO.File]::Exists($f)) { if (-not (BehindLink $rel)) { $d.Add("missing`t$rel") }; continue }
        $b = [IO.File]::ReadAllBytes($f); if ((BlobSha $b) -eq $list[$rel]) { continue }
        if (($b.Length -eq 0 -or -not (OwnPlace $rel)) -and -not (BehindLink $rel)) { $d.Add("different`t$rel") } }
    BarEnd; return , $d
}
function Report($d) {      # names what is wrong and asks
    $m = @($d | Where-Object { $_ -like 'missing*' }).Count; Say "Program files missing: $m, damaged or changed: $($d.Count - $m)"
    $i = 0; foreach ($x in $d) { $t = '  ' + ($x -replace "`t", ': '); if (++$i -le 10) { Say $t } else { $log.Add($t) } }; if ($i -gt 10) { Say "  ... and $($i - 10) more, see Logs\Update_log.txt" }
}

function RepairWithGit($have) {
    $d = New-Object System.Collections.Generic.List[string]
    RunGit -c core.quotepath=off diff --name-only --diff-filter=D HEAD | ForEach-Object { $d.Add("missing`t$_") }; if ($code) { throw 'Git cannot read this folder' }
    RunGit -c core.quotepath=off diff --name-only --diff-filter=MT HEAD | ForEach-Object { if ([IO.File]::Exists((Full $_)) -and (-not (OwnPlace $_) -or (Get-Item -LiteralPath (Full $_)).Length -eq 0)) { $d.Add("different`t$_") } }
    if (-not $d.Count) { return }
    Report $d; if (-not (Ask 'Restore them?')) { Say 'Left as they are.'; return }
    $keep = Join-Path $Root ("Backup_{0}_{1:yyyy-MM-dd_HHmmss}" -f $have, (Get-Date)); $n = 0
    foreach ($x in $d) { $k, $rel = $x -split "`t", 2; if ($k -eq 'different') { Put (Full $rel) (Join-Path $keep $rel); $n++ } }
    foreach ($x in $d) { $null = RunGit checkout HEAD -- ($x -split "`t", 2)[1]; if ($code) { throw 'Git could not restore a file' } }
    if ($n) { Say "Changed or damaged program files before they were replaced ($n): folder $(Split-Path $keep -Leaf)" }; $script:repaired = $d.Count
}
function UpdateWithGit($have) {
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw 'this folder was made with Git, but Git was not found on this computer' }
    $b = RunGit rev-parse --abbrev-ref HEAD; if ($b -ne 'main') { throw "the folder is on the branch $b, not on main" }
    RunGit fetch origin main | ForEach-Object { $log.Add("git: $_") }; if ($code) { throw 'GitHub cannot be reached' }
    $null = RunGit merge-base --is-ancestor HEAD FETCH_HEAD; if ($code) { throw 'this folder has commits that are not on GitHub' }
    RepairWithGit $have
    if ((RunGit rev-parse HEAD) -eq (RunGit rev-parse FETCH_HEAD)) { return }
    $own = RunGit status --porcelain --untracked-files=no; if ($own) { $own | ForEach-Object { Say "  changed: $_" }; throw 'program files were changed in this folder, nothing was overwritten' }
    RunGit -c core.longpaths=true merge --ff-only FETCH_HEAD | ForEach-Object { $log.Add("git: $_") }; if ($code) { throw 'Git could not update the folder' }
}

function UpdateWithZip($have) {
    $new = "$(Fetch "$Api/commits/main" 'application/vnd.github.sha')"; if ($new -notmatch '^[0-9a-f]{40}$') { throw 'unexpected answer from GitHub' }
    $null = [IO.Directory]::CreateDirectory($work); $zip = Join-Path $work 'new.zip'
    $old = ''; if (Test-Path -LiteralPath (Full $marker)) { $old = [IO.File]::ReadAllText((Full $marker)).Trim() }
    $there = VersionOf "$(Fetch "$Api/contents/programs/version.py?ref=$new" 'application/vnd.github.raw')"; if (-not $there) { throw 'the newest version cannot be read' }
    $was = $null; $repair = -not (IsNewer $there $have)
    if ($repair) {      # the newest version is there: only look for missing and damaged files, compared with exactly the installed state
        if ($old -match '^[0-9a-f]{40}$') { $new = $old } elseif ($there -ne $have) { return }
        $list = FileList $new; $d = Differences $list
        if (-not $d.Count) { return }
        Report $d; if (-not (Ask 'Load them again from GitHub (about 40 MB)?')) { Say 'Left as they are.'; return }
    } else { $list = FileList $new; if ($old -match '^[0-9a-f]{40}$') { $was = FileList $old } }
    Say 'Loading from GitHub (about 40 MB) ...'
    Download "$Web/archive/$new.zip" $zip
    Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
    $steps = New-Object System.Collections.Generic.List[string]; $kept = New-Object System.Collections.Generic.List[string]; $own = New-Object System.Collections.Generic.List[string]
    $seen = New-Object 'System.Collections.Generic.HashSet[string]' $ci; $ver = ''
    $z = [IO.Compression.ZipFile]::OpenRead($zip)
    try {
        foreach ($e in $z.Entries) {
            $rel = $e.FullName.Substring($e.FullName.IndexOf('/') + 1); if (-not $rel -or $rel.EndsWith('/')) { continue }
            if (-not $list.ContainsKey($rel)) { throw "unexpected file in the download: $rel" }
            $ms = New-Object IO.MemoryStream; $st = $e.Open(); try { $st.CopyTo($ms) } finally { $st.Dispose() }; $data = $ms.ToArray(); $ms.Dispose()
            if ($rel -eq $marker) { if ([Text.Encoding]::ASCII.GetString($data).Trim() -ne $new) { throw 'the download belongs to another version' } }
            elseif ((BlobSha $data) -ne $list[$rel]) { throw "the download is damaged: $rel" }
            $null = $seen.Add($rel); Bar 'Verifying' $seen.Count $list.Count 'files'
            if ($rel -eq 'programs/version.py') { $ver = VersionOf ([Text.Encoding]::UTF8.GetString($data)); if (-not $ver) { throw 'the version of the download cannot be read' }; if ($ver -ne $there -and -not $repair) { throw 'the download belongs to another version' } }
            $to = Full $rel; $exists = [IO.File]::Exists($to)
            if ([IO.Directory]::Exists($to)) { throw "there is a folder with the name of a program file: $rel" }
            if ($exists) {
                $is = BlobSha ([IO.File]::ReadAllBytes($to)); if (($is -eq $list[$rel] -and $rel -ne $marker) -or ($rel -eq $marker -and $is -eq (BlobSha $data))) { continue }
                $changed = ($rel -ne $marker) -and (Get-Item -LiteralPath $to -Force).Length -and -not ($was -and $was.ContainsKey($rel) -and $was[$rel] -eq $is)
                if ($changed -and (OwnPlace $rel)) { $kept.Add($rel); continue }
                if ($changed) { $own.Add($rel) } }
            if (BehindLink $rel) { continue }
            $s = Join-Path $work "new/$rel"; $null = [IO.Directory]::CreateDirectory((Split-Path $s)); [IO.File]::WriteAllBytes($s, $data)
            $steps.Add($(if ($exists) { "rep`t$rel" } else { "add`t$rel" })) }
    } finally { $z.Dispose(); BarEnd }
    if ($seen.Count -ne $list.Count) { throw 'the download is not complete' }
    if ($was) { foreach ($rel in $was.Keys) {
        if ($list.ContainsKey($rel) -or -not [IO.File]::Exists((Full $rel)) -or (BehindLink $rel)) { continue }
        if ((BlobSha ([IO.File]::ReadAllBytes((Full $rel)))) -eq $was[$rel]) { $steps.Add("del`t$rel") } else { $kept.Add($rel) } } }
    if ($repair) { Say "Restoring $($steps.Count) files of version $ver ..."; $script:repaired = $steps.Count } else { Say "New version $ver. Replacing $($steps.Count) files ..." }
    foreach ($x in $steps) { $k, $rel = $x -split "`t", 2; if ($k -ne 'add') { Put (Full $rel) (Join-Path $work "old/$rel") } }
    if ($own.Count) {
        $keep = Join-Path $Root ("Backup_{0}_{1:yyyy-MM-dd_HHmmss}" -f $(if ($have) { $have } else { 'unknown' }), (Get-Date)); foreach ($rel in $own) { Put (Full $rel) (Join-Path $keep $rel) }
        Say "Changed or damaged program files before they were replaced ($($own.Count)): folder $(Split-Path $keep -Leaf)" }
    [IO.File]::WriteAllLines($journal, $steps)
    try {
        $i = 0; foreach ($x in $steps) { $k, $rel = $x -split "`t", 2; if ($k -eq 'del') { Drop (Full $rel) } else { Put (Join-Path $work "new/$rel") (Full $rel) }; Bar 'Replacing' (++$i) $steps.Count 'files' }
        BarEnd
    } catch { BarEnd; $why = $_.Exception.Message; Restore; throw "a file could not be replaced, the version before is restored: $why" }
    Drop $journal
    foreach ($x in $steps) { if ($x.StartsWith("del`t")) { $p = Split-Path (Full $x.Substring(4)); while ($p.Length -gt $Root.Length -and [IO.Directory]::Exists($p) -and -not [IO.Directory]::GetFileSystemEntries($p)) { [IO.Directory]::Delete($p); $p = Split-Path $p } } }
    if ($kept.Count) { Say "Kept as you changed them: $($kept.Count) files in Data, Translate or no longer part of the program"; foreach ($rel in $kept) { $log.Add("  kept: $rel") } }
}

function MoveFolder($from, $to) {      # Windows refuses while any program uses something in the folder, often only for seconds (virus scanner after an update): try for a while
    for ($i = 1; ; $i++) { try { [IO.Directory]::Move($from, $to); return '' } catch { $e = $_.Exception; while ($e.InnerException) { $e = $e.InnerException }; if ($i -ge 15) { return $e.Message }; Start-Sleep -Milliseconds 1500 } }
}
function UsedBy($folder) {      # programs that run from the folder or were started with it, and editors and Git programs that like to keep folders open
    try {
        $all = @(Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object { $_.ProcessId -ne $PID })
        $in = @($all | Where-Object { "$($_.ExecutablePath) $($_.CommandLine)".IndexOf($folder, [StringComparison]::OrdinalIgnoreCase) -ge 0 } | ForEach-Object { "$($_.Name) ($($_.ProcessId))" })
        $may = @($all | Where-Object { $_.Name -match '^(Code|GitHubDesktop|devenv|pycharm64|adb|git|legeclo_player)\.exe$' } | ForEach-Object { $_.Name } | Sort-Object -Unique)
        if ($in.Count) { "Used by: $($in -join ', ')" } elseif ($may.Count) { "No program from this folder is running. Running programs that can hold a folder: $($may -join ', ')" } else { 'No program was found that uses it.' }
    } catch { 'The programs that use it could not be looked up.' }
}

function RenameFolder($ver) {      # only a folder named LegeClo-Studio-<version> gets the new version in its name; shortcuts and saved folders follow
    $name = Split-Path $Root -Leaf; $to = "LegeClo-Studio-$ver"
    if ($name -notmatch '^LegeClo-Studio-\d+\.\d+\.\d+' -or -not $Base) { return }
    if ($name -ne $to) {
        if (Test-Path -LiteralPath (Join-Path $Base $to)) { Say "The folder keeps its name, there is already a folder $to"; return }
        Say 'Renaming the folder ...'; $why = MoveFolder $Root (Join-Path $Base $to)
        if ($why) { Say "The folder keeps its name, Windows refused to rename it: $why"; Say (UsedBy $Root); Say 'LegeClo works all the same. The next start of Update.bat tries it again.'; return }
        $script:Root = Join-Path $Base $to; Say "The folder is now called $to" }
    $rx = [regex]::new(([regex]::Escape($Base.TrimEnd('\', '/')) -replace '\\\\|/', '[\\/]+') + '(?<a>[\\/]+)(?<n>LegeClo-Studio-\d+\.\d+\.\d+[^\\/"<>|:*?;,\r\n]*)', 'IgnoreCase')
    $fix = [System.Text.RegularExpressions.MatchEvaluator] { param($m) $n = $m.Groups['n']; if (($n.Value.TrimEnd() -eq $to) -or (Test-Path -LiteralPath (Join-Path $Base $n.Value.TrimEnd()))) { $m.Value } else { $m.Value.Substring(0, $n.Index - $m.Index) + $to } }
    try {
        $sh = New-Object -ComObject WScript.Shell
        $dirs = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('StartMenu'), $(if ($env:APPDATA) { Join-Path $env:APPDATA 'Microsoft\Internet Explorer\Quick Launch' })) | Where-Object { $_ -and (Test-Path -LiteralPath $_) }
        $links = @($dirs | ForEach-Object { Get-ChildItem -LiteralPath $_ -Filter *.lnk -File -Recurse -ErrorAction SilentlyContinue }) + @(@($Base, $Root) | ForEach-Object { Get-ChildItem -LiteralPath $_ -Filter *.lnk -File -ErrorAction SilentlyContinue })
        foreach ($f in $links) {
            try {
                $l = $sh.CreateShortcut($f.FullName); $changed = $false
                foreach ($k in 'TargetPath', 'Arguments', 'WorkingDirectory', 'IconLocation') { $a = [string]$l.$k; $c = $rx.Replace($a, $fix); if ($c -cne $a) { $l.$k = $c; $changed = $true } }
                if ($changed) { $l.Save(); Say "Shortcut adjusted: $($f.Name)" }
            } catch { $log.Add("shortcut not adjusted: $($f.Name): $($_.Exception.Message)") } }
    } catch { $log.Add("shortcuts not checked: $($_.Exception.Message)") }
    try {
        foreach ($app in 'WatchRender', 'Studio', 'Translate') {
            $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("Software\LegeClo\$app", $true); if (-not $key) { continue }
            foreach ($n in $key.GetValueNames()) { if ($key.GetValueKind($n) -ne 'String') { continue }; $a = [string]$key.GetValue($n); $c = $rx.Replace($a, $fix); if ($c -cne $a) { $key.SetValue($n, $c); $log.Add("setting adjusted: $app, $n") } }
            $key.Close() }
    } catch { $log.Add("settings not checked: $($_.Exception.Message)") }
    try {
        $cfg = Full 'config.json'
        if (Test-Path -LiteralPath $cfg) { $a = [IO.File]::ReadAllText($cfg); $c = $rx.Replace($a, $fix); if ($c -cne $a) { [IO.File]::WriteAllText($cfg, $c, (New-Object Text.UTF8Encoding($false))); $log.Add('config.json adjusted') } }
    } catch { $log.Add("config.json not checked: $($_.Exception.Message)") }
}

$result = 1; $repaired = 0
try {
    try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch { }
    Say "LegeClo update  $(Get-Date -Format 'yyyy-MM-dd HH:mm')"; Say "Folder: $Root"
    if (-not (Test-Path -LiteralPath (Full 'programs/update.ps1'))) { throw 'this is not a folder of LegeClo Studio' }
    $open = @(); try { $open = @(Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -match 'programs[\\/]+\w+\.py' }) } catch { }
    if ($open.Count) { throw 'LegeClo is still running. Close Studio, Watch and Translate and start Update.bat again' }
    if ([IO.File]::Exists($journal)) { Say 'The last update was interrupted. Restoring the version before it ...'; Restore }
    $have = ''; if ([IO.File]::Exists((Full 'programs/version.py'))) { $have = VersionOf ([IO.File]::ReadAllText((Full 'programs/version.py'))) }; Say "Installed version: $(if ($have) { $have } else { 'cannot be read, everything is loaded again' })"
    if (Test-Path -LiteralPath (Full '.git')) { UpdateWithGit $have } else { UpdateWithZip $have }
    $now = VersionOf ([IO.File]::ReadAllText((Full 'programs/version.py')))
    ClearWork; RenameFolder $now
    if ($now -eq $have) { if ($repaired) { Say "Repaired: $repaired files." }; Say "You already have the newest version ($have)." } else { Say ''; Say "Done: $(if ($have) { "$have -> " })$now"; Say "What is new: CHANGELOG_$now.md" }
    $result = 0
} catch {
    BarEnd; Say ''; Say "Nothing was updated: $($_.Exception.Message)"
    if (-not [IO.File]::Exists($journal)) { ClearWork } else { Say 'Restoring is not finished. Start Update.bat again before you start LegeClo.' }
}
try { $null = [IO.Directory]::CreateDirectory((Full 'Logs')); [IO.File]::WriteAllLines((Full 'Logs/Update_log.txt'), $log) } catch { }
if (-not $NoWait) { Write-Host ''; $null = Read-Host 'Press Enter to close'; if ($PSCommandPath -like '*LegeClo_Update_*') { Remove-Item -LiteralPath $PSCommandPath -ErrorAction SilentlyContinue } }
exit $result
