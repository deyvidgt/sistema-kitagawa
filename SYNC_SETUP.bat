@echo off
title Kitagawa Sync — Setup Google Drive
echo.
echo ============================================
echo  SETUP: Autorizar acesso ao Google Drive
echo ============================================
echo.
echo Passos antes de continuar:
echo  1. Va em https://console.cloud.google.com/
echo  2. APIs e Servicos ^> Biblioteca ^> Google Drive API ^> Ativar
echo  3. Credenciais ^> Criar credenciais ^> ID do cliente OAuth 2.0
echo  4. Tipo: App para computador ^> Criar
echo  5. Baixe o JSON e salve como credentials.json nesta pasta
echo.
pause
echo.
pip install -r requirements-sync.txt --quiet
echo.
python sync_backup.py --setup
echo.
pause
