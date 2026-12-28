import pandas as pd

from screener.fading import fading


def _serie(vols, dois):
    """20 bougies calmes (volume 100, OI plat) puis les bougies données (volume, ΔOI en %)."""
    v = [100.0] * 20 + list(vols)
    oi = [1000.0] * 20
    for x in dois:
        oi.append(oi[-1] * (1 + x / 100))
    return pd.Series(v), pd.Series(oi)


def test_motif_repere_sur_la_troisieme_bougie():
    for preset in ("strict", "normal", "large"):
        s = fading(*_serie([260, 130, 80], [1.0, 0.7, 0.2]), preset)
        assert list(s[s].index) == [22]


def test_volume_qui_monte_refuse():
    assert not fading(*_serie([130, 200, 260], [1.0, 0.7, 0.2]), "large").any()


def test_oi_qui_accelere_refuse():
    assert not fading(*_serie([260, 130, 80], [0.2, 0.7, 1.2]), "large").any()


def test_oi_qui_se_vide_refuse():
    assert not fading(*_serie([260, 130, 80], [1.0, 0.7, -1.5]), "large").any()


def test_petite_entorse_admise_en_normal_seulement():
    s = _serie([200, 150, 90], [0.34, 0.45, -0.14])
    assert fading(*s, "normal").any() and not fading(*s, "strict").any()
