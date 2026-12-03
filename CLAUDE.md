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
- Prochaine : étape 4 (tableau de bord). Proposer le plan et attendre l'accord avant de coder. À trancher d'abord : Streamlit (rapide) ou front web fidèle au style A (question ouverte dans le brief). Demander les captures des maquettes.
