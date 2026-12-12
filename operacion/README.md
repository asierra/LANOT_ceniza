# Operación de baja latencia (tahan)

Dos cadenas, con las regiones de la junta del 2026-12-10 (`doc/2026-12-10_acuerdos_pendientes.md`). Cada región va en su carpeta, `/data/ceniza/oper/<recorte>/`, con el GeoTIFF de ceniza y, en `rgb/`, las RGB de ceniza y de SO₂:

| cadena | regiones | datos | cadencia | latencia |
|---|---|---|---|---|
| `procesa_ceniza.sh` | `centromexgeo`, `popocatepetlgeo`, `colimageo` | L1b CONUS y CSPP propio | 5 min | ~4 min |
| `procesa_ceniza_fd.sh` | `surgeo` (fuera de CONUS) | L1b y L2 de disco completo de cirrus | 10 min | RGB al llegar las L1b; ceniza ~22 min |

`procesa_ceniza.sh` genera el producto de ceniza de cada escaneo CONUS sin esperar a la cadena L2 completa de cirrus:

1. Lee las L1b CONUS que cirrus trae de la estación (`/data1/input/abi/l1b/conus`, que es el `/data` de cirrus montado en tahan).
2. Corre CSPP Geo AIT solo con `cmi,acm,actp`, repartido en 24 segmentos de 250 filas × 625 columnas (`-j 24`), con CMIP en 16 procesos. Tarda ~43 s; antes, con 4 segmentos, ~65 s. Se cambia con `FILAS_SEGMENTO`, `COLUMNAS_SEGMENTO`, `TRABAJOS` y `PROCESOS_CMIP`. Usa el caché dinámico de cirrus (`/data1/aitf_2_3_cache`) y un caché temporal propio (`/data/ceniza/oper/aitf_temporal_cache`).
3. Mientras corre CSPP, `rgb_ceniza.sh` genera las RGB de las mismas regiones a partir de las L1b (ver abajo).
4. Corre `lanot-detect-ash` una vez por cada región de `RECORTES` (por omisión `centromexgeo popocatepetlgeo colimageo`, en lat/lon), y deja cada GeoTIFF en `/data/ceniza/oper/<recorte>/`, con su estilo de QGIS (`.qml`) al lado. Cada región tarda ~1 s; da lo mismo que clasificar CONUS una vez y recortar (comparado píxel a píxel el 2026-12-11). Con `RECORTES=` (vacío) genera en su lugar el CONUS completo en proyección GOES, en `/data/ceniza/oper/conus/`.
5. Agrega a `/data/ceniza/oper/latencia_ceniza.csv` el tiempo de cada paso (la ceniza, de todas las regiones), la latencia total desde el inicio del escaneo y el estado del intento (`ok`, `incompleto`, `error_cspp`, `error_ceniza`). Si falla una región, el intento es un error y la corrida de respaldo repite solo las regiones que falten.

## Región sur (disco completo)

`sur` queda fuera de CONUS. `procesa_ceniza_fd.sh` no corre CSPP: cirrus ya genera los L2 de disco completo (CMIP y ACTP) cada 10 min en `/data1/output/abi/l2/fd`, ~12 min después de terminar el escaneo. Cada corrida revisa los últimos `ESCANEOS` (4) escaneos de disco completo que ya tienen C16 y hace lo que falte: las RGB, en cuanto están las L1b, y la ceniza de cada región de `RECORTES_FD` (por omisión `surgeo`), en cuanto están los L2. Mientras los L2 no llegan, no lo marca como error. Por cada GeoTIFF nuevo agrega una línea a `/data/ceniza/oper/latencia_ceniza_fd.csv` (escaneo, región, segundos desde el inicio del escaneo). Log: `/var/log/lanot/ceniza/procesa_fd_AAAAMM.log`.

## RGB de ceniza y de SO₂

`rgb_ceniza.sh C|F AAAAjjjHHMM recorte...` genera, con hpsv y mapdrawer (LANOT_tools, en `/usr/local/bin`), las RGB de un escaneo a partir de las L1b. Lo llaman las dos cadenas; también se puede correr a mano.

- Recetas: los modos `ash` (R = C15−C13, G = C14−C11, B = C13) y `so2` (R = C09−C10, G = C13−C11, B = C13) de hpsv. `RGB_PRODUCTOS` elige cuáles (por omisión, los dos); `RGB=` (vacío) en el crontab apaga las RGB.
- Región: el mismo rectángulo que el GeoTIFF de ceniza, tomado de `CLIP_REGIONS` del `detect_ash.py` instalado. En lat/lon, a la resolución nativa (~0.018°), reproyectada con vecino más cercano (`hpsv --nearest`): sin esa opción hpsv interpola las RGB de forma bilineal y las suaviza.
- Salida, en `/data/ceniza/oper/<recorte>/rgb/`: `<producto>_<AAAAjjjHHMM>.tif` (GeoTIFF RGB) y `.jpg` (vista con costas, fronteras de países y estados, y retícula). Las vistas de menos de `ANCHO_JPG` (800) px de ancho se amplían por un factor entero sin interpolar.
- Lo que ya existe no se repite. Se conservan `RETENCION_RGB` (92) días; cada RGB de centromex pesa ~0.5 MB en GeoTIFF y ~50 KB en JPG.
- Tiempos medidos el 2026-12-11 en tahan: hpsv 0.1 a 0.3 s por RGB y mapdrawer ~0.4 s.

