import json
from pathlib import Path

import numpy as np
import pandas as pd

from screener.position import alert_codes, build_position_html, build_position_model, r_multiple

SPEC = Path(__file__).resolve().parent.parent / "positions" / "2026-12-14_btc_short_47600.json"


def _frame(freq, n, end="2026-12-14 09:30Z", start_px=47000.0):
    idx = pd.date_range(end=end, periods=n, freq=freq)
    c = start_px + np.cumsum(np.random.default_rng(0).normal(0, 50, n))
    return pd.DataFrame({"open": c, "high": c + 60, "low": c - 60, "close": c, "volume": 100.0}, index=idx)


def test_r_multiple_short_and_long():
    assert r_multiple("short", 47600, 48100, 46100) == 3.0
    assert r_multiple("short", 47600, 48100, 47650) == -0.1
    assert r_multiple("long", 100, 90, 120) == 2.0


def test_alert_codes_per_timeframe():
    codes = alert_codes([
        {"tf": "1h", "kind": "rule", "name": "Spring", "price": 47405, "dir": "above"},
        {"tf": "1h", "kind": "level", "name": "BB", "price": 45649},
        {"tf": "4h", "kind": "zone", "name": "Zone; bas", "lo": 42000, "hi": 43100},
        {"tf": "4h", "kind": "rule", "name": "SOW", "price": 45649, "dir": "below"},
    ])
    assert codes["1h"] == "WY1;TF=60;Spring=47405>;BB=45649"
    assert codes["4h"] == "WY1;TF=240;Zone  bas=42000-43100;SOW=45649<"


def test_model_and_page(tmp_path):
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    frames = {"30m": _frame("30min", 120), "4h": _frame("4h", 60), "1d": _frame("1D", 40, end="2026-12-14 00:00Z")}
    m = build_position_model(spec, frames, pd.DataFrame())
    assert m["risk"] == 500 and m["stop_now"] == 47650 and m["stop_r"] == -0.1
    assert [t["r"] for t in m["tps"][:4]] == [3.0, 3.8, 9.0, 11.0]
    assert m["price"] == float(frames["30m"]["close"].iloc[-1])
    assert set(m["codes"]) == {"1h", "4h"}
    assert sum(s["prob"] for s in m["scenarios"]) == 100
    # trajets : heure de Paris saisie = heure « murale » étiquetée UTC pour le graphe
    t0 = spec["scenarios"][0]["path"][0][0]
    assert m["scenarios"][0]["path"][0][0] == int(pd.Timestamp(t0 + "Z").timestamp())
    out = build_position_html(m, str(tmp_path / "p.html"))
    page = Path(out).read_text(encoding="utf-8")
    assert "__DATA__" not in page and "LightweightCharts" in page and "Short BTC 47 600" in page
