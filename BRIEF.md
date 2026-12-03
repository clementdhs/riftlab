# Brief Claude Code – RiftLab, appli de stats LoL

Source : https://claude.ai/artifact/WsFZEZQiiyViHR7gBz8BBF (copie du 2026-12-03)

## Contexte et objectif

RiftLab est une appli perso, en local, qui importe mes parties League of Legends via l'API officielle de Riot, calcule mes statistiques et utilise du machine learning pour me dire quoi travailler. Elle est pour moi seul : pas de comptes utilisateurs, pas de mise en ligne.

- **Joueur** : Riot ID `TonPseudo#EUW` (à remplacer par le mien), serveur EUW, rôle principal ADC, mid en second rôle (corrigé le 2026-12-03).
- **But** : progresser en rang en repérant mes erreurs récurrentes (morts précoces, farm, vision) et en me comparant à des joueurs de rang supérieur.
- **Priorité** : des données fiables d'abord, l'interface ensuite, le ML en dernier.

## Stack technique et structure du dépôt

Python de bout en bout pour garder un seul langage entre la collecte, les stats et le ML.

| Couche | Choix | Pourquoi |
|---|---|---|
| Langage | Python 3.15 | Un seul langage pour tout ; dernière version, toute la stack s'y installe (vérifié le 2026-12-03) |
| Appels API | `httpx` + limiteur de débit maison (ou `riotwatcher`) | Gestion fine des limites et des erreurs 429 |
| Stockage | SQLite (`sqlite3` ou SQLModel) | Local, sans serveur, suffisant pour quelques milliers de parties |
| Analyse | pandas | Calcul des stats à partir des tables |
| ML | scikit-learn, LightGBM, SHAP | Modèles simples et interprétables |
| API | FastAPI | Sert la base SQLite et, à l'étape 6, les modèles ML |
| Interface | Vue 3 + TypeScript (Vite), Vue Router, Tailwind CSS, ECharts (`vue-echarts`), TanStack Query (`@tanstack/vue-query`) | Front web fidèle aux maquettes dès l'étape 4 (décidé le 2026-12-03, Streamlit abandonné) |
| Config | `python-dotenv`, fichier `.env` | La clé API n'est jamais dans le code |
| Tests | pytest | Tests sur des réponses API enregistrées |

Structure proposée :

```
riftlab/
  .env.example        # RIOT_API_KEY=, RIOT_ID=, PLATFORM=euw1, REGION=europe
  .gitignore          # .env, data/, *.db
  README.md
  pyproject.toml
  riftlab/
    config.py         # lecture du .env
    riot_client.py    # appels API + limiteur de débit + retries
    ingest.py         # import des parties et timelines
    db.py             # schéma et accès SQLite
    features.py       # calcul des stats par partie
    ml/
      train.py
      explain.py      # SHAP
      clusters.py
    settings_store.py # réglages (.env + data/settings.json)
    serve.py          # lance l'appli en local
    api/              # FastAPI : main.py, queries.py, sync.py
  web/                # front Vue 3 + TypeScript (Vite)
  data/
    raw/              # JSON bruts de l'API (cache)
    riftlab.db
  tests/
    fixtures/         # réponses API enregistrées
```

## API Riot : clé, endpoints, limites

