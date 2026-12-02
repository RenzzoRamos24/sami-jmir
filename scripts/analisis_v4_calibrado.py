"""Reproduce datos-v4 §10 (A–C sobre las frases etiquetadas) y §11 (evaluación en la muestra representativa ponderada,
entrenando con 124 o 226 frases): BETO zero-shot, umbral recalibrado y clasificador logístico sobre los 4 puntajes de BETO.
Entrada (no incluida): data/v4/etiquetas_frase_psi02.json (exportar_v4.py).
"""
from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import cohen_kappa_score as K
from sklearn.model_selection import RepeatedStratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

CAT = ["depresion", "ansiedad", "adaptativo", "neutral"]
MUESTRA = {"clinica_alta", "clinica_media", "benigna_confiada", "baja_todas", "aleatoria_simple"}
CORTE_124 = "2026-12-02 05:30"   # inicio de la tanda léxica (UTC): antes = conjunto de 124 frases


def objetivo(y4, tarea):
    return (np.isin(y4, ["depresion", "ansiedad"]) if tarea == "señal" else y4 == "ansiedad").astype(int)


def regla(X, tarea):
    dom, top = X.argmax(1), X.max(1)
    return ((np.isin(dom, [0, 1]) if tarea == "señal" else dom == 1) & (top >= 0.40)).astype(int)


def modelo():
    return make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=1000))


def met(y, p, w=None):
    w = np.ones(len(y)) if w is None else w
    def rate(m, c): s = w[m].sum(); return (w[m] * c[m]).sum() / s if s else np.nan
    return dict(sens=rate(y == 1, p == 1), esp=rate(y == 0, p == 0), prec=rate(p == 1, y == 1),
                kappa=K(y, p, sample_weight=w) if len(set(p)) > 1 else 0.0)


def resumir(nombre, res):
    d = {m: np.nanmean([x[m] for x in res]) for m in ("sens", "esp", "prec", "kappa")}
    print(f"  {nombre:30s} sens {d['sens']:.2f} | esp {d['esp']:.2f} | prec {d['prec']:.2f} | κ {d['kappa']:.2f} (±{np.nanstd([x['kappa'] for x in res]):.2f})")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frases", type=Path, default=Path("data/v4/etiquetas_frase_psi02.json"))
    a = ap.parse_args()
    r = json.load(open(a.frases))
    X = np.array([[json.loads(x["modelo_scores_json"]).get(c, 0) for c in CAT] for x in r])
    y4 = np.array([x["categoria"] for x in r])
    es_124 = np.array([x["created_at"] < CORTE_124 for x in r])
    es_m = np.array([x["estrato"] in MUESTRA for x in r]); idx_m = np.where(es_m)[0]
    w_m = np.array([float(r[i]["peso"]) for i in idx_m])
    print("frases:", len(r), "| conjunto 124:", es_124.sum(), "| muestra:", es_m.sum())
    for tarea in ("señal", "ansiedad"):
        y = objetivo(y4, tarea)
        # §10: CV 5×20 sobre el conjunto de 124, sin ponderar
        i124 = np.where(es_124)[0]; X1, y1 = X[i124], y[i124]
        res = collections.defaultdict(list)
        for tr, te in RepeatedStratifiedKFold(n_splits=5, n_repeats=20, random_state=20261013).split(X1, y1):
            res["A. BETO tal cual"].append(met(y1[te], regla(X1[te], tarea)))
            s = X1[:, 0] + X1[:, 1] if tarea == "señal" else X1[:, 1]
            cands = np.unique(np.round(s[tr], 3))
            u = max(cands, key=lambda u: K(y1[tr], (s[tr] >= u).astype(int)) if len(set((s[tr] >= u).astype(int))) > 1 else -1)
            res["B. umbral recalibrado"].append(met(y1[te], (s[te] >= u).astype(int)))
            res["C. clasificador sobre BETO"].append(met(y1[te], modelo().fit(X1[tr], y1[tr]).predict(X1[te])))
        print(f"\n§10 · {tarea} · 124 frases, positivos {y1.sum()}")
        for k, v in res.items(): resumir(k, v)
        # §11: evaluación en la muestra ponderada; se entrena con 124 o con todas, excluyendo la partición de prueba
        ym = y[idx_m]; res = collections.defaultdict(list)
        cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=20, random_state=20261013)
        oof = {"C (124)": np.zeros((20, len(idx_m)), int), "C (226)": np.zeros((20, len(idx_m)), int)}
        for k_, (_, tem) in enumerate(cv.split(idx_m, ym)):
            test = idx_m[tem]; libre = np.ones(len(r), bool); libre[test] = False
            for nom, base in (("C (124)", es_124), ("C (226)", np.ones(len(r), bool))):
                tr = np.where(base & libre)[0]
                oof[nom][k_ // 5, tem] = modelo().fit(X[tr], y[tr]).predict(X[test])
        print(f"§11 · {tarea} · muestra ponderada, positivos {ym.sum()}/100")
        resumir("A. BETO tal cual", [met(ym, regla(X[idx_m], tarea), w_m)])
        for nom, P in oof.items(): resumir(f"clasificador {nom}", [met(ym, P[j], w_m) for j in range(20)])


if __name__ == "__main__":
    main()
