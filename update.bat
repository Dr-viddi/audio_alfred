@echo off
REM Doppelklick: neueste Version holen und yt-dlp aktualisieren
(
cd /d "%~dp0"
git checkout -- uv.lock
git pull
uv lock --upgrade-package yt-dlp --upgrade-package yt-dlp-ejs --upgrade-package deno
uv sync
echo.
pause
exit /b
)
