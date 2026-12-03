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
- Prochaine : étape 2 (import des parties). Proposer le plan et attendre l'accord avant de coder.
