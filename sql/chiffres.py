"""Chiffres 1 et 4, calculés HORS tables live (lecture seule : rien n'est écrit dans ClickHouse).

Panne : payment_v23 (sql/pannes.sql), injectée sur l'historique à plusieurs heures T0 du dernier jour.
Chiffre 1 : délai de détection après T0, Timestral contre seuil fixe et même heure la veille
            (même règle pour tous : 2 points de suite hors bande avec score > 0,5 ; bande rafraîchie à T0).
            + fausses alertes sur le dernier jour sans panne, 27 séries.
Chiffre 4 : paiements /charge qui échoueront dans l'heure qui suit la détection si on ne fait rien (prévision Timestral
            q10/q50/q90, contexte jusqu'à la détection), comparés à ce qui s'est réellement produit.
Usage : HF_HUB_OFFLINE=1 .venv/bin/python sql/chiffres.py
"""
import re, numpy as np, clickhouse_connect
from timestral import TimestralForecaster

DAY, CTX, H, Z80, MIN_SCORE = 288, 864, 12, 1.2816, 0.5
env = dict(l.rstrip("\n").split("=", 1) for l in open(".env") if "=" in l and not l.startswith("#"))
ch = clickhouse_connect.get_client(host=env["CLICKHOUSE_HOST"], port=443, username=env["CLICKHOUSE_USER"],
                                   password=env["CLICKHOUSE_PASSWORD"], secure=True)
model = TimestralForecaster.from_pretrained("mistralai/Timestral-209M")


def tfc(ctx, h):
    fc = model.forecast(ctx.astype(np.float32), prediction_length=h)
    q = [np.asarray(fc.quantile(p).detach().cpu().numpy()).reshape(ctx.shape[0], h) for p in (.1, .5, .9)]
    o = np.stack(q, -1).astype(float); o[..., 0] = np.minimum(o[..., 0], o[..., 1]); o[..., 2] = np.maximum(o[..., 2], o[..., 1])
    return np.maximum(o, 0)


def fixed(ctx, h):
    mu, sd = np.nanmean(ctx, 1), np.nanstd(ctx, 1)
    return np.repeat(np.stack([mu - Z80 * sd, mu, mu + Z80 * sd], -1)[:, None, :], h, 1).clip(min=0)


def yday(ctx, h):
    y = ctx[:, -DAY:-DAY + h]; sd = np.nanstd(ctx[:, DAY:] - ctx[:, :-DAY], 1, keepdims=True) * np.ones((1, h))
    return np.stack([y - Z80 * sd, y, y + Z80 * sd], -1).clip(min=0)


METHODS = {"Timestral-209M": tfc, "seuil fixe": fixed, "même heure la veille": yday}


def score(metric, v, q10, q50, q90):  # mêmes règles que queries.score_of / is_out
    w = np.maximum(q90 - q10, 1e-9 + 0.02 * np.abs(q50))
    raw = np.maximum(v - q90, q10 - v) / w if metric == "rps" else (v - q90) / w
    return np.where(raw > 0, raw, 0.0)


def first_alert(sc):  # index du 1er point d'un couple de points consécutifs > MIN_SCORE ; None sinon
    for k in range(len(sc) - 1):
        if sc[k] > MIN_SCORE and sc[k + 1] > MIN_SCORE: return k
    return None


# --- données : historique propre + historique avec payment_v23 (partie SELECT de sql/pannes.sql) ---
T_START, T_END = "2026-12-04 12:00:00", "2026-12-05 12:00:00"
sel = [s for s in "\n".join(l for l in open("sql/pannes.sql") if not l.startswith("--")).split(";") if "'v2.3'" in s and "requests_5m_history" in s][0]
sel = re.sub(r"^\s*INSERT INTO sentinelle.requests_5m \([^)]*\)\s*", "", sel.strip())
AGG = "SELECT ts, sum(requests) req, sum(errors) err, sumIf(errors, endpoint = '/charge') ch FROM ({src}) WHERE service = 'payment' GROUP BY ts ORDER BY ts"
clean = ch.query(AGG.format(src="SELECT * FROM sentinelle.requests_5m_history")).result_rows
bad = {r[0]: r for r in ch.query(AGG.format(src=sel), parameters={"t0": T_START, "t1": "2026-12-06 00:00:00"}).result_rows}
ts = [r[0] for r in clean]; ix = {t: i for i, t in enumerate(ts)}
S = {  # séries payment propres : taux d'erreur et paiements /charge en échec par 5 min
    "error_rate": np.array([r[2] / max(r[1], 1) for r in clean]), "charge_fail": np.array([float(r[3]) for r in clean])}
B = {"error_rate": np.array([bad[t][2] / max(bad[t][1], 1) if t in bad else np.nan for t in ts]),
     "charge_fail": np.array([float(bad[t][3]) if t in bad else np.nan for t in ts])}
