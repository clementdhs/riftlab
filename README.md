# RiftLab

Appli perso, en local, qui importe tes parties classées de League of Legends par l'API officielle de Riot, calcule tes statistiques, te compare à des joueurs Platine de ton rôle et utilise du machine learning simple et expliqué pour te dire quoi travailler. Tout tourne sur ta machine : pas de compte, pas de serveur en ligne, les données restent dans `data/`.

Elle est pensée pour un joueur ADC avec le mid en second rôle : les statistiques couvrent tous les rôles, mais les modèles de machine learning n'apprennent que sur les parties ADC et mid. Le cahier des charges complet est dans [BRIEF.md](BRIEF.md).

## Captures d'écran

**Tableau de bord** : rang, chiffres clés, bilan de la semaine, objectifs, zones où tu meurs avant 15 min, toi face à la moyenne Platine.

![Tableau de bord](docs/screenshots/tableau-de-bord.png)

**Analyses ML** : facteurs de victoire (SHAP) pour toi et pour les ADC Platine, simulateur « et si… », fiabilité du modèle, morts les plus coûteuses, types de défaites.

![Analyses ML](docs/screenshots/analyses-ml.png)

**Détail d'une partie** : écart d'or, probabilité de victoire minute par minute avec tes morts, phase de lane sur la carte, moments clés, toi face à ton adversaire direct.

