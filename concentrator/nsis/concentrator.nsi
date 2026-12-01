; The ecosystem concentrator's per-user installer (ecosystem-control#491, J1). It never asks for elevation: it writes only into the
; user's own profile and HKCU. A newer version installed over an older one replaces every file, then rewrites the entry points (J3).
; Build: python -m concentrator.kit build --out kit-concentrator\<12-hex commit> (pinned NSIS 3.10 of installer/pins.json).
Unicode true
RequestExecutionLevel user
!ifndef VERSION
  !define VERSION "0.1.4"
!endif
!ifdef OUTFILE
  OutFile "${OUTFILE}"
!else
  OutFile "concentrator-installer.exe"
!endif
!define PRODUCT "Ecosystem Concentrator"
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\EcosystemConcentrator"
!define PKG ".."

Name "${PRODUCT} ${VERSION}"
Caption "${PRODUCT} ${VERSION} Setup"
UninstallCaption "${PRODUCT} ${VERSION} Uninstall"
BrandingText "${PRODUCT} ${VERSION}"
InstallDir "$LOCALAPPDATA\Programs\EcosystemConcentrator"
InstallDirRegKey HKCU "${UNINST_KEY}" "InstallLocation"
ShowInstDetails show
ShowUninstDetails show
VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=0 "ProductName" "${PRODUCT}"
VIAddVersionKey /LANG=0 "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=0 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=0 "FileDescription" "${PRODUCT} per-user installer"
VIAddVersionKey /LANG=0 "LegalCopyright" "BSD Zero Clause License (see LICENSE)"

!include "LogicLib.nsh"

Page directory
Page instfiles
UninstPage uninstConfirm
UninstPage instfiles

Function .onInit
  SetShellVarContext current
FunctionEnd

Function un.onInit
  SetShellVarContext current
FunctionEnd

Section "Install"
  SetOverwrite on
  ; A server from an older version keeps running its old code; stop it before its files are replaced.
  ${If} ${FileExists} "$INSTDIR\ecosystem-status.cmd"
    nsExec::ExecToLog '"$SYSDIR\cmd.exe" /c ""$INSTDIR\ecosystem-status.cmd" stop"'
    Pop $0
  ${EndIf}
  RMDir /r "$INSTDIR\concentrator"
  Delete "$INSTDIR\ecosystem-status.cmd"
  SetOutPath "$INSTDIR\concentrator"
  File "${PKG}\__init__.py"
  File "${PKG}\__main__.py"
  File "${PKG}\cli.py"
  File "${PKG}\collectors.py"
  File "${PKG}\config.py"
  File "${PKG}\masking.py"
  File "${PKG}\render.py"
  File "${PKG}\persona.py"
  File "${PKG}\server.py"
  File "${PKG}\shortcuts.py"
  File "${PKG}\concentrator.example.json"
  File "${PKG}\sandbox-kit.json"
  File "${PKG}\README.md"
  ; The persona's own sandbox scripts; the third-party kit they use is downloaded on first use against sandbox-kit.json.
  SetOutPath "$INSTDIR\concentrator\sandbox"
  File "${PKG}\sandbox\sandbox-logon.ps1"
  File "${PKG}\sandbox\open-viewer.ps1"
  File "${PKG}\sandbox\series-probe.js"
  SetOutPath "$INSTDIR"
  File "ecosystem-status.cmd"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  DetailPrint "Writing the Start Menu and Startup entries from the local configuration"
  nsExec::ExecToLog '"$SYSDIR\cmd.exe" /c ""$INSTDIR\ecosystem-status.cmd" shortcuts"'
  Pop $0
  ${If} $0 != 0
    DetailPrint "The shortcuts step ended with $0. Fix the line above, then run: ecosystem-status.cmd shortcuts"
    SetErrorLevel 3
  ${EndIf}
  ; The uninstall entry comes last: a script polling DisplayVersion sees the new version only once files and entries are in place.
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "${PRODUCT}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "ecosystem"
  WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "${UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair" 1
  ; Start the server now, as the Startup entry will at the next logon. A test install whose entries go elsewhere starts nothing,
  ; even when a real install's entry sits in the Startup folder.
  ReadEnvStr $1 ECOSYSTEM_STARTUP_DIR
  ${If} $1 == ""
  ${AndIf} ${FileExists} "$SMSTARTUP\Ecosystem Concentrator.lnk"
    ExecShell "open" "$SMSTARTUP\Ecosystem Concentrator.lnk"
  ${EndIf}
SectionEnd

Section "Uninstall"
  ; Stop the server this installation started, so nothing serves or rewrites the status once the files are gone.
  nsExec::ExecToLog '"$SYSDIR\cmd.exe" /c ""$INSTDIR\ecosystem-status.cmd" stop"'
  Pop $0
  nsExec::ExecToLog '"$SYSDIR\cmd.exe" /c ""$INSTDIR\ecosystem-status.cmd" shortcuts --remove"'
  Pop $0
  ; Without Python the entries are removed from their default places; the configuration file and secrets stay in every case.
  ${If} $0 != 0
    Delete "$SMPROGRAMS\Ecosystem\Ecosystem Status.url"
    Delete "$SMPROGRAMS\Ecosystem\Laptop Open WebUI.url"
    Delete "$SMPROGRAMS\Ecosystem\Workstation Open WebUI (Sandbox).lnk"
    Delete "$SMPROGRAMS\Ecosystem\Benchmark Actor Persona (Sandbox).lnk"
    RMDir "$SMPROGRAMS\Ecosystem"
    Delete "$SMSTARTUP\Ecosystem Concentrator.lnk"
    Delete "$LOCALAPPDATA\Ecosystem\workstation-owui.wsb"
    Delete "$LOCALAPPDATA\Ecosystem\status\status.json"
    Delete "$LOCALAPPDATA\Ecosystem\status\status.html"
    Delete "$LOCALAPPDATA\Ecosystem\status\server.json"
    RMDir "$LOCALAPPDATA\Ecosystem\status"
    RMDir /r "$LOCALAPPDATA\Ecosystem\sandbox-kit"
    RMDir /r "$LOCALAPPDATA\Ecosystem\sandbox-exchange"
  ${EndIf}
  RMDir /r "$INSTDIR\concentrator"
  Delete "$INSTDIR\ecosystem-status.cmd"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${UNINST_KEY}"
SectionEnd
