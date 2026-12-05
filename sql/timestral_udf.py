"""Timestral appelé depuis SQL : une UDF Python chDB (ClickHouse embarqué), pas ClickHouse Cloud.
ClickHouse Cloud ne peut pas exécuter notre modèle ; chDB, si, avec la même syntaxe SQL.
Usage : HF_HUB_OFFLINE=1 .venv/bin/python sql/timestral_udf.py
"""
import json, time, numpy as np
from chdb.udf import chdb_udf
from chdb import query


@chdb_udf()
def timestral_forecast(ctx_json, horizon):  # ctx_json : tableau JSON de valeurs ; renvoie [[q10,q50,q90], ...]
    import json, numpy as np
    from timestral import TimestralForecaster
    # la fonction tourne dans un processus enfant : le modèle se charge une fois et reste dans les globals
    if "_m" not in globals(): globals()["_m"] = TimestralForecaster.from_pretrained("mistralai/Timestral-209M")
    _m = globals()["_m"]
    h = int(horizon); ctx = np.array(json.loads(ctx_json), dtype=np.float32)[None, :]
    fc = _m.forecast(ctx, prediction_length=h)
    q = [np.asarray(fc.quantile(p).detach().cpu().numpy()).reshape(h) for p in (.1, .5, .9)]
    return json.dumps(np.maximum(np.stack(q, -1), 0).round(6).tolist())


if __name__ == "__main__":
    series = (10 + 3 * np.sin(np.arange(864) * 2 * np.pi / 288)).round(4).tolist()
    t0 = time.time()
    out = query(f"SELECT timestral_forecast('{json.dumps(series)}', 3) AS fc", "CSV")
    print(out, f"({time.time() - t0:.1f}s)")
