#!/usr/bin/env python3
"""Fase de nube por umbrales desde las L1b, comparada con la fase ACTP de CSPP.

Paso 1 de doc/2026-12-11_fase_sin_cspp.md.

    herramientas/fase_umbrales.py --l1 DIR --l2 DIR [--date-tree] --salida DIR INSTANTE...
    herramientas/fase_umbrales.py --resumen DIR [--dias AAAAjjj,...]

--l1 tiene las L1b CONUS sueltas (*.nc) o en un .tgz por escaneo
(OR_ABI-L1b-RadC_G16_sAAAAjjjHHMMSSs.tgz, como /data/ceniza/l1 en tahan). --l2, los L2 de
CSPP del mismo escaneo (CMIP y ACTP); con --date-tree, en --l2/AAAA/MM/DD.

Por escaneo, en el rectángulo de --region (centromex por omisión), en la rejilla de 2 km:

1. Calibración: reflectancia de C04 y temperaturas de brillo de C07, C11, C13 y C15 desde las
   L1b, comparadas con el CMIP de CSPP.
2. Fase por umbrales, contra ACTP, por bloque de iluminación del perfil: los de
   fase_por_umbrales (versión 0, de la literatura) o, con --arboles, los de los árboles de
   decisión que entrena herramientas/entrena_fase.py (un árbol por bloque, en JSON).
3. Ceniza: classify_ash con el CMIP y ACTP (la referencia) contra classify_ash con el CMIP y la
   fase por umbrales (efecto de la fase sola) y con las L1b calibradas y la fase por umbrales
   (la cadena sin CSPP).

Escribe en --salida, un renglón por combinación con su número de píxeles:
    calibracion.csv   instante, banda, n, sesgo, rmse, max_abs
    fase.csv          instante, bloque, actp, umbrales, n
    ceniza.csv        instante, bloque, caso (fase|sin_cspp), referencia, nueva, n
    pixeles/INSTANTE.npz   con --pixeles N: N píxeles al azar de la región y todos los de
                      ceniza y de candidatos (HAP o LAP antes de la fase), con las bandas
                      calibradas, el SZA, ACTP y las clases de referencia antes y después de la fase,
                      para ajustar los umbrales sin volver a leer las L1b
--resumen suma esos CSV (todos los días o los de --dias) e imprime las tablas.

INSTANTE es YYYYjjjHHMM como en los nombres de los archivos.
"""
import argparse
import collections
import csv
import datetime
import json
import re
import sys
import tarfile
import tempfile
from pathlib import Path

import numpy as np
import xarray as xr
from pyproj import CRS, Transformer

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import detect_ash as d  # noqa: E402

FASES = d.FASES   # despejado, agua, superenfriada, mixta, hielo, desconocida (0 a 5)
DESPEJADO, AGUA, SUPERENFRIADA, MIXTA, HIELO, DESCONOCIDA = range(6)
CLASES = {0: "sin_ceniza", 1: "CA", 2: "HAP", 3: "LAP", d.NUBE: "nube", d.SIN_DATOS: "sin_datos"}

# Umbrales de la fase. Versión 0: valores de la literatura, sin ajustar a ACTP.
U = dict(
    t11_frio=260.0,       # K: más frío que esto es nube en cualquier caso
    split=2.5,            # K: T11 − T12 mayor que esto es nube delgada (cirros)
    t39_t11_noche=-2.5,   # K: de noche, T3.9 − T11 menor que esto es nube de agua
    r064_dia=0.35,        # de día, reflectancia de C02 mayor que esto es nube
    r137_dia=0.03,        # de día, reflectancia de C04 mayor que esto es nube alta
    t11_hielo=238.0,      # K: nube más fría que esto es hielo
    t11_agua=273.0,       # K: nube más caliente que esto es agua
    t11_mixta=253.0,      # K: entre t11_hielo y esto, mixta (si 8.4−11 no decide)
    btd85_hielo=0.5,      # K: T8.4 − T11 mayor que esto es hielo
    btd85_agua=-1.0,      # K: T8.4 − T11 menor que esto es agua (superenfriada si T11 < 273)
)

