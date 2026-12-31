"""Choix de l'unité de temps, contrôle des voisines et vue 12h de la page (29/12)."""
import numpy as np
import pandas as pd

from screener import units as U
from screener.features import add_features
from screener.interactive import build_model, structure_view, units_html


def _bars(n, freq="4h", start="2026-11-01", amp=4000.0, period=60, seed=1):
    rng = np.random.default_rng(seed)
    idx = pd.date_range(start, periods=n, freq=freq, tz="UTC")
    mid = 47000 + amp * np.sin(np.arange(n) * 2 * np.pi / period)
    o = mid + rng.normal(0, 60, n)
    c = np.append(o[1:], mid[-1])
    w = rng.uniform(60, 220, n)
    return pd.DataFrame(dict(open=o, high=np.maximum(o, c) + w, low=np.minimum(o, c) - w, close=c,
                             volume=rng.uniform(800, 1500, n)), index=idx)


def test_resample_aligned_on_midnight_utc():
    h4 = _bars(60)
    big = U.resample(h4, "12h")
    assert set(big.index.hour) == {0, 12}
    a = h4.iloc[:3]
    assert big.iloc[0]["high"] == a["high"].max() and big.iloc[0]["low"] == a["low"].min()
    assert big.iloc[0]["open"] == a["open"].iloc[0] and big.iloc[0]["close"] == a["close"].iloc[-1]
    assert abs(big.iloc[0]["volume"] - a["volume"].sum()) < 1e-9


def test_unit_grows_with_the_age_of_the_range():
    """La même plage passe à une unité plus haute en vieillissant (4h → 12h en décembre 2026)."""
    h4 = _bars(400)
    start = h4.index[200]
    fr = U.frames_from(None, h4)
    young, _ = U.check_units(fr, start, h4.index[250])
    old, rows = U.check_units(fr, start, h4.index[360])
    order = list(U.UNITS)
    assert order.index(old.tf) > order.index(young.tf)
    by = {r["tf"]: r for r in rows}
    assert by[old.tf]["role"] == "structure"
    assert by["4h"]["role"] == "déclencheur"
    assert "1h" not in by                       # sans bougies 1h : omise, pas inventée


def test_disagreement_lists_opposite_readings():
    rows = [dict(tf="4h", scan={"distribution": [40]}), dict(tf="8h", scan={"accumulation": [50, 60]}),
            dict(tf="12h", scan={"distribution": [25], "accumulation": [60]})]
    assert U.disagreement(rows, "distribution") == ["8h", "12h"]
    assert U.disagreement(rows, "accumulation") == ["4h", "12h"]


def test_structure_view_keeps_the_4h_axis():
    df = add_features(_bars(100))
    T = lambda ts: int(ts.timestamp())
    view, big = structure_view(df, "12h", T, 4 * 3600)
    assert view["n"] == 3 and len(view["bars"]) == len(big) == 34
    assert view["bars"][-1]["n"] == 1                              # bougie en cours : une seule bougie 4h
    base = {T(t) for t in df.index}
    assert all(b["time"] in base for b in view["bars"])            # aucun temps nouveau sur l'axe
    assert structure_view(df, "6h", T, 4 * 3600) is None           # 6h n'est pas un multiple de 4h
    assert structure_view(df, "4h", T, 4 * 3600) is None


def test_event_measured_on_the_structure_bar():
    df = add_features(_bars(150))
    big = add_features(U.resample(df[["open", "high", "low", "close", "volume"]], "12h"))
    t0 = big.index[40]                                             # hiver : 0h UTC = 1h à Paris
    when = (t0 + pd.Timedelta(hours=1)).strftime("%d/%m %H:%M")
    notes = dict(structure_tf="12h", bias="distribution", text="[[events]]\n[[unites]]", events=[
        dict(id="BC", name="BC", time=when, where="high", tf="12h", verdict="ambigu"),
        dict(id="T1", name="T1", time=when, where="high", verdict="ambigu")],
        units=[dict(tf="12h", bars=49, height_atr=7.7, atr=1337, role="structure", scan={"accumulation": [50]})])
    m = build_model("BTC/USDT", "4h", df, notes=notes)
    ev = {e["id"]: e for e in m["events"]}
    assert ev["BC"]["price"] == big.loc[t0, "high"] and ev["BC"]["tf"] == "12h"
    assert ev["BC"]["vol_ratio"] == round(float(big.loc[t0, "vol_ratio"]), 2)
    assert ev["T1"]["tf"] == "" and ev["T1"]["price"] == df.loc[t0, "high"]
    assert m["sview"]["tf"] == "12h" and m["timeframe"] == "4h"    # code d'alertes : toujours en 4h
    assert "accumulation (50)" in m["text_html"] and "v-amb" in units_html(notes)


def test_no_structure_unit_keeps_the_page_unchanged():
    df = add_features(_bars(120))
    assert build_model("BTC/USDT", "4h", df, notes=dict(text="x"))["sview"] is None


def test_double_reading_splits_structure_and_local():
    from screener.interactive import double_html
    ev = [dict(id="H1", name="ST", tf="12h", label="", alt={"D": "ST"}), dict(id="T9", name="T9", tf="", label="", alt={"D": "SOW"})]
    h = double_html(ev, {})
    assert "ST 12h" in h and "événements locaux (1)" in h and h.index("ST 12h") < h.index("T9")
    assert "événements locaux" not in double_html(ev[1:], {})      # sans unité de structure : un seul tableau


def test_wide_bars_never_use_a_stale_position():
    """31/12 : les bougies 12h hors du cadre gardaient leur ancienne abscisse et s'affichaient à droite du cours."""
    import inspect
    from screener import interactive
    src = inspect.getsource(interactive)
    body = src[src.index("class WideBars"):src.index("bigC = chart.addCustomSeries")]
    assert "spanX(b.x" not in body and "v.x + (b.time - v.time) * d.barSpacing" in body
