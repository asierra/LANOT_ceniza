# Junta con Víctor: mudar la operación y comparación con TeraScan

- **Fecha:** 2026-12-10, 12:00 (hora del centro de México)
- **Estado:** hecha; acuerdos al final. Recorte centromex en operación (2026-12-10); faltan las otras regiones, las RGB y la fase de nube sin CSPP
- **Preparado por:** Alejandro Aguilar Sierra
- **Detalle:** `doc/2026-11-05_comparacion_terascan.md` (comparación, sobre todo "Muestra con la versión instalada (2026-12-10)"), `doc/2026-12-08_mascara_c04.md` (corrección de C04) y `doc/2026-10-18_operacion_tahan.md` (operación)

## Resumen

1. **Para decidir:** si el producto de ceniza oficial pasa de TeraScan a la cadena de tahan, que lleva desde el 2026-10-20 corriendo sin fallas.
2. **Lo que dice la comparación:** las dos salidas no difieren por errores sino por criterio. TeraScan ve más avisos del VAAC, pero también marca ceniza junto al volcán en la mitad de los escaneos de días sin avisos y tiene muchas falsas alarmas lejos del volcán. La nuestra es más conservadora: se le escapan avisos de noche y emisiones ligeras, y bajo nube mixta tiene falsas alarmas propias.
3. **Sin referencia independiente no se puede decir cuál acierta más.** Hace falta CENAPRED; la solicitud está lista para enviarse.
4. **Preguntas sobre el algoritmo** (sección 4): R04, LAP, HAP bajo nube mixta y si TeraScan sigue siendo la referencia. Pasar el HAP bajo nube mixta a sin ceniza, medido en la muestra, cuesta 1 aviso de 46 y quita del 50 al 78 % de las falsas alarmas lejanas de septiembre y octubre (4.3).

Ceniza = clases 1 a 3 (CA, HAP, LAP). "Ve ceniza" = al menos 1 píxel a menos de 100 km del volcán. Un aviso del VAAC "se ve" si hay ceniza en algún escaneo a ±15 min de la hora de observación. Muestra: 31 días de 2026, 7 277 escaneos con las tres salidas, corrida el 2026-12-10 con la versión instalada en tahan (`c46d24d`).

---

## 1. Mudar la operación

### 1.1 Situación operativa

| | TeraScan | tahan (nuestra) |
|---|---|---|
| latencia desde el inicio del escaneo (mediana) | ~236 s | ~237 s |
| escaneos con producto por día | 211 a 269 de 288 | 288 de 288 (salvo huecos de recepción) |
| paso de ceniza | ~16 s (CONUS completo, recorte y exportación) | ~1 s |
| entradas | L1b y máscara de nubes de TeraScan | L2 de CSPP Geo: CMIP, máscara ACM y fase de nube ACTP |
| algoritmo | script `ash_new_m8_altura`, de 2024-08-10 (anterior al artículo) | el del artículo publicado, con perfil de umbrales |
| salida | float32; "sin ceniza" y "sin datos" valen lo mismo; el 4 se pinta como "cloud" | uint8: 0, 1 CA, 2 HAP, 3 LAP, 6 nube, 255 sin datos; con su `.qml` |

El ~80 % de la latencia es la espera de los datos, igual en las dos máquinas. El respaldo diario del producto de TeraScan corre desde el 2026-11-13 sin fallas (`tahan:/data/ceniza/terascan/centromex/`, 2025-04-07 a hoy).

### 1.2 Propuesta

Mudar el producto oficial a tahan, con tres condiciones:

1. el respaldo de TeraScan sigue mientras TeraScan exista, para poder rehacer la comparación cuando llegue lo de CENAPRED;
2. se avisa a los usuarios que el producto nuevo es más conservador: menos ceniza bajo nubes de hielo, en emisiones ligeras y de noche;
3. Víctor está de acuerdo con que TeraScan deja de ser la referencia (pregunta 4.1).

**¿De acuerdo? ¿Quién avisa a los usuarios y con qué fecha?**

---

## 2. Comparación con TeraScan

Tres salidas por escaneo, en la rejilla de TeraScan:

- **TeraScan**, su producto;
- **las reglas de TeraScan** aplicadas a nuestros L2 (`herramientas/reglas_terascan.py`, R04 > 0.003, máscara ACM "nublado");
- **la nuestra**, `classify_ash` con el perfil del Popocatépetl.

TeraScan contra sus reglas mide el efecto de las **entradas**; sus reglas contra la nuestra, el del **algoritmo**.

