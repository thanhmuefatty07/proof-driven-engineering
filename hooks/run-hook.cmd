:; [ $# -ge 1 ] || { printf '%s\n' "run-hook.cmd: missing hook name" >&2; exit 1; }
:; HOOK_NAME="$1"; shift
:; case "$HOOK_NAME" in ""|*/*|*\\*|*..*) printf '%s\n' "run-hook.cmd: invalid hook name" >&2; exit 1 ;; esac
:; case "$0" in */*) SCRIPT_DIR="${0%/*}" ;; *\\*) SCRIPT_DIR="${0%\\*}" ;; *) SCRIPT_DIR="." ;; esac
:; [ -f "${SCRIPT_DIR}/${HOOK_NAME}" ] || { printf '%s\n' "run-hook.cmd: hook not found" >&2; exit 1; }
:; if [ -x /bin/sh ]; then SH_BIN="/bin/sh"; elif command -v sh >/dev/null 2>&1; then SH_BIN="sh"; elif command -v bash >/dev/null 2>&1; then SH_BIN="bash"; else exit 0; fi
:; exec "$SH_BIN" "${SCRIPT_DIR}/${HOOK_NAME}" "$@"
@echo off
setlocal EnableExtensions
set "HOOK_NAME=%~1"
if "%HOOK_NAME%"=="" (
    echo run-hook.cmd: missing hook name >&2
    exit /b 1
)
if not "%HOOK_NAME:..=%"=="%HOOK_NAME%" (
    echo run-hook.cmd: invalid hook name >&2
    exit /b 1
)
if not "%HOOK_NAME:/=%"=="%HOOK_NAME%" (
    echo run-hook.cmd: invalid hook name >&2
    exit /b 1
)
if not "%HOOK_NAME:\=%"=="%HOOK_NAME%" (
    echo run-hook.cmd: invalid hook name >&2
    exit /b 1
)
set "HOOK_DIR=%~dp0"
if not exist "%HOOK_DIR%%HOOK_NAME%" (
    echo run-hook.cmd: hook not found >&2
    exit /b 1
)
set "SH_EXE="
if exist "C:\Program Files\Git\bin\sh.exe" set "SH_EXE=C:\Program Files\Git\bin\sh.exe"
if not defined SH_EXE if exist "C:\Program Files\Git\bin\bash.exe" set "SH_EXE=C:\Program Files\Git\bin\bash.exe"
if not defined SH_EXE if exist "C:\Program Files (x86)\Git\bin\sh.exe" set "SH_EXE=C:\Program Files (x86)\Git\bin\sh.exe"
if not defined SH_EXE if defined LOCALAPPDATA if exist "%LOCALAPPDATA%\Programs\Git\bin\sh.exe" set "SH_EXE=%LOCALAPPDATA%\Programs\Git\bin\sh.exe"
if not defined SH_EXE if defined SystemRoot for /f "delims=" %%B in ('"%SystemRoot%\System32\where.exe" $PATH:bash 2^>nul') do if not defined SH_EXE if not "%%~xB"=="" if /i not "%%~dpB"=="%SystemRoot%\System32\" if /i not "%%~dpB"=="%SystemRoot%\Sysnative\" if /i not "%%~dpB"=="%LOCALAPPDATA%\Microsoft\WindowsApps\" set "SH_EXE=%%B"
if not defined SH_EXE exit /b 0
"%SH_EXE%" "%HOOK_DIR%%HOOK_NAME%" %2 %3 %4 %5 %6 %7 %8 %9
exit /b %ERRORLEVEL%
