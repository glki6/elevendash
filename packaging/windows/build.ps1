# Builds "Eleven Dashboard" for Windows: a folder with Eleven Dashboard.exe in it, zipped.
# Run from the repository with a Python that has elevendash and PyInstaller installed (a venv; see release.yml):
#   powershell -File packaging\windows\build.ps1
# Then it checks the build: the demo builds a dashboard, and the app answers on this computer.
# Everything it writes stays in packaging\windows\out (ignored by git).
$ErrorActionPreference = 'Stop'
$name = 'Eleven Dashboard'
$out = Join-Path $PSScriptRoot 'out'
Remove-Item -Recurse -Force $out -ErrorAction SilentlyContinue
python -m PyInstaller --noconfirm --clean --windowed --name $name `
    --collect-submodules elevendash --collect-data elevendash --collect-submodules pypdf `
    --workpath "$out\work" --specpath "$out\work" --distpath "$out\dist" `
    (Join-Path $PSScriptRoot 'entry.py')
if ($LASTEXITCODE) { throw 'PyInstaller failed' }
$exe = Join-Path "$out\dist\$name" "$name.exe"

# The licences go with the app: elevendash's, the third-party notices, and pypdf's licence file as pypdf ships it
$dist = "$out\dist\$name"
$repo = Split-Path (Split-Path $PSScriptRoot)
Copy-Item (Join-Path $repo 'LICENSE'), (Join-Path $repo 'THIRD_PARTY_NOTICES.md') $dist
$lic = python -c "import importlib.metadata as m; d = m.distribution('pypdf'); print(next(d.locate_file(f) for f in d.files if f.name.upper().startswith('LICENSE')))"
if ($LASTEXITCODE -or -not $lic -or -not (Test-Path $lic)) { throw 'pypdf or its licence file is not installed' }
Copy-Item $lic (Join-Path $dist 'LICENSE-pypdf.txt')

# 1. The command line inside the exe: the demo writes a whole dashboard (every module and the page files are in).
$t = Join-Path $out 'check'
$p = Start-Process $exe -ArgumentList 'demo', "`"$t\demo`"" -PassThru -Wait
if ($p.ExitCode -or -not (Test-Path "$t\demo\site\index.html")) { throw "the demo did not build (exit $($p.ExitCode))" }
# pypdf is in, so a coaching book added as PDF can be read: the report for a bug says so
$p = Start-Process $exe -ArgumentList '--dir', "`"$t\demo`"", 'diagnose', '--quick' -PassThru -Wait
$report = Join-Path $t 'demo\diagnose\elevendash-diagnose.txt'
if ($p.ExitCode -or -not (Test-Path $report) -or -not (Select-String -Path $report -SimpleMatch 'PDF reading available' -Quiet)) {
    throw 'PDF books cannot be read: pypdf is not in the build'
}

# 2. The app: it starts, answers on this computer only, and serves the dashboard with its bar.
$p = Start-Process $exe -ArgumentList '--dir', "`"$t\demo`"", 'app', '--no-browser', '--port', '8799' -PassThru
try {
    $ok = $false
    foreach ($i in 1..60) {
        Start-Sleep -Milliseconds 500
        try {
            $r = Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8799/ -TimeoutSec 5
            $ok = $r.Content.Contains('id="ed-app"')
            break
        } catch { }
    }
    if (-not $ok) { throw 'the app did not answer' }
} finally {
    Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
}

$zip = Join-Path $out 'Eleven-Dashboard-windows.zip'
Compress-Archive -Path "$out\dist\$name" -DestinationPath $zip -Force
Write-Output "Built and checked: $zip ($([math]::Round((Get-Item $zip).Length / 1MB, 1)) MB)"
