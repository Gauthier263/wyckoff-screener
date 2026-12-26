# Mémo — FORME d'une analyse Wyckoff interactive

Ce mémo ne traite que de la **forme** : comment livrer une analyse en page interactive.
**À lire avant toute analyse**, en plus des documents de fond.

**Le fond ne vient pas d'ici.** La lecture Wyckoff (top-down, fractal, grammaire AR/ST, ordre
volume → OI → tierces, OI en coin, CVD, tierces à froid, niveaux justifiés, verdicts) reste
définie par :
- `CLAUDE.md` (conventions + format canonique en 5 sections + interdits) ;
- le mémo théorie (`memos/memo_theorie.html`, seuils et OI attendu par événement) ;
- `memos/doctrine_nuances.md` (nuances apprises en séance) ;
- les analyses précédentes.

La page met ce fond en forme ; elle n'en change rien.

**Modèles à recopier** (copie dans le scratchpad, jamais modifiés pour une analyse) :
- `examples/notes_btc_15m_reference.json` : **référence actuelle**, avec toutes les conventions
  (schémas macro et de phase, libellés maison BB / T1 / T2 avec « Pourquoi ce nom », `sense`
  sans attendu). Page correspondante : « BTC 15m Wyckoff », mise à jour du 11/11 11h45,
  https://claude.ai/artifact/8Li5x2XD5SKziiDnMQRSj9.
- `examples/notes_btc_2h_canonique.json` : premier modèle (BTC 2h, 02/11 → 05/11), mis à jour
  aux mêmes conventions.

---

## 1. Quand produire la page

| Demande | Livrable |
|---|---|
| Analyse de séquence (« analyse wyckoff BTC 2h depuis… », « analyse btc 15m », « analyse de 2 nov 5h à 5 nov 1h ») | **Page interactive** (défaut, sans que le mot « interactif » soit dit) + mémo théorie |
| « version PNG », « version statique », « image » | PNG (Read inline + SendUserFile) + texte markdown + mémo théorie |
| Suivi / actualisation (« actualise btc 15m », « je suis short à… », « quand renforcer ? », « le niveau X tient ? ») | **Page de suivi** interactive (§1 bis) + réponse courte dans le fil ; pas de mémo théorie |
| Correction de la page en cours | Republier **le même fichier** (même lien) |
| Nouvelle analyse, y compris une mise à jour de la même TF plus tard | **Nouveau fichier** (nouveau lien) ; l'ancienne page reste consultable |

Réponse dans le fil après publication : le lien, quelques lignes (biais, ce qui a changé, signal
attendu, niveaux justifiés), le mémo théorie joint. Le code d'alertes TradingView n'est jamais collé dans le fil : une ligne
« nouveau code : bouton « Copier le code d'alertes » de la page » suffit (20/12) ; en « inline », pièce jointe texte. Le détail est dans la page. Pas d'emoji,
pas de pastille de couleur.
Structure et principes de ce texte, avec les commentaires sur les entrées (le tableau garde-fou reste dans la page, 23/12) :
`CLAUDE.md`, « Texte dans le fil qui accompagne la page » (validé le 11/12).

## 1 bis. Page de suivi (actualisations, gestion de position)

Demande de Gauthier (16/11) : **toute actualisation s'accompagne d'un graphe interactif** pour
se repérer, avec un clic sur chaque niveau ou événement cité dans le texte. Même générateur, mêmes
comportements de rendu que la page d'analyse ; seul le contenu est allégé.

