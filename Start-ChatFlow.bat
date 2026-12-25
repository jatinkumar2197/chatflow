@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 goto python
py -3 run.py
goto done
:python
python run.py
:done
if errorlevel 1 (
  echo ChatFlow could not start. Check the error above and verify Python 3.12 is installed.
  pause
)
