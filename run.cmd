@echo off
rem IwaratownX 启动脚本
rem 优先使用随包运行时 .dependence\python；不存在时回退到系统 Python。
cd /d "%~dp0"
if exist ".dependence\python\Scripts\python.exe" (
    ".dependence\python\Scripts\python.exe" run_gui.py
) else (
    python run_gui.py
)
if errorlevel 1 pause
