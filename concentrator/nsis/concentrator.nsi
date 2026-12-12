; The ecosystem concentrator's per-user installer (ecosystem-control#491, J1). It never asks for elevation: it writes only into the
; user's own profile and HKCU. A newer version installed over an older one replaces every file, then rewrites the entry points (J3).
; The partner choice (/PARTNER when silent) installs only the pinned LabVIEW Benchmark Actor VSIX into VS Code, and nothing else.
; Build: python -m concentrator.kit build --out kit-concentrator\<12-hex commit> (on Windows the pinned NSIS 3.13 of
; installer/pins.json; elsewhere the host makensis as it is, D-B1).
Unicode true
RequestExecutionLevel user
!ifndef VERSION
  !define VERSION "0.3.0"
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
!include "nsDialogs.nsh"
!include "Sections.nsh"

Var Partner
Var ChoiceFull
Var ChoicePartner

Page custom Page_choice Page_choice_Leave
Page directory Page_directory_Pre
Page instfiles
UninstPage uninstConfirm
UninstPage instfiles

Function .onInit
  SetShellVarContext current
  Call Partner_ReadCmdline
  Call Choice_Apply
FunctionEnd

Function un.onInit
  SetShellVarContext current
FunctionEnd

Section "Install" SecFull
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
  File "${PKG}\canonical.py"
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
    Delete "$SMPROGRAMS\Ecosystem\.concentrator-*.tmp"
    RMDir "$SMPROGRAMS\Ecosystem"
    Delete "$SMSTARTUP\Ecosystem Concentrator.lnk"
    Delete "$LOCALAPPDATA\Ecosystem\workstation-owui.wsb"
    Delete "$LOCALAPPDATA\Ecosystem\.concentrator-*.tmp"
    Delete "$LOCALAPPDATA\Ecosystem\status\status.json"
    Delete "$LOCALAPPDATA\Ecosystem\status\status.html"
    Delete "$LOCALAPPDATA\Ecosystem\status\server.json"
    Delete "$LOCALAPPDATA\Ecosystem\status\.concentrator-*.tmp"
    RMDir "$LOCALAPPDATA\Ecosystem\status"
    RMDir /r "$LOCALAPPDATA\Ecosystem\sandbox-kit"
    RMDir /r "$LOCALAPPDATA\Ecosystem\sandbox-exchange"
    RMDir /r "$LOCALAPPDATA\Ecosystem\canonical"
    Delete "$LOCALAPPDATA\Ecosystem\canonical.lock"
  ${EndIf}
  RMDir /r "$INSTDIR\concentrator"
  Delete "$INSTDIR\ecosystem-status.cmd"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${UNINST_KEY}"
SectionEnd

