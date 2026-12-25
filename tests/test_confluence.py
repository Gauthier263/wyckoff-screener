"""Tests synthétiques des détecteurs de confluence (screener/confluence.py)."""
import numpy as np
import pandas as pd
import pytest

from screener import confluence as C


def _df(rows, start="2026-12-01", freq="1h"):
    idx = pd.date_range(start, periods=len(rows), freq=freq, tz="UTC")
    o, h, l, c = zip(*rows)
    return pd.DataFrame({"open": o, "high": h, "low": l, "close": c,
                         "volume": [100.0] * len(rows)}, index=idx)


def _flat(n, p=100.0, w=1.0):
    return [(p, p + w, p - w, p)] * n


def test_fvg_bullish_unfilled_and_filled():
    rows = _flat(20) + [(100, 101, 99, 100.5), (101, 106, 100.8, 105.5), (105.5, 107, 103, 106)]
    df = _df(rows)
    gaps = C.fair_value_gaps(df)
    band = [g for g in gaps if "CE" not in g.label]
    assert len(band) == 1 and band[0].lo == 101 and band[0].hi == 103
    assert any(abs(g.lo - 102) < 1e-9 for g in gaps if "CE" in g.label)
    filled = _df(rows + [(106, 106, 100.5, 101)])
    assert not [g for g in C.fair_value_gaps(filled) if "CE" not in g.label]


def test_fvg_partly_retraced_keeps_only_intact_part():
    """25/12 : un FVG retracé en partie ne garde que sa partie intacte ; milieu touché = retiré."""
    rows = _flat(20) + [(100, 101, 99, 100.5), (101, 106, 100.8, 105.5), (105.5, 107, 103, 106)]
    # retracé jusqu'à 101,5 : il reste 101–101,5, le milieu (102) a été touché
    g = C.fair_value_gaps(_df(rows + [(106, 106, 101.5, 105)]))
    assert len(g) == 1 and (g[0].lo, g[0].hi) == (101, 101.5)
    assert g[0].meta["gap"] == (101, 103) and g[0].meta["cut"] == 101.5
    # retracé jusqu'à 102,5 : il reste 101–102,5, le milieu n'est pas touché
    g = C.fair_value_gaps(_df(rows + [(106, 106, 102.5, 105)]))
    assert [(x.lo, x.hi) for x in g] == [(101, 102.5), (102, 102)]
    # règle de l'étude du 17/12 : bornes d'origine
    g = C.fair_value_gaps(_df(rows + [(106, 106, 101.5, 105)]), partial=False)
    assert (g[0].lo, g[0].hi) == (101, 103)
    # miroir baissier (prix → 200 − prix) : il reste le haut du gap
    mir = [(200 - o, 200 - l, 200 - h, 200 - c) for o, h, l, c in rows + [(106, 106, 101.5, 105)]]
    g = C.fair_value_gaps(_df(mir))
    assert len(g) == 1 and (g[0].lo, g[0].hi) == (98.5, 99)


def test_schema_core_counts_each_source_once_and_at_one_price():
    """25/12 : ratios et bande d'une même jambe = une ligne ; le score = familles au même prix."""
    leg = {"leg": (None, 44468.0, None, 49588.0), "band": (0.5, 0.618), "ratios": (0.5, 0.618)}
    fib = [C.Level("fib", 46424, 47028, "retracement", dict(leg, ratio=None)),
           C.Level("fib", 46424, 46424, "Fib 0,618", dict(leg, ratio=0.618))]
    liq = C.Level("liq", 46133, 46148, "creux égaux 1h")
    c = C.schema_core(C.SchemaZone("A1", 46133, 46698), fib + [liq], 1331.0)
    assert c.score == 1 and len(c.levels) == 1          # deux familles dans la zone, jamais au même prix
    ob = C.Level("ob", 46500, 46600, "bullish order block 4h")
    c = C.schema_core(C.SchemaZone("A1", 46133, 46698), fib + [liq, ob], 1331.0)
    assert c.score == 2 and sorted(l.family for l in c.levels) == ["fib", "ob"]
    assert 46490 <= c.lo <= c.hi <= 46610


def test_order_block_bearish_then_invalidated():
    rows = _flat(20) + [(100, 103, 99.5, 102.5)] + [(102, 102, 96, 96.5), (96.5, 97, 94, 94.5)]
    obs = C.order_blocks(_df(rows))
    # 20/12 : zone = corps de la bougie (100–102,5), sans les mèches (99,5–103)
    assert any(o.lo == 100 and o.hi == 102.5 and "bearish order block" in o.label for o in obs)
    # invalidé par une clôture au-dessus du haut du corps (102,5), même sous le haut de la mèche (103)
    inv = C.order_blocks(_df(rows + [(95, 102.9, 95, 102.8)]))
    assert not any(o.lo == 100 and "bearish" in o.label for o in inv)


