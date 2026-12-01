"""Tests synthétiques du détecteur de builds d'OI et de son backtest (hors-ligne)."""
import numpy as np
import pandas as pd
import pytest

from screener.oi_build import (BuildParams, add_oi_features, armed_mask, bias_of,
                               detect_builds)
from screener.oi_backtest import TradeParams, backtest, stats
from screener.oi_scan import calibrate, last_closed, oi_state, read_state


def frame(n=400, tf="1h", oi_path=None, close_path=None, vol=1000.0,
          funding=0.0001, seed=0) -> pd.DataFrame:
    """DataFrame synthétique minimal : prix bruité autour d'un chemin, OI imposé."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2024-01-01", periods=n, freq=tf, tz="UTC")
    close = np.asarray(close_path, dtype=float) if close_path is not None else \
        100.0 + np.cumsum(rng.normal(0, 0.3, n))
    oi = np.asarray(oi_path, dtype=float) if oi_path is not None else \
        np.full(n, 1000.0) + np.cumsum(rng.normal(0, 1.0, n))
    df = pd.DataFrame({
        "open": close - 0.1, "high": close + 0.5, "low": close - 0.5, "close": close,
        "volume": np.full(n, vol), "quote_volume": np.full(n, vol) * close,
        "trades": np.full(n, 100.0), "taker_buy": np.full(n, vol / 2),
        "delta_perp": np.zeros(n),
        "oi_open": np.r_[oi[0], oi[:-1]], "oi_high": oi + 1, "oi_low": oi - 1, "oi": oi,
        "oi_usd": oi * close, "tt_pos_ls": np.full(n, 1.5), "crowd_acc_ls": np.full(n, 2.0),
        "taker_ls": np.full(n, 1.0), "funding": np.full(n, funding),
    }, index=idx)
    return df


# ── features ────────────────────────────────────────────────────────────────────
def test_build_et_persistance_mesurent_la_sequence():
    """ΔOI sur la fenêtre et part de bougies d'OI haussières."""
    n, N = 300, 12
    oi = np.full(n, 1000.0)
    oi[-N:] = 1000.0 * (1.0 + np.linspace(0.002, 0.03, N))   # build monotone de +3 %
    f = add_oi_features(frame(n, oi_path=oi), BuildParams(n=N))
    assert f["build"].iloc[-1] == pytest.approx(0.03, abs=1e-3)
    assert f["up_frac"].iloc[-1] == 1.0                      # toutes les bougies d'OI montent
    assert f["giveback"].iloc[-1] == pytest.approx(0.0, abs=1e-9)


def test_giveback_distingue_empilement_et_churn():
    """Une build « tenue » rend ~0 % du flux ; une build churnée en rend ~la moitié."""
    n, N = 300, 12
    tenue = np.full(n, 1000.0); tenue[-N:] = np.linspace(1001, 1030, N)
    churn = np.full(n, 1000.0)
    churn[-N:] = 1000 + np.array([10, -8, 12, -9, 11, -7, 13, -10, 12, -8, 14, 30])
    g_t = add_oi_features(frame(n, oi_path=tenue), BuildParams(n=N))["giveback"].iloc[-1]
    g_c = add_oi_features(frame(n, oi_path=churn), BuildParams(n=N))["giveback"].iloc[-1]
    assert g_t < 0.05
    assert g_c > 0.30
    assert g_c > g_t


def test_etroitesse_de_zone_distingue_coil_et_tendance():
    n, N = 400, 12
    plat = np.r_[100 + np.cumsum(np.random.default_rng(1).normal(0, 0.3, n - N)),
                 np.full(N, 100.0)]                          # 12 dernières barres figées
    tend = 100 + np.arange(n) * 0.5                          # tendance franche
    bp = BuildParams(n=N)
    t_plat = add_oi_features(frame(n, close_path=plat), bp)["tight"].iloc[-1]
    t_tend = add_oi_features(frame(n, close_path=tend), bp)["tight"].iloc[-1]
    assert t_plat < t_tend


