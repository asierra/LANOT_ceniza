# Acuerdos pendientes de la junta con Víctor

- **Fecha:** 2026-12-10
- **Estado:** abierto. Hecho: recorte centromex en la operación y esquinas de centromex y popo revisadas (2026-12-10). Scripts de las RGB de TeraScan revisados y esquinas de colima y sur tomadas de los masters de goesproc (2026-12-11). Ceniza y RGB de centromex, popo, colima y sur en `operacion/`, instaladas en tahan con `procesa_ceniza_fd.sh` en el crontab (2026-12-11; `b61021d`, `fe6a136`, `b0efdee`, `be6ef29`). Pendiente: confirmar con Víctor las esquinas de colima y sur, comparar las RGB con las de TeraScan, el rango del azul de la RGB de SO₂ y fase sin CSPP (`doc/2026-12-11_fase_sin_cspp.md`).
- **Origen:** acuerdos de `doc/2026-12-10_junta_victor.md`.

Lo que la junta acordó y falta hacer, con lo que ya se sabe de cada punto. Al terminar uno, se marca aquí y en `doc/README.md`.

## 1. Regiones de la operación

Acordado: nuestras regiones son centromex, popo, colima y una región sur cada 10 minutos.

| región | en `CLIP_REGIONS` | en operación | qué falta |
|---|---|---|---|
| centromex | sí (`centromex`) | sí, `centromexgeo` desde el escaneo de las 19:06 UTC del 2026-12-10 (`69764fe`) | esquinas revisadas el 2026-12-10: correctas |
| popo | sí (`popocatepetl`) | sí, desde el 2026-12-11 (`b0efdee`) | esquinas revisadas el 2026-12-10: correctas |
| colima | sí (`colima`, `b61021d`) | sí, desde el 2026-12-11 (`b0efdee`) | esquinas del master de goesproc (ver abajo); falta que Víctor las confirme |
| sur | sí (`sur`, `b61021d`) | sí, `procesa_ceniza_fd.sh`, desde el 2026-12-11 (`b0efdee`, `be6ef29`) | esquinas del master de goesproc (ver abajo); falta que Víctor las confirme |

- **Esquinas:** las de `centromex` y `popocatepetl` en `detect_ash.py` se revisaron el 2026-12-10 y son las correctas. Las de colima y sur salen de los masters de TeraScan en goesproc (`/opt/terascan/pass/masters/`, leídos con `etxinfo_nsew` el 2026-12-11; los minutos de arco pasados a grados). Como verificación, el master `Popo` da las mismas esquinas que nuestra `popocatepetl`. Falta que Víctor confirme que colima y sur son esas.

  | master | oeste | este | sur | norte |
  |---|---|---|---|---|
  | `Popo` | −100.262 | −96.850 | 18.289 | 20.580 |
  | `ceniza_colima` | −104.625 | −102.341 | 18.357 | 20.513 |
  | `ceniza_sur` | −93.846 | −88.421 | 12.967 | 18.087 |

- **Varias regiones por escaneo (decidido el 2026-12-11): una corrida de `lanot-detect-ash` por región.** Medido en tahan con el escaneo s20263452146:
  - **Mismo resultado:** clasificar CONUS una vez y luego recortar y reproyectar como `process_instant` da 0 píxeles distintos frente a la corrida por región, en centromex (260 630) y en popo (19 665). Lo único espacial del algoritmo es el kernel de 5 píxeles, y el margen de 10 % del recorte con reproyección le deja los mismos vecinos.
  - **Tiempo:** la corrida completa por región tarda ~1 s (centromex 1.0 s, popo 0.9 s). Dentro de Python, procesar centromex toma 0.34 s, popo 0.22 s y CONUS completo 1.29 s, e importar los módulos 0.56 s. Clasificar CONUS una vez costaría más que las tres regiones por separado. Los ~3 s del 2026-12-10 eran con los datos fuera del caché del disco.
  - Así, `detect_ash.py` no cambia. `procesa_ceniza.sh` corre las regiones de `RECORTES` (por omisión `centromexgeo popocatepetlgeo colimageo`), cada una en `/data/ceniza/oper/<recorte>/`, y la corrida de respaldo repite solo las que falten. Probado en tahan con una instalación aparte: las tres regiones en 3.4 s, y centromex idéntico al de la operación. El vigilante revisa cada región.
