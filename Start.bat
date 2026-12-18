@echo off
setlocal
cd /d "%~dp0" || goto fail
set "PYTHONUTF8=1"
set "PYTHONNOUSERSITE=1"
set "PYTHONPATH="
set "PYTHONHOME="
if not exist requirements.txt (
  echo requirements.txt was not found. Run Start.bat from the project root.
  goto fail
)
if not exist .venv (
  call :create_venv
  if errorlevel 1 (
    echo Could not create .venv. Check folder permissions and Python installation.
    goto fail
  )
)
.venv\Scripts\python -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)"
if not "%errorlevel%"=="0" (
  echo A working Python 3.11+ is required in .venv. Rename .venv and run Start.bat again.
  goto fail
)
rem A checkout with only comments in requirements.txt needs no dependency helper.
.venv\Scripts\python -c "if any(line.partition('#')[0].strip() for line in open('requirements.txt', encoding='utf-8-sig')): from source_dependencies import main; main()"
if not "%errorlevel%"=="0" (
  echo Check pip in .venv and package access. For offline use check PIP_NO_INDEX and PIP_FIND_LINKS. Run Start.bat again.
  goto fail
)
.venv\Scripts\python -m proxy_workbench %*
if errorlevel 1 goto fail
exit /b 0
:fail
echo Proxy Workbench could not start.
if "%PROXY_WORKBENCH_PAUSE_ON_ERROR%"=="1" pause
exit /b 1

:create_venv
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)" >nul 2>nul
if not errorlevel 1 (
  py -3 -m venv .venv
  exit /b
)
python -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)" >nul 2>nul
if not errorlevel 1 (
  python -m venv .venv
  exit /b
)
echo Python 3.11+ is required. Install Python and add it to PATH.
exit /b 1