def test_oi_state_classifie_build_neutre_repli():
    n, N = 300, 12
    bp = BuildParams(n=N, build_min=0.01, up_min=0.55)
    up = np.full(n, 1000.0); up[-N:] = np.linspace(1002, 1030, N)
    dn = np.full(n, 1000.0); dn[-N:] = np.linspace(998, 970, N)
    flat = np.full(n, 1000.0)
    for path, attendu in ((up, "build"), (dn, "repli"), (flat, "neutre")):
        f = add_oi_features(frame(n, oi_path=path), bp)
        assert oi_state(f, bp).iloc[-1] == attendu


# ── armement et direction ───────────────────────────────────────────────────────
def _coil_frame(n=400, N=12, build_pct=0.03, funding=0.0001, pos="haute", vol=1000.0):
    """Coil serré + build d'OI, clôture placée haut ou bas dans la zone."""
    rng = np.random.default_rng(3)
    close = 100 + np.cumsum(rng.normal(0, 0.8, n))           # ATR lent élevé en amont
    base = close[n - N - 1]
    close[-N:] = base + np.linspace(0, 0.1 if pos == "haute" else -0.1, N)
    oi = np.full(n, 1000.0)
    oi[-N:] = 1000.0 * (1.0 + np.linspace(build_pct / N, build_pct, N))
    df = frame(n, oi_path=oi, close_path=close, funding=funding, vol=vol)
    df.loc[df.index[-N:], ["high", "low"]] = np.c_[close[-N:] + 0.05, close[-N:] - 0.05]
    return df


def test_armement_exige_zone_etroite_et_build():
    N = 12
    bp = BuildParams(n=N, tight_max=2.0, build_min=0.01, up_min=0.55)
    assert armed_mask(add_oi_features(_coil_frame(N=N), bp), bp).iloc[-1]
    # sans build d'OI → pas armé
    flat = _coil_frame(N=N, build_pct=0.0)
    assert not armed_mask(add_oi_features(flat, bp), bp).iloc[-1]


def test_armement_rejette_le_volume_anemique():
    """Une dérive d'OI à volume anémique (week-end) n'est pas une campagne."""
    N = 12
    bp = BuildParams(n=N, tight_max=2.0, build_min=0.01, up_min=0.55, rvol_min=0.8)
    df = _coil_frame(N=N)
    df.loc[df.index[-N:], "volume"] = 10.0                   # 1 % de la médiane
    assert not armed_mask(add_oi_features(df, bp), bp).iloc[-1]


def test_biais_suit_la_position_dans_la_zone():
    N = 12
    bp = BuildParams(n=N)
    assert bias_of(add_oi_features(_coil_frame(N=N, pos="haute"), bp), bp).iloc[-1] == 1
    assert bias_of(add_oi_features(_coil_frame(N=N, pos="basse"), bp), bp).iloc[-1] == -1


def test_veto_d_encombrement_annule_le_biais():
    """Funding au plus haut de sa fenêtre → on ne suit pas le camp long."""
    N = 12
    bp = BuildParams(n=N, fund_veto_hi=0.7, fund_veto_lo=0.3, fund_p_win=100)
    df = _coil_frame(N=N, pos="haute")
    df.loc[df.index[-5:], "funding"] = 0.01                  # funding extrême récent
    f = add_oi_features(df, bp)
    assert f["fund_p"].iloc[-1] > 0.7
    assert bias_of(f, bp).iloc[-1] == 0
    # sans veto, le biais reste haussier
    assert bias_of(f, BuildParams(n=N, fund_p_win=100)).iloc[-1] == 1


def test_detect_builds_deduplique_la_sequence():
    """Une même séquence armée sur plusieurs barres ne compte qu'une fois."""
    N = 12
    bp = BuildParams(n=N, tight_max=2.0, build_min=0.01, up_min=0.55)
    n = 400
    oi = np.full(n, 1000.0)
    # pente telle que CHAQUE fenêtre de 12 barres porte ≥ 1 % de ΔOI (le seuil d'armement)
    oi[200:] = 1000.0 * (1.0 + np.linspace(0.002, 0.40, n - 200))
    rng = np.random.default_rng(5)
    close = 100 + np.cumsum(rng.normal(0, 0.8, n))
    close[200:] = close[199] + rng.normal(0, 0.05, n - 200)
    df = frame(n, oi_path=oi, close_path=close)
    df.loc[df.index[200:], ["high", "low"]] = np.c_[close[200:] + 0.05, close[200:] - 0.05]
    builds = detect_builds(add_oi_features(df, bp), bp)
    gaps = np.diff([b.i for b in builds])
    assert len(builds) >= 1
    assert (gaps >= N).all()                                 # jamais deux builds à < n barres


