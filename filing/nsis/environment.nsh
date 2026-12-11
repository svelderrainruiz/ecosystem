; INST-REQ-124: the environment the elevated installer's children inherit (the Python bootstrap, then the filing helper).
; nsExec has no environment parameter, so CleanEnvironment edits the installer's own: every variable that would make a child load or
; run code the user chose is removed, and PSModulePath names only Windows PowerShell's own module folder (without the variable,
; Windows PowerShell searches the user's Documents module folder first). The prefixes and names are DENIED_PREFIXES and DENIED_NAMES
; in filing/run.py; StrCmp, like Windows, ignores case.

!include "LogicLib.nsh"

!macro _ENV_DENY_PREFIX PREFIX
  StrLen $R3 "${PREFIX}"
  StrCpy $R4 $R2 $R3
  StrCmp $R4 "${PREFIX}" 0 +2
    StrCpy $R5 1
!macroend

!macro _ENV_DENY_NAME NAME
  StrCmp $R2 "${NAME}" 0 +2
    StrCpy $R5 1
!macroend

Function CleanEnvironment
  Push $R0
  Push $R1
  Push $R2
  Push $R3
  Push $R4
  Push $R5
  Push $R6
  ; The names to remove are pushed above a marker and removed only after the snapshot is freed.
  Push "|end|"
  System::Call 'kernel32::GetEnvironmentStringsW()p.R0'
  StrCpy $R1 $R0
  ${Do}
    ; Each entry is "name=value" and its own length moves the pointer on: a value longer than NSIS_MAX_STRLEN (PATH can be) is only
    ; truncated in the copy read here.
    System::Call 'kernel32::lstrlenW(p R1)i.R6'
    ${If} $R6 = 0
      ${ExitDo}
    ${EndIf}
    System::Call 'kernel32::lstrcpynW(w .R2, p R1, i ${NSIS_MAX_STRLEN})'
    ; The name ends at the first "=" after its first character: the per-drive entries ("=C:=C:\...") start with one.
    StrCpy $R3 1
    ${Do}
      StrCpy $R4 $R2 1 $R3
      ${If} $R4 == "="
      ${OrIf} $R4 == ""
        ${ExitDo}
      ${EndIf}
      IntOp $R3 $R3 + 1
    ${Loop}
    StrCpy $R2 $R2 $R3
    StrCpy $R5 0
    !insertmacro _ENV_DENY_PREFIX "COR_"
    !insertmacro _ENV_DENY_PREFIX "CORECLR_"
    !insertmacro _ENV_DENY_PREFIX "COMPLUS_"
    !insertmacro _ENV_DENY_PREFIX "DOTNET_"
    !insertmacro _ENV_DENY_PREFIX "PYTHON"
    !insertmacro _ENV_DENY_PREFIX "GIT_"
    !insertmacro _ENV_DENY_PREFIX "GCM_"
    !insertmacro _ENV_DENY_NAME "PSMODULEPATH"
    !insertmacro _ENV_DENY_NAME "NODE_OPTIONS"
    !insertmacro _ENV_DENY_NAME "SSH_ASKPASS"
    !insertmacro _ENV_DENY_NAME "SSLKEYLOGFILE"
    ${If} $R5 = 1
      Push $R2
    ${EndIf}
    IntOp $R6 $R6 + 1
    IntOp $R6 $R6 * 2
    IntPtrOp $R1 $R1 + $R6
  ${Loop}
  System::Call 'kernel32::FreeEnvironmentStringsW(p R0)'
  ${Do}
    Pop $R2
    ${If} $R2 == "|end|"
      ${ExitDo}
    ${EndIf}
    System::Call 'kernel32::SetEnvironmentVariableW(w R2, p 0)'
  ${Loop}
  System::Call 'kernel32::SetEnvironmentVariableW(w "PSModulePath", w "$SYSDIR\WindowsPowerShell\v1.0\Modules")'
  Pop $R6
  Pop $R5
  Pop $R4
  Pop $R3
  Pop $R2
  Pop $R1
  Pop $R0
FunctionEnd
