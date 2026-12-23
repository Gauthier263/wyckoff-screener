"""Étude « aimant de liquidations » (23/12) : fonctions pures, hors ligne."""
import numpy as np
import pandas as pd
import pytest

from screener.htf.magnet_study import magnet_vs_mirror, near_edge, near_vs_far, p_near, peaks, skew, test_references as run_refs, wilson


def _h1(path):
    i = pd.date_range("2026-01-01", periods=len(path), freq="h", tz="UTC")
    c = np.array(path, float)
    return pd.DataFrame({"open": c, "high": c + .1, "low": c - .1, "close": c, "volume": 1.0}, index=i)


def test_near_edge():
    c = {"low": 110, "high": 120}
    assert near_edge(c, 100) == (110, 1) and near_edge(c, 130) == (120, -1) and near_edge(c, 115) is None


def test_mirror_is_symmetric():
    up, dn = _h1([100] * 5 + list(range(101, 121))), _h1([100] * 5 + list(range(99, 79, -1)))
    t = up.index[5]
    assert magnet_vs_mirror(up, t, 110)["amas_d_abord"] is True
    assert magnet_vs_mirror(dn, t, 110)["amas_d_abord"] is False
    assert magnet_vs_mirror(dn, t, 90)["amas_d_abord"] is True
    flat = magnet_vs_mirror(_h1([100] * 30), t, 110)
    assert flat["amas_d_abord"] is None and not flat["amas_touche"] and not flat["miroir_touche"]


def test_no_lookback_touch():
    """Un contact antérieur à la carte ne compte pas."""
    m = magnet_vs_mirror(_h1([100, 115, 100, 100, 100, 95, 90, 85]), "2026-01-01T04:00Z", 110)
    assert m["amas_d_abord"] is False and not m["amas_touche"]


def test_references_skip_hit_clusters():
    r = [{"asof": "2026-01-01T05:00:00Z", "kind": "x", "clusters": [
        {"low": 110, "high": 112, "side": "short", "status": "pending", "rank": 1},
        {"low": 104, "high": 105, "side": "short", "status": "hit"}]}]
    T = run_refs(_h1([100] * 5 + list(range(101, 121))), r)
    assert len(T) == 1 and T.iloc[0]["rang1"] and T.iloc[0]["amas_d_abord"]


def test_skew_and_wilson():
    m = {"grid": [95, 100, 105], "price": 100, "liq_short": [9, 9, 3], "liq_long": [1, 9, 9]}
    assert skew(m) == pytest.approx(0.5)
    lo, hi = wilson(19, 43)
    assert lo == pytest.approx(.304, abs=.005) and hi == pytest.approx(.589, abs=.005)


def test_near_vs_far():
    """Témoin de distance : la poche deux fois plus proche est touchée d'abord 2 fois sur 3 au hasard."""
    assert p_near(100 * np.exp(.02), 100 * np.exp(-.04), 100) == pytest.approx(2 / 3)
    up, dn = _h1([100] * 5 + list(range(101, 121))), _h1([100] * 5 + list(range(99, 79, -1)))
    m = near_vs_far(up, up.index[5], 100, 105, 85)
    assert m["near"] == 105 and m["proche_d_abord"] is True
    assert near_vs_far(dn, dn.index[5], 100, 105, 85)["proche_d_abord"] is False
    assert near_vs_far(up, up.index[5], 100, 115, 97)["proche_d_abord"] is False


def test_peaks_by_side():
    m = {"grid": [92, 97, 100, 103, 108], "price": 100, "liq_short": [9, 9, 9, 2, 5], "liq_long": [4, 1, 9, 9, 9]}
    assert peaks(m) == (108.0, 5.0, 92.0, 4.0)
    assert peaks({**m, "liq_long": [0] * 5}) is None
