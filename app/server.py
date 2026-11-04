"""Signals explorer: a local-only page for walking leadership through the model's picks.

    ~/.venvs/propensity/bin/python app/server.py        # then open http://127.0.0.1:8765

It reads the latest run from propensity_analytics (scores, per-signal pushes, features) and
names from re_data (read-only) into memory, and serves them to a page on this machine only.
Nothing is written to disk. The data is personal (DPDP Act 2023): do not run it on a shared
host, do not publish the page, and do not change the bind address.

Unticking a signal removes that signal's push from every alum's score and re-ranks everyone.
That is not a retrain: a model retrained without the signal would lean a little more on related
signals. To retrain, list the signal in OVERRIDES (notebook section 4) and re-run the notebook.
"""
from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from propensity.db import ANALYTICS_SCHEMA, analytics_engine, connect  # noqa: E402
from propensity.explain import describe  # noqa: E402
from propensity.features import BY_NAME  # noqa: E402

HOST, PORT = "127.0.0.1", 8765
PAGE = Path(__file__).with_name("index.html")
ASSETS = Path(__file__).with_name("assets")
TYPES = {".svg": "image/svg+xml", ".woff2": "font/woff2", ".png": "image/png"}


def _read(table: str) -> pd.DataFrame:
    with analytics_engine().connect() as conn:
        return pd.read_sql_table(table, conn, schema=ANALYTICS_SCHEMA)


def _names(ids: list[int]) -> pd.DataFrame:
    conn = connect("re")
    try:
        with conn.cursor() as cur:
            cur.execute("select id, name, address_city, address_country from constituent_list where id = any(%s)",
                        (list(map(int, ids)),))
            return pd.DataFrame(cur.fetchall(), columns=["id", "name", "city", "country"]).set_index("id")
    finally:
        conn.close()


def _clean(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return None if np.isnan(v) else float(v)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, pd.Timestamp):
        return v.isoformat()
    return v