- **Sur cada 10 minutos (2026-12-11):** queda fuera de CONUS. No hace falta correr CSPP: cirrus ya genera los L2 de disco completo (CMIP y ACTP, entre otros) cada 10 min en `/data1/output/abi/l2/fd`, ~12 min después de terminar el escaneo (~22 min después de su inicio). `procesa_ceniza_fd.sh` corre `lanot-detect-ash -m` sobre ellos (2 s por escaneo). Con `-m` explícito no hace falta el paso 4 del plan de perfiles: `busca_archivos` ya acepta el dominio F. Si la latencia de ~22 min no basta, la alternativa es correr CSPP propio sobre el disco completo.
- **Colima:** el perfil y los umbrales son los del Popocatépetl. Si colima lleva su propio perfil (volcán de Colima), es un perfil nuevo en `perfiles/`.

## 2. RGB de ceniza y de SO₂ por región

Acordado: para cada región, además de la ceniza, las RGB de ceniza y de SO₂.

- **Hecho e instalado (2026-12-11, `fe6a136` y `b0efdee`):** `operacion/rgb_ceniza.sh` genera, con hpsv y mapdrawer, las RGB de ceniza y de SO₂ de cada región a partir de las L1b: CONUS en cada escaneo, en paralelo con CSPP, y disco completo para sur, en cuanto llegan las L1b. Usan el mismo rectángulo que la ceniza (de `CLIP_REGIONS`) a resolución nativa (~0.018°). Se guardan en `/data/ceniza/oper/<recorte>/rgb/` como GeoTIFF y JPG; el JPG lleva costas, fronteras, estados y retícula, y en las regiones angostas se amplía por un factor entero sin interpolar. hpsv tarda de 0.1 a 0.3 s por RGB y mapdrawer ~0.4 s. Con esto se decidió lo que estaba abierto: se hacen desde la cadena de ceniza, en cada escaneo, y se guardan en `/data/ceniza/oper/<recorte>/rgb/`.
- **Scripts de TeraScan (revisados el 2026-12-11):** están en goesproc, cuenta `teradm`, en `/opt/terascan/pass/postprocs/grb_abi_ash_rgb` y `grb_abi_so2_rgb`, configurados en `/opt/terascan/pass/configproc/grb.abi.ash.rgb.new` y `grb.abi.so2.rgb.new`. Los dos son el mismo script con otros canales y rangos: un `emathp` sobre las temperaturas de brillo de las L1b a 2 km, escala lineal a 0–255 y gamma 1, para CONUS y disco completo. Las recetas son las mismas de hpsv (`compose_ash` y `compose_so2` en `src/rgb.c`):

  | | componente | TeraScan | hpsv |
  |---|---|---|---|
  | ceniza R | C15−C13 | −7 a 3 | −6.7 a 2.6 |
  | ceniza G | C14−C11 | −6 a 6 | −6.0 a 6.3 |
  | ceniza B | C13 | 243 a 302 | 243.6 a 302.4 |
  | SO₂ R | C09−C10 | −4 a 2 | −4 a 2 |
  | SO₂ G | C13−C11 | −4 a 5 | −4 a 5 |
  | SO₂ B | C13 | 243 a 303 | 233 a 300 |

  En la de ceniza, TeraScan solo redondea los rangos. En la de SO₂ cambia el azul: hay que decidir cuál rango usar (el de hpsv es el de la receta estándar).
- **Lo que ya existe es para Chile:** `LANOT_SO2/operacion/rgb_abi.sh` genera RGB con hpsv y mapdrawer (LANOT_tools) a partir del disco completo de GOES-19 cada hora, con un GeoTIFF y un JPG por producto en `LANOT_SALIDA/<region>/rgb/<producto>/`. Corre en tahan, donde hpsv usa el GPU. Puede servir de base para centromex.

## 3. Comparar las RGB de TeraScan con las de hpsv

Acordado: comparar y ver por qué se pierde resolución. Necesita los scripts de TeraScan (punto 2) y RGB de los mismos instantes y la misma región de las dos fuentes.

Revisado el 2026-12-11 en goesproc con un instante (2026-12-10, 18:06 UTC, centromex): **los datos no pierden resolución; la pérdida está en la imagen que se publica.**

