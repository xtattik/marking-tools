@echo off
setlocal
cd /d "%~dp0"

rem Builds release\rubric-tool-suite-<version>.zip for teachers.
rem Optional second argument: a folder of rubric library .json files to ship inside the tool,
rem so it works on first open (needs Python). Without it, teachers press Update rubrics.
rem   make_release.bat v1.0 "C:\Shared\Rubrics"

if "%~1"=="" (
  echo Usage: make_release.bat v1.0 [rubric library folder]
  exit /b 1
)
set "VERSION=%~1"
set "TAR=%SystemRoot%\System32\tar.exe"
set "OUT=release\rubric-tool-suite-%VERSION%.zip"

if not "%~2"=="" (
  python Rubric_Tool_Suite\bundle_rubrics.py "%~2"
  if errorlevel 1 (
    echo Could not bundle the rubrics.
    exit /b 1
  )
)

if not exist release mkdir release
if exist "%OUT%" del "%OUT%"

"%TAR%" -a -c -f "%OUT%" --exclude "*/__pycache__" --exclude "*/bundle_rubrics.py" Rubric_Tool_Suite
if errorlevel 1 (
  echo Zip failed.
  exit /b 1
)

echo Created %OUT%
