"""Reproduce la selección de frases de datos-v4 §8–§11: muestra estratificada de 100 por puntaje de BETO (semilla 20261201,
pesos N_estrato/n) y tanda por léxico (semilla 20261203). Lee las respuestas de la base SOLO EN MEMORIA (DATABASE_URL);
escribe en data/v4/ solo identificadores, estrato y peso, nunca texto. --verificar compara con el plan guardado en la base.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import unicodedata
from pathlib import Path
from urllib.parse import urlparse

import psycopg2

COHORTE = ("2026-09-29", "2026-09-30")
CUOTAS = {"clinica_alta": 30, "clinica_media": 15, "benigna_confiada": 20, "baja_todas": 15, "aleatoria_simple": 20}
CLINICAS, NO_CLINICAS = ("depresion", "ansiedad"), ("adaptativo", "neutral")
DEP = [r"\btrist", r"\bllor", r"\bdeprim", r"\bvaci[oa]", r"\bnadie\b", r"\bsin ganas", r"\bno tengo ganas", r"\bmori", r"\bmuert", r"\bmuero\b",
       r"\bmatar", r"\bsuicid", r"\bdesaparec", r"\bno sirvo", r"\binutil", r"\bfracas", r"\bme odio", r"\bodio\b", r"\bme encierro",
       r"\bencerr", r"\baislad", r"\bsolo y\b|\bsola y\b|\bme siento sol", r"\bdolor", r"\bsufr", r"\bya no\b", r"\bno quiero (vivir|nada|seguir)",
       r"\bdesanim", r"\bdecaid", r"\bdesesper", r"\bno vale la pena", r"\bsin sentido", r"\bcansad[oa] de", r"\bhacerme dano|\bme corto|\blastim"]
ANS = [r"\bnervios", r"\bansi", r"\bmiedo", r"\bpreocup", r"\bangust", r"\bestres", r"\bpanico", r"\btembl", r"\btiembl", r"\bno puedo dormir",
       r"\binsomn", r"\btens[oa]\b|\btension", r"\basust", r"\bataque", r"\bme bloqueo|\bbloque", r"\bno puedo (respirar|pensar|concentr)",
       r"\bme desespero", r"\bsudo|\bsudor", r"\bme paralizo|\bparaliz", r"\bno dejo de pensar|\bno puedo dejar de pensar", r"\binsegur", r"\bpresion"]


def _norm(t): return unicodedata.normalize("NFKC", t or "").strip().lower()
def _sin_tildes(t): t = unicodedata.normalize("NFKD", (t or "").lower()); return "".join(c for c in t if not unicodedata.combining(c))


def corpus(cur):
    cur.execute("""select id, resultado_json from aplicacion_cuestionario where resultado_json is not null
                   and completada_at >= %s and completada_at < %s order by id""", COHORTE)
    out = []
    for aid, rj in cur.fetchall():
        for f in json.loads(rj).get("frases") or []:
            sc, resp = f.get("scores") or {}, (f.get("respuesta") or "").strip()
            if resp and "depresion" in sc:
                out.append(dict(aplicacion_id=aid, frase_numero=f.get("numero"), estimulo=(f.get("pregunta") or "").strip(),
                                respuesta=resp, scores={k: float(v) for k, v in sc.items()}, dominante=f.get("dominante")))
    return out


def estratificar(frases):
    e = {k: [] for k in CUOTAS}
    for f in frases:
        s = f["scores"]; mc = max(s.get(k, 0.0) for k in CLINICAS); mt = max(s.values()); dom = f["dominante"]
        if mc >= 0.40: e["clinica_alta"].append(f)
        elif mc >= 0.25: e["clinica_media"].append(f)
        elif dom in NO_CLINICAS and s.get(dom, 0.0) >= 0.55: e["benigna_confiada"].append(f)
        elif mt < 0.40: e["baja_todas"].append(f)
        else: e["aleatoria_simple"].append(f)
    return e


def muestra(frases, n=100, semilla=20261201):
    rng = random.Random(semilla); esc = n / sum(CUOTAS.values()); vistos, out = set(), []
    for nombre, cuota in CUOTAS.items():
        pool = list(estratificar(frases)[nombre]); rng.shuffle(pool)
        obj = max(1, round(cuota * esc)) if pool else 0; eleg = []
        for f in pool:
            if len(eleg) >= obj: break
            k = (_norm(f["estimulo"]), _norm(f["respuesta"]))
            if k in vistos: continue
            vistos.add(k); eleg.append(f)
        out += [dict(aplicacion_id=f["aplicacion_id"], frase_numero=f["frase_numero"], estrato=nombre,
                     peso=round(len(pool) / len(eleg), 4)) for f in eleg]
    return out


def tanda_lexica(frases, ya, semilla=20261203):
    cand = []
    for f in frases:
        k = (f["aplicacion_id"], f["frase_numero"])
        if k in ya: continue
        t = _sin_tildes(f["respuesta"])
        cand.append(dict(k=k, d=sum(bool(re.search(p, t)) for p in DEP), a=sum(bool(re.search(p, t)) for p in ANS),
                         sd=f["scores"].get("depresion", 0), sa=f["scores"].get("ansiedad", 0), dom=f["dominante"], largo=len(t.split())))
    dep = sorted([c for c in cand if c["d"] > 0], key=lambda c: (-c["d"], -c["sd"]))[:45]
    ans = sorted([c for c in cand if c["a"] > 0 and c["d"] == 0], key=lambda c: (-c["a"], -c["sa"]))[:85 - len(dep)]
    vist = {c["k"] for c in dep + ans}
    pool = sorted([c for c in cand if c["k"] not in vist and c["d"] == 0 and c["a"] == 0 and c["dom"] in NO_CLINICAS and c["largo"] >= 2], key=lambda c: c["k"])
    ctrl = random.Random(semilla).sample(pool, 15)
    return ([dict(k=c["k"], grupo="lexico_depresion") for c in dep] + [dict(k=c["k"], grupo="lexico_ansiedad") for c in ans]
            + [dict(k=c["k"], grupo="control_lexico") for c in ctrl])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--salida", type=Path, default=Path("data/v4"))
    ap.add_argument("--verificar", action="store_true")
    a = ap.parse_args()
    url = os.environ.get("DATABASE_URL") or exit("Falta DATABASE_URL en el entorno.")
    u = urlparse(url.replace("postgresql+psycopg2", "postgresql"))
    c = psycopg2.connect(host=u.hostname, port=u.port or 5432, dbname=u.path[1:], user=u.username, password=u.password, sslmode="require", connect_timeout=20)
    c.set_session(readonly=True); cur = c.cursor()
    fr = corpus(cur)
    m = muestra(fr)
    print("corpus:", len(fr), "| muestra:", len(m), "| por estrato:", {e: sum(x["estrato"] == e for x in m) for e in CUOTAS})
    a.salida.mkdir(parents=True, exist_ok=True)
    json.dump(m, open(a.salida / "muestra_100.json", "w"))
    if a.verificar:
        cur.execute("select aplicacion_id, frase_numero, estrato, peso from muestra_etiquetado where evaluador_id is null")
        db = {(r[0], r[1]): (r[2], float(r[3])) for r in cur.fetchall()}
        mine = {(x["aplicacion_id"], x["frase_numero"]): (x["estrato"], x["peso"]) for x in m}
        print("verificación muestra: iguales", sum(1 for k in mine if db.get(k) == mine[k]), "de", len(db))
        cur.execute("""select aplicacion_id, frase_numero from etiqueta_frase f join users u on u.id = f.evaluador_id
                       where u.codigo_acceso = 'SAMI-PSI-02' and f.created_at < '2026-12-02 05:30'""")
        ya = set(cur.fetchall())
        cur.execute("""select aplicacion_id, frase_numero, estrato from etiqueta_frase f join users u on u.id = f.evaluador_id
                       where u.codigo_acceso = 'SAMI-PSI-02' and estrato in ('lexico_depresion','lexico_ansiedad','control_lexico')""")
        dbl = {(r[0], r[1]): r[2] for r in cur.fetchall()}
        lx = {x["k"]: x["grupo"] for x in tanda_lexica(fr, ya)}
        print("verificación tanda léxica: iguales", sum(1 for k in lx if dbl.get(k) == lx[k]), "de", len(dbl))
    del fr


if __name__ == "__main__":
    main()
