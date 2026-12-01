"""Signals explorer: a local-only page that explains the model to leadership and lists its picks.

    ~/.venvs/propensity/bin/python app/server.py        # then open http://127.0.0.1:8765

It reads the latest run from propensity_analytics (scores, per-signal pushes for every training
window, backtests, hostel stability, sources) and names from re_data (read-only) into memory,
and serves them to a page on this machine only. Nothing is written to disk on the server; the
Excel export is built in memory and handed to the browser as a download. The data is personal
(DPDP Act 2023): do not publish the page. By default it listens on this machine only. To serve it
to colleagues (the Docker image does this), set EXPLORER_HOST=0.0.0.0. There is no login: anyone who
can reach the port can see names and export them, so keep it on the intranet only.

Switching a signal off removes that signal's push from every alum's score and re-ranks everyone.
That is not a retrain. Switching the training window swaps in a model that *was* trained on
that window (all windows are pre-built by the v2 notebook).
"""
from __future__ import annotations

import gzip
import os
import io
import json
import re
import sys
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from propensity import stability  # noqa: E402
from propensity.stack import window_years  # noqa: E402
from propensity import config as C  # noqa: E402
from propensity.db import ANALYTICS_SCHEMA, analytics_engine, connect  # noqa: E402
from propensity.explain import PITCHABLE, describe, talking_points  # noqa: E402
from propensity.features import BY_NAME  # noqa: E402

HOST, PORT = os.environ.get("EXPLORER_HOST", "127.0.0.1"), int(os.environ.get("EXPLORER_PORT", "8765"))
PAGE = Path(__file__).with_name("index.html")
ASSETS = Path(__file__).with_name("assets")
TYPES = {".svg": "image/svg+xml", ".woff2": "font/woff2", ".png": "image/png"}
WINDOW_LABEL = {"1y": "Last 1 year", "2y": "Last 2 years", "3y": "Last 3 years", "5y": "Last 5 years",
                "all": "All years", "v1 method": "v1 method"}
EXPORT_MAX = 70_000
N_TOP = 5          # signals per person in the export
N_HOOKS = 3        # talking points per person in the export
N_WHY = 3          # facts in "why the model picked them"
N_INTRO = 3        # introducers per person in the export


def _read(table: str) -> pd.DataFrame | None:
    with analytics_engine().connect() as conn:
        try:
            df = pd.read_sql_table(table, conn, schema=ANALYTICS_SCHEMA)
            df.columns = [str(c) for c in df.columns]      # plain str: scikit-learn rejects quoted_name
            return df
        except ValueError:          # table not written yet (older run)
            return None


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
    if v is pd.NA:
        return None
    return v


def _r(v, d=4):
    v = _clean(v)
    return round(v, d) if isinstance(v, float) else v


# ---- "what the model rewards": average push by value of each signal ------------------------

def _bucket(name: str, x: pd.Series) -> tuple[pd.Series, list[str]]:
    """Group a signal's values into readable buckets. Returns (label per alum, label order)."""
    f = BY_NAME[name]
    if f.kind == "bool":
        lab = x.map(lambda v: "Not known" if pd.isna(v) else ("Yes" if bool(v) else "No"))
        return lab, ["Yes", "No", "Not known"]
    if f.kind == "cat":
        s = x.astype("string").fillna("Not known")
        top = s.value_counts().index[:24]   # enough for every hostel, so all exhibits list the same ones
        s = s.where(s.isin(top), "Other values")
        return s, None
    v = x.astype(float)
    if name == "yrs_since_grad":
        edges = [0, 5, 10, 15, 20, 25, 30, 35, 40, 50, 100]
        labs = ["1–4", "5–9", "10–14", "15–19", "20–24", "25–29", "30–34", "35–39", "40–49", "50+"]
        b = pd.cut(v, edges, right=False, labels=labs).astype("string").fillna("Not known")
        return b, labs + ["Not known"]
    if v.dropna().nunique() <= 8:
        vals = sorted(v.dropna().unique())
        lab = v.map(lambda t: "Not known" if pd.isna(t) else _fmt_val(name, t))
        return lab, [_fmt_val(name, t) for t in vals] + ["Not known"]
    q = pd.qcut(v, 6, duplicates="drop")
    cats = q.cat.categories
    names = {c: f"{_fmt_val(name, max(c.left, v.min()))} – {_fmt_val(name, c.right)}" for c in cats}
    lab = q.astype(object).map(names).astype("string").fillna("Not known")
    return lab, list(dict.fromkeys(names.values())) + ["Not known"]