def test_order_block_bos_rule():
    """19/12 (règle ICT) : bougie baissière suivie d'une clôture qui casse le dernier sommet de
    pivot, à moins de 2 ATR de la bougie mais à plus de 1 ATR de sa clôture = bullish order block."""
    rows = (_flat(20, w=2) + [(100, 104, 99, 100)] + _flat(3, w=2)
            + [(100, 101, 97, 97.5)] + [(97.5, 104.8, 97.4, 104.5)] + _flat(2, 104.5, w=1))
    df = _df(rows)
    obs = [o for o in C.order_blocks(df) if o.lo == 97.5 and o.hi == 100]      # corps seul
    assert len(obs) == 1 and "bullish order block" in obs[0].label
    assert obs[0].meta["why"] == "cassure du sommet 104"
    assert not [o for o in C.order_blocks(df, bos=False) if o.lo == 97.5]
    # sans cassure du sommet (clôture 103,5 < 104) : pas d'order block
    low = rows[:-3] + [(97.5, 103.8, 97.4, 103.5)] + _flat(2, 103.5, w=1)
    assert not [o for o in C.order_blocks(_df(low)) if o.lo == 97.5]


def test_fib_levels_deep_and_shallow():
    """19/12 : profond 0,75 / 0,786 par défaut ; faible 0,5 / 0,618 sur hypothèse de signal fort."""
    lv = C.fib_levels(48767, 42507, "jambe")
    pts = {l.meta["ratio"]: l.lo for l in lv if l.meta["ratio"] is not None}
    assert set(pts) == {0.75, 0.786} and pts[0.75] == pytest.approx(42507 + 6260 * 0.75)
    band = [l for l in lv if l.meta["ratio"] is None][0]
    assert band.label.startswith("retracement profond 0,75–0,786") and band.hi == pytest.approx(42507 + 6260 * 0.786)
    sh = C.fib_levels(48767, 42507, "jambe", mode="shallow")
    assert {l.meta["ratio"] for l in sh} == {0.5, 0.618, None}
    assert [l for l in sh if l.meta["ratio"] is None][0].label.startswith("retracement faible 0,5–0,618")
    study = C.fib_levels(48767, 42507, "jambe", ratios=C.FIB_STUDY, band=(0.618, 0.786))
    assert len(study) == 5 and [l for l in study if l.meta["ratio"] is None][0].lo == pytest.approx(42507 + 6260 * 0.618)


def test_ema_levels_default_50_only():
    rows = _flat(60)
    df = _df(rows)
    lv = C.ema_levels({"4h": df, "8h": df, "1d": df, "1w": df})
    assert sorted(l.label for l in lv) == ["EMA 50 1d", "EMA 50 1w", "EMA 50 4h"]
    assert len(C.ema_levels({"4h": df}, periods=(20, 50))) == 2


def test_liquidity_pool_equal_highs_unswept():
    rows = _flat(10)
    rows += [(100, 105, 99, 101)] + _flat(6) + [(100, 105.05, 99, 101)] + _flat(6)
    pools = C.liquidity_pools(_df(rows), lookback=100, swing=3, tol_atr=0.5)
    assert any("sommets égaux" in p.label and p.lo == 105 and p.hi == 105.05 for p in pools)
    swept = C.liquidity_pools(_df(rows + [(101, 107, 100, 106)] + _flat(4, 106)),
                              lookback=100, swing=3, tol_atr=0.5)
    assert not any("sommets égaux" in p.label and p.lo == 105 for p in swept)


def test_volume_profile_poc_on_heavy_price():
    rows = _flat(10, 100, 0.5) + _flat(2, 110, 0.5)
    df = _df(rows)
    df.loc[df.index[:10], "volume"] = 1000.0
    poc = [l for l in C.volume_profile(df, bins=20) if l.label.startswith("POC")][0]
    assert 99 <= poc.mid <= 101


def test_anchored_vwap_naive_anchor():
    df = _df(_flat(5, 100) + _flat(5, 200))
    v = C.anchored_vwap(df, df.index[5].tz_localize(None))[0]
    assert v.lo == pytest.approx(200)


def test_zones_core_and_stop():
    lv = [C.Level("wyckoff", 46185, 46880, "zone"), C.Level("ema", 46543, 46543, "EMA"),
          C.Level("ob", 46600, 47301, "OB"), C.Level("fib", 46376, 46376, "0.618"),
          C.Level("ema", 44000, 44000, "loin")]
    zs = C.zones(lv, atr=1500, lo=43000, hi=48000, min_score=3)
    assert len(zs) == 1
    z = zs[0]
    assert z.score == 4 and 46400 <= z.lo <= z.hi <= 46900
    assert C.stop_beyond(z, "short", 1500) == pytest.approx(47301 + 750)
    pool = C.Level("liq", 47500, 47520, "sommets égaux")
    assert C.stop_beyond(z, "short", 1500, pools=[pool]) == pytest.approx(47520 + 750)


