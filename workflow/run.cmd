@echo off
python "%~dp0build.py" --media %*
if errorlevel 1 pause
