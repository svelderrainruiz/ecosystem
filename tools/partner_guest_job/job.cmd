@echo off
rem The entry of the guest job (the clean-room runner starts this file elevated). The guest's execution policy decides whether guest.ps1
rem runs; the job changes and bypasses no policy, so under a blocking policy the script does not run and the host sees NOT RUN.
powershell.exe -NoProfile -NonInteractive -Command "Get-ExecutionPolicy -List | Out-File -FilePath '%~dp0policy.txt' -Encoding ascii"
powershell.exe -NoProfile -NonInteractive -File "%~dp0guest.ps1"
exit /b %errorlevel%