# ── absence de lookahead : LE test qui compte ───────────────────────────────────
@pytest.mark.parametrize("col", ["tight", "build", "build_z", "up_frac", "giveback",
                                 "pos", "rvol", "fund_p", "oi_hh", "agg"])
def test_features_causales_aucun_lookahead(col):
    """La valeur d'une feature à la barre t ne doit pas bouger quand on ajoute des barres."""
    bp = BuildParams(n=12, fund_p_win=100)
    rng = np.random.default_rng(7)
    n = 400
    df = frame(n, oi_path=1000 + np.cumsum(rng.normal(0, 2.0, n)),
               close_path=100 + np.cumsum(rng.normal(0, 0.5, n)))
    df.loc[:, "funding"] = rng.normal(1e-4, 5e-5, n)
    df.loc[:, "delta_perp"] = rng.normal(0, 50, n)
    k = 300
    plein = add_oi_features(df, bp)[col].iloc[k]
    tronque = add_oi_features(df.iloc[: k + 1], bp)[col].iloc[k]
    if np.isnan(plein) and np.isnan(tronque):
        return
    assert plein == pytest.approx(tronque, rel=1e-9, nan_ok=True)


def test_armement_causal_aucun_lookahead():
    bp = BuildParams(n=12, tight_max=2.0, build_min=0.01, up_min=0.55)
    rng = np.random.default_rng(11)
    n = 400
    df = frame(n, oi_path=1000 + np.cumsum(rng.normal(0, 2.0, n)),
               close_path=100 + np.cumsum(rng.normal(0, 0.5, n)))
    k = 300
    plein = bool(armed_mask(add_oi_features(df, bp), bp).iloc[k])
    tronque = bool(armed_mask(add_oi_features(df.iloc[: k + 1], bp), bp).iloc[k])
    assert plein == tronque


# ── backtest ────────────────────────────────────────────────────────────────────
def _scenario(move: float, N=12, n=400):
    """Coil armé en fin de fenêtre, puis mouvement imposé sur les barres suivantes."""
    df = _coil_frame(n=n - 40, N=N, pos="haute")
    last = float(df["close"].iloc[-1])
    idx = pd.date_range(df.index[-1] + pd.Timedelta(hours=1), periods=40, freq="1h", tz="UTC")
    path = last * (1.0 + np.linspace(0, move, 40))
    tail = pd.DataFrame({c: np.full(40, df[c].iloc[-1]) for c in df.columns}, index=idx)
    tail["close"] = path
    tail["open"] = np.r_[last, path[:-1]]
    tail["high"] = np.maximum(tail["open"], path) * 1.0005
    tail["low"] = np.minimum(tail["open"], path) * 0.9995
    tail["oi"] = df["oi"].iloc[-1] * (1 + np.linspace(0, 0.01, 40))
    tail["oi_open"] = np.r_[df["oi"].iloc[-1], tail["oi"].values[:-1]]
    return pd.concat([df, tail])


def test_backtest_gagne_sur_un_mouvement_favorable():
    N = 12
    bp = BuildParams(n=N, tight_max=2.0, build_min=0.01, up_min=0.55)
    feat = add_oi_features(_scenario(+0.05, N=N), bp)
    t = backtest(feat, bp, TradeParams(entry_mode="now", stop_frac=0.6, rr=2.0,
                                       max_hold=30, fee=0.0))
    assert len(t) == 1 and t[0].direction == "long" and t[0].outcome == "win"
    assert t[0].r == pytest.approx(2.0, abs=1e-6)


def test_backtest_perd_sur_un_mouvement_adverse():
    N = 12
    bp = BuildParams(n=N, tight_max=2.0, build_min=0.01, up_min=0.55)
    feat = add_oi_features(_scenario(-0.05, N=N), bp)
    t = backtest(feat, bp, TradeParams(entry_mode="now", stop_frac=0.6, rr=2.0,
                                       max_hold=30, fee=0.0))
    assert len(t) == 1 and t[0].outcome == "loss"
    assert t[0].r == pytest.approx(-1.0, abs=1e-6)


