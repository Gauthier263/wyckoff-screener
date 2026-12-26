"""MSS 15m / 1h dans les zones d'entrée (26/12) : suivi synthétique, sans réseau."""
import pandas as pd

from screener.mss import scan, zones_of
from screener.tvalerts import PINE_PATH


def _df(bars, freq="15min"):
    idx = pd.date_range("2026-12-01", periods=len(bars), freq=freq, tz="UTC")
    return pd.DataFrame(bars, columns=["high", "low", "close"], index=idx).assign(volume=1.0)


def _atr(df, v=10.0):
    i = pd.date_range(df.index[0] - pd.Timedelta("8h"), df.index[-1] + pd.Timedelta("8h"), freq="4h")
    return pd.Series(v, index=i)


# montée vers la zone 104–106 ; dernier creux de pivot avant l'extrême = 97
UP = [(100, 99, 99.5), (101, 98.5, 100), (100, 97, 99), (102, 98, 101), (103, 99, 102), (104.5, 101, 104)]
ZS = [dict(name="S1", lo=104, hi=106, side="short")]


def test_short_mss_after_contact():
    df = _df(UP + [(105.5, 102, 103), (104, 98, 98.5), (99, 95, 96.5)])
    hits, trk = scan(df, ZS, _atr(df))
    assert len(hits) == 1 and hits[0]["level"] == 97 and hits[0]["extreme"] == 105.5
    assert hits[0]["ts"] == df.index[-1] + pd.Timedelta("15min")      # daté à la clôture de la bougie
    assert trk[0].state == 2


def test_long_is_the_exact_mirror():
    df = _df(UP + [(105.5, 102, 103), (104, 98, 98.5), (99, 95, 96.5)])
    m = pd.DataFrame({"high": 200 - df.low, "low": 200 - df.high, "close": 200 - df.close, "volume": 1.0})
    hits, _ = scan(m, [dict(name="L1", lo=94, hi=96, side="long")], _atr(m))
    assert len(hits) == 1 and hits[0]["level"] == 103 and hits[0]["extreme"] == 94.5


def test_no_mss_without_contact_or_before_start():
    df = _df([(100, 99, 99.5), (101, 98.5, 100), (100, 97, 99), (102, 98, 101), (103, 99, 102), (99, 95, 96)])
    assert scan(df, ZS, _atr(df))[0] == []                             # pivot cassé, zone jamais touchée
    df = _df(UP + [(105.5, 102, 103), (99, 95, 96.5)])
    assert scan(df, ZS, _atr(df), start=df.index[-1])[0] == []         # contact antérieur au plan


def test_zone_lost_then_rearmed_and_new_sweep():
    lost = _df(UP + [(112, 104, 111.5), (111, 96, 96.5)])              # clôture > 106 + 0,5 ATR : perdue
    hits, trk = scan(lost, ZS, _atr(lost))
    assert hits == [] and trk[0].state == 0                            # reclôture sous la zone : réarmée
    # premier MSS faux, nouvel extrême → un second MSS peut être signalé, sur le nouveau creux
    df = _df(UP + [(105, 96, 96.5), (106, 96.2, 105), (104, 95.8, 95.9)])
    df.iloc[5] = [104.5, 101, 104, 1.0]
    hits, _ = scan(df, ZS, _atr(df))
    assert [h["extreme"] for h in hits] == [106]


def test_zones_of_reads_entry_zones():
    n = {"entries": {"setups": [{"id": "S1", "side": "short", "zone": [106, 104]}, {"id": "L9", "side": "long"}]}}
    assert zones_of(n) == [dict(name="S1", lo=104, hi=106, side="short")]


def test_pine_script_carries_the_same_rules():
    """Le script Pine lit le 15m sous la bougie du graphe, attend la clôture, et n'alerte qu'une fois."""
    pine = PINE_PATH.read_text(encoding="utf-8")
    for frag in ('request.security_lower_tf(syminfo.tickerid, "15"', "barstate.isconfirmed or timenow >= tEnd",
                 "varip string[] msSent", "not array.includes(msSent, key)", "tEnd >= msArm", "alert.freq_all",
                 "c > hi + 0.5 * a : c < lo - 0.5 * a", "h < lo - a : l > hi + a", "15m (prépare-toi)", "1h (confirmation)"):
        assert frag in pine, frag
    # réglage placé après les autres : les valeurs déjà saisies dans TradingView gardent leur place
    assert pine.rfind("= input.") == pine.find("= input.string(\"15m + 1h\"")
