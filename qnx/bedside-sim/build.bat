@echo off
rem Build bedside-sim for QNX 8.0 (x86_64 and aarch64le) from a Windows cmd shell.
rem Usage: build.bat [qnxsdp-root]     default C:\Users\<user>\qnx800
setlocal
set "SDP=%~1"
if "%SDP%"=="" set "SDP=C:\Users\<user>\qnx800"
call "%SDP%\qnxsdp-env.bat" >nul || exit /b 1
cd /d "%~dp0"
if not exist build mkdir build
set "CF=-std=gnu11 -O2 -Wall -Wextra"
echo [x86_64]
qcc -Vgcc_ntox86_64 %CF% -o build\bedside-sim-x86_64 bedside_sim.c -lsocket -lm || exit /b 1
echo [aarch64le]
qcc -Vgcc_ntoaarch64le %CF% -o build\bedside-sim-aarch64le bedside_sim.c -lsocket -lm || exit /b 1
echo build ok
