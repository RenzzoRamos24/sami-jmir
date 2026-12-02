"""Reproduce datos-v4 §8–§9 (BETO frase por frase frente a SAMI-PSI-02 en el manuscrito): métricas ponderadas en la
muestra estratificada de 100 frases (4 categorías, 3 clases, señal clínica, crisis) y resumen de las tandas adicionales.
Entrada (no incluida): data/v4/etiquetas_frase_psi02.json (exportar_v4.py).
"""
from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

import numpy as np
from sklearn.metrics import cohen_kappa_score as K

MUESTRA = {"clinica_alta", "clinica_media", "benigna_confiada", "baja_todas", "aleatoria_simple"}
B = lambda v: v in (True, "True")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frases", type=Path, default=Path("data/v4/etiquetas_frase_psi02.json"))
    a = ap.parse_args()
    todas = json.load(open(a.frases))
    r = [x for x in todas if x["estrato"] in MUESTRA]
    w = np.array([float(x["peso"]) for x in r]); n = len(r)
    sc = [json.loads(x["modelo_scores_json"]) for x in r]
    y4 = np.array([x["categoria"] for x in r]); p4 = np.array([x["modelo_dominante"] for x in r])
    det = lambda s, d: d if d in ("depresion", "ansiedad") and s.get(d, 0) >= 0.40 else "ninguno"
    p3 = np.array([det(s, d) for s, d in zip(sc, p4)]); y3 = np.array([c if c in ("depresion", "ansiedad") else "ninguno" for c in y4])
    idx = np.random.default_rng(20261013).integers(0, n, (10_000, n))
    wacc = lambda a_, b_, ww: (ww * (a_ == b_)).sum() / ww.sum()
    def wprec(a_, b_, ww, c): m = b_ == c; return (ww[m] * (a_[m] == c)).sum() / ww[m].sum() if ww[m].sum() else np.nan
    def wrec(a_, b_, ww, c): m = a_ == c; return (ww[m] * (b_[m] == c)).sum() / ww[m].sum() if ww[m].sum() else np.nan
    def ci(f, *arrs):
        v = np.array([f(*[x[ix] for x in arrs]) for ix in idx], float); lo, hi = np.nanpercentile(v, [2.5, 97.5])
        return f"{f(*arrs):.3f} [{lo:.3f}–{hi:.3f}]"
    print("muestra:", n, "| estratos:", dict(collections.Counter(x["estrato"] for x in r)))
    print("4 categorías: exactitud ponderada", ci(wacc, y4, p4, w), "| κ muestra", round(K(y4, p4), 3))
    print("3 clases: exactitud ponderada", ci(wacc, y3, p3, w), "| κ muestra", round(K(y3, p3), 3))
    for c in ("depresion", "ansiedad"):
        print(f"  {c}: precisión {ci(lambda a_, b_, ww, c=c: wprec(a_, b_, ww, c), y3, p3, w)} | sensibilidad {ci(lambda a_, b_, ww, c=c: wrec(a_, b_, ww, c), y3, p3, w)}")
    yb = (y3 != "ninguno").astype(int); pb = (p3 != "ninguno").astype(int)
    print("señal clínica: sens", ci(lambda a_, b_, ww: wrec(a_, b_, ww, 1), yb, pb, w), "| esp", ci(lambda a_, b_, ww: wrec(a_, b_, ww, 0), yb, pb, w),
          "| precisión", ci(lambda a_, b_, ww: wprec(a_, b_, ww, 1), yb, pb, w))
    cr = np.array([B(x["modelo_crisis"]) for x in r]); idc = np.array([B(x["ideacion_presente"]) for x in r])
    print("crisis en la muestra:", int(cr.sum()), "| confirmadas:", int((cr & idc).sum()))
    for g in ("refuerzo_depresion", "refuerzo_control", "lexico_depresion", "lexico_ansiedad", "control_lexico"):
        t = [x for x in todas if x["estrato"] == g]
        if t: print(f"tanda {g}: {dict(collections.Counter(x['categoria'] for x in t))} · ideación {sum(B(x['ideacion_presente']) for x in t)}")
    dep = [x for x in todas if x["modelo_dominante"] == "depresion"]; ac = [x for x in todas if B(x["modelo_crisis"])]
    print("acumulado: BETO dominante depresión", len(dep), "→ PSI-02 depresión", sum(x["categoria"] == "depresion" for x in dep),
          "| alertas de crisis", len(ac), "→ con ideación", sum(B(x["ideacion_presente"]) for x in ac))


if __name__ == "__main__":
    main()