start = ix[__import__("datetime").datetime.fromisoformat(T_START)]

# --- Chiffre 1 : délai de détection, T0 toutes les 2 h sur le dernier jour ---
t0s = list(range(start + 12, len(ts) - 2 * H, 24))
delays = {m: [] for m in METHODS}
for t0 in t0s:
    series = np.where(np.arange(len(ts)) >= t0, B["error_rate"], S["error_rate"])  # avec panne à partir de T0
    ctx = series[t0 - CTX:t0][None, :]; truth = series[t0:t0 + H]
    for m, f in METHODS.items():
        q = f(ctx, H)[0]; k = first_alert(score("error_rate", truth, q[:, 0], q[:, 1], q[:, 2]))
        delays[m].append(None if k is None else (k + 1) * 5)  # minutes entre T0 et le 2e point hors bande
print(f"\nCHIFFRE 1 : délai de détection après T0 (min), panne payment_v23, {len(t0s)} heures de panne testées")
for m, d in delays.items():
    got = [x for x in d if x is not None]
    print(f"  {m:22s} détectée {len(got)}/{len(d)}   délai médian {np.median(got) if got else float('nan'):.0f} min   min {min(got) if got else '-'}  max {max(got) if got else '-'}")

# --- fausses alertes : dernier jour propre, 27 séries, bande rafraîchie toutes les heures ---
print("\nFausses alertes sur le dernier jour sans panne (incidents : 2 points de suite hors bande, score > 0,5) :")
rows = ch.query("""SELECT ts, service, 'rps' m, sum(requests)/300 v FROM sentinelle.requests_5m_history GROUP BY ts, service
 UNION ALL SELECT ts, service, 'error_rate', sum(errors)/greatest(sum(requests),1) FROM sentinelle.requests_5m_history GROUP BY ts, service
 UNION ALL SELECT ts, service, 'p95_ms', sum(p95_ms*requests)/greatest(sum(requests),1) FROM sentinelle.requests_5m_history GROUP BY ts, service""").result_rows
keys = sorted({(r[1], r[2]) for r in rows}); kx = {k: i for i, k in enumerate(keys)}
X = np.full((len(keys), len(ts)), np.nan)
for t, s, m, v in rows: X[kx[(s, m)], ix[t]] = v
fa = {m: 0 for m in METHODS}
for o in range(start, len(ts) - H + 1, H):
    ctx, truth = X[:, o - CTX:o], X[:, o:o + H]
    for m, f in METHODS.items():
        q = f(ctx, H)
        for i, (s, met) in enumerate(keys):
            if first_alert(score(met, truth[i], q[i, :, 0], q[i, :, 1], q[i, :, 2])) is not None: fa[m] += 1
for m, n in fa.items(): print(f"  {m:22s} {n} alertes sur {len(keys)} séries x {(len(ts) - H - start) // H + 1} heures")

# --- Chiffre 4 : paiements /charge sauvés si on revient en arrière dès la détection (Timestral) ---
print("\nCHIFFRE 4 : paiements /charge en échec dans l'heure qui suit la détection, si on ne fait rien")
res = []
for t0 in t0s:
    series = np.where(np.arange(len(ts)) >= t0, B["error_rate"], S["error_rate"])
    ctx = series[t0 - CTX:t0][None, :]; q = tfc(ctx, H)[0]
    k = first_alert(score("error_rate", series[t0:t0 + H], q[:, 0], q[:, 1], q[:, 2]))
    if k is None: continue
    d = t0 + k + 2  # index du premier point après la détection
    cf = np.where(np.arange(len(ts)) >= t0, B["charge_fail"], S["charge_fail"])
    f = tfc(cf[d - CTX:d][None, :], H)[0]; actual = float(cf[d:d + H].sum()); base = float(S["charge_fail"][d:d + H].sum())
    res.append((f[:, 0].sum(), f[:, 1].sum(), f[:, 2].sum(), actual, base))
r = np.array(res)
print(f"  {len(r)} pannes détectées")
print(f"  prévu sans action (somme des 12 pas) : q10 médiane {np.median(r[:,0]):.0f} | q50 médiane {np.median(r[:,1]):.0f} | q90 médiane {np.median(r[:,2]):.0f}")
print(f"  réel dans l'heure : médiane {np.median(r[:,3]):.0f} paiements en échec (hors panne : {np.median(r[:,4]):.0f})")
print(f"  sauvés si retour arrière à la détection : ~{np.median(r[:,3]-r[:,4]):.0f} (réel) ; la fourchette prévue contient le réel dans {np.mean((r[:,0] <= r[:,3]) & (r[:,3] <= r[:,2])) * 100:.0f} % des cas")
