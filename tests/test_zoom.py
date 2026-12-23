"""Zoom d'entrée en TF basse sous un plan 4h (screener/zoom.py, 21/12) : tests synthétiques."""
import numpy as np
import pandas as pd
import pytest

from screener import zoom
from screener.confluence import Level
from screener.features import add_features
from screener.guard import StructureTF


def _master():
    return {
        "levels": [
            {"id": "N1", "tag": "LPS", "price": 46148, "rank": "major", "reason": "r"},
            {"id": "N2", "tag": "CP", "price": 46067, "rank": "minor", "reason": "r"},
            {"id": "N3", "tag": "Vieux", "price": 40000, "rank": "hidden", "reason": "r"},
        ],
        "cores": [{"id": "C1", "lo": 46371, "hi": 46505, "score": 4, "items": []}],
        "forecast": {"families": {"D": "D 50 %", "A": "A 22 %"}, "scenarios": [
            {"id": "D1", "prob": "24 %", "points": [[1, 46000], [3, 46450, "LPSY"], [30, 40000]]},
            {"id": "D3", "prob": "12 %", "points": [[1, 45950], [3, 45300, "SOW"]]},
            {"id": "A2", "prob": "14 %", "points": [[2, 45700], [6, 44700, "LPS"]]},
        ]},
        "plan": {"probs": {"D1": 30}},
        "alerts": {"bands": [{"id": "K4", "text": "CP – T3", "lo": 45649, "hi": 46067}],
                   "rules": [{"name": "D invalidé", "price": 46880, "dir": "above"}]},
        "entries": {"setups": []},
    }


def test_project_points_ratio_shift_horizon():
    pts = [[1, 100, "a"], [3, 90], [30, 80, "b"]]
    out = zoom.project_points(pts, 4, shift=3, horizon=72)
    assert out == [[1, 100, "a"], [9, 90, ""]]          # 1×4−3, 3×4−3 ; 30×4−3 au-delà de l'horizon
    assert zoom.project_points(pts, 4, shift=4, horizon=None)[0][0] == 8   # point passé retiré


def test_master_probs_plan_first_and_inherit():
    m = _master()
    pr = zoom.master_probs(m)
    assert pr["D1"] == 24 and pr["D3"] == 12                # probabilités du dernier suivi, pas du plan figé
    m2 = {**m, "forecast": {**m["forecast"], "scenarios": [{"id": "D1", "points": []}]}}
    assert zoom.master_probs(m2)["D1"] == 30                 # plan figé seulement à défaut de prob
    inh = zoom.inherit(m, 4, 0, keep_levels={"N2"})
    assert {l["id"] for l in inh["levels"]} == {"N1", "N2"}  # majeurs + demandés, pas les masqués
    assert inh["bands"][0]["id"] == "K4" and inh["rules"][0]["price"] == 46880
    assert inh["cores"][0]["note"].startswith("Cœur du plan 4h")
    d1 = next(s for s in inh["scenarios"] if s["id"] == "D1")
    assert [p[0] for p in d1["points"]] == [4, 12]          # 30×4 = 120 > horizon


def test_zones_of_the_schema():
    z = zoom.ice_zone(46067, 45649, "K4")
    assert (z.lo, z.hi) == (45649, 46067) and "glace" in z.why
    r = zoom.retrace_zone(47000, 45000, (0.5, 0.618), "jambe", cap=46100)
    assert r.lo == pytest.approx(46000) and r.hi == pytest.approx(46100)   # 0,618 → 46 236, plafonné