### 2.1 Avisos del VAAC

| avisos | TeraScan | reglas de TeraScan | nuestra |
|---|---|---|---|
| 46 con ceniza vista por el satélite | 39 | 36 | 34 |
| 9 con ceniza solo estimada (nubes) | 5 | 4 | 4 |

- **Los que TeraScan ve y la nuestra no son casi todos de noche:** 2026-01-29 02:06, 02-11 03:46, 09-23 09:26, 10-27 07:31, 10-29 04:41 y 10:41 UTC. De día, solo el 02-06 21:11. En cinco de esos siete, las reglas de TeraScan sobre nuestros datos también los ven: la diferencia es del algoritmo, no de las entradas.
- **La nuestra ve cuatro que TeraScan no:** 02-21 00:06, 09-23 21:11, 10-28 22:51 y 10-29 22:46.
- La comparación no es pareja: TeraScan ve ceniza junto al volcán en tantos escaneos (sección 2.2) que en una ventana de ±15 min (unos 7 escaneos) casi siempre tiene alguna detección. Sus aciertos valen menos de lo que parece.

### 2.2 Escaneos con ceniza junto al volcán

| días | escaneos por día | TeraScan | reglas de TeraScan | nuestra |
|---|---|---|---|---|
| 17 al 22 de feb. (con ceniza, despejado) | 186–223 | 134–175 | 108–177 | 106–182 |
| 26 al 29 de oct. (con ceniza) | 248–262 | 124–158 | 58–136 | 22–101 |
| 6 al 9 de sep. (sin avisos, bajo hielo) | 204–211 | 90–131 | 3–9 | 7–25 |
| 3 al 6 de oct. (sin avisos, bajo hielo) | 252–263 | 107–208 | 3–12 | 12–42 |
| 2 de feb. (sin avisos, despejado) | 242 | 129 | 123 | 51 |
| 3 de feb. (sin avisos, despejado) | 242 | 156 | 117 | 76 |
| 17 de mar. (sin avisos, nube mixta y hielo) | 235 | 141 | 19 | 125 |

- **Con ceniza y cielo despejado (febrero), las tres coinciden.**
- **En días sin avisos bajo hielo, TeraScan ve ceniza en el 40–80 % de los escaneos;** sus reglas sobre nuestros datos en el 1–5 % y la nuestra en el 3–16 %. Lo de TeraScan está casi todo bajo hielo (96 a 99 % de lo que la nuestra no marca): viene de sus entradas y de que no usa la fase de nube.
- **En días despejados sin avisos (02-02 y 02-03), las tres ven algo junto al cráter**, y las reglas de TeraScan sobre nuestros datos casi tanto como TeraScan. Ahí no interviene la fase: o hubo emisiones pequeñas que el VAAC no avisó, o las dos reglas tienen falsas alarmas fijas en el cráter. Lo mismo pasó el 2026-11-02.
- **El 03-17 es el caso al revés:** la nuestra ve ceniza en 125 escaneos y las reglas de TeraScan en 19. Son 1 a 10 píxeles por escaneo, casi todo HAP (498 de 611 píxeles), al anochecer (18 a 01 UTC) y de madrugada (06 a 12 UTC), sobre píxeles de fase mixta (334) y agua (89). La tabla de fase deja HAP bajo nube mixta; la máscara ACM de las reglas de TeraScan lo quita. Ver la pregunta 4.3.

### 2.3 Falsas alarmas lejos del volcán

Píxeles de ceniza a más de 200 km, suma del día:

| | TeraScan | reglas de TeraScan | nuestra |
|---|---|---|---|
| mediana de los 31 días | 4 700 | 735 | 1 512 |
| máximo | 153 852 (01-14) | 7 623 (01-14) | 7 364 (10-28) |
| días sin avisos de sep. y oct. | 1 942–5 199 | 269–1 430 | 1 042–7 093 |

- Las de TeraScan vienen de sus entradas: sus mismas reglas sobre nuestros datos dan de 2 a 270 veces menos. Contando su clase 4 serían de 76 000 a 357 000 píxeles al día en 12 de 16 días.
- **La nuestra tiene más que las reglas de TeraScan sobre los mismos datos,** sobre todo en los días sin avisos de octubre. Todavía no se ha visto qué son.

### 2.4 Por qué difieren las dos reglas, con los mismos datos

