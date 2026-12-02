"""Reproduce datos-v4 §10, opción D: fine-tuning de BETO (checkpoint Recognai) con las 124 frases etiquetadas por SAMI-PSI-02,
CV estratificada 5×2. Lee las respuestas de la base SOLO EN MEMORIA (DATABASE_URL, solo lectura), nunca las guarda.
Entrada (no incluida): data/v4/etiquetas_frase_psi02.json (exportar_v4.py)."""
import os, json, numpy as np, psycopg2, torch, random
from urllib.parse import urlparse
from sklearn.model_selection import RepeatedStratifiedKFold
from sklearn.metrics import cohen_kappa_score as K
from transformers import AutoTokenizer, AutoModelForSequenceClassification
torch.set_num_threads(6); torch.manual_seed(20261013); random.seed(20261013); np.random.seed(20261013)
r = [x for x in json.load(open(os.environ.get("FRASES", "data/v4/etiquetas_frase_psi02.json"))) if x["created_at"] < "2026-12-02 05:30"]
u = urlparse(os.environ['DATABASE_URL'].replace('postgresql+psycopg2', 'postgresql'))
c = psycopg2.connect(host=u.hostname, port=u.port or 5432, dbname=u.path[1:], user=u.username, password=u.password, sslmode='require', connect_timeout=20)
c.set_session(readonly=True); cur = c.cursor()
txt = {}
for x in r:
    cur.execute("select valor_texto from respuesta_aplicacion where aplicacion_id=%s and origen=%s", (x["aplicacion_id"], f"FRASE:{x['frase_numero']}"))
    txt[(x["aplicacion_id"], x["frase_numero"])] = (cur.fetchone() or [""])[0] or ""
c.close()
T = [txt[(x["aplicacion_id"], x["frase_numero"])] for x in r]; del txt
y4 = np.array([x["categoria"] for x in r])
MOD = "Recognai/bert-base-spanish-wwm-cased-xnli"
tok = AutoTokenizer.from_pretrained(MOD)
def entrenar_predecir(tr, te, y):
    torch.manual_seed(20261013)
    m = AutoModelForSequenceClassification.from_pretrained(MOD, num_labels=2, ignore_mismatched_sizes=True)
    opt = torch.optim.AdamW(m.parameters(), lr=3e-5)
    pos = y[tr].mean(); w = torch.tensor([1.0, (1 - pos) / max(pos, 1e-6)], dtype=torch.float)
    lossf = torch.nn.CrossEntropyLoss(weight=w)
    m.train()
    for ep in range(4):
        idx = np.random.permutation(tr)
        for i in range(0, len(idx), 8):
            b = idx[i:i + 8]; enc = tok([T[j] for j in b], padding=True, truncation=True, max_length=48, return_tensors="pt")
            out = m(**enc); loss = lossf(out.logits, torch.tensor(y[b])); loss.backward(); opt.step(); opt.zero_grad()
    m.eval()
    with torch.no_grad():
        enc = tok([T[j] for j in te], padding=True, truncation=True, max_length=48, return_tensors="pt")
        return m(**enc).logits.argmax(1).numpy()
def met(y, p):
    tp=((p==1)&(y==1)).sum(); fp=((p==1)&(y==0)).sum(); fn=((p==0)&(y==1)).sum(); tn=((p==0)&(y==0)).sum()
    return dict(sens=tp/(tp+fn) if tp+fn else np.nan, esp=tn/(tn+fp) if tn+fp else np.nan, prec=tp/(tp+fp) if tp+fp else np.nan, kappa=K(y,p) if len(set(p))>1 else 0.0)
cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=2, random_state=20261013)
for nombre, y in (("señal clínica (dep o ans)", np.isin(y4, ["depresion", "ansiedad"]).astype(int)), ("ansiedad", (y4 == "ansiedad").astype(int))):
    res = [met(y[te], entrenar_predecir(tr, te, y)) for tr, te in cv.split(np.zeros(len(y)), y)]
    d = {k: np.nanmean([x[k] for x in res]) for k in ("sens", "esp", "prec", "kappa")}
    print(f"D. BETO reentrenado · {nombre}: sens {d['sens']:.2f} | esp {d['esp']:.2f} | prec {d['prec']:.2f} | kappa {d['kappa']:.2f} (±{np.std([x['kappa'] for x in res]):.2f})", flush=True)
del T