- **Notes** : `title` `ACTIF TF — suivi JJ/MM HHh` (+ position si donnée, ex. « short 65 150 »),
  `page_title` « BTC 1h suivi », `subtitle` vide, `bias`, `view` **resserrée sur la zone de
  position** (~30 bougies : plage en cours + dernier extrême ; la règle des 80 bougies écrase la
  zone utile, « Tout » garde le contexte) : `"view": {"from": …, "to": …, "min_bars": 30}`. **Pas de `macro` ni de `phase`** (déjà dans la page d'analyse).
- **Niveaux `N…`** : tous les prix cités (stop, entrée, cibles, invalidation, bornes) avec
  `reason`. **L'entrée de Gauthier est un niveau** (`label` « entrée short », `kind` pivot).
- **Événements** : les barres commentées depuis le dernier point (squeeze, rejet, UT, absorption,
  cassure…) avec `verdict` et `sense` ; libellé maison → `full` + `naming` + `theory`.
- **Zones `M…`** : les mouvements cités (rebond porté par des sorties de shorts, jambe, compression).
- **Texte** (sections `###`, références `{N…}` `{M…}` `{ID}` partout) :
  `### 1. État` (prix, gain/perte de la position, où on est dans la plage) ·
  `### 2. Ce qui a changé` (`[[events]]` + bullets) ·
  `### 3. Tierces` (CVD + positionnement, lecture froide) ·
  `### 4. Position` (`[[levels]]` + stop / point mort / cibles / sortie anticipée en bullets).
  Pas de tableau markdown dans le texte (non rendu) : bullets.
- **Séance** (week-end / reprise du lundi) : quand utile uniquement (cf. `doctrine_nuances.md` §2
  et `weekend_btc.md` §7), une ligne dans « État » : séance + Rvol séance + conséquence.
- **Mot « inline »** (« actualise btc 5m inline ») : réponse **dans le fil seulement**, pas de
  page de suivi (choix de Gauthier, 16/11). Sans ce mot, la page de suivi reste le défaut.
- **Réponses dans le fil (inline, suivi)** : **pas de titres `#`/`##`** (ils s'affichent en grand) ;
  un libellé en gras sur une ligne suffit (ex. « **BTC 5m, 12h15 CET** : … »). Tableaux courts, peu de
  colonnes, pas de répétition (choix de Gauthier, 20/11 : lisibilité).
- **Ordre du suivi (fil et page)** : **lecture à froid d'abord**, un peu détaillée (ce que le marché
  fait, qui agit, ce qui confirme / fragilise), puis la position, et **le tableau bougie par bougie à
  la fin** (choix de Gauthier, 20/11). Page de suivi : sections `### 1. Lecture à froid`,
  `### 2. Position` (`[[levels]]`), `### 3. Bougie par bougie` (`[[events]]`).
- **Fichier : UNE page de suivi par position** (choix de Gauthier, 16/11 : éviter d'encombrer la
  galerie). Toutes les actualisations d'une même position republient **le même fichier** (même
  lien ; l'historique est dans les versions de l'artifact). Nom stable :
  `suivi_<actif>_<sens>_<entrée>.html` (ex. `suivi_btc_short_65150.html`). Nouvelle position
  (autre entrée ou autre sens) = nouveau fichier. Sans position ouverte : une page de suivi par
  actif et TF, republiée de même. La TF peut changer d'une actualisation à l'autre sur la même page.
- **Fil** : le lien + la réponse courte habituelle (état, signal attendu, action) ; le détail
  et les clics sont dans la page.
- **En-tête obligatoire (A8, 23/11)** : première ligne du suivi, dans le fil (plus sur la
  page ni dans `subtitle` depuis le 23/12) = `structure_tf(...).header()` ; un niveau
  interne (< 1 ATR de structure) est marqué tel quel dans son `reason`.
- **Garde-fou (A1, 23/11)** : si une entrée est annoncée ou proposée, la ligne
  `Garde-fou : …` vient **juste après l'en-tête**, avant la lecture à froid (fil) ; dans la page,
  en tête de `### 2. Position`, points en défaut en bullets (valeur + seuil). Rouge = alerte en
  clair, pas de refus. Les prix « point mort » et « partiel » deviennent des niveaux `N…`.
- **Journal (A7, 23/11)** : entrée / sortie annoncée → `python -m screener.journal add|close`
  dans la foulée ; une ligne dans le fil le confirme (« noté au journal, trade n° … »).

## 1 ter. Page de zoom d'entrée (21/12)

« zoom short btc 1h » : page séparée, liée au plan 4h (lien dans `subtitle` et en tête de la section 1).
Fond : `CLAUDE.md`, « Zoom d'entrée ». Forme :
- **Fabrication** : un script calcule (avec `screener/zoom.py`) la signature du rebond, l'arbitrage, la zone et
  son cœur, les deux stops et leur garde-fou, puis écrit un `spec.json` ; `python -m screener.zoom --master
  analyses/btc_4h/… --spec spec.json --out page.html --notes-out notes.json`. Modèle complet :
  `examples/zoom_rejeu_2026-12-21/` (`replay_calc.py` données et confluences, `spec_text.py` texte,
  `build_spec.py` calculs).
- **Plan du texte** : `### 1. Plan 4h hérité` · `### 2. Structure 1h` (`[[events]]`, sommets, rebond, tierces en
  sens commun, note fractale) · `### 3. Arbitrage des sous-scénarios` (`[[block: arbitrage]]`) · `### 4. Scénarios
  1h` (`[[forecast]]` replié, une puce par sous-scénario + onglet pour / contre) · `### 5. Cœurs` · `### 6. Entrées,
  classées par probabilité` (`[[entries]]`, puce « entrée + rattrapage », alertes) · `###+ 8. Bandes` ·
  `###+ 9. Niveaux`. Un rejeu ajoute `### 7. Rejeu : ce qui s'est passé` (`[[suivi]]` + faits après l'heure du
  zoom) ; `plan` = {at, price, made} ancre les trajets sur l'heure du zoom.
