@echo off
python "%~dp0build_ae.py" %*
if errorlevel 1 pause
