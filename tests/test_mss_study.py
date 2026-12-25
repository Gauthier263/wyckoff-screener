"""Tests synthétiques de l'étude MSS (screener/htf/mss_study.py)."""
import numpy as np
import pandas as pd

from screener.htf import mss_study as M


def _h1(closes, start="2026-01-01", wick=0.2):
    c = np.asarray(closes, float)
    o = np.r_[c[0], c[:-1]]
    idx = pd.date_range(start, periods=len(c), freq="1h", tz="UTC")
    return pd.DataFrame({"open": o, "high": np.maximum(o, c) + wick,
                         "low": np.minimum(o, c) - wick, "close": c, "volume": 1.0}, index=idx)


def _path(*pts, step=5):
    out = [pts[0]]
    for a, b in zip(pts[:-1], pts[1:]):
        out += list(np.linspace(a, b, step + 1)[1:])
    return out


# baisse (sommets et creux décroissants), puis clôture au-dessus du dernier sommet
DOWN_UP = _path(100, 90, 95, 80, 86, 70, 90, 84, 100)


def test_mss_then_bos():
    ev = M.structure_breaks(_h1(DOWN_UP), k=2)
    up = ev[ev["side"] == 1].iloc[0]
    assert up["kind"] == "MSS" and abs(up["level"] - 86.2) < 1e-9
    assert abs(up["extreme"] - 69.8) < 1e-9            # invalidation = creux de la jambe
    nxt = ev[ev["i"] > up["i"]].iloc[0]
    assert (nxt["side"], nxt["kind"]) == (1, "BOS")


def test_symmetric_and_no_lookahead():
    a = M.structure_breaks(_h1(DOWN_UP), k=2)
    b = M.structure_breaks(_h1([200 - x for x in DOWN_UP]), k=2)
    assert list(a["i"]) == list(b["i"]) and list(a["side"]) == list(-b["side"])
    df = _h1(DOWN_UP)
    for n in range(12, len(df)):                         # couper le futur ne change pas le passé
        cut = M.structure_breaks(df.iloc[:n], k=2)
        pd.testing.assert_frame_equal(cut, a[a["i"] < n].reset_index(drop=True), check_dtype=False)


def test_wick_is_not_a_break():
    df = _h1(_path(100, 90, 95, 80, 86, 70, 85.5, 75))
    df.iloc[30, df.columns.get_loc("high")] = 95         # mèche au-dessus de 86,2, clôture dessous
    ev = M.structure_breaks(df, k=2)
    assert not (ev["side"] == 1).any()


def test_first_hit_order():
    hi, lo = np.array([11, 12, 13.0]), np.array([9.5, 9, 8.0])
    assert M.first_hit(hi, lo, 0, 1, stop=8.5, target=12) == 1
    assert M.first_hit(hi, lo, 0, 1, stop=9, target=12) == -1      # même bougie = stop
    assert M.first_hit(hi, lo, 0, -1, stop=20, target=8) == 1
    assert M.first_hit(hi, lo, 0, 1, stop=1, target=99) == 0


def test_second_close_and_reclaim():
    rng = np.random.default_rng(0)
    base = list(100 + np.cumsum(rng.normal(0, .3, 60)))
    base = [x - base[-1] + 100 for x in base]
    lost = M.study(_h1(base + DOWN_UP[:31] + [84] * 40), 1, k=2)     # cassure puis clôture dessous
    held = M.study(_h1(base + DOWN_UP + [100] * 40), 1, k=2)
    # la bougie de cassure (indice 30 du tracé) clôt à 90 ; la suivante décide
    a, b = lost[lost["side"] == 1].iloc[-1], held[held["side"] == 1].iloc[-1]
    assert a["rep30"] == 1 and b["hold1"] == 1


def test_resample_offsets_and_wait_close():
    h1 = _h1(np.arange(24 * 6, dtype=float) + 100)
    d0, d5 = M.resample(h1, 24), M.resample(h1, 24, 5)
    assert set(d0["end"].dt.hour) == {0} and set(d5["end"].dt.hour) == {5}
    assert (d5["high"] - d5["low"]).round(6).nunique() == 1       # aucune journée incomplète
    rng = np.random.default_rng(3)
    h1 = _h1(100 + np.cumsum(rng.normal(0, 1, 6000)) * .05)
    w = M.wait_close(h1, 4, 24)
    assert set(w["shift"]) == {0, 4, 8, 12, 16, 20}
    assert w["wait"].between(0, 5).all()
    done = w["end"] + pd.to_timedelta(w["wait"] * 4, unit="h")
    assert (done.dt.hour == w["shift"]).all()


def test_random_market_gives_no_edge():
    rng = np.random.default_rng(7)
    h1 = _h1(1000 + np.cumsum(rng.normal(0, 1, 40000)) * .1, wick=.02)
    d = M.study(h1, 4)
    for m in (0, 1):                                      # attendre ne crée pas d'espérance
        assert abs(d[f"r1_{m}"].mean()) < .15
    assert abs(d["rep6"].mean() - d["ctl6"].mean()) < .08  # le témoin distance est calibré
