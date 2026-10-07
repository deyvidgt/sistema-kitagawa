; ============================================================================
; KITAGAWA_INSTALLER.nsi
; ============================================================================

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "WinVer.nsh"
!include "x64.nsh"
!include "FileFunc.nsh"

!define PRODUTO  "Sistema Kitagawa"
; VERSAO vem do arquivo VERSION via GERAR_INSTALLER.bat (makensis /DVERSAO=...)
!ifndef VERSAO
    !define VERSAO "2026.10"
!endif
!define EXE_NOME "KITAGAWA.exe"
!define REGKEY   "Software\Microsoft\Windows\CurrentVersion\Uninstall\Kitagawa"
!define MENU_DIR "$SMPROGRAMS\Sistema Kitagawa"

Name             "${PRODUTO} v${VERSAO}"
OutFile          "KITAGAWA_INSTALLER_v${VERSAO}.exe"
InstallDir       "$PROGRAMFILES64\Kitagawa"
InstallDirRegKey HKLM "${REGKEY}" "InstallDir"
RequestExecutionLevel admin
SetCompressor /SOLID lzma
Unicode true

!if /FileExists "logo.ico"
    Icon          "logo.ico"
    UninstallIcon "logo.ico"
!endif

!define MUI_ABORTWARNING
!if /FileExists "logo.ico"
    !define MUI_ICON   "logo.ico"
    !define MUI_UNICON "logo.ico"
!endif

!define MUI_WELCOMEPAGE_TITLE "Bem-vindo ao ${PRODUTO} v${VERSAO}"
!define MUI_WELCOMEPAGE_TEXT  "Clique em Avancar para instalar."
!define MUI_FINISHPAGE_TITLE  "Instalacao concluida!"
!define MUI_FINISHPAGE_TEXT   "O ${PRODUTO} foi instalado com sucesso."
!define MUI_FINISHPAGE_RUN      "$INSTDIR\${EXE_NOME}"
!define MUI_FINISHPAGE_RUN_TEXT "Abrir o Sistema Kitagawa agora"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH
!insertmacro MUI_LANGUAGE "PortugueseBR"

Function .onInit
    ${IfNot} ${AtLeastWin10}
        MessageBox MB_OK|MB_ICONSTOP "Requer Windows 10 ou superior."
        Abort
    ${EndIf}
    ${If} ${RunningX64}
        SetRegView 64
    ${EndIf}
    ReadRegStr $0 HKLM "${REGKEY}" "UninstallString"
    ${If} $0 != ""
        MessageBox MB_YESNO|MB_ICONQUESTION "Versao anterior detectada. Desinstalar agora?" IDNO fim_uninst
        ExecWait '"$0" /S'
        fim_uninst:
    ${EndIf}
FunctionEnd