# Bandas que se leen de las L1b y factor de su resolución respecto a 2 km.
BANDAS_L1B = {"C02": 4, "C04": 1, "C05": 2, "C07": 1, "C11": 1, "C13": 1, "C14": 1, "C15": 1}
REFLECTANCIA = {"C02", "C04", "C05"}
BANDAS_CMIP = ["C04", "C07", "C11", "C13", "C15"]
_BANDA = re.compile(r"RadC-M\dC(\d{2})_")


def banda_de(nombre):
    m = _BANDA.search(nombre)
    return f"C{m[1]}" if m else None


def fase_por_umbrales(b, sza, perfil, u=U):
    """Fase (0 a 5, como ACTP) a partir de las bandas calibradas `b` (dict de arreglos)."""
    t11, t12, t85, t39 = b["C14"], b["C15"], b["C11"], b["C07"]
    noche = sza > perfil.noche_min
    dia = sza < perfil.dia_max
    with np.errstate(invalid="ignore"):
        nube = (t11 < u["t11_frio"]) | (t11 - t12 > u["split"])
        nube |= noche & (t39 - t11 < u["t39_t11_noche"])
        nube |= dia & ((b["C02"] > u["r064_dia"]) | (b["C04"] > u["r137_dia"]))
        btd85 = t85 - t11
        fase = np.full(t11.shape, MIXTA, dtype=np.int16)
        fase[(t11 < u["t11_mixta"]) & (btd85 <= u["btd85_agua"])] = MIXTA
        fase[(t11 >= u["t11_mixta"]) & (btd85 <= u["btd85_agua"])] = SUPERENFRIADA
        fase[btd85 > u["btd85_hielo"]] = HIELO
        fase[t11 < u["t11_hielo"]] = HIELO
        fase[t11 >= u["t11_agua"]] = AGUA
    fase[~nube] = DESPEJADO
    fase[~np.isfinite(t11)] = -1
    return fase


def rasgos(b, sza, bloque):
    """Variables de la fase para un bloque de iluminación: (matriz n × k, nombres).

    `b` tiene las bandas calibradas (C02, C04, C05, C07, C11, C13, C14, C15), ya aplanadas o
    no, y std3_c14 (desviación estándar de T11 en ventanas de 3 × 3). Las mismas para entrenar
    (entrena_fase.py) y para aplicar (fase_por_arboles)."""
    t11 = b["C14"]
    r = {"T11": t11, "T11-T12": t11 - b["C15"], "T8.4-T11": b["C11"] - t11, "T10.3-T11": b["C13"] - t11,
         "std3_T11": b["std3_c14"]}
    if bloque in ("noche", "crepusculo"):
        r["T3.9-T11"] = b["C07"] - t11
    if bloque == "crepusculo":
        r["sza"] = sza
    if bloque == "dia":
        mu = np.cos(np.radians(sza))
        r.update({"R0.64": b["C02"] / mu, "R1.37": b["C04"] / mu, "R1.6": b["C05"] / mu,
                  "R1.6/R0.64": b["C05"] / np.maximum(b["C02"], 1e-3)})
    nombres = list(r)
    return np.column_stack([np.ravel(r[n]) for n in nombres]).astype(np.float64), nombres


def fase_por_arboles(b, sza, perfil, arboles):
    """Fase (0 a 5, como ACTP) con un árbol de decisión por bloque de iluminación.

    `arboles`: {bloque: {"rasgos": [...], "izq": [...], "der": [...], "rasgo": [...],
    "umbral": [...], "clase": [...]}}, el formato de entrena_fase.py. En cada nodo interno se va a
    la izquierda si rasgo ≤ umbral; las hojas tienen izq = −1."""
    forma = b["C14"].shape
    fase = np.full(int(np.prod(forma)), -1, dtype=np.int16)
    for bloque, m in bloques(np.ravel(sza), perfil).items():
        a = arboles[bloque]
        X, nombres = rasgos(b, sza, bloque)
        if nombres != a["rasgos"]:
            raise ValueError(f"Árbol de {bloque}: rasgos {a['rasgos']}, se calcularon {nombres}")
        ok = m & np.isfinite(X).all(axis=1)
        X = X[ok]
        izq, der = np.asarray(a["izq"]), np.asarray(a["der"])
        rasgo, umbral, clase = np.asarray(a["rasgo"]), np.asarray(a["umbral"]), np.asarray(a["clase"])
        nodo = np.zeros(len(X), dtype=np.int64)
        while True:
            interno = izq[nodo] >= 0
            if not interno.any():
                break
            n = nodo[interno]
            va_izq = X[np.flatnonzero(interno), rasgo[n]] <= umbral[n]
            nodo[interno] = np.where(va_izq, izq[n], der[n])
        fase[ok] = clase[nodo]
    return fase.reshape(forma)


