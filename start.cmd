@echo off
chcp 65001 >nul
setlocal
pushd "%~dp0" || exit /b 1
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto check
echo 正在创建 Python 3.14 虚拟环境...
py -3.14 -m venv .venv && goto check
python -c "import sys; sys.exit(sys.version_info[:2] != (3,14))" || goto version
python -m venv .venv || goto failed
:check
"%PY%" -c "import sys; sys.exit(sys.version_info[:2] != (3,14))" || goto version
echo 正在检查依赖...
"%PY%" -c "import waitress,duckdb,orjson,tzdata; assert duckdb.__version__=='2.0.1' and orjson.__version__=='3.13.0'" 2>nul && goto snapshot
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt || goto failed
:snapshot
if exist "build\arena.duckdb" goto run
echo 首次启动，正在准备四场样本并建立数据库，请稍候...
"%PY%" tools\fetch_sample.py || goto failed
"%PY%" -m valprep --output build/arena.duckdb || goto failed
:run
echo RoundScope 启动后请访问 http://127.0.0.1:8765/ ，按 Ctrl+C 停止。
"%PY%" -m scout.server --browser || goto failed
popd
exit /b 0
:version
echo 请安装 Python 3.14 并确认项目 .venv 使用此版本。
:failed
echo 启动失败，请检查上方错误信息及 docs\deployment.md。
popd
pause
exit /b 1
