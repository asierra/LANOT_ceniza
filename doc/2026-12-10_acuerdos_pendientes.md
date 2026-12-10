# Acuerdos pendientes de la junta con Víctor

- **Fecha:** 2026-12-10
- **Estado:** abierto. Hecho: recorte centromex en la operación y esquinas de centromex y popo revisadas (2026-12-10). Pendiente: popo en la operación, colima (esperando sus esquinas de Víctor), sur (disco completo), RGB de centromex (esperando los scripts de Víctor) y fase sin CSPP.
- **Origen:** acuerdos de `doc/2026-12-10_junta_victor.md`.

Lo que la junta acordó y falta hacer, con lo que ya se sabe de cada punto. Al terminar uno, se marca aquí y en `doc/README.md`.

## 1. Regiones de la operación

Acordado: nuestras regiones son centromex, popo, colima y una región sur cada 10 minutos.

| región | en `CLIP_REGIONS` | en operación | qué falta |
|---|---|---|---|
| centromex | sí (`centromex`) | sí, `centromexgeo` desde el escaneo de las 19:06 UTC del 2026-12-10 (`69764fe`) esquinas revisadas el 2026-12-10: correctas |
| popo | sí (`popocatepetl`) | no esquinas revisadas el 2026-12-10: correctas; pendiente generarla junto con centromex |
| colima | no | no pendiente: Víctor aún no envía las esquinas; luego agregarla a `CLIP_REGIONS` |
| sur | no | no pendiente: esquinas; queda fuera de CONUS, disco completo (ver abajo) |

- **Esquinas:** las de `centromex` y `popocatepetl` en `detect_ash.py` se revisaron el 2026-12-10 y son las correctas. Las de colima las pasa Víctor; todavía no llegan.
- **Varias regiones por escaneo:** hoy `procesa_ceniza.sh` corre `lanot-detect-ash` una vez con un solo `RECORTE`. Para centromex, popo y colima, que caen en CONUS, basta con correrlo una vez por región sobre los mismos L2 (~3 s cada una, medido el 2026-12-10, casi todo arranque) o con que `detect_ash.py` acepte varias regiones en una corrida. Cada región en su carpeta, `/data/ceniza/oper/<recorte>/`. El vigilante revisa hoy una sola carpeta.
- **Sur cada 10 minutos:** queda fuera de CONUS (confirmado el 2026-12-10), así que sale del disco completo, cuya cadencia es de 10 minutos. Depende del paso 4 del plan de perfiles (`doc/2026-10-21_perfiles_umbrales.md`, "Dominio del perfil"), que está pendiente, y de correr CSPP sobre disco completo. Pendiente.
- **Colima:** el perfil y los umbrales son los del Popocatépetl. Si colima lleva su propio perfil (volcán de Colima), es un perfil nuevo en `perfiles/`.

## 2. RGB de ceniza y de SO₂ por región

Acordado: para cada región, además de la ceniza, las RGB de ceniza y de SO₂.

- **Pendiente:** generarlas para centromex cuando lleguen los scripts de TeraScan que pasa Víctor; todavía no llegan.
- **Lo que ya existe es para Chile:** `LANOT_SO2/operacion/rgb_abi.sh` genera RGB con hpsv y mapdrawer (LANOT_tools) a partir del disco completo de GOES-19 cada hora, con un GeoTIFF y un JPG por producto en `LANOT_SALIDA/<region>/rgb/<producto>/`. Corre en tahan, donde hpsv usa el GPU. Puede servir de base para centromex.
- **Por decidir:** si las RGB de ceniza se hacen desde esa cadena o desde la de ceniza; con qué cadencia (cada escaneo o cada hora); dónde se guardan (propuesta: `/data/ceniza/oper/<recorte>/rgb/`).

## 3. Comparar las RGB de TeraScan con las de hpsv

Acordado: comparar y ver por qué se pierde resolución. Necesita los scripts de TeraScan (punto 2) y RGB de los mismos instantes y la misma región de las dos fuentes.

## 4. Fase de nube sin CSPP

Acordado como objetivo de la implementación: dejar de usar CSPP y encontrar un algoritmo para la fase de nube. Pendiente.

- Hoy CSPP da la máscara de nubes (ACM), la fase (ACTP) y las reflectancias y temperaturas de brillo (CMIP). Es ~43 s de los ~240 s de latencia (el resto es la espera de los datos).
- Quitar CSPP también exige calibrar las L1b y una máscara de nubes; no es solo la fase.
- Es un algoritmo nuevo: código nuevo con sus pruebas, y su comparación contra la salida actual con `herramientas/corre_version.sh` y `compara_salidas.py`.

## 5. Sin decidir en la junta

- **Algoritmo:** R04 (4.2), HAP bajo nube mixta (4.3), LAP como prueba propia (4.4), la clase nube en la evaluación (4.5) y las escenas nocturnas del artículo (4.6). Mientras no se decidan, el perfil del Popocatépetl no cambia.
- **Aviso a los usuarios** de que el producto oficial cambia y es más conservador: quién y cuándo.
- **Solicitud a CENAPRED:** redactada el 2026-12-10; falta quién la firma y a quién va.
