; The Fluxa Code installer for Windows, built by `scripts/build_windows.sh instalador`:
;   makensis -DVERSION=1.0.0 -DSRC=<the onedir folder> -DOUTFILE=<setup.exe> -DICON=<icon.ico>
; and, in the release workflow, -DSIGN=<sign.cmd> (scripts/windows_signatures.ps1): it signs the uninstaller,
; before it goes into the installer, and the installer. Without it (a local build) neither is signed.
;
; Per user and without admin rights, as VS Code's user installer: %LOCALAPPDATA%\Programs\Code
; Editor, a Start menu shortcut and an entry in Installed apps. The Explorer menu and the `cfx`
; command are set by the exe itself (--integrate), with the same code as Settings → Windows.
; The user's data (%APPDATA%\FluxaCode: config, plugins) stays on uninstall.

; One makensis for the local build (Ubuntu's apt: "v3.09-4") and the release (Chocolatey: "v3.09").
!define NSIS_WANTED "3.09"
!searchparse /noerrors "${NSIS_VERSION}-" "v" NSIS_RELEASE "-"
!if "${NSIS_RELEASE}" != "${NSIS_WANTED}"
  !error "makensis ${NSIS_VERSION}: this installer is built with NSIS ${NSIS_WANTED}, locally and on GitHub alike"
!endif

Unicode true
SetCompressor /SOLID lzma
RequestExecutionLevel user
ManifestDPIAware true

!define APP "Fluxa Code"
!define EXE "FluxaCode.exe"
!define PUBLISHER "PerfecSys"
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\FluxaCode"

Name "${APP}"
OutFile "${OUTFILE}"
!ifdef SIGN  ; "= 0": a signature that fails stops the build
  !uninstfinalize '"${SIGN}" "%1"' = 0
  !finalize '"${SIGN}" "%1"' = 0
!endif
InstallDir "$LOCALAPPDATA\Programs\${APP}"
InstallDirRegKey HKCU "${UNINST_KEY}" "InstallLocation"
BrandingText "${APP} ${VERSION}"

!include MUI2.nsh
!include FileFunc.nsh
!include LogicLib.nsh
!include Sections.nsh

!define MUI_ICON "${ICON}"
!define MUI_UNICON "${ICON}"
!define MUI_ABORTWARNING
!define MUI_COMPONENTSPAGE_NODESC
!define MUI_FINISHPAGE_RUN "$INSTDIR\${EXE}"
; the language picked at install is the uninstaller's too
!define MUI_LANGDLL_REGISTRY_ROOT HKCU
!define MUI_LANGDLL_REGISTRY_KEY "${UNINST_KEY}"
!define MUI_LANGDLL_REGISTRY_VALUENAME "InstallerLanguage"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "PortugueseBR"
!insertmacro MUI_LANGUAGE "English"
!insertmacro MUI_RESERVEFILE_LANGDLL

LangString SecDesktop ${LANG_PORTUGUESEBR} "Atalho na área de trabalho"
LangString SecDesktop ${LANG_ENGLISH} "Desktop shortcut"
LangString SecMenu ${LANG_PORTUGUESEBR} "“Abrir com o Fluxa Code” no menu do Explorer"
LangString SecMenu ${LANG_ENGLISH} "Explorer context menu (folders and files)"
LangString SecCommand ${LANG_PORTUGUESEBR} "Comando “cfx .” no terminal (PowerShell, cmd, WSL)"
LangString SecCommand ${LANG_ENGLISH} "“cfx .” command in the terminal (PowerShell, cmd, WSL)"
LangString CloseApp ${LANG_PORTUGUESEBR} "O Fluxa Code está aberto. Feche todas as janelas dele e clique em Repetir."
LangString CloseApp ${LANG_ENGLISH} "Fluxa Code is open. Close all its windows and click Retry."
LangString Lang ${LANG_PORTUGUESEBR} "pt-BR"
LangString Lang ${LANG_ENGLISH} "en"

; An open window holds the exe: it can't be replaced or removed until it closes.
!macro CLOSE_RUNNING un
Function ${un}CloseRunning
  ${IfNot} ${FileExists} "$INSTDIR\${EXE}"
    Return
  ${EndIf}
  retry:
  ClearErrors
  FileOpen $0 "$INSTDIR\${EXE}" a
  ${If} ${Errors}
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "$(CloseApp)" /SD IDCANCEL IDRETRY retry
    Abort
  ${EndIf}
  FileClose $0
FunctionEnd
!macroend
!insertmacro CLOSE_RUNNING ""
!insertmacro CLOSE_RUNNING "un."

Section "${APP}" SEC_APP
  SectionIn RO
  Call CloseRunning
  SetOutPath "$INSTDIR"
  ${If} ${FileExists} "$INSTDIR\${EXE}"  ; ours: an older version's modules don't linger
    RMDir /r "$INSTDIR\_internal"
  ${EndIf}
  File /r "${SRC}\*"  ; a backslash: makensis on Windows takes no "/" here (on Linux it turns into one)
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\${APP}.lnk" "$INSTDIR\${EXE}"

  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "${APP}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "${PUBLISHER}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\${EXE}"
  WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegDWORD HKCU "${UNINST_KEY}" "EstimatedSize" $0
SectionEnd

Section /o "$(SecDesktop)" SEC_DESKTOP
  CreateShortcut "$DESKTOP\${APP}.lnk" "$INSTDIR\${EXE}"
SectionEnd

Section "$(SecMenu)" SEC_MENU
SectionEnd

Section "$(SecCommand)" SEC_COMMAND
SectionEnd

; The two boxes are exactly what's on: unticked on a reinstall turns it off. The fluxa-code://
; link has no box: it only opens the editor, which asks the person before doing anything.
Section "-Integrations"
  StrCpy $0 "link"
  ${If} ${SectionIsSelected} ${SEC_MENU}
    StrCpy $0 "$0,menu"
  ${EndIf}
  ${If} ${SectionIsSelected} ${SEC_COMMAND}
    StrCpy $0 "$0,command"
  ${EndIf}
  ${IfNot} ${SectionIsSelected} ${SEC_DESKTOP}
    Delete "$DESKTOP\${APP}.lnk"
  ${EndIf}
  ExecWait '"$INSTDIR\${EXE}" --integrate "$0" --lang $(Lang)'
SectionEnd

Section "Uninstall"
  Call un.CloseRunning
  ExecWait '"$INSTDIR\${EXE}" --integrate ""'
  Delete "$SMPROGRAMS\${APP}.lnk"
  Delete "$DESKTOP\${APP}.lnk"
  ; only what the installer put there: the folder may have been picked by hand
  RMDir /r "$INSTDIR\_internal"
  Delete "$INSTDIR\${EXE}"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${UNINST_KEY}"
SectionEnd

Function .onInit
  ${If} ${Silent}  ; MUI reads the language picked before only for its dialog
    ReadRegStr $0 HKCU "${UNINST_KEY}" "InstallerLanguage"
    ${If} $0 != ""
      StrCpy $LANGUAGE $0
    ${EndIf}
  ${Else}
    !insertmacro MUI_LANGDLL_DISPLAY
  ${EndIf}

  ; A reinstall starts from what's on now, not from the defaults: a desktop shortcut stays,
  ; and what was switched off in Settings stays off.
  ReadRegStr $0 HKCU "${UNINST_KEY}" "InstallLocation"
  ${If} $0 != ""
    ${If} ${FileExists} "$DESKTOP\${APP}.lnk"
      !insertmacro SelectSection ${SEC_DESKTOP}
    ${EndIf}
    ReadRegStr $1 HKCU "Software\Classes\Directory\shell\FluxaCode\command" ""
    ${If} $1 == ""
      !insertmacro UnselectSection ${SEC_MENU}
    ${EndIf}
    ${IfNot} ${FileExists} "$LOCALAPPDATA\FluxaCode\bin\cfx.cmd"
      !insertmacro UnselectSection ${SEC_COMMAND}
    ${EndIf}
  ${EndIf}
FunctionEnd

Function un.onInit
  !insertmacro MUI_UNGETLANGUAGE
FunctionEnd
