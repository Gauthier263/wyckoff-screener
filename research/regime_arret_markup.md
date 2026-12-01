# Prévoir l'arrêt d'un markup (ou d'un markdown)

**Question posée** (Gauthier, 01/12/2026) : en 15m, un markdown initié vers 14h s'est arrêté
net pour partir en aller-retour entre deux bornes. Comment **identifier** ces phases, et
surtout les **prévoir**, pour ne pas y ouvrir de position de continuation — ou y prendre le
gain ?

Code : `screener/regime.py` (détecteur), `screener/regime_study.py` (étude rejouable),
`tests/test_regime.py` (tests synthétiques).

```bash
python -m screener.regime --timeframe 15m                      # état + arrêt annoncé
python -m screener.regime_study --timeframe 15m --limit 20000 --check --sensitivity
```

## 1. Ce qui ne marche pas : mesurer le chop

Le réflexe est de prendre un indicateur de « marché sans tendance » (ER de Kaufman, ADX,
choppiness) et de s'en servir comme filtre. Mesuré sur BTC 15m (23 501 barres, avril→décembre
2026), l'**efficacité directionnelle** (ER = déplacement net ÷ chemin parcouru) :

| ER courant (quintile) | ER 12 barres plus tard (moyenne) |
|---|---|
| Q1 (le plus bas)  | 0.284 |
| Q2 | 0.281 |
| Q3 | 0.277 |
| Q4 | 0.277 |
| Q5 (le plus haut) | 0.278 |

Autocorrélation de l'ER : 0.75 à 1 barre, 0.32 à 4 barres, **−0.01 à 12 barres**.

**L'ER ne prédit pas l'ER.** Il décrit l'état présent et rien de plus : au-delà d'une heure en
15m, savoir que le marché « chope » n'apprend rien sur la suite. Un filtre de volatilité seul
ne prévoit donc aucun arrêt — il le constate quand il est déjà là.

Même conclusion pour les features génériques prises isolément : l'espérance d'un trade de
continuation (stop 1 ATR, cible 2 ATR, 24 barres) reste dans ±0.15 R quel que soit le quintile
d'expansion d'ATR, de distance parcourue, de Rvol ou de spread de la barre d'entrée.

## 2. Ce qui marche : la structure Wyckoff

La prévision ne vient pas de la volatilité mais de la **séquence** : un **climax** (effort
maximal rejeté — vol ≥ ×2, spread ≥ 1.3 ATR, clôture récupérée contre le sens de la jambe,
après une jambe nette ≥ 2 ATR) suivi d'une **réaction automatique (AR)** qui reprend ≥ 40 % de
la jambe en ≤ 4 barres. Les deux bornes de la plage à venir sont alors **connues d'avance** :
l'extrême du climax et l'extrême de l'AR.

