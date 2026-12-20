; ==========================================================================
;  FollowMe Lens Study - installer (NSIS)
;  Bouw met build.bat: die geeft /DAPPVERSION=... en /DOUTDIR=... mee,
;  uitgelezen uit de VERSION-regel in FollowMe_Lens_Study.py.
;  Los draaien kan ook: makensis /DAPPVERSION=v0.028.1 installer.nsi
; ==========================================================================
Unicode true

!ifndef APPVERSION
  !define APPVERSION "v0.028.1"
!endif
!ifndef OUTDIR
  !define OUTDIR "."
!endif

!define APPNAME "FollowMe Lens Study"
!define APPID "FollowMe-Lens-Study"
!define EXENAME "FollowMe-Lens-Study.exe"
!define PUBLISHER "Fabian Bos"
!define UNINSTKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APPID}"

!include "MUI2.nsh"
!include "x64.nsh"

Name "${APPNAME} ${APPVERSION}"
OutFile "${OUTDIR}\${APPID}-Setup-${APPVERSION}.exe"
InstallDir "$PROGRAMFILES64\${APPNAME}"
InstallDirRegKey HKLM "Software\${APPID}" "InstallDir"
RequestExecutionLevel admin
SetCompressor /SOLID lzma

!define MUI_ICON "icon.ico"
!define MUI_UNICON "icon.ico"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\${EXENAME}"
!define MUI_FINISHPAGE_RUN_TEXT "${APPNAME} starten"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Dutch"

Function .onInit
    SetShellVarContext all
    ${If} ${RunningX64}
        SetRegView 64
    ${EndIf}
FunctionEnd

Function un.onInit
    SetShellVarContext all
    ${If} ${RunningX64}
        SetRegView 64
    ${EndIf}
FunctionEnd

Section "Install"
    ; draaiende versie sluiten (auto-update)
    nsExec::Exec 'taskkill /F /IM "${EXENAME}"'
    Sleep 500

    SetOutPath "$INSTDIR"
    File "dist\${EXENAME}"
    File "icon.ico"

    WriteRegStr HKLM "Software\${APPID}" "InstallDir" "$INSTDIR"
    WriteRegStr HKLM "Software\${APPID}" "Version" "${APPVERSION}"

    ; projectbestanden (.fmls) openen met de tool
    WriteRegStr HKLM "Software\Classes\.fmls" "" "${APPID}.Project"
    WriteRegStr HKLM "Software\Classes\${APPID}.Project" "" "FollowMe Lens Study project"
    WriteRegStr HKLM "Software\Classes\${APPID}.Project\DefaultIcon" "" "$INSTDIR\icon.ico"
    WriteRegStr HKLM "Software\Classes\${APPID}.Project\shell\open\command" "" '"$INSTDIR\${EXENAME}" "%1"'

    CreateDirectory "$SMPROGRAMS\${APPNAME}"
    CreateShortCut "$SMPROGRAMS\${APPNAME}\${APPNAME}.lnk" "$INSTDIR\${EXENAME}" "" "$INSTDIR\icon.ico"
    CreateShortCut "$SMPROGRAMS\${APPNAME}\Verwijderen.lnk" "$INSTDIR\Uninstall.exe"
    CreateShortCut "$DESKTOP\${APPNAME}.lnk" "$INSTDIR\${EXENAME}" "" "$INSTDIR\icon.ico"

    WriteUninstaller "$INSTDIR\Uninstall.exe"
    WriteRegStr HKLM "${UNINSTKEY}" "DisplayName" "${APPNAME}"
    WriteRegStr HKLM "${UNINSTKEY}" "DisplayVersion" "${APPVERSION}"
    WriteRegStr HKLM "${UNINSTKEY}" "Publisher" "${PUBLISHER}"
    WriteRegStr HKLM "${UNINSTKEY}" "DisplayIcon" "$INSTDIR\icon.ico"
    WriteRegStr HKLM "${UNINSTKEY}" "InstallLocation" "$INSTDIR"
    WriteRegStr HKLM "${UNINSTKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
    WriteRegDWORD HKLM "${UNINSTKEY}" "NoModify" 1
    WriteRegDWORD HKLM "${UNINSTKEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
    nsExec::Exec 'taskkill /F /IM "${EXENAME}"'
    Delete "$INSTDIR\${EXENAME}"
    Delete "$INSTDIR\icon.ico"
    Delete "$INSTDIR\Uninstall.exe"
    RMDir "$INSTDIR"
    Delete "$SMPROGRAMS\${APPNAME}\${APPNAME}.lnk"
    Delete "$SMPROGRAMS\${APPNAME}\Verwijderen.lnk"
    RMDir "$SMPROGRAMS\${APPNAME}"
    Delete "$DESKTOP\${APPNAME}.lnk"
    DeleteRegKey HKLM "Software\Classes\.fmls"
    DeleteRegKey HKLM "Software\Classes\${APPID}.Project"
    DeleteRegKey HKLM "${UNINSTKEY}"
    DeleteRegKey HKLM "Software\${APPID}"
SectionEnd
