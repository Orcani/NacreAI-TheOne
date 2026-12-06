<p align="center">
  <img src="frontend/public/brand/nacreai-mark.png" alt="Logo NacreAI" width="132">
</p>

<h1 align="center">NACREAI</h1>

<p align="center">
  <strong>Identifier l'origine biologique de la nacre par imagerie non invasive.</strong><br>
  Data Challenge IA Pau 2026 · sujet ETIS / Institut national du patrimoine
</p>

<p align="center">
  <a href="LICENSE"><img alt="Licence MIT" src="https://img.shields.io/badge/licence-MIT-7ED4C1?style=flat-square"></a>
  <img alt="Python 3.11 et 3.12" src="https://img.shields.io/badge/python-3.11%20%7C%203.12-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="Docker" src="https://img.shields.io/badge/docker-compose-2496ED?style=flat-square&logo=docker&logoColor=white">
  <img alt="État : en construction" src="https://img.shields.io/badge/%C3%A9tat-en%20construction-64748B?style=flat-square">
</p>

> **Aucune donnée du challenge n'est dans ce dépôt**, et aucun résultat n'est encore annoncé. Les images et `Dataset_nacre.xlsx` ne sont pas diffusables : ils restent sur la machine de chacun, dans `data/`, ignoré par Git et par Docker. Tant que le pipeline n'a pas produit de résultats, l'application affiche des états vides (ou des valeurs fictives signalées par un bandeau en mode démo).

## Le sujet en bref

La nacre tapisse l'intérieur de certaines coquilles. On la trouve dans de nombreux objets patrimoniaux, mais son origine biologique s'identifie aujourd'hui surtout à l'œil, avec beaucoup d'incertitude. Le défi : **dire si une nacre vient d'un bivalve ou d'un gastéropode**, puis plus finement si possible, à partir de deux types d'images :

- **micro** : la microstructure au microscope, plusieurs zones par pièce, chacune à trois grossissements (200×200, 200×500, 200×1500) ;
- **macro** (« réflectance ») : l'iridescence photographiée sous 10 angles d'éclairage (0 à 90°), avec plusieurs temps d'exposition par angle.

Vocabulaire du sujet : un **individu** est un coquillage, un **lot** un groupe d'individus, une **pièce** un fragment d'un individu, une **zone** un endroit précis d'une pièce. L'unité d'analyse est l'individu : toutes ses images restent ensemble, soit en entraînement, soit en test.

## Ce que contient le dépôt

Le dépôt réunit deux interfaces construites en parallèle. **Le choix de celle qui sera présentée au jury reste à faire en équipe.**

| Dossier | Contenu | État |
| --- | --- | --- |
| `app/` | Application web du rendu : FastAPI + Jinja2 + HTMX, pages Identifier, Résultat, Pourquoi, Données, Performances, Sobriété, Méthode | Interface complète ; lit les résultats dans `outputs/`, pas encore de vraie prédiction |
| `src/` | Pipeline d'analyse attendu par `app/` (extraction, entraînement, `predict.py`) | Vide pour l'instant |
| `backend/` | Paquet Python `nacreai` : import de `Dataset_nacre.xlsx`, audit d'images, descripteurs (couleur, texture, fréquence), validation groupée par individu, API FastAPI | Implémenté et testé sur données synthétiques |
| `frontend/` | Interface React + TypeScript reliée à `backend/` | Pages Vue d'ensemble, Données, Laboratoire, Expériences ; 4 pages encore vides |
| `experiments/` | Scripts en ligne de commande : import du classeur, audit, modèles de référence | Prêts, pas encore lancés sur les vraies données |
| `tests/` | Tests de `app/` | 23 tests |
| `notebooks/` | Exploration dans JupyterLab | Vide |
| `docs/` | Architecture, méthode, sécurité, impact environnemental, [audit du dépôt](docs/AUDIT.md) | |
| `data/` | Données du challenge, **locales uniquement** (montées en lecture seule dans Docker) | Ignoré par Git et Docker |
| `outputs/` | Résultats du pipeline lus par `app/` | Ignoré par Git et Docker |

