"""Backtest et chiffres 1 et 4 sur la VRAIE télémétrie de la track 2 (otel_v2.otel_traces_1m, serveur public `demo`).
Lecture seule : rien n'est écrit, ni chez nous ni sur le serveur public. 16 services x {rps, error_rate, avg_ms}, pas de 5 min.
Vraie panne : payment ~40 % d'erreurs, du 2026-10-22 23:33 au 2026-10-23 03:31.
Limite : pas de p95 dans cette table (seulement la durée moyenne, avg_ms) ; pas de découpage version/hôte.
Usage : HF_HUB_OFFLINE=1 .venv/bin/python sql/chiffres_reels.py
"""
import numpy as np, clickhouse_connect
from timestral import TimestralForecaster

DAY, H, Z80, MIN_SCORE, REFRESH = 288, 12, 1.2816, 0.5, 6
ch = clickhouse_connect.get_client(host="sql-clickhouse.clickhouse.com", port=443, username="demo", password="", secure=True)
rows = ch.query("""
    SELECT toStartOfFiveMinutes(Timestamp) ts, ServiceName, sum(count) req, sumIf(count, StatusCode = 'Error') err,
           avgMerge(avg__Duration) / 1e6 avg_ms
    FROM otel_v2.otel_traces_1m GROUP BY ts, ServiceName ORDER BY ts""").result_rows
times = sorted({r[0] for r in rows}); tix = {t: i for i, t in enumerate(times)}
svcs = sorted({r[1] for r in rows})
keys = [(s, m) for s in svcs for m in ("rps", "error_rate", "avg_ms")]; kx = {k: i for i, k in enumerate(keys)}
X = np.full((len(keys), len(times)), np.nan); ERR = np.full((len(svcs), len(times)), np.nan)
for t, s, req, err, avg in rows:
    X[kx[(s, "rps")], tix[t]] = req / 300; X[kx[(s, "error_rate")], tix[t]] = err / max(req, 1); X[kx[(s, "avg_ms")], tix[t]] = avg
    ERR[svcs.index(s), tix[t]] = err
T = len(times); print(f"{len(svcs)} services, {len(keys)} séries, {T} points de 5 min : {times[0]} -> {times[-1]}")
model = TimestralForecaster.from_pretrained("mistralai/Timestral-209M")


def tfc(ctx, h):
    fc = model.forecast(np.nan_to_num(ctx).astype(np.float32), prediction_length=h)
    q = [np.asarray(fc.quantile(p).detach().cpu().numpy()).reshape(ctx.shape[0], h) for p in (.1, .5, .9)]
    o = np.stack(q, -1).astype(float); o[..., 0] = np.minimum(o[..., 0], o[..., 1]); o[..., 2] = np.maximum(o[..., 2], o[..., 1])
    return np.maximum(o, 0)


def fixed(ctx, h):
    mu, sd = np.nanmean(ctx, 1), np.nanstd(ctx, 1)
    return np.repeat(np.stack([mu - Z80 * sd, mu, mu + Z80 * sd], -1)[:, None, :], h, 1).clip(min=0)


def yday(ctx, h):  # exige 24 h de contexte
    if ctx.shape[1] < DAY + h: return None
    y = ctx[:, -DAY:-DAY + h]; sd = np.nanstd(ctx[:, DAY:] - ctx[:, :-DAY], 1, keepdims=True) * np.ones((1, h))
    return np.stack([y - Z80 * sd, y, y + Z80 * sd], -1).clip(min=0)


METHODS = {"Timestral-209M": tfc, "seuil fixe": fixed, "même heure la veille": yday}


def score(metric, v, q):
    w = np.maximum(q[:, 2] - q[:, 0], 1e-9 + 0.02 * np.abs(q[:, 1]))
    raw = np.maximum(v - q[:, 2], q[:, 0] - v) / w if metric == "rps" else (v - q[:, 2]) / w
    return np.where(raw > 0, raw, 0.0)


def first_alert(sc):
    for k in range(len(sc) - 1):
        if sc[k] > MIN_SCORE and sc[k + 1] > MIN_SCORE: return k
    return None


# ---- fenêtre de la panne ----
pi = svcs.index("payment"); pe = X[kx[("payment", "error_rate")]]
bad = np.where(pe > 0.05)[0]; f0, f1 = bad[0], bad[-1]
print(f"panne payment (taux > 5 %) : {times[f0]} -> {times[f1]} (+5 min), taux moyen {np.nanmean(pe[f0:f1 + 1]):.3f}")