def test_zone_confluence_ignores_outside_and_passed_cores():
    zone = zoom.ice_zone(45649, 46067, "K4")
    lv = [Level("ob", 45994, 46094, "OB 1h"), Level("wyckoff", 46067, 46067, "CP"),
          Level("wyckoff", 45649, 45649, "T3"), Level("vwap", 45694, 45694, "VWAP"),
          Level("fib", 46600, 46600, "Fib hors zone"), Level("ema", 46610, 46610, "EMA hors zone")]
    cz = zoom.zone_confluence(lv, zone, 400)
    assert cz["outside"] == 2 and len(cz["all"]) == 2       # deux cœurs de score 2 dans la zone
    cz = zoom.zone_confluence(lv, zone, 400, side="short", price=45925)
    assert len(cz["all"]) == 1 and cz["core"].lo > 45925    # le cœur du bas est déjà passé
    assert set(cz["core"].families) == {"ob", "wyckoff"}
    note = zoom.core_note(zone, cz)
    assert note["items"][0]["family"] == "wyckoff" and note["score"] == 3   # le schéma compte en tête


def _df(n=40, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2026-12-20", periods=n, freq="1h", tz="UTC")
    c = 46000 + np.cumsum(rng.normal(0, 50, n))
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) + 30
    l = np.minimum(o, c) - 30
    return add_features(pd.DataFrame({"open": o, "high": h, "low": l, "close": c,
                                      "volume": rng.uniform(800, 1200, n)}, index=idx))


def test_rebound_stats_and_who_acts():
    df = _df()
    start = df.index[-3]
    oi = pd.Series(100.0, index=df.index)
    oi.iloc[-3:] = [100.5, 101.0, 101.5]                     # OI en hausse sur le rebond
    pdl = pd.Series(10.0, index=df.index)
    st = zoom.rebound_stats(df, start, oi=oi, pdelta=pdl, sdelta=None, leg_high=float(df["high"].max()) + 500)
    assert st["bars"] == 3 and st["pdelta"] == pytest.approx(30)
    assert st["oi_pct"] == pytest.approx(1.5)                # base = la bougie avant le rebond
    assert st["sdelta"] is None and 0 < st["retrace"] < 1
    assert zoom.who_acts(st).startswith("longs neufs")
    assert zoom.who_acts({**st, "oi_pct": -1}).startswith("des shorts sortent")


def test_arbitrate_keeps_family_total_and_rounds():
    st = dict(bars=2, high=45847, last=45774, oi_pct=0.48, sdelta=16, pdelta=625, vol_mean=0.93)
    C = zoom.Check
    k4 = zoom.ice_zone(45649, 46067, "K4")
    subs = [
        zoom.SubScenario("D3a", "D3", "K4", 0.5, zone=k4, window=(1, 4), checks=[
            C("OI↑", "oi_pct", ">", 0), C("pas de spot", "sdelta", "<", 150), C("horloge", "clock", "reached")]),
        zoom.SubScenario("D3b", "D3", "cassure", 0.5, checks=[C("sous T3", "high", "not_reached", 45649)]),
        zoom.SubScenario("D1", "D1", "46,4k", 1.0, zone=zoom.WyckoffZone(46371, 46505, "c"), window=(4, 12),
                         checks=[C("OI↓", "oi_pct", "<", 0), C("horloge", "clock", "reached")]),
    ]
    rows = zoom.arbitrate(subs, st, {"D1": 24, "D3": 12})
    by = {r["id"]: r for r in rows}
    assert by["D3a"]["mult"] == pytest.approx(1.3 ** 3)
    assert by["D1"]["checks"][1]["status"] == "?"            # 2 bougies sur 12 : trop tôt
    assert sum(r["post"] for r in rows) == pytest.approx(36)
    assert sum(r["post_r"] for r in rows) == 36              # arrondi qui garde le total
    assert by["D3a"]["post"] > by["D3b"]["post"]
    html = zoom.arbitrage_html(rows)
    assert "D3a" in html and "rempli" in html and "contredit" in html


def test_clock_overdue_divides():
    st = dict(bars=8, high=45800, last=45700)
    s = zoom.SubScenario("X", "D1", "x", 1.0, zone=zoom.WyckoffZone(46371, 46505, "c"), window=(1, 4),
                         checks=[zoom.Check("horloge", "clock", "reached")])
    r = zoom.arbitrate([s], st, {"D1": 20})[0]
    assert r["checks"][0]["status"] == "ko" and r["mult"] == pytest.approx(0.5)


