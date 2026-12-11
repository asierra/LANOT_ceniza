# Fase sin CSPP, paso 1: fase desde las L1b contra ACTP

- **Fecha:** 2026-12-11
- **Estado:** hecho. Conclusión: la calibración desde las L1b está resuelta; la fase desde las L1b reproduce bien ACTP en general, pero no en los píxeles candidatos a ceniza, y por eso cambia mucho el HAP y el LAP. Falta decidir el paso 2 con Víctor.
- **Plan:** `doc/2026-12-11_fase_sin_cspp.md`.

## Qué se hizo

- **Herramientas:**
  - `herramientas/fase_umbrales.py` calibra las L1b, calcula la fase (por umbrales fijos o con árboles de decisión) y la compara con ACTP. También compara la ceniza de `classify_ash` con ACTP y con la fase nueva. Opcionalmente guarda una muestra de píxeles.
  - `herramientas/entrena_fase.py` entrena los árboles (requiere scikit-learn) y los escribe en JSON. `fase_umbrales.py --arboles` los aplica sin scikit-learn.
- **Datos:** 150 escaneos CONUS de 2019 (GOES-16), el primero de cada hora disponible en 12 días, con sus L1b (`tahan:/data/ceniza/l1`) y su ACTP de CSPP (`/data/ceniza/l2`). Se usan los mismos L2 de CSPP para la referencia.
  - **Días de ajuste:** 051, 165, 236, 293, 311 y 360 (77 escaneos).
  - **Días de prueba:** 053, 100, 202, 284, 310 y 355 (73 escaneos).

  Todos los números de abajo son de los días de prueba, en el rectángulo de centromex.
- **Resultados guardados:** CSV, árboles y muestra de píxeles en `tahan:/data/ceniza/fase_sin_cspp/2026-12-11/`.

## Calibración: resuelta

Diferencias entre lo calibrado desde las L1b y el CMIP de CSPP, en 150 escaneos:

| banda | rmse | máximo |
|---|---|---|
| C04 (reflectancia) | 0.0000 | 0.0002 |
| C07 | 0.004 K | 0.007 K |
| C11 | 0.015 K | 0.026 K |
| C13 | 0.018 K | 0.031 K |
| C15 | 0.017 K | 0.030 K |

El CMIP de CSPP marca sin datos ~7 300 píxeles (0.04 %) que las L1b sí tienen. Con la fase de las L1b quedan casi todos como sin ceniza.

## Fase: buena en general

Acuerdo con ACTP en los píxeles al azar:

| fase | noche | crepúsculo | día | total |
|---|---|---|---|---|
| umbrales de la literatura (versión 0) | | | | 41.4 % |
| árboles, profundidad 3 | 84.3 % | 81.2 % | 85.1 % | 84.3 % |
| árboles, profundidad 5 | 85.4 % | 84.8 % | 87.9 % | 86.3 % |
| árboles, profundidad 8 | 87.9 % | 85.8 % | 90.4 % | 88.6 % |

- **Versión 0:** con umbrales de la literatura, de día marca como nube el 93 % de lo despejado y llama agua a los cirros delgados.
- **Árboles:** se entrenan sobre los días de ajuste, uno por bloque de iluminación. Lo que más pesa es T8.4−T11 de noche y en el crepúsculo, y R1.37 y T11 de día; son las pruebas físicas conocidas. Con profundidad 3 caben en una página.
- **Despejado y hielo**, las fases más comunes, salen bien: 92 % y 94 % con profundidad 8.
- **Mixta y superenfriada** salen mal: 31 % y 60 %. Son pocas y casi siempre se confunden con hielo.

## Ceniza: el HAP cambia mucho

`classify_ash` con el perfil del Popocatépetl. Se compara el CMIP con ACTP (referencia) contra el CMIP con la fase nueva:

| fase | píxeles de ceniza con ACTP | con la fase nueva | en la misma clase | acuerdo en la clase nube |
|---|---|---|---|---|
| versión 0 | 692 | 7 199 | 645 | 57 % |
| árboles, profundidad 3 | 692 | 571 | 279 | 92 % |
| árboles, profundidad 5 | 692 | 642 | 317 | 93 % |
| árboles, profundidad 8 | 692 | 671 | 345 | 94 % |

- **CA:** idéntico. No depende de la fase.
- **HAP:** con profundidad 8, solo 29 % del HAP de ACTP sigue HAP; 69 % pasa a nube. El HAP que ACTP deja vivo está bajo nube mixta, superenfriada o despejado, y los árboles ahí dicen hielo.
- **LAP:** 36 % sigue LAP.
- **Sin CSPP:** con las bandas también desde las L1b, la cadena completa da casi lo mismo (663 píxeles de ceniza, 329 en la misma clase). La diferencia es la fase, no la calibración.

### Por qué falla justo en la ceniza

- **Los candidatos son casi todos hielo.** Los candidatos a ceniza (píxeles que son HAP o LAP antes de aplicar la fase) son ~95 % hielo según ACTP, y los árboles aciertan ese hielo (96–99 %). Lo que decide el HAP final es el ~3 % que ACTP llama mixta, y ahí los árboles aciertan 33–43 %.
- **Darles peso no ayuda.** Entrenar con más peso en los candidatos (×5, ×20) casi no cambia nada.
- **Parece un límite de información.** Un modelo mucho más flexible (gradient boosting), entrenado solo con candidatos, tampoco separa mixta de hielo. Con clases balanceadas, de noche recupera 79 % de la mixta, pero llama mixta al 5.8 % del hielo: ~460 falsos contra ~205 verdaderos. ACTP decide la fase mixta con radiancias de cielo despejado de un modelo de transferencia radiativa y datos del modelo numérico, que las L1b solas no tienen.
- **Cambiar la regla de la mixta tampoco lo arregla.** Con `hap.mixta = "sin_ceniza"` (pregunta 4.3 de `doc/2026-12-10_junta_victor.md`), en las dos clasificaciones, el HAP de ACTP baja a 163 píxeles y los árboles conservan 42 %. Lo que queda está bajo despejado o superenfriada, y los árboles siguen diciendo hielo o mixta.

## Lo que esto significa

1. **Reproducir ACTP en los píxeles de ceniza desde las L1b no es alcanzable.** Ni con umbrales ni con árboles: cambiar ACTP por una fase de las L1b cambia la mitad del HAP y del LAP.
2. **Pero ACTP no es la verdad.** Que la fase nueva difiera de ACTP en el HAP no dice si detecta peor la ceniza real. El HAP bajo nube mixta es justo donde la nuestra tiene falsas alarmas (03-17 en `doc/2026-12-10_junta_victor.md`).
3. **Muestra chica.** Los días de prueba tienen poca ceniza: 692 píxeles en 73 escaneos.

## Opciones para el paso 2 (por decidir con Víctor)

- **A. Evaluar contra la verdad, no contra ACTP.** Comparar la ceniza con ACTP y con los árboles contra referencias independientes: las escenas validadas del artículo (2019, con L1b en tahan) y avisos del VAAC. Si la fase de las L1b no detecta peor, se puede adoptar aunque difiera de ACTP. Es lo que decide.
- **B. Quedarse con CSPP pero hacerlo más barato.** Son ~43 s de ~240 s. Correr CSPP solo sobre los segmentos que cubren las regiones, si `aitf` lo permite, podría bajar mucho ese tiempo sin cambiar la salida. Hay que investigarlo.
- **C. Quedarse con CSPP como está.** Si la latencia actual basta.
