@echo off
rem No module path of a newer PowerShell: one inherited from the process that started this file hides the cmdlets of Windows
rem PowerShell (Get-FileHash and others), and the job would write no record. Windows PowerShell builds its own.
set "PSModulePath="
rem The entry of the guest job (the clean-room runner starts this file elevated). The guest's execution policy decides whether
rem guest.ps1 runs; the job changes and bypasses no policy, so under a blocking policy the script does not run and the host
rem sees NOT RUN.
powershell.exe -NoProfile -NonInteractive -Command "Get-ExecutionPolicy -List | Out-File -FilePath '%~dp0policy.txt' -Encoding ascii"
powershell.exe -NoProfile -NonInteractive -File "%~dp0guest.ps1"
exit /b %errorlevel%
