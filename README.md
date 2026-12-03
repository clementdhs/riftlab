# RiftLab

Appli perso, en local, qui importe mes parties League of Legends via l'API Riot, calcule mes statistiques et utilise du machine learning pour me dire quoi travailler. Voir [BRIEF.md](BRIEF.md).

## Installation

Python 3.15 et Node.js 22 requis.

```powershell
py -3.15 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,app,ml]"
Copy-Item .env.example .env
```

L'interface (web/) est installée et compilée automatiquement au premier lancement de `riftlab.serve`, puis recompilée quand ses sources changent (après un `git pull` par exemple).

Puis ouvrir `.env` et renseigner `RIOT_API_KEY` (clé de développement, à régénérer toutes les 24 h sur https://developer.riotgames.com/) et `RIOT_ID`. La clé peut aussi être changée depuis la page « Clé API » de l'appli.

## Utilisation

```powershell
.\.venv\Scripts\python.exe -m riftlab.serve        # compile l'interface si besoin, ouvre http://127.0.0.1:8000 (--no-build pour sauter)
.\.venv\Scripts\python.exe -m riftlab.check        # teste la connexion : PUUID + rang
.\.venv\Scripts\python.exe -m riftlab.ingest       # importe les parties en ligne de commande
.\.venv\Scripts\python.exe -m riftlab.features --show 10   # stats des 10 dernières parties
```

## Développement

```powershell
.\.venv\Scripts\python.exe -m uvicorn riftlab.api.main:app --reload   # API sur :8000
cd web; npm run dev                                                    # front sur :5173, /api redirigé
.\.venv\Scripts\python.exe -m pytest                                   # tests Python (aucun appel API)
cd web; npm test; npm run typecheck                                    # tests et types du front
```
