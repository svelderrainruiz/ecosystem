; INST-REQ-124: the environment the elevated installer's children inherit (the Python bootstrap, then the filing helper).
; nsExec has no environment parameter, so CleanEnvironment edits the installer's own: every variable that would make a child load or
; run code the user chose is removed, and PSModulePath names only Windows PowerShell's own module folder (without the variable,
; Windows PowerShell searches the user's Documents module folder first). The prefixes and names are DENIED_PREFIXES and DENIED_NAMES
; in filing/run.py; StrCmp, like Windows, ignores case. A denied name is removed whole, however long: it is measured in the block and
; copied out of it, never through an NSIS variable (NSIS_MAX_STRLEN would cut it, and the cut name would be removed instead). When
; the snapshot, a copy, a removal or the PSModulePath assignment fails, the function returns with the error flag set, every copy freed
; and every register restored, and the caller starts no child.

!include "LogicLib.nsh"

!macro _ENV_DENY_PREFIX PREFIX
  StrLen $R7 "${PREFIX}"
  StrCpy $R4 $R2 $R7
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
  Push $R7
  Push $R8
  StrCpy $R8 0
  ; Copies of the names to remove are pushed above a marker and removed only after the snapshot is freed.
  Push "|end|"
  System::Call 'kernel32::GetEnvironmentStringsW()p.R0'
  ${If} $R0 == 0
    StrCpy $R8 1
  ${Else}
    StrCpy $R1 $R0
    ${Do}
      ; Each entry is "name=value" and its own length moves the pointer on, however long its value (PATH can pass NSIS_MAX_STRLEN).
      System::Call 'kernel32::lstrlenW(p R1)i.R6'
      ${If} $R6 = 0
        ${ExitDo}
      ${EndIf}
      ; The name ends at the first "=" after its first character: the per-drive entries ("=C:=C:\...") start with one. $R3 is its
      ; length, found in the block (FIND_FROMSTART; -1 when there is no "=", and then the whole entry is the name).
      IntPtrOp $R3 $R1 + 2
      IntOp $R4 $R6 - 1
      System::Call 'kernel32::FindStringOrdinal(i 0x00400000, p R3, i R4, w "=", i 1, i 0)i.R3'
      ${If} $R3 < 0
        StrCpy $R3 $R4
      ${EndIf}
      IntOp $R3 $R3 + 1
      ; $R2 is the name, or its first NSIS_MAX_STRLEN - 1 characters: enough for every prefix, and no denied name is that long.
      IntOp $R4 $R3 + 1
      ${If} $R4 > ${NSIS_MAX_STRLEN}
        StrCpy $R4 ${NSIS_MAX_STRLEN}
      ${EndIf}
      System::Call 'kernel32::lstrcpynW(w .R2, p R1, i R4)'
      StrCpy $R5 0
      !insertmacro _ENV_DENY_PREFIX "COR_"
      !insertmacro _ENV_DENY_PREFIX "CORECLR_"
      !insertmacro _ENV_DENY_PREFIX "COMPLUS_"
      !insertmacro _ENV_DENY_PREFIX "DOTNET_"
      !insertmacro _ENV_DENY_PREFIX "PYTHON"
      !insertmacro _ENV_DENY_PREFIX "GIT_"
      !insertmacro _ENV_DENY_PREFIX "GCM_"
      !insertmacro _ENV_DENY_PREFIX "OPENSSL_"
      !insertmacro _ENV_DENY_NAME "PSMODULEPATH"
      !insertmacro _ENV_DENY_NAME "NODE_OPTIONS"
      !insertmacro _ENV_DENY_NAME "SSH_ASKPASS"
      !insertmacro _ENV_DENY_NAME "SSLKEYLOGFILE"
      ${If} $R5 = 1
        IntOp $R4 $R3 + 1
        IntOp $R7 $R4 * 2
        System::Call 'kernel32::LocalAlloc(i 0, i R7)p.R7'
        ${If} $R7 == 0
          StrCpy $R8 1
          ${ExitDo}
        ${EndIf}
        System::Call 'kernel32::lstrcpynW(p R7, p R1, i R4)'
        Push $R7
      ${EndIf}
      IntOp $R6 $R6 + 1
      IntOp $R6 $R6 * 2
      IntPtrOp $R1 $R1 + $R6
    ${Loop}
    System::Call 'kernel32::FreeEnvironmentStringsW(p R0)'
  ${EndIf}
  ${Do}
    Pop $R7
    ${If} $R7 == "|end|"
      ${ExitDo}
    ${EndIf}
    System::Call 'kernel32::SetEnvironmentVariableW(p R7, p 0)i.R4'
    ${If} $R4 = 0
      StrCpy $R8 1
    ${EndIf}
    System::Call 'kernel32::LocalFree(p R7)'
  ${Loop}
  System::Call 'kernel32::SetEnvironmentVariableW(w "PSModulePath", w "$SYSDIR\WindowsPowerShell\v1.0\Modules")i.R4'
  ${If} $R4 = 0
    StrCpy $R8 1
  ${EndIf}
  ClearErrors
  ${If} $R8 = 1
    SetErrors
  ${EndIf}
  Pop $R8
  Pop $R7
  Pop $R6
  Pop $R5
  Pop $R4
  Pop $R3
  Pop $R2
  Pop $R1
  Pop $R0
FunctionEnd
