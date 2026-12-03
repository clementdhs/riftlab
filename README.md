# RiftLab

Appli perso, en local, qui importe mes parties League of Legends via l'API Riot, calcule mes statistiques et utilise du machine learning pour me dire quoi travailler. Voir [BRIEF.md](BRIEF.md).

## Installation

Python 3.15 requis.

```powershell
py -3.15 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,app,ml]"
Copy-Item .env.example .env
```

Puis ouvrir `.env` et renseigner `RIOT_API_KEY` (clé de développement, à régénérer toutes les 24 h sur https://developer.riotgames.com/) et `RIOT_ID`.

## Utilisation

```powershell
.\.venv\Scripts\python.exe -m riftlab.check   # teste la connexion : PUUID + rang
.\.venv\Scripts\python.exe -m pytest          # tests (n'appellent jamais l'API)
```
