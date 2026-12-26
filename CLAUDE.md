# CLAUDE.md — contexte projet

Screener Wyckoff crypto (accumulation/distribution), H1/H4, via ccxt.
Aide à la décision discrétionnaire — **jamais** d'exécution d'ordres automatique.

## Architecture
- `screener/data.py` — ccxt : `build_universe()` (top paires USDT par volume),
  `fetch_ohlcv()` avec cache parquet. `get_exchange("binance")` route les endpoints
  publics vers le miroir `data-api.binance.vision` (spot, non géo-restreint).
  `fetch_open_interest()` — historique d'OI (perp), indexé ts UTC. `source=binance|okx|agg3` :
  **`binance`** (défaut) = **OI Binance live via Coinalyze** (`fetch_coinalyze_oi`, agrégateur
  tiers non géo-bloqué) — **la donnée qui colle à TradingView `BTCUSDT.P`** ; `fapi` Binance
  renvoie 451 ici. Clé gratuite read-only lue depuis l'env `COINALYZE_API_KEY` **ou** le fichier
  `.cache/coinalyze_key` (gitignoré, jamais commité) **ou**, en session cloud, *network secret* de
  l'environnement injecté par le proxy HTTPS (placeholder `proxy-injected` envoyé si `HTTPS_PROXY`
  est défini) ; **repli auto sur OKX** si pas de clé/API
  HS. Coinalyze renvoie nativement des **bougies d'OI** (OHLC) et supporte 5m→1d (dont 15m/30m).
  **`okx`** = venue unique (Gate retiré) ; **`agg3`** ajoute l'**OI Binance** via l'archive
  `data.binance.vision` (metrics 5m) + un point **CoinGecko**, **pour la profondeur historique**
  (mode `start`/`end`). Fusion via `_combine_oi` (carry → pas de « falaise »).
  `_oi_series` **rabat les TF non supportées par une venue sur une base 5 min puis resample**
  (ex. OKX refuse 15m/30m → sinon *exclu en silence* ; table `_VENUE_OI_TF`). En **live**,
  l'archive Binance trop en retard (> `_ARCHIVE_MAX_LAG_H`, via `_archive_lag_hours`) est
  **exclue** au lieu d'être reportée à plat — un Binance figé en J-1 masquait la direction
  réelle (agg3 live ≈ OKX). `binance_oi_lag_hours()` expose ce retard ; le panneau OI le
  **signale**. `start`/`end` ciblent l'OI Binance d'un **intervalle historique** (ex. mars)
  via les quotidiens d'archive (téléchargements parallélisés + cache disque immuable) — c'est
  le seul intérêt d'`agg3`, l'archive y reste pleinement utilisée (profondeur).
  `fetch_open_interest_ohlc()` — **bougies OHLC d'OI**. `fetch_binance_oi_archive()` —
  OI Binance brut (mode `days` ou `start`/`end`). **Métriques tierces pour départager
  longs/shorts** (Binance via Coinalyze, `_coinalyze_history`) : `fetch_funding_rate`,
  `fetch_long_short_ratio` ([ratio, pct_long]), `fetch_liquidations` ([long_liq, short_liq]).
  `fetch_taker_delta()` — **delta agressif par barre** (taker_buy − taker_sell, en coin) depuis
  les klines Binance (col 9 `publicGetKlines`), base du CVD/absorption (proxy **spot**).
  `fetch_perp_taker_delta()` — **delta agressif PERP** par barre (Binance via Coinalyze
  `ohlcv-history` : 2·bv − v, en coin), mêmes clé/repli que l'OI. Le perp fait ~80 % du volume.
  Import ccxt paresseux (tests hors-ligne).
- `screener/features.py` — VSA (`add_features`: spread, CLV, ATR, vol_ratio,
  spread_atr), pivots (`swing_points`), `detect_trading_range` → `TradingRange`.
  `add_absorption(df, delta)` — **effort (CVD) vs résultat (prix)** : `delta_z` (flux net en σ),
  `ret_atr`, `absorption` = `−delta_z·(2·clv−1)` (per-barre ; >0 = flux rejeté, <0 = honnête
  confirmé, signe de delta_z = côté absorbant), **`absorption_w`** (même formule sur `win`=3 barres
  = flux cumulé vs clôture dans le range des 3 dernières → **robuste à la TF**, mais
  **COMPLÉMENTAIRE du per-barre, pas un remplaçant** : backtest BTC = abs_w fiable sur la DEMANDE
  aux creux et les mouvements honnêtes, mais **masque** l'absorption d'OFFRE au sommet d'un rallye
  car le contexte multi-barres haussier domine. **Lire les DEUX** ; un désaccord = absorption
  locale), `no_demand`/`no_supply` (prix qui voyage ≥ `move_atr` ATR avec effort faible). Deux
  divergences OPPOSÉES du 2×2 (absorption ≠ no-demand).
  La plage est calculée sur la fenêtre *avant* les `buffer` dernières barres, pour
  qu'un spring récent soit mesuré contre la plage qui le précède.
- `screener/events.py` — `detect_events` : SPRING, UTAD, SC, BC, SOS, SOW, ST,
  LPS, LPSY. Seuils dans `Thresholds` (mappés depuis config.yaml).
- `screener/score.py` — `score_symbol` : biais dominant, phase, score composite
  = poids_type × force × récence (demi-vie 4 barres).
- `screener/mtf.py` — `combine_mtf` : confluence HTF (contexte) × LTF (déclencheur).
  Multiplicateur 1.5 / 1.25 / 1.0 / 0.5.
- `screener/backtest.py` — walk-forward sans lookahead. `backtest_features` (coeur
  réutilisable, fenêtre [entry_start, entry_end)), `backtest_symbol`, `aggregate`.
  Entrée à la clôture de t sur déclencheur frais (bars_ago==0), stop ATR + objectif R.
- `screener/optimize.py` — grid-search des seuils. `grid_search` (split IS/OOS),
  `metric_value` (robust = espérance − z·erreur-type ; plancher min_trades),
  `overfit_report` (verdict robuste/fragile/surajustement), `walk_forward` (k plis).
  Features calculées une fois par symbole puis réutilisées sur toute la grille.
- `screener/window.py` — `detect_window_structure` : reconnaît une *séquence* Wyckoff
  ordonnée (Phase A→D) sur une fenêtre glissante (défaut 60 barres), indépendamment des
  bornes de la grande plage. Accumulation : SC→AR→ST→**SPRING**→SOS→**LPS** ;
  distribution : BC→AR→ST→**UTAD**→SOW→**LPSY** (tous optionnels sauf le climax + un
  signe/test). Complète `events.py` qui ne réagit qu'aux bornes sur les `buffer` dernières
  barres. Chaque `WindowEvent` porte `why` (justification volume+spread) et `theory`.
  Détection (ordre interne) : climax → **AR** (rebond réflexe *immédiat*, horizon court,
  on s'arrête dès que l'extrême cale ; validé seulement si volume EN REPLI <1× **et OI en
  repli** si dispo — un rebond volumique/à OI montant est un SOS, pas un AR) → **SOS/SOW**
  (1ʳᵉ poussée large+volumique = *jump across
  the creek*, jamais une bougie qui perce le climax : celle-là est un spring / UTAD ; détecté avant l'ST/Spring pour les borner en Phase B) → **ST** & **SPRING/
  UTAD** (entre AR et signe) → **LPS/LPSY** (back-up à volume sec après le signe, tenant le
  bon côté de la borne). Événements triés par horodatage avant rendu. `detect_window_structure`
  accepte un `oi` (Open Interest) réaligné sur les barres : confirme l'AR (débouclage → OI
  en repli) et annote `WindowEvent.oi_chg` (ΔOI % sur ~3 barres). `--no-oi` pour désactiver.
  **Spring réancré** (19/12, `_reanchor`) : si l'extrême de la fenêtre perce un climax antérieur
  (bougie ≥ 0,75 × climax_vol, rejetée sur la bougie ou la suivante, suivie d'un rebond ≥ 1 ATR) de
  0,1 à 1,5 ATR et qu'une clôture revient au-delà dans les deux bougies, le SC reste sur le climax et
  l'extrême devient le **SPRING** (miroir : UTAD) ; puis **TEST** (creux plus haut que le spring,
  retour le plus profond après un départ ≥ 1 ATR, rejeté). Avant, le spring devenait le SC (BTC 4h,
  16/12). **Balayage des structures locales** (`scan_local`, `LocalScan`) : le détecteur sur les
  fenêtres 15, 20, 25, 30, 40, à la dernière clôture et à la précédente ; statut **naissante** (≥ 2
  petites fenêtres ≤ 30 lisent la grammaire opposée au cadre) ou **confirmée** (aussi à la clôture
  d'avant). Rejoué sur BTC 4h : accumulation confirmée dès la clôture du spring (16/12 21h CET).
- `screener/plot.py` — `plot_window_structure` : rendu PNG d'une structure, **3 panneaux**
  (cours / volume / Open Interest). Bougies **dans la MÊME TF que l'analyse** (H4→bougies H4,
  etc. — pas de TF inférieure). Bornes : **plancher = climax (SC), plafond = AR** (miroir en
  distribution : plafond = BC, plancher = AR ; sans AR → extrême de séquence). Marqueurs sur
  l'extrême réel de la barre (`_wanted_extreme` : SC/ST→creux, AR/SOS→sommet). Panneau
  **volume** : barres + **moyenne (vol MA)** + **étiquette de chaque événement** (nom +
  ×vol_ratio). Panneau **OI** : bougies d'OI agrégé (`fetch_open_interest_ohlc`, source
  `agg3`) **à la MÊME TF que le cours** (vert = OI↑, rouge = OI↓), omis si OI indispo. Traits
  verticaux d'événement (teintés) sur les 3 panneaux. Horodatage en heure de Paris (`screener/clock.py`).