def _fmt_val(name: str, t: float) -> str:
    if "rate" in name and "click" not in name:
        return f"{max(t, 0):.0%}" if t >= 0.1 else f"{max(t, 0):.1%}"
    if name == "nc_click_rate":
        return f"{max(t, 0):.0%}"
    if name in ("la_log_salary", "pc_log_comp"):
        return f"US${10 ** t / 1000:,.0f}k"
    if name == "profile_completion":
        return f"{t:.0f}%"
    return f"{t:,.0f}" if abs(t) >= 1 or t == 0 else f"{t:.1f}"


# A group's giving rate is its own signal, so the group signal alone shows only what is left
# after that rate. The signals tab adds them so "Hostel" means the hostel's whole effect.
FAMILIES = {"hostel": ["hostel_give_rate_5y", "batch_hostel_give_rate_5y", "hostel_give_rate", "batch_hostel_give_rate"],
            "department": ["dept_give_rate_5y", "dept_give_rate"]}


def value_effects(contrib: pd.DataFrame, feats: pd.DataFrame, signals: list[str], families: dict | None = None) -> dict:
    out = {}
    for s in signals:
        if s not in feats:
            continue
        lab, order = _bucket(s, feats[s])
        rel = [r for r in (families or {}).get(s, []) if r in contrib]
        d = pd.DataFrame({"b": lab.to_numpy(), "own": contrib[s].to_numpy(),
                          "p": contrib[[s, *rel]].sum(axis=1).to_numpy()})
        g = d.groupby("b").agg(mean=("p", "mean"), own=("own", "mean"), size=("p", "size"))
        g = g[g["size"] >= 30]
        if order is None:
            g = g.sort_values("mean", ascending=False)
        else:
            g = g.reindex([o for o in order if o in g.index])
        out[s] = [{"label": str(k), "push": round(float(r["mean"]), 4), "n": int(r["size"]),
                   **({"own": round(float(r["own"]), 4), "with": rel} if rel else {})} for k, r in g.iterrows()]
    return out


