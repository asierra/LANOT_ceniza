# Fase de nube sin CSPP

- **Fecha:** 2026-12-11
- **Estado:** paso 1 hecho (`doc/2026-12-11_fase_sin_cspp_paso1.md`): la calibración desde las L1b está resuelta, pero la fase desde las L1b no reproduce ACTP en los candidatos a ceniza y cambia la mitad del HAP y del LAP. Paso 2 por decidir con Víctor (evaluar contra la verdad, abaratar CSPP o dejarlo).
- **Origen:** punto 4 de `doc/2026-12-10_acuerdos_pendientes.md`: dejar de usar CSPP y encontrar un algoritmo para la fase de nube.

## Qué le da CSPP al algoritmo

`procesa_ceniza.sh` corre CSPP Geo (`cmi,acm,actp`) sobre las L1b CONUS y `detect_ash.py` lee de sus L2:

- **CMIP** de C04, C07, C11, C13 y C15: reflectancia (C04) y temperaturas de brillo. Sacarlas de las L1b es directo: las temperaturas salen de la radiancia con los coeficientes de Planck de cada archivo (`planck_fk1`, `planck_fk2`, `planck_bc1`, `planck_bc2`) y la reflectancia con `kappa0`. Es lo que ya hace hpsv. Las cinco bandas son de 2 km.
- **ACTP** (fase de nube), que a su vez usa la máscara de nubes (ACM). Esta es la parte difícil.

CSPP tarda ~43 s de los ~240 s de latencia; el resto es la espera de los datos. Sin CSPP la latencia bajaría a ~200 s, un 18 %.

## Qué fases importan

La fase entra al final de `classify_ash`, por la tabla `[fase]` del perfil y por `fases_nube`. En el Popocatépetl:

| fase | efecto |
|---|---|
| despejado | CA, HAP y LAP se quedan |
| superenfriada, desconocida | CA y HAP se quedan; LAP se borra |
| agua | HAP pasa a LAP; LAP se borra |
| mixta | HAP se queda; LAP se borra; lo que queda sin ceniza se marca nube (6) |
| hielo | HAP y LAP se borran; lo que queda sin ceniza se marca nube (6) |

O sea, el algoritmo nuevo tiene que separar bien **despejado, agua, mixta y hielo**, y en particular despejado de nube, que es lo que más ancilares le pide a CSPP (datos del modelo numérico y radiancias de cielo despejado). La superenfriada pesa menos: se trata igual que la desconocida.

## Criterio

Lo que hay que conservar es la salida de ceniza, no la fase en sí. La fase nueva se mide de dos formas sobre los mismos instantes:

1. **Fase:** matriz de confusión contra ACTP, en la región centromex, separada por bloque de iluminación (noche, crepúsculo, día).
2. **Ceniza:** `classify_ash` con ACTP contra `classify_ash` con la fase nueva, con el perfil del Popocatépetl. Se compara la clase final píxel a píxel, sobre todo en los píxeles que alguna de las dos marca como CA, HAP, LAP o nube. Es lo que hace `herramientas/compara_salidas.py`.

El umbral de lo aceptable se decide con Víctor cuando estén los primeros números.

## Datos

- **2019, GOES-16 (los del artículo):** en tahan, `/data/ceniza/l1/OR_ABI-L1b-RadC_G16_s*.tgz` tiene 11 500 escaneos CONUS en L1b (un `.tgz` por escaneo, con las 16 bandas), y `/data/ceniza/l2/AAAA/MM/DD/` tiene sus L2 de CSPP (procesados en 2025), ACTP incluido. Hay casos de ceniza conocidos y validados en el artículo.
- **GOES-19 actual:** cirrus conserva ~1 día de L1b (`/data1/input/abi/l1b/{conus,fd}`) y de L2 (`/data1/output/abi/l2/{conus,fd}`). Para tener pares de GOES-19 hay que copiarlos mientras están, por ejemplo una semana de escaneos recortados a centromex.
- La muestra se elige estratificada: noche, crepúsculo y día; estaciones; días con y sin ceniza (los del artículo y los avisos del VAAC de `doc/2026-11-05_comparacion_terascan.md`).

## Pasos

1. **Línea base por umbrales.** Hecho; resultados en `doc/2026-12-11_fase_sin_cspp_paso1.md`. Además de los umbrales fijos se probaron árboles de decisión entrenados contra ACTP (`herramientas/entrena_fase.py`). En `herramientas/`, no en `detect_ash.py`: un script que lea las L1b de un escaneo, calibre las cinco bandas (y las que haga falta para la fase: C14, y C02 y C05 de día), calcule una fase por umbrales y haga las dos comparaciones del criterio.
   - Calibración: comparar las bandas calibradas con el CMIP de CSPP del mismo escaneo; se espera que coincidan casi exactamente.
   - Fase: pruebas de nube simples (T11 y su textura, 11−12, 3.9−11 de noche, reflectancias de día) y fase por T11 y las diferencias 8.4−11 y 11−12 (Strabala et al. 1994; Pavolonis et al. 2005). Sin ancilares.
   - Resultado: las matrices de confusión y la comparación de ceniza en la muestra, en un documento aparte en `doc/`.
2. **Decisión** con Víctor, con esos números:
   - si los umbrales bastan, se integran (paso 4);
   - si no, se entrena un modelo contra ACTP (paso 3).
3. **Modelo entrenado contra ACTP (si hace falta).** Por píxel, con las bandas, sus diferencias, el ángulo cenital solar y estadísticas locales como entradas, y la fase de ACTP como objetivo. Se entrena con 2019 y se valida con días aparte y con GOES-19. Se mide con el mismo criterio.
4. **Integración.** Es un algoritmo nuevo: código nuevo con sus pruebas (calibración y fase), y su comparación contra la salida actual con `herramientas/corre_version.sh` y `compara_salidas.py`. `detect_ash.py` tendría que leer las L1b además de los L2; la fuente de la fase no es un umbral, así que no va en el perfil. Al final, `procesa_ceniza.sh` corre sin CSPP y la latencia baja a ~200 s.

## Preguntas abiertas

- ¿Qué diferencia en la ceniza es aceptable? (con Víctor, después del paso 1)
- ¿La superenfriada tiene que distinguirse? Hoy se trata como la desconocida.
- Las L1b de 2019 son de GOES-16 y la operación es de GOES-19: hay que comprobar que lo calibrado con una sirve para la otra.
