@echo off
chcp 65001 > nul
title SISTEMA KITAGAWA - INICIALIZADOR PROFISSIONAL
setlocal enabledelayedexpansion
set VENV_PATH=venv

:: Versao: fonte unica no arquivo VERSION (largura fixa para alinhar a moldura)
set "VERSAO="
if exist "%~dp0VERSION" set /p VERSAO=<"%~dp0VERSION"
if "!VERSAO!"=="" set "VERSAO=2026.10"
set "VERSAO_PAD=!VERSAO!                "
set "VERSAO_PAD=!VERSAO_PAD:~0,16!"

:: ======================================================
:: CAMADA 1: VERIFICAÇÃO DE AMBIENTE (PYTHON 3.12)
:: ======================================================
echo ♥︎♥︎♥︎ [1/4] AMBIENTE VIRTUAL (VENV)...
echo.
echo      ______________________________
echo    / \                             \.
echo   ^|   ^|     SISTEMA KITAGAWA       ^|.
echo    \_ ^|                            ^|.
echo       ^|    INICIANDO SERVIÇOS...   ^|.
echo       ^|    BACKUP: ATIVO!           ^|.
echo       ^|    VENV:   OK!              ^|.
echo       ^|    VERSÃO: !VERSAO_PAD!^|.
echo       ^|    (˵ •̀ ᴗ •̀ ˵ )          ^|.
echo       ^|                            ^|.
echo       ^|    ________________________^|____
echo       ^|   /                            /.
echo        \_/____________________________/.
echo.

:: ======================================================
:: CAMADA 2: INSTALAÇÃO DO PYTHON LOCAL (3.12.10)
:: ======================================================
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [!] Python não detectado no sistema.
    
    :: VERIFICA SE O SEU INSTALADOR ESTÁ NA PASTA
    if exist "python-3.12.10-amd64.exe" (
        echo [>] Usando instalador encontrado na pasta: python-3.12.10-amd64.exe
        echo [>] Instalando... Por favor, aguarde a finalização.
        :: O comando PrependPath=1 marca a caixa "Add to PATH" automaticamente
        start /wait python-3.12.10-amd64.exe /passive PrependPath=1 Include_test=0

        :wait_python
        cls
        echo ⏳ INSTALANDO PYTHON... Por favor, não feche esta janela.
        echo [ ■■■■□□□□□□ ] 40%%
        timeout /t 2 >nul
        tasklist | find "python-3.12.10-amd64.exe" >nul
        if %errorlevel% equ 0 goto wait_python
        
        echo [✅] Python instalado com sucesso!
        echo [!] Reinicie este arquivo para aplicar as mudanças.
        pause
        exit
    )
)

:: ======================================================
:: CAMADA 2: CRIAÇÃO DA VENV E REQUISITOS
:: ======================================================
echo [2/4] CRIANDO AMBIENTE VIRTUAL...
python -m venv venv
call venv\Scripts\activate.bat

REM Ativa ambiente virtual se existir
if exist "venv\Scripts\activate.bat" (
    echo Ativando ambiente virtual...
    call venv\Scripts\activate.bat
    echo.
)

:: ======================================================
:: CAMADA 3: SINCRONIZAÇÃO DE BIBLIOTECAS
:: ======================================================
echo ₊˚.⁺₊ [2/3] SINCRONIZANDO BIBLIOTECAS...
echo.
echo       /\  ,-,---,         ██╗  ██╗██╗████████╗ █████╗  ██████╗  █████╗ ██╗    ██╗ █████╗
echo      //\\/^|_^|___^|  Y      ██║ ██╔╝██║╚══██╔══╝██╔══██╗██╔════╝ ██╔══██╗██║    ██║██╔══██╗
echo  ,__// \\^|/``\  ^|--'-q _  █████╔╝ ██║   ██║   ███████║██║  ███╗███████║██║ █╗ ██║███████║
echo   \_/   {( () ) {(===t^|^|  ██╔═██╗ ██║   ██║   ██╔══██║██║   ██║██╔══██║██║███╗██║██╔══██║
echo           \__/````\_/  \  ██║  ██╗██║   ██║   ██║  ██║╚██████╔╝██║  ██║╚███╔███╔╝██║  ██║
echo                           ╚═╝  ╚═╝╚═╝   ╚═╝   ╚═╝  ╚═╝ ╚═════╝ ╚═╝  ╚═╝ ╚══╝╚══╝ ╚═╝  ╚═╝
echo.

echo [3/4] INSTALANDO BIBLIOTECAS DO REQUIREMENTS.TXT...
echo Isso pode demorar dependendo da sua internet. 
echo ⸨-----ooooo⸩ 50%% = Carregando módulos...
python -m pip install --upgrade pip --quiet

:: USANDO SEU ARQUIVO REQUIREMENTS.TXT DIRETAMENTE
:: Mantemos o --only-binary para evitar erros de compilação do Pandas no Windows
python -m pip install -r requirements.txt --only-binary=:all:
python -m pip install -r requirements.txt --upgrade
:: ======================================================
:: CAMADA 4: SEGURANÇA E INICIALIZAÇÃO
:: ======================================================
echo [!!!] TUDO PRONTO!
echo (˵ •̀ ᴗ •̀ ˵ ) [4/4] INICIANDO SISTEMA KITAGAWA...
echo.

:: Backup Preventivo
if not exist "backups" mkdir "backups"
if exist "ponto_funcionarios.db" (
    set "stamp=%DATE:/=-%_%TIME::=-%"
    set "stamp=!stamp: =_!"
    copy "ponto_funcionarios.db" "backups\auto_backup_init.db" /Y > nul
)

:: 1. Captura o IP real da sua rede para mostrar na tela
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr "IPv4"') do set IP=%%a
set IP=%IP: =%

:: 2. AGUARDA 3 SEGUNDOS (para o servidor subir antes de abrir o navegador)
timeout /t 3 /nobreak > nul

:: 3. Abre o navegador pelo IP REAL (isso evita o erro de recusa)
start http://%IP%:8501

:: 4. Roda o Streamlit ouvindo em TUDO (0.0.0.0)
:: Usamos headless true para nao abrir a segunda aba
python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true --browser.gatherUsageStats false

if %errorlevel% neq 0 (
    echo.
    echo ❌ ERRO: O Streamlit não conseguiu iniciar. 
    echo Verifique se o arquivo app.py está na pasta atual.
    pause
)