# Acuerdos pendientes de la junta con Víctor

- **Fecha:** 2026-12-10
- **Estado:** abierto. Hecho: recorte centromex en la operación y esquinas de centromex y popo revisadas (2026-12-10). Scripts de las RGB de TeraScan revisados y esquinas de colima y sur tomadas de los masters de goesproc (2026-12-11). Pendiente: popo en la operación, confirmar con Víctor las esquinas de colima y sur, sur (disco completo), RGB de centromex, el rango del azul de la RGB de SO₂ y fase sin CSPP.
- **Origen:** acuerdos de `doc/2026-12-10_junta_victor.md`.

Lo que la junta acordó y falta hacer, con lo que ya se sabe de cada punto. Al terminar uno, se marca aquí y en `doc/README.md`.

## 1. Regiones de la operación

Acordado: nuestras regiones son centromex, popo, colima y una región sur cada 10 minutos.

| región | en `CLIP_REGIONS` | en operación | qué falta |
|---|---|---|---|
| centromex | sí (`centromex`) | sí, `centromexgeo` desde el escaneo de las 19:06 UTC del 2026-12-10 (`69764fe`) | esquinas revisadas el 2026-12-10: correctas |
| popo | sí (`popocatepetl`) | no | esquinas revisadas el 2026-12-10: correctas; pendiente generarla junto con centromex |
| colima | no | no | esquinas tomadas del master de goesproc (ver abajo); falta que Víctor las confirme y agregarla a `CLIP_REGIONS` |
| sur | no | no | esquinas tomadas del master de goesproc (ver abajo); queda fuera de CONUS, disco completo |

- **Esquinas:** las de `centromex` y `popocatepetl` en `detect_ash.py` se revisaron el 2026-12-10 y son las correctas. Las de colima y sur salen de los masters de TeraScan en goesproc (`/opt/terascan/pass/masters/`, leídos con `etxinfo_nsew` el 2026-12-11; los minutos de arco pasados a grados). Como verificación, el master `Popo` da las mismas esquinas que nuestra `popocatepetl`. Falta que Víctor confirme que colima y sur son esas.

  | master | oeste | este | sur | norte |
  |---|---|---|---|---|
  | `Popo` | −100.262 | −96.850 | 18.289 | 20.580 |
  | `ceniza_colima` | −104.625 | −102.341 | 18.357 | 20.513 |
  | `ceniza_sur` | −93.846 | −88.421 | 12.967 | 18.087 |

- **Varias regiones por escaneo:** hoy `procesa_ceniza.sh` corre `lanot-detect-ash` una vez con un solo `RECORTE`. Para centromex, popo y colima, que caen en CONUS, basta con correrlo una vez por región sobre los mismos L2 (~3 s cada una, medido el 2026-12-10, casi todo arranque) o con que `detect_ash.py` acepte varias regiones en una corrida. Cada región en su carpeta, `/data/ceniza/oper/<recorte>/`. El vigilante revisa hoy una sola carpeta.
- **Sur cada 10 minutos:** queda fuera de CONUS (confirmado el 2026-12-10), así que sale del disco completo, cuya cadencia es de 10 minutos. Depende del paso 4 del plan de perfiles (`doc/2026-10-21_perfiles_umbrales.md`, "Dominio del perfil"), que está pendiente, y de correr CSPP sobre disco completo. Pendiente.
- **Colima:** el perfil y los umbrales son los del Popocatépetl. Si colima lleva su propio perfil (volcán de Colima), es un perfil nuevo en `perfiles/`.

## 2. RGB de ceniza y de SO₂ por región

Acordado: para cada región, además de la ceniza, las RGB de ceniza y de SO₂.

- **Pendiente:** generarlas para centromex.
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
- **Por decidir:** si las RGB de ceniza se hacen desde esa cadena o desde la de ceniza; con qué cadencia (cada escaneo o cada hora); dónde se guardan (propuesta: `/data/ceniza/oper/<recorte>/rgb/`).

## 3. Comparar las RGB de TeraScan con las de hpsv

Acordado: comparar y ver por qué se pierde resolución. Necesita los scripts de TeraScan (punto 2) y RGB de los mismos instantes y la misma región de las dos fuentes.

Revisado el 2026-12-11 en goesproc con un instante (2026-12-10, 18:06 UTC, centromex): **los datos no pierden resolución; la pérdida está en la imagen que se publica.**

- **Remapeo:** `grb.abi.ash.rgb.new.recote.centromex` (`simple_remap`, vecino más cercano, `sensor_resolution: yes`, cover `cenizas_1km`) deja centromex en 719×432 píxeles de ~0.0186°, unos 2 km, la resolución nativa del ABI. Nuestra salida usa 0.02°.
- **JPG:** la receta `/opt/terascan/pass/products/ceniza_CENTROMEX_RGB_2.trf` (y `ceniza_CENTROMEX_SO2_2.trf`) dibuja en un lienzo de 1590×855 y exporta a 1000×1000. La imagen de 719×432 queda reescalada a un cuadrado, deformada y con compresión JPG. Es la explicación más probable de la pérdida que se ve.
- **"GeoTIFF" RGB:** `products/exportadas/geotiff/cenizas2/<región>/*.RGB_SO2.tif` (`simple_rgb`, `image_format: geotiff`) es en realidad un PNG con extensión `.tif`, sin georreferencia. Solo se exporta la de SO₂; la de ceniza sale únicamente en JPG (`products/images/ceniza2/<región>/*.RGB_Ceniza.jpg`).
- **Pendiente:** comparar contra la RGB de hpsv del mismo instante y región, cuando se generen para centromex (punto 2). Lo revisado es un solo instante.

## 4. Fase de nube sin CSPP

Acordado como objetivo de la implementación: dejar de usar CSPP y encontrar un algoritmo para la fase de nube. Pendiente.

- Hoy CSPP da la máscara de nubes (ACM), la fase (ACTP) y las reflectancias y temperaturas de brillo (CMIP). Es ~43 s de los ~240 s de latencia (el resto es la espera de los datos).
- Quitar CSPP también exige calibrar las L1b y una máscara de nubes; no es solo la fase.
- Es un algoritmo nuevo: código nuevo con sus pruebas, y su comparación contra la salida actual con `herramientas/corre_version.sh` y `compara_salidas.py`.

## 5. Sin decidir en la junta

- **Algoritmo:** R04 (4.2), HAP bajo nube mixta (4.3), LAP como prueba propia (4.4), la clase nube en la evaluación (4.5) y las escenas nocturnas del artículo (4.6). Mientras no se decidan, el perfil del Popocatépetl no cambia.
- **Aviso a los usuarios** de que el producto oficial cambia y es más conservador: quién y cuándo.
- **Solicitud a CENAPRED:** redactada el 2026-12-10; falta quién la firma y a quién va.
