# -*- coding: utf-8 -*-
"""Étude des limites d'interprétation de l'Open Interest (BTC perp Binance).

Rejouable : `python research/oi_study.py [--tf 1h] [--bars 2100]`. Produit le texte
des résultats sur stdout (celui repris dans `research/oi_limits.md` et dans
`memos/build_memo_oi.py`).

Mesure cinq choses, dans l'ordre du dossier `memos/memo_oi.html` :
  A. MASQUAGE   — part du volume qui ne laisse aucune trace dans l'OI net,
                  et décomposition d'une barre en segments fins (flux opposés internes).
  B. DIRECTION  — l'état de l'OI prédit-il le rendement futur ? Écarts **à la dérive
                  de la période**, IC95 par bootstrap par blocs (fenêtres chevauchantes).
  C. POTENTIEL  — le NIVEAU d'OI (stock de levier) vs sa VARIATION, face aux
                  liquidations et à l'amplitude futures.
  D. ATTRIBUTION— le delta (spot et perp) prédit-il ? corrélations aux rendements futurs.
  E. DÉCIDABILITÉ — dans chaque état d'OI (hausse / baisse / plat), quelle part des
                  barres laisse survivre une seule lecture ?

Toutes les séries viennent de `screener.data` (prix Binance spot via le miroir
`data-api.binance.vision` ; OI coin, delta perp, liquidations, funding, ratio L/S :
Binance perp via Coinalyze ; delta spot : klines Binance col 9). Rien n'est simulé.
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from screener import clock, data
from screener.features import add_features

RNG_SEED = 7
FLAT_H1 = 0.10          # seuil « OI plat » en %/barre H1 (≈ premier tercile, cf. terciles_par_tf)


# ---------------------------------------------------------------- chargement

def load(tf: str = "1h", bars: int = 2100) -> pd.DataFrame:
    """Assemble prix + OI coin + deltas + liquidations + funding + L/S sur un index commun."""
    ex = data.get_exchange("binance")
    oi = data.fetch_coinalyze_oi("BTC/USDT", tf, bars)
    if oi is None or not len(oi):
        raise SystemExit("OI indisponible (clé Coinalyze ?) — cf. CLAUDE.md")
    idx = oi.index
    px = _price(ex, tf, idx[0])
    d = pd.DataFrame(index=idx)
    f = add_features(px.reindex(idx).dropna().copy())
    for c in ("open", "high", "low", "close", "atr", "vol_ratio", "clv", "spread_atr"):
        d[c] = f[c]
    d["oi"] = oi
    d["doi"] = d["oi"].diff()
    d["doi_pct"] = d["oi"].pct_change() * 100
    d["ret_pct"] = d["close"].pct_change() * 100
    d["dsp"] = _spot_delta(ex, tf, idx[0])
    d["dpp"] = data.fetch_perp_taker_delta("BTC/USDT", tf, limit=bars)
    liq = data.fetch_liquidations("BTC/USDT", tf, limit=bars)
    if liq is not None:
        liq.columns = ["long_liq", "short_liq"]
        d[["long_liq", "short_liq"]] = liq
    d["funding"] = data.fetch_funding_rate("BTC/USDT", tf, limit=bars)
    ls = data.fetch_long_short_ratio("BTC/USDT", tf, limit=bars)
    if ls is not None:
        ls.columns = ["ls_ratio", "pct_long"]
        d["pct_long"] = ls["pct_long"]
    pv = data._coinalyze_history("ohlcv-history", "BTC/USDT", tf, bars)
    if pv:
        v = pd.DataFrame(pv)
        v.index = pd.to_datetime(v["t"], unit="s", utc=True)
        d["pvol"] = v["v"]
        d["prvol"] = d["pvol"] / d["pvol"].rolling(20).mean()
    for h in (4, 12, 24):
        d[f"fwd{h}"] = (d["close"].shift(-h) / d["close"] - 1) * 100
    d["fwd24_rng"] = ((d["high"].rolling(24).max().shift(-24)
                       - d["low"].rolling(24).min().shift(-24)) / d["close"]) * 100
    d["fwd24_liq"] = (d["long_liq"] + d["short_liq"]).rolling(24).sum().shift(-24)
    d["doi24"] = d["oi"].pct_change(24) * 100
    d["oi_rel"] = d["oi"] / d["oi"].rolling(24 * 14).mean()
    return d


def _price(ex, tf: str, since_ts) -> pd.DataFrame:
    """OHLCV paginé (ccxt plafonne à 1000 barres par appel)."""
    since, out = int(pd.Timestamp(since_ts).timestamp() * 1000), []
    while True:
        raw = ex.fetch_ohlcv("BTC/USDT", timeframe=tf, since=since, limit=1000)
        if not raw:
            break
        out += raw
        if len(raw) < 1000:
            break
        since = int(raw[-1][0]) + 1
    df = pd.DataFrame(out, columns=["ts", "open", "high", "low", "close", "volume"])
    df["ts"] = pd.to_datetime(df["ts"], unit="ms", utc=True)
    return df.set_index("ts")[~df.set_index("ts").index.duplicated()].sort_index()


def _spot_delta(ex, tf: str, since_ts) -> pd.Series:
    """Delta taker spot paginé (col 9 des klines = taker_buy_base_volume)."""
    start, rows = int(pd.Timestamp(since_ts).timestamp() * 1000), []
    while True:
        raw = ex.publicGetKlines({"symbol": "BTCUSDT", "interval": tf,
                                  "startTime": start, "limit": 1000})
        if not raw:
            break
        rows += raw
        if len(raw) < 1000:
            break
        start = int(raw[-1][0]) + 1
    idx = pd.to_datetime([int(r[0]) for r in rows], unit="ms", utc=True)
    vol = pd.Series([float(r[5]) for r in rows], index=idx, dtype=float)
    tb = pd.Series([float(r[9]) for r in rows], index=idx, dtype=float)
    s = tb - (vol - tb)
    return s[~s.index.duplicated()]


# ---------------------------------------------------------------- statistique

def boot_diff(d: pd.DataFrame, mask: pd.Series, col: str,
              block: int = 48, B: int = 3000, seed: int = RNG_SEED):
    """moyenne(sous-ensemble) − moyenne(toutes), IC95 par bootstrap par **blocs**.

    Les blocs sont indispensables : les fenêtres `fwd` se chevauchent et les barres
    sont autocorrélées — un bootstrap i.i.d. donnerait des IC faussement étroits.
    L'écart est pris **à la dérive de la période**, sinon toute moyenne paraît
    baissière sur un échantillon en tendance.
    """
    rng = np.random.default_rng(seed)
    v, m = d[col].to_numpy(float), mask.to_numpy(bool)
    ok = ~np.isnan(v)
    v, m = v[ok], m[ok]
    n = len(v)
    nb = int(np.ceil(n / block))
    out = np.empty(B)
    for b in range(B):
        st = rng.integers(0, max(n - block, 1), nb)
        ii = np.concatenate([np.arange(s, s + block) for s in st])[:n]
        vv, mm = v[ii], m[ii]
        out[b] = (vv[mm].mean() - vv.mean()) if mm.sum() > 5 else np.nan
    lo, hi = np.nanpercentile(out, [2.5, 97.5])
    return v[m].mean() - v.mean(), lo, hi, int(m.sum())


def _fmt(lab, res, unit="%"):
    diff, lo, hi, n = res
    sig = "OUI" if (lo > 0 or hi < 0) else "non"
    return (f"  {lab:34s} n={n:5d}  ecart={diff:+8.3f}{unit}"
            f"  IC95=[{lo:+8.3f};{hi:+8.3f}]  signif={sig}")


def spearman(a: pd.Series, b: pd.Series):
    cc = pd.concat([a, b], axis=1).dropna()
    return cc.iloc[:, 0].rank().corr(cc.iloc[:, 1].rank()), len(cc)


# ---------------------------------------------------------------- A. masquage

def masquage(d: pd.DataFrame, tf: str = "1h"):
    print("=" * 96)
    print("A. MASQUAGE — ce que le NET ne montre pas")
    flat = d["doi_pct"].abs() <= FLAT_H1
    hi = d["prvol"] >= 1.5
    print(f"  quantiles |dOI| par barre : {d['doi_pct'].abs().quantile([.25,.5,.75]).round(3).to_dict()}")
    print(f"  barres a OI net plat (|dOI|<={FLAT_H1}%) : {100*flat.mean():.1f}%")
    print(f"  part du volume perp echange sur ces barres : {100*d.loc[flat,'pvol'].sum()/d['pvol'].sum():.1f}%")
    print(f"  barres volume>=1.5x ET OI plat : {100*(flat&hi).mean():.2f}% du total (n={int((flat&hi).sum())})")
    net, brut = d["doi"].abs().sum(), d["pvol"].sum()
    print(f"  somme|dOI|={net:,.0f} BTC vs volume perp={brut:,.0f} BTC -> net/brut={100*net/brut:.2f}%")
    print("  -- decomposition d'une barre en segments de 5 min")
    o5 = data.fetch_coinalyze_oi("BTC/USDT", "5m", 2000)
    if o5 is None:
        print("     (serie 5m indisponible)")
        return
    seg = o5.diff().dropna()
    g = seg.groupby(seg.index.floor(tf))
    ag = pd.DataFrame({"net": g.sum(), "n": g.size(),
                       "pos": g.apply(lambda s: (s > 0).sum()),
                       "neg": g.apply(lambda s: (s < 0).sum()),
                       "gross": g.apply(lambda s: s.abs().sum())})
    ag = ag[ag["n"] >= 10]
    up, dn = ag["net"] > 0, ag["net"] < 0
    print(f"     n={len(ag)} barres completes ({clock.fmt(ag.index[0])} -> {clock.fmt(ag.index[-1])})")
    print(f"     |net|/brut interne : median {100*(ag['net'].abs()/ag['gross']).median():.1f}%")
    print(f"     barres a OI net EN HAUSSE contenant >=1 segment en baisse : {100*(ag.loc[up,'neg']>0).mean():.0f}%"
          f" (median {ag.loc[up,'neg'].median():.0f}/12)")
    print(f"     barres a OI net EN BAISSE contenant >=1 segment en hausse : {100*(ag.loc[dn,'pos']>0).mean():.0f}%"
          f" (median {ag.loc[dn,'pos'].median():.0f}/12)")
    ex = ag[ag["net"].abs() <= 30].sort_values("gross", ascending=False)
    if len(ex):
        ts = ex.index[0]
        vals = seg[seg.index.floor(tf) == ts].values
        print(f"     exemple {clock.fmt(ts)} : net {ag.loc[ts,'net']:+.0f} BTC pour {ag.loc[ts,'gross']:.0f} BTC brut")
        print("       segments : " + " ".join(f"{v:+.0f}" for v in vals))


def terciles_par_tf(tfs=("15m", "30m", "1h", "2h", "4h")):
    """Seuil « OI plat » = premier tercile de |dOI| de la TF analysee."""
    print("=" * 96)
    print("A bis. SEUIL « PLAT » PAR TIMEFRAME (|dOI| en %, terciles)")
    for tf in tfs:
        s = data.fetch_coinalyze_oi("BTC/USDT", tf, 1500)
        if s is None:
            continue
        q = (s.pct_change().abs() * 100).quantile([1/3, .5, 2/3])
        print(f"  {tf:4s} n={len(s):4d}  plat<= {q.iloc[0]:.3f}%   median {q.iloc[1]:.3f}%   fort>= {q.iloc[2]:.3f}%")


# ---------------------------------------------------------------- B. direction

def direction(d: pd.DataFrame):
    print("=" * 96)
    print("B. DIRECTION — l'etat de l'OI predit-il le rendement futur ? (ecart A LA DERIVE)")
    flat = d["doi_pct"].abs() <= FLAT_H1
    cases = [("OI en hausse", d["doi_pct"] > 0), ("OI en baisse", d["doi_pct"] < 0),
             ("OI plat", flat),
             ("OI top 10%", d["doi_pct"] >= d["doi_pct"].quantile(.90)),
             ("OI bottom 10%", d["doi_pct"] <= d["doi_pct"].quantile(.10)),
             ("prix hausse & OI hausse", (d["ret_pct"] > 0) & (d["doi_pct"] > 0)),
             ("prix hausse & OI baisse", (d["ret_pct"] > 0) & (d["doi_pct"] < 0)),
             ("prix baisse & OI hausse", (d["ret_pct"] < 0) & (d["doi_pct"] > 0)),
             ("prix baisse & OI baisse", (d["ret_pct"] < 0) & (d["doi_pct"] < 0))]
    for h in (4, 12, 24):
        print(f"-- fwd{h}h   derive de la periode = {d[f'fwd{h}'].mean():+.3f}%")
        for lab, m in cases:
            print(_fmt(lab, boot_diff(d, m, f"fwd{h}", block=max(2 * h, 24))))


# ---------------------------------------------------------------- C. potentiel

def potentiel(d: pd.DataFrame):
    print("=" * 96)
    print("C. POTENTIEL — NIVEAU d'OI vs VARIATION, face aux liquidations et a l'amplitude")
    for cond, lab in (("oi_rel", "niveau d'OI / moy 14j"), ("doi24", "variation d'OI 24h")):
        print(f"-- {lab}")
        s = d[cond]
        hi, lo = s >= s.quantile(.80), s <= s.quantile(.20)
        for out, name in (("fwd24_liq", "liquidations 24h (BTC)"),
                          ("fwd24_rng", "range 24h (%)"), ("fwd24", "direction 24h (%)")):
            print(f"   {name:24s} quintile haut={d.loc[hi,out].mean():9.2f}  bas={d.loc[lo,out].mean():9.2f}"
                  f"  toutes={d[out].mean():9.2f}")
            print(_fmt(f"   quintile haut -> {out}", boot_diff(d, hi, out, block=72), unit=""))
        for out in ("fwd24_liq", "fwd24_rng", "fwd24"):
            r, n = spearman(s, d[out])
            print(f"   rho({cond:7s}, {out:10s}) = {r:+.3f}  n={n}")
    print("-- robustesse : meme comparaison sur chaque moitie de la periode")
    half = len(d) // 2
    for lab, part in (("1re moitie", d.iloc[:half]), ("2e moitie", d.iloc[half:])):
        for out in ("fwd24_liq", "fwd24_rng", "fwd24"):
            s = part[["oi_rel", out]].dropna()
            if len(s) < 100:
                continue
            hi, lo = s["oi_rel"].quantile(.8), s["oi_rel"].quantile(.2)
            print(f"   {lab} {out:10s} haut={s.loc[s['oi_rel']>=hi,out].mean():9.2f}"
                  f"  bas={s.loc[s['oi_rel']<=lo,out].mean():9.2f}")


# ---------------------------------------------------------------- D. attribution

def attribution(d: pd.DataFrame):
    print("=" * 96)
    print("D. ATTRIBUTION — le delta predit-il ? (il attribue l'agression, c'est autre chose)")
    for c in ("dsp", "dpp"):
        z = (d[c] - d[c].rolling(72).mean()) / d[c].rolling(72).std()
        d[c + "_z"] = z
    for h in (4, 12, 24):
        for c, lab in (("dsp_z", "delta spot"), ("dpp_z", "delta perp")):
            cc = d[[c, f"fwd{h}"]].dropna()
            print(f"  corr({lab:10s}, fwd{h:2d}h) = {cc[c].corr(cc[f'fwd{h}']):+.3f}  n={len(cc)}")
    print(f"  corr(delta spot, delta perp) = {d[['dsp_z','dpp_z']].dropna().corr().iloc[0,1]:+.3f}")
    print("-- hausses de prix : la continuation depend-elle de QUI mene ? (fwd12h)")
    up = d["ret_pct"] > 0.1
    for lab, m in (("spot mene", up & (d["dsp_z"] > 1) & (d["dpp_z"] < d["dsp_z"])),
                   ("perp mene", up & (d["dpp_z"] > 1) & (d["dsp_z"] < d["dpp_z"])),
                   ("perp mene + OI en baisse", up & (d["dpp_z"] > 1) & (d["doi_pct"] < 0)),
                   ("perp mene + OI en hausse", up & (d["dpp_z"] > 1) & (d["doi_pct"] > 0))):
        print(_fmt(lab, boot_diff(d, m, "fwd12", block=24)))


# ---------------------------------------------------------------- E. décidabilité

def decidabilite(d: pd.DataFrame):
    print("=" * 96)
    print("E. DECIDABILITE — dans chaque etat d'OI, une seule lecture survit-elle ?")
    liq = d[["long_liq", "short_liq"]].sum(axis=1)
    forced = liq >= liq.quantile(.80)
    volont = liq <= liq.quantile(.50)
    dpz = (d["dpp"] - d["dpp"].rolling(72).mean()) / d["dpp"].rolling(72).std()
    agress, calm, rota = dpz.abs() >= 1.0, d["prvol"] <= 0.8, d["prvol"] >= 1.5
    for lab, m in (("OI en hausse (>+0.10%)", d["doi_pct"] > FLAT_H1),
                   ("OI en baisse (<-0.10%)", d["doi_pct"] < -FLAT_H1),
                   ("OI plat (|d|<=0.10%)", d["doi_pct"].abs() <= FLAT_H1)):
        n = int(m.sum())
        print(f"  {lab:24s} n={n:4d} ({100*n/len(d):4.1f}%)  cote agresseur identifiable {100*(m&agress).sum()/n:3.0f}%"
              f"   flush force caracterise {100*(m&forced).sum()/n:3.0f}%"
              f"   volume bas {100*(m&calm).sum()/n:3.0f}%   rotation masquee {100*(m&rota).sum()/n:3.0f}%")
    up, dn = d["doi_pct"] > FLAT_H1, d["doi_pct"] < -FLAT_H1
    print("  -- OI en hausse : quelle part est attribuable a un cote ?")
    for lab, m in (("longs agressifs (delta perp > +1 sigma)", up & (dpz > 1)),
                   ("shorts agressifs (delta perp < -1 sigma)", up & (dpz < -1)),
                   ("indecidable (|delta perp| <= 1 sigma)", up & (dpz.abs() <= 1))):
        print(f"     {lab:42s} {100*m.sum()/up.sum():4.0f}%  (n={int(m.sum())})")
    print("  -- OI en baisse : volontaire ou force ?")
    print(f"     force (liquidations top 20%)      {100*(dn&forced).sum()/dn.sum():4.0f}%")
    print(f"     volontaire (liquidations < mediane) {100*(dn&volont).sum()/dn.sum():4.0f}%")


def tests_oi(d: pd.DataFrame):
    print("=" * 96)
    print("F. TESTS (barre a volume sec sur une borne) : que vaut un OI plat ?")
    low20, high20 = d["low"].rolling(20).min().shift(1), d["high"].rolling(20).max().shift(1)
    sec = d["vol_ratio"] <= 0.8
    for lbl, base in (("support", sec & ((d["low"] - low20).abs() <= 0.4 * d["atr"])),
                      ("resistance", sec & ((d["high"] - high20).abs() <= 0.4 * d["atr"]))):
        print(f"-- test de {lbl} (n={int(base.sum())})")
        for sub, m in (("OI plat", base & (d["doi_pct"].abs() <= FLAT_H1)),
                       ("OI en hausse", base & (d["doi_pct"] > FLAT_H1)),
                       ("OI en baisse", base & (d["doi_pct"] < -FLAT_H1))):
            s12 = d.loc[m, "fwd12"].dropna()
            print(f"   {sub:14s} n={len(s12):3d}  fwd12h median={s12.median():+.3f}% part>0={100*(s12>0).mean():4.1f}%"
                  f"  liq moy={d.loc[m,['long_liq','short_liq']].sum(axis=1).mean():6.1f} BTC"
                  f"  vol perp x{d.loc[m,'prvol'].mean():.2f}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tf", default="1h")
    p.add_argument("--bars", type=int, default=2100)
    a = p.parse_args()
    d = load(a.tf, a.bars)
    print(f"ECHANTILLON : BTC/USDT {a.tf}  n={len(d)}  "
          f"{clock.fmt(d.index[0])} -> {clock.fmt(d.index[-1])} (heure de Paris)")
    print(f"OI de {d['oi'].min():,.0f} a {d['oi'].max():,.0f} BTC ; "
          f"prix de {d['close'].min():,.0f} a {d['close'].max():,.0f}")
    masquage(d, a.tf)
    terciles_par_tf()
    direction(d)
    potentiel(d)
    attribution(d)
    decidabilite(d)
    tests_oi(d)


if __name__ == "__main__":
    main()