def test_two_stops_and_guard():
    s = zoom.two_stops("short", 46148, 1336, 46148, 410)
    assert s == {"struct": 46820, "ltf": 46360}              # +0,5 ATR 8h / +0,5 ATR 1h, arrondis au-dessus
    struct = StructureTF("8h", 1336, 40833, 51460, 50, 8.0, True)
    when = pd.Timestamp("2026-12-21 06:30", tz="UTC")
    g4 = zoom.guard_line("short", 46050, s["struct"], 43818, when, struct, 46148, 10267, mirror="m")
    g1 = zoom.guard_line("short", 46050, s["ltf"], 43818, when, struct, 46148, 10267, mirror="m")
    assert g4["verdict"] == "ORANGE"                          # position au milieu de la plage 8h seulement
    assert g1["verdict"] == "ROUGE" and any(k.startswith("stop") for k in g1["ko"])   # A8 : stop sous 0,5 ATR 8h


def test_build_zoom_notes_ranks_and_renames():
    m = _master()
    spec = {
        "tf": "1h", "shift": 3, "text": "Voir {EA} puis {#EB}{EB}.",
        "scenarios": [{"id": "D1", "parent": "D1", "prob": "30 %", "points": [[2, 46450, "LPSY"], [10, 43000]]},
                      {"id": "D3a", "parent": "D3", "prob": "12 %", "points": [[1, 46000], [6, 43000]]}],
        "setups": [
            {"id": "EA", "side": "short", "entry": 46900, "stop": 47500, "target": 43818, "scenarios": "auto"},
            {"id": "EB", "side": "short", "entry": 46000, "stop": 46820, "target": 43818, "scenarios": "auto"},
        ],
        "plan": {"price": 45925},
        "cores": [{"lo": 46026, "hi": 46067, "score": 3, "items": []}],
    }
    n = zoom.build_zoom_notes(m, spec)
    ids = [s["id"] for s in n["entries"]["setups"]]
    assert ids == ["Z1", "Z2"]
    assert n["entries"]["setups"][0]["was"] == "EB"           # réussit dans D1 et D3a : en tête
    assert "{Z2}" in n["text"] and "{#Z1}{Z1}" in n["text"]
    assert [c["id"] for c in n["cores"]] == ["C1", "C2"]
    sc = {s["id"] for s in n["forecast"]["scenarios"]}
    assert sc == {"D1", "D3a", "A2"}                          # D3 remplacé par sa déclinaison, A2 hérité
    assert n["alerts"]["bands"][0]["id"] == "K4"


def test_interactive_block_slot_stop_alt_and_entry_ref():
    from screener.interactive import build_model
    df = _df(60)
    notes = {"text": "### 1. A\n[[block: arb]]\n[[entries]]\nVoir {Z1}.",
             "blocks": {"arb": "<table id='arbt'></table>"},
             "forecast": {"scenarios": [{"id": "D1", "prob": "50 %", "points": [[2, 45000]]}]},
             "entries": {"setups": [{"id": "Z1", "side": "short", "entry": 46500, "stop": 47000, "target": 45000,
                                     "verdict": "ORANGE", "scenarios": {"D1": "ok"},
                                     "stop_alt": {"tf": "1h", "price": 46700, "verdict": "ROUGE", "ko": "stop", "why": "w"}}]}}
    m = build_model("BTC/USDT", "1h", df, notes=notes)
    assert "<table id='arbt'></table>" in m["text_html"]
    assert "Stop 1h" in m["text_html"] and "ROUGE" in m["text_html"]
    assert 'data-eref="Z1"' in m["text_html"]


def test_trim_stale_drops_far_leading_points():
    pts = [[1, 46700], [9, 46200], [17, 45400, "x"], [25, 44600]]
    assert zoom.trim_stale(pts, 44827, 1336) == [[17, 45400, "x"], [25, 44600]]
    assert zoom.trim_stale([[1, 50000]], 44827, 1336) == []