Section "Principal" SecMain
    SectionIn RO
    SetDetailsPrint both

    ; WebView2
    DetailPrint "Verificando WebView2..."
    ReadRegStr $1 HKLM "SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
    ${If} $1 == ""
        ReadRegStr $1 HKCU "Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
    ${EndIf}
    ${If} $1 == ""
        DetailPrint "Baixando WebView2..."
        nsExec::ExecToLog 'powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "(New-Object Net.WebClient).DownloadFile(\"https://go.microsoft.com/fwlink/p/?LinkId=2124703\",\"$TEMP\wv2.exe\")"'
        ${If} ${FileExists} "$TEMP\wv2.exe"
            ExecWait '"$TEMP\wv2.exe" /silent /install' $2
            Delete "$TEMP\wv2.exe"
            DetailPrint "WebView2 instalado."
        ${Else}
            DetailPrint "AVISO: WebView2 nao baixado. Instale manualmente se necessario."
        ${EndIf}
    ${Else}
        DetailPrint "WebView2 OK (v$1)"
    ${EndIf}

    ; Visual C++
    DetailPrint "Verificando Visual C++ Runtime..."
    ReadRegDword $1 HKLM "SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64" "Installed"
    ${If} $1 != 1
        DetailPrint "Baixando Visual C++ Runtime..."
        nsExec::ExecToLog 'powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "(New-Object Net.WebClient).DownloadFile(\"https://aka.ms/vs/17/release/vc_redist.x64.exe\",\"$TEMP\vcr.exe\")"'
        ${If} ${FileExists} "$TEMP\vcr.exe"
            ExecWait '"$TEMP\vcr.exe" /install /quiet /norestart' $2
            Delete "$TEMP\vcr.exe"
        ${EndIf}
    ${Else}
        DetailPrint "Visual C++ OK"
    ${EndIf}

    ; STANDALONE: Python e todas as dependencias ja estao embutidos em _internal\
    ; Nenhuma instalacao de Python ou pip necessaria no cliente.

    ; Encerra processo existente
    nsExec::ExecToLog 'taskkill /F /IM "${EXE_NOME}" /T'
    Sleep 1200

    ; Arquivos avulsos da raiz
    DetailPrint "Copiando arquivos principais..."
    SetOutPath "$INSTDIR"

    File "${EXE_NOME}"
    File /r "_internal"

    !if /FileExists "logo.png"
        File "logo.png"
    !endif
    !if /FileExists "logo.ico"
        File "logo.ico"
    !endif
    !if /FileExists "tabelas_legais.json"
        File "tabelas_legais.json"
    !endif
    !if /FileExists "ponto_kitagawa.html"
        File "ponto_kitagawa.html"
    !endif
    !if /FileExists "launcher.cfg"
        File "launcher.cfg"
    !endif
    !if /FileExists "VERSION"
        File "VERSION"
    !endif
    !if /FileExists "app.py"
        File "app.py"
    !endif
    !if /FileExists "hook_utils_alias.py"
        File "hook_utils_alias.py"
    !endif
    !if /FileExists "hook_logging_early.py"
        File "hook_logging_early.py"
    !endif
    !if /FileExists "hook_jaraco_fix.py"
        File "hook_jaraco_fix.py"
    !endif
    ; menu_ordem.json NAO fica na raiz — mora em config\ e e copiado pelo
    ; bloco "Pasta config" mais abaixo (config\menu_ordem.json).
    !if /FileExists "config.py"
        File "config.py"
    !endif
    !if /FileExists "reset_usuario.py"
        File "reset_usuario.py"
    !endif
    !if /FileExists "kitagawa_secrets.env"
        File "kitagawa_secrets.env"
    !endif

    ; Pasta abas (modulos das abas do Streamlit)
    !if /FileExists "abas\*.*"
        DetailPrint "Copiando modulos das abas..."
        SetOutPath "$INSTDIR\abas"
        File /r "abas\*.*"
        SetOutPath "$INSTDIR"
    !endif

    ; Pasta utils (utilitarios compartilhados)
    !if /FileExists "utils\*.*"
        DetailPrint "Copiando utilitarios..."
        SetOutPath "$INSTDIR\utils"
        File /r "utils\*.*"
        SetOutPath "$INSTDIR"
    !endif

    ; Pasta config (JSONs de configuracao, menu_ordem.json, etc.)
    !if /FileExists "config\*.*"
        DetailPrint "Copiando configuracoes..."
        SetOutPath "$INSTDIR\config"
        File /r "config\*.*"
        SetOutPath "$INSTDIR"
    !endif

    ; Pasta pages (multipage Streamlit)
    !if /FileExists "pages\*.*"
        DetailPrint "Copiando paginas..."
        SetOutPath "$INSTDIR\pages"
        File /r "pages\*.*"
        SetOutPath "$INSTDIR"
    !endif

    ; Pasta .streamlit (configuracoes do Streamlit)
    !if /FileExists ".streamlit\*.*"
        DetailPrint "Copiando configuracoes do Streamlit..."
        SetOutPath "$INSTDIR\.streamlit"
        File /r ".streamlit\*.*"
        SetOutPath "$INSTDIR"
    !endif

    ; Pasta docs (documentacao, manuais, PDFs)
    !if /FileExists "docs\*.*"
        DetailPrint "Copiando documentacao..."
        SetOutPath "$INSTDIR\docs"
        File /r "docs\*.*"
        SetOutPath "$INSTDIR"
    !endif

    ; Diretorios de dados persistentes
    CreateDirectory "$INSTDIR\backups"
    CreateDirectory "$INSTDIR\exports"
    CreateDirectory "$INSTDIR\logs"
    CreateDirectory "$INSTDIR\uploads"
    CreateDirectory "$INSTDIR\temp"
    ; Subpastas de uploads — organizacao SST / documentos
    CreateDirectory "$INSTDIR\uploads\AMBIENTAL"
    CreateDirectory "$INSTDIR\uploads\ASO (admissional)"
    CreateDirectory "$INSTDIR\uploads\CURSOS, CERTIFICADOS"
    CreateDirectory "$INSTDIR\uploads\Ficha de EPI"
    CreateDirectory "$INSTDIR\uploads\PGRTR,PCMSO,LTCAT"
    ; Subpastas internas de AMBIENTAL
    CreateDirectory "$INSTDIR\uploads\AMBIENTAL\DEVOLUCAO DE EMBALAGENS"
    CreateDirectory "$INSTDIR\uploads\AMBIENTAL\KIT - MITIGACAO AMBIENTAL (FOTOS)"
    ; Subpastas internas de CURSOS, CERTIFICADOS
    CreateDirectory "$INSTDIR\uploads\CURSOS, CERTIFICADOS\direcao defensiva"
    CreateDirectory "$INSTDIR\uploads\CURSOS, CERTIFICADOS\NR 01"
    CreateDirectory "$INSTDIR\uploads\CURSOS, CERTIFICADOS\NR 06"
    CreateDirectory "$INSTDIR\uploads\CURSOS, CERTIFICADOS\NR 31.12"
    CreateDirectory "$INSTDIR\uploads\CURSOS, CERTIFICADOS\NR 35"
    CreateDirectory "$INSTDIR\uploads\CURSOS, CERTIFICADOS\prevencao e combate a incendios"
    CreateDirectory "$INSTDIR\uploads\CURSOS, CERTIFICADOS\Primeiros Socorros"

    nsExec::ExecToLog 'icacls "$INSTDIR" /grant "*S-1-5-32-545:(OI)(CI)F" /T /Q'

    ; Atalhos — Modo Desktop
    !if /FileExists "logo.ico"
        CreateShortcut "$DESKTOP\Sistema Kitagawa.lnk" "$INSTDIR\${EXE_NOME}" "" "$INSTDIR\logo.ico"
    !else
        CreateShortcut "$DESKTOP\Sistema Kitagawa.lnk" "$INSTDIR\${EXE_NOME}"
    !endif
    CreateDirectory "${MENU_DIR}"
    CreateShortcut "${MENU_DIR}\Sistema Kitagawa.lnk"  "$INSTDIR\${EXE_NOME}" ""
    CreateShortcut "${MENU_DIR}\Desinstalar.lnk"       "$INSTDIR\Uninstall.exe"

    ; Atalho — Modo Servidor (rede local, sem janela desktop)
    !if /FileExists "logo.ico"
        CreateShortcut "${MENU_DIR}\Kitagawa Servidor.lnk" "$INSTDIR\${EXE_NOME}" "--servidor" "$INSTDIR\logo.ico"
    !else
        CreateShortcut "${MENU_DIR}\Kitagawa Servidor.lnk" "$INSTDIR\${EXE_NOME}" "--servidor"
    !endif

    ; Registro
    WriteRegStr   HKLM "${REGKEY}" "DisplayName"          "${PRODUTO} v${VERSAO}"
    WriteRegStr   HKLM "${REGKEY}" "DisplayVersion"       "${VERSAO}"
    WriteRegStr   HKLM "${REGKEY}" "Publisher"            "DGT"
    WriteRegStr   HKLM "${REGKEY}" "InstallDir"           "$INSTDIR"
    WriteRegStr   HKLM "${REGKEY}" "UninstallString"      '"$INSTDIR\Uninstall.exe"'
    WriteRegStr   HKLM "${REGKEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
    WriteRegDword HKLM "${REGKEY}" "NoModify"             1
    WriteRegDword HKLM "${REGKEY}" "NoRepair"             1
    !if /FileExists "logo.ico"
        WriteRegStr HKLM "${REGKEY}" "DisplayIcon" "$INSTDIR\logo.ico"
    !endif
    ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
    WriteRegDword HKLM "${REGKEY}" "EstimatedSize" $0
    WriteUninstaller "$INSTDIR\Uninstall.exe"
    DetailPrint "Instalacao concluida!"
