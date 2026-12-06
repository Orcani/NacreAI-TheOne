<p align="center">
  <img src="app/static/img/logo-nacre.png" alt="Logo NacreAI" width="96">
</p>

<h1 align="center">NACREAI</h1>

<p align="center">
  <strong>Bivalve ou gastéropode ? Identifier l'origine biologique d'une nacre à partir d'images, sans l'abîmer.</strong><br>
  Data Challenge IA Pau 2026 · sujet ETIS / Institut national du patrimoine · équipe The One
</p>

<p align="center">
  <a href="LICENSE"><img alt="Licence MIT" src="https://img.shields.io/badge/licence-MIT-7ED4C1?style=flat-square"></a>
  <img alt="Python 3.11" src="https://img.shields.io/badge/python-3.11-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="Docker Compose" src="https://img.shields.io/badge/docker-compose-2496ED?style=flat-square&logo=docker&logoColor=white">
  <img alt="État : prototype fonctionnel" src="https://img.shields.io/badge/%C3%A9tat-prototype%20fonctionnel-64748B?style=flat-square">
</p>

> **Aucune donnée du challenge n'est dans ce dépôt.** Les images et le descripteur Excel ne sont pas diffusables : ils restent sur la machine de chacun, dans des dossiers ignorés par Git et par Docker. Le dépôt contient le code, et un petit classifieur entraîné (116 Ko de coefficients et de vecteurs moyens, sans aucune image).

## Sommaire

