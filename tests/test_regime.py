"""
Tests synthétiques du détecteur de régime (regime.py).

Deux volets séparés, comme le module :
  * `add_regime` — l'état : une rampe régulière doit sortir en markup/markdown, un
    aller-retour serré en chop_volatil ou compression selon la volatilité ;
  * `detect_stall` — la prévision : une jambe baissière étendue, un climax (volume ×3,
    barre large, clôture récupérée) puis un AR qui reprend la moitié de la jambe doivent
    produire un StallSignal dont les bornes encadrent la plage. Le miroir haussier aussi.
Hors-ligne, aucune donnée de marché.
"""
import numpy as np
import pandas as pd

from screener.features import add_features
from screener.regime import (
    RegimeThresholds,
    add_regime,
    detect_stall,
    efficiency_ratio,
    stall_state,
)


def _df(rows):
    idx = pd.date_range("2024-01-01", periods=len(rows), freq="15min", tz="UTC")
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close", "volume"], index=idx)
    return add_features(df, vol_ma=20, atr_period=14)


def _drift(n, base, step=0.0, vol=1000.0, seed=0, amp=0.4):
    """Barres calmes autour de `base`, avec une dérive `step` par barre."""
    rng = np.random.default_rng(seed)
    rows, c = [], base
    for _ in range(n):
        c = c + step + rng.normal(0, amp)
        o = c - step + rng.normal(0, amp * 0.5)
        h = max(o, c) + abs(rng.normal(0, amp * 0.6))
        l = min(o, c) - abs(rng.normal(0, amp * 0.6))
        rows.append([o, h, l, c, vol * rng.uniform(0.85, 1.15)])
    return rows


def _zigzag(n, base, half, vol=1000.0):
    """Aller-retour franc autour de `base` : déplacement net nul, chemin long."""
    rows = []
    for i in range(n):
        up = i % 2 == 0
        o = base - half if up else base + half
        c = base + half if up else base - half
        rows.append([o, max(o, c) + half * 0.3, min(o, c) - half * 0.3, c, vol])
    return rows


# --------------------------------------------------------------------------- état


def test_efficiency_ratio_bornes():
    """Ligne droite → ER 1 ; aller-retour parfait → ER 0."""
    droite = pd.Series(np.arange(0.0, 20.0))
    assert efficiency_ratio(droite, 10).iloc[-1] == 1.0
    va_et_vient = pd.Series([0.0, 1.0] * 10)
    assert efficiency_ratio(va_et_vient, 10).iloc[-1] == 0.0


def test_markup_et_markdown():
    """Une rampe régulière est une jambe, pas un arrêt."""
    haut = add_regime(_df(_drift(40, 100.0) + _drift(20, 100.0, step=0.8, seed=2, amp=0.1)))
    assert haut["regime"].iloc[-1] == "markup"
    assert haut["er"].iloc[-1] >= RegimeThresholds().er_trend
    bas = add_regime(_df(_drift(40, 100.0) + _drift(20, 100.0, step=-0.8, seed=3, amp=0.1)))
    assert bas["regime"].iloc[-1] == "markdown"
    assert bas["net_atr"].iloc[-1] < 0


def test_chop_volatil_vs_compression():
    """Même déplacement net nul : l'amplitude décide entre chop volatil et compression."""
    calme = _drift(300, 100.0, vol=1000.0, seed=5, amp=0.15)
    fort = add_regime(_df(calme + _zigzag(16, 100.0, 3.0)))
    assert fort["regime"].iloc[-1] == "chop_volatil"
    assert fort["er"].iloc[-1] < RegimeThresholds().er_chop
    assert fort["travel_atr"].iloc[-1] > fort["range_atr"].iloc[-1]  # beaucoup pour rien
    mou = add_regime(_df(calme + _zigzag(16, 100.0, 0.05)))
    assert mou["regime"].iloc[-1] == "compression"


# ----------------------------------------------------------------------- prévision


