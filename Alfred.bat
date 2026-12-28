@echo off
REM Doppelklick: grafische Oberflaeche oeffnen. Zum Beenden dieses Fenster schliessen.
title Alfred
cd /d "%~dp0"
uv run alfred gui
echo.
echo Alfred ist beendet. Steht oben ein Fehler, hilft ein Screenshot davon.
pause
