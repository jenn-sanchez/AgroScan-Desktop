This is a Kotlin Multiplatform project targeting Desktop (JVM).

* [/shared](./shared/src) is for code that will be shared across your Compose Multiplatform applications.
  It contains several subfolders:
  - [commonMain](./shared/src/commonMain/kotlin) is for code that’s common for all targets.
  - Other folders are for Kotlin code that will be compiled for only the platform indicated in the folder name.
    For example, if you want to use Apple’s CoreCrypto for the iOS part of your Kotlin app,
    the [iosMain](./shared/src/iosMain/kotlin) folder would be the right place for such calls.
    Similarly, if you want to edit the Desktop (JVM) specific part, the [jvmMain](./shared/src/jvmMain/kotlin)
    folder is the appropriate location.

### Base de datos (PostgreSQL + PostGIS)

Qué guarda la base, cómo se conecta, qué funciona y cómo llegan los datos del teléfono: [`docs/BASE_DE_DATOS.md`](./docs/BASE_DE_DATOS.md).

La app lee y guarda en PostgreSQL. Para configurarla en una PC nueva:

1. Crear la base (por ejemplo `dron_control`) y cargar el esquema: [`database/dron_control.sql`](./database/dron_control.sql).
   En una base creada antes, aplicar los cambios numerados en orden (`database/001_*.sql`, …).
2. Definir la conexión en la variable de entorno `AGROSCAN_DB_URL` (la contraseña no va en el código):
   ```
   setx AGROSCAN_DB_URL "jdbc:postgresql://localhost:5432/dron_control?user=postgres&password=..."
   ```
3. Reiniciar el IDE y detener el daemon de Gradle (`./gradlew --stop`) para que tomen la variable.

### Cuentas y sesión

- Sin sesión, la app muestra el login en lugar de cualquier pantalla; cada pantalla muestra solo los datos del usuario que entró.
- Las cuentas se identifican por **cédula ecuatoriana** (única) y contraseña; la contraseña se guarda como hash PBKDF2.
- La sesión queda guardada en la PC y se restaura al abrir la app **sin consultar la base** (funciona sin conexión);
  dura hasta que el usuario la cierre desde el avatar.

Detalles en [`features/login/Auth.kt`](./desktopApp/src/main/kotlin/org/agroscan/project/features/login/Auth.kt).

### Telemetría en vivo (desde el teléfono)

La app del dron manda por **UDP, puerto 8765**, la posición, batería, velocidad y estado de la misión (cada 0,5 s) y el nombre y la ruta de la misión (cada 5 s).
[`features/telemetry/TelemetryReceiver.kt`](./desktopApp/src/main/kotlin/org/agroscan/project/features/telemetry/TelemetryReceiver.kt) los recibe desde que abre la app y
los deja para la pantalla de **Telemetría** (mapa con la ruta, la estela y el dron; tarjetas de velocidad, altitud, batería, recorrido, fotos y GPS) y la tarjeta de batería de **Inicio**.

- Hay señal si llegó un paquete hace menos de 3 s; si no, la pantalla muestra "Sin señal · último dato hace N s" y la última posición en rojo.
  Debajo se ve qué parte de los datos llega ("Señal Wi-Fi con el teléfono: 97 %"), contada por los números de secuencia que faltan.
