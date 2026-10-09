@echo off
chcp 65001 > nul
title Sistema Kitagawa - MODO DEMONSTRACAO
cd /d "%~dp0"

echo.
echo   SISTEMA KITAGAWA - MODO DEMONSTRACAO
echo   ------------------------------------
echo   RH + Estoque de Pecas + Insumos com dados de exemplo.
echo   Nada e gravado no banco de verdade (nem Turso, nem Supabase).
echo   Login: admin / demo123  ou  operador / demo123
echo   Endereco: http://localhost:8502   (feche esta janela para encerrar)
echo.

set "PY=python"
if exist "venv\Scripts\python.exe" set "PY=venv\Scripts\python.exe"

"%PY%" --version > nul 2>&1 || (
    echo [ERRO] Python nao encontrado. Rode antes o "iniciar programa.bat".
    pause
    exit /b 1
)

"%PY%" modo_demo.py
pause
