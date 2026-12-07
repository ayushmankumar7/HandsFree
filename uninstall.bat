@echo off
cd /d "%~dp0"
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v HandsFree /f >nul 2>nul
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\HandsFree.lnk" >nul 2>nul
echo HandsFree removed from startup and the Start menu.
echo Quit it from the tray icon, then delete this folder to remove it completely.
echo Settings live in %APPDATA%\HandsFree
pause