def archivos_l1b(carpeta, instante, temporal):
    """{banda: ruta} de las L1b del instante, sacando del .tgz las que hagan falta."""
    carpeta = Path(carpeta)
    sueltos = {}
    for f in carpeta.glob(f"OR_ABI-L1b-RadC-M?C??_G??_s{instante}*.nc"):
        sueltos[banda_de(f.name)] = f
    if all(b in sueltos for b in BANDAS_L1B):
        return sueltos
    tgz = sorted(carpeta.glob(f"OR_ABI-L1b-RadC_G??_s{instante}*.tgz"))
    if not tgz:
        raise FileNotFoundError(f"No hay L1b de {instante} en {carpeta}")
    rutas = {}
    with tarfile.open(tgz[0]) as t:
        for m in t.getmembers():
            banda = banda_de(m.name)
            if banda in BANDAS_L1B:
                t.extract(m, temporal, filter="data")
                rutas[banda] = Path(temporal) / m.name
    faltan = [b for b in BANDAS_L1B if b not in rutas]
    if faltan:
        raise FileNotFoundError(f"{tgz[0].name}: faltan {faltan}")
    return rutas


def calibra(ruta, ys, xs, factor):
    """Banda calibrada en la ventana (ys, xs) de 2 km; las finas se promedian por bloques."""
    with xr.open_dataset(ruta) as ds:
        rad = ds["Rad"].values[ys.start * factor:ys.stop * factor,
                               xs.start * factor:xs.stop * factor].astype(np.float64)
        if "kappa0" in ds and np.isfinite(float(ds["kappa0"])) and float(ds["kappa0"]) > 0 \
                and ds["band_id"].values.item() <= 6:
            v = rad * float(ds["kappa0"])
        else:
            fk1, fk2 = float(ds["planck_fk1"]), float(ds["planck_fk2"])
            bc1, bc2 = float(ds["planck_bc1"]), float(ds["planck_bc2"])
            with np.errstate(invalid="ignore", divide="ignore"):
                v = (fk2 / np.log(fk1 / rad + 1.0) - bc1) / bc2
    if factor > 1:
        h, w = v.shape[0] // factor, v.shape[1] // factor
        v = v[:h * factor, :w * factor].reshape(h, factor, w, factor).mean(axis=(1, 3))
    return v.astype(np.float32)


def rejilla(ruta_c13, puntos):
    """Ventana de 2 km que contiene a la región, lat/lon de sus píxeles y la máscara de la región."""
    with xr.open_dataset(ruta_c13) as ds:
        p = ds["goes_imager_projection"]
        h = float(p.perspective_point_height)
        crs = CRS.from_proj4(f"+proj=geos +h={h} +lon_0={p.longitude_of_projection_origin} "
                             f"+sweep={p.sweep_angle_axis} +a={p.semi_major_axis} "
                             f"+b={p.semi_minor_axis} +units=m +no_defs")
        x = ds["x"].values.astype(np.float64) * h
        y = ds["y"].values.astype(np.float64) * h
        hora = d.parse_fecha(ds.attrs["time_coverage_start"]).replace(tzinfo=datetime.timezone.utc)
    # Margen de 10 %, como process_instant con reproyección: el kernel ve a sus vecinos.
    x0, y0, x1, y1 = d.limites_goes(puntos, Transformer.from_crs("EPSG:4326", crs, always_xy=True), margen=0.1)
    ix = sorted([int(np.argmin(abs(x - x0))), int(np.argmin(abs(x - x1)))])
    iy = sorted([int(np.argmin(abs(y - y1))), int(np.argmin(abs(y - y0)))])
    xs, ys = slice(ix[0], ix[1] + 1), slice(iy[0], iy[1] + 1)
    lon, lat = Transformer.from_crs(crs, "EPSG:4326", always_xy=True).transform(*np.meshgrid(x[xs], y[ys]))
    lon_min, lat_min, lon_max, lat_max = d.limites_region(puntos)
    with np.errstate(invalid="ignore"):
        dentro = (lon >= lon_min) & (lon <= lon_max) & (lat >= lat_min) & (lat <= lat_max)
    return ys, xs, lon, lat, dentro, hora


