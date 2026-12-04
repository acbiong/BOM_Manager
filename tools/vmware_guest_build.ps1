# One-shot Windows desktop worker. No credentials, service or file watcher.
$ErrorActionPreference = 'Stop'
$share = Split-Path -Parent $MyInvocation.MyCommand.Path
$request = Get-Content -LiteralPath (Join-Path $share 'request.json') -Raw | ConvertFrom-Json
$job = Join-Path $share $request.job
$localBase = Join-Path $env:LOCALAPPDATA 'BOMBuild'
$work = Join-Path $localBase ('runs\' + $request.job)
$status = @{job=$request.job; commit=$request.commit; version=$request.version; state='running'}
function Write-Status {
    $temp = Join-Path $job 'status.tmp'
    $status | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $temp -Encoding UTF8
    Move-Item -LiteralPath $temp -Destination (Join-Path $job 'status.json') -Force
}
function Checked([string]$program, [string[]]$arguments) {
    & $program @arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE): $program" }
}
# A second hotkey press must never start concurrent workers.
$mutex = New-Object System.Threading.Mutex($false, 'Local\BOMWindowsBuild')
if (!$mutex.WaitOne(0)) { exit 2 }
if (Test-Path -LiteralPath (Join-Path $job 'status.json')) { $mutex.ReleaseMutex(); exit 2 }
Write-Status
Start-Transcript -Path (Join-Path $job 'guest.log') -Force
try {
    New-Item -ItemType Directory -Path $work -Force | Out-Null
    Expand-Archive -LiteralPath (Join-Path $job 'source.zip') -DestinationPath $work
    $env:PATH = "$env:ProgramFiles\Git\cmd;" + $env:PATH
    Set-Location $work
    $head = (& git rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0 -or $head -ne $request.commit) { throw 'Source commit mismatch' }
    if ((Get-Content VERSION -Raw).Trim() -ne $request.version) { throw 'Source version mismatch' }
    $python = Join-Path $localBase 'venv\Scripts\python.exe'
    if (!(Test-Path -LiteralPath $python)) {
        Checked 'py.exe' @('-3.12','-m','venv',(Join-Path $localBase 'venv'))
    }
    Checked $python @('-c','import sys; assert sys.version_info[:2]==(3,12) and sys.maxsize>2**32')
    $env:PYTHONUTF8='1'
    $env:BOM_PYTHON=$python
    Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
    Checked $python @('-m','pip','install','-r','requirements.txt')
    Checked $python @('tools/build_windows.py')
    $exe = @(Get-ChildItem -LiteralPath (Join-Path $work 'package') -Filter '*.exe')
    if ($exe.Count -ne 1) { throw 'Expected exactly one Windows EXE' }
    $reportPath = Join-Path $work ('test_reports\'+$exe[0].BaseName+'_smoke.json')
    $report = Get-Content -LiteralPath $reportPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if (!$report.passed -or $report.version -ne $request.version) { throw 'EXE smoke/version failed' }
    $hash = (Get-FileHash -LiteralPath $exe[0].FullName -Algorithm SHA256).Hash.ToLower()
    $expected = (Get-Content -LiteralPath ($exe[0].FullName+'.sha256') -Raw).Split(' ')[0].Trim()
    if ($hash -ne $expected) { throw 'EXE checksum mismatch' }
    New-Item -ItemType Directory -Path (Join-Path $job 'package') -Force | Out-Null
    Copy-Item -Path (Join-Path $work 'package\*') -Destination (Join-Path $job 'package')
    $status.state='success';$status.exe=$exe[0].Name;$status.sha256=$hash
} catch {
    $status.state='failed';$status.error=$_.Exception.ToString()
    Write-Host $status.error
} finally {
    if (Test-Path -LiteralPath (Join-Path $work 'test_reports')) {
        Copy-Item -LiteralPath (Join-Path $work 'test_reports') -Destination $job -Recurse -Force
    }
    $status.local_work=$work
    Write-Status
    Stop-Transcript
    $mutex.ReleaseMutex();$mutex.Dispose()
}
if ($status.state -ne 'success') { exit 1 }