- **Rendu** : `[[block: nom]]` place le HTML de `notes.blocks[nom]` ; `stop_alt` {tf, price, verdict, ko, why}
  ajoute la ligne « Stop 1h » dans la fiche ; `{Z1}` dans le texte affiche l'entrée et amène sa fiche.
- Une entrée posée au-dessus du cours qu'un trajet n'atteint pas doit être marquée `na` à la main pour ce
  trajet : à 0,3 % près du cours, la lecture auto la compte servie tout de suite.

---

## 2. Prérequis de session

- Démarrer depuis `main` (ou une branche qui le contient).
- Environnement **« Environnement full binance »** : la clé Coinalyze y est enregistrée comme
  *network secret* ; le proxy l'injecte. Le code envoie un placeholder (`proxy-injected`) quand
  `HTTPS_PROXY` est défini. Vérifier : `python -c "from screener.data import fetch_open_interest_ohlc as f; print(f('BTC/USDT','1d',limit=3))"`.
  Si l'OI revient vide → la clé manque : la demander avec `request_credential`
  (hôte `api.coinalyze.net`, en-tête `api_key`), jamais dans le chat.
- `pip install -r requirements.txt` (ccxt absent par défaut).
- OKX est bloqué depuis le cloud : le repli OKX ne sert pas ici. TradingView n'est pas
  joignable (pas d'API, pas de connexion au compte) : Coinalyze est la source.

---

## 3. Données à charger pour la page (même TF que l'analyse, heure de Paris)

**Ordre de travail obligatoire** (25/12, détail dans `CLAUDE.md`, Conventions) : cadre → mouvements → événements
(verdicts dans les deux grammaires) → tierces → balayage et maillons → scénarios et probabilités → posts CrypNuevo /
Eliz / RLinda → cœurs, entrées, alertes. Les posts ne se chargent **pas** avec les autres données.

| Donnée | Fonction | Remarques |
|---|---|---|
| Bougies prix | `get_exchange('binance').fetch_ohlcv('BTC/USDT', tf, limit=300)` | Spot Binance (miroir vision). `add_features` → vol_ratio, spread_atr, clv, atr, vol_ma |
| CVD / absorption | `fetch_taker_delta(sym, tf, 300)` → `add_absorption(df, delta.reindex(df.index))` | Spot (proxy). Colonnes delta, delta_z, absorption, absorption_w, no_demand/no_supply |
| Delta perp | `fetch_perp_taker_delta(sym, tf, limit)` | Binance perp via Coinalyze (~80 % du volume). **Toujours à côté du spot** : citer les deux deltas par événement / mouvement |
| OI coin (bougies) | `fetch_open_interest_ohlc(sym, tf, limit)` | **Coin, jamais USD.** 2h/6h/12h supportés |
| Funding | `fetch_funding_rate(sym, tf, limit)` | Coinalyze |
| Ratio L/S comptes | `fetch_long_short_ratio(sym, tf, limit)` → ratio, pct_long | Compte des **comptes**, pas des montants |
| Liquidations | `fetch_liquidations(sym, tf, limit)` → long_liq, short_liq | En BTC |
| Contexte (macro, phase) | `fetch_ohlcv` en 3D / 1D / 4h | Pour les deux schémas de la section 1 |
| CrypNuevo (BTC 4h) | `python -m screener.crypnuevo --images …` (posts depuis le dernier répertorié), **à lancer une fois les probabilités écrites** | Lu après les probabilités, 5 points au plus (`CLAUDE.md`, « CrypNuevo ») ; posts et images en premier chapitre replié (`[[tweets]]`), amas et murs d'OI Hyblock dans `hyblock` (boutons « Liquidations » / « Murs OI »), fiches `[[hyblock]]` ; dernier tracé de CrypNuevo dans `crypnuevo_path` (bouton « CrypNuevo », sans probabilité) ; bouton CrypNuevo / Eliz / RLinda **en rouge** quand son tracé est nouveau depuis l'analyse archivée précédente (automatique, comparaison de `text` : garder l'étiquette datée du post) ; modèle `analyses/btc_4h/2026-12-22_1800.json` |

- **Fuseau** : heure de Paris (CET l'hiver, CEST l'été) via `screener/clock.py` ; le générateur
  convertit tout seul, les heures des notes s'écrivent en heure de Paris. L'ancien « +2h CEST toute
  l'année » est abandonné (une heure de trop en hiver).
  Toutes les heures des notes sont dans cette convention ; le générateur fait le décalage.
- **Vérifier la fraîcheur** : relire l'heure (`date -u`) et la date de la dernière bougie à
  chaque fetch ; la dernière bougie est souvent incomplète (ne pas la lire comme un événement).
- Pour chiffrer un mouvement (zone M), calculer sur le segment : variation de prix, ΔOI coin,
  CVD cumulé, liquidations longs / shorts, % long début → fin, volume moyen.
- Comment interpréter ces données : voir `CLAUDE.md` et `doctrine_nuances.md`.

---

## 4. Le fichier `notes.json`

| Clé | Contenu | Règle |
|---|---|---|
| `page_title` | Nom court de l'onglet (2-4 mots), ex. « BTC 15m Wyckoff » | Pas d'explication après un tiret |
| `title` | `ACTIF TF — séquence et dates` | **Non affiché** sur la page ; sert de référence dans le fichier |
| `subtitle` | Laisser vide (23/12) : A8, sources et heure des données se disent dans le fil | Rien en tête du panneau |
| `bias` | `"distribution"` ou `"accumulation"` | Cadre de la théorie auto |
| `view` | `{"from": "JJ/MM HH:MM", "to": "JJ/MM HH:MM"}` | Vue initiale ≥ 80 bougies |
| `macro` | `{"points": [{"date", "price", "label"}…], "lines": [{"price", "label"}], "caption"}` | Sommets / creux de la tendance primaire jusqu'au prix actuel (dernier point). Placé par `[[macro]]` en tête de la section 1 |
| `phase` | `{"tf", "title", "points": [{"label", "price", "date"}…], "range": {"hi", "lo"}, "phases": [{"from", "to", "label"}], "caption"}` | Épisode Wyckoff à l'échelle intermédiaire ; `from`/`to` = indices de points ; dernier point = « ici ». Placé par `[[phase]]` à la fin de la section 1 |
| `levels[]` | `id` N1…, `tag` (événement qui cause le niveau : AR, UT, SC… ; affiché à la place de l'ID), `price`, `label`, `reason`, `kind`, `from` (optionnel), `rank` (`major` / `minor` / `hidden`, défaut `minor`) | `reason` obligatoire (pourquoi ce niveau). Ancrage du pointillé : voir §7. **Rang** (18/12) : `major` = niveaux qui servent au tracé des scénarios Wyckoff (où les trajets tournent, cassent ou visent), pointillé discret (19/12) ; `minor` = secondaires ; `hidden` = caducs ou internes (masqués, bouton « Tous les niveaux ») |
| `zones[]` | `id` M1…, `from`, `to`, `label`, `reason`, `kind` | Un mouvement cité = une zone. `reason` chiffrée (prix %, OI %, liq, foule, volume) |
| `events[]` | `id`, `name`, `time`, `where` (high/low), `kind`, `verdict`, `sense`, `theory_of` + `bias` **ou** `theory` ; pour un libellé maison : `full` + `naming` | Voir « Règles des événements » ci-dessous |
| `forecast` | `{"bars", "fut", "range": [lo, hi], "levels", "bands", "marks": [{"at", "label"}], "scenarios": [{"id", "label", "prob", "style": "dash\|dot\|long\|solid", "points": [[décalage, prix, "étiquette"]…]}], "caption"}` | Graphe de la section 5 (`[[forecast]]`) : trajets Wyckoff depuis le dernier cours, flèches noires distinguées par le trait, repères de timing (multiples de la Phase A) ; `prob` = probabilité appréciée (non mesurée) ; horizon ~120 bougies ; tracé aussi en grand sur le graphe principal (bouton « Scénarios ») |
| `entries` | `{"bars", "fut", "levels": [IDs], "bands": [{"lo", "hi", "label"}], "atr", "setups": [{"id", "side", "entry", "stop", "target", "verdict", "score", "r", "name", "target_label", "stop_level", "box": [début, fin], "main_only", "path": [[décalage, prix]…]}], "caption"}` | Graphe de la section 6 (`[[entries]]`) : entrées **vertes** seulement, une flèche noire par scénario depuis le dernier cours ; point mort / partiel calculés |
| `alerts` | `{"levels": [IDs], "zones": [{"id", "lo", "hi"}], "rules": [{"name", "price", "dir": "above\|below"}]}` ; défauts : `entries.levels` et `zone` de chaque entrée (rouges marquées « rouge ») | Bloc `[[alerts]]` (fin de la section 6) : code d'alertes TradingView + bouton « Copier » ; script Pine fixe replié (installation unique) |
| `cores` | `[{"id": "C1", "lo", "hi", "score", "note", "items": [{"family", "label", "lo", "hi", "draw"}]}]` (18/12), calculés avec `screener/confluence.py` à la clôture de l'analyse ; `draw` = tracé (box / fib / curve / liq / vp / line, horodatages UTC en secondes) | Boîtes titrées « Cœur 46,6k, score 4 » (`bands` avec `core`) ; références `{C1}` ; chapitre `[[cores]]` |
| `events[].alt`, `alt_why`, `label_family` | Double lecture (19/12) : nom de l'événement par famille de scénarios, raison de l'autre nom ; famille des étiquettes par défaut | Étiquettes du graphe selon le scénario choisi ; tableau `[[double]]` en tête de la Synthèse, suivi du verdict de `detect_window_structure` |
| `events[].alt_verdict`, `alt_theory` | Verdict par lecture ({"D": "ambigu", "A": "validé, profond"}) et critères de l'étiquette alternative confrontés aux chiffres ({"A": "Spring : cassure… → oui ; pénétration… → non…"}) (19/12) | Colonne verdict « D ambigu / A validé » ; onglet « Critères en A (spring) » sous Détail ; verdicts dans le tableau `[[double]]` |
| `local_scan` | `{"frame": "distribution", "lookbacks": [15, 20, 25, 30, 40]}` (19/12, facultatif : cadre = `bias` à défaut) | Tableau `[[local]]` en Synthèse : lecture du détecteur par fenêtre, événements datés et prix, statut « structure locale … naissante / confirmée » |
| `chains` | `{"A": [{"step": "Spring", "ref": "SOW3", "note"}, {"step": "SOS", "verdict": "à venir"}…], "D": […]}` (19/12) ; verdict lu dans `alt_verdict` de l'événement, sinon `verdict` du maillon | Bilan des maillons `[[maillons]]` en Synthèse : compte validés / ambigus / manquants / en attente par scénario, cité pour justifier les probabilités |
| `text` | Les sections, en mini-markdown | Voir §5 |
| `footer` | La phrase « mémo théorie » propre à cette structure | Obligatoire |

**`kind`** (couleur sur le graphe uniquement) : `demand` vert · `supply` rouge · `trap` orange ·
`range` bleu · `pivot` violet.

**Règles des événements**
- **`sense` = observation seulement** : les paramètres d'intérêt qui ne sont pas déjà dans les
  colonnes du tableau (liquidations, OI d'un mouvement, foule, contexte, niveau touché) et ce qui
  fait le verdict. **Jamais « Attendu : … »**. Pas de redondance avec « Théorie ».
- **L'attendu va dans « Théorie »** : automatique via `theory_of` (BC, AR, ST, SOW, UTAD, LPSY,
  SC, SPRING, SOS, LPS) + `bias` de l'événement si son cadre diffère des notes ; sinon `theory`
  écrit à la main, **avec les seuils** (volume ×, ATR, clôture, OI attendu).
- **Acronymes Wyckoff connus** (SC, BC, AR, ST, SOS, SOW, LPS, LPSY, UT, UTAD, spring…) : **jamais
  développés** (pas de `full`).
- **Libellés maison** (BB, T1, T2, ABS…), quand un événement ne correspond à aucune définition
  Wyckoff stricte : nom neutre plutôt que de forcer un ST / spring / LPS, avec
  - `full` : nom développé (affiché « BB : borne basse de la plage 15m ») ;
  - `naming` : onglet dépliable **« Pourquoi ce nom »**, qui écarte une à une les étiquettes
    Wyckoff plausibles (pourquoi pas un SC, un ST, un spring, un LPS…).
- **`verdict`** court : validé / ambigu / non validé / tentative / en cours, avec au plus une
  précision (« validé, OI ambigu »).
- **IDs** : `SP?`, `SOS?` acceptés. Références dans le texte : `{N1}`, `{M2}`, `{SOW}`. Les
  accolades dans `sense` / `reason` sont retirées automatiquement (pas cliquables en tableau).
- Vérifier que chaque chiffre recopié correspond aux données. Bougie en cours : « provisoire »
  et valeurs arrondies (« ≈ +1.8 % »).

---

## 5. Plan du texte (sections `###`, dans cet ordre)

C'est l'ordre d'**affichage**, pas l'ordre de travail (§3).

Le contenu de chaque section suit le format canonique de `CLAUDE.md` ; ce plan fixe la mise en
page (titres, emplacement des schémas et des tableaux, navigation).

```
### 1. Contexte macro (top-down)        [[fold: …]] autour de [[macro]] + bullets ; puis [[phase]] visible
### 2. Lecture événement par événement   [[events]] directement (verdict visible, détail replié) + [[fold: Lecture des mouvements]]
###+ Tierces : CVD / absorption          replié ; un bullet par événement : observé (delta_z, absorption, absorption_w), verdict en gras
###+ Tierces : positionnement            replié ; synthèse en sens commun + « Lecture froide » (risque)
###+ 3. Note fractale                    replié ; échelle locale / échelles supérieures / confluence ou divergence
### 4. Synthèse                          visible ; séquence, scénarios, biais + conviction, verdict
### 4. Scénarios Wyckoff                 [[forecast]] + timing + une puce par scénario + « Ce qui départagera »
                                         (graphe : traits fins, seul le 1er scénario (D1) affiché à l'ouverture, légende pour les autres — 15/12 ;
                                         noms D / B / A + chiffre de variante — 13/12)
### 5. Cœurs de confluence               [[cores]] (18/12) : par cœur, sa lecture puis ses confluences, chacune un lien qui la trace sur le graphe
### 6. Entrées possibles                 [[entries]] = bouton + fiches standardisées calculées depuis `entries.setups` (15/12, cf. CLAUDE.md) ; avant le 15/12 : une puce par entrée (vertes, puis rouges), chacune suivie de
                                         deux [[fold.plain]] (sans cadre) : « S1 — pourquoi cette entrée » (noms : S/L = short/long, 1 = vert, 2 = rouge) (rouges : « pourquoi elle tente,
                                         pourquoi elle est rouge ») et « Sx — conditions de validation et d'invalidation » ;
                                         chaque puce avec une ligne « Probabilités » (déclenchement, réussite, espérance) ; puis un bloc
                                         « Entrées stratégiques, conditionnelles » (S1b, L1b…) ; puis [[fold.cell: Alertes TradingView]] (paragraphe + [[alerts]]) — 13/12
###+ 7. Niveaux (justifiés)              replié ; [[levels]] (le tableau) + stop, cibles, invalidation
###+ 8. Mouvements                       replié ; [[zones]]
```

Les titres `###` deviennent la barre de navigation : garder des titres courts avant la
parenthèse.

---

## 6. Générer, vérifier, publier

```bash
SP=<scratchpad>
python -m screener.interactive --symbol BTC/USDT --timeframe 15m --no-detect \
  --notes $SP/notes.json --out $SP/btc_15m_interactif.html
python -m screener.theory_table $SP/memo_theorie.html
```

- `--no-detect` : seules les notes sont affichées (le détecteur auto ajouterait des doublons).
- Contrôle du modèle avant publication : relire dans le HTML (objet `D`) les vol×, spread, CLV,
  ΔOI de chaque événement, le `t0` des niveaux, et qu'aucune référence `{…}` n'est restée brute.
- **Un seul coup d'œil** : une capture Playwright desktop (pas d'erreur console) + un contrôle à
  400 px de large (pas de débordement), puis une passe de corrections ; pas de boucle.
- Publier avec l'outil Artifact (`icon: chart` au premier publish, `description` d'une phrase).
- Archiver le `notes.json` dans `analyses/<actif>_<tf>/AAAA-MM-JJ_HHMM.json` (heure de Paris des
  données ; une correction écrase son fichier), puis commit + push avec la publication (14/12).
  Envoyer `memo_theorie.html` avec SendUserFile.

---

## 7. Rendu de la page (déjà codé dans `interactive.py`, ne pas le refaire à la main)

**Page**
- **Thème clair (fond blanc) par défaut**, même si l'appareil est en sombre ; sombre via ◐.
- **Pas de titre** : l'en-tête ne garde que « dernier prix @ heure (CET ou CEST) » et les boutons
  (« Masquer / Afficher zones M », « Vue initiale », « Tout », ◐).
- Panneau de droite : barre de navigation par section, sous-titre, texte, pied mémo théorie.
- Références et tableaux sans pastille de couleur (la couleur vit sur le graphe).

**Graphe**
- Lightweight Charts : prix / volume + vol MA, même TF, zoom/pan. **Pas de panneau OI** depuis le 12/12
  (`"oi_pane": true` dans les notes pour le remettre) ; le ΔOI reste dans le tableau et la légende.
- **Panneau du cours agrandi**, volume et OI réduits (rapport 4.6 / 0.8 / 1.0).
- **Pas de ligne pointillée du dernier prix** (seule l'étiquette d'axe reste).
- Niveaux = **pointillés qui partent de leur bougie d'origine** (sommet ou creux), hors
  autoscale. Ancrage : bougie dont le high/low vaut le prix (± 0.02 %), sinon `from`, sinon
  toute la largeur.
- Marqueurs d'événement = **nom seul** (le ×vol est dans le tableau) ; ronds petits dessinés par l'overlay (rayon 2 px, 3,5 à la sélection, transparents ; 20/12) ; prix seul sur l'échelle (plus de nom de niveau) ; cœurs masqués par défaut, bouton « Cœurs » : bandes après la dernière bougie, titre au-dessus (rectangles refusés), clic → passage du cœur ; boutons « Cœurs », « Zones M », « Niveaux » (état = bouton enfoncé), plus de « Tout » ni de clair / sombre.
- **Cœurs par scénario** (21/12) : `schema` sur chaque sous-scénario (`retest` / `retracement` / `zone`), `cores_cfg` (`legs`, `vp_from`), puis `python -m screener.scenario_cores --notes … --until "JJ/MM HH:MM" --write` avant de générer la page ; le chapitre 5 dit, par cœur, le scénario, la zone du schéma, sa fenêtre, l'ordre et les confluences ignorées.
- **Chapitre « Bandes »** (21/12) : `###+ 7. Bandes` + `[[bands]]` avant les Niveaux (8) et les Mouvements (9) ; chaque bande de `alerts.bands` porte `id` (K1…), `scale`, `parts`, `why` ; clic sur son nom sur le graphe → sa fiche.
- **Bandes clés** (20/12) : `alerts.bands` tracées en bleu clair sur toute la largeur du graphe, nom justifié au bord droit ; titres des cœurs sur le graphe « Cœur 46,7k, 4 », en 9 px, en rouge légèrement transparent.
- Order blocks : toujours **« bearish order block » / « bullish order block »** (19/12), dans les notes comme dans le texte, avec la raison entre parenthèses (« cassure du sommet 46 493 » / « déplacement 2,0 ATR ») ; bullish tracé en vert, bearish en rouge.
- Clic sur une confluence (chapitre des cœurs, 19/12) : le texte ne bouge pas ; le graphe ne garde que les bougies, la bande du cœur et le tracé de la confluence ; tout le reste revient avec « Masquer le tracé » ou un second clic.
- **FVG retracé en partie, score** (25/12) : seule la partie intacte d'un FVG compte ; une ligne par source (Fibonacci, FVG) ; le score = familles distinctes au même prix. Pendant le tracé, les étiquettes ne se chevauchent plus (posées une à une, titre du cœur sous sa bande).
- **Pas de verticales**, même à la sélection (18/12) : l'événement cliqué / survolé n'a que son rond agrandi.
- **Niveaux hiérarchisés** (18/12, style du 19/12) : majeurs en pointillé discret, secondaires en pointillé espacé plus pâle, masqués derrière « Tous les niveaux » ; étiquettes d'axe toutes gardées, en plus petit (10 px).
- **Boîtes d'entrée** (18/12) : ni nom ni verdict / R sur le graphe (ils sont dans le texte) ; restent la règle du stop et le niveau visé.
- **Pas de vignettes** sous les mouvements (réactivables : `"thumbs": true`).
- Rectangles des zones M **masqués par défaut** (11/12), affichables par le bouton (zone cliquée
  toujours visible ; choix mémorisé par navigateur).
- Boutons « Scénarios » / « Entrées » (et « Voir en grand » sous les figures des sections 5 et 6) :
  trajets, boîtes risque/gain et repères de timing tracés sur le graphe principal.
  Niveaux décisifs et bandes prolongés dans la zone future ; légende **au-dessus du graphe** (15/12),
  **sélection unique** : un scénario (ou sa famille, bouton D / A ; le premier scénario seul à l'ouverture), une entrée (la
  première par défaut) ; un clic fait défiler le texte jusqu'à l'ancre `{#ID}` de la puce correspondante. Même
  sélection unique dans la figure repliée de la prospective. Référence `{D3}` dans le texte = ce trajet seul sur le graphe.

**Schémas de la section 1**
- **Schéma de tendance macro** (`[[macro]]`) : sommets / creux de la tendance primaire,
  segments verts en hausse, rouges en baisse, niveaux en pointillé, dernier point = prix actuel.
- **Schéma de phase Wyckoff** (`[[phase]]`) : l'épisode complet à l'échelle intermédiaire,
  événements **avec leur prix** (2e ligne, en k), plage en pointillé, bandes de phases A-E,
  point « ici ». But : voir d'un coup d'œil dans quelle phase on est.
  **Choix de l'échelle, à chaque analyse, avant de tracer** : parmi 3D, Daily et 4h, prendre
  celle où l'épisode en cours forme une **structure complète et lisible** : le climax qui l'ouvre
  (BC ou SC) est visible, au moins 4 événements jalonnent les phases, le prix actuel s'y place
  clairement. Écarter une échelle où l'épisode tient en 2-3 bougies (souvent la 3D sur un épisode
  court) ou où il est noyé dans le bruit (souvent la 4h sur un épisode long). Indiquer l'échelle
  dans `phase.tf` (affichée au-dessus du schéma). Ex. BTC 15m du 11/11 : Daily retenue
  (distribution 79 800–87 396 du 21/09 au 11/11 lisible ; en 3D ~17 bougies peu détaillées, en
  4h trop fragmenté).

