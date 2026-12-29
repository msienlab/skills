@echo off
setlocal DisableDelayedExpansion
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "BP_EXE="
set "BP_FLAGS="
if defined BROWSER_PILOT_PYTHON (
    set "BP_CANDIDATE=%BROWSER_PILOT_PYTHON%"
    call :probe
    if defined BP_EXE goto run
)
set "BP_NAMES=python3.13.exe python3.12.exe python3.11.exe python3.exe python.exe"
if defined USERPROFILE for %%N in (%BP_NAMES%) do (
    set "BP_CANDIDATE=%USERPROFILE%\.local\bin\%%N"
    call :probe
    if defined BP_EXE goto run
)
for %%N in (%BP_NAMES% py.exe) do (
    if /i "%%N"=="py.exe" set "BP_FLAGS=-3"
    for /f "delims=" %%P in ('%SystemRoot%\System32\where.exe $PATH:%%N 2^>nul') do (
        if /i not "%%~dpP"=="%CD%\" (
            set "BP_CANDIDATE=%%P"
            call :probe
            if defined BP_EXE goto run
        )
    )
)
goto missing

:probe
if not exist "%BP_CANDIDATE%" exit /b 1
if /i not "%BP_CANDIDATE:\WindowsApps\=%"=="%BP_CANDIDATE%" exit /b 1
"%BP_CANDIDATE%" %BP_FLAGS% -B -E -S -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if "%errorlevel%"=="0" set "BP_EXE=%BP_CANDIDATE%"
exit /b

:run
"%BP_EXE%" %BP_FLAGS% -B "%~dp0doctor.py" %*
if errorlevel 9009 goto missing
exit /b %errorlevel%
:missing
if not "%~1"=="doctor" goto missing_text
set "BP_HOST=auto"
set "BP_MODE=all"
set "BP_JSON="
:missing_args
shift
if [%1]==[] goto missing_report
if "%~1"=="--json" set "BP_JSON=1"
for %%H in (auto codex antigravity) do (
    if "%~1"=="--host" if "%~2"=="%%H" set "BP_HOST=%%H"
    if "%~1"=="--host=%%H" set "BP_HOST=%%H"
)
for %%M in (all demo test) do (
    if "%~1"=="--mode" if "%~2"=="%%M" set "BP_MODE=%%M"
    if "%~1"=="--mode=%%M" set "BP_MODE=%%M"
)
goto missing_args

:missing_report
if not defined BP_JSON goto missing_text
echo {"schema_version":1,"host":"%BP_HOST%","mode":"%BP_MODE%","status":"NOT_INSTALLED","runtime_verified":false,"checks":[{"id":"python","status":"NOT_INSTALLED","required":true,"message":"Python 3.11+ required."}],"next_actions":["Set BROWSER_PILOT_PYTHON to a Python 3.11+ executable."],"duration_ms":0}
exit /b 3

:missing_text
echo Python 3.11+ required. Set BROWSER_PILOT_PYTHON. 1>&2
exit /b 3
