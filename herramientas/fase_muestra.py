#!/usr/bin/env python3
"""Fase de la nube (ACTP) cerca del volcán en los días de la muestra de la comparación con TeraScan.

    herramientas/fase_muestra.py --l2 DIR --terascan DIR --muestra DIR [--procesos N]

--l2 tiene una carpeta por día (AAAAjjj/) con los ACTPC de CSPP; --muestra, las salidas de
reglas_terascan.py (AAAAjjj/nuestra/); --terascan, los GeoTIFF de TeraScan.

Por escaneo pasa la fase ACTP a la rejilla de TeraScan (vecino más cercano) y cuenta, entre los
píxeles a menos de --radio km del volcán:

- cuántos hay de cada fase (despejado, agua, superenfriada, mixta, hielo, desconocida);
- en qué fase están los píxeles donde TeraScan marca ceniza y la nuestra no, y al revés.

Ceniza son las clases 1 a 3 en las dos salidas. Escribe MUESTRA/fase.csv (un renglón por
escaneo) y un resumen por día. Solo se cuentan los escaneos que existen en las tres fuentes.
"""
import argparse
import csv
import datetime
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import rasterio
import xarray as xr
from pyproj import CRS
from rasterio.warp import Resampling, reproject

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compara_salidas import a_rejilla, lee, por_instante  # noqa: E402
from evalua_muestra import distancia_al_volcan  # noqa: E402

FASES = ("despejado", "agua", "superenfriada", "mixta", "hielo", "desconocida")  # ACTP, valores 0 a 5
CENIZA = [1, 2, 3]


def actp_por_instante(carpeta):
    archivos = {}
    for f in sorted(Path(carpeta).glob("*ACTPC*.nc")):
        inst = f.name.split("_s")[1][:11]
        archivos[inst] = f  # si hay varios, el último
    return archivos


def fase_en_rejilla(ruta, perfil):
    with xr.open_dataset(ruta) as ds:
        g = ds["goes_imager_projection"]
        h = float(g.perspective_point_height)
        crs = CRS.from_proj4(f"+proj=geos +h={h} +lon_0={g.longitude_of_projection_origin} "
                             f"+sweep={g.sweep_angle_axis} +a={g.semi_major_axis} +b={g.semi_minor_axis} "
                             "+units=m +no_defs")
        x = ds["x"].values.astype(float) * h
        y = ds["y"].values.astype(float) * h
        fase = ds["Phase"].values
    fase = np.where(np.isfinite(fase), fase, 255).astype(np.uint8)
    res = abs(x[1] - x[0])
    origen = rasterio.transform.from_origin(x[0] - res / 2, y[0] + res / 2, res, res)
    out = np.full(perfil["shape"], 255, np.uint8)
    reproject(fase, out, src_transform=origen, src_crs=crs, dst_transform=perfil["transform"],
              dst_crs=perfil["crs"], resampling=Resampling.nearest, src_nodata=255, dst_nodata=255)
    return out


def procesa_dia(tarea):
    dia, l2, terascan, radio = tarea
    nu = por_instante(dia / "nuestra")
    actp = actp_por_instante(l2 / dia.name)
    filas = []
    cerca = None
    for inst in sorted(set(nu) & set(actp) & set(terascan)):
        ts, pts, _ = lee(terascan[inst])
        if cerca is None:
            cerca = distancia_al_volcan(pts) < radio
        b, pb, _ = lee(nu[inst])
        b = a_rejilla(b, pb, pts)
        fase = fase_en_rejilla(actp[inst], pts)
        ts_c, nu_c = np.isin(ts, CENIZA) & cerca, np.isin(b, CENIZA) & cerca
        fila = {"instante": inst}
        for k, nombre in enumerate(FASES):
            en_fase = fase == k
            fila[nombre] = int((en_fase & cerca).sum())
            fila["ts_sin_nu_" + nombre] = int((en_fase & ts_c & ~nu_c).sum())
            fila["nu_sin_ts_" + nombre] = int((en_fase & nu_c & ~ts_c).sum())
        fila["sin_fase"] = int(((fase > 5) & cerca).sum())
        filas.append(fila)
    return filas


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--l2", type=Path, required=True)
    ap.add_argument("--terascan", type=Path, required=True)
    ap.add_argument("--muestra", type=Path, required=True)
    ap.add_argument("--radio", type=float, default=100, help="km alrededor del volcán")
    ap.add_argument("--procesos", type=int, default=8)
    args = ap.parse_args()

    terascan = por_instante(args.terascan)
    dias = sorted(d for d in args.muestra.iterdir() if (d / "nuestra").is_dir())
    with Pool(args.procesos) as pool:
        filas = [f for r in pool.map(procesa_dia, [(d, args.l2, terascan, args.radio) for d in dias]) for f in r]
    if not filas:
        sys.exit("No hay escaneos con las tres fuentes.")

    columnas = ["instante", "fecha_utc", *FASES, "sin_fase",
                *("ts_sin_nu_" + f for f in FASES), *("nu_sin_ts_" + f for f in FASES)]
    fecha = {f["instante"]: datetime.datetime.strptime(f["instante"], "%Y%j%H%M") for f in filas}
    with open(args.muestra / "fase.csv", "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(columnas)
        for f in filas:
            w.writerow([f["instante"], fecha[f["instante"]].strftime("%Y-%m-%d %H:%M"),
                        *(f[c] for c in columnas[2:])])

    por_dia = {}
    for f in filas:
        por_dia.setdefault(fecha[f["instante"]].date(), []).append(f)

    print(f"Fase ACTP a < {args.radio:g} km del volcán: {len(filas)} escaneos en {len(por_dia)} días.\n")
    print("Por día: % de los píxeles en cada fase (todo el día) y escaneos con más de la mitad en mixta o hielo")
    print(f"  {'día':10s} {'escaneos':>8s}" + "".join(f"{f[:8]:>9s}" for f in FASES) + f"{'mixta+hielo>50%':>17s}")
    for d, fs in sorted(por_dia.items()):
        total = sum(sum(f[x] for x in FASES) for f in fs) or 1
        pct = [100 * sum(f[x] for f in fs) / total for x in FASES]
        tapados = sum((f["mixta"] + f["hielo"]) > 0.5 * max(1, sum(f[x] for x in FASES)) for f in fs)
        print(f"  {d}  {len(fs):8d}" + "".join(f"{p:9.1f}" for p in pct) + f"{tapados:17d}")

    for prefijo, titulo in (("ts_sin_nu_", "TeraScan marca ceniza y la nuestra no"),
                            ("nu_sin_ts_", "la nuestra marca ceniza y TeraScan no")):
        print(f"\nPíxeles donde {titulo}, por fase (suma del día)")
        print(f"  {'día':10s}" + "".join(f"{f[:8]:>9s}" for f in FASES) + f"{'total':>9s}")
        for d, fs in sorted(por_dia.items()):
            n = [sum(f[prefijo + x] for f in fs) for x in FASES]
            print(f"  {d}" + "".join(f"{v:9d}" for v in n) + f"{sum(n):9d}")
    print(f"\nPor escaneo: {args.muestra / 'fase.csv'}")


if __name__ == "__main__":
    main()