## Instalación

El código se clona en `~/src` de quien instala y se instala en `/opt/lanot/ceniza`, con su propio ambiente de Python (`.venv`, creado con el Python del sistema; no depende de conda ni de ninguna cuenta personal). Después de instalar, `/opt/lanot/ceniza` no depende del clon.

```bash
# Una sola vez: /opt/lanot es de root. El grupo ash puede instalar y actualizar.
sudo mkdir -p /opt/lanot/ceniza
sudo chown lanotadm:ash /opt/lanot/ceniza
sudo chmod 2775 /opt/lanot/ceniza

# Clonar e instalar (con cualquier usuario del grupo ash)
git clone git@github.com:asierra/LANOT_ceniza.git ~/src/LANOT_ceniza
cd ~/src/LANOT_ceniza && operacion/instala.sh            # destino por omisión: /opt/lanot/ceniza
```

Para actualizar:

```bash
cd ~/src/LANOT_ceniza && git pull && operacion/instala.sh
```

`/opt/lanot/ceniza/VERSION` dice de qué commit se instaló.

Los perfiles de umbrales (`perfiles/*.toml`) se instalan con el paquete. El programa lee `popocatepetl.toml` aunque no se le dé `--perfil`, así que una instalación anterior a noviembre de 2026 hay que actualizarla antes de usar el código nuevo.

### Requisitos en el servidor

| requisito | dónde | variable para cambiarlo |
|---|---|---|
| Python ≥ 3.11 del sistema (tahan tiene la 3.12) | `/usr/bin/python3` | `PYTHON_SISTEMA` (en `instala.sh`) |
| CSPP Geo AIT 2.3.1 | `~lanotadm/csppgeo/cspp-geo-aitf-2.3` | `AITF_DIR` |
| L1b CONUS | `/data1/input/abi/l1b/conus` | `L1B_DIR` |
| L1b y L2 de disco completo (región sur) | `/data1/input/abi/l1b/fd`, `/data1/output/abi/l2/fd` | `L1B_FD_DIR`, `L2_FD_DIR` |
| hpsv con `--nearest` (hpsatviews `3710a86` o posterior) y mapdrawer (LANOT_tools), para las RGB | `/usr/local/bin` | — (`RGB=` las apaga) |
| Caché dinámico de CSPP | `/data1/aitf_2_3_cache` | `CSPP_GEO_AITF_CACHE` |
| Efemérides de Skyfield | `/usr/local/share/lanot/skyfield/de421.bsp` | `LANOT_SKYFIELD_DIR` (no están en el repo; `instala.sh` dice cómo descargarlas si faltan) |
| Directorio de trabajo y salida | `/data/ceniza/oper` (grupo `ash`) | `BASE` |
| Regiones (las define `CLIP_REGIONS` en `detect_ash.py`) | `centromexgeo popocatepetlgeo colimageo`; `surgeo` | `RECORTES`; `RECORTES_FD` |

`procesa_ceniza.sh` y `procesa_ceniza_fd.sh` revisan esto al arrancar y avisan qué falta; `instala.sh` avisa si faltan hpsv o mapdrawer.

## Prueba a mano

```bash
/opt/lanot/ceniza/operacion/procesa_ceniza.sh                  # el escaneo más reciente con las 16 bandas
/opt/lanot/ceniza/operacion/procesa_ceniza.sh s20262912131     # uno concreto
/opt/lanot/ceniza/operacion/procesa_ceniza_fd.sh                # sur: los últimos escaneos de disco completo
/opt/lanot/ceniza/operacion/procesa_ceniza_fd.sh 20263452140    # sur: uno concreto
/opt/lanot/ceniza/operacion/rgb_ceniza.sh C 20263452146 popocatepetlgeo   # solo las RGB
```

La primera corrida con el caché temporal vacío funciona, pero la máscara de nubes usa los escaneos anteriores; los resultados quedan iguales a los de cirrus después de unos cuantos escaneos (o copiando al caché los archivos CONUS recientes de `/data1/aitf_2_3_temporal_cache`).

## Cron

Ver `crontab.ejemplo`. cirrus trae las L1b a las x4:20 (llegan a la estación entre x4:10 y x4:15); la ceniza corre a las x4:30, con una segunda corrida de respaldo a las x5:10 para escaneos que lleguen tarde. Si un escaneo ya se procesó o está en curso, el script sale sin escribir nada (solo completa las RGB que falten). `procesa_ceniza_fd.sh` corre cada 5 min, a las x2:50 y x7:50, y hace lo que falte de los últimos escaneos de disco completo. Los L2 de disco completo de cirrus llegan a las x1:52–x2:26 (medido el 2026-12-11), así que la corrida de las x2:50 los toma en cuanto llegan.

