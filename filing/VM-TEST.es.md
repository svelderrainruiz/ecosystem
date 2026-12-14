# Probar el kit de filing en Windows

Estas ejecuciones son trabajo del operador (ecosystem#106). **Todavía no están hechas**: las pruebas unitarias de `tests/test_filing.py`
se ejecutan sin ningún host Windows, contra un registro falso y programas falsos. Anota el resultado de cada ejecución en ecosystem#106
junto con la línea SHA256SUMS del kit. No adjuntes el recibo de un portátil real a un issue público: envía solo los campos que se piden
abajo.

## 0. Antes de empezar

1. **FK-0.1** Construye el kit desde un clon nuevo en el que nadie más pueda escribir:
   <!-- en-sha256: 8bbcc9135f683e7617409f89bb09ed387b0728f39cee2c790e089095a6c90cca -->

   ```
   python -m filing.kit build --out kit-filing\<12-hex commit>
   ```

2. **FK-0.2** Verifica el kit. La construcción detecta tus propias ediciones de archivos rastreados, no los cambios de cualquier
   <!-- en-sha256: 81e04527bfa4b7d44d5e8619ba6d72ea075df06ac00f33b48f99c831e96c5767 -->
   otra persona que pueda escribir en el clon, en su carpeta `.git` o en los archivos que git ignora:

   ```
   python -m filing.kit verify kit-filing\<12-hex commit>
   ```

## 1. Windows Sandbox: la ruta de rechazo

Windows Sandbox no tiene software de NI ni VIPM, así que ejercita la ruta de rechazo. También ejercita el arranque de Python, las
instalaciones de VS Code y Node, y los clones.

1. **FK-1.1** Inicia Windows Sandbox con la red activada. Monta la carpeta del kit como solo lectura.
   <!-- en-sha256: 142314c660b5b60f45ee550f5771b22b29ef6290a85b1386a19deec5b08e59eb -->
2. **FK-1.2** Un Sandbox nuevo no tiene Git, así que esta ejecución ejercita la instalación de Git: no instales Git a mano primero.
   <!-- en-sha256: b2ced7b8fc06478bb1f15b59dad80d5b4f29361dd165cc4e7393bd4e4c386b90 -->
   El registro debe decir `git: installed`, `C:\Program Files\Git\cmd\git.exe` debe existir después y la ejecución debe llegar
   hasta las copias.
3. **FK-1.3** En un PowerShell elevado, ejecuta `$p = Start-Process <kit>\ecosystem-filing-setup.exe -ArgumentList '/S' -Wait
   <!-- en-sha256: ea283f65252ec3481f51194ab98c05a2a1fb7f8a6767a15989a980f710f51f58 -->
   -PassThru`. El código de salida es `$p.ExitCode`. Para probar también la rama Community, instala primero VIPM Community y define
   `$env:VIPM_COMMUNITY_EDITION = '1'` en ese PowerShell antes de iniciar el kit.
4. **FK-1.4** Comprueba:
   <!-- en-sha256: 3e902404ec95dc16fcdc7789d2bc02dcf5c4efb7ff28ee30730465449bb7f870 -->
   - el código de salida es 0;
   - el registro dice `git: installed` y el `steps.git` del recibo es `{"state": "ready"}`;
   - `C:\ProgramData\VITechnologies\ecosystem\receipts\detection.json` tiene `capabilities.prerequisitesMet` en false y
     `refusalReasons` `["vipm-absent", "labview-absent"]`, o `vipm-not-pro` con VIPM Community;
   - `py -3.14 -m filing validate C:\ProgramData\VITechnologies\ecosystem\filing.json` y lo mismo para
     `sbom\inventory.cdx.json` no imprimen nada y salen con 0. Ejecútalos desde `C:\Program Files\VITechnologies\ecosystem-filing`;
   - `filing.json` enumera las dos copias, y `git -C <copy> rev-parse HEAD` es igual al commit de `filing\pins.json`;
   - el recibo y el inventario no contienen ningún `WDAGUtilityAccount`, ninguna ruta `C:\Users\` y ningún número de serie;
   - no existe ningún archivo llamado `machine.cdx.json` en ningún lugar bajo `C:\Users`, y el `settings.json` de usuario de VS
     Code está sin cambios o no existe;
   - `icacls C:\ProgramData\VITechnologies\ecosystem` muestra solo a Administrators y SYSTEM con control total y a Users con
     lectura y ejecución, y el propietario de la carpeta (`(Get-Item C:\ProgramData\VITechnologies\ecosystem).GetAccessControl().Owner`)
     es Administrators, y `(Get-Item C:\ProgramData\VITechnologies\ecosystem).GetAccessControl().AreAccessRulesProtected` es
     `True`; `C:\ProgramData\VITechnologies` muestra lo mismo, porque el kit da a cada carpeta que crea la lista de permitidos
     en el momento de crearla;
   - cuando `C:\ProgramData\VITechnologies` lo creó primero un usuario estándar (o es un punto de unión), la ejecución se
     rechaza con `could not be made admin-only (owner)` (o `reparse-point`) y no escribe nada;
   - cuando `C:\ProgramData\VITechnologies\ecosystem` lo creó primero un PowerShell elevado con
     `New-Item -ItemType Directory` (por lo que hereda los permisos que permiten escribir a Users), la ejecución se rechaza con
     `could not be made admin-only (writable)`, no escribe nada, y `icacls` muestra los permisos de esa carpeta sin cambios;
   - como usuario estándar, crear un archivo en `C:\ProgramData\VITechnologies\ecosystem\plugins` falla con acceso denegado;
   - `C:\ProgramData\VITechnologies\ecosystem\downloads` existe y está vacía (los instaladores de VS Code y Node se borraron
     después de ejecutarse), `icacls` la muestra con las mismas entradas que `ecosystem`, y como usuario estándar crear un
     archivo en ella falla con acceso denegado; `Get-ChildItem C:\Windows\Temp -Filter 'ecosystem-filing-*'` en el PowerShell
     elevado no lista nada (el arranque de Python borró su carpeta de descargas) (ecosystem#112);
   - `receipts`, `sbom` y `plugins` existen y `icacls` muestra cada una con las mismas entradas que `ecosystem`, incluida
     `OWNER RIGHTS:(OI)(CI)(RX)`, y el propietario de cada una (`(Get-Item <folder>).GetAccessControl().Owner`) es
     Administrators y su `AreAccessRulesProtected` es `True` (ecosystem#120). Un kit construido antes de ecosystem#120 creó estas
     tres sin la lista de permitidos (entradas heredadas): en una máquina donde se ejecutó un kit así, quita primero las tres
     carpetas, o espera el rechazo `could not be made admin-only (inherited)`.
   - ejecutar `bootstrap-python.ps1` desde `C:\Program Files\VITechnologies\ecosystem-filing` en un PowerShell no elevado con
     `-Pins` puesto en `filing\pins.json` termina con el código de salida 45 y no descarga nada.
5. **FK-1.5** Como usuario del Sandbox, en un VS Code no elevado, instala LBA: `code --install-extension
   <!-- en-sha256: 6b287f700b0a089e263972058a2d0500d96b97e8a19fb577d1c39a36645b400b -->
   svelderrainruiz.labview-benchmark-actor`, y luego comprueba que `code --list-extensions` lo enumera. El kit no hace este paso:
   las extensiones son por usuario (`extension.state` es `skipped` en el recibo).
6. **FK-1.6** Ejecuta el kit una segunda vez. Comprueba que el código de salida es el mismo, que el registro ahora dice
   <!-- en-sha256: 975bfe64c575b3088ed347ee068d5ebfe574dcbc912daccfd991139800ac8457 -->
   `git: present` y que los tres archivos tienen los mismos bytes y las mismas fechas de modificación: la repetición es
   idempotente.
7. **FK-1.7** Con Git, simula una extracción interrumpida. En un PowerShell elevado, borra
   <!-- en-sha256: 6629ad1389d6c8934f02628cb93050605fb557d68da55f80db1d7f2c8ba6820b -->
   `C:\ProgramData\VITechnologies\ecosystem\plugins\<copy>\.git\index` y crea un `.git\index.lock` vacío junto a él, y luego
   ejecuta el kit otra vez. Comprueba que el código de salida es 0, que `index.lock` ya no existe, que el `HEAD` de la copia es
   igual a su versión fijada y que `filing.json` todavía la enumera: la copia se borró y se clonó de nuevo.

## 2. Una máquina con VIPM Pro y LabVIEW 2026 Q3 de 64 bits

**Antes de empezar en esta sección.** Cada uno de estos tres puntos es un requisito previo que falta, nunca un fallo de activación
de LabVIEW:

- **VI Server TCP/IP** está activado, como en el paso 1. Sin él, todas las llamadas a la CLI de LabVIEW fallan con el error -350000.
- **Git para Windows.** El kit instala la versión fijada de Git para Windows para todos los usuarios cuando no encuentra Git en
  Program Files (ecosystem#108). Un kit construido antes de ese cambio no instala Git: en una máquina virtual nueva sin Git, un kit
  así termina con el código de salida 3 y `pluginsCopies` failed con `git-missing`. Instala a mano el instalador de 64 bits de Git
  para Windows, o construye el kit desde un commit que tenga ecosystem#108, y luego ejecuta el kit otra vez.
- **Un único LabVIEW 2026 Q3 de 64 bits responde en el puerto 3363, el único `LabVIEW.exe` que la llamada nombra con
  `-LabVIEWPath`.** El error `-350003` de la CLI no es `-350000`: significa que la instancia que responde en el puerto 3363 no es
  la instancia que pidió la llamada, porque otra versión de LabVIEW o una segunda copia iniciada a mano es dueña del puerto. Es una
  discrepancia de destino, que un tiempo de espera de conexión más largo u otro reintento no pueden corregir. Comprueba qué
  `LabVIEW.exe` es dueño del puerto (pestaña Detalles del Administrador de tareas), ciérralo y luego ejecuta el kit otra vez.

1. **FK-2.1** En LabVIEW 2026 Q3, activa TCP/IP en Tools » Options » VI Server con el puerto 3363, pulsa OK y cierra LabVIEW. La
   <!-- en-sha256: 1053513ab63edcffe2dca3f921ab371ae00eefb77999909c947ad367b2618167 -->
   sonda necesita VI Server TCP/IP en ese puerto, y el kit solo lee `LabVIEW.ini`: nunca activa ese ajuste por sí mismo
   (ecosystem#187; sin él, todas las llamadas a la CLI de LabVIEW fallan con el error -350000, que no es el arranque lento de
   ecosystem#183). Cierra también VIPM y luego ejecuta el kit con privilegios elevados.
2. **FK-2.2** Ejecuta primero el kit en frío: no hay ningún LabVIEW en ejecución, así que `labview.probe.labviewWasRunning` es
   <!-- en-sha256: a1d2897fb02505abe2d89c3b7b7ef17bd1bfb2d477e8e9cfe4348cb92fc71a64 -->
   false. En un arranque en frío, la CLI de LabVIEW espera a LabVIEW durante 60 segundos
   (`AfterLaunchOpenAppReferenceTimeoutInSecond`, el valor por defecto de `LabVIEWCLI.ini`) y puede entonces fallar con -350000
   mientras LabVIEW todavía está arrancando. El kit hace la misma llamada una vez más dentro del tiempo de espera de la sonda
   (ecosystem#183, cerrado por #191) y lo anota en `labview.probe.retry`: `retried`, `no-time-left`, `not-needed` o `not-run`.
   Si la sonda está `failed` después de ese reintento y el propio registro de la CLI sigue mostrando -350000, LabVIEW necesitó
   aún más tiempo: inicia LabVIEW 2026 Q3 de 64 bits a mano, espera a su ventana de inicio, ejecuta el kit otra vez (en caliente;
   `labviewWasRunning` es entonces true y `labviewClose` es `not-started-by-probe`) y anota las dos ejecuciones donde se informa
   de la ejecución: en el issue del formulario de este repositorio para un socio, en el issue de coordinación para el
   mantenedor.
3. **FK-2.3** Comprueba:
   <!-- en-sha256: fc8613e99a4ac06b1be028947c17903f831b2d85c7f832d82e1673da079e51ba -->
   - `vipm.state` es `pro`;
   - `labview.present` es true con `version` 26.3.x;
   - `labview.probe.state` es `passed` y `prerequisitesMet` es true. `not-run` con `vi-server-tcp-off`,
     `vi-server-port-mismatch` o `labview-ini-unreadable` significa que el paso 1 no está vigente en el `LabVIEW.ini` que está
     junto a `LabVIEW.exe`, y que el kit no llamó a la CLI de LabVIEW. `not-run` con `probe-vi-size-mismatch` o
     `probe-vi-sha256-mismatch` significa que el `filing\probe\activation-probe.vi` instalado no es aquel con el que se construyó
     el kit; `failed` con `exit-code` o `timeout` significa que la CLI de LabVIEW no pudo ejecutarlo, y el propio registro de la
     CLI dice por qué (el error 1031 de LabVIEW significa que el panel de conectores del VI no es aquel con el que RunVI lo abre;
     allí -350000 es el arranque lento del paso 2; -350003 es la discrepancia de destino nombrada en Antes de empezar);
   - `labview.probe.labviewWasRunning` es false y `labview.probe.labviewClose` es `closed`, y después de la instalación no
     queda ningún proceso de LabVIEW que no estuviera en ejecución antes (la pestaña Detalles del Administrador de tareas no
     lista ningún `LabVIEW.exe`): la sonda cierra el LabVIEW que inició su llamada (ecosystem#183). `close-failed` o
     `still-running` significa que la CLI de LabVIEW no pudo cerrarlo; el kit nunca termina un proceso por sí mismo, así que
     cierra ese LabVIEW a mano;
   - el inventario enumera las dos copias (sujeto 2), los programas de la máquina (sujeto 3) y el kit (sujeto 4). Su hash del
     kit es igual a la línea SHA256SUMS del kit.
4. **FK-2.4** Ejecuta el kit otra vez: los tres archivos no cambian.
   <!-- en-sha256: ce9f13bb49ae0f9573f75c80dffdd586fca59d7adefb94ace3b86469347d8234 -->
5. **FK-2.5** Como usuario de la máquina (sin elevar), instala LBA en VS Code si todavía no está: `code --install-extension
   <!-- en-sha256: 8fc1764c3013e0ee9305f0de8002931cb098ef3e033b78970c225460301ea7a6 -->
   svelderrainruiz.labview-benchmark-actor`. El kit nunca lo instala.
6. **FK-2.6** Inicia una captura en LBA y comprueba que LBA fusiona el inventario en su propio `machine.cdx.json`
   <!-- en-sha256: 1176efd748847501c84c465c762656467ee2d9a178486c7d082473bb206cb2e8 -->
   (labview-benchmark-actor#247). Esa comprobación corresponde a LBA: el kit no escribe ese archivo.
7. **FK-2.7** Informa en ecosystem#106: la línea SHA256SUMS del kit, los códigos de salida de las dos ejecuciones,
   <!-- en-sha256: fc907ba5bb884ea2f86a2e110bb8014282d29f2e5ab316e832fd59d265c90d92 -->
   `capabilities`, el estado y el motivo de la sonda, `labviewWasRunning`, `labviewClose` y `retry`, y el número de componentes
   por sujeto. No informes las rutas, el nombre de usuario ni la lista de programas.
8. **FK-2.8** Fuerza el arranque lento a propósito, para ver en esta máquina el reintento del paso 2 (ecosystem#208; solo la
   <!-- en-sha256: 4c2b2a8474b45f1e3569fb8844bbcd52e285f7cbd1ea86aaf51835c2d83c0d7f -->
   máquina virtual de VMware, nunca el portátil). Sin LabVIEW ni VIPM en ejecución, copia `LabVIEWCLI.ini`, el archivo que está
   junto al `LabVIEWCLI.exe` que usa el kit (`find_labview_cli` en `filing/detect.py`: primero Program Files (x86)), y guarda
   su SHA-256 (`Get-FileHash`). En cada sección `[LabVIEWCLI]` de ese archivo, pon
   `AfterLaunchOpenAppReferenceTimeoutInSecond` en `2`; el valor por defecto es 60. Ejecuta el kit con privilegios elevados y
   comprueba: el código de salida es 0; el propio registro de la CLI de LabVIEW muestra `-350000` una sola vez, en su primera
   llamada; `labview.probe.retry` es `retried` y `labview.probe.state` es `passed`; `labview.probe.labviewClose` es `closed`
   y `labview.probe.labviewWasRunning` es false; después no queda ningún proceso de LabVIEW. El 14 de diciembre de 2026 esta
   ejecución tardó 30,3 segundos frente a 25,9 segundos de una ejecución con la espera por defecto. Luego devuelve el ini
   desde tu copia, byte por byte, comprueba que su SHA-256 es el que guardaste y ejecuta el kit una vez más:
   `labview.probe.retry` es `not-needed` y `labview.probe.state` es `passed`. Deja el ini como estaba.

## 3. La política de propietario "Object creator" (solo la máquina virtual de VMware, nunca el portátil)

Esta política hace que la cuenta propia del administrador sea el propietario por defecto de lo que el administrador crea
(ecosystem#120). El kit responde dando a cada carpeta que crea un propietario explícito y la entrada `OWNER RIGHTS`. Compruébala
solo en la máquina virtual: cambia un ajuste de toda la máquina.

1. **FK-3.1** Toma una instantánea de la máquina virtual. En un PowerShell elevado, `New-Item -ItemType Directory
   <!-- en-sha256: f685cfb086297c59b0c1a44eb06172020d2c172b87ff03a1f7896fa292d5b0af -->
   "$env:ProgramData\owner-probe-0" | Out-Null; (Get-Item "$env:ProgramData\owner-probe-0").GetAccessControl().Owner` imprime
   `BUILTIN\Administrators` con la política por defecto.
2. **FK-3.2** `Set-ItemProperty HKLM:\SYSTEM\CurrentControlSet\Control\Lsa nodefaultadminowner 1 -Type DWord`, y luego reinicia
   <!-- en-sha256: 0f16e17ab7dcff0dc54bbac0da042e8cb5f4cac4bf92985db37707884821cb81 -->
   la máquina virtual.
3. **FK-3.3** Repite el paso 1 con `owner-probe-1`. Cuando imprime la cuenta propia del administrador, la política está vigente;
   <!-- en-sha256: f35b63e30e007085886beea429b95049c7786cc1d82b194f9d07ef44af79a48d -->
   cuando sigue imprimiendo `BUILTIN\Administrators`, Windows la ignora ahí: anota cuál de los dos casos ocurre y continúa en
   cualquier caso.
4. **FK-3.4** Quita las dos carpetas de sondeo y ejecuta dos veces el kit construido desde un commit que tiene ecosystem#120.
   <!-- en-sha256: 1e8cb10125a788802f46ed44cfc7de1fd02117ccc9743b4fb3244794aec7bc95 -->
   Anota: el código de salida de cada ejecución y, cuando una ejecución se detiene, su línea de registro; el propietario y las
   entradas de `icacls` de `ecosystem`, `receipts`, `sbom`, `plugins` y `downloads` (el propietario debe ser Administrators, las
   entradas deben incluir `OWNER RIGHTS:(OI)(CI)(RX)` y `AreAccessRulesProtected` debe ser `True`); y si la segunda ejecución
   escribió de nuevo los tres archivos (`Get-ChildItem` muestra sus horas de última escritura).
5. **FK-3.5** `Set-ItemProperty HKLM:\SYSTEM\CurrentControlSet\Control\Lsa nodefaultadminowner 0 -Type DWord` (o quita el valor
   <!-- en-sha256: cbd3a458cfda50e9976c2807766f9ec776fe557daac77a6c5d01c66338b6bad9 -->
   si antes del paso 2 no existía), reinicia la máquina virtual y quita las carpetas de sondeo.