## Démarrage rapide (application `app/`)

Prérequis : Docker et `make` (Linux, macOS ou WSL). Rien d'autre à installer : tout tourne dans un conteneur, avec les versions figées dans `requirements.lock`.

```bash
make
```

Cette commande construit l'image, contrôle le style, lance les tests, démarre l'application sur <http://127.0.0.1:8000> et vérifie que chaque page répond. Par défaut, l'application utilise le **vrai modèle** : déposez une ou plusieurs images micro (grossissement 200×200) sur la page Identifier pour obtenir un verdict bivalve / gastéropode.

- Le classifieur micro est livré avec le code (`models/model_micro.joblib`, 26 Ko : moyennes, écarts-types et coefficients d'une régression logistique, aucune image ni nom de fichier) et copié dans l'image Docker.
- Les poids de DINOv2 ViT-S/14 (`facebook/dinov2-small`, licence Apache 2.0, environ 90 Mo) se téléchargent depuis Hugging Face à la première analyse, puis restent dans le volume `model-cache` : il faut une connexion internet la première fois, et cette première analyse prend une quinzaine de secondes.
- Sous **70 % de confiance** (seuil fixé à l'avance), l'outil répond « Indéterminé » et recommande une analyse en laboratoire.
- Seule la branche micro décide : la macro n'a pas de classifieur (trop peu de coquillages photographiés).
- Ce que montre un résultat réel :
  - le vote de chaque image (page Pourquoi) ;
  - la texture mesurée par transformée de Fourier 2D (période dominante en pixels, orientation, spectre), présentée comme une description que le modèle n'utilise pas ;
  - l'énergie de la prédiction, estimée par CodeCarbon : il n'y a pas de capteur matériel sous WSL ou Docker.
- Si le modèle contient les centres des classes et un vecteur moyen par coquillage d'entraînement, l'app écarte aussi les images trop différentes des images d'entraînement et affiche les 3 coquillages les plus proches.

Pour la démonstration de l'interface avec des valeurs fictives (bandeau sur chaque page) :

```bash
NACRE_DEMO=1 docker compose up -d app
```

| Commande | Effet |
| --- | --- |
| `make` ou `make all` | Construire, contrôler le style, tester, démarrer l'app et vérifier chaque page |
| `make up`, `make down`, `make logs` | Démarrer, arrêter, suivre les journaux de l'app |
| `make lab` | JupyterLab sur <http://127.0.0.1:8888> (jeton : variable `JUPYTER_TOKEN`) |
| `make test`, `make lint`, `make smoke` | Une étape seule |
| `make licences`, `make audit` | Licences des dépendances, vulnérabilités connues |
| `make clean`, `make fclean`, `make re` | Nettoyer ; tout supprimer ; tout reconstruire de zéro |
| `make help` | Toutes les cibles |

Traitement en lot (une fois `src/` écrit) : `docker compose run --rm pipeline python -m src.extract`.

Les ports ne sont ouverts que sur la machine locale (`127.0.0.1`), le conteneur ne tourne pas en root, et les images déposées dans l'application sont analysées en mémoire, sans être écrites sur disque.

## Lancer l'interface `backend/` + `frontend/`

Cette interface se lance sans Docker. Prérequis : Python 3.11 à 3.13, Node.js 22.

```bash
./scripts/setup.sh                      # Windows : .\scripts\setup.ps1
.venv/bin/python -m uvicorn nacreai.main:app --app-dir backend/src --reload --port 8000
```

Dans un second terminal :

```bash
cd frontend && npm run dev
```

Interface sur <http://localhost:5173>, API sur <http://localhost:8000> (documentation interactive sur `/docs`). Réglages dans `.env` (modèle : `.env.example`, variables `NACREAI_*`).

Les fichiers `docker/backend.Dockerfile` et `docker/frontend.Dockerfile` existent, mais ne sont pas branchés sur `docker-compose.yml`, qui lance `app/`.

## Travailler avec les données

Placer les fichiers reçus ainsi, sans jamais les ajouter à Git ni les envoyer à un service en ligne :

```text
data/raw/challenge-2026/
├── Dataset_nacre.xlsx
└── Images/
    ├── micro/lot03_ind1/…
    └── macro/lot20_ind1/…
```

Le chemin d'une image se reconstruit avec les colonnes du classeur : `Images/dossier/sous_dossier/nom_image`.

1. **Importer le classeur** : `python experiments/import_challenge_dataset.py --workbook data/raw/challenge-2026/Dataset_nacre.xlsx --images data/raw/challenge-2026/Images`. Produit `data/manifests/nacre_manifest.csv` et un rapport d'import ; les associations ambiguës restent non attribuées, à vérifier à la main.
2. **Auditer les images** : `python experiments/run_audit.py --data data/raw`. Dimensions, doublons exacts et probables, indicateurs de qualité, dans `data/reports/`.
3. **Modèles de référence** : `python experiments/run_baselines.py --manifest data/manifests/reviewed_labels.csv --images data/raw/challenge-2026/Images --features fusion --seed 42`. Validation groupée par individu ; résultats dans `artifacts/experiments/`. Le CSV attendu a pour en-tête `image_path,specimen_id,label`.

Voir la [liste de vérification à l'arrivée des données](docs/DATASET_INTEGRATION_CHECKLIST.md).

## Échange entre le pipeline et l'application

L'application ne calcule rien de lourd : elle lit ce que le pipeline écrit dans `outputs/`. Tant qu'un fichier manque, la page correspondante affiche un état vide. Ce format est une **proposition**, à valider en équipe (exemples dans `app/demo.py`, lecture dans `app/results.py`) :

| Fichier | Page | Contenu attendu |
| --- | --- | --- |
| `outputs/dataset_summary.json` | Données | Effectifs, part d'« Inconnu » par niveau taxonomique, carte UMAP, étiquettes douteuses |
| `outputs/metrics.json` | Performances | Scores micro, macro et fusion, matrices de confusion, seuil d'abstention |
| `outputs/energy.json` | Sobriété | Mesures CodeCarbon par étape (extraction, entraînement, une prédiction) |
| `outputs/model.joblib` + `src/predict.py` | Identifier | Verdict, confiance, avis micro et macro, courbe couleur par angle, coquillages les plus proches |

## Intégration continue

La CI GitHub Actions ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) se lance **à chaque push, sur toutes les branches**, et sur chaque pull request. Un push n'est correct que si toutes les coches sont vertes :

| Contrôle | Ce qu'il vérifie | À lancer en local |
| --- | --- | --- |
| Garde-fous | Aucun fichier dans `data/`, `outputs/`, `artifacts/` (sauf `.gitkeep`) ; aucune image, tableur ou modèle hors des dossiers d'interface ; aucun `.env` ; aucun fichier de plus de 5 Mo | `git ls-files data outputs artifacts` |
| Style | `ruff` sur `app/`, `src/`, `tests/` | `make lint` |
| Backend | Tests de `backend/` | `cd backend && python -m pytest -q` |
| Frontend | Tests et build de `frontend/` | `cd frontend && npm test && npm run build` |
| Docker | Image, tests de `app/`, démarrage, chaque page, utilisateur non root, inventaire des licences, scan de l'image (Grype) | `make` |
| Audit | Vulnérabilités connues des dépendances Python (signale sans bloquer) | `make audit` |

Une image est publiée sur GitHub Container Registry quand un tag `vX.Y.Z` est poussé ([`release.yml`](.github/workflows/release.yml)). Avant chaque commit, `make hooks` installe des contrôles locaux (pre-commit).

## Règles de l'équipe

- **Données** : jamais dans Git, jamais dans une image Docker, jamais envoyées à un service en ligne, y compris un assistant IA. Les agents IA suivent [`AGENTS.md`](AGENTS.md).
- **Licences** : toute dépendance doit avoir une licence approuvée par l'OSI (règle du challenge). L'indiquer en commentaire dans `requirements.txt` et ajouter sa version figée (`paquet==version`) dans `requirements.lock`.
- **Git** : on ne pousse jamais directement sur `main` ; on travaille sur une branche et on passe par une pull request.

## Charte graphique

L'interface web (`app/`, FastAPI + Jinja2 + HTMX) suit cette charte. Les valeurs vivent dans un seul fichier : [`app/static/css/nacre.css`](app/static/css/nacre.css). Pour modifier une couleur, change le jeton dans ce fichier, jamais une couleur en dur dans une page.

### Principes

- **La réponse d'abord.** Le verdict est en haut ; les explications se déplient à la demande.
- **L'incertitude se montre.** La confiance est toujours affichée. Sous le seuil (fixé en validation), l'outil répond « Indéterminé », en gris neutre et jamais en rouge, car ce n'est pas une erreur.
- **Rien d'inventé.** Sans résultat du pipeline, la page affiche un état vide. Les valeurs fictives n'apparaissent qu'avec `NACRE_DEMO=1`, et un bandeau le signale sur chaque page.
- **Peu de texte.** En dehors des pages « Pourquoi » et « Méthode », une ligne au plus par bloc ; le détail va dans une infobulle ⓘ.
- **Vocabulaire du métier.** On écrit « bivalve », « gastéropode », « tablettes » ; les termes techniques ont une infobulle.

### Couleurs

Deux thèmes, Nuit (par défaut) et Jour, choisis dans la barre latérale et mémorisés dans le navigateur. Au premier passage, le thème suit le réglage du système.

| Jeton | Rôle | Nuit | Jour |
| --- | --- | --- | --- |
| `--bg` | Fond de page | `#0E1416` | `#F3F6F7` |
| `--surf` | Cartes, barre latérale | `#151D20` | `#FFFFFF` |
| `--surf2` | Encarts dans une carte | `#1C272B` | `#EAF0F2` |
| `--line` / `--line2` | Bordures fines / marquées | `#22303A` / `#3A4A52` | `#D7E0E3` / `#B3C0C5` |
| `--tx` | Texte principal | `#E8EEF0` | `#142024` |
| `--tx2` | Texte secondaire | `#9AA9AE` | `#4E5F65` |
| `--link` | Liens, validations | `#7FD1C0` | `#1D7364` |
| `--acc` | Bouton principal (texte `#0E1416`) | `#7FD1C0` | `#7FD1C0` |

Couleurs des classes : chaque classe a **une forme en plus de la couleur**, pour rester lisible par les personnes daltoniennes et à l'impression.

| Classe | Forme | Barres et points | Texte nuit | Texte jour |
| --- | --- | --- | --- | --- |
| Bivalve | ■ | `#5B9BD5` | `#7DB3E3` | `#2F6DA8` |
| Gastéropode | ▲ | `#E0A458` | `#E0A458` | `#94560F` |
| Indéterminé | ● | `#8A9499` | `#AAB4B8` | `#5E686D` |

Contrastes mesurés (texte sur carte, WCAG 2.1) : tous au-dessus de 4,5:1, le niveau AA. Le plus faible est le texte bivalve en mode jour, à 5,4:1 ; le bouton principal est à 10,4:1.

### Typographie

- Titres et chiffres : **Space Grotesk**, 600 ou 700.
- Texte courant : **Inter**, 400 à 600 ; 16 px, 15 px dans les cartes, 13 px pour les légendes.
- Les deux polices sont sous licence OFL (approuvée par l'OSI). L'app ne les télécharge pas : sans elles, elle utilise la police du système, pour fonctionner hors ligne et sans appel externe.
- Libellés de section : 13 px, majuscules, espacement 0,08 em, couleur `--tx2`.

### L'effet nacré

La nacre est iridescente : sa couleur change quand on l'incline. L'interface reprend ce comportement, **seulement au survol d'une zone avec la souris**.

- Une zone est un élément avec la classe `.zone` (cartes, zones de dépôt).
- Sous le pointeur apparaît un reflet aux cinq teintes de la nacre : `#F2C4D6`, `#F6D8C2`, `#BFE8DA`, `#BFD8F2`, `#D4C8F0`. La teinte tourne avec la position horizontale du pointeur, comme une coquille qu'on incline.
- Le reflet passe **sous le texte**, qui reste net. Son intensité est réglée par thème (`--nacre-strength`).
- **Pas d'effet nacré sur le logo, les icônes ou les illustrations**, et rien d'animé au repos : sans mouvement de la souris, aucun calcul.
- Le bouton **« Effets nacrés »** de la barre latérale coupe l'effet ; le choix est mémorisé. Si le système demande moins d'animations, l'effet est coupé par défaut.
- Sur écran tactile il n'y a pas de survol, donc pas d'effet.

### Composants

| Composant | Classe CSS | Règle |
| --- | --- | --- |
| Carte | `.card` | Rayon 16 px, bordure `--line`, marge intérieure 24 × 28 px |
| Bouton principal | `.btn.primary` | Un seul par écran (« Identifier une nacre », « Lancer l'identification ») |
| Bouton secondaire | `.btn` | Bordure `--line2`, état choisi signalé par `aria-pressed` |
| Infobulle | `.info` (macro `ui.info`) | ⓘ au survol ou au clavier ; une ou deux phrases |
| Pastille | `.pill`, `.pill.ok` | Statuts courts : « ✓ Accord », « Retenu » |
| Jauge de confiance | `.gauge` | Trait vertical = seuil, affiché seulement s'il vient de la validation |
| État vide | macro `ui.empty` | Titre, une phrase, un lien vers la suite |
| Bandeau | `.banner` | Avertissements : démonstration, source unique |

### Accessibilité

- Cibles cliquables d'au moins 44 px de haut ; contour de focus visible (`--acc`, 2 px).
- Lien « Aller au contenu » en tête de page ; les graphiques SVG ont un `aria-label`.
- La jauge est un `role="meter"` ; les messages d'erreur sont des `role="alert"`.
- Aucune information transmise par la couleur seule (formes ■ ▲ ●, libellés).

## Sources et licences externes

| Élément | Usage | Licence |
| --- | --- | --- |
| Sujet et données du Data Challenge (ETIS, INP, IA Pau) | Images et `Dataset_nacre.xlsx` | Non diffusables, jamais dans ce dépôt |
| PyTorch, torchvision | Réseaux pré-entraînés (version CPU) | BSD-3-Clause |
| Hugging Face `transformers` | Chargement de DINOv2 (prévu) | Apache-2.0 |
| scikit-learn, scikit-image, SciPy, NumPy, pandas | Modèles, descripteurs d'image, calcul | BSD-3-Clause |
| `tmm` | Modèle optique de couches minces (prévu) | MIT |
| `umap-learn` | Carte non supervisée des individus | BSD-3-Clause |
| CodeCarbon | Mesure de l'énergie consommée | MIT |
| FastAPI, Uvicorn, Jinja2 | Application web `app/` | MIT, BSD-3-Clause, BSD-3-Clause |
| htmx 2.0.11 | Interactions de `app/` sans framework JavaScript | 0BSD ([provenance et empreinte](app/static/vendor/README.md)) |
| React, Vite, ECharts | Interface `frontend/` | MIT, MIT, Apache-2.0 |

Les poids de modèles pré-entraînés (DINOv2, ResNet-50) seront cités ici avec leur licence s'ils sont utilisés dans le rendu. L'inventaire complet des licences installées s'obtient avec `make licences`.

## Licence

Le code de NacreAI est distribué sous [licence MIT](LICENSE). Cette licence ne donne aucun droit sur les données du challenge, ni sur les poids de modèles de tiers : se reporter à leurs conditions propres.