1. **LAP:** en TeraScan es una prueba propia (ΔT1 < 3, ΔT2 > −1). En la nuestra solo sale del HAP (ΔT1 < 1) cuando −1.5 ≤ ΔT2 < −1, o por el kernel. La franja 1 ≤ ΔT1 < 3 nunca da LAP. Es la mitad de lo que TeraScan ve en despejado y nosotros no.
2. **Fase de nube:** la nuestra quita el HAP bajo hielo y el LAP bajo agua, superenfriada, mixta o hielo, y marca 6 (nube) bajo mixta o hielo. TeraScan no usa la fase. Es la otra mitad.
3. **Kernel de textura:** la nuestra agrega píxeles junto a la ceniza confirmada; TeraScan no tiene kernel.
4. **R04:** TeraScan exige R04 > 0.3 %, que es 0.003; la nuestra, 0.002.

---

## 3. Lo que la nuestra no ve

Análisis de la operación contra los avisos del VAAC (2026-12-08; `doc/2026-12-08_mascara_c04.md`): la operación ve 14 de 43 escaneos en los que el VAAC observó ceniza.

- **Se le escapan las emisiones ligeras:** ve 4 de 20 avisos que el VAAC describe como ligeros, delgados, pequeños u ocasionales, y 11 de 26 de los demás. En ellas fallan varias pruebas a la vez (ΔT1 < 1, ΔT3 > 2, ΔT2 > −0.5).
- **La LAP solo se alcanza por el kernel,** porque la prueba de HAP ya exige ΔT2 > −0.5. Si la LAP se alcanzara directamente se verían 4 avisos más (18 de 43).
- **De noche faltaban datos:** hasta el 2026-12-08, la operación dejaba sin datos ~17 % de los píxeles a menos de 100 km del volcán de noche, porque exigía C04 aunque el bloque de noche no la usa. Ya está corregido e instalado. En la muestra, la corrección recupera un aviso (02-17 05:20). **Esa condición está también en las versiones del artículo** (`90ad79f`, `9dd4752`); no se ha verificado si las escenas nocturnas del artículo perdieron píxeles.

---

## 4. Preguntas para Víctor

### 4.1 ¿TeraScan sigue siendo la referencia?

La comparación muestra que TeraScan no es una referencia: sus falsas alarmas lejanas vienen de sus entradas, y junto al volcán ve ceniza en días sin avisos y bajo hielo. Propuesta: la referencia son los avisos del VAAC y los reportes de CENAPRED; TeraScan queda como punto de comparación mientras dure el respaldo.

### 4.2 R04 en porcentaje

En TeraScan, R04 está en porcentaje (comprobado: con 0.003 coinciden 30 de 31 píxeles de CA; con 0.3, uno). ¿Se pretendía 0.3 % (0.003)? La nuestra usa 0.002.

### 4.3 HAP bajo nube de fase mixta

En la junta del 2026-10-23 se decidió dejar la tabla de fase sin cambios: el HAP sigue HAP bajo nube mixta y superenfriada, aunque el texto del artículo dice que pasa a sin ceniza (en las 63 escenas del artículo eran 7 píxeles). El 03-17 son cientos de píxeles: la nuestra ve ceniza junto al volcán en la mitad de los escaneos de un día sin avisos, casi todo HAP bajo nube mixta.

**¿Se revisa esa regla?** Es un cambio solo del perfil (`perfiles/popocatepetl.toml`, `[fase]`, `hap.mixta`).

**Medido el 2026-12-10** con `hap.mixta = "sin_ceniza"` en los 19 días de la muestra con avisos del VAAC, más el 03-17 (`tahan:/data/ceniza/comparacion_terascan/muestra_hap_mixta/`, con `reglas_terascan.py --perfil`; ~10 min):

| | perfil actual | HAP bajo mixta → sin ceniza |
|---|---|---|
| avisos con ceniza vista por el satélite (de 46) | 34 | 33 (se pierde 02-17 05:20, de noche) |
| avisos con ceniza solo estimada (de 9) | 4 | 4 |
| 03-17: escaneos con ceniza junto al volcán (de 235) | 125 | 75 (reglas de TeraScan: 19) |
| 03-17: píxeles a > 200 km | 4 244 | 2 654 |
| septiembre y octubre con avisos: píxeles a > 200 km por día | 752–7 364 | 332–2 108 |
| febrero y marzo con avisos: escaneos con ceniza junto al volcán | 46–182 por día | baja de 0 a 12 por día |