SectionEnd

Section "Uninstall"
    nsExec::ExecToLog 'taskkill /F /IM "${EXE_NOME}" /T'
    Sleep 1000

    RMDir /r "$INSTDIR\_internal"
    RMDir /r "$INSTDIR\abas"
    RMDir /r "$INSTDIR\utils"
    RMDir /r "$INSTDIR\config"
    RMDir /r "$INSTDIR\pages"
    RMDir /r "$INSTDIR\.streamlit"
    RMDir /r "$INSTDIR\docs"

    Delete "$INSTDIR\${EXE_NOME}"
    Delete "$INSTDIR\app.py"
    Delete "$INSTDIR\logo.png"
    Delete "$INSTDIR\logo.ico"
    Delete "$INSTDIR\tabelas_legais.json"
    ; menu_ordem.json esta em config\ — removido pelo RMDir /r "$INSTDIR\config" acima
    Delete "$INSTDIR\ponto_kitagawa.html"
    Delete "$INSTDIR\launcher.cfg"
    Delete "$INSTDIR\hook_utils_alias.py"
    Delete "$INSTDIR\hook_logging_early.py"
    Delete "$INSTDIR\hook_jaraco_fix.py"
    Delete "$INSTDIR\config.py"
    Delete "$INSTDIR\reset_usuario.py"
    Delete "$INSTDIR\kitagawa_secrets.env"
    Delete "$INSTDIR\Uninstall.exe"

    RMDir "$INSTDIR\exports"
    RMDir "$INSTDIR\logs"
    RMDir "$INSTDIR\temp"
    RMDir "$INSTDIR\uploads"

    Delete "$DESKTOP\Sistema Kitagawa.lnk"
    Delete "${MENU_DIR}\Sistema Kitagawa.lnk"
    Delete "${MENU_DIR}\Kitagawa Servidor.lnk"
    Delete "${MENU_DIR}\Desinstalar.lnk"
    RMDir  "${MENU_DIR}"
    ; Remove entrada de startup do servidor (se registrada)
    DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "KitagawaServidor"

    DeleteRegKey HKLM "${REGKEY}"

    IfFileExists "$INSTDIR\backups\*.*" tem_dados sem_dados
    tem_dados:
        MessageBox MB_OK|MB_ICONINFORMATION "Desinstalado!$\nDados preservados em: $INSTDIR"
        Goto fim
    sem_dados:
        RMDir /r "$INSTDIR"
    fim:
SectionEnd