class Store:
    def __init__(self):
        print("loading the latest run from propensity_analytics ...")
        sc = _read("scores").set_index("constituent_id")
        self.feats = _read("features_current").set_index("constituent_id").reindex(sc.index)
        cat = _read("feature_catalog").set_index("name")
        metrics = _read("backtest_metrics")
        self.conn = _read("connections")
        bbw = _read("backtest_by_window")
        stab = _read("signal_stability")
        gck = _read("group_check")
        bake = _read("model_bakeoff")
        cov = _read("source_coverage")
        leak = _read("leakage_report")
        sbw = _read("scores_by_window")
        cbw = _read("score_contributions_by_window")
        default_ct = _read("score_contributions").set_index("constituent_id").reindex(sc.index)

        self.scores = sc
        self.default_window = str(sc["train_window"].iloc[0]) if "train_window" in sc else "default"
        self.signals = [c for c in default_ct.columns if c in BY_NAME]
        # contributions per window, aligned to the scores index
        self.contrib: dict[str, pd.DataFrame] = {}
        if cbw is not None:
            for w, d in cbw.groupby("train_window"):
                self.contrib[str(w)] = d.set_index("constituent_id").reindex(sc.index)[self.signals + ["base"]]
        self.contrib.setdefault(self.default_window, default_ct[self.signals + ["base"]])
        self.windows = [w for w in ["1y", "2y", "3y", "5y", "all"] if w in self.contrib] or [self.default_window]

        ids = sc.index.tolist() + self.conn["connector_id"].dropna().astype("int64").unique().tolist()
        print(f"reading names for {len(ids):,} constituents from re_data (read-only) ...")
        self.names = _names(ids)
        f = self.feats

        # campaign-driven groups (hostels today), so the page and export can flag them
        self.flagged: dict[str, list[str]] = {}
        if stab is not None and "campaign_driven" in stab:
            for s, d in stab.groupby("signal"):
                self.flagged[s] = sorted(d.loc[d["campaign_driven"].fillna(False).astype(bool), "group"].unique().tolist())

        coverage = {s: self.coverage(s) for s in self.signals}
        dropped = cat["dropped_by_leakage_check"].fillna(False).astype(bool) if "dropped_by_leakage_check" in cat else pd.Series(dtype=bool)
        sig_meta = []
        for s in self.signals:
            m = BY_NAME[s]
            sig_meta.append({"key": s, "words": m.words, "group": m.group, "source": m.source, "dated": m.dated,
                             "kind": m.kind, "coverage": _r(coverage[s], 3), "pitch": s in PITCHABLE,
                             "campaign": bool(s.startswith("hostel") and self.flagged.get("hostel")),
                             "dropped": bool(dropped.get(s, False))})

        self.payload = {
            "version": str(sc["model_version"].iloc[0]), "as_of": str(sc["as_of"].iloc[0])[:10],
            "computed_at": str(sc["computed_at"].iloc[0])[:16],
            "n": len(sc), "window": self.default_window, "windows": self.windows,
            "horizon": int(sc["horizon_months"].iloc[0]) if "horizon_months" in sc else 12,
            "kinds": {"h": _clean(sc["model_h"].iloc[0]), "c": _clean(sc["model_c"].iloc[0])},
            "signals": sig_meta,
            "story": self._story(sc, metrics, bbw, stab, gck, bake, cov, leak, sbw, cat),
            "ids": sc.index.astype(int).tolist(),
            "name": self.names["name"].reindex(sc.index).fillna("(name not found)").tolist(),
            "lookup": sc["lookup_id"].astype(str).tolist(),
            "batch": f["class_of"].astype("Int64").astype(str).replace("<NA>", "").tolist(),
            "degree": f["degree_group"].fillna("").tolist(),
            "dept": f["department"].fillna("").tolist(),
            "hostel": f["hostel"].fillna("").tolist(),
            "city": self.names["city"].reindex(sc.index).fillna("").tolist(),
            "country": f["country_group"].fillna("").tolist(),
            "tier": sc["capacity_tier"].fillna("U").tolist(),
            "cause": sc["affinity_l1"].fillna("").tolist(),
        }
        self.payload_gz = gzip.compress(json.dumps(self.payload, separators=(",", ":"), default=_clean).encode())
        self._win_cache: dict[str, bytes] = {}
        self.window_payload(self.default_window)
        # "Inside the model": the fitted models the v2 notebook saved (absent in older runs)
        from model_view import ModelView
        self.view = ModelView(self, _read("model_objects"), _fmt_val, value_effects)
        if self.view.ok:
            self.view.get(self.default_window)
        print(f"ready: {len(sc):,} alumni, {len(self.signals)} signals, windows {', '.join(self.windows)}; "
              f"payload {len(self.payload_gz) / 1e6:.1f} MB gzipped")

    def coverage(self, s: str) -> float | None:
        """Share of alumni for whom the signal holds a real fact (research and job fields hold
        placeholders such as 'Not in research', so use their source's own presence flag)."""
        f = self.feats
        src = BY_NAME[s].source
        flag = {"Prominent Companies 2026": "pc_in_research", "Live Alumni": "la_has_profile", "Netcore": "nc_on_list"}.get(src)
        if flag and flag in f and s != flag:
            return float(f[flag].fillna(False).astype(bool).mean())
        return float(f[s].notna().mean()) if s in f else None

    # ---- everything the explanation tabs need ---------------------------------------------
    def _story(self, sc, metrics, bbw, stab, gck, bake, cov, leak, sbw, cat) -> dict:
        st: dict = {}
        p = sc["p_give"].to_numpy()
        top10 = np.sort(p)[::-1][: int(np.ceil(len(p) * 0.1))]
        st["expected_next"] = float(p.sum())
        st["expected_top10"] = float(top10.sum())
        st["avg_chance"] = float(p.mean())

        # held-out year: one row per training window, plus v1's method
        if bbw is not None:
            bb = bbw.set_index("train_window")
            if sbw is not None:
                top = {w: set(d.nsmallest(500, "rank")["constituent_id"]) for w, d in sbw.groupby("train_window")}
                base = top.get(self.default_window, set())
            else:
                top, base = {}, set()
            rows = []
            for w, r in bb.iterrows():
                rows.append({"key": w, "label": WINDOW_LABEL.get(w, w), "cohorts": _clean(r.get("cohorts")),
                             "train_first_gifts": _clean(r.get("train_first_gifts")), "pos": _clean(r.get("positives")),
                             "cap": _r(r.get("top10_capture")), "lo": _r(r.get("top10_ci_low")), "hi": _r(r.get("top10_ci_high")),
                             "cap_prev": _r(r.get("top10_in_2024_test")), "avg": _r(r.get("top10_two_year_average")),
                             "reunion": _r(r.get("top10_reunion_batch_legacy")), "other": _r(r.get("top10_other_cause")),
                             "overlap": (len(top[w] & base) / 500) if w in top and base else None})
            st["windows"] = rows
        # other checks, matched by meaning rather than exact test names
        if metrics is not None:
            def pick(prefix):
                d = metrics[metrics["test"].str.startswith(prefix)]
                return [{"test": t, "model": m, "cap": _r(r.top10_capture), "lo": _r(r.top10_ci_low), "hi": _r(r.top10_ci_high),
                         "n": _clean(r.n), "pos": _clean(r.positives)} for t, m, r in zip(d["test"], d["model"], d.itertuples())]
            st["held_out_test"] = next(iter(metrics.loc[metrics["test"].str.startswith("v2 held-out"), "test"]), None)
            st["model_c"] = pick("Model C check")
            st["major"] = pick("major gift")
            st["ablation"] = pick("v2 research ablation")
        if bake is not None:
            st["bakeoff"] = [{"peer": r.peer_rates, "model": r.model, "year": str(r.test_year), "cap": _r(r.top10_capture),
                              "chosen": bool(r.chosen)} for r in bake.itertuples()]
        if stab is not None:
            out = []
            for s, lt in stab.groupby("signal"):
                conc = stability.concentrated(lt)
                groups = conc.index.tolist()
                cohorts = sorted(lt["cohort"].unique().tolist())
                piv = lt.pivot_table(index="group", columns="cohort", values="lift").reindex(index=groups, columns=cohorts)
                fg = lt.pivot_table(index="group", columns="cohort", values="firsts").reindex(index=groups, columns=cohorts)
                ex = lt.pivot_table(index="group", columns="cohort", values="expected").reindex(index=groups, columns=cohorts)
                last = int(max(cohorts))
                out.append({"signal": s, "cohorts": [int(c) for c in cohorts],
                            # the cohort years each training window learns from (the ranking models end at the latest cohort)
                            "window_years": {w: window_years(w, last) for w in C.TRAIN_WINDOWS},
                            "groups": [{"group": g, "lift": [_r(v, 2) for v in piv.loc[g]], "firsts": [_clean(v) for v in fg.loc[g]],
                                        "expected": [_r(v, 2) for v in ex.loc[g]],
                                        "overall": _r(conc.loc[g, "overall_lift"], 2), "excess": _r(conc.loc[g, "excess_first_gifts"], 1),
                                        "top_years": conc.loc[g, "top_years"], "share_top": _r(conc.loc[g, "share_of_excess_in_top_years"], 2),
                                        "lift_top": _r(conc.loc[g, "lift_in_top_years"], 2), "lift_other": _r(conc.loc[g, "lift_other_years"], 2),
                                        "lift_recent": _r(conc.loc[g, "lift_last_3_years"], 2),
                                        "campaign": bool(conc.loc[g, "campaign_driven"])} for g in groups]})
            st["stability"] = out
        if gck is not None:
            # held-out first gifts per hostel vs the model and vs past raw rates, both test years together;
            # each prediction is scaled to the actual total so only the split between hostels is compared
            gc = {}
            for w, d in gck.groupby("train_window"):
                t = d.groupby("group")[["alumni", "actual", "model", "raw"]].sum()
                for c in ("model", "raw"):
                    t[c] *= t["actual"].sum() / t[c].sum()
                gc[w] = [{"group": g, "alumni": int(r.alumni), "actual": int(r.actual), "model": _r(r.model, 1), "raw": _r(r.raw, 1)}
                         for g, r in t.sort_values("actual", ascending=False).iterrows()]
            st["group_check"] = {"years": sorted(int(y) for y in gck["test_year"].unique()), "windows": gc}
            st["c_asof"] = C.C_ASOF.strftime("%-d %B %Y")
        if cov is not None:
            st["sources"] = [{"source": r.source, "alumni": _clean(r.alumni), "share": _r(r.share, 3), "link": r.link}
                             for r in cov.itertuples()]
        if leak is not None:
            d = leak[~leak["keep"].astype(bool)] if "keep" in leak else leak.iloc[0:0]
            st["leak_dropped"] = [{"key": r.feature, "words": BY_NAME[r.feature].words if r.feature in BY_NAME else r.feature,
                                   "reason": r.reason} for r in d.itertuples()]
        st["n_signals_by_source"] = pd.Series([BY_NAME[s].source for s in self.signals]).value_counts().to_dict()
        return st

    def window_payload(self, w: str) -> bytes:
        if w not in self.contrib:
            w = self.default_window
        if w not in self._win_cache:
            ct = self.contrib[w]
            body = {
                "window": w,
                "base": np.round(ct["base"].fillna(0).to_numpy(), 4).tolist(),
                # pushes as integers in thousandths of a log-odds unit, one array per signal
                "pushes": {s: np.round(ct[s].fillna(0).to_numpy() * 1000).astype(int).tolist() for s in self.signals},
                "importance": {s: round(float(ct[s].abs().mean()), 4) for s in self.signals},
                "effects": value_effects(ct, self.feats, self.signals, FAMILIES),
            }
            self._win_cache[w] = gzip.compress(json.dumps(body, separators=(",", ":")).encode())
        return self._win_cache[w]

    def facts(self, ids: list[int]) -> dict:
        out = {}
        for cid in ids:
            if cid not in self.feats.index:
                continue
            row = self.feats.loc[cid]
            sc = self.scores.loc[cid]
            facts, hooks = {}, {}
            for s in self.signals:
                v = _clean(row.get(s))
                try:
                    facts[s] = describe(s, v)
                except Exception:  # an odd value should never break the page
                    facts[s] = f"{BY_NAME[s].words}: {v}"
                if s in PITCHABLE:
                    h = talking_points([(s, v)], row, 1)
                    if h:
                        hooks[s] = h[0]
            cn = self.conn[self.conn["constituent_id"] == cid].sort_values("rank")
            connectors = [{"name": _clean(self.names["name"].get(int(r.connector_id))) or "(organisation)",
                           "lookup": _clean(r.connector_lookup_id), "ties": r.ties}
                          for r in cn.itertuples()]
            out[cid] = {
                "facts": facts, "hooks": hooks,
                "capacity_rule": _clean(sc.get("capacity_rule")),
                "salary_usd": _clean(sc.get("salary_max_usd")),
                "salary_ppp_usd": _clean(sc.get("salary_ppp_usd")),
                "salary_country": _clean(sc.get("salary_country")),
                "affinity_share": _clean(sc.get("affinity_share")),
                "affinity_basis": _clean(sc.get("affinity_basis")),
                "p_major_1l": _clean(sc.get("p_major_1l")),
                "p_major_10l": _clean(sc.get("p_major_10l")),
                "connectors": connectors,
            }
        return out

    def _introducers(self, d: pd.DataFrame | None, row: pd.Series, city, masked: bool) -> list:
        """Three cells per introducer (name, RE lookup ID, why), padded to N_INTRO introducers."""
        out = []
        for r in ([] if d is None else d.itertuples()):
            lk = _clean(r.connector_lookup_id)
            org = lk is None   # 'employer is an IITB donor' points at the organisation, not a person
            name = None if masked else _clean(self.names["name"].get(int(r.connector_id)))
            ties = str(r.ties).split(", ")
            if "same batch+hostel" in ties and "same batch+dept" in ties:  # say the batch once
                ties = [t for t in ties if t != "same batch+dept"]
                ties[ties.index("same batch+hostel")] = "same batch+hostel+dept"
            why = "; ".join(_tie_words(t, row, None if masked else city) for t in ties)
            out += [name or ("(organisation)" if org else None), lk,
                    why if org else f"IITB donor; {why}"]
        if not out:
            out = [None, None, "no tie to a donor found"]
        return out + [None] * (3 * N_INTRO - len(out))

    # ---- Excel export -----------------------------------------------------------------------
    def export(self, req: dict) -> tuple[bytes, str]:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
        from openpyxl.worksheet.datavalidation import DataValidation

        w = req.get("window") if req.get("window") in self.contrib else self.default_window
        off = set(req.get("off") or [])
        on = [s for s in self.signals if s not in off]
        masked = bool(req.get("masked"))
        ids = [int(i) for i in (req.get("ids") or [])][:EXPORT_MAX]
        ranks = [int(r) for r in (req.get("ranks") or [])][:EXPORT_MAX]
        ct = self.contrib[w].loc[ids]
        P = ct[on].fillna(0).to_numpy()
        z = ct["base"].fillna(0).to_numpy() + P.sum(axis=1)
        prob = 1 / (1 + np.exp(-z))
        absP = np.abs(P)
        tot = absP.sum(axis=1)
        order = np.argsort(-absP, axis=1)[:, :N_TOP]
        F = self.feats.loc[ids]
        sc = self.scores.loc[ids]
        names = self.names["name"].reindex(ids)
        city = self.names["city"].reindex(ids)
        hostel_flag = set(self.flagged.get("hostel", []))
        avg = float(1 / (1 + np.exp(-(self.contrib[w]["base"].fillna(0) + self.contrib[w][on].fillna(0).sum(axis=1)))).mean())

        wb = Workbook(write_only=True)
        hdr_font, hdr_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0D2B4E")
        ask_font, ask_fill = Font(bold=True, color="000000"), PatternFill("solid", fgColor="F2C14E")

        def sheet(title, header, widths, ask=()):
            ws = wb.create_sheet(title)
            for k, wd in enumerate(widths, 1):
                ws.column_dimensions[get_column_letter(k)].width = wd
            ws.freeze_panes = "A2"
            from openpyxl.cell import WriteOnlyCell
            row = []
            for h in header:
                c = WriteOnlyCell(ws, value=h)
                c.font, c.fill = (ask_font, ask_fill) if h in ask else (hdr_font, hdr_fill)
                c.alignment = Alignment(wrap_text=True, vertical="top")
                row.append(c)
            ws.append(row)
            return ws

        # sheet 1: one row per alum
        head = ["Rank", "Name", "RE lookup ID", "Batch", "Degree", "Department", "Hostel", "City", "Country",
                f"Chance of a first gift in {self.payload['horizon']} months", "× the average non-donor",
                "Capacity tier", "Capacity rule", "Likely cause", "Why this cause", "Chance of giving ₹1 lakh or more",
                "Why the model picked them"] + [h for h, _, _ in FEEDBACK]
        for k in range(1, N_INTRO + 1):
            head += [f"Introducer {k}", f"Introducer {k}: RE lookup ID", f"Introducer {k}: why they could introduce"]
        for k in range(1, N_TOP + 1):
            head += [f"Signal {k}", f"Signal {k}: fact", f"Signal {k}: direction", f"Signal {k}: weight for this alum"]
        head += [f"Talking point {k}" for k in range(1, N_HOOKS + 1)] + ["Note"]
        widths = [7, 26, 12, 7, 8, 26, 9, 14, 14, 12, 10, 8, 30, 18, 30, 12, 60] + [w_ for _, w_, _ in FEEDBACK] + [24, 12, 46] * N_INTRO + [22, 34, 10, 10] * N_TOP + [48] * N_HOOKS + [36]
        ws = sheet("Candidates", head, widths, ask={h for h, _, _ in FEEDBACK})
        n_rows = len(ids) + 1
        for k, (_, _, opts) in enumerate(FEEDBACK, head.index(FEEDBACK[0][0]) + 1):
            if opts:  # dropdown, but free text is still accepted
                dv = DataValidation(type="list", formula1='"' + ",".join(opts) + '"', allow_blank=True, showErrorMessage=False)
                dv.add(f"{get_column_letter(k)}2:{get_column_letter(k)}{max(n_rows, 2)}")
                ws.data_validations.append(dv)
        conn = self.conn[self.conn["constituent_id"].isin(ids)].sort_values("rank")
        intro = {cid: d.head(N_INTRO) for cid, d in conn.groupby("constituent_id")}
        for k, cid in enumerate(ids):
            row = F.iloc[k]
            s = sc.iloc[k]
            cells = [ranks[k] if k < len(ranks) else k + 1, "" if masked else _clean(names.iloc[k]), str(s["lookup_id"]),
                     _clean(row.get("class_of")), _clean(row.get("degree_group")), _clean(row.get("department")),
                     _clean(row.get("hostel")), "" if masked else _clean(city.iloc[k]), _clean(row.get("country_group")),
                     round(float(prob[k]), 4), round(float(prob[k] / avg), 1) if avg else None,
                     _clean(s.get("capacity_tier")) or "U", _clean(s.get("capacity_rule")), _clean(s.get("affinity_l1")),
                     _cause_why(s), _r(s.get("p_major_1l"))]
            # why picked: facts behind the strongest pushes that raise this alum's chance
            up = [j for j in np.argsort(-P[k]) if P[k, j] > 1e-6][:N_WHY]
            cells.append("; ".join(_fact(on[j], _clean(row.get(on[j]))) for j in up) or None)
            cells += [None] * len(FEEDBACK)
            cells += self._introducers(intro.get(cid), row, _clean(city.iloc[k]), masked)
            hooks, note = [], []
            for j in order[k]:
                name = on[j]
                v = P[k, j]
                if abs(v) < 1e-6:
                    cells += [None] * 4
                    continue
                cells += [BY_NAME[name].words, _fact(name, _clean(row.get(name))), "raises" if v > 0 else "lowers", round(float(abs(v) / tot[k]), 3) if tot[k] else None]
            # talking points: strongest positive pitchable signals first, one line per distinct hook
            pos = [j for j in np.argsort(-P[k]) if P[k, j] > 1e-6 and on[j] in PITCHABLE]
            hooks = talking_points([(on[j], _clean(row.get(on[j]))) for j in pos], row, N_HOOKS)
            if row.get("hostel") in hostel_flag and any(on[j].startswith("hostel") for j in pos[:N_TOP]):
                note.append(f"{row.get('hostel')}'s giving rate was lifted by one past campaign; lean on other talking points")
            cells += hooks + [None] * (N_HOOKS - len(hooks)) + ["; ".join(note) or None]
            ws.append(cells)

        # sheet 2: overall signal weights
        imp = ct[on].abs().mean() if len(ids) else self.contrib[w][on].abs().mean()
        imp_all = self.contrib[w][on].abs().mean()
        ws2 = sheet("Signal weights", ["Signal", "Group", "Source", "Weight in this list", "Weight across all non-donors",
                                       "Usable in outreach", "Data coverage", "Caution"], [44, 14, 24, 12, 14, 12, 12, 60])
        for s_ in imp_all.sort_values(ascending=False).index:
            caution = None
            if s_.startswith("hostel") and hostel_flag:
                caution = f"Campaign-driven hostel(s): {', '.join(sorted(hostel_flag))}. Their rate reflects one past campaign."
            elif not BY_NAME[s_].dated:
                caution = "Today's value, not dated; passed the leakage check"
            ws2.append([BY_NAME[s_].words, BY_NAME[s_].group, BY_NAME[s_].source,
                        round(float(imp[s_] / imp.sum()), 3) if imp.sum() else None,
                        round(float(imp_all[s_] / imp_all.sum()), 3), "yes" if s_ in PITCHABLE else "no",
                        _r(self.coverage(s_), 3), caution])

        # sheet 3: read me
        ws3 = sheet("Read me", ["Item", "Meaning"], [36, 120])
        flt = req.get("filters") or "none"
        for a, b in [
            ("CONFIDENTIAL", "Personal data of IIT Bombay alumni (DPDP Act 2023). For DRF outreach only. Do not forward outside DRF; delete when the campaign ends."),
            ("Exported", f"{datetime.now():%d %b %Y %H:%M} from the signals explorer"),
            ("Model", f"{self.payload['version']}, data to {self.payload['as_of']}, run {self.payload['computed_at']} UTC"),
            ("Training window", f"{WINDOW_LABEL.get(w, w)}{' (default)' if w == self.default_window else ' (not the default)'}"),
            ("Signals switched off", ", ".join(BY_NAME[s].words for s in off if s in BY_NAME) or "none"),
            ("Filters", flt),
            ("Names", "hidden (Hide names was on)" if masked else "shown"),
            ("Rows", f"{len(ids):,} alumni, in rank order"),
            ("Rank", "Position among all never-donor alumni, by chance of a first gift, as ranked on screen."),
            ("Chance of a first gift", f"The model's chance that this alum makes a first gift in the next {self.payload['horizon']} months. Small numbers are normal: the average is {avg:.1%}."),
            ("× the average non-donor", "How many times more likely than the average never-donor."),
            ("Capacity tier", "A/B/C from written rules on job and salary data (purchasing-power adjusted); U = not known yet. Not from the model."),
            ("Likely cause", "The cause most given to by similar alumni (same batch, hostel or department)."),
            ("Why this cause", "Which peer group the cause comes from and what share of that group's classified gifts went to it."),
            ("Why the model picked them", f"The {N_WHY} facts that raised this alum's chance most, strongest first."),
            ("Fundraiser feedback (yellow columns)", "Fill these in for every alum you look at, then send the file back to the analytics team. Pick from the dropdown where there is one. Leave a row blank if you did not look at that alum."),
            ("Reviewed by", "Your name."),
            ("Good prospect?", "Your judgement before any contact: Yes, Maybe or No."),
            ("If not, why", "Already in touch (with DRF or another IITB office), Not reachable, Wrong or outdated details, No link to IITB, Other (explain in Comments)."),
            ("Contacted on", "Date of first contact for this outreach, if any."),
            ("Outcome", "Latest result: No response, Not interested, Interested, Meeting held, Pledged, Gift received."),
            ("Comments", "Anything the model got wrong or missed, or what the conversation told you."),
            ("Introducer 1–3", f"Up to {N_INTRO} people who have given to IITB and share a tie with this alum, strongest tie first: their batch leader, same batch and hostel, same employer, same batch and department, same city within 5 batches. An organisation means the alum's employer has given to IITB. With Hide names on, only RE lookup IDs are shown."),
            ("Why they could introduce", "The ties between the introducer and this alum, in plain words. Check the relationship is current before asking."),
            ("Signal 1–5", "The five facts that moved this alum's score most, strongest first."),
            ("Direction", "raises = makes a first gift more likely than average; lowers = less likely."),
            ("Weight for this alum", "That signal's share of everything that moved this alum's score (all signals add up to 100%)."),
            ("Talking points", "Suggested openings built only from the signals that raise this alum's chance and that make sense to say. They never mention pay. Check them before use."),
            ("Signal weights sheet", "How much each signal moves scores on average: in this list, and across all never-donors."),
            ("Note", "Cautions, e.g. a hostel whose giving rate came from one past campaign."),
        ]:
            ws3.append([a, b])
        buf = io.BytesIO()
        wb.save(buf)
        fname = f"DRF-prospects-{len(ids)}-{w}-{datetime.now():%Y%m%d}-CONFIDENTIAL.xlsx"
        return buf.getvalue(), fname