- **Registros para revisar los cortes:** la PC anota en `Documentos\AgroScan\logs\pc-AAAA-MM-DD.log` cada corte y recuperación de
  la señal, un resumen por minuto (paquetes recibidos y perdidos, estado del dron), la Red Local, la cámara y los envíos. El teléfono
  manda los suyos (con la intensidad del Wi-Fi en dBm) a `logs\telefono\`. Ver [`core/EventLog.kt`](./desktopApp/src/main/kotlin/org/agroscan/project/core/EventLog.kt)
  y [`features/telemetry/LinkMonitor.kt`](./desktopApp/src/main/kotlin/org/agroscan/project/features/telemetry/LinkMonitor.kt).
- Al encender la Red Local la app desactiva el **ahorro de energía de la zona móvil** de Windows (si no, Windows la apaga cuando cree
  que no hay nadie conectado).
- **El puerto solo existe en la red de la zona móvil:** la app lo abre en `192.168.137.1` y solo mientras la Red Local está encendida.
  Desde cualquier otra red (casa, oficina, café) no hay puerto que alcanzar.
- **Firewall sin comandos:** la primera vez que se enciende la Red Local, Windows pregunta una sola vez *"¿Permitir que esta aplicación
  haga cambios?"* → **Sí**, y la app crea dos reglas: `AgroScan telemetria xxxxxxxx` (UDP 8765) y `AgroScan registros xxxxxxxx`
  (TCP 8766), cada una solo para esa red y solo para AgroScan.
  Ver [`features/redlocal/LocalFirewall.kt`](./desktopApp/src/main/kotlin/org/agroscan/project/features/redlocal/LocalFirewall.kt).
  Si el usuario responde No, la Red Local avisa; apagarla y encenderla vuelve a preguntar.
- Solo se aceptan paquetes de la red de la zona móvil (`192.168.137.x`) y el protocolo no lleva órdenes: la PC solo lee y muestra.
  Detalle de seguridad en `docs/PROTOCOLO_PC.md` del proyecto del dron.
- **Cámara en vivo:** durante la misión, con la pantalla de Telemetría abierta, aparece una ventana pequeña con lo que mira la cámara
  del dron (~4 imágenes por segundo, 960×540). Llega por el mismo puerto que los registros (TCP 8766, ruta `/camara`): no pide otro
  permiso del Firewall. Al cerrar Telemetría, el teléfono deja de mandarla. Con un clic (o el botón ⤢) la cámara crece a la mitad
  izquierda y el mapa se reencuadra en la otra mitad; otro clic la vuelve pequeña. Ver
  [`features/camera/CameraFeed.kt`](./desktopApp/src/main/kotlin/org/agroscan/project/features/camera/CameraFeed.kt).
- Antes de despegar (al iniciar la salida) el teléfono manda también el contorno del lote, el origen, el número de salida, la altura y el modo de captura: el mapa los dibuja y la barra superior muestra "Salida 2 de 3 · 25 m · Video".
- Formato de los paquetes y cómo probar sin el teléfono: `docs/PROTOCOLO_PC.md` del proyecto del dron (la app Android).
- Sin mapa satelital todavía (el mapa dibuja ruta y estela sobre fondo liso, sin internet) y el botón "ABORTAR (RTL)" sigue sin función: no hay canal PC → dron.

### Registros de vuelo y videos (para el procesamiento)

Cada salida de una misión necesita en la PC tres cosas, que llegan por caminos distintos y se juntan en una carpeta:

```
Documentos\AgroScan\vuelos\
  2026-10-27_Finca-Sanchez_Sector-1_a1b2c3d4\     ← un vuelo (fecha, lote, misión, inicio de su UUID); vuelo.json
    salida-1\
      registro.csv     ← del teléfono, por Wi-Fi: posición cada ~200 ms
      eventos.jsonl    ← del teléfono, por Wi-Fi: las marcas (segundo del video + posición) y demás eventos
      salida.json      ← datos de la salida (incluye cuándo empezó y terminó de grabar)
      video\           ← de la microSD: los MP4 de esa salida