def test_short_stock_counts_initiative_shorts_minus_liquidations():
    idx = pd.date_range("2026-12-21", periods=6, freq="1h", tz="UTC")
    oi = pd.Series([1000, 1010, 1030, 1025, 1040, 1041.0], index=idx)
    pdl = pd.Series([0, -50, -80, 30, 20, -5.0], index=idx)     # + / OI↑ (longs neufs) ne compte pas
    liq = pd.Series([0, 0, 5, 0, 0, 0.0], index=idx)
    r = zoom.short_stock(oi, pdl, liq, idx[1])
    assert r["opened"] == pytest.approx(10 + 20 + 1)            # bougies 1, 2 et 5
    assert r["stock"] == pytest.approx(26) and r["pct"] == pytest.approx(2.6)
    st = {"short_stock_pct": r["pct"]}
    c = zoom.Check("stock", "short_stock_pct", ">", zoom.SHORT_STOCK_PCT)
    assert zoom._eval(c, st, None, None)[0] == "ok"


def test_no_skipped_link_on_top():
    bar = pd.Series({"vol_ratio": 1.32, "clv": 0.53, "spread_atr": 1.38})
    ok, why = zoom.link_validated(bar, "LPSY", "down")
    assert not ok and "pas sec" in why
    assert zoom.link_validated(pd.Series({"vol_ratio": 0.7, "clv": 0.2, "spread_atr": 0.5}), "LPSY", "down")[0]
    assert zoom.link_validated(pd.Series({"vol_ratio": 0.7, "clv": 0.8, "spread_atr": 0.5}), "LPS", "up")[0]
    assert zoom.link_validated(pd.Series({"vol_ratio": 1.6, "clv": 0.1, "spread_atr": 1.5}), "SOW", "down")[0]
    assert not zoom.link_validated(pd.Series({"vol_ratio": 1.0, "clv": 0.1, "spread_atr": 1.5}), "SOW", "down")[0]
    C = zoom.Check
    st = dict(last=44827, sdelta=-426)
    subs = [zoom.SubScenario("Xa", "D3", "cassure", 0.5, skips="LPSY", checks=[C("spot vend", "sdelta", "<", 0)] * 2),
            zoom.SubScenario("Xb", "D3", "LPSY court", 0.3),
            zoom.SubScenario("D1", "D1", "LPSY profond", 1.0)]
    pp = {"D3": 42, "D1": 10}
    free = {r["id"]: r for r in zoom.arbitrate(subs, st, pp)}
    assert free["Xa"]["post_r"] > free["Xb"]["post_r"]                 # sans maillon attendu : inchangé
    rows = {r["id"]: r for r in zoom.arbitrate(subs, st, pp, pending={"LPSY"})}
    assert rows["Xa"]["post_r"] < rows["Xb"]["post_r"] and rows["Xa"]["capped"]
    assert rows["Xb"]["post"] - rows["Xa"]["post"] == pytest.approx(1.0)      # un point sous la tête, pas plus
    assert sum(r["post_r"] for r in rows.values()) == 44                     # 42 × (0,5 + 0,3) + 10
    assert "pas en tête" in zoom.arbitrage_html(list(rows.values()))
    assert zoom.NEXT_LINK["SOW"][0] == "LPSY" and zoom.NEXT_LINK["SOS"][0] == "LPS / BUEC"


def test_rank_entries_keeps_rattrapage_apart():
    m = _master()
    spec = {"tf": "1h", "shift": 3, "text": "{EA} {EB}",
            "scenarios": [{"id": "D1", "parent": "D1", "prob": "30 %", "points": [[2, 46450], [10, 43000]]}],
            "setups": [{"id": "EA", "side": "short", "entry": 45350, "stop": 46060, "target": 43818, "scenarios": "auto", "rattrapage": True},
                       {"id": "EB", "side": "short", "entry": 46400, "stop": 47500, "target": 43818, "scenarios": "auto"}],
            "plan": {"price": 45925}}
    n = zoom.build_zoom_notes(m, spec)
    assert [s["id"] for s in n["entries"]["setups"]] == ["Z1", "R1"]
    assert n["text"] == "{R1} {Z1}"


