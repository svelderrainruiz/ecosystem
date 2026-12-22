@echo off
rem No module path of a newer PowerShell: one inherited from the process that started this file hides the cmdlets of Windows
rem PowerShell (Get-FileHash and others), and the job would write no record. Windows PowerShell builds its own.
set "PSModulePath="
rem The entry of the second guest job, the forced slow start of step FK-2.8 (the clean-room runner copies this folder flat
rem into the guest, copies this file as job.cmd and starts it elevated). As job.cmd, the guest's execution policy decides
rem whether guest.ps1 runs; the job changes and bypasses no policy.
powershell.exe -NoProfile -NonInteractive -Command "Get-ExecutionPolicy -List | Out-File -FilePath '%~dp0policy.txt' -Encoding ascii"
powershell.exe -NoProfile -NonInteractive -File "%~dp0guest.ps1" -Job slow-start
exit /b %errorlevel%