```

- **Registro y marcas — llegan solos.** Al terminar cada salida el teléfono los envía por HTTP (TCP 8766, solo en la Red Local) si está
  conectado; lo que se voló sin la PC cerca se envía con **Enviar vuelos pendientes** en la app del teléfono. La PC los recibe en
  [`features/flightlog/FlightLogServer.kt`](./desktopApp/src/main/kotlin/org/agroscan/project/features/flightlog/FlightLogServer.kt)
  y los guarda **una sola vez** (un reintento o un envío falso no los pisa).
- **Video — se importa de la microSD.** En **Procesamiento → Importar desde la microSD** se elige la tarjeta; cada video se **copia**
  (la tarjeta se reutiliza) a la salida en que se grabó, por la hora del archivo y la que guardó el teléfono. Los videos de vuelos
  manuales se ignoran. Supone que el teléfono y la PC están en la misma zona horaria.
- **Carpeta:** `Documentos\AgroScan` por defecto; se cambia en **Procesamiento → Carpeta de datos** (p. ej. a un disco más grande).
  Cambiarla no mueve lo ya guardado. Ver [`core/DataFolder.kt`](./desktopApp/src/main/kotlin/org/agroscan/project/core/DataFolder.kt).
- Lo que se haga después con esos archivos (extraer cuadros, ortomosaico) es de otro módulo: lee esta carpeta.
- Formato de los envíos: sección "Registros de vuelo" de `docs/PROTOCOLO_PC.md` del proyecto del dron.

### Importar los videos de la microSD

En **Procesamiento → Importar desde la microSD** (`features/flightlog/VideoImporter` y `VideoImport`):

- La tarjeta del dron se **detecta sola** (la unidad con carpeta `DCIM`, sin contar la del sistema); si hay varias o ninguna, abre el selector de carpetas, que lista también los archivos para ver que es la carpeta de los videos.
- Cada video se copia a la salida en que se grabó (por la hora; ver el comentario de `VideoImporter`). La copia es **idéntica byte a byte**: no hay compresión ni pérdida de calidad, y conserva la fecha del original.
- Muestra **porcentaje sobre el total, velocidad (MB/s) y tiempo que falta**, y tiene botón **Cancelar** (borra el video a medias).
- La importación corre en `VideoImport` (un objeto de toda la app), no en la pantalla: **cambiar de pestaña no la interrumpe** y al volver se ve cómo va.
- Se copia a un `.part` y se renombra al final, así que sacar la tarjeta a mitad nunca deja un video incompleto con el nombre final. Si se interrumpe, el video se vuelve a copiar entero (no se reanuda).
- Velocidad: la limita sobre todo el lector y el puerto USB (un lector USB 2 da ~30 MB/s; USB 3, 80–90 MB/s o más), la tarjeta, y el antivirus (Windows Defender revisa cada video grande al leerlo y escribirlo).

### Preprocesamiento de imágenes (módulo de Python)

En **Procesamiento → Vuelos recibidos**, cada salida que ya tiene su video tiene el botón **Preprocesar**. La app ejecuta por
detrás el módulo [`agroscan-preprocesamiento`](https://github.com/jeffersonagm/agroscan-preprocesamiento) (de Jefferson): saca del
video los cuadros para el mosaico (con el traslape frontal con que se planeó el vuelo; 75 % si no se conoce), revisa su calidad y corrige solo lo necesario. **Todo en esta PC, sin
internet ni servidor**; sigue aunque se cambie de pestaña y se puede cancelar. Ver
[`features/preproceso/Preprocesamiento.kt`](./desktopApp/src/main/kotlin/org/agroscan/project/features/preproceso/Preprocesamiento.kt).

- **Resultados:** `salida-N\preproceso\<video>\imagenes_procesadas\` (y `frames_originales\`). Cada video de la salida va a su
  propia carpeta, porque el módulo borra lo que hay en su carpeta al empezar y el dron parte los videos largos.
- **Dónde está:** en la carpeta [`preprocesamiento/`](./preprocesamiento) de este repositorio (traída con `git subtree`, con su
  historial). Al clonar AgroScan ya viene; no hay que descargarla aparte.
- **Cómo lo usa la app:** `--video … --salida … --mision … [--solape-frontal N] --json` (el contrato del README del módulo; el solape sale
  de los parámetros de la misión en la base, ver `PreprocesoDb`). Lee el avance línea a
  línea; el registro detallado del módulo queda en `logs\preproceso-AAAA-MM-DD.log`. **No** se le pasa `--servidor`: no se envía nada.
  Lo que el módulo escribe por su cuenta va a `%LOCALAPPDATA%\AgroScan\preproceso` (variable `AGROSCAN_PREPROCESO_DATOS`, que lee
  `preprocesamiento/src/config.py`): instalado, la carpeta del programa no se puede escribir.
- **Programando (una vez en cada PC):** instalar [Python 3.12](https://www.python.org/downloads/) (las versiones fijas del módulo lo
  piden) y ejecutar
  ```
  ./gradlew prepararPreproceso
  ```
  Crea `preprocesamiento\venv` con las librerías del módulo (OpenCV, NumPy…) y PyInstaller; `venv` no se sube a GitHub. Con
  `./gradlew :desktopApp:run` (o IntelliJ) la app usa el código de `preprocesamiento/` con ese Python: un cambio en el módulo se
  prueba sin empaquetar nada.
- **En el instalador:** `packageMsi` (y `createDistributable`) ejecutan antes `empaquetarPreproceso`, que convierte el módulo en
  `agroscan-preproceso.exe` con su propio Python y librerías (PyInstaller) y lo mete en los recursos de la app. Quien instala AgroScan
  **no necesita Python**. Ver [`PreprocessModule.kt`](./desktopApp/src/main/kotlin/org/agroscan/project/features/preproceso/PreprocessModule.kt).
- **Traer los cambios de Jefferson** (desde la raíz del repositorio, sin cambios pendientes):
  ```
  git subtree pull --prefix preprocesamiento https://github.com/jeffersonagm/agroscan-preprocesamiento.git main --squash
  ```
  `src/config.py` tiene un cambio de AgroScan (la variable `AGROSCAN_PREPROCESO_DATOS`); conviene que Jefferson lo tenga también en
  su repositorio para que el `pull` no choque.
- **Pendiente:** que las imágenes lleven GPS (el módulo hoy no sabe dónde estaba el dron; la PC tiene `registro.csv` y la hora de inicio del video en `salida.json`).

### Ortomosaicos

El menú **Ortomosaicos** tiene dos pestañas. **Creados** (la de entrada) es la biblioteca: a la izquierda los lotes y a la derecha el
historial del elegido, del más reciente al más antiguo, para ver cómo cambia el cultivo; de cada fecha se puede **ver** (zoom,
desplazamiento y el contorno del lote encima), **abrir su carpeta** o **eliminar** (con confirmación), y con dos o más fechas se pueden
**comparar** (cortina o transparencia). **Crear** lista los vuelos recibidos y en qué punto está cada uno: se eligen las salidas, los ajustes
y una revisión previa dice si se puede armar y, si no, por qué y qué hacer. Desde Procesamiento, al terminar de preprocesar aparece
**Crear ortomosaico →**, que llega a Crear con ese vuelo ya elegido.

- **Armado:** lo hace el módulo de Python [`ortomosaico/`](./ortomosaico) (de este repositorio), que la app ejecuta por detrás, en esta PC. Coloca
  cada imagen donde el GPS dice que estaba el dron, la ajusta con las vecinas por puntos en común, alinea cada fecha con la primera del lote
  y escribe un GeoTIFF georreferenciado, las **teselas para la IA** (cuadrícula fija por lote, contrato en [`docs/IA_ORTOMOSAICOS.md`](./docs/IA_ORTOMOSAICOS.md)), una vista para el visor y su
  miniatura. **La precisión absoluta es la del GPS (unos 3 m)**: se corrige la coherencia entre imágenes y entre fechas, no la posición contra el
  mapa. **Solo se probó con vuelos sintéticos**; con un vuelo real falta validarlo (lista en [`ortomosaico/README.md`](./ortomosaico/README.md)).
  Mientras se arma se ve el avance (con **Cancelar**) en las dos pestañas, y un armado que falla o se cancela no estropea el ortomosaico que
  el vuelo ya tenía.
- **Programando (una vez en cada PC):** `./gradlew prepararOrtomosaico` (Python 3.12) crea `ortomosaico/venv`. En el instalador,
  `empaquetarOrtomosaico` lo convierte en `agroscan-ortomosaico.exe`, sin que quien instala necesite Python. Sin ese entorno, **Armar** aparece
  apagado y dice qué hacer.
- **Dónde se guarda:** `Documentos\AgroScan\ortomosaicos\<lote>_<id>\<AAAA-MM-DD>_<id vuelo>\` (aparte de `vuelos\`, así borrar videos no
  borra el historial). Los archivos son la fuente de verdad (`ortomosaico.json`, `vista.jpg`, `miniatura.jpg`…); la tabla `ortomosaico` de la
  base solo los indexa. Detalle, flujo y criterios de usabilidad en [`docs/ORTOMOSAICOS.md`](./docs/ORTOMOSAICOS.md).
- **Base de datos:** si ya tienes la base creada, aplica una vez `database/002_ortomosaico.sql` (ver [`docs/BASE_DE_DATOS.md`](./docs/BASE_DE_DATOS.md)).

### Estructura de la app de escritorio

`desktopApp/src/main/kotlin/org/agroscan/project/`:

| Carpeta | Contiene |
|---|---|
| `core/` | Solo infraestructura compartida: la conexión a la base (`Database.kt`; cambiar de base no toca las consultas), la carpeta de datos (`DataFolder.kt`), la pantalla activa (`Navegacion.kt`, para que una pantalla lleve a otra), el registro de eventos (`EventLog.kt`) y el lector de JSON (`MiniJson.kt`) |
| `features/<funcionalidad>/` | Lógica y consultas de cada funcionalidad: `login`, `home`, `telemetry` (telemetría en vivo y medida de la señal), `flightlog` (registros de vuelo e importación de videos), `camera` (vista previa de la cámara), `preproceso` (ejecuta el módulo de preprocesamiento), `ortomosaico` (biblioteca, historial, revisión previa, comparación y armado: ejecuta el módulo `ortomosaico/`), `sync` (guarda en la base el historial del teléfono: lotes, misiones, vuelos), `redlocal` (zona móvil y Firewall) |
| `ui/` | Solo diseño (Compose): llama a `features`, nunca a SQL directamente |

### Running the apps

Use the run configurations provided by the run widget in your IDE's toolbar. You can also use these commands and options:

- Desktop app:
  - Hot reload: `./gradlew :desktopApp:hotRun --auto`
  - Standard run: `./gradlew :desktopApp:run`

### Instalador para Windows (.exe sin Java)

El instalador trae su propio Java (recortado a los módulos que usa la app), así que la PC donde se instala **no necesita Java**.

- **Instalador:** `./gradlew :desktopApp:packageMsi` → `desktopApp/build/compose/binaries/main/msi/AgroScan-1.0.0.msi` (~100 MB).
  Instala AgroScan con acceso en el menú Inicio y en el escritorio.
- **Carpeta portable (sin instalar):** `./gradlew :desktopApp:createDistributable` → `desktopApp/build/compose/binaries/main/app/AgroScan/`;
  se copia la carpeta entera y se abre `AgroScan.exe`.
- **Versión nueva:** subir `packageVersion` en `desktopApp/build.gradle.kts`; el instalador nuevo reemplaza al anterior
  (por el `upgradeUuid`, que no se cambia nunca).
- **Si se usa una API nueva del JDK**, revisar los `modules(...)` de `desktopApp/build.gradle.kts`
  (`./gradlew :desktopApp:suggestRuntimeModules` ayuda, pero no detecta todo: `java.management` lo pide el driver de PostgreSQL al conectar).
  Probar el `.exe` empaquetado, no solo `run`: un módulo que falta solo falla ahí.

Lo que **no** va dentro del instalador y la PC sigue necesitando: PostgreSQL con el esquema y la variable `AGROSCAN_DB_URL`
(sección "Base de datos"). El instalador no está firmado: Windows SmartScreen avisa la primera vez ("Más información → Ejecutar de todas formas").

### Running tests

Use the run button in your IDE's editor gutter, or run tests using Gradle tasks:

- Desktop tests: `./gradlew :shared:jvmTest :desktopApp:test`

---

Learn more about [Kotlin Multiplatform](https://www.jetbrains.com/help/kotlin-multiplatform-dev/get-started.html)…