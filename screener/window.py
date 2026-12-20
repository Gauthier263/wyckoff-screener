"""
window.py — Détection de structure Wyckoff sur une *fenêtre glissante*.

Complément au détecteur d'événements de `events.py`. Là où `detect_events` ne
réagit qu'aux bornes de la grande plage et sur les `buffer` dernières barres, ce
module reconnaît une **séquence ordonnée** (climax → rebond auto → test → signe
directionnel) à l'intérieur d'une fenêtre récente, même si elle s'est jouée au
milieu du lookback. Il identifie le schéma dominant :

  Accumulation  : SC  → AR → ST → SOS   (plancher défendu puis détente haussière)
  Distribution  : BC  → AR → ST → SOW   (plafond vendu puis cassure baissière)

avec SPRING / UTAD (réancrés sur un climax antérieur quand l'extrême de la fenêtre le perce puis
est racheté) et leur TEST, puis LPS / LPSY. `scan_local` lance le détecteur sur plusieurs fenêtres
pour repérer une structure locale opposée au cadre (19/12).

Tout reste transparent et ajustable (seuils `Thresholds`). Chaque événement porte
deux textes : `why` (pourquoi volume+spread confirment le rôle, calculé sur la
barre) et `theory` (rappel de ce que dit la théorie Wyckoff sur cet événement
dans le schéma détecté).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .events import Thresholds

# --------------------------------------------------------------------------- #
# Rappels théoriques (par schéma + événement)
# --------------------------------------------------------------------------- #
# Description "manuel Wyckoff" de chaque événement.
_THEORY_DESC: dict[tuple[str, str], str] = {
    ("accumulation", "SC"): "Selling Climax — apogée de la baisse : l'offre paniquée "
        "est absorbée par les mains fortes. Fixe le plancher de la plage.",
    ("accumulation", "AR"): "Automatic Rally — rebond réflexe une fois les vendeurs "
        "épuisés ; en fixe le plafond. Les deux bornes de la plage sont posées.",
    ("accumulation", "ST"): "Secondary Test — on revient sonder le plancher pour "
        "vérifier que l'offre s'est tarie : creux idéalement plus haut.",
    ("accumulation", "SOS"): "Sign of Strength — poussée large et volumique : la "
        "demande prend le contrôle, prélude à la phase de hausse (markup).",
    ("distribution", "BC"): "Buying Climax — apogée de la hausse : la demande euphorique "
        "est absorbée par les mains fortes qui distribuent. Fixe le plafond.",
    ("distribution", "AR"): "Automatic Reaction — repli réflexe une fois les acheteurs "
        "épuisés ; en fixe le plancher. Les deux bornes de la plage sont posées.",
    ("distribution", "ST"): "Secondary Test — on revient sonder le plafond : sommet "
        "idéalement plus bas = demande épuisée.",
    ("distribution", "SOW"): "Sign of Weakness — cassure du support sur volume large : "
        "l'offre prend le contrôle, prélude à la phase de baisse (markdown).",
    ("accumulation", "SPRING"): "Spring — fausse cassure sous le plancher (shakeout) puis "
        "rejet : déloge les dernières mains faibles avant le markup. Phase C.",
    ("accumulation", "LPS"): "Last Point of Support — back-up à la creek après le SOS : "
        "creux plus haut sur volume sec, dernier appui avant la hausse.",
    ("distribution", "UTAD"): "Upthrust After Distribution — fausse cassure au-dessus du "
        "plafond puis rejet : piège les acheteurs avant le markdown. Phase C.",
    ("accumulation", "TEST"): "Test du spring — retour vers la zone du spring et du SC sur un "
        "creux plus HAUT que le spring : vérifie que l'offre est tarie après le shakeout. Phase C.",
    ("distribution", "TEST"): "Test de l'UTAD — retour vers la zone de l'UTAD et du BC sur un "
        "sommet plus BAS que l'UTAD : vérifie que la demande est tarie. Phase C.",
    ("distribution", "LPSY"): "Last Point of Supply — pullback après le SOW : sommet plus "
        "bas sur volume sec, dernier rebond avant la baisse.",
}


def _theory(bias: str, name: str, th: Thresholds) -> str:
    """Description Wyckoff + repère chiffré des seuils volume/spread *attendus* en
    théorie pour cet événement. But : développer des automatismes de lecture."""
    desc = _THEORY_DESC[(bias, name)]
    acc = bias == "accumulation"
    close_dir = "haute" if acc else "basse"
    if name in ("SC", "BC"):
        rep = (f"Repère : volume CLIMACTIQUE (≥ ×{th.climax_vol} la moyenne, le plus fort "
               f"de la séquence) + spread LARGE (≥ {th.wide_spread_atr} ATR) + clôture {close_dir} "
               f"(rejet → absorption).")
    elif name == "AR":
        rep = ("Repère : volume EN NETTE BAISSE (le mouvement n'est pas soutenu, idéalement "
               "sous la moyenne) — un AR à fort volume invaliderait l'épuisement.")
    elif name == "ST":
        rep = (f"Repère : volume SEC (≤ ×{th.test_vol}, et inférieur au climax) + spread ÉTROIT "
               f"(< {th.wide_spread_atr} ATR). Plus le volume est faible, meilleur est le test.")
    elif name in ("SPRING", "UTAD"):
        rep = (f"Repère : pénétration BRÈVE hors borne (≈ {th.pen_atr} ATR) puis CLÔTURE qui "
               f"revient dans la plage (rejet, clv {'≥ 0.5' if acc else '≤ 0.5'}) — la cassure ne tient pas.")
    elif name == "TEST":
        rep = (f"Repère : volume SEC (≤ ×{th.test_vol}) ; "
               f"{'creux plus HAUT que le spring' if acc else 'sommet plus BAS que l’UTAD'} "
               f"et clôture {close_dir} (la {'demande' if acc else 'offre'} répond). Un spring profond à "
               f"volume exige ce test ; non sec, il reste ambigu.")
    elif name in ("LPS", "LPSY"):
        rep = (f"Repère : réaction à volume SEC (≤ ×{th.test_vol}) ; "
               f"{'creux plus HAUT tenant le support' if acc else 'sommet plus BAS tenant la résistance'} "
               f"(le bon côté de la borne cassée).")
    else:  # SOS / SOW
        rep = (f"Repère : volume SOUTENU (≥ ×{th.sos_vol}) + spread LARGE (≥ {th.wide_spread_atr} ATR) "
               f"+ clôture {close_dir} (clv {'≥ 0.6' if acc else '≤ 0.4'}) confirmant la direction.")
    return f"{desc} {rep}"


@dataclass
class WindowEvent:
    name: str            # SC, AR, ST, SOS / BC, AR, ST, SOW
    bias: str            # accumulation | distribution
    ts: pd.Timestamp
    bars_ago: int
    price: float         # clôture de la barre
    bar_high: float      # extrême haut de la barre (pour placer plafond / marqueurs)
    bar_low: float       # extrême bas de la barre (pour placer plancher / marqueurs)
    vol_ratio: float
    spread_atr: float
    clv: float
    strength: float
    why: str             # justification volume + spread, calculée sur la barre
    theory: str          # rappel théorique
    oi_chg: float = np.nan  # variation d'Open Interest sur ~3 barres (%), si disponible


@dataclass
class WindowStructure:
    bias: str            # accumulation | distribution | neutral
    low: float
    high: float
    events: list[WindowEvent] = field(default_factory=list)
    score: float = 0.0

    @property
    def is_valid(self) -> bool:
        names = {e.name for e in self.events}
        # un schéma exploitable = au moins le climax + un signe directionnel/test
        climax = {"SC", "BC"} & names
        follow = {"SOS", "SOW", "ST", "SPRING", "UTAD"} & names
        return bool(climax and follow)


# --------------------------------------------------------------------------- #
# Justifications volume/spread (texte calculé sur la barre)
# --------------------------------------------------------------------------- #
def _why(name: str, acc: bool, vr: float, sa: float, clv: float, th: Thresholds) -> str:
    side_eff = "vendeur" if acc else "acheteur"
    side_dom = "demande" if acc else "offre"
    close_dir = "haute" if acc else "basse"
    if name in ("SC", "BC"):
        return (f"vol ×{vr:.2f} (≥ climax {th.climax_vol}) + spread {sa:.2f} ATR (large) "
                f"+ clôture {close_dir} (clv {clv:.2f}) → effort {side_eff} maximal *absorbé* : "
                f"la pression est encaissée par la partie adverse.")
    if name == "AR":
        return (f"vol ×{vr:.2f} (en repli) → mouvement réflexe sans engagement : les "
                f"opérateurs épuisés ne suivent pas, ce qui révèle l'autre borne de la plage.")
    if name == "ST":
        return (f"vol ×{vr:.2f} (sec, ≤ test {th.test_vol}) + spread {sa:.2f} ATR (étroit) → "
                f"le retour vers le climax ne trouve plus de {('offre' if acc else 'demande')} : "
                f"test réussi, déséquilibre prêt à se résoudre.")
    if name in ("SOS", "SOW"):
        return (f"vol ×{vr:.2f} (≥ signe {th.sos_vol}) + spread {sa:.2f} ATR (large) + clôture "
                f"{close_dir} (clv {clv:.2f}) → {side_dom} dominante, déséquilibre directionnel confirmé.")
    if name in ("SPRING", "UTAD"):
        borne = "plancher" if acc else "plafond"
        piege = "vendeurs" if acc else "acheteurs"
        return (f"vol ×{vr:.2f} + pénétration sous le {borne} puis clôture revenue dans la plage "
                f"(clv {clv:.2f}) → fausse cassure : {piege} piégés, la borne tient." if acc else
                f"vol ×{vr:.2f} + pénétration au-dessus du {borne} puis clôture revenue dans la plage "
                f"(clv {clv:.2f}) → fausse cassure : {piege} piégés, la borne tient.")
    if name == "TEST":
        cote = "creux plus haut que le spring" if acc else "sommet plus bas que l'UTAD"
        sec = "sec" if vr <= th.test_vol else "pas sec"
        return (f"vol ×{vr:.2f} ({sec}) + {cote} + clôture {close_dir} (clv {clv:.2f}) → "
                f"retour sur la zone du piège sans nouvel extrême : "
                f"{'test réussi' if vr <= th.test_vol else 'la borne tient, mais l’effort reste présent'}.")
    if name in ("LPS", "LPSY"):
        cote = "creux plus haut tenant le support" if acc else "sommet plus bas tenant la résistance"
        return (f"vol ×{vr:.2f} (sec) + {cote} → dernier point d'appui avant la "
                f"{'hausse (markup)' if acc else 'baisse (markdown)'}.")
    return ""


def _mk(df, i, name, bias, th) -> WindowEvent:
    bar = df.iloc[i]
    vr = float(bar["vol_ratio"]) if not np.isnan(bar["vol_ratio"]) else 1.0
    sa = float(bar["spread_atr"]) if not np.isnan(bar["spread_atr"]) else 1.0
    clv = float(bar["clv"])
    acc = bias == "accumulation"
    # force heuristique simple, bornée 0..1
    if name in ("SC", "BC"):
        s = np.clip(0.3 + 0.2 * (vr - th.climax_vol) + 0.3 * (clv if acc else 1 - clv), 0, 1)
    elif name in ("SOS", "SOW"):
        s = np.clip(0.4 + 0.1 * (vr - th.sos_vol) + 0.3 * (clv if acc else 1 - clv), 0, 1)
    elif name in ("ST", "LPS", "LPSY", "TEST"):
        s = np.clip(0.5 * (1 - vr), 0, 1)
    elif name in ("SPRING", "UTAD"):
        s = np.clip(0.35 + 0.4 * (clv if acc else 1 - clv), 0, 1)
    else:  # AR
        s = 0.5
    return WindowEvent(
        name=name, bias=bias, ts=df.index[i], bars_ago=len(df) - 1 - i,
        price=float(bar["close"]), bar_high=float(bar["high"]), bar_low=float(bar["low"]),
        vol_ratio=vr, spread_atr=sa, clv=clv,
        strength=float(s), why=_why(name, acc, vr, sa, clv, th),
        theory=_theory(bias, name, th),
    )


# --------------------------------------------------------------------------- #
# Recherche d'un schéma pour un biais donné
# --------------------------------------------------------------------------- #
def _oi_pct(oi_aligned, gi: int, k: int = 3) -> float:
    """Variation d'OI (%) sur `k` barres se terminant à l'index global `gi`. NaN si indispo."""
    if oi_aligned is None or gi - k < 0:
        return np.nan
    a, b = float(oi_aligned.iloc[gi]), float(oi_aligned.iloc[gi - k])
    if np.isnan(a) or np.isnan(b) or b == 0:
        return np.nan
    return (a / b - 1.0) * 100.0


SPRING_MAX_ATR = 1.5   # pénétration maxi d'un spring réancré (au-delà : nouvelle baisse, pas un piège)
CLIMAX_MIN_GAP = 3     # le climax réancré précède l'extrême d'au moins 3 bougies


def _f(b, col, default=1.0) -> float:
    v = float(b[col])
    return default if np.isnan(v) else v


def _rejected(win: pd.DataFrame, pos: int, acc: bool) -> bool:
    """Rejet du climax : clôture haute (acc) / basse (dist) sur la bougie, ou bougie suivante qui
    clôture nettement de l'autre côté (CLV ≥ 0,6 et clôture au-delà de celle du climax) : le rejet
    peut venir à la bougie suivante (SC du 15/12 : CLV 0,30 puis 0,87)."""
    b = win.iloc[pos]
    if (float(b["clv"]) >= 0.4) if acc else (float(b["clv"]) <= 0.6):
        return True
    if pos + 1 >= len(win):
        return False
    nx = win.iloc[pos + 1]
    return ((float(nx["clv"]) >= 0.6 and float(nx["close"]) > float(b["close"])) if acc else
            (float(nx["clv"]) <= 0.4 and float(nx["close"]) < float(b["close"])))


def _reanchor(win: pd.DataFrame, cpos: int, acc: bool, th: Thresholds) -> int:
    """Spring réancré (Gauthier, 19/12) : l'extrême de la fenêtre peut être un **spring** sous un
    climax antérieur plutôt que le climax lui-même. Renvoie la position de ce climax antérieur si :
    bougie climatique (vol ≥ 0,75 × climax_vol) au moins ``CLIMAX_MIN_GAP`` bougies avant, rejetée
    (`_rejected`), suivie d'un rebond d'au moins 1 ATR (l'AR) ; l'extrême la dépasse de
    ``pen_atr`` à ``SPRING_MAX_ATR`` ATR et une clôture revient au-delà d'elle dans les deux
    bougies (la cassure est rachetée). Sinon ``cpos`` inchangé. Miroir pour l'UTAD."""
    ext_c = float(win.iloc[cpos]["low"] if acc else win.iloc[cpos]["high"])
    best = None
    for p in range(0, cpos - CLIMAX_MIN_GAP + 1):
        b = win.iloc[p]
        if _f(b, "vol_ratio") < 0.75 * th.climax_vol or not _rejected(win, p, acc):
            continue
        lvl = float(b["low"] if acc else b["high"])
        atr = _f(b, "atr", np.nan)
        if np.isnan(atr) or atr <= 0:
            continue
        pen = (lvl - ext_c) if acc else (ext_c - lvl)
        if not (th.pen_atr * atr <= pen <= SPRING_MAX_ATR * atr):
            continue
        mid = win.iloc[p + 1:cpos]
        rebound = (float(mid["high"].max()) - lvl) if acc else (lvl - float(mid["low"].min()))
        closes = win["close"].iloc[cpos:cpos + 2]
        back = (closes >= lvl).any() if acc else (closes <= lvl).any()
        if rebound >= atr and back and (best is None or (lvl < best[1] if acc else lvl > best[1])):
            best = (p, lvl)
    return best[0] if best else cpos


def _scan(df: pd.DataFrame, lookback: int, th: Thresholds, bias: str,
          oi_aligned=None) -> WindowStructure:
    win = df.iloc[-lookback:]
    n = len(win)
    if n < 8:
        return WindowStructure(bias, np.nan, np.nan)
    acc = bias == "accumulation"
    lo, hi = float(win["low"].min()), float(win["high"].max())
    rng = hi - lo
    tol = 0.20 * rng if rng > 0 else np.inf
    head_end = max(3, int(0.6 * n))

    # 1) CLIMAX dans la première moitié : extrême + volume climactique + clôture rejetée
    head = win.iloc[:head_end]
    cpos = int(head["low"].values.argmin() if acc else head["high"].values.argmax())
    cpos = _reanchor(win, cpos, acc, th)       # l'extrême est peut-être un spring sous un climax antérieur
    cbar = win.iloc[cpos]
    cvr = float(cbar["vol_ratio"]) if not np.isnan(cbar["vol_ratio"]) else 1.0
    climax_ok = cvr >= 0.75 * th.climax_vol and _rejected(win, cpos, acc)
    if not climax_ok:
        return WindowStructure(bias, lo, hi)
    gi = len(df) - n + cpos  # index global
    c_extreme = float(cbar["low"] if acc else cbar["high"])
    atr_ref = float(cbar["atr"]) if not np.isnan(cbar["atr"]) else (rng / n if n else 1.0)
    events: list[WindowEvent] = [_mk(df, gi, "SC" if acc else "BC", bias, th)]

    def g(pos: int) -> int:  # position locale (dans win) -> index global (dans df)
        return len(df) - n + pos

    # 2) AR : sommet/creux du REBOND RÉFLEXE IMMÉDIAT après le climax. Horizon court ;
    # on s'arrête dès que le mouvement cale (l'extrême cesse de progresser), pour ne pas
    # attraper la poussée (SOS/JAC) plus tardive. L'AR n'est *validé* que si le volume
    # est EN REPLI (< 1×) — un rebond volumique est une poussée, pas un AR.
    ar_horizon = max(3, min(n // 4, 8))
    apos = cpos
    best_ext = None
    for j in range(cpos + 1, min(n, cpos + 1 + ar_horizon)):
        ext = float(win.iloc[j]["high"] if acc else win.iloc[j]["low"])
        if best_ext is None or (ext > best_ext if acc else ext < best_ext):
            best_ext, apos = ext, j
        else:
            break  # le rebond cale : pic réflexe atteint
    ar_vr = float(win.iloc[apos]["vol_ratio"]) if not np.isnan(win.iloc[apos]["vol_ratio"]) else 1.0
    # Confirmation OI : un AR authentique est un rebond de débouclage (short covering en
    # acc / liquidation de longs en dist) → OI en REPLI. Si l'OI est dispo et MONTE, on
    # refuse l'AR (comme un AR à fort volume). Indispo → on retombe sur le seul volume.
    ar_oi_ok = True
    ar_oi_d = _oi_pct(oi_aligned, g(apos), 3)
    if not np.isnan(ar_oi_d):
        ar_oi_ok = ar_oi_d < 0
    if apos > cpos and ar_vr < 1.0 and ar_oi_ok:
        events.append(_mk(df, g(apos), "AR", bias, th))

    # 3) SOS / SOW : PREMIÈRE poussée large et volumique dans le sens du biais après l'AR
    # (le « jump across the creek »). On la détecte AVANT l'ST/Spring pour pouvoir les
    # borner en Phase B (avant le signe) ; garder la *première* laisse place au LPS ensuite.
    sig_pos = None
    for j in range(apos + 1, n):
        b = win.iloc[j]
        vr = float(b["vol_ratio"]) if not np.isnan(b["vol_ratio"]) else 1.0
        sa = float(b["spread_atr"]) if not np.isnan(b["spread_atr"]) else 1.0
        clv = float(b["clv"])
        ok = (clv >= 0.6) if acc else (clv <= 0.4)
        # une bougie qui perce le climax puis se retourne est un spring / UTAD, pas un signe
        inside = (float(b["low"]) >= c_extreme) if acc else (float(b["high"]) <= c_extreme)
        if vr >= th.sos_vol and sa >= th.wide_spread_atr and ok and inside:
            sig_pos = j
            break
    phase_b_end = sig_pos if sig_pos is not None else n  # ST/Spring se cherchent avant le signe

    # 5) SPRING / UTAD (Phase C) : fausse cassure de la borne du climax puis clôture revenue
    # dans la plage (rejet), entre l'AR et le signe. On retient la pénétration la plus nette.
    spr_pos, spr_best = None, None
    for j in range(apos + 1, phase_b_end):
        b = win.iloc[j]
        clv = float(b["clv"])
        if acc:
            pen = c_extreme - float(b["low"])
            recl = float(b["close"]) >= c_extreme and clv >= 0.5
        else:
            pen = float(b["high"]) - c_extreme
            recl = float(b["close"]) <= c_extreme and clv <= 0.5
        if pen >= th.pen_atr * atr_ref and recl and (spr_best is None or pen > spr_best):
            spr_best, spr_pos = pen, j
    if spr_pos is not None:
        events.append(_mk(df, g(spr_pos), "SPRING" if acc else "UTAD", bias, th))
        # 5 bis) TEST du spring / de l'UTAD : après un départ d'au moins 1 ATR au-delà du climax,
        # le retour le plus profond vers la zone (dans la tolérance du climax) sur un creux plus
        # haut que le spring (sommet plus bas que l'UTAD), rejeté. Peut tomber sur la bougie du
        # signe (T10 du 18/12 : test du spring et première poussée).
        s_ext = float(win.iloc[spr_pos]["low"] if acc else win.iloc[spr_pos]["high"])
        r = next((j for j in range(spr_pos + 1, n)
                  if (float(win.iloc[j]["high"]) >= c_extreme + atr_ref if acc
                      else float(win.iloc[j]["low"]) <= c_extreme - atr_ref)), None)
        t_pos, t_ext = None, None
        for j in range(r + 1, n) if r is not None else ():
            b = win.iloc[j]
            ext = float(b["low"] if acc else b["high"])
            inside = (s_ext < ext <= c_extreme + tol) if acc else (c_extreme - tol <= ext < s_ext)
            if inside and _rejected(win, j, acc) and (t_ext is None or (ext < t_ext if acc else ext > t_ext)):
                t_pos, t_ext = j, ext
        if t_pos is not None:
            events.append(_mk(df, g(t_pos), "TEST", bias, th))

    # 4) ST : entre l'AR et le spring (à défaut le signe), retour près du climax sur volume sec, sans
    # nouvel extrême franc. Après un spring, un retour est le TEST du spring, pas un ST (Phase B).
    st_pos, best = None, None
    for j in range(apos + 1, spr_pos if spr_pos is not None else phase_b_end):
        b = win.iloc[j]
        near = (abs(float(b["low"]) - c_extreme) <= tol) if acc else (abs(float(b["high"]) - c_extreme) <= tol)
        vr = float(b["vol_ratio"]) if not np.isnan(b["vol_ratio"]) else 1.0
        sa = float(b["spread_atr"]) if not np.isnan(b["spread_atr"]) else 1.0
        no_break = (float(b["low"]) >= c_extreme - 0.1 * tol) if acc else (float(b["high"]) <= c_extreme + 0.1 * tol)
        if near and vr <= th.test_vol * 1.15 and sa <= th.wide_spread_atr and no_break:
            if best is None or vr < best:
                best, st_pos = vr, j
    if st_pos is not None:
        events.append(_mk(df, g(st_pos), "ST", bias, th))

    if sig_pos is not None:
        events.append(_mk(df, g(sig_pos), "SOS" if acc else "SOW", bias, th))

        # 6) LPS / LPSY (Phase D) : après le SOS, réaction (back-up) à volume sec qui TIENT
        # du bon côté de la borne — creux plus haut (acc) / sommet plus bas (dist). On prend
        # le point de réaction le plus marqué (≥ 1 ATR de repli depuis l'extrême du SOS).
        sos_ext = float(win.iloc[sig_pos]["high"] if acc else win.iloc[sig_pos]["low"])
        lps_pos, react = None, None
        for j in range(sig_pos + 1, n):
            b = win.iloc[j]
            vr = float(b["vol_ratio"]) if not np.isnan(b["vol_ratio"]) else 1.0
            if acc:
                depth, ext, holds = sos_ext - float(b["low"]), float(b["low"]), float(b["low"]) > c_extreme
                deeper = react is None or ext < react
            else:
                depth, ext, holds = float(b["high"]) - sos_ext, float(b["high"]), float(b["high"]) < c_extreme
                deeper = react is None or ext > react
            if depth >= atr_ref and holds and vr <= th.test_vol * 1.3 and deeper:
                react, lps_pos = ext, j
        if lps_pos is not None:
            events.append(_mk(df, g(lps_pos), "LPS" if acc else "LPSY", bias, th))

    if oi_aligned is not None:
        for e in events:
            e.oi_chg = _oi_pct(oi_aligned, df.index.get_loc(e.ts), 3)

    events.sort(key=lambda e: e.ts)
    score = float(sum(e.strength for e in events))
    return WindowStructure(bias, lo, hi, events, score)


def detect_window_structure(
    df: pd.DataFrame, lookback: int = 30, th: Thresholds | None = None, oi=None
) -> WindowStructure:
    """Renvoie le schéma (accumulation/distribution) dominant sur la fenêtre récente.

    `df` doit déjà porter les features (add_features). On évalue les deux biais et on
    retient celui dont la séquence est la plus complète/forte ; neutre si aucun.
    `oi` (DataFrame/Series d'Open Interest, optionnel) est réaligné sur l'index des barres
    et sert à confirmer l'AR (rebond de débouclage → OI en repli) et à annoter ΔOI.
    """
    th = th or Thresholds()
    oi_aligned = None
    if oi is not None and len(oi):
        s = oi["oi"] if isinstance(oi, pd.DataFrame) else oi
        oi_aligned = s.reindex(df.index, method="nearest")
    cand = [_scan(df, lookback, th, "accumulation", oi_aligned),
            _scan(df, lookback, th, "distribution", oi_aligned)]
    cand = [c for c in cand if c.is_valid]
    if not cand:
        return WindowStructure("neutral", np.nan, np.nan)
    return max(cand, key=lambda c: c.score)


# --------------------------------------------------------------------------- #
# Balayage des structures locales (Gauthier, 19/12)
# --------------------------------------------------------------------------- #
LOCAL_LOOKBACKS = (15, 20, 25, 30, 40)   # fenêtres balayées à chaque mise à niveau
LOCAL_SMALL = 30                         # « petites » fenêtres : celles qui voient le local
LOCAL_MIN_AGREE = 2                      # petites fenêtres d'accord pour lever l'alerte

_OPP = {"distribution": "accumulation", "accumulation": "distribution"}
# extrême de la barre qui porte le prix de chaque événement (accumulation ; miroir en distribution)
_LOW_ACC = {"SC", "ST", "SPRING", "TEST", "LPS"}


def event_price(e: WindowEvent) -> float:
    """Prix de l'événement : le creux de la barre pour SC / ST / spring / test / LPS en
    accumulation, le sommet pour AR / SOS ; miroir en distribution."""
    low = (e.name in _LOW_ACC) if e.bias == "accumulation" else (e.name in {"AR", "SOW"})
    return e.bar_low if low else e.bar_high


@dataclass
class LocalScan:
    """Détecteur lancé sur plusieurs fenêtres (``rows``, à la dernière clôture ; ``prev``, à la
    clôture d'avant), confronté au cadre top-down ``frame`` (accumulation / distribution)."""
    frame: str
    rows: list = field(default_factory=list)    # [(lookback, WindowStructure)]
    prev: list = field(default_factory=list)

    @property
    def opposite(self) -> str:
        return _OPP.get(self.frame, "")

    def agree(self, rows=None) -> list[int]:
        """Petites fenêtres (≤ ``LOCAL_SMALL``) qui lisent la grammaire opposée au cadre."""
        return [lb for lb, w in (self.rows if rows is None else rows)
                if lb <= LOCAL_SMALL and w.bias == self.opposite]

    @property
    def status(self) -> str:
        """« confirmée » : au moins deux petites fenêtres lisent l'autre grammaire à cette clôture
        et à la précédente ; « naissante » : à cette clôture seulement ; « » sinon."""
        if len(self.agree()) < LOCAL_MIN_AGREE:
            return ""
        return "confirmée" if len(self.agree(self.prev)) >= LOCAL_MIN_AGREE else "naissante"

    def summary(self) -> str:
        small = [lb for lb, _ in self.rows if lb <= LOCAL_SMALL]
        n = len(self.agree())
        if not self.status:
            return (f"Pas de structure locale opposée au cadre ({self.frame}) : {n} petite"
                    f"{'s' * (n > 1)} fenêtre{'s' * (n > 1)} sur {len(small)} lisent l'{self.opposite}.")
        return (f"Structure locale en {self.opposite} {self.status} : {n} petites fenêtres sur "
                f"{len(small)} la lisent{' à cette clôture et à la précédente' if self.status == 'confirmée' else ' à cette clôture'}. "
                f"Le cadre ({self.frame}) décide, mais le désaccord se dit ; au troisième maillon, "
                f"elle reçoit son propre scénario (règle du 19/12).")


def scan_local(df: pd.DataFrame, frame: str = "distribution", lookbacks=LOCAL_LOOKBACKS,
               th: Thresholds | None = None, oi=None) -> LocalScan:
    """Lance `detect_window_structure` sur chaque fenêtre de ``lookbacks``, à la dernière clôture
    et à la précédente (persistance). ``df`` porte les features ; ``oi`` comme pour le détecteur.
    Sert à repérer une structure **locale** à la même unité (ex. accumulation 4h de 25 bougies
    dans une grande plage de redistribution) que les grandes fenêtres écrasent."""
    def run(d, o):
        return [(lb, detect_window_structure(d, lb, th, oi=o)) for lb in lookbacks]
    o_prev = None if oi is None else oi.loc[:df.index[-2]]
    return LocalScan(frame, run(df, oi), run(df.iloc[:-1], o_prev) if len(df) > 1 else [])
