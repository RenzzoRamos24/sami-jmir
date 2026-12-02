"""Reproduce datos-v4 §12 (intervalos de confianza del manuscrito): IC 95 % por bootstrap (10 000 remuestreos de la
muestra representativa de 100 frases, semilla 20261013) de BETO zero-shot, del clasificador calibrado y de la diferencia de κ.
Entrada (no incluida): data/v4/etiquetas_frase_psi02.json (exportar_v4.py).
"""
import argparse, json
from pathlib import Path

import numpy as np
from sklearn.model_selection import RepeatedStratifiedKFold
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
ap = argparse.ArgumentParser()
ap.add_argument("--frases", type=Path, default=Path("data/v4/etiquetas_frase_psi02.json"))
r = json.load(open(ap.parse_args().frases))
CAT = ["depresion", "ansiedad", "adaptativo", "neutral"]
X = np.array([[json.loads(x["modelo_scores_json"]).get(c, 0) for c in CAT] for x in r])
y4 = np.array([x["categoria"] for x in r]); estr = [x["estrato"] for x in r]
MUESTRA = {"clinica_alta", "clinica_media", "benigna_confiada", "baja_todas", "aleatoria_simple"}
idx_m = np.where([e in MUESTRA for e in estr])[0]
w = np.array([float(r[i]["peso"]) for i in idx_m])
def kappa_w(y, p, ww):
    W = ww.sum(); po = (ww * (y == p)).sum() / W
    p1y = (ww * y).sum() / W; p1p = (ww * p).sum() / W
    pe = p1y * p1p + (1 - p1y) * (1 - p1p)
    return (po - pe) / (1 - pe) if pe < 1 else 0.0
def mets(y, p, ww):
    def rate(m, c): s = ww[m].sum(); return (ww[m] * c[m]).sum() / s if s > 0 else np.nan
    return np.array([rate(y == 1, p == 1), rate(y == 0, p == 0), rate(p == 1, y == 1), kappa_w(y, p, ww)])
NOM = ["Sensibilidad", "Especificidad", "Precisión", "κ"]
rng = np.random.default_rng(20261013); B = rng.integers(0, len(idx_m), (10000, len(idx_m)))
out = {}
for tarea in ("señal clínica", "ansiedad"):
    y = (np.isin(y4, ["depresion", "ansiedad"]) if tarea == "señal clínica" else y4 == "ansiedad").astype(int); ym = y[idx_m]
    dom = X.argmax(1); top = X.max(1)
    A = (((np.isin(dom, [0, 1])) if tarea == "señal clínica" else dom == 1) & (top >= 0.40)).astype(int)[idx_m]
    cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=20, random_state=20261013)
    P = np.zeros((20, len(idx_m)), int)
    for k_, (trm, tem) in enumerate(cv.split(idx_m, ym)):
        test = idx_m[tem]; msk = np.ones(len(r), bool); msk[test] = False
        m = make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=1000)).fit(X[msk], y[msk])
        P[k_ // 5, tem] = m.predict(X[test])
    est_A = mets(ym, A, w); est_C = np.mean([mets(ym, P[j], w) for j in range(20)], axis=0)
    bA, bC = [], []
    for ix in B:
        bA.append(mets(ym[ix], A[ix], w[ix])); bC.append(np.mean([mets(ym[ix], P[j][ix], w[ix]) for j in range(20)], axis=0))
    bA, bC = np.array(bA), np.array(bC); dk = bC[:, 3] - bA[:, 3]
    print(f"\n=== {tarea} (positivas en la muestra: {ym.sum()}/100) ===")
    for i, n in enumerate(NOM):
        la, ha = np.nanpercentile(bA[:, i], [2.5, 97.5]); lc, hc = np.nanpercentile(bC[:, i], [2.5, 97.5])
        print(f"  {n:13s} BETO zero-shot {est_A[i]:.2f} [{la:.2f}–{ha:.2f}]   |   calibrado {est_C[i]:.2f} [{lc:.2f}–{hc:.2f}]")
    ld, hd = np.nanpercentile(dk, [2.5, 97.5])
    print(f"  Diferencia de κ (calibrado − zero-shot): {est_C[3]-est_A[3]:+.2f} [{ld:+.2f} a {hd:+.2f}] · proporción de remuestreos con mejora: {np.mean(dk>0):.3f}")
