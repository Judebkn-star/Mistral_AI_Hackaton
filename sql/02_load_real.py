"""Copie la vraie télémétrie de la track 2 dans NOTRE ClickHouse, au pas de 5 min (idempotent, n'écrase rien).
Source (lecture seule) : otel_v2.otel_traces_1m sur le serveur public `demo` : 16 services, 2 jours.
Le serveur public limite à 10 000 lignes par résultat et ~60 000 lignes par heure : on agrège à 5 min côté source
(~11 000 lignes en tout) et on lit par tranches de 6 h. Crée : sentinelle.otel_real_5m.
Pas de p95, version, endpoint ni hôte dans la source. Usage : .venv/bin/python sql/02_load_real.py
"""
import datetime as dt, clickhouse_connect
env = dict(l.rstrip("\n").split("=", 1) for l in open(".env") if "=" in l and not l.startswith("#"))
dst = clickhouse_connect.get_client(host=env["CLICKHOUSE_HOST"], port=443, username=env["CLICKHOUSE_USER"], password=env["CLICKHOUSE_PASSWORD"], secure=True)
src = clickhouse_connect.get_client(host="sql-clickhouse.clickhouse.com", port=443, username="demo", password="", secure=True)

dst.command("""CREATE TABLE IF NOT EXISTS sentinelle.otel_real_5m
(ts DateTime, service LowCardinality(String), requests UInt64, errors UInt64, avg_ms Float64, max_ms Float64)
ENGINE = MergeTree ORDER BY (service, ts)""")
if dst.query("SELECT count() FROM sentinelle.otel_real_5m").result_rows[0][0] == 0:
    lo, hi = src.query("SELECT min(Timestamp), max(Timestamp) FROM otel_v2.otel_traces_1m").result_rows[0]
    rows, t = [], lo
    while t <= hi:
        rows += src.query("""SELECT toStartOfFiveMinutes(Timestamp) AS ts, ServiceName, sum(count), sumIf(count, StatusCode = 'Error'),
                                    avgMerge(avg__Duration) / 1e6, max(max__Duration) / 1e6
                             FROM otel_v2.otel_traces_1m WHERE Timestamp >= %(a)s AND Timestamp < %(a)s + INTERVAL 6 HOUR
                             GROUP BY ts, ServiceName""", parameters={"a": t}).result_rows
        t += dt.timedelta(hours=6)
    dst.insert("sentinelle.otel_real_5m", rows, column_names=["ts", "service", "requests", "errors", "avg_ms", "max_ms"])
    print("copié :", len(rows), "lignes")
else:
    print("déjà chargé, rien copié")
print(dst.query("SELECT count(), min(ts), max(ts), uniqExact(service) FROM sentinelle.otel_real_5m").result_rows)
print(dst.query("SELECT service, sum(requests) r, sum(errors) e FROM sentinelle.otel_real_5m WHERE service IN ('payment','checkout') AND ts BETWEEN '2026-10-23 00:00:00' AND '2026-10-23 02:00:00' GROUP BY service").result_rows)