def lee_l2(carpeta, instante, ys, xs, forma_completa):
    archivos, faltan = d.busca_archivos(carpeta, instante)
    if faltan:
        raise FileNotFoundError(f"Faltan {faltan} de {instante} en {carpeta}")
    out = {}
    for prod, var in [(b, "CMI") for b in BANDAS_CMIP] + [("ACTP", "Phase")]:
        with xr.open_dataset(archivos[prod]) as ds:
            v = ds[var].values
            if v.shape != forma_completa:
                raise ValueError(f"{prod} de {instante}: forma {v.shape}, la de las L1b es {forma_completa}")
            out[prod] = v[ys, xs].astype(np.float32)
    return out


def bloques(sza, perfil):
    return {"noche": sza > perfil.noche_min, "crepusculo": (sza >= perfil.dia_max) & (sza <= perfil.noche_min),
            "dia": sza < perfil.dia_max}


def cuenta(ref, nueva, mascara):
    pares = collections.Counter(zip(ref[mascara].tolist(), nueva[mascara].tolist()))
    return sorted(pares.items())


def guarda_pixeles(ruta, n, b, sza, actp, c_ref, c_previa, lat, lon, mascara, semilla=0):
    """Muestra de píxeles para ajustar los umbrales sin volver a leer las L1b: n al azar de la
    región, más todos los que la referencia marca como ceniza (CA, HAP o LAP) y todos los
    candidatos, los que son HAP o LAP antes de aplicar la fase (c_previa): en ellos la fase
    decide la clase final."""
    idx = np.flatnonzero(mascara)
    rng = np.random.default_rng(semilla)
    azar = rng.choice(idx, size=min(n, idx.size), replace=False)
    ceniza = np.flatnonzero(mascara & (np.isin(c_ref, [1, 2, 3]) | np.isin(c_previa, [2, 3])))
    elegidos = np.union1d(azar, ceniza)
    campos = {k: v.ravel()[elegidos] for k, v in b.items()}
    campos.update(sza=sza.ravel()[elegidos], actp=actp.ravel()[elegidos],
                  ceniza_ref=c_ref.ravel()[elegidos], ceniza_previa=c_previa.ravel()[elegidos],
                  lat=lat.ravel()[elegidos], lon=lon.ravel()[elegidos],
                  al_azar=np.isin(elegidos, azar))   # para estadísticas sin sesgo, solo estos
    ruta.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(ruta, **campos)


