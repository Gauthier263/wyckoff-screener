"""Tests synthétiques du module `positioning` (lecture des ratios long/short).

Chaque test isole un fait mesuré dans `research/ls_top_traders.md` :
  - la part nette longue borne et symétrise le ratio ;
  - l'encombrement se lit en percentile glissant, pas en pourcentage absolu
    (un ratio 2,0 est « encombré » dans un régime à 1,0 et banal dans un régime à 3,0) ;
  - la variation corrigée du prix retire l'effet miroir (ratio fabriqué = −5 × prix) ;
  - le tell n'est déclaré fiable que dans une plage.
"""
import numpy as np
import pandas as pd

from screener.positioning import (crowding, net_exposure, net_share,
                                  price_adjusted_change, range_gate, read_positioning)


def _bars(n, close):
    idx = pd.date_range("2026-01-01", periods=n, freq="1h", tz="UTC")
    c = pd.Series(close, index=idx, dtype=float)
    return pd.DataFrame({"open": c, "high": c * 1.002, "low": c * 0.998, "close": c}, index=idx)


def test_net_share_borne_et_symetrique():
    assert net_share(1.0) == 0.0
    assert net_share(2.0) == -net_share(0.5)          # 2 et 1/2 symétriques autour de 1
    assert -1.0 < net_share(0.01) < net_share(100.0) < 1.0


def test_net_exposure_suit_oi_a_ratio_constant():
    idx = pd.date_range("2026-01-01", periods=5, freq="1h", tz="UTC")
    r = pd.Series(3.0, index=idx)                      # part nette = 0.5
    oi = pd.Series([100.0, 200.0, 200.0, 100.0, 50.0], index=idx)
    ne = net_exposure(r, oi)
    assert np.allclose(ne.values, oi.values * 0.5)     # ratio figé, l'exposition suit l'OI


def test_crowding_est_relatif_au_regime():
    """Le même ratio 2,0 : encombré après un régime bas, banal après un régime haut."""
    n = 400
    idx = pd.date_range("2026-01-01", periods=n, freq="1h", tz="UTC")
    bas = pd.Series(np.r_[np.full(n - 1, 1.0), 2.0], index=idx)
    haut = pd.Series(np.r_[np.full(n - 1, 3.0), 2.0], index=idx)
    assert crowding(bas, win=200).iloc[-1] > 0.9
    assert crowding(haut, win=200).iloc[-1] < 0.1


def test_price_adjusted_retire_le_miroir():
    """Ratio = exactement −5 × prix : le résidu doit s'annuler, la variation brute non."""
    n = 600
    rng = np.random.default_rng(0)
    lp = np.cumsum(rng.normal(0, 0.004, n))
    df = _bars(n, 100 * np.exp(lp))
    ratio = pd.Series(np.exp(-5.0 * lp), index=df.index)
    pa = price_adjusted_change(ratio, df["close"], bars=24, win=200, lag=24)
    tail = pa.dropna()
    assert abs(tail["chg"]).mean() > 0.01               # la variation brute bouge
    assert abs(tail["res"]).mean() < 1e-6               # le résidu est nul
    assert abs(tail["beta"].mean() + 5.0) < 0.05        # β retrouvé


def test_price_adjusted_garde_le_signal_propre():
    """Un sursaut du ratio qui ne doit rien au prix ressort dans le résidu."""
    n = 600
    rng = np.random.default_rng(1)
    lp = np.cumsum(rng.normal(0, 0.004, n))
    df = _bars(n, 100 * np.exp(lp))
    lr = -5.0 * lp
    lr[-1] += 0.5                                       # choc propre à la dernière barre
    pa = price_adjusted_change(pd.Series(np.exp(lr), index=df.index), df["close"],
                               bars=24, win=200, lag=24)
    assert pa["res"].iloc[-1] > 0.4
    assert pa["res_p"].iloc[-1] > 0.95


def test_range_gate_detecte_la_plage():
    plat = _bars(300, np.r_[np.full(200, 100.0), 100 + np.sin(np.arange(100) / 5)])
    tendance = _bars(300, 100 * np.exp(np.linspace(0, 0.5, 300)))
    assert bool(range_gate(plat, win=120)["in_range"].iloc[-1]) is True
    assert bool(range_gate(tendance, win=120)["in_range"].iloc[-1]) is False


def test_read_positioning_fiable_seulement_en_plage():
    n = 700
    rng = np.random.default_rng(2)
    plat = _bars(n, 100 + rng.normal(0, 0.2, n))
    lr = np.cumsum(rng.normal(0, 0.01, n)); lr[-1] += 1.0   # excès d'achat en fin de série
    ratio = pd.Series(np.exp(lr), index=plat.index)
    r = read_positioning(plat, ratio)
    assert r["regime"] == "plage"
    assert r["tell"] == "exces_achat" and r["fiable"] is True
    assert "comptes se sont allongés" in r["verdict"]

    hausse = _bars(n, 100 * np.exp(np.linspace(0, 0.6, n)))
    r2 = read_positioning(hausse, pd.Series(np.exp(lr), index=hausse.index))
    assert r2["regime"] == "hors plage"
    assert r2["fiable"] is False and "rien d'exploitable" in r2["verdict"]


def test_read_positioning_sans_donnee():
    df = _bars(50, np.full(50, 100.0))
    r = read_positioning(df, None)
    assert r["tell"] is None and "indisponible" in r["verdict"]
