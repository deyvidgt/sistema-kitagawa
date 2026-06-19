@echo off
title Kitagawa Sync — Monitorando (PC Principal)
echo.
echo ============================================
echo  WATCH: Subindo mudancas para Google Drive
echo ============================================
echo.
echo Este PC e o principal — toda mudanca nos arquivos
echo sera enviada automaticamente para o Drive.
echo.
echo Backup local: conforme configurado em sync_config.json
echo Pressione Ctrl+C para parar.
echo.
python sync_backup.py --watch
pause