La clé de développement expire toutes les 24 h et doit être régénérée sur le [portail développeur Riot](https://developer.riotgames.com/). Le code doit donc détecter une clé expirée (réponse 401 ou 403) et afficher un message clair, sans planter.

**Deux hôtes différents** : les comptes et les parties passent par l'hôte régional `europe.api.riotgames.com` ; les classements passent par l'hôte de plateforme `euw1.api.riotgames.com`. La clé est envoyée dans l'en-tête `X-Riot-Token`, jamais dans l'URL.

| Besoin | Endpoint | Hôte |
|---|---|---|
| Riot ID vers PUUID | `GET /riot/account/v1/accounts/by-riot-id/{gameName}/{tagLine}` | europe |
| Liste des parties | `GET /lol/match/v5/matches/by-puuid/{puuid}/ids?queue=420&start=0&count=100` | europe |
| Détail d'une partie | `GET /lol/match/v5/matches/{matchId}` | europe |
| Timeline minute par minute | `GET /lol/match/v5/matches/{matchId}/timeline` | europe |
| Rang actuel | `GET /lol/league/v4/entries/by-puuid/{puuid}` | euw1 |
| Joueurs d'un rang (comparaison) | `GET /lol/league/v4/entries/RANKED_SOLO_5x5/{tier}/{division}` | euw1 |

Files d'attente utiles : 420 = classée solo/duo, 440 = classée flex.

**Limites de débit** (clé de développement) : 20 requêtes par seconde et 100 toutes les 2 minutes, **comptées séparément pour chaque hôte** (`europe` et `euw1` ont chacun leur quota ; vérifié dans la doc le 2026-12-03). Le client doit :

- respecter ces deux fenêtres avec un limiteur de débit ;
- sur une réponse 429, attendre la durée indiquée dans l'en-tête `Retry-After` ;
- sur une erreur 5xx, réessayer avec un délai croissant (3 essais maximum) ;
- mettre en cache chaque réponse JSON brute dans `data/raw/` et ne jamais re-télécharger une partie déjà importée.

Une partie coûte 2 requêtes (détail + timeline) : environ 50 parties toutes les 2 minutes, soit 4 à 5 minutes pour 100 parties.

La vérification des noms d'endpoints et des règles d'usage dans la [documentation officielle](https://developer.riotgames.com/apis) est la première tâche de l'étape 1.

## Modèle de données SQLite

Les JSON bruts restent dans `data/raw/` ; la base contient seulement ce dont les écrans et le ML ont besoin. Si les règles de calcul changent, on peut tout recalculer depuis les JSON bruts.

| Table | Une ligne par | Colonnes principales |
|---|---|---|
| `players` | joueur suivi (moi + joueurs de comparaison) | puuid, riot_id, tier, division, lp, is_me |
| `matches` | partie | match_id, queue_id, game_start, duration_s, patch |
| `participants` | joueur dans une partie | match_id, puuid, champion, role, team_id, win, kills, deaths, assists, cs_total, gold, damage_champs, vision_score, opponent_puuid |
| `frames` | joueur × minute | match_id, puuid, minute, gold, xp, level, cs, x, y |
| `events` | événement | match_id, timestamp_ms, type (kill, ward, objectif…), killer_puuid, victim_puuid, x, y |
| `features` | moi × partie | match_id, cs_at_10, cs_at_15, gold_diff_15, xp_diff_10, deaths_pre15, vision_per_min, kill_participation, dragons_team, win |

Règles :

- L'adversaire de lane (`opponent_puuid`) est le joueur de l'équipe adverse qui a la même `teamPosition`.
- `features` est une table dérivée : elle est recalculée par `features.py` et ne se modifie jamais à la main.
- Les écarts (`gold_diff_15`, `xp_diff_10`) se calculent toujours face à l'adversaire de lane, à partir de `frames`.

## Plan de développement par étapes

Six étapes dans l'ordre. On ne passe à la suivante que lorsque le critère de fin est rempli et que je l'ai validé.

1. **Socle et connexion** : dépôt, `.env.example`, `.gitignore`, client API avec limiteur de débit et retries.
   - Fini quand : `python -m riftlab.check` affiche mon PUUID et mon rang actuel, et une clé expirée donne un message clair.
2. **Import des parties** : `ingest.py` récupère mes 200 dernières parties classées (détail + timeline), les met en cache et remplit `matches`, `participants`, `frames` et `events`.
   - Fini quand : relancer l'import ne refait aucun appel pour les parties déjà présentes, et le nombre de parties en base correspond à celui de l'API.
3. **Calcul des stats** : `features.py` remplit la table `features`, avec des tests sur 2 ou 3 parties enregistrées dont je vérifie les chiffres à la main.
   - Fini quand : mes CS/min et mon KDA correspondent à ce qu'affiche OP.GG pour les mêmes parties.
4. **Tableau de bord (FastAPI + Vue)** : écrans Tableau de bord, Détail d'une partie et Clé API (voir la section suivante).
   - Fini quand : l'API et le front lancés, la page affiche mes vraies données et un clic sur une partie ouvre son détail.
5. **Comparaison avec un rang supérieur** : import de 20 à 30 joueurs Platine de mon rôle (ADC, puis mid) et de leurs 20 dernières parties, puis comparaison minute par minute (CS, or, niveau).
   - Fini quand : le tableau de bord affiche « moi vs moyenne Platine » à 10 et 15 min.
6. **Machine learning** : modèle de victoire, explications SHAP, regroupement des défaites, simulateur « et si… » (voir la section ML).
   - Fini quand : l'écran Analyses ML montre les facteurs, la précision du modèle en validation croisée et les types de défaites.

## Écrans à reproduire

Les maquettes sont sur le [canevas RiftLab](https://claude.ai/artifact/AyBPX5VnRX5GoFYrpKF6ek) (style « A · Sombre analytique »). Ce lien est privé : je joindrai des captures d'écran à la session Claude Code.

**Style** : fond `#0D1117`, cartes `#161B24` avec une bordure `#252C38`, texte `#E6EAF0`, texte secondaire `#9AA4B2`, accent turquoise `#2DD4BF`. Victoire en bleu `#60A5FA`, défaite en orange `#FB923C` (pas de rouge/vert, pour les daltoniens). Titres en Space Grotesk, texte en Inter.

| Écran | Contenu | Étape |
|---|---|---|
| Tableau de bord | Rang et LP ; 4 chiffres clés (victoires, CS/min, écart d'or à 15 min, morts avant 15 min) ; courbe CS/min sur 20 parties avec l'objectif 7,0 ; 5 dernières parties ; facteurs de victoire ; grille des zones où je meurs avant 15 min ; filtre 20 parties / 50 parties / saison | 4, puis 6 pour les facteurs |
| Détail d'une partie | En-tête (champion, résultat, durée, adversaire) ; KDA, CS/min, vision, dégâts ; courbe de probabilité de victoire avec mes morts ; moments clés horodatés ; tableau « moi face à mon adversaire » | 4, puis 6 pour la courbe |
| Analyses ML | Modèle, nombre de parties, précision ; facteurs SHAP colorés selon leur sens ; simulateur avec deux curseurs (morts avant 15 min, CS à 15 min) ; 3 types de défaites avec un point à travailler | 6 |
| Clé API et synchro | Riot ID, serveur, clé masquée avec Afficher et le délai d'expiration ; Tester la connexion ; files à importer ; taille de l'historique ; progression de l'import | 4 |
| Champions (à concevoir) | Stats par champion, meilleurs et pires matchups | après 6 |
| Historique (à concevoir) | Liste complète filtrable (champion, résultat, file) | après 4 |

Tous les chiffres des maquettes sont des exemples : seul leur emplacement compte.

## Machine learning

Le ML sert à trouver des pistes de travail, pas à faire de belles prédictions : on choisit des modèles simples, expliqués, et validés honnêtement.

| Brique | Méthode | Entrées | Sortie à l'écran |
|---|---|---|---|
| Modèle de victoire | Régression logistique comme référence, puis LightGBM | `features` à 15 min max (pas de stats de fin de partie, qui révèlent le résultat) | Précision en validation croisée |
| Facteurs | Valeurs SHAP moyennes et leur sens | Le modèle ci-dessus | Barres « fait gagner / fait perdre » |
| Simulateur | Prédiction du modèle en faisant varier 2 variables, les autres fixées à ma moyenne | Morts avant 15 min, CS à 15 min | Taux de victoire estimé |
| Types de défaites | KMeans (k = 3) sur les défaites, variables standardisées | `features` des défaites | 3 cartes avec la part de chaque type et son profil |
| Probabilité de victoire en cours de partie | Modèle entraîné sur les `frames` (écarts d'or, de XP, de kills, d'objectifs à chaque minute), sur mes parties et celles des joueurs de comparaison | `frames` + `events` | Courbe dans le Détail d'une partie |

Garde-fous :

- **Pas de fuite d'information** : aucune variable mesurée après 15 min dans le modèle de victoire.
- **Validation par blocs temporels** : on entraîne sur les parties anciennes et on teste sur les récentes, jamais l'inverse.
- **Taille d'échantillon** : avec moins de 100 parties, afficher un avertissement à l'écran.
- **Corrélation n'est pas causalité** : chaque écran ML affiche une phrase qui le rappelle.
- **Réentraînement** : par un bouton ou après chaque import, avec la date et le nombre de parties enregistrés.

## Règles de travail pour Claude Code

- **Une étape à la fois** : propose un plan court pour l'étape en cours, attends mon accord, code, puis montre-moi comment vérifier le critère de fin.
- **La clé API ne sort jamais du `.env`** : jamais dans le code, les logs, les tests ou un commit. Vérifie le `.gitignore` avant le premier commit.
- **Les tests n'appellent pas l'API** : ils utilisent des réponses enregistrées dans `tests/fixtures/`.
- **Commits petits et explicites**, un par sous-tâche terminée.
- **Si un endpoint ou un champ de l'API ne correspond pas à ce brief**, la documentation officielle fait foi : signale-le-moi et adapte.
- **Explique les choix de ML simplement** : je débute en machine learning et je veux comprendre ce que le modèle dit.
- **Langue** : code, noms de variables et messages de commit en anglais, textes de l'interface et explications en français.
