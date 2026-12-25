@echo off
REM Doppelklick: grafische Oberflaeche oeffnen. Zum Beenden dieses Fenster schliessen.
title Alfred
cd /d "%~dp0"
uv run alfred gui
if errorlevel 1 pause
