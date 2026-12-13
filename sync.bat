@echo off
REM Doppelklick: neue Songs aus allen Quellen holen
cd /d "%~dp0"
uv run alfred sync
echo.
pause