1. [Présentation](#présentation)
2. [Contexte et problématique](#contexte-et-problématique)
3. [Fonctionnalités](#fonctionnalités)
4. [Aperçu](#aperçu)
5. [Installation et lancement](#installation-et-lancement)
6. [Guide d'utilisation](#guide-dutilisation)
7. [L'IA dans NacreAI](#lia-dans-nacreai)
8. [Architecture technique](#architecture-technique)
9. [Configuration](#configuration)
10. [Mettre à jour le modèle](#mettre-à-jour-le-modèle)
11. [Limites et perspectives](#limites-et-perspectives)
12. [Équipe](#équipe)
13. [Sources et licences](#sources-et-licences)

## Présentation

NacreAI est une application web locale : on dépose les images au microscope d'un objet en nacre, l'outil indique s'il vient d'un **bivalve** (huître perlière, moule…) ou d'un **gastéropode** (ormeau, troque…), avec sa confiance, et explique sur quoi il s'appuie. **Quand les indices ne suffisent pas, il répond « Indéterminé »** plutôt que de deviner.

- **Pour qui** : les restaurateurs et conservateurs du patrimoine, et les chercheurs qui étudient la nacre (projet NACCCRE / IRIS porté par ETIS et l'INP).
- **Objectif** : remplacer, quand c'est possible, un prélèvement destructif ou un avis à l'œil par une identification non invasive, fiable et sobre.
- **Principe** : tout tourne sur la machine de l'utilisateur ; les images ne sont ni envoyées ni enregistrées.

## Contexte et problématique

La nacre tapisse l'intérieur de certaines coquilles. On la trouve dans des marqueteries, des instruments, des bijoux et des objets de musée. Connaître son origine aide à dater, restaurer et authentifier ces objets, mais aujourd'hui cette identification se fait surtout à l'œil, avec beaucoup d'incertitude, ou par un prélèvement qui abîme l'objet.

La nacre est un empilement de tablettes d'aragonite (200 à 1 100 nm d'épaisseur) séparées par de fines couches organiques. Les épaisseurs se recouvrent entre bivalves et gastéropodes ; la différence est surtout dans l'**organisation latérale** des tablettes : en colonnes chez les gastéropodes, en terrasses décalées chez les bivalves. C'est cette microstructure que l'on voit au microscope.

Le challenge fournit deux types d'images :

- **micro** : la microstructure au microscope, plusieurs zones par pièce, à trois grossissements (200×200, 200×500, 200×1500) ;
- **macro** : l'iridescence photographiée sous 10 angles d'éclairage (0 à 90°), avec plusieurs temps d'exposition.

L'unité d'analyse est l'**individu** (un coquillage) : toutes ses images restent ensemble, soit en entraînement, soit en test, pour ne pas surestimer la performance.

## Fonctionnalités

| | Fonctionnalité | Détail |
| --- | --- | --- |
| ✅ Disponible | Identification bivalve / gastéropode | À partir d'une ou plusieurs images micro au grossissement 200×200 |
| ✅ Disponible | Confiance et abstention | Jauge de confiance ; sous **70 %** (seuil fixé à l'avance), réponse « Indéterminé » et conseil d'analyse en laboratoire |
| ✅ Disponible | Vote de chaque image | Le verdict est la moyenne des images ; la page « Pourquoi » montre la probabilité de chacune |
| ✅ Disponible | Texture par transformée de Fourier 2D | Période dominante (en pixels), orientation des motifs, spectre de la première image ; description, **non utilisée par le modèle** |
| ✅ Disponible | Énergie de chaque prédiction | Estimée par CodeCarbon (Wh et gCO₂e, électricité française) et affichée sous le résultat |
| ✅ Disponible | Avertissement de grossissement | Les images 200×500 et 200×1500 sont analysées mais signalées, avec la liste des fichiers et la raison |
| ✅ Disponible | Dépôt d'images maîtrisé | Jusqu'à 1 Go au total et 100 images par source ; liste des fichiers avec bouton « Retirer » ; raison affichée pour chaque fichier refusé |
| ✅ Disponible | Mode démonstration | Toute l'interface avec des valeurs fictives, signalées par un bandeau (`NACRE_DEMO=1`) |
| ✅ Disponible | Refus des images hors sujet | Une image plus éloignée des images d'entraînement que 99 % d'entre elles est écartée ; si toutes le sont, réponse « Images non reconnues » |
| ✅ Disponible | Coquillages de référence les plus proches | Les 3 coquillages d'entraînement (sur 28) qui ressemblent le plus à l'échantillon, avec leur classe |
| ✅ Disponible | Page Sobriété : énergie par étape | Mesurée avec CodeCarbon (extraction, entraînement, une prédiction, détail par composant), livrée dans `models/energy.json` ; `make energie` la refait |
| 🟡 Partiel | Pages Données, Performances | Prêtes ; se remplissent quand le pipeline écrit ses fichiers dans `outputs/` ; sinon état vide |
| ⏳ À venir | Classification par les images macro | Pas de classifieur : trop peu de coquillages photographiés en macro |
| ⏳ À venir | Courbe couleur selon l'angle, épaisseur des tablettes | Calcul CIELAB prototypé dans `experiments/step3_macro_cielab.py`, pas encore dans l'application |
| ⏳ À venir | Niveau taxonomique plus fin (ordre, famille) | Effectifs trop faibles : plusieurs ordres n'ont qu'un seul individu |

## Aperçu

Captures de l'application en mode réel. Le résultat ci-dessous a été obtenu sur **deux images de test synthétiques** (du bruit, pas de la nacre) : l'outil les reconnaît comme trop différentes des images d'entraînement et **refuse de conclure**, au lieu d'inventer une réponse.

| Accueil | Dépôt des images |
| --- | --- |
| ![Page d'accueil](docs/captures/accueil.jpg) | ![Page Identifier : deux zones de dépôt, micro et macro](docs/captures/identifier.jpg) |
| **Résultat : verdict, confiance, seuil** | **Résultat : vote des images, texture, énergie** |
| ![Résultat : Indéterminé, images non reconnues](docs/captures/resultat.jpg) | ![Pourquoi cette réponse : 2 images écartées, texture, énergie](docs/captures/resultat-pourquoi.jpg) |
| **Pourquoi : probabilité de chaque image, spectre de Fourier** | **Sobriété : énergie mesurée par étape et par composant** |
| ![Page Pourquoi : vote de chaque image et spectre de Fourier](docs/captures/pourquoi.jpg) | ![Page Sobriété : 0,246 Wh pour l'extraction, 0,99 mWh par prédiction](docs/captures/sobriete.jpg) |

## Installation et lancement

### Prérequis

| Outil | Version testée | Utilité |
| --- | --- | --- |
| Git | toute version récente | Récupérer le projet |
| Docker avec Docker Compose v2 | Docker 29, Compose 5 | Construire et lancer l'application dans un conteneur |
| make | GNU Make | Enchaîner les commandes (`make`) |
| Connexion internet | la première fois | Télécharger les dépendances et les poids de DINOv2 (environ 90 Mo) |
| Espace disque | environ 4 Go | Image Docker (3,6 Go, PyTorch CPU compris) |

Linux et macOS fonctionnent directement. **Sous Windows**, utiliser WSL 2 avec Docker Desktop, et lancer les commandes dans le terminal Ubuntu. Aucun GPU n'est nécessaire.

### 1. Récupérer le projet

```bash
git clone https://github.com/Orcani/NacreAI-TheOne.git
cd NacreAI-TheOne
```

### 2. Configuration

**Rien à configurer pour l'application** : aucun fichier `.env`, aucune clé d'API. Les réglages possibles sont décrits dans [Configuration](#configuration). Le fichier `.env.example` ne concerne que l'ancien prototype `backend/` + `frontend/`.

### 3. Démarrer

```bash
make
```

Cette commande construit l'image, contrôle le style du code, lance les tests, démarre l'application et vérifie que chaque page répond. Elle se termine par `OK : app prête sur http://127.0.0.1:8000`.

Pour seulement démarrer l'application, sans les contrôles : `make up`.

### 4. Ouvrir l'application

**<http://127.0.0.1:8000>** · aucun identifiant. Le port n'est ouvert que sur la machine locale.

Au démarrage, l'application précharge DINOv2 en arrière-plan : comptez une quinzaine de secondes (plus, la toute première fois, le temps du téléchargement) avant que la première analyse soit rapide. Ensuite, une analyse prend environ 3 secondes, dont l'essentiel pour la mesure d'énergie.

### 5. Arrêter

```bash
make down
```

Les conteneurs s'arrêtent. Aucune image déposée n'a été enregistrée. Les poids de DINOv2 restent dans le volume Docker `model-cache`, pour ne pas les retélécharger ; `make fclean` supprime l'image et ce volume.

### Autres commandes

| Commande | Effet |
| --- | --- |
| `make` ou `make all` | Construire, contrôler le style, tester, démarrer l'app et vérifier chaque page |
| `make up` / `make down` | Démarrer (et attendre que l'app soit prête) / arrêter |
| `make logs` / `make ps` | Suivre les journaux / état des conteneurs |
| `make test` / `make lint` / `make smoke` | Tests avec couverture / style (ruff) / chaque page répond |
| `make lab` | JupyterLab sur <http://127.0.0.1:8888> (jeton : variable `JUPYTER_TOKEN`) |
| `make licences` / `make audit` | Inventaire des licences / vulnérabilités connues des dépendances |
| `make energie` | Mesure l'énergie des trois étapes (images synthétiques, jamais les données) et la livre dans `models/energy.json` |
| `make energie-essai` | Essai de la mesure CodeCarbon sur un calcul factice |
| `make clean` / `make fclean` / `make re` | Nettoyer / tout supprimer / tout reconstruire |
| `make help` | Toutes les cibles |

## Guide d'utilisation

1. Cliquer sur **« Identifier une nacre »**.
2. Dans **Images micro**, choisir une ou plusieurs images d'un **même coquillage**, au grossissement **200×200** (TIFF, PNG ou JPEG). On peut ajouter des images en plusieurs fois et retirer chacune avant l'envoi.
3. Cliquer sur **« Lancer l'identification »**.
4. Lire le résultat :
   - le **verdict** (Bivalve ■, Gastéropode ▲ ou Indéterminé ●) et la **confiance** ; le trait vertical sur la jauge est le seuil de 70 % ;
   - si des images ne ressemblent à aucune image d'entraînement, elles sont écartées et l'outil le dit ;
   - **Pourquoi cette réponse** : combien d'images penchent de chaque côté, et la texture mesurée ;
   - les **coquillages de référence les plus proches** ;
   - en bas, l'**énergie** consommée par cette prédiction.
5. **« Voir l'explication complète »** ouvre la page *Pourquoi* : la probabilité de chaque image et le spectre de Fourier.

Les images macro sont acceptées mais pas encore utilisées pour décider : l'application le signale.

**Mode démonstration** : pour présenter toute l'interface prévue (courbe couleur, épaisseur, cohérence micro / macro, coquillages proches) avec des **valeurs fictives**, signalées par un bandeau sur chaque page :

```bash
NACRE_DEMO=1 docker compose up -d app
```

Revenir au mode réel : `docker compose up -d app`.

## L'IA dans NacreAI

### Le modèle

| Élément | Choix | Pourquoi |
| --- | --- | --- |
| Extraction | **DINOv2 ViT-S/14** (`facebook/dinov2-small`, Meta AI, licence Apache 2.0), **figé** | Réseau pré-entraîné sans étiquettes, qui décrit bien les textures ; on ne le réentraîne pas : trop peu de données |
| Description d'une image | Jeton CLS + moyenne des jetons de patchs = 768 nombres | Résume l'image entière et ses détails locaux |
| Classifieur | Standardisation + **régression logistique** (scikit-learn) | Peu de paramètres, rapide, probabilités interprétables, robuste avec peu d'exemples |
| Contrôle hors domaine | Distance de chaque image au centre de la classe la plus proche ; au-delà de la distance de 99 % des images d'entraînement, l'image est écartée | Le classifieur ne connaît que deux classes : sans ce contrôle, n'importe quelle image recevrait un verdict |
| Décision | Moyenne des probabilités des images retenues ; « Indéterminé » sous 70 % | Une image isolée qui se trompe pèse peu ; l'outil ne force pas une réponse |
| Coquillages proches | Similarité cosinus avec le vecteur moyen de chacun des 28 coquillages d'entraînement | Montrer des références concrètes plutôt qu'un chiffre seul |

Le classifieur a été entraîné sur les images micro 200×200 du challenge (28 coquillages : 15 bivalves, 13 gastéropodes), avec des poids qui équilibrent les coquillages (un individu photographié souvent ne domine pas les autres). Il est livré dans `models/model_micro.joblib` (116 Ko : moyennes, écarts-types, coefficients, deux centres de classe et un vecteur moyen par coquillage avec son identifiant `lot_individu` ; ni image ni nom de fichier).

### Le parcours d'une image

```mermaid
flowchart LR
    A[Image micro déposée] --> B[Contrôle : format, taille, 1 Go max]
    B --> C[Préparation identique à l'entraînement<br>RGB, 256 px, recadrage 224 × 224]
    C --> D[DINOv2 figé<br>768 nombres]
    D --> K{Proche des images<br>d'entraînement ?}
    K -- non --> L[Image écartée]
    K -- oui --> E[Standardisation +<br>régression logistique]
    E --> F[Moyenne sur les images retenues]
    F --> G{Confiance ≥ 70 % ?}
    G -- oui --> H[Bivalve ou Gastéropode]
    G -- non --> I[Indéterminé<br>+ analyse en laboratoire]
    C --> J[Fourier 2D<br>description seulement]
```

### Validation

La performance se mesure **par individu** : validation croisée à 5 plis sur les coquillages, stratifiée par classe et répétée 3 fois (`StratifiedKFold`). À chaque tour, toutes les images des coquillages de test sont mises de côté ; le modèle est entraîné sur les autres coquillages, puis testé sur eux. Mesurer image par image surestimerait la performance, car les images d'un même coquillage se ressemblent. Script : `experiments/step2_classe_micro.py`.

> Les scores de validation seront ajoutés ici et sur la page *Performances* de l'application.

### Confidentialité, coût, sobriété

- **Confidentialité** : l'analyse est locale. Les images restent en mémoire le temps du calcul, ne sont jamais écrites sur disque ni envoyées. Le seul accès réseau est le téléchargement des poids de DINOv2 depuis Hugging Face, la première fois.
- **Coût** : aucune API payante, aucun GPU. Tout tourne sur un processeur ordinaire.
- **Sobriété** : un petit réseau figé (22 M de paramètres) plutôt qu'un grand réseau réentraîné. Mesures CodeCarbon sur notre poste (`make energie`) :

  | Étape | Énergie | Détail |
  |---|---|---|
  | Extraction des caractéristiques (332 images) | 0,246 Wh | environ 29 s |
  | Entraînement (régression logistique) | 0,0027 mWh | moins de 0,1 s |
  | Une prédiction (une image) | 0,99 mWh | DINOv2 84 %, texture Fourier 16 %, classifieur < 1 % |

  Les mesures se font sur des images synthétiques de même taille : le calcul ne dépend que de la taille des entrées, et les données du challenge ne sortent jamais du poste.
- **Énergie, à dire honnêtement** : sous WSL et Docker, il n'y a pas de capteur d'énergie lisible. CodeCarbon **estime** donc la consommation (puissance nominale du processeur × charge du processus, plus un forfait mémoire), puis applique l'intensité carbone de l'électricité française. Mode hors ligne : rien n'est envoyé.

## Architecture technique

### Technologies

| Couche | Technologies |
| --- | --- |
| Application web | FastAPI, Jinja2, HTMX (pas de framework JavaScript), CSS maison |
| IA | PyTorch (CPU), Hugging Face `transformers` (DINOv2), scikit-learn, NumPy, Pillow |
| Mesure | CodeCarbon (hors ligne, pays : France) |
| Conteneurs | Docker (Python 3.11 slim, utilisateur non root), Docker Compose, Makefile |
| Qualité | pytest, ruff, GitHub Actions (garde-fous données, tests, scan de l'image), pre-commit |

### Composants

```mermaid
flowchart TB
    U[Navigateur<br>127.0.0.1:8000] -->|images, en mémoire| APP[app/ : FastAPI + Jinja2 + HTMX]
    APP -->|predict| P[src/predict.py]
    P --> M[models/model_micro.joblib<br>classifieur livré]
    P --> HF[(Volume model-cache<br>poids DINOv2)]
    P --> T[src/texture.py<br>Fourier 2D]
    P --> E[src/energy.py<br>CodeCarbon]
    APP -->|lecture seule| O[outputs/<br>résultats du pipeline, optionnels]
```

### Organisation du dépôt

```text
NacreAI/
├── app/                 Application web du rendu (pages, gabarits, CSS, JS)
├── src/                 Prédiction (predict.py), texture (texture.py), énergie, métriques
├── models/              Classifieur micro livré (model_micro.joblib)
├── experiments/         Scripts d'expériences : exploration, classe et ordre (micro, macro), CIELAB, explicabilité
├── tests/               Tests de l'application et de la prédiction (pytest)
├── docs/                Méthode, sécurité, impact environnemental, charte graphique, captures
├── notebooks/           Exploration dans JupyterLab
├── data/  outputs/      Données et résultats locaux : ignorés par Git et Docker
├── backend/  frontend/  Prototype antérieur (API + React), conservé, non lancé par make
├── Dockerfile  docker-compose.yml  Makefile
└── requirements.txt  requirements.lock
```

Documentation complémentaire : [méthode](docs/methodology.md), [hypothèses scientifiques](docs/scientific_assumptions.md), [sécurité](docs/security.md), [impact environnemental](docs/environmental_impact.md), [charte graphique](docs/CHARTE_GRAPHIQUE.md).

## Configuration

Toutes les variables ont une valeur par défaut ; aucune n'est obligatoire.

| Variable | Défaut | Rôle |
| --- | --- | --- |
| `NACRE_DEMO` | `0` | `1` = mode démonstration (valeurs fictives, bandeau) |
| `NACRE_OUTPUTS` | `outputs` | Dossier des résultats du pipeline ; un `model.joblib` présent ici est prioritaire sur le modèle livré |
| `NACRE_MODELS` | `models` | Dossier du modèle livré (`model_micro.joblib`) |
| `NACRE_DINOV2_REVISION` | dernière version | Version précise des poids DINOv2 sur Hugging Face, pour figer le téléchargement |
| `HF_HOME`, `TORCH_HOME` | `/cache/…` | Cache des poids, dans le volume `model-cache` (réglé par `docker-compose.yml`) |
| `JUPYTER_TOKEN` | `nacre` | Jeton de JupyterLab (`make lab`) ; à changer dans un fichier `.env` local |

Exemple : `NACRE_DEMO=1 docker compose up -d app`.

## Mettre à jour le modèle

Pour l'équipe, une fois les données placées en local (jamais dans Git) :

```bash
python experiments/step2_classe_micro.py --sauver 200x200
```

Le script valide le modèle par individu, puis enregistre `modele_micro_200x200.joblib` dans son dossier de sortie (`--output`). Pour l'utiliser dans l'application :

- **essai local** : le copier dans `outputs/model.joblib`, puis `docker compose restart app` ;
- **livraison** : le copier dans `models/model_micro.joblib`, puis committer. C'est le seul fichier de modèle que Git et la CI acceptent.

L'application vérifie que le modèle utilise la même préparation d'images (`extraction_version`) et refuse sinon.

<details>
<summary>Intégration continue et règles de l'équipe</summary>

La CI GitHub Actions ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) se lance à chaque push et sur chaque pull request :

| Contrôle | Ce qu'il vérifie | En local |
| --- | --- | --- |
| Garde-fous | Rien dans `data/`, `outputs/`, `artifacts/`, `dataset_etudiants/` ; aucune image, tableur ou modèle hors des dossiers autorisés ; aucun `.env` ; aucun fichier de plus de 5 Mo | `git ls-files data outputs` |
| Style | `ruff` sur `app/`, `src/`, `tests/` | `make lint` |
| Docker | Image, tests, démarrage, chaque page, utilisateur non root, licences, scan de l'image | `make` |

Règles :

- **Données** : jamais dans Git, jamais dans une image Docker, jamais envoyées à un service en ligne, y compris un assistant IA ([`AGENTS.md`](AGENTS.md)).
- **Licences** : toute dépendance doit avoir une licence approuvée par l'OSI (règle du challenge), indiquée dans `requirements.txt`, version figée dans `requirements.lock`.
- **Git** : jamais de push direct sur `main` ; une branche et une pull request.

</details>

<details>
<summary>Prototype antérieur : backend/ + frontend/</summary>

Une première interface (API FastAPI + React) a été construite en parallèle ; elle n'est pas lancée par `make`. Prérequis : Python 3.11 à 3.13, Node.js 22. Documentation complète, en anglais (comparaison de réseaux figés, identification, Green AI) : [docs/PROTOTYPE.md](docs/PROTOTYPE.md).

```bash
./scripts/setup.sh                      # Windows : .\scripts\setup.ps1
.venv/bin/python -m uvicorn nacreai.main:app --app-dir backend/src --reload --port 8000
cd frontend && npm run dev              # dans un second terminal
```

Interface sur <http://localhost:5173>. Réglages dans `.env` (modèle : `.env.example`). Scripts associés : `experiments/import_challenge_dataset.py`, `run_audit.py`, `run_baselines.py`, et la [liste de vérification à l'arrivée des données](docs/DATASET_INTEGRATION_CHECKLIST.md).

</details>

## Limites et perspectives

**Limites actuelles, à connaître avant d'utiliser l'outil :**

- **Contrôle hors domaine statistique.** Il écarte les images très différentes (bruit, autre grossissement, autre matériau), mais une image proche des images d'entraînement sans être de la nacre pourrait passer. Par construction, environ 1 % des images d'entraînement seraient elles-mêmes écartées.
- **Peu de coquillages.** Le modèle repose sur 28 coquillages ; les scores ont une marge d'incertitude large, et un nouveau coquillage très différent peut être mal classé ou écarté.
- **Micro seulement, à un seul grossissement.** Le modèle est entraîné et validé sur les images 200×200. Les images 200×500 et 200×1500 sont analysées et comptent dans le verdict, mais l'application les signale (grossissement lu dans le nom du fichier) : leur résultat n'est pas validé. Les images macro ne sont pas utilisées pour décider.
- **Texture en pixels.** La période mesurée par Fourier n'est pas convertie en µm (taille du pixel au microscope inconnue) ; elle décrit l'image, le modèle ne l'utilise pas.
- **Énergie estimée**, pas mesurée par un capteur (voir plus haut).

**Perspectives :**

- ajouter la branche macro : courbe couleur CIELAB selon l'angle, correction d'exposition (luminosité ∝ t / N²), estimation de l'épaisseur des tablettes par un modèle optique de couches minces ;
- croiser micro et macro (fusion des probabilités et test de cohérence physique : le pas des terrasses mesuré en micro doit expliquer la diffraction vue en macro) ;
- descendre au niveau de l'ordre quand les effectifs le permettront ;
- mesurer l'énergie avec un vrai capteur (RAPL hors conteneur, ou wattmètre).

## Équipe

Équipe **The One**, trois personnes :

| Membre | Rôle | Côté projet |
| --- | --- | --- |
| TALEB Hadjira | Intelligence artificielle | Modèles et validation |
| GHEMARI Ahmed| Intelligence artificielle · représente l'équipe | Modèles et validation |
| SAMBOUNI Delphine | DevSecOps · rapporteuse | Infrastructure, application et rendu |

Merci à ETIS, à l'Institut national du patrimoine et à l'équipe du Data Challenge IA Pau 2026 pour le sujet et les données.

## Sources et licences

| Élément | Usage | Licence |
| --- | --- | --- |
| Sujet et données du Data Challenge (ETIS, INP, IA Pau) | Images et descripteur Excel | Non diffusables, jamais dans ce dépôt |
| DINOv2 ViT-S/14, poids `facebook/dinov2-small` (Oquab et al., 2023, *DINOv2: Learning Robust Visual Features without Supervision*) | Description des images micro | Apache-2.0 |
| Hugging Face `transformers` | Chargement de DINOv2 | Apache-2.0 |
| PyTorch | Calcul du réseau (version CPU) | BSD-3-Clause |
| scikit-learn, NumPy, SciPy, pandas, joblib | Classifieur, calcul, enregistrement du modèle | BSD-3-Clause |
| Pillow | Lecture des images | MIT-CMU (HPND) |
| CodeCarbon | Estimation de l'énergie | MIT |
| FastAPI, Uvicorn, Jinja2 | Application web | MIT, BSD-3-Clause, BSD-3-Clause |
| htmx 2.0.11 | Interactions sans framework JavaScript | 0BSD ([provenance et empreinte](app/static/vendor/README.md)) |
| Space Grotesk, Inter | Polices de l'interface (non téléchargées par l'app) | OFL-1.1 |

L'inventaire complet des licences installées s'obtient avec `make licences`. Toutes sont approuvées par l'OSI, règle du challenge.

## Licence

Le code de NacreAI est distribué sous [licence MIT](LICENSE). Cette licence ne donne aucun droit sur les données du challenge, ni sur les poids de modèles de tiers : se reporter à leurs conditions propres.
