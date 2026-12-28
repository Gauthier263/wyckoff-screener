"""Distribution locale (27/12) : séquences synthétiques, bougies d'amplitude 1, ATR 15m = ATR 1h = 1."""
from pathlib import Path

from screener.local_dist import LocalDistribution
from screener.tvalerts import alert_code, alert_entries, alert_parts


def run(closes, vr=None, lo=100.0, wick=0.2):
    """Bougies de clôture en clôture ; `vr` {rang: volume} (volume fort = bougie large)."""
    m, out, prev = LocalDistribution(lo, lo + 5), [], closes[0]
    for i, c in enumerate(closes):
        h, l, v = max(prev, c) + wick, min(prev, c) - wick, (vr or {}).get(i, 1.0)
        e = m.update(h, l, c, v, 2.0 if v >= 2 else h - l, 1.0)
        if e:
            out.append(dict(e, i=i))
        prev = c
    return m, out


UP = [97, 98, 99, 100, 101]                              # contact au rang 3, haut 101,2 au rang 4
RANGE = [100, 99, 98.5, 99, 99.5, 100, 100, 100, 100.5]  # repli de 2,9 puis retour


def test_utad_tells_the_quality_of_the_excess():
    """Excès de deux bougies : taille en ATR, volume le plus fort, OI depuis la clôture d'avant ; aucun filtre."""
    m, ev = LocalDistribution(100.0, 105.0), []
    seq = UP + RANGE + [101.5, 101.6, 100.5]
    for i, c in enumerate(seq):
        p = seq[max(i - 1, 0)]
        ev.append(m.update(max(p, c) + .2, min(p, c) - .2, c, {15: 1.7}.get(i, 1.0), .5, 1.0, oi=1000.0 if i < 14 else 1010.0))
    ut = [e for e in ev if e][-1]
    assert ut["name"] == "UTAD" and round(ut["over"], 2) == 0.6 and ut["vr"] == 1.7 and round(ut["oi_chg"], 2) == 1.0


def names(ev):
    return [e["name"] for e in ev]


def test_bc_then_range_then_utad_then_lpsy():
    m, ev = run(UP + RANGE + [101.5, 100.5, 99, 98.5, 99.5, 100.5, 99], {4: 2.5})
    assert names(ev) == ["BC", "PLAGE", "UTAD", "LPSY"]
    bc, rg, ut, lp = ev
    assert bc["top"] == 101.2 and bc["vr"] == 2.5
    assert rg["top"] == 101.2 and rg["ar"] <= 101.2 - 2.5 and rg["vr"] == 2.5
    assert ut["ext"] == 101.7 and lp["utad"] is True and lp["reb"] < ut["ext"]


def test_range_without_climax_is_still_told():
    """25/12 : aucun climax au sommet ; la plage doit être annoncée quand même."""
    _, ev = run(UP + RANGE)
    assert names(ev) == ["PLAGE"] and ev[0]["vr"] == 0.0


def test_sow_then_lpsy_without_utad():
    _, ev = run(UP + RANGE[:6] + [98, 96, 97, 98.5, 99, 97])
    assert names(ev) == ["PLAGE", "SOW", "LPSY"] and ev[-1]["utad"] is False


def test_excess_too_early_only_raises_the_top():
    """Dépassement moins de 2 h après le haut : même poussée, pas un UTAD."""
    m, ev = run(UP + [100, 98.4, 100, 101.3, 100.5])
    assert names(ev) == ["PLAGE"] and m.state == 2 and m.top == 101.5


def test_accepted_above_restarts_higher():
    m, ev = run(UP + RANGE + [102] * 9 + [101, 100, 99])
    assert names(ev) == ["PLAGE", "PLAGE"] and ev[1]["top"] == 102.2


def test_nothing_without_contact_and_reset_after_five_days():
    assert run([97, 98, 99, 97, 95])[1] == []
    m, _ = run(UP + RANGE[:4] + [99.0] * 480)
    assert m.state == 0


LOCAL = {"id": "DL", "text": "Zone UT", "name": "distribution locale", "lo": 50642, "hi": 51100, "stop_add": 767,
         "target": 48767, "target2": 46133, "cut": {"price": 51100, "dir": "above", "closes": 2}}


def test_code_and_page_entry():
    notes = {"alerts": {"local": LOCAL}}
    code = alert_code(notes, {}, "4h", {"t_last": 1000, "t_plan": 1100, "step": 100})
    assert code == "WY1;TF=240@1100;&DL Zone UT=50642-51100|s767|t48767|T46133|k51100>2|Abulnc"
    old = {"alerts": {"local": {**LOCAL, "state": "plage ouverte depuis le 25/12"}}}
    assert "|f900|k51100>2|" in alert_code(old, {}, "4h", {"t_last": 1000, "t_local": {"DL": 900}, "step": 100})
    assert "plage ouverte depuis" in alert_entries(old, "4h")[0]["steps"][0][1]
    assert [p["e"] for p in alert_parts(notes, {}, "4h") if "e" in p] == ["DL"]
    e = alert_entries(notes, "4h")[0]
    assert e["local"] and [k for k, _ in e["steps"]] == list("bulnc") == list(e["flags"])


def test_two_zones_at_once():
    """28/12 : une alerte par zone ; plage 15m et stop minimum pour un retest de support cassé."""
    low = {**LOCAL, "id": "DL1", "text": "LPSY D1", "lo": 48201, "hi": 48767, "unit": "15m", "stop_min": 49750,
           "cut": {"price": 48767, "dir": "above", "closes": 1}}
    notes = {"alerts": {"local": [LOCAL, low]}}
    parts = [p for p in alert_parts(notes, {}, "4h", {"t_last": 1000, "t_local": {"DL1": 900}, "step": 100}) if "e" in p]
    assert [p["e"] for p in parts] == ["DL", "DL1"]
    assert "|f900" not in parts[0]["t"] and "u15" not in parts[0]["t"]
    assert parts[1]["t"] == "&DL1 LPSY D1=48201-48767|s767|t48767|T46133|f900|u15|x49750|k48767>1|Abulnc"
    a, b = alert_entries(notes, "4h")
    assert "stop_min" not in a and b["stop_min"] == 49750 and "au moins" in b["steps"][1][1]
    assert "pas d'avantage" in b["steps"][2][1] and "pas d'avantage" not in a["steps"][2][1]


def test_pine_carries_the_same_machine():
    """Mêmes seuils dans le script ; plage et BC informent sans donner d'ordre."""
    from screener import local_dist as ld
    pine = (Path(__file__).parents[1] / "tradingview" / "wyckoff_alertes.pine").read_text(encoding="utf-8")
    for x in (f"dN - dNt >= {ld.MIN_BARS}", f"dOut >= {ld.OUT_BARS}", f"dN - dN0 > {ld.MAX_BARS}",
              f"dTop - l >= {ld.AR_ATR} * dAu", f"dAr - {ld.SOW_K} * dAu", f"{ld.LPSY_RET} * (dExt - dLow)",
              f"v >= {ld.CLIMAX_VOL} and", f">= {ld.CLIMAX_SPREAD} * atrB", f"dRvr <= {ld.DRY_VOL}"):
        assert x in pine, x
    assert pine.count("Pas d'ordre : ") == 2 and 'if str.startswith(k, "&")' in pine
