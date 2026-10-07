@echo off
chcp 65001 > nul
setlocal enabledelayedexpansion
title KITAGAWA - Gerando Executavel
color 0A

echo.
echo  ================================================
echo   SISTEMA KITAGAWA - GERADOR DE EXECUTAVEL
echo  ================================================
echo.

cd /d "%~dp0"

:: Python
python --version > nul 2>&1
if errorlevel 1 (
    echo  [ERRO] Python nao encontrado no PATH!
    pause
    exit /b 1
)
echo  Python OK

:: launcher.py
if not exist "launcher.py" (
    echo  [ERRO] launcher.py nao encontrado!
    pause
    exit /b 1
)
echo  launcher.py OK

:: KITAGAWA.spec
if not exist "KITAGAWA.spec" (
    echo  [ERRO] KITAGAWA.spec nao encontrado!
    pause
    exit /b 1
)
echo  KITAGAWA.spec OK
echo.

:: Versao automatica (ano.mes.contador) gravada em VERSION
for /f "delims=" %%V in ('python atualizar_versao.py') do set "VERSAO=%%V"
if "!VERSAO!"=="" (
    echo  [ERRO] Nao foi possivel atualizar a versao!
    pause
    exit /b 1
)
echo  Versao: !VERSAO!
echo.

:: Dependencias
echo  Instalando dependencias...
pip install pyinstaller pywebview pillow streamlit-option-menu winotify win10toast --quiet 2>nul
echo  OK
echo.

:: Limpar builds anteriores
echo  Limpando builds anteriores...
if exist "dist"  rmdir /s /q "dist"  > nul 2>&1
if exist "build" rmdir /s /q "build" > nul 2>&1
echo  OK
echo.

:: Compilar usando o SPEC (suporta glob *.md, arquivos opcionais, etc.)
echo  Compilando via KITAGAWA.spec (5-10 minutos)...
echo  Nao feche esta janela!
echo.

python -m PyInstaller --clean --noconfirm KITAGAWA.spec

if errorlevel 1 (
    echo.
    echo  [ERRO] Compilacao falhou!
    echo  Verifique as mensagens acima.
    pause
    exit /b 1
)

if not exist "dist\KITAGAWA\KITAGAWA.exe" (
    echo  [ERRO] Executavel nao gerado em dist\KITAGAWA\!
    pause
    exit /b 1
)

:: Mover para a raiz (NSIS espera KITAGAWA.exe + _internal\ aqui)
echo.
echo  Movendo para a raiz do projeto...
if exist "KITAGAWA.exe" del /q "KITAGAWA.exe"
if exist "_internal"    rmdir /s /q "_internal"

move /y "dist\KITAGAWA\KITAGAWA.exe" "KITAGAWA.exe" > nul
move /y "dist\KITAGAWA\_internal"    "_internal"     > nul

rmdir /s /q "dist"  > nul 2>&1
rmdir /s /q "build" > nul 2>&1

:: Gera atalho de linha de comando para modo servidor
echo  Gerando iniciar_servidor.bat...
(
echo @echo off
echo title Sistema Kitagawa - Servidor
echo cd /d "%%~dp0"
echo start "" "KITAGAWA.exe" --servidor
) > "iniciar_servidor.bat"
echo  OK

echo.
echo  ================================================
echo   PRONTO! Sistema 100%% standalone.
echo.
echo   KITAGAWA.exe + _internal\ criados na raiz.
echo   Nenhuma instalacao de Python necessaria no cliente.
echo.
echo   Modos:
echo     Desktop : abrir KITAGAWA.exe
echo     Servidor: abrir iniciar_servidor.bat
echo              (ou KITAGAWA.exe --servidor)
echo              (ou KITAGAWA.exe --servidor --startup
echo               para auto-iniciar com o Windows)
echo.
echo   Instalar: GERAR_INSTALLER.bat
echo  ================================================
echo.

explorer "%~dp0"
pause
