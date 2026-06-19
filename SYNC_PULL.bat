@echo off
title Kitagawa Sync — Recebendo atualizacoes
echo.
echo ============================================
echo  PULL: Baixando atualizacoes do Google Drive
echo ============================================
echo.
echo Verificando Drive a cada 60 segundos.
echo Arquivos atualizados serao baixados automaticamente.
echo Pressione Ctrl+C para parar.
echo.
python sync_backup.py --pull
pause
