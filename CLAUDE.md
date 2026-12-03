# RiftLab

Lis BRIEF.md avant toute tâche.

## Environnement

- Python 3.15, environnement virtuel `.venv` : `.\.venv\Scripts\python.exe`
- Tests : `.\.venv\Scripts\python.exe -m pytest -q` (jamais d'appel API, fixtures dans `tests/fixtures/`)
- Connexion : `.\.venv\Scripts\python.exe -m riftlab.check`
- Le `.env` est rempli par l'utilisateur ; ne jamais le lire ni l'afficher.
- Messages de commit en anglais (impératif, ex. « Add Riot API client »).

## Avancement

- Étape 1 (socle et connexion) : validée le 2026-12-03.
- Étape 2 (import des parties) : validée le 2026-12-03. Import : `python -m riftlab.ingest` (`--queue 440` flex, `--rebuild` depuis data/raw). L'API ne renvoie que 40 parties solo/duo pour ce compte.
- Étape 3 (calcul des stats) : validée le 2026-12-03 (KDA et CS/min identiques à OP.GG). Tous les rôles sont gardés ; `features.role` permet de filtrer. `python -m riftlab.features --show N`.
- Étape 4 (interface FastAPI + Vue) : validée le 2026-12-03. `python -m riftlab.serve`. Les maquettes se lisent avec les outils artifacts (canevas `AyBPX5VnRX5GoFYrpKF6ek`, fichiers `project/*.dc.html`).
- Étape 5 (comparaison Platine) : validée le 2026-12-03. Rôle principal : ADC (mid en second ; ADC prioritaire en cas d'égalité). `python -m riftlab.compare --role BOTTOM|MIDDLE|…` (défaut BOTTOM ; ≈ 40 min, ~2 100 appels, 2 joueurs sur 3 écartés ; relance quasi gratuite grâce au cache) importe ~25 joueurs Platine I-IV du rôle (≥ 5 parties du rôle sur 20). Joueur de référence = `players.is_me = 0` + `tier` + une ligne dans `reference_roles` (un joueur peut servir à plusieurs rôles). Migrations suivies par `PRAGMA user_version` : redémarrer `riftlab.serve` après un changement de schéma (un vieux processus peut réécrire la base). Carte « Moi vs moyenne Platine » : CS, or, niveau à 10 et 15 min, pour le rôle filtré (sinon le rôle principal). En base : 34 mids et 25 ADC (3 joueurs servent aux deux).
- Étape 6 (machine learning) : validée le 2026-12-03. `python -m riftlab.ml` réentraîne (aussi via le bouton de l'écran `/analyses` et après chaque synchro) et enregistre le résultat JSON dans `ml_runs`. `riftlab/ml.py` : modèle de victoire (régression logistique ; LightGBM affiché en comparaison) sur les parties ADC et mid seulement, variables avant 15 min uniquement (`kills_pre15`, `kill_diff_15`, `wards_pre15`, `dragons_pre15` ajoutées à `features` ; pas de passes décisives dans `events`, d'où l'absence de participation aux kills avant 15 min). Validation par blocs temporels, toujours comparée à un modèle naïf (avec ~32 parties, le modèle ne le bat pas, et l'écran le dit). Facteurs SHAP, simulateur précalculé, 3 types de défaites (KMeans). `riftlab/live.py` : probabilité de victoire minute par minute, apprise sur les parties des joueurs Platine uniquement (jamais les miennes), affichée dans le détail d'une partie.
- Écrans Historique et Champions : faits le 2026-12-03. `/parties` (`GET /api/matches?champion=&result=win|loss&queue=`, filtres gardés dans l'URL, le retour depuis le détail les retrouve) et `/champions` (`GET /api/champions?role=`, rôle principal par défaut). Seuils dans `queries.py` : ⚠ sous `CHAMPION_MIN_GAMES` = 5 parties ; un matchup n'est classé qu'à partir de `MATCHUP_MIN_GAMES` = 2 parties, en « meilleurs » s'il est gagné au moins une fois sur deux, sinon en « pires ».
- Issue #1 (modèle ADC Platine) : faite le 2026-12-03. `ml.train_reference` entraîne le même modèle (mêmes variables, validation, SHAP) sur les parties `BOTTOM` des joueurs de `reference_roles`, calculées en mémoire par `features.compute_features(conn, puuid, role)` (pas de table dédiée), une ligne par partie, mes parties exclues. Résultat sous `platinum` dans `ml_runs` ; `/analyses` affiche les deux séries côte à côte (`FactorCompare.vue`). Précision : 70 % contre 47 % pour le naïf (327 parties).
- Coût des morts (issue #2) : fait le 2026-12-03. `live.death_costs` : probabilité de victoire à la minute pleine avant et après la mort (7:23 → 7:00 et 8:00), morts de la même minute regroupées. `GET /api/deaths/costly?role=&limit=`, carte sur `/analyses`, coût aussi dans l'infobulle de `WinChart`.
- Wards (issue #7) : faites le 2026-12-03. `riftlab/api/wards.py` (`GET /api/wards?period=&role=`), carte `WardsCard.vue` sur le tableau de bord : wards posées (par type) et détruites avant 15 min, rythme cumulé, moi vs Platine du rôle, solo/duo. Pas de position pour les wards chez Riot (ni x/y) : aucune carte de densité possible. `TEEMO_MUSHROOM` et `UNDEFINED` exclus.
- Carte de la phase de lane (issue #6) : faite le 2026-12-03. `queries.lane_phase` (clé `lane_phase` de `match_detail`) : positions de 0 à 15 min (`frames`), morts avant 15 min, wards posées (sans `UNDEFINED` ni champignons). Riot ne donne pas de position aux wards (ni en base ni dans `data/raw/`) : frise temporelle seulement. `LaneMap.vue` : SVG simple de la Faille (repère 0–15 000, y inversé), curseur de minute.
- Objectifs (issue #4) : faits le 2026-12-03. Table `goals` (saisie utilisateur, jamais recalculée ; `user_version` 2 crée « CS/min ≥ 7,0 » ; prochaine migration : 3). `riftlab/api/goals.py` : stats possibles dans `STATS`, 2 objectifs max, courbe sur 20 parties, moyenne glissante sur 5, « atteint » si la moyenne des 10 dernières tient la cible. `GET/POST /api/goals`, `PUT/DELETE /api/goals/{id}` ; un objectif sans rôle suit le filtre du tableau de bord. Cartes `GoalsSection.vue` sur le tableau de bord (remplacent la courbe CS fixe).
- Bilan de la semaine (issue #5) : fait le 2026-12-03. `riftlab/api/weekly.py`, `GET /api/week`, carte `WeeklyCard.vue` sur le tableau de bord. Semaine lundi-dimanche (heure locale), en cours contre précédente ; parties et victoires tous rôles, stats sur ADC + mid. Verdict seulement avec ≥ 3 parties ADC/mid par semaine et un écart ≥ 0,5 écart-type de la stat (sinon « stable »). Les types de défaite viennent de `match_ids` enregistrés par `ml.loss_types` dans `ml_runs` (pas de KMeans refait) ; une défaite absente du dernier entraînement est « non classée ».

## Front (web/)

- `npm run build` dans web/ avant `python -m riftlab.serve` ; en dev, `npm run dev` + uvicorn.
- ECharts : mettre la hauteur sur un conteneur, pas sur `VChart` (son CSS impose height: 100 %).
- Nombres au format français via `src/format.ts` (virgule, vrai signe moins).