# fundraiser feedback columns on the Candidates sheet: (header, width, dropdown options)
FEEDBACK = [
    ("Reviewed by", 16, None),
    ("Good prospect?", 10, ["Yes", "Maybe", "No"]),
    ("If not, why", 22, ["Already in touch", "Not reachable", "Wrong or outdated details", "No link to IITB", "Other"]),
    ("Contacted on", 12, None),
    ("Outcome", 16, ["No response", "Not interested", "Interested", "Meeting held", "Pledged", "Gift received"]),
    ("Comments", 40, None),
]


def _fact(name: str, val) -> str:
    try:
        return describe(name, val)
    except Exception:  # an odd value should never break the export
        return f"{BY_NAME[name].words}: {val}"


def _tie_words(tie: str, row: pd.Series, city) -> str:
    """One connections tie in plain words, using the alum's own batch, hostel, department, city."""
    b, h, d = _clean(row.get("class_of")), _clean(row.get("hostel")), _clean(row.get("department"))
    b = int(b) if b is not None else None
    return {
        "batch leader": f"batch leader for the {b} batch" if b else "their batch leader",
        "same batch+hostel": f"same batch ({b}) and hostel ({h})",
        "same batch+dept": f"same batch ({b}) and department ({d})",
        "same batch+hostel+dept": f"same batch ({b}), hostel ({h}) and department ({d})",
        "overlapping employer": "works or worked at the same employer",
        "employer is an IITB donor": "the alum's employer has given to IITB",
        "same city": f"lives in the same city ({city.title()}), within 5 batches" if city else "lives in the same city, within 5 batches",
    }.get(tie, tie)