def procesa(instante, args, perfil, eph, ts):
    puntos = d.CLIP_REGIONS[args.region]
    l2 = Path(args.l2)
    if args.date_tree:
        info = d.parse_moment_string(instante)[0]
        l2 = d.carpeta_del_instante(l2, info, use_date_tree=True)
    with tempfile.TemporaryDirectory(dir=args.temporal) as tmp:
        rutas = archivos_l1b(args.l1, instante, tmp)
        ys, xs, lon, lat, dentro, hora = rejilla(rutas["C13"], puntos)
        with xr.open_dataset(rutas["C13"]) as ds:
            forma = ds["Rad"].shape
        b = {k: calibra(rutas[k], ys, xs, f) for k, f in BANDAS_L1B.items()}
    b["std3_c14"] = d.genera_media_dst(b["C14"], kernel_size=3)[1]
    ref = lee_l2(l2, instante, ys, xs, forma)
    sza = d.get_sun_zenith_angle(lat, lon, hora, eph, ts)

    filas_cal = []
    for k in BANDAS_CMIP:
        ok = dentro & np.isfinite(b[k]) & np.isfinite(ref[k])
        dif = (b[k] - ref[k])[ok].astype(np.float64)
        filas_cal.append([instante, k, int(ok.sum()), f"{dif.mean():.5f}", f"{np.sqrt((dif ** 2).mean()):.5f}",
                          f"{np.abs(dif).max():.5f}"])

    fase = fase_por_arboles(b, sza, perfil, args.arboles) if args.arboles else fase_por_umbrales(b, sza, perfil)
    actp = np.where(np.isfinite(ref["ACTP"]), ref["ACTP"], -1).astype(np.int16)
    filas_fase = []
    for nombre, m in bloques(sza, perfil).items():
        for (r, n_), c in cuenta(actp, fase, dentro & m & (actp >= 0) & (fase >= 0)):
            filas_fase.append([instante, nombre, FASES[r], FASES[n_], c])

    def clasifica(bandas, phase):
        valido = (np.isfinite(bandas["C07"]) & np.isfinite(bandas["C11"]) & np.isfinite(bandas["C13"])
                  & np.isfinite(bandas["C15"]) & np.isfinite(phase) & np.isfinite(lon))
        return d.classify_ash(bandas["C04"], bandas["C07"], bandas["C11"], bandas["C13"], bandas["C15"],
                              phase, sza, valido, perfil=perfil)

    fase_f = np.where(fase >= 0, fase, np.nan).astype(np.float32)
    c_ref = clasifica(ref, ref["ACTP"])
    if args.pixeles:
        # Clase antes de la fase: con fase despejado la tabla deja CA, HAP y LAP como están.
        c_previa = clasifica(ref, np.zeros_like(ref["ACTP"]))
        guarda_pixeles(Path(args.salida) / "pixeles" / f"{instante}.npz", args.pixeles, b, sza, actp, c_ref,
                       c_previa, lat, lon, dentro & (actp >= 0) & np.isfinite(b["C14"]))
    filas_cen = []
    for caso, c_nueva in [("fase", clasifica(ref, fase_f)), ("sin_cspp", clasifica(b, fase_f))]:
        for nombre, m in bloques(sza, perfil).items():
            for (r, n_), c in cuenta(c_ref, c_nueva, dentro & m):
                filas_cen.append([instante, nombre, caso, CLASES[r], CLASES[n_], c])
    return filas_cal, filas_fase, filas_cen


def escribe(ruta, cabecera, filas):
    nuevo = not ruta.exists()
    with open(ruta, "a", newline="") as f:
        w = csv.writer(f)
        if nuevo:
            w.writerow(cabecera)
        w.writerows(filas)


# --- Resumen ---

def lee_csv(ruta, dias):
    with open(ruta) as f:
        return [r for r in csv.DictReader(f) if not dias or r["instante"][:7] in dias]


def tabla(conteos, filas, columnas, titulo):
    """Matriz de confusión: renglones = referencia, columnas = nueva, en % del renglón."""
    print(f"\n{titulo}")
    print(f"{'':>14}" + "".join(f"{c[:11]:>12}" for c in columnas) + f"{'n':>12}")
    for r in filas:
        tot = sum(conteos.get((r, c), 0) for c in columnas)
        if tot == 0:
            continue
        print(f"{r:>14}" + "".join(f"{100 * conteos.get((r, c), 0) / tot:11.1f}%" for c in columnas) + f"{tot:12d}")
    total = sum(conteos.values())
    acuerdo = sum(v for (r, c), v in conteos.items() if r == c)
    print(f"{'acuerdo':>14} {100 * acuerdo / total:.1f}% de {total}" if total else "")