![Détail d'une partie](docs/screenshots/detail-partie.png)

Les Riot ID sont masqués sur ces captures.

## Prérequis

- **Windows, macOS ou Linux** (les commandes ci-dessous sont pour PowerShell sous Windows ; sous macOS/Linux, remplacer `.\.venv\Scripts\python.exe` par `.venv/bin/python`).
- **Python 3.15** : <https://www.python.org/downloads/>
- **Node.js 22** (avec npm) : <https://nodejs.org/>. Il sert seulement à compiler l'interface, automatiquement.
- **Un compte Riot** pour créer ta clé API (voir plus bas).

## Installation

```powershell
git clone https://github.com/clementdhs/riftlab.git
cd riftlab
py -3.15 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,app,ml]"
Copy-Item .env.example .env
```

Les extras installent : `app` le serveur (FastAPI, uvicorn), `ml` l'analyse (pandas, scikit-learn, LightGBM, SHAP), `dev` les tests (pytest).

## Créer ta clé API Riot

L'appli n'embarque aucune clé : chacun utilise la sienne.

1. Va sur le [portail développeur Riot](https://developer.riotgames.com/) et connecte-toi avec ton compte Riot.
2. Sur la page d'accueil du portail (*Dashboard*), copie la **Development API Key** (elle commence par `RGAPI-`). Coche le captcha et clique sur *Regenerate API Key* si elle a expiré.
3. Cette clé de développement **expire toutes les 24 heures** : il faut la régénérer avant chaque séance. Quand elle a expiré, l'appli le dit clairement au lieu de planter, et la page « Clé API » permet de coller la nouvelle sans toucher au fichier.

Ne publie jamais ta clé (ni dans un commit, ni dans une capture d'écran) : le fichier `.env` est exclu de Git par `.gitignore`.

## Configurer `.env`

Ouvre le `.env` créé à l'installation et remplis :

| Variable | Exemple | Rôle |
|---|---|---|
| `RIOT_API_KEY` | `RGAPI-…` | ta clé de développement |
| `RIOT_ID` | `MonPseudo#EUW` | ton Riot ID, au format `NomDeJeu#TAG` |
| `PLATFORM` | `euw1` | serveur des classements : `euw1`, `eun1`, `na1`, `kr`, `br1`, `jp1`… |
| `REGION` | `europe` | région des comptes et des parties : `europe`, `americas`, `asia` ou `sea` |

Pour EUW, garde `euw1` et `europe`. Puis vérifie la connexion :

```powershell
.\.venv\Scripts\python.exe -m riftlab.check
```

Elle affiche ton PUUID et ton rang actuel, ou un message clair si la clé ou le Riot ID ne vont pas.

## Lancer l'appli

```powershell
.\.venv\Scripts\python.exe -m riftlab.serve
```

Une seule commande : elle compile l'interface au premier lancement (puis à chaque fois que ses sources changent, après un `git pull` par exemple), démarre le serveur et ouvre <http://127.0.0.1:8000> dans le navigateur. Options : `--port 8001`, `--no-browser`, `--no-build` (sert l'interface déjà compilée).

Au démarrage, l'appli synchronise tes parties classées (solo/duo et flex), au plus une fois toutes les 30 minutes ; le bouton « Actualiser mes parties » relance une synchro à la demande. La synchro automatique se désactive dans la page « Clé API ». Avec une clé de développement, l'API limite le débit : compte 4 à 5 minutes pour 100 parties au premier import, les suivants ne téléchargent que les nouvelles parties.

### Comparaison avec les joueurs Platine

La carte « Moi vs moyenne Platine », la colonne Platine des analyses ML et la probabilité de victoire en cours de partie demandent d'importer une fois des joueurs Platine de ton rôle :

```powershell
.\.venv\Scripts\python.exe -m riftlab.compare                # ADC (défaut)
.\.venv\Scripts\python.exe -m riftlab.compare --role MIDDLE  # mid ; aussi TOP, JUNGLE, UTILITY
```

C'est long (environ 40 minutes et 2 100 appels pour ~25 joueurs, à cause des limites de débit), mais une relance est presque gratuite grâce au cache. Ensuite, clique sur « Réentraîner » dans l'écran Analyses ML (ou lance `python -m riftlab.ml`).

## Commandes utiles

```powershell
.\.venv\Scripts\python.exe -m riftlab.serve                  # l'appli complète
.\.venv\Scripts\python.exe -m riftlab.check                  # teste la clé : PUUID + rang
.\.venv\Scripts\python.exe -m riftlab.ingest                 # importe les parties en ligne de commande (--queue 440 pour la flex)
.\.venv\Scripts\python.exe -m riftlab.features --show 10     # stats des 10 dernières parties
.\.venv\Scripts\python.exe -m riftlab.compare                # importe les joueurs Platine de référence
.\.venv\Scripts\python.exe -m riftlab.ml                     # réentraîne les modèles
.\.venv\Scripts\python.exe -m riftlab.backup --list          # liste les sauvegardes de la base
```

Une seule importation tourne à la fois (synchro, `ingest` ou `compare`) : la base est sauvegardée avant chacune dans `data/backups/` (les 10 plus récentes sont gardées). Pour revenir en arrière : arrêter `riftlab.serve`, puis `python -m riftlab.backup --restore <nom>`.

## Données et confidentialité

- Les réponses brutes de l'API sont mises en cache dans `data/raw/`, la base SQLite est `data/riftlab.db`. Rien n'est envoyé ailleurs que vers l'API de Riot.
- Le dossier `data/` et le fichier `.env` ne sont jamais commités.

## Développement

```powershell
.\.venv\Scripts\python.exe -m uvicorn riftlab.api.main:app --reload   # API sur :8000
cd web; npm run dev                                                    # front sur :5173, /api redirigé
.\.venv\Scripts\python.exe -m pytest -q                                # tests Python (aucun appel API)
cd web; npm test; npm run typecheck                                    # tests et types du front
```

Les tests n'appellent jamais l'API : ils utilisent des réponses enregistrées dans `tests/fixtures/`. La CI GitHub Actions lance les deux suites à chaque push sur `main` et sur chaque pull request.

Pour refaire les captures de ce README (l'appli doit tourner sur le port 8000, Edge ou Chrome installé) : `python tools/readme_screens.py`. Le script masque les Riot ID avant de capturer.

## Avertissement

RiftLab est un projet personnel, non affilié à Riot Games et non approuvé par Riot Games.

*RiftLab isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.*

League of Legends et Riot Games sont des marques de Riot Games, Inc. L'usage de l'API est soumis aux [conditions d'utilisation des API Riot](https://developer.riotgames.com/policies/general).