def _cause_why(s: pd.Series) -> str | None:
    share, basis, n = _clean(s.get("affinity_share")), _clean(s.get("affinity_basis")), _clean(s.get("affinity_n_gifts"))
    if share is None or basis is None:
        return None
    peers = "all alumni" if basis == "all alumni" else f"alumni with the same {basis}"
    return f"{share:.0%} of {int(n):,} classified gifts by {peers}" if n else f"{share:.0%} of gifts by {peers}"


STORE: Store | None = None


class Handler(BaseHTTPRequestHandler):
    def _send(self, body: bytes, ctype: str, gz: bool = False, extra: dict | None = None):
        if gz and "gzip" not in (self.headers.get("Accept-Encoding") or ""):
            body, gz = gzip.decompress(body), False
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        if gz:
            self.send_header("Content-Encoding", "gzip")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/health":  # container healthcheck
            self._send(b"ok", "text/plain")
            return
        q = parse_qs(u.query)
        if u.path in ("/", "/index.html"):
            self._send(PAGE.read_bytes(), "text/html; charset=utf-8")
        elif u.path.startswith("/assets/"):
            f = (ASSETS / u.path[len("/assets/"):]).resolve()
            if ASSETS.resolve() not in f.parents or not f.is_file() or f.suffix not in TYPES:
                self.send_error(404)
                return
            self._send(f.read_bytes(), TYPES[f.suffix])
        elif u.path == "/data":
            self._send(STORE.payload_gz, "application/json", gz=True)
        elif u.path == "/window":
            self._send(STORE.window_payload(q.get("w", [STORE.default_window])[0]), "application/json", gz=True)
        elif u.path == "/inside":
            self._send(STORE.view.summary_gz(q.get("w", [STORE.default_window])[0]), "application/json", gz=True)
        elif u.path == "/walk":
            cid = q.get("id", ["0"])[0]
            w = q.get("w", [STORE.default_window])[0]
            body = STORE.view.walk(int(cid), w) if cid.isdigit() else {"ok": False}
            self._send(json.dumps(body, default=_clean).encode(), "application/json")
        elif u.path == "/facts":
            ids = [int(x) for x in q.get("ids", [""])[0].split(",") if x.strip().isdigit()][:200]
            self._send(json.dumps(STORE.facts(ids), default=_clean).encode(), "application/json")
        else:
            self.send_error(404)

    def do_POST(self):
        u = urlparse(self.path)
        if u.path != "/export":
            self.send_error(404)
            return
        n = int(self.headers.get("Content-Length") or 0)
        if n > 5_000_000:
            self.send_error(413)
            return
        try:
            req = json.loads(self.rfile.read(n) or b"{}")
            body, fname = STORE.export(req)
        except Exception as e:  # report, never crash the server
            self.send_error(500, f"export failed: {e}")
            return
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", fname)
        self._send(body, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                   extra={"Content-Disposition": f'attachment; filename="{safe}"'})

    def log_message(self, *args):  # keep the terminal quiet
        pass


if __name__ == "__main__":
    STORE = Store()
    print(f"open http://{HOST}:{PORT}   (no login; Ctrl+C to stop)")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