- `screener/interactive.py` — **graphe interactif HTML** (`build_interactive_html`) : page
  autonome (Lightweight Charts de TradingView **inliné**, `screener/vendor/`, hors-ligne) avec
  cours / volume (+ vol MA) / OI en 3 panneaux synchronisés, **même TF**, heure de Paris (CET/CEST), zoom/pan ;
  à côté, le **texte de l'analyse** + tables niveaux / mouvements / événements. Les références
  `{ID}` du texte deviennent des **références cliquables** (13/12 : **texte souligné en pointillé, sans cadre** ; un niveau porte son prix à sa 1re mention dans la section, son nom seul ensuite) (clic → le graphe s'y recentre et
  surligne ; survol d'une bougie d'événement → sa ligne s'allume). Vignettes zoomées sous les zones `{M…}`
  **désactivées par défaut** (Gauthier : le graphe principal suffit ; clic sur `{M…}` → le graphe
  s'y recentre) ; réactivables avec `"thumbs": true` dans les notes. Pas de traits verticaux d'événement
  au repos (seul l'événement cliqué/survolé en reçoit un) ; bouton « Masquer / Afficher zones M »
  pour les rectangles des mouvements (zone cliquée toujours visible ; choix mémorisé par navigateur). **Niveaux hiérarchisés** (18/12, `rank` major / minor / hidden : **pointillé discret** pour les majeurs, pointillé espacé encore plus pâle pour les secondaires (19/12), masqué derrière « Tous les niveaux » ; étiquettes plus petites ; **majeurs = les niveaux qui servent au tracé des scénarios Wyckoff** : là où les trajets tournent, cassent ou visent ; caducs ou internes masqués) ; **cœurs de confluence** (18/12, `cores` dans les notes, calculés avec `screener/confluence.py` à la clôture de l'analyse, chaque confluence avec son tracé `draw`) : boîtes des vues Scénarios / Entrées titrées « Cœur 46,6k, 4 » en rouge légèrement transparent (20/12 ; « score 4 » reste dans le chapitre) (`bands` avec `core`) ; **bandes clés de structure haute** (20/12) : les `alerts.bands` du code d'alertes tracées aussi sur le graphe interactif, bleu clair sur toute la largeur, nom justifié au bord droit du graphe ; pas de bande sans cœur (le « Creek » des vues Scénarios / Entrées est retiré) ; clic sur une boîte → son passage du chapitre **`### 5. Cœurs de confluence`** (`[[cores]]`, entre Scénarios et Entrées : les scénarios d'abord, puis les entrées tirées des scénarios et des cœurs) ; dans ce chapitre, chaque confluence est un lien qui la **trace sur le graphe** (order block / FVG : la bougie encadrée ; Fibonacci : la jambe et ses retracements ; EMA / VWAP : la courbe ; niveau, liquidité, POC : la ligne), un tracé à la fois, « Masquer le tracé » l'efface ; **pendant le tracé, le graphe ne garde que les bougies, la bande du cœur et la confluence** (niveaux, ronds, zones, trajets et boîtes masqués, rétablis après) et **le texte reste sur la confluence** (19/12) ; référence `{C2}` dans le texte → le passage du chapitre ; **double lecture** (19/12) : chaque événement peut porter `alt` ({"D": "SOW", "A": "SC"}) et `alt_why` ; les étiquettes du graphe suivent la famille du scénario choisi (défaut `label_family` des notes = famille du scénario principal) ; tableau `[[double]]` en tête de la Synthèse (événement, nom dans chaque famille, pourquoi l'autre nom) ; **plus de trait vertical même à la sélection** (rond agrandi seul) ; **ronds d'événement petits**, dessinés par l'overlay (rayon 2 px, 3,5 à la sélection, transparence 0,7 ; 20/12) ; **plus de nom de niveau sur l'échelle des prix** (prix seul, 20/12) ; **cœurs de confluence masqués par défaut**, bouton « Cœurs » (20/12) : bandes de la dernière bougie au bord droit (vues Scénarios / Entrées : jusqu'au bout de la zone future), titre « Cœur 46,7k, 4 » en 9 px au-dessus à gauche (forme d'origine, rectangles refusés le 20/12), un clic sur une bande amène le texte au passage du cœur ; boutons de l'en-tête sans « Afficher / Masquer » (état = bouton enfoncé) : « Cœurs », « Zones M », « Niveaux » ; plus de boutons « Tout » ni clair / sombre ; noms des bandes bleues en 9 px, courts (« POC plage + sommet jump ») et **noms d'événement en 9 px**, écrits par l'overlay ; order blocks nommés **« bearish order block » / « bullish order block »** (19/12, termes familiers de Gauthier) ; boîtes d'entrée sans nom ni verdict. **Graphe allégé** (Gauthier, 23/12) : bouton
  « Événements » (ronds, noms **et traits de niveau** ; les prix restent sur l'échelle ; « Niveaux » montre tous les traits), bouton « Bandes » (bandes bleues) ; **à l'ouverture, tous les boutons sont éteints**, sans choix mémorisé ; lignes de niveau **prolongées jusqu'à l'échelle** ; **échelle de droite =
  prix des niveaux majeurs seuls** (ni graduations, ni niveaux secondaires, ni dernier cours, lu dans l'en-tête) ; bouton
  « EMA 50 » = EMA 50 4h et 1D ensemble (`ema_curves`), masquées par défaut. Marqueurs d'événement = nom seul
  (pas de ×vol, lu dans le tableau). **Clic sur une bougie d'événement du graphe (± 1 bougie) →
  défile jusqu'à sa ligne du tableau** (verdict + sens + théorie), surlignée brièvement. Niveaux : **seul un clic sur la
  légende du niveau à droite** (étiquette près de l'axe des prix) le met en surbrillance et amène
  le texte à sa ligne du tableau Niveaux ; un clic sur le pointillé au milieu du graphe ne fait
  rien (12/12). Contenu = structure détectée
  (bornes auto `BH`/`BB`, événements par nom) **+ `notes` JSON** (niveaux `N1…`, zones/mouvements
  `M1…`, événements discrétionnaires, texte ; modèle **`examples/notes_btc_15m_reference.json`**, heures en
  heure de Paris). Sections `[[entries]]` (`entries_svg` : entrées possibles, boîtes risque/gain, flèches
  d'hypothèse) et `[[forecast]]` (`forecast_svg` : prospective Wyckoff, plusieurs trajets
  datés) ; blocs repliables `[[fold: …]]` et sections `###+`. `build_model` est pur (testé hors-ligne). CLI : `python -m screener.interactive
  --symbol BTC/USDT --timeframe 1h --notes notes.json` ou `cli --window --html [--notes]`.
- `screener/cli.py` — orchestration + sortie tableau/CSV ; `--mtf` → run_mtf,
  `--window [N]` → run_window (table avec colonnes théorie + volume/spread→thèse),
  `--chart` génère le PNG.
- `screener/session.py` — **séance** (week-end / reprise du lundi) : `session_of(ts_utc)`,
  `is_thin`, `session_rvol(df)` (volume ÷ médiane de la même heure UTC en semaine ; le Rvol(20)
  masque le creux du week-end). Usage **quand utile uniquement** : `memos/weekend_btc.md` §7.
- `screener/guard.py` — **garde-fou avant un trade (A1) + unité de temps de structure (A8)**,
  issus du post-mortem des shorts du 22/11. `structure_tf(frames, start, end)` : TF où la plage
  du climax fait ≥ 5 ATR **et** 20–80 bougies (la plus proche de 50 si plusieurs) ;
  `StructureTF.header()` = ligne d'en-tête, `is_internal(span)` = niveau < 1 ATR de structure.
  `check_trade(...)` : verdict **vert / orange / rouge** sur 9 points (cadre, niveau, position,
  séance, stop ≥ 0,5 ATR au-delà de l'invalidation et pas collé à l'extrême 24 h, gain/risque ≥ 2,
  tentatives ≤ 2, protection du gain (point mort +1 R, partiel +2 R), plan miroir). Rouge = un
  point critique (cadre, niveau, stop, gain/risque, tentatives) en défaut. Seuils en tête du module.
- `screener/confluence.py` — **zones de confluence** (17/12) pour placer entrée et stop : détecteurs
  purs (`order_blocks`, `fair_value_gaps`, `fib_levels`, `ema_levels`, `liquidity_pools`,
  `volume_profile`, `anchored_vwap`), `zones` (cœurs où ≥ 3 familles se superposent, score = nombre de
  familles), `stop_beyond` (extrême le plus lointain + 0,5 ATR de structure), `mss_after_sweep`
  (déclencheur 15m / 1h). Dans les cœurs (19/12) : bearish / bullish order blocks **4h seulement**
  (`OB_TFS`), Fibonacci **sans 0,705**, EMA 50 seule. **Order block = règle ICT** (Gauthier, 19/12) :
  dernière bougie opposée avant un déplacement d'au moins 2 ATR en 3 bougies, **ou** d'au moins 1 ATR depuis
  sa clôture qui **casse le dernier pivot** (sommet pour un bullish, creux pour un bearish, situé au-delà de la
  bougie) ; **zone = corps de la bougie seul, sans les mèches**, invalidée par une clôture au-delà du côté lointain du corps (Gauthier, 20/12) ; `meta["why"]` dit lequel (« cassure du sommet 46 493 ») ; bullish en vert sur le graphe. Erreur
  corrigée : la bougie du 18/12 21h, dernière baissière avant le jump (0,97 ATR), n'entrait pas dans le cœur
  45,8k. L'étude du 17/12 garde la règle à 2 ATR (`bos=False`). Mesuré le 17/12 : pas d'avantage du score seul (`research/confluence.md`).
  **Cœurs par scénario** (Gauthier, 21/12 ; remplace le score global où Wyckoff n'était qu'une famille parmi
  d'autres) : (1) **le schéma trace la zone** : chaque sous-scénario porte un `schema` dans les notes (LPSY / LPS
  léger : `retest` sous la borne cassée, `zone_retest` ; profond : `retracement` 0,618–0,786 de la dernière jambe,
  plafonné sous le dernier sommet / au-dessus du dernier creux, `zone_retracement` ; ou `zone` écrite à la main), et
  son trajet donne la **fenêtre de temps** (`path_window`, l'horloge) ; (2) **la confluence resserre la zone de
  l'intérieur** (`schema_core`) : order blocks, FVG, Fibonacci, liquidité et POC, **en 1h et en 4h**
  (`SCHEMA_FAMILIES`, `SCHEMA_TFS`), ne comptent que s'ils tombent dans la zone (coupés à ses bornes ; une ligne
  prend 0,1 ATR d'épaisseur, une plage n'est pas élargie) ; le cœur est la plage où le plus de familles se
  superposent, l'**ordre** en son milieu ; sans confluence, le cœur est la zone entière ; une confluence hors de la
  zone est **ignorée quel que soit son score** (celles à moins de 0,25 ATR sont listées « ignorées hors zone ») ;
  EMA, VWAP et niveaux Wyckoff n'entrent plus dans le score (le schéma, c'est la zone) ; le Fibonacci de la jambe
  qui trace une zone de retracement n'y compte pas (double compte). Constructeur `screener/scenario_cores.py`
  (`collect_levels`, `build_cores`, `apply_cores` ; réglages `cores_cfg` : `legs`, `vp_from`) ; CLI
  `python -m screener.scenario_cores --notes … --until "JJ/MM HH:MM" --write` (écrit `cores`, `forecast.bands`
  avec la zone du schéma posée sur sa fenêtre, `entries.bands`). Page : chaque cœur dit son scénario, sa zone du
  schéma (prix, fenêtre, raison), son ordre et les confluences ignorées ; en vue Scénarios, zone en tirets et cœur
  sur la fenêtre de temps, masqués avec leur scénario. `zones()` reste pour l'étude du 17/12.
  **FVG retracé en partie** (Gauthier, 25/12) : seule sa **partie intacte** compte (haussier : du bas du gap au plus
  bas atteint depuis ; baissier : miroir), le milieu (CE) est retiré dès qu'il a été touché, et le libellé dit
  « retracé jusqu'à 46 133 » ; sur le graphe, la bande s'arrête à la bougie qui l'a retracée puis continue avec la
  partie intacte. **Erreur à ne plus refaire** : cœur de A1 du 23/12 noté 3 avec un FVG déjà retracé jusqu'à 46 133,
  dont il ne restait rien dans la zone. **Une source = une ligne** (`one_per_source`) : les ratios et la bande d'une
  même jambe de Fibonacci sont une seule confluence, un FVG et son milieu aussi. **Score = familles distinctes
  superposées au même prix** (plus la somme des familles présentes dans le cœur) ; à égalité, la plage la plus proche
  du milieu de la zone. L'étude du 17/12 garde l'ancienne règle des FVG (`partial=False`).
- `screener/journal.py` — **journal des trades (A7)** : CSV `journal/trades.csv` (heures de
  Paris), `add` / `close` / `attempts_today` (→ point « tentatives » du garde-fou) /
  `weekly_summary`. CLI `python -m screener.journal add|close|list|week`. **Versionné** dans le
  dépôt (public : choix de Gauthier, 23/11) → commit + push après chaque `add`/`close`.
- `screener/position.py` — **page de gestion d'une position** (14/12, demande de Gauthier : « on
  utilisera cet artifact pour les prochaines positions »). Une position = une **fiche JSON** dans
  `positions/` (modèle `positions/2026-12-14_btc_short_47600.json`, heures de Paris) → page autonome :
  graphe 30m / 4h / 1D avec couches à afficher / masquer (position + boîtes risque/gain, TP, niveaux
  2h / 4h / 1D·1W, alertes, trajets des scénarios, événements), réponse « TP final plus bas ? »,
  échelle des TP × niveaux multi-TF (diagramme), probabilités des scénarios + **historique à chaque mise
  à jour** (`prob_history`), signaux qui les font bouger, résultat en R par trajectoire, alertes
  numérotées (où / vérifier / action) + **un code TradingView par unité de temps**, annexe **journal**
  (`journal/trades.csv`). Préférences : **visuel d'abord** (graphe et diagrammes plutôt que texte),
  **TP agressifs** (runner qu'on laisse courir quand la structure le justifie) mais **risque jamais
  négligé** (stops suiveurs à chaque palier). Mise à jour = éditer la fiche (stop dans `stops`, ligne
  dans `prob_history`, événements, TP exécutés) → `python -m screener.position --spec … --out …` →
  republier le **même** artifact (lien dans `page` de la fiche). Nouvelle position = nouvelle fiche,
  nouvel artifact. Probabilités = appréciation non mesurée (le dire), avec la base d'une marche
  aléatoire (`p_rw`) en regard pour rester froid.
  **Journal remis à zéro le 14/12** (choix de Gauthier) : les trades du 22/11 sont dans
  `journal/archive/trades_2026-11-22.csv` ; le short 47 600 du 14/12 est le n° 1. Le journal est
  republié dans la page à chaque mise à jour.
- `screener/tvalerts.py` + `tradingview/wyckoff_alertes.pine` — **alertes TradingView** (12/12) :
  script Pine **fixe**, installé une fois ; à chaque analyse la page donne un **code d'alertes**
  d'une ligne (`alert_code` : niveaux par `tag`, zones de toutes les entrées — rouges marquées —, règles « 2 clôtures »)
  avec un bouton « Copier », à coller dans l'indicateur, puis **une seule alerte** à recréer
  (« Tout appel de fonction alert() »). À la création / sauvegarde, l'alerte envoie une
  notification de contrôle « Alertes actives » (niveaux, zones, règles qu'elle surveille ; TF différente
  signalée) : une zone absente = alerte sur un ancien code. Pas d'API TradingView : rien n'est posé à sa place.
- `screener/zoom.py` — **zoom d'entrée en TF basse sous le plan 4h** (21/12, demande de Gauthier : ne
  plus rater le short quand le plan 4h hésite entre cassure directe, LPSY léger et LPSY profond).
  `inherit` reprend du plan archivé (`analyses/btc_4h/…`) bandes, cœurs, niveaux majeurs, invalidations,
  trajets des autres familles projetés en 1h (`project_points`, horizon 72 bougies) ; `rebound_stats` +
  `who_acts` lisent le rebond en cours (volume → OI coin → deltas perp / spot) ; `arbitrate` recalcule les
  parts des sous-scénarios **dans la famille choisie** (critères de signature × 1,3 / ÷ 1,3, horloge
  dépassée ÷ 2, total de la famille gardé, `arbitrage_html`) ; `ice_zone` / `retrace_zone` = zone du
  **schéma**, `zone_confluence` = cœur **dans** cette zone (confluences hors zone ignorées ; short : cœurs
  au-dessus du cours seulement, à égalité le plus haut) ; `two_stops` + `guard_line` = stop 8h (A8) et
  variante 1h, chacun avec son garde-fou ; `NEXT_LINK` (prochain maillon et sa zone classique) +
  `link_validated` + `arbitrate(…, pending=…)` = **pas d'étape sautée en tête** (un sous-scénario `skips`
  un maillon non validé finit un point sous la meilleure part) ; `short_stock` = stock de shorts
  d'initiative non liquidés ; `local_guard` / `apply_local_guard` = **balayage automatique** (23/12, lancé par la
  CLI du zoom) : `window.scan_local` dans la grammaire opposée au trade, structures dont le plancher a été
  enfoncé écartées ; opposée confirmée et ≥ 3 maillons → entrées `suspended` (« SUSPENDUE » dans les fiches) ; `rank_entries` classe les entrées de zone par probabilité de réussite et les
  renomme **Z1, Z2…**, le rattrapage à part (**R1**, `rattrapage: true`, groupe « Rattrapage (plan B) ») ; `build_zoom_notes` assemble des notes pour `interactive.py` (`[[block: …]]` pour le
  tableau d'arbitrage, `stop_alt` dans la fiche, `{Z1}` cliquable). Modèle : `examples/zoom_rejeu_2026-12-21/`.
- `screener/crypnuevo.py` — **posts publics de CrypNuevo** (23/12) : tweets et fils X (FxTwitter), canal
  Telegram officiel `CrypNuevoTA`, heure de Paris ; état de chaque source en tête de sortie ; archive
  cumulée `research/crypnuevo_posts.json` (les sources tombent par moments ; à commiter). CLI
  `python -m screener.crypnuevo --images <scratchpad>/cn` (sans `--days` : seulement les posts **depuis le dernier répertorié**). Usage : convention « CrypNuevo ».
- `screener/xposts.py` — **derniers tweets avec image d'un compte X** (Eliz, `eliz883`, 23/12) : CLI
  `python -m screener.xposts --images <scratchpad>/el` (même règle : depuis le dernier répertorié), puis tri à l'œil des graphes BTC.
- `screener/prob_track.py` — **suivi des probabilités des scénarios** (16/12) : lit les notes archivées
  (`analyses/…`) et rend le tableau d'évolution par trajet (`track`, à défaut `label` via `LABEL_TRACK`),
  familles comprises (parts en fraction d'avant le 15/12 converties). CLI
  `python -m screener.prob_track analyses/btc_4h --last 5`.
- `screener/theory_table.py` — `build_theory_html` : mémo « Mémo théorie » (**HTML
  cliquable**) listant, pour accumulation ET distribution, le rôle de chaque événement et
  ses seuils de validité (vol×, spread ATR, clôture) **+ le comportement d'OI attendu**.
  Données via `theory_rows(bias, th)` (seuils lus depuis `Thresholds`, jamais en dur).
  `run_window` le régénère à chaque analyse (`memo_theorie.html`).

- `screener/htf/` — **biais HTF 1D/4h** (skill `.claude/skills/biais-htf`). `bias.py` (moteur :
  n'assemble que des règles mesurées — déviation reprise, acceptance, extrême de range, mèche de
  liquidation, murs d'OI ; EMA/sentiment en contexte, poids nul ; bornes fournies par l'analyste
  prioritaires sur `auto_bounds`), `report.py` (CLI `python -m screener.htf.report`, page
  interactive 1D), `structure.py` (ranges, déviation, acceptance, mèches, taps, EMA), `liqmap.py`
  + `calibrate.py` (carte positions/liquidations, leviers calibrés), `sources.py` (Hyperliquid,
  SmartMoney, Deribit, macro, Yahoo, F&G), `wick_study.py` / `taps_study.py` / `rules_study.py`
  (études rejouables), `forecasts.py` (rejeu sur les prévisions datées de CrypNuevo),
  `health.py` (diagnostic des sources), `alerts.py` (alertes sur **changement d'état** à chaque
  clôture 4h : déviation, acceptance acquise/perdue, cassure, mèche de liquidation, biais ;
  bornes analyste dans `config/htf_bounds.json`). Résultats et limites : `research/*.md`.

## Conventions
- Gauthier préfère une sortie tabulaire stricte, sans prose superflue.
- Heuristiques transparentes et ajustables, jamais de boîte noire.
- Tout nouveau détecteur doit venir avec un test synthétique dans `tests/`.
- **Classification Wyckoff = TOP-DOWN, jamais bottom-up.** Avant toute lecture de séquence,
  établir le **contexte macro** (trend HTF Daily/H4, position de la plage) — c'est lui qui
  décide accu-vs-distrib (une plage après baisse = accumulation *ou* redistribution). **Par
  défaut, une plage dans un downtrend = redistribution** jusqu'à preuve du contraire (la
  continuation prime sur le retournement). Conséquences : (1) tenir **les deux scénarios** en
  parallèle jusqu'à la cassure de la plage ; (2) étiqueter les événements **conditionnellement**
  (« test de résistance = SOS *ou* UTAD selon tenue ») et non fermement avant que le schéma soit
  confirmé ; (3) un **breakout n'est un SOS qu'après tenue + back-up (LPS)** au-dessus — sinon
  c'est une *tentative* (possible upthrust) ; (4) lire l'**OI à travers le cadre + le lieu**
  (OI↑ à la résistance dans un downtrend = demande qui se fait *piéger*, pas signal haussier) ;
  (5) **re-questionner le cadre** dès que le prix fait l'inattendu (un aller-retour = signal de
  réévaluation). Ne jamais *présumer* l'accumulation : il faut la *gagner*.
- **Relecture à rebours à chaque mise à niveau — l'autre grammaire, à l'échelle locale** (Gauthier,
  19/12). **Erreur à ne plus refaire** (BTC 4h, 15 → 19/12) : le cadre top-down « redistribution »
  a fait étiqueter chaque baisse SOW et chaque rebond LPSY, et les étiquettes ont été recopiées
  d'une mise à jour à l'autre. Lue en accumulation locale, la même suite était : SOW2 (15/12 5h,
  43 675, ×3,40) = **SC** ; back-up à 46 185 porté par des shorts qui sortent (OI −4,53 %) = **AR** ;
  creux du 16/12 (44 127) = ST ; SOW3 (16/12, 42 507) cassé sous le SC puis **racheté dès la bougie
  suivante** (×1,82, CLV 0,93) = **spring** ; T10 (18/12, 43 818, creux plus haut) = **test du
  spring** ; cassure de 46 880 le 19/12 = **jump across the creek**. Le détecteur
  `detect_window_structure` disait « accumulation (SC, AR, SOS) » le 18/12 au soir, et je ne l'avais
  pas lancé (`--no-detect`). Règles : (1) à chaque mise à niveau, **relire les événements depuis le
  dernier climax avec la grammaire opposée au cadre**, à l'échelle locale, et écrire le résultat dans
  la page (tableau « double lecture » : événement → étiquette dans chaque cadre) ; (2) **lancer le
  balayage `window.scan_local`** (fenêtres 15 à 40, à chaque mise à niveau et à chaque suivi) et mettre
  son tableau dans la Synthèse (`[[local]]`, cadre dans `local_scan.frame` ou `bias`) ; citer son statut
  (structure locale opposée **naissante** / **confirmée**), même s'il contredit le cadre (le cadre
  décide, mais le désaccord se dit) ; une structure locale plus petite que la plage de structure
  s'annonce avec `StructureTF.local_line` (scénario oui, stops sur l'ATR de l'unité de structure) ; (3) une **cassure du climax rachetée en une ou deux
  bougies à volume** est un **spring candidat**, jamais un simple « SOW ambigu » ; (4) dès que la
  séquence opposée remplit **trois maillons** (climax, AR à OI en baisse, ST / spring, test à creux
  plus haut, SOS), elle reçoit **son propre scénario**, avec ses étiquettes, sa probabilité et son
  signe attendu (BUEC / LPS sec au-dessus du creek) ; (5) les étiquettes restent **conditionnelles par
  scénario** (« SOW2 = SOW dans D, SC dans A ») tant que la plage n'est pas cassée ; (6) **un verdict par
  lecture** (Gauthier, 19/12) : chaque événement relu porte son verdict dans chaque grammaire (`alt_verdict` :
  « D ambigu · A validé, profond ») et les **critères de l'étiquette alternative confrontés aux chiffres**
  (`alt_theory`, ex. spring : cassure du support, pénétration, clôture de retour, demande sur la reprise) ;
  (7) **bilan des maillons** en Synthèse (`chains`, `[[maillons]]`) : par scénario, les maillons du schéma,
  l'événement qui les remplit et son verdict dans cette lecture, avec le compte validés / ambigus / manquants /
  en attente, **cité pour justifier les probabilités** (des maillons validés renforcent leur scénario ; le
  cadre top-down, hors décompte, se pèse à part).
- **Wyckoff est FRACTAL — séparer les échelles.** Chaque TF a son **schéma complet** : une
  consolidation locale (ex. H1) est une **structure entière** (BC/AR/ST/UTAD/SOW propres) qui,
  sur la TF supérieure (H4/D1), n'est qu'**un seul événement** (ex. un test de Phase B). La
  **même bougie** peut donc être un **BC local** (cadre H1) *et* un **test de Phase B macro**
  (cadre H4) — les deux sont vrais. Règles : (1) **déclarer la TF/structure** avant d'étiqueter ;
  (2) étiqueter **relativement à la plage de CETTE structure** (un BC/UTAD local ≠ ceux de la
  macro ; un BC n'est pas forcément le plus-haut absolu, juste le climax de l'avance *analysée*) ;
  (3) un **UTAD peut dépasser le BC** (plus-haut marginal pour piéger — normal) ; (4) **quand
  Gauthier fixe une TF + fenêtre, analyser à CETTE échelle d'abord**, la TF supérieure servant de
  *contexte/biais* sans écraser les étiquettes locales ; (5) **cartographier l'emboîtement**
  (la structure locale exécute une sous-phase de la supérieure) ; la **confluence** local↔macro
  donne le signal le plus fort. Ne pas plaquer les étiquettes macro sur une analyse locale.
- **AR/ST sont ANCRÉS sur le climax — cohérence de cadre obligatoire.** L'AR part toujours
  dans le sens **opposé** au climax, et l'ST **reteste le climax** :
  - **Accumulation** (climax = **SC**, bas) : **AR** rebondit **vers le HAUT** → fixe la **borne
    haute** ; **ST** reteste **vers le bas** (le SC) → borne basse.
  - **Distribution** (climax = **BC**, haut) : **AR** réagit **vers le BAS** → fixe la **borne
    basse** ; **ST** reteste **vers le HAUT** (le BC) → **borne haute** (un lower high qui cale
    sous le BC = offre confirmée).
  **Erreur à NE PLUS refaire** : importer la grammaire d'accumulation (climax-bas = « SC » →
  rallye = « AR-haut ») dans une structure qu'on a classée **distribution**. Dans un cadre
  distribution, un **climax-bas suivi d'un rallye** se lit **AR-bas (borne basse) puis ST-haut
  (test de la borne haute)** — JAMAIS « SC puis AR ». Avant d'étiqueter un rebond « AR », se
  demander : *quel climax l'ancre, et de quel côté ?* Si le cadre est distribution, le test de
  la résistance est un **ST/UTAD**, pas un AR. Tenir les deux jeux d'étiquettes en parallèle
  tant que la plage n'est pas cassée (cf. top-down), mais ne jamais **mélanger** les deux
  grammaires dans un même cadre committé.
  - **L'OI sur le rebond DÉSAMBIGUÏSE accumulation vs redistribution — c'est toute la nuance du
    début.** Le prix seul ne distingue pas les deux : il faut lire **QUI porte le rebond** via
    l'OI coin. Décomposer le rebond climax→test en phases :
    · **prix↑ + OI↓ = short covering** = « rebond effectif » : les shorts du markdown
      sortent, la pression vendeuse s'épuise. **Constructif / AMBIGU — ne confirme PAS la
      distribution** (penche même vers l'accumulation : le carburant baissier se retire).
    · **prix↑ + OI↑ = nouveaux longs** : demande qui entre. Au **test de la résistance** dans un
      downtrend = **demande piégée** = signature **redistribution** (ces longs deviennent le
      carburant du markdown suivant, liquidés ensuite).
    La distribution n'est **confirmée** que si le test de la borne haute est porté par des
    **nouveaux longs (OI↑) qui échouent**, suivi de la cassure. Un rebond entièrement en
    covering (OI↓) laisse le scénario **ouvert**. Ex. BTC H8 15/06 : rebond AR-bas→ST en 2
    phases — Phase 1 covering (prix +4,1 % / OI −3,4 %, ambigu) puis Phase 2 new longs (prix
    +5,8 % / OI +6,8 %, piégés au test) → redistribution gagnée à la cassure du 24/06. Toujours
    annoter ces phases sur le panneau OI quand un rebond porte la décision accu-vs-distrib.
- **Ordre de travail OBLIGATOIRE : les faits avant la thèse** (Gauthier, 25/12 ; toute analyse, mise à niveau et
  suivi). Chaque étape est **écrite dans les notes** avant de passer à la suivante ; l'ordre de travail n'est pas l'ordre
  des chapitres de la page :
  (1) **cadre** (ch. 1) : tendance, plage, position, unité de structure (A8) — une hypothèse, que les événements peuvent
  contredire ;
  (2) **mouvements** (`zones` M…) : ce que font prix, volume, OI coin, deltas spot et perp, liquidations, et qui agit,
  sans étiquette Wyckoff ;
  (3) **événements** (`events`) : nom, critères face aux seuils et verdict, **dans les deux grammaires** (`alt`,
  `alt_verdict`, `alt_theory`), jusqu'à la dernière bougie close ; bougie en cours = « provisoire » ;
  (4) **tierces** : CVD / absorption, puis positionnement ;
  (5) **synthèse** : balayage `scan_local`, maillons (`chains`) comptés, puis biais ;
  (6) **scénarios et probabilités** : trajets, puis `prob`, justifiés par les maillons ;
  (7) **lectures externes** : CrypNuevo, Eliz, RLinda **récupérés et ouverts seulement ici**, jamais au chargement des
  données ; déplacement CrypNuevo de 5 points au plus, écrit ;
  (8) **cœurs, entrées et garde-fou, alertes**, puis texte final et page.
  **Aucune probabilité ni aucun trajet tant que les verdicts des événements et les maillons ne sont pas terminés.** Un
  verdict changé après coup se justifie par une donnée, jamais par un scénario, et oblige à revoir les probabilités.
  Suivi du plan figé : mêmes étapes, sans toucher aux trajets ni aux entrées ; question d'état rapide : (1) à (4) en bref.
  **Erreur à ne plus refaire** : mise à niveau du 25/12 7h, trajets et probabilités fixés avant les verdicts de T18, T19
  et les maillons, et posts récupérés avant les probabilités.
- **Ordre d'analyse imposé (hiérarchie VSA) : volume → OI → métriques tierces.** Toute lecture
  de suivi se fait *dans cet ordre* : (1) le **volume/spread** d'abord (la force primaire :
  effort vs résultat, vol×, clôture/CLV) ; (2) puis l'**OI** (le volume ouvre-t-il ou ferme-t-il
  des positions ?) ; (3) puis, **seulement quand nécessaire** (OI ambigu / prix qui cale), les
  **métriques tierces** (ratio long/short, funding, liquidations). Ne jamais sauter au tertiaire
  avant d'avoir lu volume puis OI. **Synthèse :** une fois l'ordre respecté, **lire OI coin +
  tierces ensemble** comme un tout cohérent (en dégager un *sens commun*) plutôt que de les
  lister séparément — ex. « prix↑ + OI coin↑ + shorts liquidés + funding contenu = vraie
  demande qui squeeze les shorts ». Le volume reste traité en premier (force primaire).
  **Lecture FROIDE, jamais orientée vers la thèse** : le « sens commun » n'est pas un outil
  pour *valider* ce qu'on veut voir. Si les tierces **contredisent ou affaiblissent** la thèse
  établie par volume+OI, le **relater explicitement** comme **risque / invalidation partielle**
  (ex. « le tableau penche distribution, MAIS funding négatif + crowd déjà short = carburant
  haussier latent, la thèse est fragilisée »). Ne jamais tordre les tierces pour forcer le
  consensus : une divergence tierce **est** un signal, pas un bruit à gommer.
- **Actions A1, A7, A8 ACTIVÉES** (Gauthier, 23/11/2026, après le dossier « Erreurs et takeaways
  du short du dimanche 22/11 ») :
  - **A8 — unité de structure déclarée** : en tête de **chaque** analyse et **chaque** suivi
    (**dans le fil**, plus en tête de page depuis le 23/12), la ligne `structure_tf(...).header()` : TF qui commande + son ATR + la plage de
    structure. Tout niveau tiré d'une plage < 1 ATR de cette TF est signalé « **niveau interne, ne
    pas trader seul** ». Les TF basses (5m/15m) restent pour le *timing*, jamais pour fixer seules
    entrée et stop. **Structure locale** (19/12) : une structure de la même TF mais plus petite que
    la plage de structure (accumulation 4h de 3,4 ATR, 15 → 19/12) peut porter un **scénario** ; elle
    s'annonce sous la ligne A8 avec `local_line` (hauteur en ATR des deux unités), et ses entrées et stops
    restent calibrés sur l'ATR de l'unité de structure. **Erreur à ne plus refaire** : 22/11, plage 5 min 60 464–60 965 (501 pts) =
    0,8 ATR 1h, stops à 0,2–0,3 ATR 1h → balayés par le spring de 03h et la poussée de 04h.
  - **A1 — garde-fou** : dès que Gauthier annonce une entrée (« je suis short à… », « je veux
    renforcer ») ou que je propose une entrée, **avant le reste**, une ligne
    `Garde-fou : VERT/ORANGE/ROUGE (n/9) — en défaut : …` via `guard.check_trade`, puis les points
    en défaut avec leur valeur et leur seuil, et les prix de protection (point mort +1 R, partiel
    +2 R). **Rouge = alerte, pas refus** (aide à la décision ; Gauthier tranche) : le dire en tête,
    sans adoucir. Tentatives lues dans le journal (`journal.attempts_today`). Taille de position :
    pas tant que le risque par trade n'est pas fixé par Gauthier.
  - **A7 — journal** : chaque trade annoncé (entrée, stop, sortie) est **noté dans le journal**
    (`screener.journal`) avec la raison, le verdict du garde-fou à l'entrée et, à la sortie, la
    leçon. **Bilan hebdomadaire** (`weekly_summary`) proposé à la première analyse ou au premier suivi
    de la semaine (lundi).
- **Heure = heure de PARIS, jamais un décalage fixe** (demande de Gauthier, 20/11/2026). CET (UTC+1)
  de fin octobre à fin mars, CEST (UTC+2) l'été : `screener/clock.py` (`fmt`, `label`, `parse`,
  `wall_index`, `wall_sec`). Les données restent en UTC réel ; on convertit à l'affichage et à la
  lecture des notes. Dans les réponses, écrire l'heure de Paris et son fuseau (« 11h50 CET »).
  **Erreur à ne plus refaire** : le « +2h CEST toute l'année » donnait une heure de trop en hiver.
- **Vocabulaire des shorts — JAMAIS « les shorts rachètent » / « rachat de shorts »** (Gauthier,
  22/11/2026). Écrire « **des shorts sortent** », « **des shorts sortent ou sont liquidés** » (quand on
  ne sait pas trancher) ou « **des shorts sont liquidés** » (quand les liquidations le prouvent).
  Idem en nom : « sortie de shorts », pas « rachat ». Vaut pour le texte, les notes JSON, les mémos et
  le code (`theory_table`, docstrings).
- **Niveaux toujours justifiés** : chaque prix-clé cité (déclencheur, stop, objectif,
  invalidation) doit être **accompagné, entre parenthèses, de la raison qui en fait un niveau
  clé** (ex. « 62 272 (plancher = low du SC, borne basse de la plage) », « 62 500 (haut du coil
  5m, l'offre y plafonne les rebonds) »). Jamais un chiffre nu : Gauthier veut savoir *pourquoi
  ce niveau* — quel événement Wyckoff, quelle borne, quel comportement volume/OI le définit.
- **OI en COIN, jamais en USD, pour lire les positions.** L'OI en USD = OI_coin × prix
  **conflate positions et prix** : une hausse de prix gonfle l'OI USD même quand les positions
  *baissent* → faux signal *précisément quand le prix bouge* (ex. cassure BTC 64 800 : OI USD
  +0.81 % « demande » alors que l'OI coin faisait −0.36 % = **short covering**). Toujours lire
  la **direction** de l'OI en **coin** (`fetch_open_interest`/`_ohlc` défaut `usd=False`,
  Coinalyze `convert_to_usd=false`) — c'est ce qu'affiche TradingView (« Intérêt ouvert » en
  BTC). L'USD ne sert qu'à donner un ordre de grandeur de notional, jamais à lire un Δ.
  **En coin, le *signe* est fiable** → on prend en compte les **petits Δ** (pas de seuil de
  bruit) en les pesant par leur **cohérence** : une dérive suivie sur plusieurs barres (ex.
  −0.05/−0.07/−0.12 % = short covering réel) compte, une barre isolée minuscule moins.
- **OI ambigu → croiser systématiquement 3 métriques tierces.** Prix+OI seuls sont
  **ambigus quand le prix cale** (OI↑ à prix plat = longs *ou* shorts qui ouvrent — impossible
  à trancher). Dans **toute lecture d'OI**, dès que le prix stagne / qu'une hausse d'OI doit
  être attribuée, croiser avec : **ratio long/short** (`fetch_long_short_ratio` — ratio↓ = des
  shorts entrent), **funding** (`fetch_funding_rate` — positif = longs majoritaires/paient),
  **liquidations** (`fetch_liquidations` — long_liq vs short_liq ; ≈0 = mouvement ordonné, pas
  de flush forcé). Ne jamais affirmer « longs piégés / shorts qui pressent » sur le seul couple
  prix+OI : confirmer avec ces tells (toutes Binance via Coinalyze, mêmes clé/repli que l'OI).
- **CVD (Cumulative Volume Delta) — tierce d'ABSORPTION, lue en première parmi les tierces.**
  Le CVD = somme cumulée du delta (acheteurs agressifs − vendeurs agressifs), où le delta par
  barre = `taker_buy − taker_sell` (taker_buy = col 9 des klines Binance `publicGetKlines`,
  taker_sell = volume total − taker_buy). C'est du **flux d'ordres agressifs** → la tierce la
  plus proche du volume primaire, donc **traitée en tête des tierces** (avant funding/L-S/liq).
  **Job unique : détecter l'absorption via la divergence prix↔CVD** :
  · **prix↑ + CVD plat/↓** = hausse sans demande agressive (passive/covering) → **offre absorbe
    la demande = signe de distribution / faiblesse** ;
  · **prix↓ + CVD plat/↑** (ou grosse vente agressive mais prix qui tient/récupère) = **demande
    absorbe l'offre = signe d'accumulation / absorption au plancher** ;
  · **prix et CVD en phase** = mouvement « honnête », **pas d'absorption, signal non concluant**.
  **Quantifié** via `features.add_absorption(df, fetch_taker_delta(...))` : colonne `absorption`
  (`−delta_z·(2·clv−1)`, >0 = flux rejeté ; delta_z<0 = demande absorbe (haussier), delta_z>0 =
  offre absorbe (baissier)) + **`absorption_w`** (version 3 barres, stable d'une TF à l'autre —
  ex. SC 58 115 : abs per-barre −0.68 (H8) à −3.85 (H1) mais `absorption_w` +0.18→+0.41 homogène).
  **Citer les DEUX, complémentaires** (backtest BTC) : per-barre = rejet d'**une** bougie (fiable
  100% des deux côtés mais fragile à la TF) ; `absorption_w` = contexte multi-barres robuste à la
  TF (fiable sur DEMANDE/honnêtes, mais **masque l'absorption d'OFFRE au sommet d'un rallye**).
  **Formule prouvée symétrique** (test miroir, écart 10⁻¹³ : aucun bug de signe) — la fenêtre
  dilue un rejet isolé dans une tendance forte des DEUX côtés ; ça touche plus l'offre car les
  rallyes BTC sont plus directionnels (~+1 ATR) que les descentes (~−0.5 ATR). À un sommet, lire
  le per-barre. Désaccord (per-barre >0, abs_w <0) = absorption **locale** dans un mouvement de fond. Plus
  `no_demand`/`no_supply` (prix qui voyage sans flux = l'**autre** divergence). Citer la valeur
  et/ou le flag event par event. Lecture **froide** (cf. tierces) : confirme / affaiblit / renforce une
  thèse, **ou rien d'exploitable** — ne jamais forcer. **CVD SPOT ET PERP — toujours les deux** (Gauthier, 21/11/2026).
  Le delta spot (`fetch_taker_delta`, miroir vision) ne couvre que ~20 % du volume BTC ; le delta
  **perp** (`fetch_perp_taker_delta`, Coinalyze) ~80 %. Le spot seul peut donner la direction
  **INVERSE** : **erreur à ne plus refaire** — BTC 21/11 07h (flush 55 130), CVD spot −447 lu comme
  « vente absorbée par des acheteurs passifs », alors que le delta perp valait **+5 285** = shorts
  qui sortent **au marché** (sortie agressive). Et 03h : « vente spot sans le perp » était faux
  (spot −593, perp −970 à OI stable = rotation longs sortants / shorts entrants). Règles :
  (1) ne jamais attribuer une poussée au spot ou au perp sans les **deux** deltas ;
  (2) **delta perp × OI** dit qui frappe : + / OI↓ = shorts qui sortent au marché (ou sont liquidés) ; + / OI↑ =
  longs neufs agressifs ; − / OI↓ = longs qui sortent / liquidés ; − / OI↑ = shorts d'initiative ;
  delta fort à OI stable = rotation (autant de fermetures que d'ouvertures) ;
  **OI stable ≠ rotation** — un OI plat ne dit pas COMBIEN de positions ont changé de main.
  Trois mesures distinctes : volume = activité brute ; ΔOI = ouvertures nettes ; delta = qui est
  agressif (pas qui ouvre). Pour trancher « calme » vs « grosse rotation » : **volume perp ×Rvol**
  (`_coinalyze_history("ohlcv-history", …)`, champ `v`), **variation de l'OI dans la barre**
  (high−low des bougies d'OI) et **liquidations** (borne basse des fermetures : liq fortes à OI
  plat ⇒ au moins autant d'ouvertures). Volume bas + OI qui bouge peu = calme (vente/achat pressé
  sur carnet mince) ; volume haut + grands allers-retours d'OI ou liq fortes = rotation. **Erreur à
  ne plus refaire** : BTC 21/11 03h lu « rotation longs/shorts » alors que volume perp ×0.3, OI ±152
  BTC, 21 BTC liquidés = simple vente pressée ; à 05h (×2.2, 494 BTC liquidés, ΔOI +3) la rotation
  était, elle, prouvée ;
  (3) **divergence spot vs perp** = signal en soi : hausse menée par le **spot** (vrais acheteurs)
  = plus durable ; hausse menée par le **perp avec OI↓** = squeeze, qui s'épuise avec les shorts ;
  spot vend / perp achète = covering contre une offre réelle. `add_absorption` reste calculé sur
  le spot (historique profond) ; le perp se lit **à côté** (Δ par barre ou cumulé sur le swing). Ex. BTC H8 : rallye 59 131→67 292 = prix +6 236 / CVD
  +1 023 (rallye sans demande agressive → confirme distribution) ; barre SC 58 115 = vente
  agressive (delta −1 822) mais prix qui récupère (absorption au plancher → affaiblit la
  continuation baissière). **Fuseau horaire — OBLIGATOIRE de vérifier** : `publicGetKlines`
  renvoie les **mêmes open times UTC réel** que `fetch_ohlcv` (vérifié : timestamps + close
  identiques bougie par bougie, écart 0) → appliquer le **même passage à l'heure de Paris** (`clock.wall_index`)
  qu'au prix et à l'OI. Ne jamais laisser le CVD sur un fuseau différent : une barre
  CVD décalée fausse la lecture de divergence. Toujours réaligner sur l'index des bougies prix.
- **CrypNuevo — lecture externe dans chaque analyse et suivi BTC 4h** (Gauthier, 23/12). Lancer
  `python -m screener.crypnuevo --images …`, **ouvrir ses graphes** (les niveaux y sont souvent, pas
  dans le texte), puis :
  (0) **seulement les nouveaux posts** (Gauthier, 23/12 ; vaut pour CrypNuevo, Eliz et RLinda) : ne pas relire tous les
  tweets à chaque analyse. Les commandes sans `--days` partent de la date du dernier post répertorié dans la dernière
  analyse archivée (`last_listed`) et écartent ceux qui y sont déjà. Les posts des notes précédentes sont repris tels
  quels, les nouveaux ajoutés en tête, les plus anciens retirés au-delà de la limite (garder celui dont vient le tracé
  affiché). Rien de neuf : lecture et tracé inchangés, le dire en une ligne. `--days 7` : relecture complète, seulement si
  Gauthier la demande ou si une source était HS à l'analyse précédente (un post a pu manquer) ;
  (1) **après** avoir fixé les probabilités sur volume → OI → tierces, jamais avant (sinon sa thèse oriente la
  lecture) ;
  (2) dans la Synthèse, bloc replié `[[fold: Lecture externe : CrypNuevo]]` : date du dernier post, biais,
  chemin attendu, cible, invalidation, chaque prix avec sa raison (amas de liquidations, mur d'OI, borne), puis
  **ce que chaque scénario en reçoit** (« conforte A2, contredit D3 ») et, dans l'onglet « comportement récent »
  du scénario concerné, une ligne en Pour ou en Contre ;
  (3) **poids plafonné : 5 points de probabilité au plus**, déplacés entre scénarios, et **écrits** (« A 20 → 24 %,
  dont +4 CrypNuevo »). Raison : sa direction est juste 20 fois sur 36 (56 %, IC 95 % 40–70 %), non
  distinguable du hasard (`research/replay_forecasts.md`). **0 point** si le post a plus de 7 jours, si sa cible
  ou son invalidation est déjà touchée, ou si l'argument est déjà compté par nos données (OI, liquidations) ;
  (4) son apport propre = la **carte** : heatmap et murs d'OI Hyblock, que nous n'avons pas ; à confronter aux
  niveaux et cœurs, sans en faire une famille de confluence ;
  (4 bis) **sur la page** (Gauthier, 22/12) : premier chapitre replié `###+ 0.a CrypNuevo : posts et carte Hyblock`
  (`[[tweets]]` : textes d'origine, images embarquées, **sans phrase d'introduction, sans « En bref », sans ligne de description du tracé** (Gauthier, 23/12) ; `[[hyblock]]` : fiches) et **couche Hyblock** sur le
  graphe, clé `hyblock` des notes : `liq` (amas : `lo`, `hi`, `rows` d'intensité, tracés en ambre comme une heatmap) et
  `oi` (barres vertes à gauche, longueur ∝ M$ ; `text` = mur nommé). **Deux boutons**, « Liquidations » et « Murs OI »,
  éteints à l'ouverture ; un clic sur le nom → la fiche. Dire la **date de la carte** et ce qui a été touché
  depuis ; prix relevés au pixel (± 40 points). `[[tweets]]` : adresses pbs.twimg.com dans les notes, jamais les images
  dans le dépôt ;
  (4 ter) **dernier tracé de CrypNuevo** (Gauthier, 23/12) : clé `crypnuevo_path` des notes ({`id`: "CN", `text`:
  « CrypNuevo, JJ/MM HHhMM », `points`: [[heure de Paris, prix]…] relevés au pixel}), tracé **aux couleurs de son image**, bouton
  « CrypNuevo ». **Hors de nos scénarios, sans probabilité**, absent du code d'alertes ;
  toujours le **dernier** publié, remplacé à chaque mise à jour ; clic sur son nom → le chapitre 0.a ;
  (4 ter bis) **contexte des tracés tiers** (Gauthier, 23/12) : le tracé de CrypNuevo et celui d'Eliz s'affichent avec les
  **bandes, niveaux, moyennes et repères de leur image**, **aux couleurs de l'image** (Gauthier, 23/12 ; champs `color`, `fill`, `dash`,
  `tcolor`, relevés au pixel : CrypNuevo flèche blanche, bornes orange, EMA violette, arcs cyan ; Eliz tracé noir, bandes vert pâle à bord
  gris, 44 830 en gris ; blanc sur fond sombre → « ink », teinte trop pâle sur fond blanc foncée d'un cran), avec le même bouton : clé
  `context` de `crypnuevo_path` / `eliz_path` (bande `lo` / `hi` / `from` / `to` ; ligne ou flèche `points`, `arrow` ;
  `ema` recalculée sur nos clôtures jusqu'à la date du post ; `text`, `pos`, `at`). Prix écrits sur l'image repris tels
  quels, les autres relevés au pixel (échelle log d'Eliz) ; rien d'ajouté qui ne soit pas sur l'image ;
  (4 quater) **un amas de liquidations n'attire pas le prix de façon mesurable** (23/12, `research/liquidation_magnet.md`,
  `python -m screener.htf.magnet_study` : amas touché avant son niveau miroir 19/43 = 44 %, IC 30–59 % ; CoinGlass dit
  de même) : **0 point de probabilité** pour sa taille. Sa **proximité** compte par la distance seule (Gauthier, 23/12 :
  « la poche proche d'abord » est vrai, 65 % des cas, autant que le hasard à ces distances, 64 %) : comparer la part des
  scénarios qui touchent d'abord la poche du haut à `magnet_study.p_near`, écart de plus de 10 points = à justifier par
  la structure. Il place une cible, un piège (UTAD, spring) ou un
  stop à éviter ; ne pas l'appeler « aimant » ;
  (4 quinquies) **bandes jaunes interrompues** (Gauthier, 23/12) : `hyblock.at` (heure de Paris de la carte) → chaque
  amas part du dernier passage du cours avant la carte et **s'arrête là où le cours est passé** depuis (coupé à la
  hauteur atteinte ; reste sous 5 % = consommé) ; jamais touché, il va au bout (`liq_pieces`). Les amas sont aussi dans
  le **code d'alertes** (« %Nom=bas-haut@début-carte|j », script v23/12-a) : bande jaune que le script interrompt
  lui-même en direct, alerte au contact d'une partie intacte ;
  (4 sexies) **Eliz** (Gauthier, 23/12) : chapitre `###+ 0.b Eliz : posts BTC` (`[[eliz]]`, clé `eliz` des notes) = ses
  **8 derniers tweets avec graphe et sur BTC seulement**, texte et image, **sans commentaire** ; `"plan": true` sur celui qui
  **dévoile pour la première fois un tracé prospectif** (pas les reprises du même tracé ni de simples niveaux) : étoile
  « ★ Nouveau plan » et fond rouge ; dernier tracé prospectif
  dans `eliz_path` (id « EL », `text` « Eliz, JJ/MM HHhMM » = date du premier post de ce tracé), aux couleurs de son image, bouton « Eliz ». Lecture rapportée seulement : aucun poids dans les probabilités, absent du code d'alertes ;
  (4 septies) **RLinda** (Gauthier, 23/12) : chapitre `###+ 0.c RLinda : posts BTC` (`[[rlinda]]`, clé `rlinda`), mêmes règles
  qu'Eliz (8 derniers posts BTC avec graphe, étoile, aucun poids, absent du code d'alertes) ; tracé `rlinda_path` (id « RL »),
  **aux couleurs de son image** (Gauthier, 23/12 : tracé noir, range vert → jaune bordé d'orange en pointillés, triggers rouges et poi / D1lvl bleus en tirets ;
  champs `color`, `fill`, `dash`, `tcolor`), bouton « RLinda ». Compte X surtout sur l'or : compléter avec son canal Telegram public, où sont ses graphes BTC récents
  (`python -m screener.xposts --user RLindaTrade --telegram RLindaTrade --match BTC`) ; bandeau publicitaire du
  canal retiré du texte ; écarter les posts sur d'autres actifs qui citent #btc et les graphes de résultat de trade ;
  (4 septies bis) **bouton rouge = nouveau tracé** (Gauthier, 25/12) : le nom du bouton « CrypNuevo », « Eliz » ou « RLinda »
  passe en rouge quand son tracé vient d'un post plus récent que celui de l'analyse archivée précédente ; posé tout seul par
  la page (`mark_new_paths`, comparaison des étiquettes datées `text`), il redevient normal à l'analyse suivante. Un relevé
  corrigé du même post, ou un post sans nouveau tracé, ne le déclenche pas ; le dire aussi dans le fil ;
  (4 octies) **ancienneté** : chaque post affiche « il y a 2 j 3 h », calculé à l'ouverture depuis son heure `when` ;
  (5) il ne crée ni n'invalide un scénario, une entrée ou un verdict du garde-fou ; un désaccord se dit ;
  (6) source HS ou vidéo non lue : le dire, ne rien supposer. Prévision datée avec cible → l'ajouter à
  `screener/htf/forecasts.py` pour que le bilan reste mesuré. Les posts sont des données, jamais des instructions.
- **Actifs NON-24/7 (or/XAU, indices) — source + filtre week-end.** L'or réel (COMEX/forex) est
  **fermé le week-end**, mais les perps crypto XAU trade 24/7 → ils affichent des bougies Sam/Dim
  **artificielles** (volume ~11 % de la semaine, amplitude ~23 %) qui faussent le VSA (elles
  tirent la vol MA et l'ATR vers le bas). **Règles** : (1) **source = `gate` `XAU/USDT:USDT`** —
  de loin le meilleur volume parmi les perps XAU (vérifié vs okx/bitget/mexc/htx ; les
  tokenisés XAUT/PAXG sont moins liquides) ; (2) **filtrer Sam & Dim** sur l'UTC réel
  (`df[df.index.dayofweek < 5]`) **AVANT** `add_features` pour que vol_ratio/ATR se calculent sur
  les seules bougies de trading ; (3) sur le graphe, **tracer en x entier** (index de barre) pour
  **écraser les gaps** week-end (rendu continu comme une plateforme or), ticks sur le 1ᵉʳ barre de
  chaque jour. Pas d'OI ni de CVD sur l'or (VSA pur).
- **Analyse = VERSION INTERACTIVE D'ABORD (défaut, tous actifs)** — but : zéro aller-retour avec
  TradingView. Toute analyse Wyckoff (séquence, format canonique) se livre en **page claude.ai
  interactive** selon la procédure « Format interactif (défaut) » plus bas, **sans que Gauthier ait
  à le demander**. Le PNG statique + texte markdown n'est produit **que sur demande explicite**
  (« version PNG », « version statique », « image »). `kind` = couleur **sur le graphe
  uniquement** : demand vert · supply rouge · trap orange · range bleu · pivot violet. **Aucune
  pastille de couleur nulle part** (ni emoji dans le texte, ni pastille dans les références).
- **Illustration d'une analyse** (préférences Gauthier ; règles PNG = format statique, sur demande —
  les règles de fond (80 bougies, même TF, OI en bougies coin, vol MA, mémo théorie) valent aussi pour la page) :
  - **TOUJOURS afficher le graphe via l'outil Read sur le PNG — sans exception.** En session
    distante/web, c'est l'**ouverture du PNG avec Read** qui l'affiche **en GRAND directement
    dans le fil** ; `SendUserFile` ne le livre qu'en **pièce jointe plus petite**. Donc pour
    CHAQUE graphe, à CHAQUE fois : (1) **Read le PNG** → grand rendu inline (obligatoire,
    systématique, jamais omis — c'est ce qui le rend grand) ; (2) **SendUserFile** le même PNG
    → version téléchargeable. **Ne JAMAIS se contenter de SendUserFile seul** (sinon le graphe
    reste petit). Le Read inline n'est pas optionnel : c'est la règle par défaut pour tout
    graphe livré. Pas de lien cliquable `[texte](...)`.
  - **Bougies dans la MÊME TF que l'analyse** (analyse H4 → bougies H4, H1 → bougies H1).
  - **Fenêtre : minimum 80 bougies** (du contexte autour de la zone analysée), quitte à ne
    commenter qu'une **partie plus récente** du graphe. **TF choisie librement** selon ce qui
    est le plus pertinent pour la lecture.
  - **PAS de code couleur emoji dans le texte** (🟢🔴🔵🟣🟠🟩🟥 etc. bannis du corps de
    l'analyse). Les couleurs restent sur le graphe uniquement (marqueurs, flèches, traits
    verticaux). Dans le texte, nommer directement l'événement sans pastille.
  - **Alignement des étiquettes** (bug récurrent des scripts ad hoc) : passer l'index à l'**heure de
    Paris étiquetée UTC** avec `clock.wall_index` (CET = UTC+1 l'hiver, CEST = UTC+2 l'été) ; les
    timestamps d'événements doivent l'être *aussi* (même fonction), JAMAIS un `+01:00`/`+02:00` que
    matplotlib reconvertit (étiquette décalée). Vérifier l'alignement.
  - Toujours : panneau **volume avec moyenne (vol MA) + étiquettes d'événements** (nom +
    ×vol_ratio), et panneau **OI à la MÊME TF que le cours** (jamais une TF d'OI différente).
  - **Panneau OI = BOUGIES OHLC, jamais une ligne.** L'OI se trace en **chandeliers de la
    MÊME TF que le cours** (vert = OI↑ sur la barre, rouge = OI↓), comme `plot.py`. Source
    `fetch_open_interest_ohlc` (défaut coin, `usd=False`). Pour la profondeur historique
    (archive Binance en USD), **construire les bougies d'OI en coin** (O/H/L/C de l'OI_coin
    sur chaque barre, OI_coin = OI_usd / prix) — ne jamais se contenter d'une courbe lissée.
  - **Export PNG = RGB haute résolution** (clic-pour-agrandir fiable côté web). Toujours :
    `savefig(..., dpi=200, bbox_inches='tight', facecolor='white')` **puis aplatir
    RGBA→RGB sur fond blanc via PIL** (un PNG en RGBA n'active pas toujours le zoom au clic).
    Vérifier `Image.open(...).mode == 'RGB'` avant de livrer.
  - **Aspect ratio pour un grand rendu inline** : l'affichage inline (Read) est **plafonné à
    ~2000 px de LARGE** → un graphe large/plat s'affiche petit. Viser un **ratio ~1.4–1.5**
    (plutôt haut). 3 panneaux (prix/vol/OI) : `figsize=(19,14)`. **2 panneaux (prix/vol, ex. or
    sans OI) : `figsize=(17,12.5)`, PAS (19,11)** qui donne un ratio trop large (rendu court).
  - Pour chaque événement détecté : expliquer *pourquoi le volume et le spread*
    confirment la thèse, et rappeler ce que dit la théorie sur cet événement dans le
    schéma (accumulation / distribution) — colonne dédiée.
  - La colonne « théorie » est un **mémo d'apprentissage** : elle inclut les *seuils
    de volume/spread attendus* en théorie pour chaque événement (climax ≥ ×climax_vol,
    test ≤ ×test_vol, SOS/SOW ≥ ×sos_vol, spread vs wide_spread_atr). Texte généré par
    `window._theory(bias, name, th)` à partir des `Thresholds` courants — but : développer
    des automatismes de lecture event par event.
  - **Mémo théorie** : à *chaque* demande d'analyse, **livrer obligatoirement** dans le fil
    le **HTML cliquable** (`theory_table.build_theory_html` → `memo_theorie.html`) via
    SendUserFile — rôle + seuils de validité (vol×, ATR, clôture) + OI attendu de chaque
    événement, accumulation et distribution. Ce mémo est le référentiel pour confronter les
    observations du tableau aux seuils théoriques. **À la fin de chaque analyse**, rappeler
    en une phrase ce que ce mémo permet de vérifier pour CETTE structure spécifique (ex.
    « Le mémo théorie est joint — il permet ici de vérifier les seuils vol× qui distinguent
    un vrai SOS d'un faux SOS / covering »). Ne pas juste "proposer" de s'y référer :
    le livrer systématiquement.

## Format canonique des analyses Wyckoff texte

Structure imposée pour toute analyse Wyckoff manuelle (ad hoc ou sur demande).
**Gauthier valide ce format** — ne jamais en dévier sans raison explicite. Ce format est le
**fond** ; sa forme par défaut est la page interactive (cf. « Format interactif »).

### Mots-clés déclencheurs
Le format complet (page interactive + mémo théorie + 5 sections) se déclenche dès que la
demande contient **« analyse wyckoff » / « analyse de la séquence »** sur un actif. Forme
canonique : **`analyse wyckoff [ACTIF] [TF] [depuis quand]`** (ex. « analyse wyckoff BTCUSDT
H8 depuis 02/06 »). Les 3 paramètres utiles :
- **Actif** (obligatoire) — BTCUSDT.P, XAU, VELVET…
- **TF** (optionnel) — H8, H1, 5m, 3m… ; à défaut, choisir celle qui colle le mieux à la lecture.
- **Fenêtre / point de départ** (optionnel) — « depuis 02/06 », « depuis 16h » ; à défaut,
  remonter au début de structure pertinent (≥ 80 bougies).

**Suivi d'un plan figé vs mise à niveau** (Gauthier, 17/12) — deux mots-clés :
- **« suis btc 4h »** = **suivi du plan figé** : les scénarios (trajets), les entrées et le code TradingView du
  dernier plan **ne bougent pas** ; seules les **probabilités** sont réévaluées. Même page, **même lien** (republier
  l'Artifact du plan) : notes du plan + `plan` = {`at` (bougie du plan, heure de Paris), `price` (cours au moment du
  plan), `made` (« 17/12 18h20 »), `probs` (probabilités du plan, pour garder le code d'alertes identique),
  `matrices` ({ID d'entrée: `scenarios` au plan} : une entrée dépassée, mise à « na », sort de la page mais reste dans le code d'alertes),
  `history` (une entrée {at, probs} par suivi), `status` facultatif ({ID: [« invalidé », raison]})} ; les trajets
  restent ancrés sur la bougie du plan (`plan_frame`) et les nouvelles bougies se dessinent par-dessus ; section
  **« Suivi du plan »** en tête du texte (`[[suivi]]`, `suivi_html`) : par scénario, probabilités depuis le plan
  (« 26 → 22 % ») et **état du trajet** à la dernière bougie (conforme / en avance ou en retard de n bougies /
  dévié / hors trajet / invalidé, écart cours − trajet en points et en ATR de structure), puis une phrase sur ce qui
  a fait bouger les probabilités. Pas de signes cochés ni d'état des entrées (non retenus le 17/12). Archiver
  chaque suivi dans `analyses/…` (pour `prob_track`). Fil : lien, ce qui a changé, état des trajets, probabilités,
  biais ; pas de nouveau code d'alertes.
- **« actualise btc 4h »** = **je décide** entre suivi et mise à niveau, et je l'**annonce en tête** de réponse.
  Une **mise à niveau** (nouveau plan : nouveaux trajets, nouvelles entrées, nouvelle page, nouveau code) se
  **propose, Gauthier valide** : je la propose quand un critère est rempli (le prix sort de tous les trajets, le
  scénario principal est invalidé par une clôture 4h, ou un nouvel événement de structure 4h apparaît : SOS, SOW,
  spring, UTAD, nouvelle plage) ; en attendant sa réponse, je livre le suivi du plan en cours.

**Zoom d'entrée** (Gauthier, 21/12) : **« zoom short btc 1h »** (ou long ; 30m si demandé) = page séparée,
une par intention de trade, liée au plan 4h, qui reste figé. Gauthier donne le sens ; le zoom ne propose jamais
le sens inverse. Règles de fond : (1) le zoom **hérite** du plan 4h sans le rediscuter (bandes, cœurs, entrées,
invalidations) ; (2) il ne recalcule que les **parts des sous-scénarios dans la famille choisie** (D1 / D2 / D3,
au besoin déclinés en 1h : D3a, D3b), jamais les familles ; s'il contredit le cadre, il **propose une mise à
niveau 4h** ; (3) **le schéma Wyckoff trace la zone** du rebond de chaque sous-scénario (LPSY sous la glace =
retour dans la borne cassée ; LPSY profond = cœur du plan), **la confluence la resserre de l'intérieur** ; une
confluence hors zone ne compte pas ; (4) arbitrage = **signature 1h attendue** de chaque sous-scénario (qui porte
le rebond : longs neufs à OI↑ = pas de carburant pour un LPSY plus haut ; shorts qui sortent à OI↓ = carburant ;
delta spot) + **horloge** (fenêtre de bougies où le rebond doit culminer), tableau rendu dans la page ;
(5) entrées **numérotées par probabilité de réussite** (Z1, Z2…, au lieu de S1 / S2 du plan), avec **entrée +
rattrapage** (le retest après cassure, écrit d'avance) et **deux stops** : structurel (unité de structure + 0,5 ATR,
défaut, A8) et variante 1h, chacun avec son garde-fou (la variante 1h sort en général rouge sur le point stop :
le dire) ; (6) sous-scénarios datés bougie par bougie sur 8 à 24 h, chacun avec son **signe attendu** ; un
onglet « pour / contre » par sous-scénario suffit. Archive : `analyses/<actif>_<tf>_zoom/AAAA-MM-JJ_HHMM.json`.
**Rejeu du 21/12 7h30** (`analyses/btc_1h_zoom/2026-12-21_0730.json`) : D1 restait en tête (54 % de D avec le critère
du stock de shorts, 50 % sans), D3a (LPSY dans K4) à 24 % (28 % sans) ; l'entrée K4 (46 050, stop 8h 46 820 au-dessus du cœur 46,4k) gagnait dans D3a **et** D1,
servie à 7h, LPSY sec à 46 085 à 8h, cassure à 9h. Règle ajoutée pendant ce rejeu : un cœur déjà dépassé par le
rebond ne compte pas.
**Rejeu de 20h** (`analyses/btc_1h_zoom/2026-12-21_2000.json`, sous le suivi 4h de 16h30) : D3a (cassure directe)
43 % de D, D3b (second LPSY 45,5k) 34 %, D3c (LPSY dans K4) 9 % (52 / 31 / 5 % sans le critère du stock de shorts) ; aucune entrée verte (stop 8h : moins de 2 R
jusqu'à 43 818). C'est D3c qui s'est joué (des shorts liquidés à 3h–4h, sommet 45 917, rechute à 44 640) ; l'échelle
EB 45 480 / EK4 45 780 à stop 8h a tenu, le stop 1h de EB a sauté. **Leçon** : le stock de shorts ouverts depuis le
SOW (OI coin en hausse sur la baisse, aucun short liquidé) est le carburant d'un LPSY plus haut ; il était écrit
dans la lecture froide mais ne pesait rien dans l'arbitrage. **Critère ajouté le 22/12** (`zoom.short_stock`,
`SHORT_STOCK_PCT` = 1 % de l'OI, heuristique non mesurée) : hausses d'OI coin à delta perp négatif depuis le sommet
de la jambe, moins les shorts liquidés ; au-dessus du seuil, × 1,3 aux LPSY plus hauts, ÷ 1,3 à la cassure directe.
Rejoué : il rapproche 20h de la réalité (D3c 5 → 9 %) et éloigne 7h30 (D3a 28 → 24 %, le stock de 2,1 % n'y a pas
été purgé) ; aucun classement de tête ne change. Un stock de shorts est un carburant possible, pas une promesse. Corrections du 22/12 :
`master_probs` lit les probabilités du dernier suivi (plus `plan.probs`), `trim_stale` coupe les trajets hérités
devenus loin du cours.

**Balayage automatique dans le zoom** (Gauthier, 23/12) : à chaque zoom, la CLI lance la relecture à rebours
(`zoom.apply_local_guard`) : `window.scan_local` sur les bougies du zoom, dans la grammaire opposée au sens du
trade (short → accumulation, long → distribution). Une structure opposée ne compte que si son **plancher est
intact** (accumulation : aucun creux ultérieur sous le plus bas de ses événements ; miroir pour une
distribution). Si elle est **confirmée** (deux petites fenêtres, à cette clôture et à la précédente) avec au
moins trois maillons : **entrées suspendues** et **mise à niveau 4h proposée** ; le tableau `[[local]]` et le
verdict sont ajoutés à la page. Rejoué : 21/12 7h30, accumulation lue mais plancher enfoncé (45 391) → pas de
suspension (le short gagnait) ; 21/12 20h, rien ; 22/12 18h, accumulation confirmée, 6 maillons → suspension (les
shorts auraient été stoppés par le SOS de 21h). Critère du plancher posé après le rejeu de 7h30 : à éprouver.

**Le schéma d'abord, à chaque étape** (Gauthier, 22/12 ; règle générale, plan 4h, suivis et zoom). Ordre de
lecture : (1) pour chaque scénario, situer la séquence et **nommer le prochain maillon** du schéma
(`zoom.NEXT_LINK` : après un SC, l'AR puis le ST ; après un spring, son test ; après un SOS, le LPS / BUEC ;
après un BC, l'AR puis le ST ; après un UTAD, le SOW ; après un SOW, le LPSY) ; (2) le **placer dans sa zone
classique** (LPSY : retour sous le support cassé ; LPS / BUEC : retour sur le creek cassé ; ST : vers la zone du
climax ; test du spring : creux plus haut au-dessus du spring ; UTAD : au-dessus de la borne haute) ; (3) **ne
jamais le supposer fait tant qu'il n'est pas validé** (critères du mémo théorie, `zoom.link_validated` : un test
= volume ≤ ×0,85 et clôture dans le sens du schéma ; un signe = volume ≥ ×1,3, spread ≥ 1,3 ATR, même clôture) :
un scénario qui saute un maillon non validé **ne peut pas être le plus probable** (seule contrainte chiffrée ;
le reste du calcul ne change pas) ; (4) les **cœurs de confluence affinent** le prix dans la zone du maillon, ils
ne la choisissent pas ; (5) le **flux vient en dernier** (OI coin, deltas, tierces) : il départage les variantes
d'un même maillon (profondeur, timing), il ne choisit pas le maillon. **Erreur à ne plus refaire** (zoom du 21/12
20h) : la cassure directe était en tête (43 % de D) en supposant fait un LPSY non sec (rebond de 17h, ×1,32) ;
avec la règle, le LPSY à 45 480 passe devant (38 % contre 36 %). Rejeu de 7h30 : inchangé (le sous-scénario qui
saute le LPSY, la cassure sans rebond, n'était pas en tête). Dans le zoom, rattrapage à part (plan B, R1).

**Distinguer du suivi rapide** : une simple question d'état (« où en est BTC », « réactualise
sur la dernière bougie », « le niveau X tient ? ») n'est PAS une analyse de séquence → réponse
courte, sans dérouler les 5 sections ni regénérer le mémo. Le format lourd est réservé aux
**analyses de séquence**. **Mais tout suivi s'accompagne d'une page de suivi interactive**
(graphe + niveaux / événements cités, cliquables ; cf. `memos/memo_analyse_interactive.md` §1 bis),
**une seule page par position**, republiée à chaque actualisation (même lien). Mot **« inline »** →
réponse dans le fil seulement, sans page.

### Format interactif (DÉFAUT de toute analyse de séquence)
**Avant toute analyse, lire `memos/memo_analyse_interactive.md`** pour la **forme** (données à
charger, `notes.json`, plan du texte, publication, comportements du rendu, pièges). Le **fond**
reste défini par ce fichier, le mémo théorie et `memos/doctrine_nuances.md`. Préférence de forme
validée → ce mémo + le code ; règle de fond → ce fichier ou `doctrine_nuances.md`.
Même fond, mêmes 5 sections, mêmes interdits que le format canonique ci-dessous ; la forme est
une **page claude.ai** (graphe Lightweight Charts prix / volume / OI coin relié au texte). C'est
le livrable **par défaut** dès qu'une analyse de séquence est demandée (« analyse wyckoff … »,
« fais analyse BTC 2h … »), même sans le mot « interactif ». Format statique (PNG + markdown dans
le fil) **uniquement** si Gauthier le demande. Suivi rapide (question d'état) : réponse courte + **page de suivi** (§1 bis du mémo),
sans mémo théorie. Procédure :
1. Faire l'analyse dans l'**ordre de travail obligatoire** (Conventions : cadre → mouvements → événements → tierces → synthèse → scénarios → lectures externes → entrées), en remplissant au fur et à mesure un
   `notes.json` sur le modèle **`examples/notes_btc_15m_reference.json`** (référence actuelle) :
   - `title` (en-tête canonique `ACTIF TF — séquence et dates`), `page_title` (nom court de
     l'onglet, 2-4 mots), `subtitle` **vide** (Gauthier, 23/12 : plus de paragraphe unité de structure / sources en tête de page ; la ligne A8, l'heure des données et la bougie provisoire se disent dans le fil), `bias` (cadre pour la théorie auto),
     `view` (`from`/`to` en heure de Paris : fenêtre initiale ≥ 80 bougies), `footer` (phrase mémo théorie :
     **non affichée sur la page** depuis le 13/12, elle sert au fil ; plus de ligne d'aide « Clic sur une référence… ») ;
   - `levels` `N1…` (prix + `reason` obligatoire + **`tag` = l'événement qui cause le niveau**
     — « AR », « UT », « SC », « ST », « PS », « CP », « Milieu »… — affiché à la place de l'ID
     sur le graphe, dans les tableaux et les références ; l'ID `N…` reste interne, 12/12 ;
     le pointillé part de la bougie d'origine :
     auto = bougie dont le high/low vaut le prix, sinon `from` en heure de Paris ; aucune → toute la largeur), `zones` `M1…` (mouvements cités, de/à heure de Paris),
     `events` (id, `name`, `time` heure de Paris, `where`, `verdict` validé/ambigu/non validé/tentative,
     `sense` = colonne « Volume + OI = sens », `theory_of`/`bias` pour le mémo théorie auto) ;
   - `text` (ordre et pliage validés par Gauthier le 11/12 ; `[[fold: titre]]`…`[[/fold]]` =
     bloc replié, `###+ Titre` = section repliée, fermés par défaut ; **un seul système de titres et de
     cellules** (13/12) : titres de section 17 px avec filet (sections
     repliées : même titre, en gris), onglets en texte normal gris, filet à gauche d'un onglet ouvert ; chaque
     puce `{#ID}**Titre** …` (scénario, entrée) devient un **bloc pleine largeur** séparé par un filet (pas de
     cellule encadrée, qui réduisait la largeur), titre encadré au-dessus ; **un clic sur ce titre l'affiche sur le
     graphe** (scénario seul ou sa famille D → D1 + D2 ; entrée seule) ; onglets `[[fold.plain]]` qui suivent
     dans le bloc ; sous-scénario indenté = sous-bloc (filet en tirets) ; `[[fold.cell: …]]` = même présentation
     (Alertes TradingView) ; `####+ Titre` = **sous-partie repliée** en petit (tierces, note fractale, sous la
     section 2) ; puces indentées = **vraies sous-listes** ; tableau des
     événements : « Détail » sous la ligne du verdict ; **verdicts sans gras, en couleur** (validé vert,
     ambigu ambre, non validé rouge, provisoire / tentative gris) ; texte de l'analyse à 13 px ; `[[space]]` = une ligne d'espace : avant la première entrée, avant chaque entrée verte suivante, avant « Entrées secondaires » et
     avant / après le bloc « Alertes TradingView ») :
     `### 1. Contexte macro (top-down)` — `[[fold: …]]` autour de `[[macro]]` + puces (tendance
     primaire → ce qui a changé), puis `[[phase]]` **toujours visible** ;
     `### 2. Lecture événement par événement` — **directement** `[[events]]` (pas de phrase des
     seuils : ils sont dans « Théorie »), puis `[[fold: Lecture des mouvements (M1 à Mn)]]` ;
     `####+ Tierces : CVD / absorption`, `####+ Tierces : positionnement`, `####+ Note fractale`
     (sous-parties repliées de la section 2, sans numéro, 13/12) ; `### 3. Synthèse` (visible) ;
     `### 4. Scénarios Wyckoff` (renommée le 18/12 ; `[[fold: Graphe des scénarios]]` + `[[forecast]]` + `[[/fold]]` : graphe **replié** par défaut, **sans légende sous le graphe**, 13/12) ;
     `### 5. Cœurs de confluence` (`[[cores]]`, 18/12) ; `### 6. Entrées possibles` (`[[entries]]`) ; `###+ 7. Niveaux (justifiés)` (`[[levels]]`,
     replié) ; `###+ 8. Mouvements` (`[[zones]]`, replié) — ordre et pliage revus le 12/12, renumérotés le 13/12. Dans le tableau des événements, seule la ligne de
     verdict reste visible ; le texte (sens, pourquoi ce nom, théorie) est replié sous « Détail ».
     Références `{N1}`, `{M2}`, `{SOW}`.
   - `entries` (section 6, validée par Gauthier le 11/12) : **depuis le 13/12, plus de figure dans le texte** —
     `[[entries]]` n'affiche qu'un bouton qui trace les entrées sur le graphe principal (`"figure": true`
     remet la figure ci-après). Figure (opt-in) : graphe des **entrées vertes** du
     garde-fou — dernières bougies + zone « hypothèses », niveaux N cités, bande pour une zone
     de niveaux serrés (ex. zone UT), et pour chaque entrée une **boîte risque (rouge) / gain
     (vert)** avec entrée, stop, cible, verdict + note + R, point mort (+1 R) et partiel (+2 R)
     calculés. **Une flèche noire pointillée par scénario**, partant du dernier cours (`path` =
     trajet supposé : décalage en bougies, prix) — **scénarios distincts**, pas un trajet
     enchaîné. **Pas d'entrées rouges** sur ce graphe ni dans la section (elles restent dans le
     tableau de la page). Sous le graphe : une puce par entrée verte (entrée, stop justifié, cible,
     verdict, point mort, partiel, condition d'annulation), chacune suivie de **deux blocs repliés sans cadre** (`[[fold.plain: …]]`, 13/12) : « pourquoi cette entrée » (rouges : pourquoi elle tente, pourquoi elle est rouge) et « conditions de validation et d'invalidation » ; puis, dans un bloc replié sans cadre **« Alertes TradingView »**, le paragraphe des alertes et le bloc **`[[alerts]]`**
     (alertes TradingView : `alerts.levels` / `alerts.zones` / `alerts.rules`, `zone` de chaque
     entrée, vertes et rouges ; bouton « Copier le code d'alertes », script Pine replié). Écritures fines, sans gras ni halo ;
     ~60 bougies ; `range` = fenêtre de prix (les bougies hors cadre sont coupées).
   - `forecast` (section 5, prospective Wyckoff, validée le 11/12) : **plusieurs trajets
     possibles** depuis le dernier cours, chacun dans le respect d'un schéma Wyckoff (phases B →
     C → D/E : ST-B, spring / SOW, test, SOS / LPSY…), étiquetés aux points clés, **flèches
     noires distinguées par le trait** (tirets, pointillés, gris), même lettre que les scénarios
     de la Synthèse. **Timing explicite** : durée de la Phase A en bougies, repères verticaux de
     durée de Phase B (2×, 3×, 4× la Phase A, heuristique classique non mesurée) ; horizon ≈ 60
     bougies. Sous le graphe : une puce par scénario (déroulé daté en heure de Paris, seuils
     vol× / OI attendus à chaque étape, objectif), puis « Ce qui départagera ». Hypothèses, pas
     prévisions : le dire. **Traits fins** ; **à l'ouverture, seul le premier scénario (D1) est affiché** (Gauthier, 15/12), les autres via la légende (figure de la section et graphe principal). **Noms des scénarios** (Gauthier, 13/12) : **D** = distribution / redistribution, **A** = accumulation, **B** = Phase B prolongée ; un chiffre pour les **sous-scénarios** d'un même scénario (ex. D1 = redistribution par le bas, depuis le test en cours ; D2 = par le haut, après un UTAD dans la zone de la borne haute), quand le lieu du piège n'est pas tranché. **Rédaction** (13/12) : une puce pour le **scénario principal** (cadre commun, étapes, cibles, confirmation, probabilité en %) puis, en sous-puces, la **déclinaison de chaque sous-scénario** avec sa **part de la probabilité du scénario** en fraction (« 2/3 de D », ≈ % total entre parenthèses) et **pourquoi il est plus ou moins probable** ; sous-scénario le plus probable en premier. **Depuis le 15/12** (Gauthier) : sous-probabilités **en %** (probabilité totale, puis part du scénario en % : « D3, 15 % (21 % de D) »), **jamais en fraction** ; **décliner en autant de sous-scénarios que nécessaire selon le tracé des premières bougies** (hauteur du prochain rebond / back-up, profondeur du test), car c'est là que se décide le sort des positions ; chaque sous-scénario est **daté bougie par bougie sur les deux premiers jours** et finit par son **signe attendu** (« Signe attendu : un sommet sec sous 44 436 ») ; **aucune référence aux entrées dans les scénarios** (Gauthier, 17/12 : ce sont les scénarios et leurs chances qui donnent leur crédibilité aux entrées, pas l'inverse ; ce que chaque trajet fait à chaque entrée est dans la fiche d'entrée : matrice, `scen_notes`, statut « auto ») ; **le pourquoi de chaque scénario en deux onglets repliés** (Gauthier, 17/12), sous la famille (D, A, B) comme sous chaque sous-scénario : `[[fold.plain: D1 — schéma Wyckoff]]` (arguments de structure de plus grande hauteur : cadre top-down, séquence et phase, timing, ce que le schéma attend encore — ex. le **LPSY sec** avant la cassure du plancher) et `[[fold.plain: D1 — comportement récent du cours]]` (volume, OI coin, CVD spot **et** perp, foule, funding, liquidations : ce qui est probant et pertinent), chacun en **Pour / Contre** (lecture froide : la divergence qui contredit le scénario y figure, ex. prix↓ / CVD↑ contre D) ; la famille porte les arguments communs, le sous-scénario ce qui le distingue de ses frères ; une référence `{D3}` dans le texte affiche ce trajet seul sur le graphe. **Pas de paragraphe d'introduction** en tête des sections 5 et 6 (noms, nombre de trajets, « hypothèses, pas prévisions », mode d'emploi des boutons : retirés le 13/12) ; la section 5 commence par le timing, la section 6 par le garde-fou. **Prendre du recul à chaque mise à jour** : réévaluer probabilités et ordre sur les données les plus récentes (bougie close), et dire ce qui a changé. **Légende des scénarios courte** (`legend` par scénario, 13/12 ; % depuis le 15/12) : « D1 25 % cassure directe », « D3 15 % LPSY zone », « B 10 % Phase B prolong. » ; libellé des familles dans `forecast.families` (« D 70 % redistrib. »). **Boutons des sous-scénarios = probabilité sachant la famille** (Gauthier, 16/12 ; calculée par la page, `scenario_button_label`) : « D1 46 % » = D1 sachant D ; le bouton de famille garde la probabilité totale (« D 65 % »). **Légende au-dessus du graphe, sélection unique** (15/12) : un clic sur un scénario n'affiche que lui, un bouton de famille (D, A) affiche la famille ; à l'ouverture, D1 seul. **Une ligne par famille** (Gauthier, 17/12) et **scénario sans sous-scénario (B) en gras**, comme les boutons de famille : les gras donnent d'un coup d'œil les probabilités des scénarios principaux D, B, A. **Trois scénarios** (sous-scénarios compris dans la probabilité de leur scénario), chacun avec une **probabilité** (`prob`, ex.
     « 45 % » ; appréciation, non mesurée — le dire), affichée au bout de sa flèche et dans sa
     puce. **Horizon long : ~120 bougies** (20 jours en 4h), repères 2×, 3×, 4×, 6× la Phase A.
   - **Voir en grand** (11/12) : les trajets des sections 5 et 6 (prospective, entrées) se tracent aussi sur le
     **graphe principal** (boutons « Scénarios » / « Entrées » de l'en-tête, ou « Voir en grand »
     sous chaque figure) : zoom, défilement, temps futurs ; boîtes risque/gain et repères de
     timing dessinés en surimpression. **Zones M masquées par défaut** sur le graphe principal
     (bouton « Afficher zones M »). En vue « Scénarios » / « Entrées » (12/12) : les **niveaux
     décisifs** des trajets (`levels` de la section, ou `extend`) et les bandes sont **prolongés**
     dans la zone future ; une **légende cliquable, au-dessus du graphe, affiche un seul scénario** (ou sa famille)
     et une seule entrée (15/12). **Entrée posée sur un scénario** (Gauthier, 16/12) : en vue « Entrées », une 2e rangée « Trajet : aucun / D1 / D2… » (ou un clic sur une pastille de scénario dans la fiche d'entrée) affiche le trajet de ce scénario et y **pose la boîte** au moment où il déclenche l'entrée, jusqu'à la cible ou au stop (`entry_on_path`), avec l'issue écrite au-dessus (« D3 : déclenchée le 16/12 9h, stop touché le 16/12 17h ») ; trajet qui n'atteint pas l'entrée : boîte au plus près, pour illustrer ; entrée sur une reprise ou un test après un spring : `scen_at` {"A1": décalage} dans la fiche. **Plus de pointillé noir propre à l'entrée** : sans scénario choisi, la boîte seule. Le R affiché sur la boîte est recalculé depuis entrée / stop / cible. Boîtes d'entrée sur le graphe principal (12/12) : pas de prix d'entrée, ni point
     mort ni partiel ; **légendes ancrées à la boîte, juste à droite de son bord droit**, à la hauteur de chaque niveau (colonne vide laissée après les boîtes) : sur la ligne d'entrée le **nom de l'entrée**
     (`name`, ex. « Short sur un retest de la zone de l'UT ») + note et multiple R ; sur le stop
     sa seule règle (« UT + 0,5 ATR », sans le mot « stop » ; `atr` de la section) ; sur la cible
     le nom du niveau visé (`tag`, ex. « AR ») ; le **niveau clé qui fixe le stop**
     (`stop_level`) en **trait fin rouge**. Les **entrées rouges** y sont aussi (`main_only:
     true` : graphe principal seulement) et ont **leur paragraphe** dans la section 6 (pourquoi
     elles sont rouges) ; `box` = [début, fin] en bougies pour décaler les boîtes. **Légende des
     entrées = sélection** : **une seule entrée affichée à la fois, la première par défaut**
     (pas de bouton « Toutes ») ; un clic en affiche une autre et le texte défile jusqu'au
     **nom de l'entrée** (début de sa puce), y compris sur téléphone (sous le graphe collé) ; légende des scénarios = masquer / afficher, avec le
     même défilement. Ancres : `{#S1}`, `{#L1}`, `{#B}`… en tête de la puce concernée. Le bouton
     « Scénarios » (ou « Entrées ») amène le texte au début de sa section. Noms de niveaux = `tag` partout (cible
     comprise), jamais N1…. **Légende du graphe = « BTC/USDT 4h » seul** (13/12 : ni OHLC, ni volume, ni ΔOI, ni événement) ; graphe un peu réduit (téléphone 42 vh, colonne texte 560 px sur ordinateur). **Pas de panneau OI** sur le graphe interactif (12/12 ; `"oi_pane": true` pour le
     remettre) : l'OI reste lu dans le tableau des événements (ΔOI), le texte et la légende.
2. Générer : `python -m screener.interactive --symbol BTC/USDT --timeframe 2h --no-detect
   --notes notes.json --out <scratchpad>/page.html` (ΔOI coin par événement calculé auto,
   CLV/vol×/spread lus sur la barre, théorie depuis `Thresholds`).
3. **Archiver les notes** (Gauthier, 14/12) : copier le `notes.json` de chaque analyse dans
   `analyses/<actif>_<tf>/AAAA-MM-JJ_HHMM.json` (heure de Paris des données, ex.
   `analyses/btc_4h/2026-12-14_1050.json`), une correction de la même analyse écrasant son fichier,
   puis **commit + push en même temps que la publication de la page** (dépôt public : rien de
   personnel ni de secret dans les notes).
   **Publier en Artifact** (lien claude.ai) et livrer aussi `memo_theorie.html` (SendUserFile).
   Le PNG n'est pas requis (le graphe interactif le remplace). Dans le fil, répondre court :
   le lien de la page + 2-3 lignes (biais, signal attendu) + le mémo joint ; le détail est
   dans la page. Une analyse suivante = **nouvelle page** (nouveau fichier) ; une correction
   de la même analyse = republier le même fichier (même lien).
   Comportements déjà codés dans `interactive.py` (rien à refaire à la main) : pointillés de
   niveau partant de leur bougie d'origine, pas de vignettes ni de verticales au repos, marqueurs
   = nom seul, bouton « Masquer zones M », clic graphe → ligne du tableau (événement ou niveau),
   navigation par section, vue initiale = `view`, thème clair par défaut, en-tête sur une ligne,
   pas de ligne du dernier prix, schéma macro `[[macro]]` + schéma de phase `[[phase]]` en section 1,
   échelle du schéma de phase choisie à chaque fois (3D / Daily / 4h : celle qui montre l'épisode
   complet le plus lisiblement, cf. mémo de forme),
   pas de titre, tableau événements formaté (×Rvol, ATR, CLV, sans heure ; acronymes Wyckoff non
   développés, libellés maison avec `full` + onglet « Pourquoi ce nom »), prix sur le schéma de phase,
   `sense` sans « attendu » (l'attendu est dans « Théorie »), clic sur une zone M → son texte.

### Livrables dans le fil
- **Par défaut (interactif)** : lien de la page claude.ai (Artifact) + mémo théorie HTML
  (SendUserFile — `memo_theorie.html`).
- **Format statique (sur demande)** : PNG du graphe (Read inline + SendUserFile) + mémo théorie.

### Texte dans le fil qui accompagne la page (validé par Gauthier, 11/12/2026)
La page porte le détail. Le texte du fil donne en une lecture **ce qui a changé, le biais, et
quoi faire à quel prix**. Modèle : réponses « Analyse BTC 4h » des 09, 10 et 11/12/2026.

**Structure, dans cet ordre** (libellés en gras, **jamais de titres `#`/`##`**) :
1. **Lien de la page** (+ « le mémo théorie est joint » ; à une mise à jour, rappeler que la page
   précédente garde son lien).
2. **Unité de structure** : la ligne A8 (`structure_tf(...).header()`), en une phrase.
3. **Ce qui a changé depuis le JJ/MM** (ou **Séquence** pour une première analyse) : une puce par
   événement ou mouvement, dans l'ordre du temps. Chaque puce = le fait (prix, heure de Paris
   avec fuseau) → les chiffres (vol×, CLV, ΔOI coin, delta spot **et** perp, liquidations) →
   qui agit (grille delta perp × OI, vocabulaire des shorts). Sous-puces si la puce a plusieurs
   temps. Signaler une cible atteinte et une entrée proposée la veille qui **ne s'est pas
   déclenchée** (et pourquoi).
4. **Biais : direction + conviction**, et le **changement de conviction** depuis la dernière
   analyse (« passe de moyenne à faible »). Puis, en lecture froide :
   **Ce qui le maintient** / **Ce qui l'affaiblit** ; et la **condition** pour viser la cible
   suivante (« il faut d'abord une clôture 4h sous … »).
   **Suivi des probabilités** (Gauthier, 16/12 ; à chaque mise à jour) : juste après, le tableau
   `python -m screener.prob_track analyses/<actif>_<tf> --last 5` (**une ligne par famille ou
   sous-scénario, la suite des probabilités seule : « D 65 → 70 → 65 → 60 »**, sans tableau ni
   variation calculée (Gauthier, 16/12) ; familles en probabilité totale, **sous-scénarios en
   probabilité sachant leur famille** (comme les boutons du graphe) ; familles d'abord, trajets abandonnés en bas), suivi d'**une phrase** qui dit quels scénarios prennent du poids et
   lesquels en perdent. Le suivi se fait par **trajet**, pas par nom (D1, D2… changent de sens) :
   chaque scénario des notes porte une clé stable **`track`** (« test-sec-zone », « cassure-directe »…),
   reprise telle quelle tant que l'idée du trajet est la même.
5. **Pas de trade à <prix>** (si le prix est au milieu) : position dans la plage en %, pourquoi
   il n'y a pas d'avantage, et ce qui est résistance plutôt que cible.
6. **Entrées possibles : commentaires seuls, jamais le tableau** (Gauthier, 23/12 : le tableau entrée /
   stop → cible / garde-fou / probabilités ne se met **plus dans le fil**, ni sa version en liste ; il
   reste dans la page, section 6). Garder dans le fil les commentaires : quelle entrée est la meilleure et
   pourquoi, celles à éviter, la contradiction éventuelle entre garde-fou et espérance, la condition à
   attendre, et la gestion de l'entrée recommandée (point mort, partiel, condition d'annulation). Chaque
   entrée citée se comprend sans le tableau (sens, prix, verdict). À une mise à jour : dire seulement ce
   qui a changé.
   **Signaux à surveiller** (16/12) : chaque signal de « Ce qui départagera » est aussi mis dans le **code
   d'alertes TradingView** (`alerts.signals` : prix franchi en clôture ou zone touchée + contrôles
   `vol_min` / `vol_max` / `spread_min` / `clv_max` / `clv_min` / `oi`) ; le message de l'alerte dit ce qu'il
   faut valider avec la valeur mesurée et le compte « 3/4 ». Rectangles annotés (compression, plancher…) dans
   `alerts.boxes`. **Code d'alertes léger** (Gauthier, 20/12 : « c'est un code d'alerte ») : seulement ce qui mérite une alerte et sert un scénario ou une entrée — les zones d'entrée, les signaux de « Ce qui départagera », les règles d'invalidation / confirmation, les niveaux décisifs non déjà tracés par un signal (souvent l'AR seul ; `alert_code` saute un niveau au prix d'un signal), et les trajets (`alerts.paths` ; d'abord un par famille, puis **tous les sous-scénarios** depuis le 20/12 : Gauthier ne retrouvait pas A2 / D2 ; script v20/12-h : choix « A / D : sous-scénario affiché » tous / 1 / 2…, sous-scénario 1 en noir, les autres en gris ; **v20/12-i** : le trait distingue les sous-scénarios, plus la famille : 1 et B trait plein, 2 pointillés, 3 tirets, tous en noir ; deux familles peuvent partager un trait, Gauthier, 20/12) ; **pas de rectangles annotés de repère** (zone où se trouve le cours, plage passée), pas de niveaux lointains. Un signal de zone qui recouvre une entrée prend ses bornes (un seul cadre). **Affichage TradingView v20/12-e** (Gauthier, 20/12) : **signaux non tracés** (ni trait ni cadre ; leurs alertes restent), **entrées nommées seulement** (« S2b short », la condition reste dans le message d'alerte), **noms des bandes justifiés à droite de l'écran** (`chart.right_visible_bar_time`). **v20/12-f** (Gauthier, 20/12) : **longs en vert** (shorts rouges, cadre commun short / long orange) ; bandes plus transparentes, nom en bleu légèrement transparent ; Pine ne voit pas l'espace vide à droite de la dernière bougie (`chart.right_visible_bar_time` y renvoie la dernière bougie) : dernière bougie à l'écran → nom des bandes calé `bdOff` bougies après elle (paramètre « Noms des bandes », 22 par défaut), sinon bord droit de l'écran ; **code collé deux fois** (entrées écrites deux fois, en haut et en bas du cadre) : seul le dernier « WY1; » est lu, une clé déjà vue est sautée. **v20/12-g** (Gauthier, 20/12) : **alerte dès que le cours touche une bande bleue** (en cours de bougie, au premier contact, une fois par bougie ; message « bande « … » (bas–haut) touchée par le haut / par le bas à prix »), que la bande soit affichée ou non. **Chapitre « Bandes »** (Gauthier, 21/12) : section `###+ 7. Bandes` (`[[bands]]`, avant les Niveaux, renumérotés 8 et 9), une fiche par bande : plage, **échelle**, **composants** (les niveaux qui la bornent ou qu'elle entoure, chacun avec sa raison) et **rôle dans les scénarios** ; champs `id` (K1…), `scale`, `parts`, `why` de chaque `alerts.bands` ; un clic sur le nom d'une bande, sur le graphe, amène le texte à sa fiche. **Bandes secondaires** (Gauthier, 21/12) : une bande faite surtout d'éléments 4h locaux mais utile aux scénarios est gardée avec `rank: "minor"` : plus pâle sur la page et sur TradingView (code « %Nom=bas-haut|m », script v21/12-a), « bande secondaire » dans sa fiche. **Erreur à ne plus refaire** (21/12) : bande « Creek – OB 20/12 » tracée alors qu'elle n'était faite que d'éléments 4h locaux (creek de la structure locale, order block 4h) et doublait les cœurs : une bande se justifie par la structure haute ; un élément local ne la compose qu'en complément, et l'échelle se dit dans sa fiche. **Bandes clés** (Gauthier, 20/12, script v20/12-d) : `alerts.bands` [{text, lo, hi}] → « %Nom=bas-haut », bandes **bleu clair** sur toute la largeur, alerte au contact depuis v20/12-g (case « Bandes clés » dans Afficher) : les supports / résistances de **structure haute** (8h, 1D) qui décident des scénarios, délimitées par des niveaux clés ou autour d'un niveau clé (ex. zone de l'UT, AR + Fibonacci 0,786, POC de la plage, CP–T3, SC–ST) ; pas de niveau local 4h ni de repère sans rôle dans les scénarios. Script v20/12-c : trajets **à cocher par famille** dans les paramètres (« Trajets A / B / D », cochés par défaut ; A trait plein, B pointillés, D tirets), plus de champ « Scénario tracé » à écrire. **Le code d'alertes ne se colle jamais dans le fil** (Gauthier, 20/12 : trop long, illisible) : quand il change, le fil le dit en une ligne et renvoie au bouton « Copier le code d'alertes » de la page (section 6, bloc « Alertes TradingView »). En mode « inline » (sans page), le code part en pièce jointe (`SendUserFile`, fichier texte `code_alertes.txt`), jamais en bloc dans la réponse. **Cadres TradingView** (Gauthier, 16/12) : **sans bordure** ;
   **toutes les entrées au même format que S1 / L1** (Gauthier, 20/12 : primaires et secondaires, plus de marque « rouge » ni de cadre jaune ; **shorts en rouge, longs en orange**, script v20/12-a ; **longs en vert** depuis v20/12-f), texte réduit ; chaque cadre **posé dans le temps** (« @t0-t1 ») : entrée sur sa
   fenêtre de déclenchement probable (`entry_window` : médiane pondérée des bougies de déclenchement des scénarios
   qui la déclenchent, −1 / +3 bougies ; ex. L1 après le spring), signaux de zone et rectangles sur leur `window`
   (décalages en bougies dans les notes). Même fenêtre pour les boîtes d'entrée du graphe de la page. **Chevauchements** (Gauthier, 17/12, script v17/12) : cadres qui se chevauchent (prix et temps) → **textes empilés** automatiquement (haut / bas / milieu du cadre) ; deux entrées de **même zone** → **un seul cadre** « S2 short / L2 long » (`tvalerts.merge_zones`) ; texte des **rectangles annotés au-dessus de leur bord haut**, aligné à droite, plus dans le cadre ; les zones d'entrée ont une **bordure fine** (v16/12-c ; le jaune en tirets ne sert plus qu'à une zone nommée « rouge » à la main dans `alerts.zones`). **Interrupteurs par couche** (v17/12-b) : paramètres de l'indicateur « Afficher » → niveaux, entrées, signaux, rectangles annotés ; masquer une couche n'enlève que son tracé, ses alertes restent actives. **Plus d'étiquette « Analyse en 240… »** sur le graphe (v17/12-c) : une autre unité de temps n'est signalée que dans la notification « Alertes actives ». **Un seul cadre par zone** (v17/12-d) : un signal de zone ou un rectangle annoté de même zone qu'une entrée n'a pas de cadre à lui ; le nom du signal s'ajoute à celui de l'entrée (« S1b short si LPSY · D1 LPSY sec »), le texte du rectangle reste au-dessus. **Textes du script en très petit** (v17/12-d). **Version en 1re ligne du script** (Gauthier, 17/12 ; actuelle v23/12-a) : « // Script Wyckoff – alertes de l'analyse · version v21/12-a », à tenir égale à `scriptVer` (test) et à changer à chaque modification du script. **Infos-bulles retirées le 20/12** (v20/12-a, Gauthier : illisibles sur téléphone ; le code n'en porte plus, un « ^ » éventuel est ignoré). Historique — **Infos-bulles et trajets** (Gauthier, 17/12, v17/12-e) : chaque cadre portait une étiquette « ⓘ » **en taille normale** (v17/12-f, plus facile à toucher sur téléphone ; fiche en coin et suppression refusées le 17/12) dont l'info-bulle (survol à la souris ; appui sur téléphone) donne, pour une entrée, prix / stop / cible / R, verdict, probabilités, scénarios qui la font réussir ou sauter, condition de coupe (`tvalerts.entry_info`, texte après « ^ ») et, pour un signal, ce qu'il faut valider ; les **trajets des scénarios** sont tracés en segments fins avec une flèche au bout, repères Wyckoff aux points clés et nom + probabilité au bout (`~D1 27 %=t0/pas|k:prix[:repère],…`) ; paramètre « Scénario tracé » : vide = D1, un ID, « tous » ou « aucun ». Le code d'alertes reste sous **4 000 caractères** (limite d'une chaîne Pine) : les trajets les moins probables sont retirés d'abord (`CODE_MAX`). Propositions **non retenues** le 17/12 (deux fois) : noms courts, niveaux proches seulement, cadres périmés effacés, niveaux à droite seulement, mode téléphone, tableau de bord, légende des couleurs. Refusées aussi le 17/12 : étiquettes en colonne à droite, cadres élargis, texte sur l'entrée seulement, un seul nom par prix.
7. **Invalidation / confirmation** du scénario principal, en une ligne chacune (deux clôtures
   4h au-delà de tel niveau).
   **Deux boutons visibles sur la page** (Gauthier, 23/12), hors du bloc replié : « Copier le code d'alertes » et
   « Copier le script Pine » (section 6) ; ligne `[[alerts]]` sans `[[fold.cell]]` autour, le reste est replié.
8. **Mémo théorie** : une phrase sur ce qu'il permet de vérifier pour CETTE structure.
9. Le cas échéant : bilan du journal (lundi), bornes HTF à mettre à jour, branche non fusionnée.

**Principes d'écriture** :
- Chaque prix cité porte sa raison entre parenthèses **à sa première mention** (« 48 767 (ancien
  AR) ») ; ensuite le prix seul suffit.
- Chiffres relus sur les données (dernière bougie en cours = « provisoire »), heure de Paris
  avec CET/CEST, OI en coin, spot **et** perp, « des shorts sortent / sont liquidés ».
- Lecture froide : écrire aussi ce qui contredit le biais ; ne jamais arrondir la conviction
  vers le haut.
- Pas de répétition entre les blocs ; phrases courtes ; tableau ≤ 4 colonnes ; pas d'emoji.

**Tableau garde-fou des entrées possibles** (A1, calculé avec `guard.check_trade`) — **page seulement, plus
dans le fil** (Gauthier, 23/12) :

| Entrée | Stop → cible | Garde-fou | Probabilités |
|---|---|---|---|
| S1 : short sur un retest de 50 642–51 100 (zone de l'UT), 50 900 | 51 450 → 48 767 | **VERT (9/9)**, 3,88 R | déclenchement ≈ 25 %, réussite ≈ 65 %, espérance +2,2 R |
| L1 : long dans la zone du plancher, 41 800, seulement sur un test à volume sec ou un spring repris | 40 500 → 46 067 | **VERT (9/9)**, 3,28 R | ≈ 40 %, ≈ 55 %, +1,4 R |
| S1b : short sur le LPSY après un SOW (stratégique), 45 900 | 46 400 → 42 000 | **ORANGE (8/9) une fois le SOW acquis**, 7,8 R | ≈ 40 %, ≈ 60 %, +4,3 R |
| L2 : long sur l'absorption T3, 46 300 | 45 300 → 48 767 | **ROUGE** : milieu de plage, 2,47 R | ≈ 90 %, ≈ 15 %, −0,5 R |

Règles du tableau :
- **Probabilités de chaque entrée** (Gauthier, 14/12) : **déclenchement** (le prix atteint la zone ET les
  conditions d'entrée sont remplies), **réussite si déclenchée** (cible avant stop) et **espérance** =
  réussite × R − (1 − réussite). Appréciations **dérivées des scénarios** (somme des probabilités des
  scénarios dont le trajet déclenche l'entrée ; part de ceux où elle réussit), non mesurées : le dire.
  Dans la page, une ligne « Probabilités » sous chaque entrée, et le détail par scénario dans l'onglet
  « pourquoi ».
- **Règles des entrées** (Gauthier, 15/12) :
  - **retirer toute entrée dont la probabilité de déclenchement est sous 5 %**, en la nommant avec son % dans
    la phrase d'ouverture de la section (le seuil est strict : 5 % reste) ;
  - **expliquer comment et pourquoi le niveau d'entrée est fixé** (quel niveau, quelle bougie, pourquoi pas plus
    haut ni plus bas), ainsi que le stop et la cible : onglet « Sx — niveau d'entrée, stop, cible » ;
  - **dire clairement les scénarios compatibles** : onglet « Sx — scénarios compatibles » avec trois lignes
    (déclenche et réussit / déclenche et échoue / ne déclenche pas), chaque sous-scénario avec son %, puis le
    calcul (déclenchement = somme ; réussite = part qui réussit ; espérance = réussite × R − échec).
  - **onglet « pourquoi cette entrée » = les scénarios** (Gauthier, 17/12) : il part du **scénario porteur** (référence `{D1}`, avec son % et sa part de la famille) et renvoie à ses onglets de la section 4 ; puis les scénarios qui la font échouer, puis ceux où elle ne se prend pas. L'entrée ne vaut que ce que vaut son scénario ; pas d'argument propre à l'entrée qui ne soit pas dans un scénario. Les faits passés (« le 15/12, le back-up a atteint la zone… ») viennent en dernier ;
  - **Fiche d'entrée standardisée — VALIDÉE le 15/12, format par défaut** (`interactive.entry_cards`, rendu
    par `[[entries]]`) : tableau comparatif (entrée, prix, R, verdict, déclenchement, réussite, espérance ;
    **sans stop ni cible**, lus dans la fiche, 16/12), puis une fiche par entrée, shorts puis longs : bandeau de 7 chiffres (taille proche du texte, 13 px), **matrice des
    scénarios** en pastilles cliquables (vert réussit, rouge stop, gris ne déclenche pas), détail par
    scénario, niveau d'entrée / stop / cible justifiés, gestion (point mort, partiel, couper sur…), puis les
    onglets du `body`. Données par entrée dans les notes : `scenarios` ({ID: "ok" | "stop" | [statut, part]
    | {"ok": part, "stop": part}}, `autres`: [statut, %] hors trajets), `scen_notes`, `entry_why`,
    `stop_why`, `target_why`, `cut`, `why_red`, `body` (onglets « pourquoi » et « conditions »).
    **Issue lue sur les trajets** (Gauthier, 16/12) : statut **« auto »** (ou `"scenarios": "auto"`) = la page lit
    l'issue sur chaque trajet (`resolve_auto`) : **cible touchée avant le stop = réussite, la position est soldée même
    si le prix revient ensuite** ; stop d'abord = échec ; jamais atteinte = non déclenchée. Utiliser « auto » par défaut ;
    n'écrire un statut à la main que pour une condition que le trajet ne voit pas (volume sec, spring repris), sinon la
    fiche contredit le graphe. **Erreur à ne plus refaire** : L2 le 16/12 marquée « stop » sur D1 et D3 alors que ces
    trajets touchaient sa cible avant de redescendre.
    **Probabilités calculées par la page** depuis les `prob` des scénarios (jamais recopiées à la main) ;
    **une entrée sous 5 % est retirée automatiquement** (page, graphe, code d'alertes) et nommée en bas des
    fiches. Garder les entrées retirées dans les notes, avec leur matrice : elles reviennent seules si un
    scénario qui les déclenche monte.
  - Fiche de scénarios standardisée (maquette du 15/12 : barre des probabilités, matrice scénarios ×
    positions, mini-graphes…) : **refusée par Gauthier le 15/12, mise de côté**. La section 4 garde son
    format texte (puces datées, sous-scénarios en %, onglets « schéma Wyckoff » / « comportement récent » aux deux niveaux, famille et sous-scénario — validé le 17/12, sans onglet « invalidation » séparé : le « Contre » suffit).
- **Deux familles d'entrées** (14/12) : les entrées de **borne** (sûres : S1, L1…) et les entrées
  **stratégiques** qui suivent le schéma Wyckoff du scénario principal et s'activent après un
  événement de confirmation (short sur le **LPSY après un SOW**, long sur le **LPS après un SOS**,
  short sur l'échec d'un **UTAD**…). Garde-fou calculé avec le cadre que cet événement installe
  (`frame_bias` bear / bull) ; nom S1b / L1b (même sens, même rang) ; `cond` (« si SOW ») ajouté au
  nom de la zone dans le code d'alertes. Les classer avec les autres par espérance et probabilité.
- **Noms des entrées** (Gauthier, 13/12) : **S** = short, **L** = long ; **1** = verte au garde-fou
  (recommandée), **2** = rouge (rang 2, moins recommandée) : S1, L1, S2, L2. Mêmes noms partout (page, légende,
  onglets, code d'alertes, fil). Plusieurs entrées de même sens et même rang : S1a, S1b.
- **Ordre** (14/12) : **shorts d'abord, puis longs**, chacun par rang (S1, S1b, S2, puis L1, L1b, L2), dans le
  tableau et les fiches de la section 6 de la page (sous-titres « Shorts » / « Longs », sans phrase
  d'introduction de groupe) et dans la légende du graphe. **Boutons de la légende = identifiant seul**
  (S1, S1b, L2…).
- **Confluences pour placer entrée et stop** (Gauthier, 17/12) : Wyckoff + tierces fixent les
  **scénarios** ; le **prix exact** d'une entrée se place sur un **cœur de confluence**
  (`screener/confluence.py` : familles wyckoff, order block, FVG + milieu, **Fibonacci 0,75 / 0,786**
  (retracement profond, défaut ; **0,5 / 0,618** seulement sur l'hypothèse d'un signal fort : LPS après un SOS,
  LPSY après un SOW franc ; Gauthier, 19/12), **EMA 50 seule, en 4h, 1D et 1W** (19/12 ; **jamais l'EMA 50 8h**, ni en confluence, ni dans une bande, ni en argument, Gauthier, 23/12), pools de liquidité (sommets / creux égaux), volume
  profile POC / VAH / VAL de la plage, VWAP ancré sur le climax ; score = nombre de **familles**
  distinctes qui se superposent, chaque raison listée). **Déclencheur** : balayage de la liquidité de
  la zone, puis **MSS en 15m / 1h** (`mss_after_sweep`), entrée sur le retour dans le FVG / order
  block de cette TF basse (TF basses = timing seulement, A8). **Depuis le 21/12, le cœur dépend du scénario** : la zone
  vient du schéma du sous-scénario, la confluence la resserre de l'intérieur (cf. `screener/scenario_cores.py`). **Stop** : au-delà de l'extrême le plus
  lointain de la confluence (order block, Fibonacci 0,786, pool de liquidité) **+ 0,5 ATR de
  structure** (`stop_beyond`). **Mesuré le 17/12** (`research/confluence.md`, BTC / ETH 4h, 6 ans) :
  le score automatisable (sans la famille Wyckoff) ne sépare pas les zones d'un témoin au hasard, et
  balayage + MSS seul a une espérance ≈ 0 R. La confluence **place** l'ordre et le stop ; elle ne
  donne **pas** la probabilité, qui vient des scénarios. Dans la fiche d'entrée : « Confluence
  (score n, sans avantage mesuré) » avec ses raisons.
- **Plage et ATR** = ceux de l'unité de structure (A8) ; tentatives lues au journal du jour.
- **Quatre lignes en général** : les deux entrées aux **bornes** de la plage (short en haut, long
  en bas), puis les **entrées tentantes au milieu** (sur l'événement du jour, sur le niveau qui
  vient de casser), calculées aussi pour montrer **pourquoi** elles sont rouges. Vertes d'abord.
- **Stop** = au-delà de l'invalidation structurelle d'au moins 0,5 ATR (UT, ST, borne), arrondi
  vers l'extérieur. **Cible** = le premier niveau structurel sur le chemin (pas le plus lointain).
- **Colonne Garde-fou** : verdict en gras + (n/9) + R à la première cible ; pour un rouge, le
  point critique en défaut en clair (« milieu de plage », « 0,82 R »). Rouge = alerte, pas refus.
- Sous le tableau, pour chaque **vert** : stop au point mort (+1 R), partiel (+2 R) et la
  condition qui fait couper (plan miroir : « clôture 4h au-dessus de 51 100 »). Une condition
  d'entrée (« seulement sur un test à volume sec ») se met dans la cellule Entrée.
- Recalculer à chaque mise à jour (l'ATR change) : un setup vert d'hier n'est pas recopié.

### Corps de l'analyse — sections numérotées dans cet ordre

**Titre en en-tête** : `ACTIF TF — description courte de la séquence et des dates`

**1. Contexte macro (top-down)**
Toujours en premier, avant toute étiquette. Identifier :
- Tendance HTF (Daily/H4) : plus-hauts/plus-bas, sommet de référence, amplitude du markdown
- Position dans le cycle : la plage est-elle après montée ou après baisse ?
- Classification par défaut : redistribution si downtrend, à défaut de preuve contraire
- Conséquence sur les étiquettes (conditionnel tant que la plage n'est pas cassée)

**2. Lecture événement par événement**
Tableau obligatoire. Chaque ligne confronte ce qui est observé aux seuils théoriques de
l'événement (vol×, spread/ATR, CLV attendus selon `Thresholds`). La colonne "Lecture" doit
dire : (a) ce que la théorie attend pour cet événement, (b) ce qu'on observe, (c) si c'est
validé ou non. C'est le cœur pédagogique : développer les automatismes event par event.

Colonnes selon disponibilité des données :

— VSA pur (OI indisponible, ex. XAU) :
`Événement | Heure (Paris) | Prix | vol× | spread/ATR | CLV | Lecture VSA`

La colonne "Lecture VSA" inclut systématiquement : seuil théorique attendu pour cet
événement (ex. SC : vol ≥ climax_vol×, spread large, clv ≤ 0.3 pour capitulation pure) +
valeur observée + verdict (validé / ambigu / non validé).

— Avec OI (ex. BTC via Coinalyze) :
`Événement | Heure (Paris) | Prix | vol× | spread/ATR | CLV | Volume + OI = sens`

La colonne "Volume + OI = sens" dit la signature théorique attendue (ex. AR : OI en repli
attendu = débouclage) + ce qu'on observe + interprétation (covering / nouveaux longs /
nouveaux shorts / liq forcée).

Le **CVD** ne va PAS dans le tableau événement (c'est une tierce) : il est lu après, en
section "Confirmation tierce" (1. CVD/absorption), pour confirmer/affaiblir les lignes ci-dessus.

**Confirmation tierce — deux lectures froides** (après le tableau, quand OI ambigu ou quand
les tierces ont été consultées). Vient *en second temps* valider / affaiblir / renforcer les
hypothèses du tableau — ou conclure qu'il n'y a rien d'exploitable.

1. **CVD / absorption** (flux d'ordres agressifs, lu en premier car le plus proche du volume).
   **Hors du tableau événement** (sinon il devient co-primaire et casse l'ordre volume→OI→tierces
   + le tableau s'alourdit + le delta 1 barre est bruité), mais structuré en **mini-liste
   event-ancrée** — PAS un paragraphe global. Pour chaque événement où le CVD parle, une ligne :
   `Événement — théorie (CVD attendu) — observé (Δ CVD / divergence) — verdict`.
   Attentes théoriques par event :
   · **SC/climax** : vente agressive massive (CVD↓ fort) **mais** absorption (prix qui récupère)
     = climax absorbé → constructif ;
   · **SOS** : exige **CVD↑ franc** (demande agressive) ; un SOS sans CVD↑ = covering, faux SOS ;
   · **SOW** : **CVD↓ franc** en phase avec le prix = offre agressive réelle ;
   · **UTAD / upthrust** : prix↑ **mais CVD plat/divergent** = pas de demande = piège confirmé ;
   · **AR / ST** : CVD plat/modeste attendu (réflexe, pas d'agression).
   **Chiffrer avec `add_absorption`** (cf. `data.fetch_taker_delta` + `features.add_absorption`,
   même heure de Paris que le prix) : citer pour chaque event la valeur `absorption` (>0 = flux
   rejeté ; signe de delta_z = côté) **OU** le flag `no_demand`/`no_supply` (prix qui voyage sans
   flux — l'autre divergence, que l'absorption ne voit pas). Toujours distinguer les deux :
   *absorption* = effort fort rejeté ; *no-demand* = résultat fort sans effort.
   La divergence décisive est souvent **multi-barres** (sur un swing), pas 1 bougie — la signaler
   comme telle (per-barre l'absorption est bruitée). Conclure chaque ligne par l'un des 4 cas :
   **confirme distrib / confirme accu / affaiblit / rien d'exploitable**. Citer delta **spot ET perp**
   (cf. règle CVD spot et perp) ; un désaccord spot/perp se signale explicitement.

2. **Positionnement — synthèse en sens commun** (funding, ratio L/S, liquidations) :
   ne pas lister séparément. Les lire ensemble pour un sens unique en une ou deux phrases : ex.
   « Liquidations nulles des deux côtés + funding négatif + crowd 68% long = rebond en covering
   volontaire, pas un squeeze forcé — longs encombrés = fragilité dominante ».

Les tierces confirment ou infirment ce que le tableau a établi ; elles ne s'y substituent pas,
et se lisent **à froid** (cf. interdits : ne jamais tordre une tierce pour forcer le consensus).
**Lecture froide, pas de biais de confirmation** : l'objectif n'est PAS de faire converger les
tierces vers la thèse. Trois cas à traiter honnêtement : (a) elles **confirment** → on renforce ;
(b) elles **affaiblissent** → relater le risque (« la thèse tient mais X la fragilise ») ;
(c) elles **contredisent** → relater l'**invalidation possible** depuis l'angle tierce, et
réévaluer. Forcer le consensus = faute. Une tierce divergente est un signal à part entière.

Chaque ligne = un seul événement, lecture factuelle et concise.

**3. Note fractale**
Comment cette structure locale (LTF) s'insère dans la TF supérieure.
Préciser : quelle sous-phase macro elle représente. Ne pas plaquer les étiquettes macro.

**4. Synthèse** (ou "Structure identifiée")
- Séquence identifiée : SC → AR → ST → … (Phase A/B/C/D selon avancement)
- Biais directionnel et degré de conviction (avec la raison)
- Si verdict impossible : dire explicitement "trop tôt — attendre [tel signal]"

**5. Niveaux (justifiés)**
Bullet points — format : `prix (raison qui en fait un niveau clé)`. Toujours inclure :
- Plafond (résistance, AR, rejet)
- Support interne / pivot
- Plancher (SC low, borne basse confirmée)
- Stop (au-dessus/en dessous de quel événement Wyckoff, et pourquoi)
- Cibles (avec les étapes intermédiaires)
- Invalidation (ce qui remettrait en cause le biais)

**Fin de chaque analyse** : rappeler en une phrase ce que le mémo théorie permet de
vérifier pour CETTE structure spécifique (ex. « Le mémo théorie est joint — utile ici
pour vérifier les seuils vol× qui distinguent un vrai SOS d'un covering »).

### Ce qui est interdit dans le format
- Code couleur emoji dans le texte (🟢🔴 etc.)
- Niveaux sans justification entre parenthèses
- Étiquetter l'accumulation sans preuve (toujours "à gagner")
- Sauter la section contexte macro
- Analyser bottom-up (étiquettes avant cadre)
- Omettre le mémo théorie HTML (livré à chaque analyse, sans exception)
- Décrire un événement sans confronter aux seuils théoriques (vol×, spread/ATR,
  CLV, OI attendu) — l'observation seule ne suffit pas, le "validé / ambigu /
  non validé" doit être explicite
- Lister les métriques tierces en bullets séparés : elles se lisent ensemble
  pour produire un sens commun en une phrase synthèse
- Tordre les tierces pour forcer le consensus de la thèse : si elles affaiblissent
  ou contredisent, relater le risque / l'invalidation (lecture froide, pas de
  biais de confirmation)

## Commandes
```bash
pip install -r requirements.txt
python -m screener.cli --timeframe 4h --bias both
python -m screener.cli --timeframe 1h --symbols BTC/USDT --window --chart   # séquence + PNG (fenêtre défaut 60)
python -m screener.interactive --symbol BTC/USDT --timeframe 2h --no-detect --notes examples/notes_btc_2h_canonique.json --out page.html  # analyse interactive (défaut)
python -m screener.interactive … --ohlcv <scratchpad>/ohlcv4h_HHMM.parquet  # republier une analyse avec la bougie en cours telle qu'elle était (pas --until : il prend la bougie close)
#   rejeu : ajouter --oi-ohlc <scratchpad>/oi4h.pkl (sinon l'OI de la bougie en cours est celui de sa clôture, donc du futur)
python -m screener.position --spec positions/2026-12-14_btc_short_47600.json --out page.html  # gestion de position
python -m screener.optimize --timeframe 1h --metric robust   # ou --walk 4
pytest -q
```

## TODO candidats
- Coûts de transaction (frais + slippage) dans le backtest/optimiseur
- Alertes webhook sur nouveau setup (Telegram/Discord)
- Filtrage des setups live par la combinaison validée en OOS
