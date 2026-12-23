"""Cœurs par scénario (21/12) : `screener/scenario_cores.py`, hors ligne."""
import pandas as pd

from screener import confluence as C
from screener.scenario_cores import apply_cores, build_cores, collect_levels, make_zone


def _notes():
    return {"forecast": {"scenarios": [
        {"id": "D1", "points": [[2, 46250], [3, 46450], [5, 45800]],
         "schema": {"kind": "retest", "lo": 46200, "hi": 46600, "why": "LPSY léger sous la borne cassée"}},
        {"id": "D2", "points": [[3, 46600], [6, 46950], [9, 45800]],
         "schema": {"kind": "retracement", "from": 47478, "to": 45391, "cap": 47442,
                    "why": "LPSY profond : retracement de la jambe jump → creux"}},
        {"id": "B", "points": [[4, 46700]]}]},                  # pas de schéma : pas de cœur
        "entries": {"atr": 1000, "setups": []}}


def test_build_cores_one_per_schema_and_filters_outside():
    t = pd.Timestamp("2026-12-20 16:00", tz="UTC")
    lv = [C.Level("ob", 46380, 46500, "bearish order block 4h 20/12 17h", {"t": t, "tf": "4h"}),
          C.Level("fib", 46400, 46400, "Fibonacci 0,5 de jambe", {"leg": (t, 47478.0, t, 45391.0), "ratios": (0.5,), "band": (0.5, 0.5), "ratio": 0.5}),
          C.Level("liq", 47100, 47150, "sommets égaux 1h (47 100 / 47 150) : stops au-delà", {"ts": [t, t], "tf": "1h"}),
          # Fibonacci de la jambe qui trace la zone de D2 : exclu de sa propre zone (double compte)
          C.Level("fib", 46956, 46956, "Fibonacci 0,75 de jump → creux", {"leg": (t, 47478.0, t, 45391.0), "ratios": (0.75,), "band": (0.75, 0.75), "ratio": 0.75}),
          C.Level("ema", 46390, 46390, "EMA 50 4h", {})]
    cores = build_cores(_notes(), lv, 1000.0, 45581.0)
    assert [c["scenario"] for c in cores] == ["D1", "D2"]
    d1, d2 = cores
    assert d1["zone"]["lo"] == 46200 and d1["zone"]["t0"] is not None
    assert d1["score"] == 2 and {i["family"] for i in d1["items"]} == {"ob", "fib"}   # EMA non admise
    assert 46380 <= d1["order"] <= 46500
    assert d2["zone"]["hi"] <= 47442 and d2["zone"]["kind"]
    assert any("sommets égaux" in x for x in d2["ignored"])        # pool juste au-dessus de la zone : ignoré
    assert not any(i["family"] == "fib" and "jump" in i["label"] for i in d2["items"])
    n = apply_cores(_notes(), cores)
    fb = n["forecast"]["bands"]
    assert any(b.get("zone") and b["scen"] == "D1" and "t0" in b for b in fb)
    assert any(b.get("core") == "C1" for b in fb) and n["entries"]["bands"][0]["core"] == "C1"


def test_make_zone_and_collect_levels_offline():
    z = make_zone("A2", {"kind": "retracement", "from": 43818, "to": 47478, "cap": 44700})
    assert z.lo == 44700 and z.kind
    idx = pd.date_range("2026-12-01", periods=200, freq="1h", tz="UTC")
    p = pd.Series(range(200), index=idx, dtype=float) * 5 + 45000
    df = pd.DataFrame({"open": p, "high": p + 20, "low": p - 20, "close": p + 5, "volume": 10.0})
    lv = collect_levels({"1h": df, "4h": df.resample("4h").agg({"open": "first", "high": "max", "low": "min",
                                                               "close": "last", "volume": "sum"})},
                        legs=[{"name": "jambe", "from": [idx[0], 45000], "to": [idx[-1], 46000]}],
                        vp_from=idx[10])
    fams = {l.family for l in lv}
    assert "fib" in fams and "vp" in fams and fams <= set(C.SCHEMA_FAMILIES)
    assert [l.label for l in lv if l.family == "vp"] == ["POC de la plage"]     # POC seul
