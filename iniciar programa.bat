@echo off
chcp 65001 > nul
title SISTEMA KITAGAWA - INICIALIZADOR
setlocal enabledelayedexpansion

:: ======================================================
:: [1/4] VERIFICANDO AMBIENTE
:: ======================================================
echo.
echo   +------------------------------+
echo   ^|     SISTEMA  KITAGAWA        ^|
echo   ^|                              ^|
echo   ^|   Iniciando servicos...      ^|
echo   ^|   Backup:  ATIVO             ^|
echo   ^|   Venv:    OK                ^|
echo   ^|   Versao:  2026.6            ^|
echo   ^|   (^^ ^.^ ^^)                    ^|
echo   +------------------------------+
echo.
echo   [1/4] Verificando ambiente Python...
echo.

:: ======================================================
:: INSTALACAO DO PYTHON (se necessario)
:: ======================================================
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [!] Python nao detectado no sistema.

    if exist "python-3.12.10-amd64.exe" (
        echo [>] Instalador encontrado. Instalando Python 3.12.10...
        start /wait python-3.12.10-amd64.exe /passive PrependPath=1 Include_test=0

        :wait_python
        cls
        echo Instalando Python... nao feche esta janela.
        timeout /t 2 >nul
        tasklist | find "python-3.12.10-amd64.exe" >nul
        if %errorlevel% equ 0 goto wait_python

        echo [OK] Python instalado!
        echo [!] Reinicie este arquivo para aplicar as mudancas.
        pause
        exit
    ) else (
        echo [ERRO] Instalador python-3.12.10-amd64.exe nao encontrado.
        echo        Baixe em https://www.python.org/downloads/
        pause
        exit
    )
)

:: ======================================================
:: [2/4] CRIACAO DA VENV
:: ======================================================
echo   [2/4] Criando/verificando ambiente virtual...
if not exist "venv\Scripts\activate.bat" (
    python -m venv venv
    echo         Ambiente virtual criado.
) else (
    echo         Ambiente virtual ja existe.
)
call venv\Scripts\activate.bat
echo.

:: ======================================================
:: [3/4] SINCRONIZACAO DE BIBLIOTECAS
:: ======================================================
echo   [3/4] Sincronizando bibliotecas...
echo         (pode demorar na primeira execucao)
echo.

python -m pip install --upgrade pip --quiet
python -m pip install -r requirements.txt --only-binary=:all: --upgrade --quiet

echo         Bibliotecas sincronizadas!
echo.

:: ======================================================
:: [4/4] BACKUP E INICIALIZACAO
:: ======================================================
echo   [4/4] Iniciando Sistema Kitagawa...
echo.

:: Backup preventivo do banco
if not exist "backups" mkdir "backups"
if exist "ponto_funcionarios.db" (
    copy "ponto_funcionarios.db" "backups\auto_backup_init.db" /Y > nul
    echo         Backup criado em backups\auto_backup_init.db
)

:: Captura o IP real da rede local
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr "IPv4"') do set IP=%%a
set IP=%IP: =%

echo.
echo   Acesse pelo navegador:
echo     Local : http://localhost:8501
echo     Rede  : http://%IP%:8501
echo.

:: Lanca o Streamlit em segundo plano via VBS (sem abrir janela CMD)
set "VBS_FILE=%TEMP%\iniciar_kitagawa_hidden.vbs"
echo Set WshShell = CreateObject("WScript.Shell") > "%VBS_FILE%"
echo WshShell.Run "cmd.exe /c cd /d ""%~dp0"" && call venv\Scripts\activate.bat && python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true --browser.gatherUsageStats false", 0, False >> "%VBS_FILE%"
wscript.exe "%VBS_FILE%"

:: Aguarda o servidor subir e abre o browser
timeout /t 3 > nul
start http://%IP%:8501

echo   [OK] Sistema Kitagawa iniciado em segundo plano!
echo        Esta janela pode ser fechada com seguranca.
echo.
timeout /t 5 > nul
exit