def resumen(carpeta, dias):
    carpeta = Path(carpeta)
    cal = lee_csv(carpeta / "calibracion.csv", dias)
    print(f"Escaneos: {len({r['instante'] for r in cal})}; días: {', '.join(sorted({r['instante'][:7] for r in cal}))}")
    print("\nCalibración (L1b − CMIP de CSPP), en la región:")
    for banda in BANDAS_CMIP:
        rs = [r for r in cal if r["banda"] == banda]
        n = sum(int(r["n"]) for r in rs)
        sesgo = sum(float(r["sesgo"]) * int(r["n"]) for r in rs) / n
        rmse = np.sqrt(sum(float(r["rmse"]) ** 2 * int(r["n"]) for r in rs) / n)
        print(f"  {banda}: sesgo {sesgo:+.4f}, rmse {rmse:.4f}, máx {max(float(r['max_abs']) for r in rs):.4f}")

    fase = lee_csv(carpeta / "fase.csv", dias)
    for bloque in ["noche", "crepusculo", "dia", None]:
        c = collections.Counter()
        for r in fase:
            if bloque is None or r["bloque"] == bloque:
                c[(r["actp"], r["umbrales"])] += int(r["n"])
        tabla(c, FASES, FASES, f"Fase, {bloque or 'todos los bloques'} (renglón: ACTP; columna: umbrales)")

    cen = lee_csv(carpeta / "ceniza.csv", dias)
    clases = list(CLASES.values())
    for caso in ["fase", "sin_cspp"]:
        c = collections.Counter()
        for r in cen:
            if r["caso"] == caso:
                c[(r["referencia"], r["nueva"])] += int(r["n"])
        tabla(c, clases, clases, f"Ceniza, caso {caso} (renglón: con ACTP; columna: con la fase por umbrales)")
        cen_ref = sum(v for (r, n_), v in c.items() if r in ("CA", "HAP", "LAP"))
        cen_nueva = sum(v for (r, n_), v in c.items() if n_ in ("CA", "HAP", "LAP"))
        igual = sum(v for (r, n_), v in c.items() if r == n_ and r in ("CA", "HAP", "LAP"))
        print(f"  píxeles de ceniza: con ACTP {cen_ref}, con umbrales {cen_nueva}, en la misma clase {igual}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("instantes", nargs="*")
    ap.add_argument("--l1")
    ap.add_argument("--l2")
    ap.add_argument("--date-tree", action="store_true")
    ap.add_argument("--region", default="centromex", choices=list(d.CLIP_REGIONS))
    ap.add_argument("--salida")
    ap.add_argument("--temporal", help="carpeta para extraer los .tgz (por omisión, la del sistema)")
    ap.add_argument("--perfil", default=d.PERFIL_POR_OMISION,
                    help="perfil de umbrales de classify_ash (nombre o ruta .toml), para las dos clasificaciones")
    ap.add_argument("--arboles", metavar="JSON", help="fase con los árboles de entrena_fase.py")
    ap.add_argument("--pixeles", type=int, default=0, metavar="N",
                    help="guarda en --salida/pixeles/ N píxeles al azar por escaneo, más los de ceniza")
    ap.add_argument("--resumen", metavar="DIR")
    ap.add_argument("--dias", help="con --resumen: solo estos días (AAAAjjj, separados por coma)")
    args = ap.parse_args()

    if args.resumen:
        resumen(args.resumen, set(args.dias.split(",")) if args.dias else None)
        return
    if not (args.l1 and args.l2 and args.salida and args.instantes):
        ap.error("hacen falta --l1, --l2, --salida e instantes (o --resumen)")
    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)
    if args.arboles:
        args.arboles = json.loads(Path(args.arboles).read_text())["arboles"]
    perfil = d.carga_perfil(args.perfil)
    eph, ts = d.carga_efemerides()
    fallas = 0
    for instante in args.instantes:
        try:
            cal, fase, cen = procesa(instante, args, perfil, eph, ts)
        except (FileNotFoundError, ValueError) as e:
            print(f"{instante}: {e}", file=sys.stderr)
            fallas += 1
            continue
        escribe(salida / "calibracion.csv", ["instante", "banda", "n", "sesgo", "rmse", "max_abs"], cal)
        escribe(salida / "fase.csv", ["instante", "bloque", "actp", "umbrales", "n"], fase)
        escribe(salida / "ceniza.csv", ["instante", "bloque", "caso", "referencia", "nueva", "n"], cen)
        print(f"{instante}: listo", flush=True)
    sys.exit(1 if fallas else 0)


if __name__ == "__main__":
    main()