## Fallas y vigilancia

En tahan no hay correo (crontab con `MAILTO=""`, sin `mail` ni postfix), igual que en la cadena polar: todo queda en logs y archivos de estado.

| qué | dónde |
|---|---|
| log de cada corrida | `/var/log/lanot/ceniza/procesa_AAAAMM.log` (uno por mes; se borran a los ~6 meses). Solo registra productos y errores. Desde una terminal, la salida se queda en pantalla. |
| intentos por escaneo | `latencia_ceniza.csv`, columna `estado`. Un escaneo puede tener varias líneas (por ejemplo, `incompleto` y luego `ok` en la corrida de respaldo); cuenta la última. |
| carpetas de trabajo | `/data/ceniza/oper/tmp/conus-s*`: las de corridas exitosas se borran a la hora; las fallidas (archivo `FALLO`) se conservan un día, con `aitf.out` y `ceniza.out`. |
| estado actual | `/data/ceniza/oper/state/estado.json`, que `vigila_ceniza.sh` reescribe cada 15 min. |
| cambios de estado | `/data/ceniza/oper/state/eventos.log`: una línea solo cuando el estado o la lista de fallas cambia. **Es lo que hay que revisar.** |

`vigila_ceniza.sh` marca falla si en la última hora:
- el GeoTIFF más reciente de alguna región tiene más de 15 min, o más de 40 en las de disco completo (`sin_producto`; `regiones_sin_producto` en `estado.json` dice cuáles);
- hay escaneos con las 16 bandas y sin GeoTIFF (`escaneos_perdidos`);
- algún escaneo terminó en error (`errores`);
- el p95 de la latencia pasa de 6 min (`latencia_alta`).

Los escaneos perdidos, los errores y la latencia se revisan solo en la cadena CONUS. Los umbrales se cambian con `MAX_EDAD_MIN`, `MAX_EDAD_FD_MIN` y `MAX_P95_S`. Para agregar después un aviso por correo o mensajería, basta con leer `eventos.log`.

`lanot-detect-ash` termina con código 0 si todo salió bien, 1 si hubo un error de procesamiento, 2 si los argumentos son inválidos y 3 si faltan datos.

## Respaldo de TeraScan

`respalda_terascan.sh` copia una vez al día los GeoTIFF de ceniza de TeraScan (`*.centromex.tif`) a `/data/ceniza/terascan/centromex/`, tal cual y sin borrar nunca nada. Son la referencia para comparar con nuestra versión (`doc/2026-11-05_comparacion_terascan.md`); TeraScan los conserva desde el 2025-04-07, pero no sabemos hasta cuándo.

- Copia solo archivos con más de 30 min (`MIN_EDAD_MIN`), para no llevarse uno a medio escribir.
- El origen se cambia con `TERASCAN` (cuenta y servidor) y `ORIGEN_DIR`; el destino, con `DESTINO`.
- La primera corrida trae todo el archivo (~140 000 archivos, ~165 GB) a 20 MB/s como máximo (`BWLIMIT`): unas 2.5 h. Conviene correrla a mano una vez, fuera de horas de trabajo; si el cron la encuentra en curso, sale sin hacer nada.
- Log: `/data/ceniza/terascan/log/respalda_terascan_AAAAMM.log`, una línea por corrida (`en origen`, `copiados`, `en respaldo`). Si la cuenta que lo corre puede escribir en `/var/log/lanot/ceniza`, va ahí.
- Corre con la cuenta `aguilars`, no con `lanotadm`, que no entra a TeraScan. La primera corrida crea `/data/ceniza/terascan/` con grupo `ash` y setgid, para que lo respaldado sea del grupo.

Antes de instalarlo, comprobar como `aguilars` en tahan:

```bash
ssh -o BatchMode=yes teradm@132.247.103.142 'ls -d /nexus/data1/products/exportadas/geotiff/cenizas2/centromex'
```

Si la ruta es otra, se ajusta `ORIGEN_DIR` en el crontab. La línea del cron (en `crontab.ejemplo`, comentada) va en `crontab -e` de `aguilars`.

## Prueba del 2026-10-18 (escaneo de 21:31 UTC)

| paso | tahan (esta pasada) | cirrus (cadena completa) |
|---|---|---|
| CSPP hasta Cloud Phase | 89 s | ~5 min |
| ceniza | 8–9 s | — |

- Ceniza idéntica, píxel por píxel, a la calculada con las L2 completas de cirrus.
- ACM idéntico; ACTP con 1 píxel distinto de 3.75 millones.
- `--jobs 16` da el mismo resultado y el mismo tiempo que los 62 procesos por omisión; con 8 sube a 15 s. (La opción se eliminó el 2026-10-19 al vectorizar el kernel.)
- Latencia esperada en operación: ~4.8 min desde el inicio del escaneo (~8.3 min en cirrus).
