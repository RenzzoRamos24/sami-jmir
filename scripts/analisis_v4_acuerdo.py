"""Reproduce datos-v4 §1c–§1f (Tabla de acuerdo PSI-01 vs PSI-02 y modelos frente a PSI-02 del manuscrito):
κ simple/ponderado, matrices 5×5 y 2×2, derivación, ideación, predominante y sens/esp/κ de reglas, PHQ-A≥10 y SVM.
Entrada (no incluida): data/v4/etiquetas_caso_ciegas_2026-12-01.json (copia de exportar_v4.py tomada antes de que PSI-02 editara
4 casos tras ver resultados del sistema; ver README) y reports/loocv_comparacion_modelos.csv (analisis_v3_loocv.py).
"""
from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import cohen_kappa_score as K

NIV = ["SIN_RIESGO", "BAJO", "MEDIO", "ALTO", "CRITICO"]
ORD = {n: i for i, n in enumerate(NIV)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--etiquetas", type=Path, default=Path("data/v4/etiquetas_caso_ciegas_2026-12-01.json"))
    ap.add_argument("--loocv", type=Path, default=Path("reports/loocv_comparacion_modelos.csv"))
    ap.add_argument("--b", type=int, default=10_000)
    a = ap.parse_args()
    d = json.load(open(a.etiquetas))
    e1 = {r["aplicacion_id"]: r for r in d["SAMI-PSI-01"]}
    e2 = {r["aplicacion_id"]: r for r in d["SAMI-PSI-02"]}
    ids = sorted(set(e1) & set(e2)); n = len(ids)
    lo = pd.read_csv(a.loocv).set_index("aplicacion_id")
    idx = np.random.default_rng(20261013).integers(0, n, (a.b, n))

    def boot(f, *arrs):
        arrs = [np.asarray(x) for x in arrs]; v = []
        for ix in idx:
            try: v.append(f(*[x[ix] for x in arrs]))
            except Exception: v.append(np.nan)
        lo_, hi = np.nanpercentile(np.array(v, float), [2.5, 97.5])
        return f"{f(*arrs):.3f} [{lo_:.3f}–{hi:.3f}]"

    r1 = np.array([ORD[e1[i]["riesgo"]] for i in ids]); r2 = np.array([ORD[e2[i]["riesgo"]] for i in ids])
    print("casos comunes:", n)
    print("acuerdo exacto", boot(lambda x, y: np.mean(x == y), r1, r2))
    print("acuerdo ±1", boot(lambda x, y: np.mean(abs(x - y) <= 1), r1, r2))
    for w in (None, "linear", "quadratic"):
        print(f"κ {w or 'simple'}", boot(lambda x, y, w=w: K(x, y, labels=range(5), weights=w), r1, r2))
    print(pd.crosstab(pd.Series(r1, name="PSI-01").map(dict(enumerate(NIV))), pd.Series(r2, name="PSI-02").map(dict(enumerate(NIV)))).to_string())
    b1, b2 = (r1 >= 2).astype(int), (r2 >= 2).astype(int)
    print("≥MEDIO: acuerdo", boot(lambda x, y: np.mean(x == y), b1, b2), "κ", boot(lambda x, y: K(x, y), b1, b2))
    print("2×2 (++, +-, -+, --):", int(((b1 == 1) & (b2 == 1)).sum()), int(((b1 == 1) & (b2 == 0)).sum()),
          int(((b1 == 0) & (b2 == 1)).sum()), int(((b1 == 0) & (b2 == 0)).sum()))
    d1 = np.array([int(bool(e1[i]["derivacion"])) for i in ids]); d2 = np.array([int(bool(e2[i]["derivacion"])) for i in ids])
    print("derivación κ", boot(lambda x, y: K(x, y), d1, d2))
    i1 = [e1[i]["ideacion"] for i in ids]; i2 = [e2[i]["ideacion"] for i in ids]
    print("ideación (NULL=No) κ", boot(lambda x, y: K(x, y), np.array([v is True for v in i1], int), np.array([v is True for v in i2], int)))
    m = [(x, y) for x, y in zip(i1, i2) if x is not None and y is not None]
    print(f"ideación sin NULL (n={len(m)}) κ {K([int(x) for x, _ in m], [int(y) for _, y in m]):.3f}")
    pp = [(e1[i]["predominante"], e2[i]["predominante"]) for i in ids if e1[i]["predominante"] and e2[i]["predominante"]]
    cats = sorted({x for p in pp for x in p}); ix = {c: k for k, c in enumerate(cats)}
    print(f"predominante (n={len(pp)}) κ", boot(lambda x, y: K(x, y, labels=range(len(cats))), [ix[x] for x, _ in pp], [ix[y] for _, y in pp]))
    s2 = [e2[i]["segundos"] for i in ids if e2[i]["segundos"] is not None]
    print("PSI-02: mediana de segundos", np.median(s2), "| confianza", dict(collections.Counter(e2[i]["confianza"] for i in ids)))
    L = lo.loc[ids]
    mods = {"Motor de reglas": L.pred_reglas, "PHQ-A ≥ 10": (L.phq_total >= 10).astype(int), "SVM 29 variables": L.pred_SVM_c, "SVM 3 variables": L.pred_SVM_a}
    se = lambda p, t: ((p == 1) & (t == 1)).sum() / (t == 1).sum()
    sp = lambda p, t: ((p == 0) & (t == 0)).sum() / (t == 0).sum()
    for k, p in mods.items():
        p = np.asarray(p).astype(int)
        print(f"{k} vs PSI-02: sens {boot(se, p, b2)} esp {boot(sp, p, b2)} κ {boot(lambda x, y: K(x, y), p, b2)}")
    err = [i for i in ids if int(lo.loc[i, "pred_SVM_c"]) != int(ORD[e1[i]["riesgo"]] >= 2)]
    for i in err:
        print(f"  error SVM vs PSI-01: CASO-{i:03d} SVM={int(lo.loc[i, 'pred_SVM_c'])} PSI-01={e1[i]['riesgo']} PSI-02={e2[i]['riesgo']}")
    print("sin consenso: ≥MEDIO", int((b1 != b2).sum()), "| 5 niveles", int((r1 != r2).sum()), "| derivación", int((d1 != d2).sum()))


if __name__ == "__main__":
    main()
