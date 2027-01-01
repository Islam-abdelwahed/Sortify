@echo off
setlocal EnableExtensions
title Clear Sortify saved data

echo This clears the files and photos Sortify saved for this Windows user:
echo   %LOCALAPPDATA%\Sortify
echo   %USERPROFILE%\.sortify
echo.
echo It does not touch your original photo folders or the folder you sort into.
echo Downloaded models are kept.
echo.

powershell -NoProfile -Command "if (Get-Process | Where-Object { $_.MainWindowTitle -like 'Sortify*' }) { exit 1 } else { exit 0 }"
if errorlevel 1 (
    echo Close Sortify first, then run this file again.
    pause
    exit /b 1
)

set "OK="
set /p OK=Type YES to clear the saved data: 
if /I not "%OK%"=="YES" (
    echo Cancelled. Nothing was deleted.
    pause
    exit /b 1
)

call :wipe "%LOCALAPPDATA%\Sortify"
call :wipe "%USERPROFILE%\.sortify"

echo.
echo Sortify saved data was cleared.
pause
exit /b 0

:wipe
set "ROOT=%~1"
if not exist "%ROOT%" exit /b 0
for /d %%D in ("%ROOT%\*") do (
    if /I not "%%~nxD"=="models" rd /s /q "%%D"
)
for %%F in ("%ROOT%\*") do (
    if exist "%%F" del /f /q "%%F"
)
exit /b 0
