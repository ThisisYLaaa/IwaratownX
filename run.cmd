@echo off
chcp 65001 >nul
python "%~dp0run_gui.py"
if errorlevel 1 pause
