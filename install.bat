@echo off
setlocal
cd /d "%~dp0"
title HandsFree setup
echo.
echo  HandsFree - voice typing for any app
echo  ------------------------------------
echo.

where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% --version >nul 2>nul || (
  echo  Python 3.10+ is required. Get it from https://www.python.org/downloads/
  echo  ^(tick "Add python.exe to PATH" during setup^), then run this again.
  pause & exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo  [1/4] Creating a private Python environment...
  %PY% -m venv .venv || (echo Failed to create the environment. & pause & exit /b 1)
)

echo  [2/4] Installing components (a few minutes the first time)...
".venv\Scripts\python" -m pip install -q --upgrade pip
".venv\Scripts\python" -m pip install -q -r requirements.txt || (echo Install failed. & pause & exit /b 1)

where nvidia-smi >nul 2>nul && (
  echo  [3/4] NVIDIA GPU found - installing GPU acceleration...
  ".venv\Scripts\python" -m pip install -q -r requirements-gpu.txt
) || echo  [3/4] No NVIDIA GPU found - will run on the CPU.

echo  [4/4] Adding HandsFree to the Start menu and starting it with Windows...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Programs')+'\HandsFree.lnk');" ^
  "$s.TargetPath='%~dp0.venv\Scripts\pythonw.exe'; $s.Arguments='\"%~dp0HandsFree.pyw\"';" ^
  "$s.WorkingDirectory='%~dp0'; $s.Description='HandsFree voice typing'; $s.Save()"
reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v HandsFree /t REG_SZ /f ^
  /d "\"%~dp0.venv\Scripts\pythonw.exe\" \"%~dp0HandsFree.pyw\"" >nul

start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0HandsFree.pyw"
echo.
echo  Done! HandsFree is running in the system tray (bottom-right, near the clock).
echo  Click into any text box and press  Ctrl + Shift + Space  to start talking.
echo  The first start downloads the speech model (about 500 MB), so give it a minute.
echo.
pause
