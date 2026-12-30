@echo off
setlocal
pushd "%~dp0" || exit /b 1
echo RoundScope 1.4 - Authorized Sky's The Limit project and judging use only.
echo Review the GRID data license before continuing.
echo https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/blob/main/LICENSE.md
echo First run will download the competition data and build arena.duckdb here.
echo Close this window to cancel.
pause
RoundScope.exe --prepare
popd