def test_les_frais_degradent_le_resultat():
    N = 12
    bp = BuildParams(n=N, tight_max=2.0, build_min=0.01, up_min=0.55)
    feat = add_oi_features(_scenario(+0.05, N=N), bp)
    base = TradeParams(entry_mode="now", stop_frac=0.6, rr=2.0, max_hold=30, fee=0.0)
    avec = TradeParams(entry_mode="now", stop_frac=0.6, rr=2.0, max_hold=30, fee=0.001)
    r0 = backtest(feat, bp, base)[0].r
    r1 = backtest(feat, bp, avec)[0].r
    assert r1 < r0


def test_stats_vide_ne_plante_pas():
    assert stats([]) == {"n": 0}


# ── scan ────────────────────────────────────────────────────────────────────────
def test_last_closed_exclut_la_barre_en_cours():
    idx = pd.date_range("2024-01-01", periods=5, freq="1h", tz="UTC")
    f = pd.DataFrame({"close": 1.0}, index=idx)
    # maintenant = 30 min après l'ouverture de la dernière barre → elle est en cours
    assert last_closed(f, "1h", now=idx[-1] + pd.Timedelta(minutes=30)) == -2
    # maintenant = après sa clôture → elle compte
    assert last_closed(f, "1h", now=idx[-1] + pd.Timedelta(minutes=61)) == -1


def test_calibration_et_lecture_tiennent_debout():
    bp = BuildParams(n=12, fund_p_win=100, atr_slow=50)
    rng = np.random.default_rng(13)
    n = 1200
    df = frame(n, oi_path=1000 + np.cumsum(rng.normal(0, 2.0, n)),
               close_path=100 + np.cumsum(rng.normal(0, 0.5, n)))
    df.loc[:, "funding"] = rng.normal(1e-4, 5e-5, n)
    feat = add_oi_features(df, bp)
    cal = calibrate(feat, bp, h=24, timeframe="1h")
    assert len(cal.tight_edges) == 4
    assert list(cal.energy.columns) == ["zone", "OI", "n", "n indép.", "P(esc≥1 zone) %",
                                        "IC95", "esc médiane", "esc p90"]
    assert cal.energy["n"].sum() > 0
    assert set(cal.direction["zone"]) <= {"serrée", "large"}
    st = read_state(feat, cal, bp)
    assert st.z_lo <= st.close <= st.z_hi
    assert 0.0 <= st.pos <= 1.0
    assert st.pos_bucket in ("basse", "milieu", "haute")


def test_les_tables_affichent_un_n_independant_et_un_IC():
    """Garde-fou d'honnêteté : deux observations voisines partagent h−1 barres de futur sur h,
    donc le n brut vaut ~h fois le n réel. Les tables doivent porter le n indépendant et son IC,
    sinon elles présentent du bruit comme du signal."""
    bp = BuildParams(n=12, fund_p_win=100, atr_slow=50)
    rng = np.random.default_rng(17)
    n, h = 1500, 24
    df = frame(n, oi_path=1000 + np.cumsum(rng.normal(0, 2.0, n)),
               close_path=100 + np.cumsum(rng.normal(0, 0.5, n)))
    cal = calibrate(add_oi_features(df, bp), bp, h=h, timeframe="1h")
    for tbl in (cal.energy, cal.direction):
        assert "n indép." in tbl and "IC95" in tbl
        attendu = (tbl["n"] / h).round().clip(lower=1).astype(int)
        assert (tbl["n indép."] == attendu).all()        # n indép. == arrondi(n / h), ≥ 1
        assert tbl["IC95"].str.match(r"^\[\d+-\d+\]$").all()


def test_wilson_encadre_la_proportion():
    from screener.oi_build import wilson
    lo, hi = wilson(30, 100)
    assert lo < 0.30 < hi
    large_lo, large_hi = wilson(3, 10)
    assert (large_hi - large_lo) > (hi - lo)             # moins d'observations = IC plus large
    assert wilson(0, 0) == pytest.approx((float("nan"), float("nan")), nan_ok=True)
