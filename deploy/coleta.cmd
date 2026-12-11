@echo off
rem Listing collection for the Windows Task Scheduler.
rem   coleta.cmd terrenos       daily: OLX in full + ZAP/Imovelweb page 1 -> market.anuncios
rem   coleta.cmd apartamentos   weekly: OLX apartments by price band -> market.comps
rem It drives a VISIBLE Chromium (the portals block headless browsers), so the task runs only
rem while the user is logged on. DATABASE_URL is read in memory from Cloud Run via gcloud.
rem Log: %INCORPODATA_COLETAS_DIR%\logs\<tipo>_<date>.log (default D:\IncorpoData\coletas).
rem Tasks were registered with PowerShell (Register-ScheduledTask), e.g.:
rem   $a = New-ScheduledTaskAction -Execute "C:\IncorpoData\deploy\coleta.cmd" -Argument terrenos
rem   $t = New-ScheduledTaskTrigger -Daily -At 7:00
rem   $s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 2)
rem   Register-ScheduledTask -TaskPath "\IncorpoData\" -TaskName "Coleta terrenos" -Action $a -Trigger $t -Settings $s
setlocal
cd /d "%~dp0.."
if "%INCORPODATA_COLETAS_DIR%"=="" set "INCORPODATA_COLETAS_DIR=D:\IncorpoData\coletas"
if not exist "%INCORPODATA_COLETAS_DIR%\logs" mkdir "%INCORPODATA_COLETAS_DIR%\logs"
for /f %%d in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd"') do set "HOJE=%%d"
set "PYTHONIOENCODING=utf-8"
python -m src.scrapers.portais.coleta --tipo %1 --carregar >> "%INCORPODATA_COLETAS_DIR%\logs\%1_%HOJE%.log" 2>&1
exit /b %ERRORLEVEL%