def test_mss_after_sweep_short():
    rows = [(100, 101, 99, 100), (100, 102, 99.5, 101), (101, 101.5, 98, 98.5),   # creux 98
            (98.5, 103, 98.4, 102.5), (102.5, 106, 102, 105),                       # balayage de 104
            (105, 105.5, 100, 100.5), (100.5, 101, 97, 97.5)]                       # clôture < 98
    df = _df(rows)
    r = C.mss_after_sweep(df, 104, "short", swing=1)
    assert r is not None and r["extreme"] == 106 and r["mss_level"] == 98
    assert r["mss_ts"] == df.index[6]
    assert C.mss_after_sweep(df.iloc[:6], 104, "short", swing=1) is None


def test_levels_carry_drawing_meta():
    """Chaque niveau garde de quoi être retracé sur le graphe (18/12)."""
    rows = _flat(20) + [(100, 103, 99.5, 102.5)] + [(102, 102, 96, 96.5), (96.5, 97, 94, 94.5)]
    df = _df(rows)
    ob = [o for o in C.order_blocks(df) if "bearish" in o.label][0]
    assert ob.meta["t"] == df.index[20]
    fib = C.fib_levels(110, 100, "jambe", t_start=df.index[0], t_end=df.index[5])
    assert fib[0].meta["leg"] == (df.index[0], 110.0, df.index[5], 100.0) and fib[0].meta["ratio"] == 0.75
    ema = C.ema_levels({"1h": df}, periods=(5,))[0]
    assert len(ema.meta["curve"]) == len(df) and ema.meta["period"] == 5
    vw = C.anchored_vwap(df, df.index[3])[0]
    assert vw.meta["anchor"] == df.index[3] and len(vw.meta["curve"]) == len(df) - 3


# --------------------------------------------------------------------------- #
# Cœurs par scénario (21/12) : le schéma trace la zone, la confluence la resserre
# --------------------------------------------------------------------------- #
def test_schema_zones_and_window():
    from screener.confluence import zone_retest, zone_retracement, path_window
    z = zone_retest("D1", 46148, 45649, "LPSY léger sous la borne cassée")
    assert (z.lo, z.hi) == (45649, 46148)
    # LPSY profond : retracement 0,618–0,786 de 47 478 → 45 391, plafonné sous le dernier sommet
    z2 = zone_retracement("D2", 47478, 45391, cap=46900)
    assert round(z2.lo) == round(45391 + 0.618 * 2087) and z2.hi == 46900
    # LPS profond (jambe creux → sommet) : plancher au-dessus du dernier creux
    z3 = zone_retracement("A2", 43818, 47478, cap=44700)
    assert z3.lo == 44700 and round(z3.hi) == round(47478 - 0.618 * 3660)
    # fenêtre : bougies où le trajet est dans la zone (première visite), ± 1
    pts = [[2, 46000], [4, 46400], [6, 45200]]
    assert path_window(pts, 45500, 46100, 46500) == (2, 5)
    # trajet qui n'y entre pas : la bougie la plus proche ± 1
    assert path_window([[3, 45000]], 45500, 46100, 46500) == (1, 2)


def test_schema_core_ignores_confluence_outside_zone():
    from screener.confluence import Level, SchemaZone, schema_core
    atr = 1000.0
    z = SchemaZone("D1", 46000, 46500)
    inside = [Level("ob", 46300, 46450, "bearish order block 4h"),
              Level("fib", 46380, 46380, "Fib 0,786"),
              Level("fvg", 46350, 46600, "FVG baissier 1h")]          # coupé à 46 500
    outside = [Level("liq", 46550, 46600, "sommets égaux 1h"),       # 50 points au-dessus : ignoré
               Level("vp", 48000, 48100, "POC de la plage"),          # à plus d'un ATR : hors voisinage
               Level("ema", 46400, 46400, "EMA 50 4h")]              # famille non admise
    c = schema_core(z, inside + outside, atr)
    assert c.score == 3 and set(c.families) == {"ob", "fib", "fvg"}
    assert 46350 <= c.lo <= c.hi <= 46450 and c.zone is z
    assert 46350 <= c.order <= 46450
    labels = [l.label for l in c.ignored]
    assert "sommets égaux 1h" in labels and "POC de la plage" not in labels and "EMA 50 4h" not in labels
    # un order block qui ne touche pas la zone n'est pas élargi pour la toucher (les lignes, si)
    c2 = schema_core(z, [Level("ob", 46520, 46700, "OB voisin")], atr)
    assert c2.score == 0 and (c2.lo, c2.hi) == (46000, 46500)          # pas de confluence : la zone entière