- **Cuesta un aviso de 46 y quita del 50 al 78 % de las falsas alarmas lejanas de septiembre y octubre** (09-01, de 3 476 a 1 042; 10-27, de 3 616 a 796; 10-28, de 7 364 a 2 108). En febrero, despejado, casi no cambia nada.
- **El 03-17 baja de 125 a 75 escaneos, pero sigue muy por encima de las reglas de TeraScan (19).** La nube mixta explica parte; el resto no se ha visto (pueden ser HAP bajo agua que pasa a LAP, o despejado).
- No se corrieron los días sin avisos bajo hielo (6 al 9 de septiembre y 3 al 6 de octubre). Ahí las falsas alarmas lejanas probablemente también bajan.
- Coincide con el texto del artículo, que ya dice que el HAP bajo nube mixta pasa a sin ceniza.

### 4.4 LAP como prueba propia

¿Por qué la LAP dejó de ser una prueba propia (ΔT1 < 3, ΔT2 > −1, como en TeraScan) y pasó a salir del HAP? Con la prueba propia veríamos más emisiones ligeras (sección 3), pero también más falsas alarmas. Cambiarla es un algoritmo nuevo, no un ajuste del perfil.

### 4.5 La clase nube (6) en la evaluación

¿Cuenta como "no se puede saber" o como "sin ceniza"? Cambia cómo se leen los días bajo hielo: la nuestra dice 6 donde TeraScan dice ceniza.

### 4.6 Artículo de software

Se agrega la corrección de C04 a "Changes since the published version". ¿Hay que verificar las escenas nocturnas del artículo publicado?

---

## 5. Solicitud a CENAPRED

Lista en `doc/2026-11-05_comparacion_terascan.md`, "Solicitud a CENAPRED". Para cada día (00:00 a 23:59 UTC): emisiones con ceniza (hora, tipo, altura, dirección, cómo se confirmó), exhalaciones sin ceniza o con "ligeras cantidades de ceniza", y nubes sobre el volcán.

| grupo | días (UTC) | qué decide |
|---|---|---|
| con ceniza | 2026-02-17 al 02-22; 2026-10-26 al 10-29 | aciertos de cada salida |
| sin avisos, bajo hielo | 2026-09-06 al 09-09; 2026-10-03 al 10-06 | si lo que TeraScan ve bajo hielo es real |
| sin avisos, despejados | 2026-02-02, 02-03, 11-02 | si lo que las tres ven junto al cráter es real |
| sin avisos, nube mixta | 2026-03-17 | si lo que la nuestra ve bajo nube mixta es real |

**¿Quién la manda y a quién?**

---

## Datos

En `tahan:/data/ceniza/comparacion_terascan/`:

- `muestra_20261210/`: la muestra vigente (31 días), con `evaluacion_20261210.txt` y `fase_20261210.txt`;
- `muestra_hap_mixta/`: la prueba de la pregunta 4.3 (19 días, perfil con `hap.mixta = "sin_ceniza"`), con `evaluacion.txt` y `evaluacion_referencia.txt` (los mismos días con el perfil actual);
- `vaac/`: los avisos;
- `muestra/`: la muestra del 2026-11-30, antes de la corrección de C04.

Producto de TeraScan en `tahan:/data/ceniza/terascan/centromex/`.

## Acuerdos

Lo que falta de cada acuerdo está en `doc/2026-12-10_acuerdos_pendientes.md`.

1. **TeraScan no es una referencia** (pregunta 4.1). Se queda corriendo por tiempo indefinido; el respaldo diario sigue.
2. **Se pone operativa nuestra implementación** (sección 1.2).
3. **Regiones nuestras:** centromex, popo y colima, y una región sur cada 10 minutos. Para cada región se hacen la ceniza y las RGB de ceniza y de SO₂.
   - Hecho el 2026-12-10: la operación en tahan pasó de `ashpapergeo` a `centromexgeo` (`69764fe`); la salida está en `/data/ceniza/oper/centromexgeo/` desde el escaneo de las 19:06 UTC.
   - Falta: popo, colima y sur (la región sur y colima no están en `CLIP_REGIONS`), y las RGB.
4. **Víctor pasa los scripts** que generan las RGB de ceniza y de SO₂ de TeraScan.
5. **Comparar las RGB de TeraScan con las de hpsv** y ver por qué se pierde resolución.
6. **Objetivo de la implementación:** dejar de usar CSPP; encontrar un algoritmo propio para la fase de nube.

Sin acuerdo registrado en las notas: R04 (4.2), HAP bajo nube mixta (4.3), LAP como prueba propia (4.4), la clase nube en la evaluación (4.5), las escenas nocturnas del artículo (4.6), quién avisa a los usuarios y quién manda la solicitud a CENAPRED. La solicitud está redactada (2026-12-10), falta la firma.