# ---- Backtest : après la panne, fenêtre jamais vue, bandes rafraîchies toutes les heures, horizon 1 h ----
start = max(f1 + 2, DAY + H)  # premier point avec 24 h de contexte (la veille)
errs = {m: [] for m in METHODS}; cov = {m: [] for m in METHODS}
for o in range(start, T - H + 1, 12):
    ctx, truth = X[:, :o], X[:, o:o + H]
    for m, f in METHODS.items():
        q = f(ctx, H)
        if q is None: continue
        errs[m].append(np.abs(q[:, :, 1] - truth)); cov[m].append((truth >= q[:, :, 0]) & (truth <= q[:, :, 2]))
print(f"\nBACKTEST réel : fenêtre {times[start]} -> {times[-1]} ({len(range(start, T - H + 1, 12))} origines horaires)")
print(f"  {'mesure':12s}" + "".join(f"{m:>24s}" for m in METHODS))
for met in ("rps", "error_rate", "avg_ms"):
    idx = [i for i, k in enumerate(keys) if k[1] == met]
    print(f"  {met:12s}" + "".join(f"{np.nanmean(np.concatenate(errs[m])[idx]):24.4f}" for m in METHODS))
print("  couverture 80 % : " + "  ".join(f"{m}={np.nanmean(np.concatenate(cov[m], 1)):.3f}" for m in METHODS))

# ---- Chiffre 1 : délai de détection de la vraie panne (payment, error_rate) ----
def detect(f, name):
    series = X[kx[("payment", "error_rate")]]
    for o in range(((f0 - 1) // REFRESH) * REFRESH, f1 + 1, REFRESH):  # bande rafraîchie toutes les 30 min, horizon 12
        ctx = X[:, :o]; q = f(ctx, H)
        if q is None: return None, None
        i = kx[("payment", "error_rate")]; lo = max(o, f0 - 1)
        sc = score("error_rate", series[o:o + H], q[i, :, :]) if False else score("error_rate", series[o:o + H], q[i])
        k = first_alert(sc)
        if k is not None and o + k + 1 >= f0:
            d = o + k + 1; return d, (times[d] - times[f0]).total_seconds() / 60
    return None, None


print(f"\nCHIFFRE 1 : délai entre le début de la panne ({times[f0]}) et l'alerte")
det = {}
for m, f in METHODS.items():
    d, mins = detect(f, m); det[m] = d
    print(f"  {m:22s} " + ("non évaluable (moins de 24 h de contexte avant la panne)" if m.startswith("même") and d is None else "non détectée" if d is None else f"alerte à {times[d]}  (+{mins:.0f} min)"))

# fausses alertes avant la panne (données propres), 48 séries : bande à 30 min d'intervalle
fa = {m: 0 for m in ("Timestral-209M", "seuil fixe")}; n_o = 0
for o in range(60, f0 - 1 - H, 12):
    n_o += 1
    for m in fa:
        q = METHODS[m](X[:, :o], H)
        for i, (s, met) in enumerate(keys):
            if first_alert(score(met, X[i, o:o + H], q[i])) is not None: fa[m] += 1
print(f"  fausses alertes avant la panne ({n_o} origines horaires x {len(keys)} séries) : " + ", ".join(f"{m} {n}" for m, n in fa.items()))

# ---- Chiffre 4 : paiements en échec évités ----
d = det["Timestral-209M"]
if d is not None:
    e = ERR[pi]; base = np.nanmedian(e[:f0])
    f = tfc(e[None, :d], H)[0]
    nxt = float(e[d:d + H].sum()); reste = float(e[d:f1 + 1].sum()); normal = float(base * (f1 + 1 - d))
    print(f"\nCHIFFRE 4 : paiements en échec (erreurs du service payment) à partir de l'alerte ({times[d]})")
    print(f"  prévu sans action, 1 h : q10 {f[:, 0].sum():.0f} | q50 {f[:, 1].sum():.0f} | q90 {f[:, 2].sum():.0f}   réel : {nxt:.0f}")
    print(f"  réel jusqu'à la fin de la panne ({times[f1]}) : {reste:.0f} échecs ; niveau normal ~{normal:.0f} => sauvés si retour arrière à l'alerte : ~{reste - normal:.0f}")
    print(f"  réel dans la fourchette q10-q90 : {'oui' if f[:, 0].sum() <= nxt <= f[:, 2].sum() else 'non'}")
