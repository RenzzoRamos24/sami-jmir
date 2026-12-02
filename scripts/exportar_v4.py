"""Exporta de la base de producción (SOLO LECTURA) los insumos de los análisis v4 (datos-v4 §1–§12):
etiquetas por caso de SAMI-PSI-01 y SAMI-PSI-02, salida de BETO por frase y etiquetas por frase de SAMI-PSI-02.
Requiere DATABASE_URL en el entorno. Escribe en data/v4/ (excluido de git). No exporta texto libre ni nombres.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from urllib.parse import urlparse

import psycopg2

COHORTE = ("2026-09-29", "2026-09-30")   # aplicación del 29/09/2026
EVALUADORES = ("SAMI-PSI-01", "SAMI-PSI-02")


def conectar():
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("Falta DATABASE_URL en el entorno.")
    u = urlparse(url.replace("postgresql+psycopg2", "postgresql"))
    c = psycopg2.connect(host=u.hostname, port=u.port or 5432, dbname=u.path[1:], user=u.username,
                         password=u.password, sslmode="require", connect_timeout=20)
    c.set_session(readonly=True)
    return c


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--salida", type=Path, default=Path("data/v4"))
    a = ap.parse_args()
    a.salida.mkdir(parents=True, exist_ok=True)
    cur = conectar().cursor()

    cur.execute("select codigo_acceso, id from users where codigo_acceso in %s", (EVALUADORES,))
    ev = dict(cur.fetchall())
    casos = {}
    for cod, uid in ev.items():
        cur.execute("""select e.aplicacion_id, e.riesgo_clinico, e.requiere_derivacion, e.ideacion_presente,
                              e.predominante, e.confianza, e.segundos, e.created_at, e.updated_at
                       from etiqueta_caso e join aplicacion_cuestionario a on a.id = e.aplicacion_id
                       where e.evaluador_id = %s and a.completada_at >= %s and a.completada_at < %s""", (uid, *COHORTE))
        casos[cod] = [dict(aplicacion_id=r[0], riesgo=r[1], derivacion=r[2], ideacion=r[3], predominante=r[4],
                           confianza=r[5], segundos=r[6], created_at=str(r[7]), updated_at=str(r[8])) for r in cur.fetchall()]

    cur.execute("""select id, resultado_json from aplicacion_cuestionario
                   where resultado_json is not null and completada_at >= %s and completada_at < %s""", COHORTE)
    beto = {}
    for aid, rj in cur.fetchall():
        r = json.loads(rj)
        beto[aid] = {"crisis_aplicacion": bool(r.get("crisis_activada")),
                     "frases": [dict(numero=f.get("numero"), dominante=f.get("dominante"), detectadas=f.get("detectadas", []),
                                     crisis=bool(f.get("crisis")), scores=f.get("scores", {})) for f in r.get("frases", [])]}

    cur.execute("""select aplicacion_id, frase_numero, categoria, ideacion_presente, confianza, es_muestra_metrica, estrato,
                          peso, segundos, modelo_crisis, modelo_dominante, modelo_scores_json, created_at
                   from etiqueta_frase where evaluador_id = %s""", (ev["SAMI-PSI-02"],))
    cols = [d[0] for d in cur.description]
    frases = [dict(zip(cols, r)) for r in cur.fetchall()]

    json.dump(casos, open(a.salida / "etiquetas_caso.json", "w"), default=str)
    json.dump(beto, open(a.salida / "beto_frases.json", "w"))
    json.dump(frases, open(a.salida / "etiquetas_frase_psi02.json", "w"), default=str)
    print({k: len(v) for k, v in casos.items()}, "| aplicaciones:", len(beto), "| frases etiquetadas:", len(frases))


if __name__ == "__main__":
    main()
