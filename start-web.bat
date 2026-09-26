@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

where uv >nul 2>nul
if errorlevel 1 (
    echo 未找到 uv，请先安装 uv：https://docs.astral.sh/uv/
    pause
    exit /b 1
)

echo 正在同步网页依赖……
uv sync --python 3.12 --extra web
if errorlevel 1 (
    echo uv 同步网页依赖失败。
    pause
    exit /b 1
)

echo 正在启动 Gradio 网页……
uv run profit-restate-web
if errorlevel 1 (
    echo Gradio 网页启动失败。
    pause
    exit /b 1
)