**Tableaux**
- **Événements** : colonnes Évt / Prix / Rvol (`×1.39`) / Spread (`1.05 ATR`) / Clôture
  (`CLV 0.76`) / ΔOI (`−0.48 %`, calculé sur la barre) / Verdict, **sans date ni heure**.
  Ligne de détail : nom développé (libellés maison seulement), `sense`, onglet « Pourquoi ce nom »
  (libellés maison), onglet « Théorie ». **Sur téléphone, le verdict passe dans la ligne de
  détail** (le tableau tient en 400 px).
- **Niveaux** : ID, prix, pourquoi ce niveau.

**Interactions**
- Clic sur une référence du texte → le graphe se recentre et surligne.
- **Clic sur le graphe**, par ordre de priorité :
  1. la **légende d'un niveau à droite** (étiquette près de l'axe ; pas le pointillé, 12/12) →
     surbrillance + sa ligne du tableau Niveaux ;
  2. une bougie d'événement (± 1 bougie, près de son marqueur) → sa ligne du tableau Événements ;
  3. un rectangle de zone M visible → le passage du texte qui la cite.
  La cible défile au centre et est surlignée un instant.

---

## 8. Pièges de forme déjà rencontrés

| Piège | Parade |
|---|---|
| OI 2h faux / tronqué | Corrigé dans `data.py` ; une nouvelle TF s'ajoute à `_TF_MIN`, `_COINALYZE_INTERVAL`, `_TF_FREQ` et à la base fine de `fetch_open_interest_ohlc` |
| Clé Coinalyze absente (401) | `request_credential` sur `api.coinalyze.net`, en-tête `api_key` |
| Niveau hors des données chargées | Le pointillé part de la gauche : normal ; le dire si utile |
| Niveau dont le prix n'est pas un high/low exact | Mettre `from` (heure de Paris de la bougie d'origine) |
| Niveau de TF supérieure hors des données : l'ancrage auto accroche une bougie récente qui frôle le prix | Mettre un `from` antérieur au début des données |
| Événement sans définition Wyckoff stricte | Libellé maison + `full` + `naming` ; ne jamais forcer un ST / spring / LPS |
| « Attendu : … » dans `sense` | Le déplacer dans `theory` (ou laisser la théorie auto) |
| Tableau qui déborde sur téléphone | Verdicts courts ; vérifier à 400 px |
| Chiffres d'une bougie en cours qui changent avant publication | « Provisoire » + valeurs arrondies |
| `{M2}` dans `sense` / `reason` | Accolades retirées automatiquement |
| Étiquettes du schéma coupées au bord | Marges du SVG déjà élargies ; garder des libellés courts |

---

## 9. Où sont les règles

| Sujet | Document |
|---|---|
| **Fond** : lecture Wyckoff, format canonique, interdits | `CLAUDE.md` |
| **Fond** : seuils et OI attendu par événement | `memos/memo_theorie.html` |
| **Fond** : nuances apprises en séance | `memos/doctrine_nuances.md` |
| **Forme** : livraison en page interactive | ce mémo |
| **Forme** : modèles de notes | `examples/notes_btc_15m_reference.json`, `examples/notes_btc_2h_canonique.json` |
| **Forme** : le rendu et ses tests | `screener/interactive.py`, `tests/test_interactive.py` |

Règle de rangement : une nouvelle préférence **de forme** validée par Gauthier (rendu, mise en
page, interaction, présentation des événements) s'ajoute ici et dans le code ; une nouvelle règle
**de fond** (lecture, interprétation) va dans `CLAUDE.md` ou `doctrine_nuances.md`, jamais ici.
