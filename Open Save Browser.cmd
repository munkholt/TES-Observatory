@echo off
python -B "%~dp0save_browser\browser.py"
if errorlevel 1 pause
