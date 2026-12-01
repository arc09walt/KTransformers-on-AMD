@echo off
setlocal
rem KTransformers on AMD launcher - opens the app window with no
rem PowerShell box left standing behind it. No admin needed:
rem the server is a plain user process on 127.0.0.1:30000.
set "HERE=%~dp0"
powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -Command "$p = Join-Path '%HERE%' 'kt-launcher.ps1'; Start-Process powershell.exe -ArgumentList ('-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File ' + [char]34 + $p + [char]34)"
endlocal
