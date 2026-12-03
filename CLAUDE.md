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
- Prochaine : étape 6 (machine learning). Proposer le plan et attendre l'accord avant de coder.

## Front (web/)

- `npm run build` dans web/ avant `python -m riftlab.serve` ; en dev, `npm run dev` + uvicorn.
- ECharts : mettre la hauteur sur un conteneur, pas sur `VChart` (son CSS impose height: 100 %).
- Nombres au format français via `src/format.ts` (virgule, vrai signe moins).
