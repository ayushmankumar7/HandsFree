@echo off
rem Builds dist\HandsFree-Setup-<version>.exe and dist\HandsFree-<version>-portable.zip
rem Needs: the .venv from install.bat, "pip install pyinstaller", and Inno Setup 6.
cd /d "%~dp0.."
set VERSION=1.1.0
".venv\Scripts\python" -m PyInstaller packaging\HandsFree.spec --noconfirm || exit /b 1
"%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" /Q packaging\installer.iss || exit /b 1
powershell -NoProfile -Command "Compress-Archive -Path dist\HandsFree -DestinationPath dist\HandsFree-%VERSION%-portable.zip -Force"
echo Built:
dir /b dist\*.exe dist\*.zip
