"""Backtest sur la fenêtre jamais vue : Timestral contre 2 baselines (seuil fixe, même heure la veille).

Usage : .venv/bin/python sql/backtest.py [--model mistralai/Timestral-209M] [--horizon 12] [--no-write]
Lit requests_5m_history, écrit sentinelle.backtest_results (et les prévisions Timestral dans sentinelle.forecasts).
Fenêtre de test = le dernier jour de l'historique ; contexte = les 3 jours d'avant. Jamais de fuite : chaque
prévision n'utilise que des points antérieurs à son heure.
"""
import argparse, datetime as dt, time
import numpy as np, clickhouse_connect

DAY, CTX, Z80 = 288, 864, 1.2816
env = dict(l.rstrip("\n").split("=", 1) for l in open(".env") if "=" in l and not l.startswith("#"))
ap = argparse.ArgumentParser()
ap.add_argument("--model", default="mistralai/Timestral-209M")
ap.add_argument("--horizon", type=int, default=12)   # 12 x 5 min = 1 h
ap.add_argument("--every", type=int, default=12)     # une origine de prévision toutes les heures
ap.add_argument("--no-write", action="store_true")
a = ap.parse_args()

ch = clickhouse_connect.get_client(host=env["CLICKHOUSE_HOST"], port=int(env.get("CLICKHOUSE_PORT", 443)),
                                   username=env["CLICKHOUSE_USER"], password=env["CLICKHOUSE_PASSWORD"], secure=True)
rows = ch.query("""
    SELECT ts, service, 'rps' m, sum(requests)/300 v FROM sentinelle.requests_5m_history GROUP BY ts, service
    UNION ALL SELECT ts, service, 'error_rate', sum(errors)/greatest(sum(requests),1) FROM sentinelle.requests_5m_history GROUP BY ts, service
    UNION ALL SELECT ts, service, 'p95_ms', sum(p95_ms*requests)/greatest(sum(requests),1) FROM sentinelle.requests_5m_history GROUP BY ts, service
""").result_rows
times = sorted({r[0] for r in rows}); tix = {t: i for i, t in enumerate(times)}
keys = sorted({(r[1], r[2]) for r in rows})
X = np.full((len(keys), len(times)), np.nan); kix = {k: i for i, k in enumerate(keys)}
for t, s, m, v in rows: X[kix[(s, m)], tix[t]] = v
T = len(times); start = T - DAY  # début de la fenêtre de test
assert start >= CTX, "historique trop court"
print(f"{len(keys)} séries, {T} points, test = {times[start]} -> {times[-1]}")


def timestral_fc(ctx, h):
    from timestral import TimestralForecaster
    global _m
    try: _m
    except NameError: _m = TimestralForecaster.from_pretrained(a.model)
    fc = _m.forecast(ctx.astype(np.float32), prediction_length=h)
    q = [np.asarray(fc.quantile(p).detach().cpu().numpy() if hasattr(fc.quantile(p), "detach") else fc.quantile(p)).reshape(ctx.shape[0], h) for p in (.1, .5, .9)]
    o = np.stack(q, -1).astype(float); o[..., 0] = np.minimum(o[..., 0], o[..., 1]); o[..., 2] = np.maximum(o[..., 2], o[..., 1])
    return np.maximum(o, 0)


def fixed_threshold(ctx, h):  # seuil fixe : moyenne du contexte +/- z*écart-type, constant
    mu, sd = np.nanmean(ctx, 1), np.nanstd(ctx, 1)
    o = np.stack([mu - Z80 * sd, mu, mu + Z80 * sd], -1)
    return np.repeat(o[:, None, :], h, 1).clip(min=0)


def same_hour_yesterday(ctx, h):  # q50 = valeur de la veille ; bande = écart jour sur jour du contexte
    y = ctx[:, -DAY:-DAY + h]
    res = ctx[:, DAY:] - ctx[:, :-DAY]
    sd = np.nanstd(res, 1, keepdims=True) * np.ones((1, h))
    return np.stack([y - Z80 * sd, y, y + Z80 * sd], -1).clip(min=0)


models = {a.model.rsplit("/", 1)[-1]: (timestral_fc, a.model.rsplit("-", 1)[-1]),
          "fixed_threshold": (fixed_threshold, "n/a"), "same_hour_yesterday": (same_hour_yesterday, "n/a")}
err = {m: [[] for _ in keys] for m in models}; cov = {m: [[] for _ in keys] for m in models}
fc_rows, made = [], dt.datetime.now(dt.timezone.utc).replace(tzinfo=None, microsecond=0)
for o in range(start, T - a.horizon + 1, a.every):
    ctx, truth = X[:, o - CTX:o], X[:, o:o + a.horizon]
    for name, (f, size) in models.items():
        t0 = time.time(); q = f(ctx, a.horizon)
        if o == start: print(f"{name}: {time.time() - t0:.1f}s pour {len(keys)} séries x {a.horizon} pas")
        err[name] = [e + list(np.abs(q[i, :, 1] - truth[i])) for i, e in enumerate(err[name])]
        cov[name] = [c + list((truth[i] >= q[i, :, 0]) & (truth[i] <= q[i, :, 2])) for i, c in enumerate(cov[name])]
        if name == list(models)[0]:
            for i, (s, m) in enumerate(keys):
                for k in range(a.horizon):
                    fc_rows.append([made, times[o + k], k + 1, s, m, *map(float, q[i, k]), name, size])

res = []
for name, (_, size) in models.items():
    for i, (s, m) in enumerate(keys):
        e = np.array(err[name][i]); c = np.array(cov[name][i])
        res.append([made, times[start], times[-1], name, s, m, float(np.nanmean(e)), float(c.mean()), int(e.size)])
    allm = np.mean([r[6] for r in res if r[3] == name]); allc = np.mean([r[7] for r in res if r[3] == name])
    print(f"{name:22s} MAE moyenne (non normalisée) {allm:10.3f}   couverture 80 % : {allc:.3f}")
if not a.no_write:
    ch.insert("sentinelle.backtest_results", res, column_names=["run_at", "window_start", "window_end", "model", "service", "metric", "mae", "coverage_80", "n"])
    ch.insert("sentinelle.forecasts", fc_rows, column_names=["made_at", "ts", "step", "service", "metric", "q10", "q50", "q90", "model", "model_size"])
    print(f"écrit : {len(res)} lignes backtest_results, {len(fc_rows)} lignes forecasts")
