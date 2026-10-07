@echo off
chcp 65001 > nul
setlocal enabledelayedexpansion
title KITAGAWA - Gerador de Instalador
color 0B

cd /d "%~dp0"

:: Versao: fonte unica no arquivo VERSION (atualizado pelo GERAR_EXE.bat)
set "VERSAO="
if exist "VERSION" set /p VERSAO=<VERSION
if "!VERSAO!"=="" set "VERSAO=2026.10"

echo.
echo  ================================================
echo   SISTEMA KITAGAWA - GERADOR DE INSTALADOR
echo   v!VERSAO!
echo  ================================================
echo.

:: Verificar arquivos obrigatorios
set "ERRO_ENCONTRADO=0"

if not exist "KITAGAWA.exe" (
    echo  [ERRO] KITAGAWA.exe nao encontrado!
    set "ERRO_ENCONTRADO=1"
)

if not exist "_internal" (
    echo  [ERRO] Pasta _internal\ nao encontrada!
    echo.
    echo  A pasta _internal\ e gerada pelo GERAR_EXE.bat junto com o KITAGAWA.exe.
    echo  Execute GERAR_EXE.bat primeiro.
    set "ERRO_ENCONTRADO=1"
)

if "!ERRO_ENCONTRADO!"=="1" (
    echo.
    echo  Execute GERAR_EXE.bat primeiro.
    echo  Ele gera KITAGAWA.exe + _internal\ na pasta raiz.
    echo.
    pause
    exit /b 1
)

echo  KITAGAWA.exe ............. OK
echo  _internal\ ............... OK

:: Verificar arquivos de dados opcionais
for %%F in (logo.png logo.ico tabelas_legais.json menu_ordem.json ponto_kitagawa.html launcher.cfg) do (
    if exist "%%F" (
        echo  %%F ............... OK
    ) else (
        echo  %%F ............... AVISO: nao encontrado (opcional)
    )
)
echo.

:: Localizar NSIS
set "MAKENSIS="
if exist "C:\Program Files (x86)\NSIS\makensis.exe" set "MAKENSIS=C:\Program Files (x86)\NSIS\makensis.exe"
if exist "C:\Program Files\NSIS\makensis.exe"       set "MAKENSIS=C:\Program Files\NSIS\makensis.exe"

if "!MAKENSIS!"=="" (
    echo  NSIS nao encontrado. Baixando automaticamente...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "(New-Object Net.WebClient).DownloadFile('https://downloads.sourceforge.net/project/nsis/NSIS%%203/3.10/nsis-3.10-setup.exe','%TEMP%\nsis.exe')"
    if exist "%TEMP%\nsis.exe" (
        "%TEMP%\nsis.exe" /S
        del /q "%TEMP%\nsis.exe"
        timeout /t 10 /nobreak > nul
    )
    if exist "C:\Program Files (x86)\NSIS\makensis.exe" set "MAKENSIS=C:\Program Files (x86)\NSIS\makensis.exe"
    if exist "C:\Program Files\NSIS\makensis.exe"       set "MAKENSIS=C:\Program Files\NSIS\makensis.exe"
)

if "!MAKENSIS!"=="" (
    echo  [ERRO] NSIS nao encontrado!
    echo  Baixe em: https://nsis.sourceforge.io/Download
    pause
    exit /b 1
)
echo  NSIS: !MAKENSIS!
echo.

:: Garantir LICENSE.txt
if not exist "LICENSE.txt" (
    (echo Sistema Kitagawa v!VERSAO! - DGT) > LICENSE.txt
)

:: Compilar o instalador
echo  Compilando instalador (pode levar alguns minutos)...
"!MAKENSIS!" /V2 /DVERSAO=!VERSAO! "KITAGAWA_INSTALLER.nsi"

if errorlevel 1 (
    echo.
    echo  [ERRO] Falha ao compilar o instalador.
    echo  Verifique se _internal\ esta completo e tente novamente.
    pause
    exit /b 1
)

:: Resultado
if exist "KITAGAWA_INSTALLER_v!VERSAO!.exe" (
    echo.
    echo  ================================================
    echo   INSTALADOR GERADO COM SUCESSO!
    echo   Arquivo: KITAGAWA_INSTALLER_v!VERSAO!.exe
    echo   Entregue este unico arquivo ao cliente.
    echo  ================================================
    echo.
    explorer "%~dp0"
) else (
    echo  [ERRO] Instalador nao foi gerado.
)

pause
