; The ecosystem filing kit (ecosystem#106): a per-machine installer that detects VIPM and LabVIEW 2026 Q3 64-bit (NI products are never
; installed), installs VS Code and Node 24+ (not the LabVIEW Benchmark Actor extension: extensions are per user), clones the IE and AF plugins copies at their pinned
; commits, and writes the detection receipt, filing.json and the machine inventory SBOM under %ProgramData%\VITechnologies\ecosystem.
; Running it again repairs: every step is checked first and the three files are rewritten from the machine as it is now.
; The pinned Python 3.14 (all users) is installed first when the machine has none; the helper then runs from the install folder.
; Build: python -m filing.kit build --out kit-filing\<12-hex commit> (pinned NSIS 3.13 of installer/pins.json).
Unicode true
RequestExecutionLevel admin
!ifndef VERSION
  !define VERSION "0.1.0"
!endif
!ifdef OUTFILE
  OutFile "${OUTFILE}"
!else
  OutFile "ecosystem-filing-setup.exe"
!endif
!define PRODUCT "Ecosystem Filing Kit"
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\EcosystemFilingKit"
!define PYTHON_KEY "SOFTWARE\Python\PythonCore\3.14\InstallPath"
!define PKG ".."

Name "${PRODUCT} ${VERSION}"
Caption "${PRODUCT} ${VERSION} Setup"
UninstallCaption "${PRODUCT} ${VERSION} Uninstall"
BrandingText "${PRODUCT} ${VERSION}"
InstallDir "$PROGRAMFILES64\VITechnologies\ecosystem-filing"
ShowInstDetails show
ShowUninstDetails show
VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=0 "ProductName" "${PRODUCT}"
VIAddVersionKey /LANG=0 "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=0 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=0 "FileDescription" "${PRODUCT} per-machine installer"
VIAddVersionKey /LANG=0 "LegalCopyright" "BSD Zero Clause License (see LICENSE)"

!include "LogicLib.nsh"
!include "x64.nsh"
!include "environment.nsh"

Var Python

Page instfiles
UninstPage uninstConfirm
UninstPage instfiles

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP|MB_OK "The filing kit needs 64-bit Windows." /SD IDOK
    SetErrorLevel 2
    Quit
  ${EndIf}
  SetShellVarContext all
  SetRegView 64
FunctionEnd

Function un.onInit
  SetShellVarContext all
  SetRegView 64
FunctionEnd

Function ReadPython
  ; Preserves $0, which the caller may hold (the bootstrap's exit code).
  Push $0
  StrCpy $Python ""
  ReadRegStr $0 HKLM "${PYTHON_KEY}" "ExecutablePath"
  ${If} $0 != ""
  ${AndIf} ${FileExists} "$0"
    StrCpy $Python "$0"
  ${EndIf}
  Pop $0
FunctionEnd

Section "Install"
  InitPluginsDir
  SetOverwrite on
  RMDir /r "$INSTDIR\filing"
  SetOutPath "$INSTDIR\filing"
  File "${PKG}\__init__.py"
  File "${PKG}\__main__.py"
  File "${PKG}\acl.py"
  File "${PKG}\detect.py"
  File "${PKG}\provision.py"
  File "${PKG}\run.py"
  File "${PKG}\sbom.py"
  File "${PKG}\pins.json"
  File "${PKG}\README.md"
  ; The known-answer probe VI (ecosystem#181); the helper runs it only while it matches its size and sha256 in pins.json.
  SetOutPath "$INSTDIR\filing\probe"
  File "${PKG}\probe\activation-probe.vi"
  SetOutPath "$INSTDIR"
  File "bootstrap-python.ps1"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  ; The entry is written before the helper runs, so the inventory's installed programs (subject 3) list this kit on the first run too.
  WriteRegStr HKLM "${UNINST_KEY}" "DisplayName" "${PRODUCT}"
  WriteRegStr HKLM "${UNINST_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKLM "${UNINST_KEY}" "Publisher" "ecosystem"
  WriteRegStr HKLM "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${UNINST_KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKLM "${UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKLM "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKLM "${UNINST_KEY}" "NoRepair" 1

  ; Before the first nsExec: the bootstrap and the helper run as administrator with what is left of this environment.
  Call CleanEnvironment
  ${If} ${Errors}
    DetailPrint "The environment the bootstrap would inherit could not be cleaned: nothing was started, and no receipt, filing.json or inventory was written (the kit files and its uninstall entry are in place)."
    SetErrorLevel 5
    Abort "The environment could not be cleaned."
  ${EndIf}
  Call ReadPython
  ${If} $Python == ""
    DetailPrint "Installing the pinned Python 3.14 for all users (size and sha256 checked first)"
    ; The kit is 32-bit, so $SYSDIR's powershell.exe would be the SysWOW64 one, which searches the user's Documents module folder
    ; first even with the PSModulePath set above (INST-REQ-124): the bootstrap runs in the 64-bit Windows PowerShell.
    ${DisableX64FSRedirection}
    nsExec::ExecToLog '"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "$INSTDIR\bootstrap-python.ps1" -Pins "$INSTDIR\filing\pins.json"'
    ${EnableX64FSRedirection}
    Pop $1
    Call ReadPython
    ${If} $1 == 44
      DetailPrint "The Python installer did not finish in time and was ended (bootstrap exit 44)."
    ${ElseIf} $1 == 46
      DetailPrint "The Python installer did not finish in time and could not be ended for certain: it, or a process it started, may still be running (bootstrap exit 46)."
    ${ElseIf} $1 == 45
      DetailPrint "No download folder only administrators can use could be made under the Windows Temp folder (bootstrap exit 45)."
    ${EndIf}
    ${If} $1 != 0
    ${OrIf} $Python == ""
      DetailPrint "Python 3.14 is not available (bootstrap exit $1): no receipt, filing.json or inventory was written."
      SetErrorLevel 4
      Abort "Python 3.14 could not be installed."
    ${EndIf}
  ${EndIf}

  DetailPrint "Detecting, installing and writing the receipt, filing.json and the machine inventory"
  SetOutPath "$INSTDIR"
  ; -E -s -B: no PYTHON* variables, no user site-packages, no bytecode written; the helper imports from the install folder (cwd).
  nsExec::ExecToLog '"$Python" -E -s -B -m filing setup --program-data "$APPDATA\VITechnologies\ecosystem" --kit-exe "$EXEPATH" --kit-version ${VERSION}'
  Pop $0
  ${If} $0 == 0
    DetailPrint "Filing setup complete. The receipt says whether filing is possible on this machine."
  ${ElseIf} $0 == 3
    DetailPrint "Some steps failed, or the helper refused to write; the lines above name each file it wrote and why. Run the kit again to repair."
    SetErrorLevel 3
  ${Else}
    DetailPrint "The filing helper ended with $0."
    SetErrorLevel 3
  ${EndIf}
SectionEnd

Section "Uninstall"
  ; The receipt, filing.json, the inventory and the plugins copies under ProgramData stay: LBA reads them and a reinstall repairs them.
  RMDir /r "$INSTDIR\filing"
  Delete "$INSTDIR\bootstrap-python.ps1"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKLM "${UNINST_KEY}"
SectionEnd
