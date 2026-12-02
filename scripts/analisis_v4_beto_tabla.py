"""Reproduce datos-v4 §3 (tabla de BETO del manuscrito): categoría dominante y detecciones en las 1005 frases,
ansiedad por estudiante frente a «predominante» de PSI-01 (2×2 y κ) y estudiantes con frases en crisis.
Entrada (no incluida): data/v4/beto_frases.json, data/v4/etiquetas_caso.json y reports/loocv_comparacion_modelos.csv.
"""
from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import cohen_kappa_score as K


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--beto", type=Path, default=Path("data/v4/beto_frases.json"))
    ap.add_argument("--etiquetas", type=Path, default=Path("data/v4/etiquetas_caso.json"))
    ap.add_argument("--loocv", type=Path, default=Path("reports/loocv_comparacion_modelos.csv"))
    a = ap.parse_args()
    beto = {int(k): v["frases"] for k, v in json.load(open(a.beto)).items()}
    e1 = {r["aplicacion_id"]: r for r in json.load(open(a.etiquetas))["SAMI-PSI-01"]}
    item9 = pd.read_csv(a.loocv).set_index("aplicacion_id")["item9"]
    todas = [f for fs in beto.values() for f in fs]
    print("frases:", len(todas))
    print("dominante:", dict(collections.Counter(f["dominante"] for f in todas)))
    print("detecciones:", dict(collections.Counter(c for f in todas for c in f["detectadas"])), "| frases en crisis:", sum(f["crisis"] for f in todas))
    ids = sorted(beto)
    ans = np.array([int(any("ansiedad" in f["detectadas"] for f in beto[i])) for i in ids])
    pa = np.array([int(e1[i]["predominante"] == "ansiedad") for i in ids])
    print("ansiedad por estudiante (BETO+/PSI-01+, +/-, -/+, -/-):", int(((ans == 1) & (pa == 1)).sum()), int(((ans == 1) & (pa == 0)).sum()),
          int(((ans == 0) & (pa == 1)).sum()), int(((ans == 0) & (pa == 0)).sum()), f"κ {K(ans, pa):.3f}")
    tot = 0
    for i in ids:
        nums = [f["numero"] for f in beto[i] if f["crisis"]]
        if not nums: continue
        tot += len(nums)
        via = "BETO + ítem 9" if int(item9.get(i, 0)) >= 1 else "solo BETO"
        print(f"  CASO-{i:03d} · frases en crisis {len(nums)} · estímulos {nums} · {via} · PSI-01 {e1[i]['riesgo']}")
    print("total frases en crisis:", tot)


if __name__ == "__main__":
    main()
