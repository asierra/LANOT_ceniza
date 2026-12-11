#!/usr/bin/env python3
"""Entrena árboles de decisión para la fase de nube desde las L1b, uno por bloque de iluminación.

Paso 1 de doc/2026-12-11_fase_sin_cspp.md. Requiere scikit-learn (no es dependencia del
paquete: solo hace falta para entrenar).

    herramientas/entrena_fase.py --pixeles DIR --ajuste AAAAjjj,... --profundidad N --salida arboles.json

--pixeles es la carpeta pixeles/ de fase_umbrales.py --pixeles. Se entrena con los días de
--ajuste y se mide con los demás. El objetivo es la fase ACTP de CSPP. Se entrena con los
píxeles tomados al azar y, con --peso-candidatas W > 0, también con los candidatos a ceniza
(HAP o LAP antes de aplicar la fase), cada uno con peso W: son pocos, pero en ellos la fase
decide la clase final. El acuerdo se reporta en los píxeles al azar y en los candidatos. Las variables son las de
fase_umbrales.rasgos: temperaturas y diferencias del infrarrojo y la textura de T11 siempre,
3.9−11 de noche y en el crepúsculo, y reflectancias de día.

Escribe el JSON que lee fase_umbrales.py --arboles: por bloque, los rasgos y los nodos del
árbol (izq, der, rasgo, umbral, clase), y además los días, la profundidad y el acuerdo con
ACTP en los días de prueba. Imprime la matriz de confusión de cada bloque y, con --texto, los
árboles como reglas.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.tree import DecisionTreeClassifier, export_text

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fase_umbrales import FASES, rasgos  # noqa: E402

BLOQUES = {"noche": lambda s: s > 85, "crepusculo": lambda s: (s >= 70) & (s <= 85), "dia": lambda s: s < 70}


def carga(carpeta, dias):
    partes = []
    for f in sorted(Path(carpeta).glob("*.npz")):
        if f.stem[:7] in dias:
            z = np.load(f)
            partes.append({k: z[k] for k in z.files})
    if not partes:
        raise SystemExit(f"No hay píxeles de {sorted(dias)} en {carpeta}")
    return {k: np.concatenate([p[k] for p in partes]) for k in partes[0]}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pixeles", required=True)
    ap.add_argument("--ajuste", required=True, help="días de entrenamiento, AAAAjjj separados por coma")
    ap.add_argument("--profundidad", type=int, default=5)
    ap.add_argument("--hoja-minima", type=int, default=200, help="píxeles mínimos por hoja")
    ap.add_argument("--peso-candidatas", type=float, default=0.0,
                    help="peso de los candidatos a ceniza en el entrenamiento (0: no se usan)")
    ap.add_argument("--salida")
    ap.add_argument("--texto", action="store_true", help="imprime los árboles como reglas")
    args = ap.parse_args()

    todos = {f.stem[:7] for f in Path(args.pixeles).glob("*.npz")}
    ajuste = set(args.ajuste.split(","))
    prueba = todos - ajuste
    aj, pr = carga(args.pixeles, ajuste), carga(args.pixeles, prueba)
    print(f"Ajuste: {', '.join(sorted(ajuste))}\nPrueba: {', '.join(sorted(prueba))}")

    salida = {"profundidad": args.profundidad, "hoja_minima": args.hoja_minima,
              "peso_candidatas": args.peso_candidatas,
              "dias_ajuste": sorted(ajuste), "dias_prueba": sorted(prueba), "arboles": {}, "acuerdo_prueba": {}}
    aciertos = total = 0
    for bloque, en in BLOQUES.items():
        datos = []
        for z in (aj, pr):
            m = en(z["sza"])
            X, nombres = rasgos({k: v[m] for k, v in z.items()}, z["sza"][m], bloque)
            y = z["actp"][m]
            azar = z["al_azar"][m]
            cand = np.isin(z["ceniza_previa"][m], [2, 3]) if "ceniza_previa" in z else np.zeros_like(azar)
            ok = np.isfinite(X).all(axis=1) & (y >= 0) & (y <= 5)
            datos.append((X[ok], y[ok], azar[ok], cand[ok]))
        (Xa, ya, aza, cana), (Xp, yp_todo, azp, canp) = datos
        entra = aza | (cana if args.peso_candidatas > 0 else False)
        peso = np.where(aza, 1.0, args.peso_candidatas)[entra]
        arbol = DecisionTreeClassifier(max_depth=args.profundidad, min_samples_leaf=args.hoja_minima,
                                       random_state=0).fit(Xa[entra], ya[entra], sample_weight=peso)
        pred_todo = arbol.predict(Xp)
        pred, yp = pred_todo[azp], yp_todo[azp]
        Xa, ya = Xa[aza], ya[aza]
        acuerdo = float((pred == yp).mean())
        aciertos += int((pred == yp).sum()); total += len(yp)
        t = arbol.tree_
        salida["arboles"][bloque] = {
            "rasgos": nombres, "izq": t.children_left.tolist(), "der": t.children_right.tolist(),
            "rasgo": t.feature.tolist(), "umbral": t.threshold.tolist(),
            "clase": [int(arbol.classes_[np.argmax(v)]) for v in t.value[:, 0, :]]}
        salida["acuerdo_prueba"][bloque] = round(acuerdo, 4)

        print(f"\n{bloque}: {len(ya)} píxeles de ajuste, {len(yp)} de prueba; acuerdo con ACTP en prueba "
              f"{100 * acuerdo:.1f}% (en ajuste {100 * arbol.score(Xa, ya):.1f}%)")
        print(f"{'':>14}" + "".join(f"{f[:11]:>12}" for f in FASES[:5]) + f"{'n':>10}")
        for c in range(5):
            m = yp == c
            if m.any():
                print(f"{FASES[c]:>14}" + "".join(f"{100 * (pred[m] == k).mean():11.1f}%" for k in range(5))
                      + f"{int(m.sum()):10d}")
        if canp.any():
            pc, yc = pred_todo[canp], yp_todo[canp]
            print(f"  candidatos a ceniza en prueba: {canp.sum()}; acuerdo con ACTP {100 * (pc == yc).mean():.1f}%")
            for c in range(5):
                m = yc == c
                if m.any():
                    print(f"{FASES[c]:>14}" + "".join(f"{100 * (pc[m] == k).mean():11.1f}%" for k in range(5))
                          + f"{int(m.sum()):10d}")
            salida["acuerdo_prueba"][bloque + "_candidatos"] = round(float((pc == yc).mean()), 4)
        imp = sorted(zip(arbol.feature_importances_, nombres), reverse=True)
        print("  importancia: " + ", ".join(f"{n} {v:.2f}" for v, n in imp if v >= 0.01))
        if args.texto:
            print(export_text(arbol, feature_names=nombres, class_names=[FASES[int(c)] for c in arbol.classes_],
                              decimals=2))
    salida["acuerdo_prueba"]["total"] = round(aciertos / total, 4)
    print(f"\nAcuerdo total con ACTP en prueba: {100 * aciertos / total:.1f}%")
    if args.salida:
        Path(args.salida).write_text(json.dumps(salida, indent=1))
        print(f"Árboles en {args.salida}")


if __name__ == "__main__":
    main()