- **Remapeo:** `grb.abi.ash.rgb.new.recote.centromex` (`simple_remap`, vecino más cercano, `sensor_resolution: yes`, cover `cenizas_1km`) deja centromex en 719×432 píxeles de ~0.0186°, unos 2 km, la resolución nativa del ABI. Nuestra salida usa 0.02°.
- **JPG:** la receta `/opt/terascan/pass/products/ceniza_CENTROMEX_RGB_2.trf` (y `ceniza_CENTROMEX_SO2_2.trf`) dibuja en un lienzo de 1590×855 y exporta a 1000×1000. Corregido el 2026-12-11 al ver las imágenes: no se deforma, conserva la proporción con franjas negras arriba y abajo. Centromex se amplía ×1.4 y popo ×6, en popo sin interpolar, así que sus píxeles se ven nítidos.
- **"GeoTIFF" RGB:** `products/exportadas/geotiff/cenizas2/<región>/*.RGB_SO2.tif` (`simple_rgb`, `image_format: geotiff`) es en realidad un PNG con extensión `.tif`, sin georreferencia. Solo se exporta la de SO₂; la de ceniza sale únicamente en JPG (`products/images/ceniza2/<región>/*.RGB_Ceniza.jpg`).
- **Comparación con las nuestras (2026-12-11, escaneo de las 23:36 UTC, centromex y popo; láminas en el documento para Víctor «Ceniza: avance del 11 de diciembre de 2026»):** quien pierde nitidez son las nuestras, no las de TeraScan.
  - hpsv reproyecta las RGB a lat/lon (`-G`) con interpolación bilineal, fija en `src/reprojection.c`; el vecino más cercano solo lo usa con imágenes de un canal. Las nuestras salen suavizadas aunque mapdrawer amplíe después con `--resample nearest` (comprobado: en PNG los bloques ampliados son exactos).
  - El JPG de mapdrawer suaviza algo más; un PNG pesa lo mismo (~70 KB en popo) y no pierde nitidez.
  - Una prueba con hpsv sin `-G` y reproyección por vecino más cercano da píxeles nítidos, como los de TeraScan. Se hizo con gdalwarp solo para verlo: **la operación no debe depender de GDAL** (decisión del 2026-12-11). Lo que falte se implementa en hpsv (vecino más cercano al reproyectar RGB) o en mapdrawer.
  - mapdrawer con `--o_crs` hoy no sirve para esto: sale RGBA y no lo guarda en JPG, y no aplica `--clip`.
  - Con la RGB en la misma malla que la ceniza (0.02° exactos sobre el rectángulo de la región), las dos quedarían alineadas píxel a píxel.
  - **Hecho (2026-12-12):** hpsv tiene `--nearest` (hpsatviews `3710a86`; vecino más cercano en CPU y GPU para cualquier número de bandas, sin cambiar el valor por omisión) y `rgb_ceniza.sh` lo usa (`855a36d`). En operación desde el escaneo de las 00:36 UTC: la RGB de popo de ese escaneo es idéntica, píxel a píxel, a la de `hpsv --nearest`. Queda pendiente si la vista se guarda en PNG en vez de JPG.
  - **Contraste (medido el 2026-12-12):** las de TeraScan se ven más contrastadas porque su receta de imagen (`.trf`, «Enhancement: Range», «Limit Percent: 5») estira cada imagen según su histograma. Contra su script `grb_abi_ash_rgb`, calculado desde las L1b, su JPG es 1.05–1.55 veces la fórmula y el factor cambia con la región y el escaneo (popo 00:41: 1.30/1.42/1.29 en R/G/B; centromex 00:41: 1.33/1.16/1.05; popo 23:36 del 11: 1.32/1.55/1.11). Las nuestras coinciden con la fórmula de hpsv a 2–3 DN, con rangos fijos. Por decidir con Víctor: quedarse con la receta estándar o fijar un rango más angosto (en popo, el estiramiento de TeraScan equivale a ~R −7.5 a 0.2 K, G −5 a 3.3 K, B 249 a 295 K), que daría más contraste sin perder la comparación entre escenas.

## 4. Fase de nube sin CSPP

Acordado como objetivo de la implementación: dejar de usar CSPP y encontrar un algoritmo para la fase de nube. Plan en `doc/2026-12-11_fase_sin_cspp.md`.

- Hoy CSPP da la máscara de nubes (ACM), la fase (ACTP) y las reflectancias y temperaturas de brillo (CMIP). Es ~43 s de los ~240 s de latencia (el resto es la espera de los datos).
- Quitar CSPP también exige calibrar las L1b y una máscara de nubes; no es solo la fase.
- Es un algoritmo nuevo: código nuevo con sus pruebas, y su comparación contra la salida actual con `herramientas/corre_version.sh` y `compara_salidas.py`.

## 5. Sin decidir en la junta

- **Algoritmo:** R04 (4.2), HAP bajo nube mixta (4.3), LAP como prueba propia (4.4), la clase nube en la evaluación (4.5) y las escenas nocturnas del artículo (4.6). Mientras no se decidan, el perfil del Popocatépetl no cambia.
- **Aviso a los usuarios** de que el producto oficial cambia y es más conservador: quién y cuándo.
- **Solicitud a CENAPRED:** redactada el 2026-12-10; falta quién la firma y a quién va.
