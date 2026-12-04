@echo off
rem The launcher: swaps in a downloaded update while the program is not running, then starts it.
setlocal
cd /d "%~dp0"
if not exist "update\ready" goto run
if not exist "update\program\Mutterquill.exe" goto run
if exist "program.old" rmdir /s /q "program.old"
ren "program" "program.old" 2>nul || goto run
move "update\program" "program" >nul 2>nul || (ren "program.old" "program" & goto run)
rmdir /s /q "update"
rmdir /s /q "program.old"
:run
if not defined MUTTERQUILL_NO_START start "" "%~dp0program\Mutterquill.exe" %*