def _sequence_baissiere():
    """Jambe baissière, climax absorbé, AR qui reprend la moitié, puis plage."""
    rows = _drift(40, 100.0, seed=1)
    rows += [[100.0, 100.2, 98.6, 98.8, 1200.0]]          # la jambe part
    rows += [[98.8, 99.0, 97.2, 97.4, 1300.0]]
    rows += [[97.4, 97.6, 95.8, 96.0, 1400.0]]
    rows += [[96.0, 96.2, 94.6, 94.8, 1500.0]]
    rows += [[94.8, 95.0, 93.4, 93.6, 1600.0]]
    # climax : plus-bas marqué, barre très large, clôture dans le haut (CLV > 0.5), vol ×3
    rows += [[93.6, 94.0, 90.0, 93.2, 5000.0]]
    # AR : rebond immédiat qui reprend bien plus de 40 % de la jambe
    rows += [[93.2, 96.5, 93.0, 96.2, 3000.0]]
    # la plage : des deux côtés, sans casser les bornes
    rows += [[96.2, 96.4, 91.5, 92.0, 1800.0]]
    rows += [[92.0, 95.0, 91.8, 94.5, 1500.0]]
    return rows


def test_detect_stall_baissier():
    df = _df(_sequence_baissiere())
    sig = detect_stall(df)
    assert sig is not None
    assert sig.side == -1
    assert "climax de vente" in sig.label
    assert sig.low == 90.0                                  # borne basse = low du climax
    assert sig.high == 96.5                                 # borne haute = high de l'AR
    assert sig.retrace >= RegimeThresholds().ar_retrace
    assert sig.climax_vol >= RegimeThresholds().climax_vol
    assert sig.climax_clv >= RegimeThresholds().reclaim_clv
    assert sig.leg_atr >= RegimeThresholds().leg_atr
    assert sig.break_cont < sig.low < sig.high < sig.break_rev   # marge des deux côtés
    assert sig.bars_ago == 2                                # deux barres de plage après l'AR
    assert "ne pas suivre la jambe" in sig.verdict

    st = stall_state(df, sig)
    assert st["bars_since_ar"] == 2
    assert st["issue"] == "en cours"                        # aucune borne cassée


def test_detect_stall_haussier_miroir():
    """Miroir : jambe haussière, climax d'achat (clôture basse), AR vers le bas."""
    rows = _drift(40, 100.0, seed=1)
    for i in range(5):
        base = 100.0 + i * 1.4
        rows += [[base, base + 1.6, base - 0.2, base + 1.4, 1200.0 + i * 100]]
    rows += [[107.0, 111.0, 106.8, 107.4, 5000.0]]          # climax d'achat, clôture basse
    rows += [[107.4, 107.6, 104.0, 104.3, 3000.0]]          # AR vers le bas
    sig = detect_stall(_df(rows))
    assert sig is not None and sig.side == +1
    assert sig.high == 111.0                                # borne haute = high du climax
    assert sig.low == 104.0                                 # borne basse = low de l'AR
    assert sig.break_rev < sig.low < sig.high < sig.break_cont
    assert sig.climax_clv <= 1.0 - RegimeThresholds().reclaim_clv


def test_pas_de_stall_sans_climax():
    """Une jambe baissière étendue mais sans climax ne doit RIEN déclencher
    (résultat de l'étude : l'extension seule renforce la continuation)."""
    rows = _drift(40, 100.0, seed=1) + _drift(14, 100.0, step=-0.9, seed=7, amp=0.1)
    assert detect_stall(_df(rows)) is None


def test_pas_de_stall_sans_ar():
    """Climax sans réaction automatique : pas de signal (la plage n'a pas de borne haute)."""
    rows = _drift(40, 100.0, seed=1)
    for i in range(5):
        base = 100.0 - i * 1.4
        rows += [[base, base + 0.2, base - 1.6, base - 1.4, 1200.0]]
    rows += [[93.0, 93.4, 90.0, 92.6, 5000.0]]              # climax
    rows += [[92.6, 92.8, 91.8, 92.0, 1200.0]]              # pas de rebond : 8 % de la jambe
    rows += [[92.0, 92.2, 91.0, 91.2, 1100.0]]
    sig = detect_stall(_df(rows))
    assert sig is None


def test_stall_state_suit_les_issues():
    """Une fois la borne haute cassée avec la marge, l'issue est un retournement."""
    rows = _sequence_baissiere()
    rows += [[94.5, 99.5, 94.4, 99.2, 2500.0]]              # cassure franche par le haut
    df = _df(rows)
    sig = detect_stall(df)
    assert sig is not None
    st = stall_state(df, sig)
    assert st["issue"] == "retournement"
    assert st["issue_ts"] == df.index[-1]