class Store:
    def __init__(self):
        print("loading the latest run from propensity_analytics ...")
        sc = _read("scores").set_index("constituent_id")
        ct = _read("score_contributions").set_index("constituent_id").reindex(sc.index)
        self.feats = _read("features_current").set_index("constituent_id").reindex(sc.index)
        cat = _read("feature_catalog").set_index("name")
        metrics = _read("backtest_metrics")
        conn = _read("connections")
        self.signals = [c for c in ct.columns if c in BY_NAME]
        self.scores, self.contrib, self.conn = sc, ct, conn

        ids = sc.index.tolist() + conn["connector_id"].dropna().astype("int64").unique().tolist()
        print(f"reading names for {len(ids):,} constituents from re_data (read-only) ...")
        self.names = _names(ids)
        f = self.feats
        sig_meta = []
        mean_abs = ct[self.signals].abs().mean()
        for s in self.signals:
            m = BY_NAME[s]
            sig_meta.append({"key": s, "words": m.words, "group": m.group, "source": m.source,
                             "dated": m.dated, "mean_abs": round(float(mean_abs[s]), 4),
                             "dropped": bool(cat["dropped_by_leakage_check"].get(s, False)) if "dropped_by_leakage_check" in cat else False})
        mt = metrics.set_index(["test", "model"])
        self.payload = {
            "version": str(sc["model_version"].iloc[0]), "as_of": str(sc["as_of"].iloc[0])[:10],
            "computed_at": str(sc["computed_at"].iloc[0])[:16],
            "n": len(sc),
            "kinds": {"h": _clean(sc["model_h"].iloc[0]), "c": _clean(sc["model_c"].iloc[0])},
            "signals": sig_meta,
            # per test: share of that test's donors found in the top 10%, with its 95% range and counts
            "metrics": {f"{a} | {b}": {"cap": _clean(r.top10_capture), "lo": _clean(r.top10_ci_low),
                                       "hi": _clean(r.top10_ci_high), "n": _clean(r.n), "pos": _clean(r.positives)}
                        for (a, b), r in mt.iterrows()},
            "ids": sc.index.astype(int).tolist(),
            "base": np.round(ct["base"].to_numpy(), 4).tolist(),
            # pushes as integers in thousandths of a log-odds unit, one array per signal
            "pushes": {s: np.round(ct[s].fillna(0).to_numpy() * 1000).astype(int).tolist() for s in self.signals},
            "name": self.names["name"].reindex(sc.index).fillna("(name not found)").tolist(),
            "lookup": sc["lookup_id"].astype(str).tolist(),
            "batch": f["class_of"].astype("Int64").astype(str).tolist(),
            "degree": f["degree_group"].fillna("").tolist(),
            "dept": f["department"].fillna("").tolist(),
            "hostel": f["hostel"].fillna("").tolist(),
            "city": self.names["city"].reindex(sc.index).fillna("").tolist(),
            "country": f["country_group"].fillna("").tolist(),
            "tier": sc["capacity_tier"].fillna("U").tolist(),
            "cause": sc["affinity_l1"].fillna("").tolist(),
        }
        self.payload_json = json.dumps(self.payload, separators=(",", ":")).encode()
        print(f"ready: {len(sc):,} alumni, {len(self.signals)} signals, payload {len(self.payload_json) / 1e6:.1f} MB")

    def facts(self, ids: list[int]) -> dict:
        out = {}
        for cid in ids:
            if cid not in self.feats.index:
                continue
            row = self.feats.loc[cid]
            sc = self.scores.loc[cid]
            facts = {}
            for s in self.signals:
                try:
                    facts[s] = describe(s, _clean(row.get(s)))
                except Exception:  # an odd value should never break the page
                    facts[s] = f"{BY_NAME[s].words}: {row.get(s)}"
            cn = self.conn[self.conn["constituent_id"] == cid].sort_values("rank")
            connectors = [{"name": _clean(self.names["name"].get(int(r.connector_id))) or "(organisation)",
                           "lookup": _clean(r.connector_lookup_id), "ties": r.ties}
                          for r in cn.itertuples()]
            out[cid] = {
                "facts": facts,
                "capacity_rule": _clean(sc.get("capacity_rule")),
                "salary_usd": _clean(sc.get("salary_max_usd")),
                "salary_ppp_usd": _clean(sc.get("salary_ppp_usd")),
                "salary_country": _clean(sc.get("salary_country")),
                "affinity_share": _clean(sc.get("affinity_share")),
                "affinity_basis": _clean(sc.get("affinity_basis")),
                "p_major_1l": _clean(sc.get("p_major_1l")),
                "p_major_10l": _clean(sc.get("p_major_10l")),
                "connectors": connectors,
                "connectors_computed": bool(len(cn)) or bool(self.conn["constituent_id"].eq(cid).any()),
            }
        return out


STORE: Store | None = None


class Handler(BaseHTTPRequestHandler):
    def _send(self, body: bytes, ctype: str):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path in ("/", "/index.html"):
            self._send(PAGE.read_bytes(), "text/html; charset=utf-8")
        elif u.path.startswith("/assets/"):
            f = (ASSETS / u.path[len("/assets/"):]).resolve()
            if ASSETS.resolve() not in f.parents or not f.is_file() or f.suffix not in TYPES:
                self.send_error(404)
                return
            self._send(f.read_bytes(), TYPES[f.suffix])
        elif u.path == "/data":
            self._send(STORE.payload_json, "application/json")
        elif u.path == "/facts":
            ids = [int(x) for x in parse_qs(u.query).get("ids", [""])[0].split(",") if x.strip().isdigit()][:200]
            self._send(json.dumps(STORE.facts(ids), default=_clean).encode(), "application/json")
        else:
            self.send_error(404)

    def log_message(self, *args):  # keep the terminal quiet
        pass


if __name__ == "__main__":
    STORE = Store()
    print(f"open http://{HOST}:{PORT}   (this machine only; Ctrl+C to stop)")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