; The partner choice (labview-benchmark-actor discussion #151, K1). It works only in the plug-ins folder, which the installer deletes
; when it ends: it writes nothing under the install folder, no registry value, uninstaller, shortcut or Startup entry, and it starts
; or stops no server. It comes after the other sections because Choice_Apply needs both section indexes.
Section /o "-Partner" SecPartner
  Call Partner_Install
SectionEnd

; /PARTNER anywhere after the program path, in any case. ${GetOptions} is not used: it takes an apostrophe for a quote, so a path such
; as O'Brien would hide the switch and a silent run would install the full concentrator instead.
Function Partner_ReadCmdline
  StrCpy $Partner 0
  StrCpy $0 0
  StrCpy $1 ""
  StrCpy $3 0
  StrCpy $4 0
  ${Do}
    StrCpy $2 $CMDLINE 1 $0
    IntOp $0 $0 + 1
    StrCpy $5 0
    ${If} $2 == ""
      StrCpy $5 1
    ${ElseIf} $3 == 0
      ${If} $2 == " "
      ${OrIf} $2 == "$\t"
        StrCpy $5 1
      ${EndIf}
    ${EndIf}
    ${If} $5 == 1
      ${If} $4 > 0
      ${AndIf} $1 == "/PARTNER"
        StrCpy $Partner 1
      ${EndIf}
      ${If} $1 != ""
        IntOp $4 $4 + 1
      ${EndIf}
      StrCpy $1 ""
      ${If} $2 == ""
        ${ExitDo}
      ${EndIf}
    ${ElseIf} $2 == '"'
      IntOp $3 $3 ^ 1
    ${Else}
      StrCpy $1 "$1$2"
    ${EndIf}
  ${Loop}
FunctionEnd

Function Choice_Apply
  ${If} $Partner == 1
    SectionSetFlags ${SecFull} 0
    SectionSetFlags ${SecPartner} ${SF_SELECTED}
  ${Else}
    SectionSetFlags ${SecFull} ${SF_SELECTED}
    SectionSetFlags ${SecPartner} 0
  ${EndIf}
FunctionEnd

Function Page_choice
  nsDialogs::Create 1018
  Pop $0
  ${If} $0 == "error"
    Abort
  ${EndIf}
  ${NSD_CreateLabel} 0u 0u 100% 20u "Choose what to install, then select Next."
  Pop $0
  ${NSD_CreateFirstRadioButton} 0u 24u 100% 12u "Ecosystem Concentrator: the status server and its Start Menu and Startup entries"
  Pop $ChoiceFull
  ${NSD_CreateAdditionalRadioButton} 0u 40u 100% 12u "Partner: install LabVIEW Benchmark Actor into VS Code only"
  Pop $ChoicePartner
  ${NSD_CreateLabel} 0u 60u 100% 48u "The partner choice starts when you select Next. VS Code must already be installed. It downloads the pinned LabVIEW Benchmark Actor, checks its size and SHA-256, and installs it into VS Code. It writes no concentrator file, entry or setting, and starts or stops no server."
  Pop $0
  ${If} $Partner == 1
    ${NSD_Check} $ChoicePartner
  ${Else}
    ${NSD_Check} $ChoiceFull
  ${EndIf}
  nsDialogs::Show
FunctionEnd

Function Page_choice_Leave
  ${NSD_GetState} $ChoicePartner $0
  ${If} $0 == ${BST_CHECKED}
    StrCpy $Partner 1
  ${Else}
    StrCpy $Partner 0
  ${EndIf}
  Call Choice_Apply
FunctionEnd

; The partner choice writes nothing under the install folder, so it skips the folder page.
Function Page_directory_Pre
  ${If} $Partner == 1
    Abort
  ${EndIf}
FunctionEnd

; Exit codes 20 to 27 are the script's own (concentrator/partner/install-lba.ps1); 28 means Windows PowerShell did not run it to its end.
Function Partner_Install
  InitPluginsDir
  File "/oname=$PLUGINSDIR\install-lba.ps1" "${PKG}\partner\install-lba.ps1"
  File "/oname=$PLUGINSDIR\sandbox-kit.json" "${PKG}\sandbox-kit.json"
  DetailPrint "Partner choice: installing the pinned LabVIEW Benchmark Actor into VS Code"
  nsExec::ExecToLog '"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -InputFormat None -ExecutionPolicy Bypass -File "$PLUGINSDIR\install-lba.ps1" -Manifest "$PLUGINSDIR\sandbox-kit.json"'
  Pop $0
  ${If} $0 == 0
    DetailPrint "LabVIEW Benchmark Actor is installed into VS Code. Reload VS Code to use it."
    Return
  ${EndIf}
  StrCpy $1 $0
  ${If} $0 == "error"
    StrCpy $0 28
  ${ElseIf} $0 < 20
  ${OrIf} $0 > 27
    StrCpy $0 28
  ${EndIf}
  ${If} $0 == 28
    DetailPrint "Windows PowerShell did not run the partner script to its end (result $1)."
  ${EndIf}
  DetailPrint "LabVIEW Benchmark Actor was not installed (exit code $0). The lines above say why."
  SetErrorLevel $0
  Abort "LabVIEW Benchmark Actor was not installed (exit code $0)"
FunctionEnd