def _fake_scan(bias_small, prev_small, n_events=6, floor=44900.0):
    from screener.window import LocalScan, WindowEvent, WindowStructure
    ts = pd.Timestamp("2026-12-22 08:00", tz="UTC")
    ev = [WindowEvent(name=n, bias="accumulation", ts=ts, bars_ago=1, price=45000.0, bar_high=45100.0, bar_low=44900.0,
                      vol_ratio=1.0, spread_atr=1.0, clv=0.5, strength=0.5, why="", theory="")
          for n in ["SC", "ST", "SPRING", "SOS", "TEST", "LPS"][:n_events]]
    mk = lambda b: WindowStructure(bias=b, low=floor, high=46000.0, events=ev if b == "accumulation" else [], score=1.0)
    rows = [(lb, mk(bias_small if lb in (25, 30) else "neutral")) for lb in (15, 20, 25, 30, 40)]
    prev = [(lb, mk(prev_small if lb in (25, 30) else "neutral")) for lb in (15, 20, 25, 30, 40)]
    return LocalScan("distribution", rows, prev)


def test_local_guard_suspends_short_entries(monkeypatch):
    import screener.window as w
    df = _df(80)
    notes = {"text": "### 1. A\nx\n\n### 2. B\ny", "plan": {},
             "entries": {"setups": [{"id": "Z1", "side": "short", "entry": 46000, "stop": 46800, "target": 44000, "why_red": "position"}]}}
    monkeypatch.setattr(w, "scan_local", lambda *a, **k: _fake_scan("accumulation", "accumulation"))
    n = zoom.apply_local_guard(notes, df)
    g = n["local_guard"]
    assert g["frame"] == "distribution" and g["status"] == "confirmée" and g["suspend"]
    st = n["entries"]["setups"][0]
    assert st["suspended"] and st["why_red"].startswith("suspendue") and st["why_red"].endswith("position")
    assert "[[local]]" in n["text"] and n["text"].index("[[local]]") < n["text"].index("### 2. B")
    assert n["local_scan"] == {"frame": "distribution"} and "suspended" not in notes["entries"]["setups"][0]
    monkeypatch.setattr(w, "scan_local", lambda *a, **k: _fake_scan("accumulation", "neutral"))
    n2 = zoom.apply_local_guard(notes, df)                                  # naissante : pas de suspension
    assert n2["local_guard"]["status"] == "naissante" and not n2["local_guard"]["suspend"]
    assert "suspended" not in n2["entries"]["setups"][0]
    monkeypatch.setattr(w, "scan_local", lambda *a, **k: _fake_scan("accumulation", "accumulation", n_events=2))
    assert not zoom.apply_local_guard(notes, df)["local_guard"]["suspend"]  # moins de 3 maillons
    monkeypatch.setattr(w, "scan_local", lambda *a, **k: _fake_scan("accumulation", "accumulation", floor=44000.0))
    g = zoom.apply_local_guard(notes, df)["local_guard"]                    # plancher (44 900) enfoncé depuis : morte
    assert g["status"] == "" and not g["suspend"] and "enfoncé" in g["summary"]


def test_entry_card_shows_suspended():
    from screener.interactive import build_model
    notes = {"text": "[[entries]]", "forecast": {"scenarios": [{"id": "D1", "prob": "50 %", "points": [[2, 45000]]}]},
             "entries": {"setups": [{"id": "Z1", "side": "short", "entry": 46500, "stop": 47000, "target": 45000,
                                     "verdict": "ORANGE", "scenarios": {"D1": "ok"}, "suspended": True}]}}
    assert "SUSPENDUE" in build_model("BTC/USDT", "1h", _df(60), notes=notes)["text_html"]