Issue des 24 barres suivantes, tranchée par triple barrière avec une marge de 0.5 ATR sur
chaque borne (une mèche d'un tick ne compte pas comme une cassure) :

| contexte au moment de la décision | continuation | retournement | plage | n |
|---|---|---|---|---|
| A. toutes barres (référence) | 57.8 % | 29.6 % | 12.7 % | 4 689 |
| B. jambe étendue ≥ 2 ATR, **sans** climax | 69.7 % | 15.7 % | 14.6 % | 5 106 |
| C. barre de climax seule | 51.4 % | 21.6 % | 27.0 % | 222 |
| **D. climax + AR confirmé** | **23.8 %** | **68.5 %** | 7.7 % | 130 |

Deux enseignements opposés :

1. **« C'est descendu trop longtemps, ça doit s'arrêter » est un mauvais raisonnement.** Une
   jambe étendue sans climax continue *plus* souvent que la moyenne : 69.7 %, et **76.1 %**
   au-delà de 3.5 ATR d'extension. Anticiper l'arrêt sur la seule longueur du mouvement, c'est
   se placer contre une probabilité qui monte avec l'extension.
2. **Le climax confirmé par l'AR renverse tout** : la continuation passe de ~58 % à 23.8 %.

Le facteur confondant est levé — à extension de jambe égale, le classement ne bouge pas :

| extension de la jambe | B (sans climax) | C (climax) | **D (climax + AR)** |
|---|---|---|---|
| 2.0 – 2.5 ATR | 66.1 % | 54.2 % | **29.7 %** |
| 2.5 – 3.0 ATR | 69.0 % | 55.0 % | **15.4 %** |
| 3.0 – 3.5 ATR | 71.9 % | 48.3 % | **24.2 %** |
| > 3.5 ATR | 76.1 % | 50.0 % | **23.5 %** |

(continuation en %, horizon 24 barres)

## 3. Le signal se généralise aux autres échelles

Mêmes règles, quatre historiques indépendants (continuation en %) :

| TF | période | A. référence | B. sans climax | C. climax | **D. climax + AR** | n (D) |
|---|---|---|---|---|---|---|
| 15m | 8 mois (2026) | 57.8 | 69.7 | 51.4 | **23.8** | 130 |
| 1h | 3 ans (2024→) | 59.6 | 73.3 | 49.8 | **34.7** | 150 |
| 4h | 6 ans (2021→) | 60.1 | 69.1 | 48.1 | **19.0** | 58 |
| 1d | 9 ans (2018→) | 59.9 | 74.8 | 48.4 | **7.7** | 13 |

Le taux de base est remarquablement stable (~58–60 % de continuation partout), B est toujours
*au-dessus*, D toujours très en dessous. Le 1h est le cas le moins marqué (34.7 %) ; le 1d
porte trop peu d'épisodes (n = 13) pour son chiffre exact, mais va dans le même sens.

## 4. Robustesse

- **Sensibilité** : 243 combinaisons de seuils (climax_vol, retracement de l'AR, délai de
  l'AR, marge, horizon) avec n ≥ 25 → continuation médiane **25.7 %**, min 14.7 %, **max
  38.3 %**. Dans aucun réglage la continuation ne rejoint le taux de base. Le signal n'est pas
  un artefact de seuils.
- **Monotonie** du paramètre clé — plus l'AR reprend de la jambe, moins la jambe repart :

  | retracement exigé de l'AR | continuation | retournement | n |
  |---|---|---|---|
  | ≥ 30 % | 31.8 % | 58.5 % | 164 |
  | ≥ 40 % | 25.4 % | 63.6 % | 130 |
  | ≥ 50 % | 20.7 % | 66.2 % | 86 |

- **Absence de lookahead** : `regime_study --check` rejoue `detect_stall` sur les seules barres
  closes jusqu'à l'AR de chaque épisode → **44 / 44 concordants**. Les chiffres publiés
  viennent du détecteur livré, pas d'un prototype.
- **Stabilité mensuelle** (15m, groupe D) : continuation entre 7 % (avril) et **41 %**
  (novembre 2026), retournement entre 50 % et 93 %. Le sens ne s'inverse jamais, mais
  l'avantage **s'est réduit sur le dernier mois** de l'échantillon.

## 5. Ce que le signal autorise — et ce qu'il n'autorise pas

C'est un **filtre de non-trade et de sortie**, pas un signal d'entrée à contre-sens.

| décision prise à la clôture de l'AR | résultat |
|---|---|
| continuation (sens de la jambe), stop 1 ATR / cible 2 ATR | E[R] **−0.18**, 28 % de réussite |
| contre-sens (sens de l'AR), mêmes paramètres | E[R] **−0.21**, 28 % de réussite |

Les 68 % de « retournement » ne sont donc **pas** monnayables à l'entrée : la borne opposée est
proche (plage médiane 2.5 ATR), le prix y va souvent, mais sans offrir 2 ATR de course. Le bon
comportement est de **ne rien faire**, ou de solder.

Pour une position déjà ouverte dans le sens de la jambe, excursions sur 24 barres, en ATR :

| position gardée | gain encore possible (MFE méd.) | mouvement contraire subi (MAE méd.) | P(MAE > MFE) |
|---|---|---|---|
| à la clôture du **climax** | 1.55 | **3.02** | 66 % |
| à la clôture de l'**AR** | 1.74 | 2.13 | 52 % |

Le climax est le point de sortie : y rester coûte en médiane deux fois plus de mouvement
contraire que de gain restant. Attendre l'AR pour sortir rend déjà **0.71 ATR** en médiane
(l'écart entre la clôture du climax et celle de l'AR).

## 6. Mode d'emploi

1. **La jambe court** (`regime` = markup / markdown, ER ≥ 0.35) : rien à filtrer, la
   continuation est le scénario de base (~58 %, et davantage si la jambe est étendue).
2. **Une barre de climax paraît** : vol ≥ ×2, spread ≥ 1.3 ATR, clôture récupérée. La
   continuation tombe déjà à ~51 % et la plage devient 2 fois plus probable → **prendre le
   gain**, ne pas renforcer.
3. **L'AR confirme** (≥ 40 % de la jambe reprise en ≤ 4 barres) : les bornes sont posées.
   Noter les deux cassures (borne ± 0.5 ATR) et **ne plus prendre de position de
   continuation** jusqu'à ce que l'une cède. Plus l'AR est franc, plus la jambe est morte.
4. **Pendant la plage**, `regime` dit où l'on est : `chop_volatil` (ATR haut, ER bas) = aucune
   position de tendance ; `compression` (ATR bas, ER bas) = la volatilité se contracte, une
   expansion se prépare, préparer la cassure plutôt que la subir.

## 7. Limites

- Un seul instrument (BTC/USDT, spot Binance) ; la généralisation inter-TF est testée, pas la
  généralisation inter-actifs.
- L'horizon est fixe (24 barres). À 48 barres, la continuation remonte un peu (~29 %) : le
  marché finit toujours par bouger — le signal borne un **délai**, pas une direction définitive.
- n = 130 épisodes en 15m (IC 95 % de la continuation : 16–31 %). Les tranches croisées
  (extension × groupe) descendent à n ≈ 26 : lire les ordres de grandeur, pas la décimale.
- Le détecteur ne lit ni l'OI ni le CVD. Sur l'épisode du 01/12 ils confirmaient le climax
  (shorts qui sortent, 26.9 BTC de shorts liquidés sur la barre d'AR, OI −0.31 %), mais cet
  apport n'est pas mesuré ici — piste pour une étude suivante.
- Frais et slippage ne sont pas comptés (comme dans le reste du backtest du dépôt).
