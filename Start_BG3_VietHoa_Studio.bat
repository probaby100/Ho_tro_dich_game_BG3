@echo off
chcp 65001 >nul
setlocal EnableExtensions
title BG3 Viet Hoa Studio

pushd "%~dp0"
if not errorlevel 1 goto :INIT_ENV
echo [LOI] Khong truy cap duoc thu muc ung dung: %~dp0
pause
exit /b 1

:INIT_ENV
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PYTHONDONTWRITEBYTECODE=1"
set "BG3_APP_ROOT=%CD%"
set "BG3_BAT_FILE=%~f0"
if not defined BG3_PORT set "BG3_PORT=8765"
set "BG3_URL=http://127.0.0.1:%BG3_PORT%"
set "BG3_LOG=%CD%\data\startup_error.log"

REM === 0. Check if BG3 Viet Hoa Studio is already running on port ===
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { $r = Invoke-WebRequest -Uri '%BG3_URL%/api/health' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>&1
if errorlevel 1 goto :DETECT_PYTHON
echo [OK] BG3 Viet Hoa Studio dang chay san tai %BG3_URL%. Dang mo cua so...
if not defined BG3_NO_BROWSER call :RUN_PS_HELPER openbrowser
popd
exit /b 0

:DETECT_PYTHON
REM === 1. Detect working Python runtime: Tier 1 Portable -> Unblock retry -> Tier 2 .venv ===
set "PY_EXE="
set "PY_TEST=import fastapi, uvicorn, pydantic, httpx, PIL, lz4.block, zstandard, openpyxl, python_multipart"

if not exist "runtime\python\python.exe" goto :CHECK_VENV
"runtime\python\python.exe" -c "%PY_TEST%" >nul 2>&1
if not errorlevel 1 set "PY_EXE=runtime\python\python.exe"
if defined PY_EXE goto :HAVE_PYTHON

REM Retry once after removing Windows SmartScreen Zone.Identifier on freshly extracted .zip files
echo [THONG BAO] Dang go chan tep tai tu mang cho runtime\python...
call :RUN_PS_HELPER unblock
"runtime\python\python.exe" -c "%PY_TEST%" >nul 2>&1
if not errorlevel 1 set "PY_EXE=runtime\python\python.exe"
if defined PY_EXE goto :HAVE_PYTHON

:CHECK_VENV
if not exist ".venv\Scripts\python.exe" goto :AUTO_SETUP
".venv\Scripts\python.exe" -c "%PY_TEST%" >nul 2>&1
if not errorlevel 1 set "PY_EXE=.venv\Scripts\python.exe"
if defined PY_EXE goto :HAVE_PYTHON

:AUTO_SETUP
REM === 2. Tier 3: Auto-setup Portable Python 3.12 if runtime\python\ is missing ===
echo ====================================================================
echo  KHOI TAO MOI TRUONG CHAY PORTABLE - Chi can chay 1 lan duy nhat!
echo  Khong tim thay Python hop le hoac .venv duoc chep tu may khac.
echo  He thong se tu dong tai Python 3.12 Portable + thu vien vao runtime\python\
echo  Yeu cau ket noi Internet, mat khoang 30-90 giay...
echo ====================================================================
echo.
call :RUN_PS_HELPER setup
if not errorlevel 1 goto :VERIFY_AFTER_SETUP
echo.
echo [LOI] Khong the tu dong cai dat moi truong Python Portable.
echo Vui long kiem tra ket noi mang hoac xem chi tiet loi phia tren.
echo Neu mang bi chan, ban chi can giai nen goi Patch co san runtime\python\ de chay offline.
pause
popd
exit /b 1

:VERIFY_AFTER_SETUP
if not exist "runtime\python\python.exe" goto :NO_PYTHON_ERR
"runtime\python\python.exe" -c "%PY_TEST%" >nul 2>&1
if not errorlevel 1 set "PY_EXE=runtime\python\python.exe"
if defined PY_EXE goto :HAVE_PYTHON

:NO_PYTHON_ERR
echo [LOI] Khong tim thay moi truong Python hop le sau khi khoi tao.
pause
popd
exit /b 1

:HAVE_PYTHON
REM === 3. Self-heal stale machine paths inside data\studio.sqlite ===
if not exist "data\studio.sqlite" goto :START_SERVER
"%PY_EXE%" -c "import os, sqlite3; db=os.path.join('data','studio.sqlite'); c=sqlite3.connect(db); [c.execute('UPDATE project_meta SET value=? WHERE key=?',('',k)) for k,v in c.execute('SELECT key,value FROM project_meta WHERE key IN (?,?)',('release_dir','game_data_dir')).fetchall() if v and not os.path.isdir(v)]; c.commit(); c.close()" >nul 2>&1

:START_SERVER
echo ====================================================================
echo  BG3 VIET HOA STUDIO - Cong cu Dich thuat Cong dong - %BG3_URL%
echo  Runtime: %PY_EXE%
echo  Che do CHI DOC Read-Only - Khong bao gio ghi de thu muc game goc!
echo  Nhan Ctrl+C hoac dong cua so nay de tat may chu cuc bo an toan.
echo ====================================================================
echo.

REM === 4. Wait for /api/health in background, then open Edge/Chrome/default browser ===
if not defined BG3_NO_BROWSER start "" /b powershell -NoProfile -ExecutionPolicy Bypass -Command "$c=[IO.File]::ReadAllText($env:BG3_BAT_FILE,[Text.Encoding]::UTF8); $m=':: ===PS_HELPER'+'_START==='; $i=$c.LastIndexOf($m); if($i -ge 0){ $tmp=Join-Path $env:TEMP ('bg3_vh_browser_'+$PID+'.ps1'); [IO.File]::WriteAllText($tmp,$c.Substring($i+$m.Length),[Text.Encoding]::UTF8); & $tmp -Mode 'openbrowser'; Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue }"

REM === 5. Start FastAPI backend ===
if exist "backend\run_server.py" goto :RUN_ENTRYPOINT
"%PY_EXE%" -m uvicorn backend.main:app --host 127.0.0.1 --port %BG3_PORT% --log-level warning
set "EXIT_CODE=%ERRORLEVEL%"
goto :AFTER_SERVER

:RUN_ENTRYPOINT
"%PY_EXE%" -m backend.run_server
set "EXIT_CODE=%ERRORLEVEL%"

:AFTER_SERVER
if "%EXIT_CODE%"=="0" goto :CLEAN_EXIT
echo.
echo ====================================================================
echo [LOI] May chu BG3 Viet Hoa Studio da dung dot ngot - Ma loi: %EXIT_CODE%
echo Chi tiet loi tai: data\startup_error.log
echo ====================================================================
if not exist "data" mkdir "data"
if not exist "%BG3_LOG%" "%PY_EXE%" -c "import traceback; import backend.main" > "%BG3_LOG%" 2>&1
if exist "%BG3_LOG%" type "%BG3_LOG%"
echo.
echo Goi y khac phuc:
echo  1. Kiem tra xem phan mem diet virus co chan runtime\python\python.exe khong.
echo  2. Kiem tra xem cong %BG3_PORT% co bi chiem boi phan mem khac khong.
echo  3. Gui anh chup cua so nay hoac tep data\startup_error.log de duoc ho tro.
pause

:CLEAN_EXIT
popd
exit /b %EXIT_CODE%

:RUN_PS_HELPER
powershell -NoProfile -ExecutionPolicy Bypass -Command "$c=[IO.File]::ReadAllText($env:BG3_BAT_FILE,[Text.Encoding]::UTF8); $m=':: ===PS_HELPER'+'_START==='; $i=$c.LastIndexOf($m); if($i -lt 0){ exit 2 }; $tmp=Join-Path $env:TEMP ('bg3_vh_helper_'+$PID+'.ps1'); [IO.File]::WriteAllText($tmp,$c.Substring($i+$m.Length),[Text.Encoding]::UTF8); try { & $tmp -Mode '%~1'; exit $LASTEXITCODE } finally { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue }"
exit /b %ERRORLEVEL%

:: ===PS_HELPER_START===
param(
    [string]$Mode = "setup"
)

$ErrorActionPreference = "Stop"
$appRoot = $env:BG3_APP_ROOT
if (-not $appRoot) { $appRoot = (Get-Location).Path }
$url = if ($env:BG3_URL) { $env:BG3_URL } else { "http://127.0.0.1:8765" }

function Invoke-UnblockProject {
    param([string]$RootPath)
    try {
        Get-ChildItem -LiteralPath $RootPath -File -ErrorAction SilentlyContinue | Unblock-File -ErrorAction SilentlyContinue
        foreach ($sub in @("runtime", "tools", "backend")) {
            $p = Join-Path $RootPath $sub
            if (Test-Path -LiteralPath $p) {
                Get-ChildItem -LiteralPath $p -Recurse -File -ErrorAction SilentlyContinue | Unblock-File -ErrorAction SilentlyContinue
            }
        }
    } catch {}
}

function Open-StudioBrowser {
    param([string]$TargetUrl)
    $ready = $false
    for ($i = 0; $i -lt 100; $i++) {
        try {
            $resp = Invoke-WebRequest -Uri "$TargetUrl/api/health" -UseBasicParsing -TimeoutSec 2
            if ($resp.StatusCode -eq 200) {
                $ready = $true
                break
            }
        } catch {
            Start-Sleep -Milliseconds 300
        }
    }
    if (-not $ready) { return }

    $browserCandidates = @(
        "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
        "${env:ProgramFiles}\Microsoft\Edge\Application\msedge.exe",
        "${env:ProgramFiles}\Google\Chrome\Application\chrome.exe",
        "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
        "${env:LOCALAPPDATA}\Google\Chrome\Application\chrome.exe"
    )
    foreach ($exe in $browserCandidates) {
        if ($exe -and (Test-Path -LiteralPath $exe)) {
            Start-Process -FilePath $exe -ArgumentList @("--app=$TargetUrl", "--window-size=1440,900", "--disable-features=Translate,TranslateUI")
            return
        }
    }
    Start-Process $TargetUrl
}

if ($Mode -eq "unblock") {
    Invoke-UnblockProject -RootPath $appRoot
    exit 0
}

if ($Mode -eq "openbrowser") {
    Open-StudioBrowser -TargetUrl $url
    exit 0
}

if ($Mode -eq "setup") {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $ProgressPreference = "SilentlyContinue"

    Write-Host "[1/5] Go chan bao mat Windows (Unblock) cho cac tep trong du an..."
    Invoke-UnblockProject -RootPath $appRoot

    $runtimeDir = Join-Path $appRoot "runtime\python"
    $pyExe = Join-Path $runtimeDir "python.exe"
    $tmpDir = Join-Path $env:TEMP ("bg3_vh_setup_" + [guid]::NewGuid().ToString("N").Substring(0, 8))
    New-Item -ItemType Directory -Path $tmpDir -Force | Out-Null

    try {
        if (Test-Path -LiteralPath $runtimeDir) {
            Remove-Item -LiteralPath $runtimeDir -Recurse -Force
        }
        New-Item -ItemType Directory -Path $runtimeDir -Force | Out-Null

        $pyZip = Join-Path $tmpDir "python-3.12.9-embed-amd64.zip"
        Write-Host "[2/5] Dang tai Python 3.12.9 Portable (~10.6 MB) tu python.org..."
        Invoke-WebRequest -Uri "https://www.python.org/ftp/python/3.12.9/python-3.12.9-embed-amd64.zip" -OutFile $pyZip -UseBasicParsing
        Expand-Archive -LiteralPath $pyZip -DestinationPath $runtimeDir -Force

        $pthPath = Join-Path $runtimeDir "python312._pth"
        $pthLines = @(
            "python312.zip",
            ".",
            "Lib\site-packages",
            "..\..",
            "import site"
        )
        [IO.File]::WriteAllLines($pthPath, $pthLines, [Text.Encoding]::ASCII)

        $sitePkgs = Join-Path $runtimeDir "Lib\site-packages"
        New-Item -ItemType Directory -Path $sitePkgs -Force | Out-Null

        $getPip = Join-Path $tmpDir "get-pip.py"
        Write-Host "[3/5] Dang cai dat trinh quan ly goi pip vao moi truong Portable..."
        Invoke-WebRequest -Uri "https://bootstrap.pypa.io/get-pip.py" -OutFile $getPip -UseBasicParsing
        & $pyExe $getPip --no-warn-script-location
        if ($LASTEXITCODE -ne 0) { throw "Cai dat pip that bai (exit=$LASTEXITCODE)" }

        Write-Host "[4/5] Dang cai dat cac thu vien can thiet (FastAPI, Uvicorn, Pillow, LZ4, Zstd, HTTPX)..."
        $reqFile = Join-Path $appRoot "requirements.txt"
        if (Test-Path -LiteralPath $reqFile) {
            & $pyExe -m pip install --prefer-binary --no-warn-script-location --disable-pip-version-check -r $reqFile
        } else {
            $pkgs = @(
                "fastapi>=0.115.0",
                "uvicorn>=0.30.0",
                "pydantic>=2.7.0",
                "python-multipart>=0.0.9",
                "httpx>=0.27.0",
                "pillow>=10.0.0",
                "lz4>=4.3.0",
                "zstandard>=0.22.0",
                "openpyxl>=3.1.0"
            )
            & $pyExe -m pip install --prefer-binary --no-warn-script-location --disable-pip-version-check @pkgs
        }
        if ($LASTEXITCODE -ne 0) { throw "Cai dat thu vien Python that bai (exit=$LASTEXITCODE)" }

        Write-Host "[5/5] Dang kiem tra moi truong Portable..."
        & $pyExe -c "import fastapi, uvicorn, pydantic, httpx, PIL, lz4.block, zstandard, openpyxl, python_multipart; print('OK - Portable Python 3.12 san sang!')"
        if ($LASTEXITCODE -ne 0) { throw "Kiem tra import thu vien that bai!" }

        $scriptsDir = Join-Path $runtimeDir "Scripts"
        if (Test-Path -LiteralPath $scriptsDir) {
            Remove-Item -LiteralPath $scriptsDir -Recurse -Force -ErrorAction SilentlyContinue
        }

        Write-Host "[THANH CONG] Da cai dat xong moi truong Portable tai: $runtimeDir"
        exit 0
    } catch {
        Write-Host "[LOI SETUP] $($_.Exception.Message)" -ForegroundColor Red
        exit 1
    } finally {
        Remove-Item -LiteralPath $tmpDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
