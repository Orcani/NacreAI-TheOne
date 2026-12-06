# Audit NacreAI — Hackathon Data Challenge IA Pau 2026

- **Date de l'audit** : 2026-12-04 21:46 CET (rendu : dimanche 6 décembre 12h00, pré-jury 16h00, finale 18h00)
- **Branche active** : `devops/ci-docker-hardening`
- **Commit** : `ba0fdc5`
- **Modifications non commitées** :
  - Modifiés (7) : `.agents/workflows/audit.md`, `.dockerignore`, `.gitignore`, `Dockerfile`, `docker-compose.yml`, `requirements.lock`, `requirements.txt`
  - Non suivis (6) : `.editorconfig`, `.gitattributes`, `.github/`, `.pre-commit-config.yaml`, `Makefile`, `pyproject.toml`
  - Remise (*stash*) existante : `1260379` (`On devops/ci-docker-hardening: devops: CI + docker hardening (WIP, a revoir)`)

---

## Résumé en 10 lignes

1. **Confidentialité respectée** : aucune donnée du challenge (`data/`, `outputs/`, `artifacts/`, `.env`) n'est suivie par Git ni incluse dans l'image Docker, et l'app `app/` garde les images déposées en mémoire uniquement.
2. **Deux piles web concurrentes** : `main` contient une app FastAPI + React (`backend/` + `frontend/`), tandis que `ml/environment` et `docker-compose.yml` lancent une app FastAPI + Jinja2 + HTMX (`app/`) bien plus alignée avec le jury.
3. **Le cœur IA dans `src/` est vide** : `src/__init__.py` fait 0 octet ; `docker compose run --rm pipeline python -m src.extract` échoue et `POST /identifier` reste bloqué sur « Aucun modèle ».
4. **Du code IA réutilisable existe déjà** : `backend/src/nacreai/` implémente et teste (`21 passed`) l'import Excel `Dataset_nacre.xlsx`, l'audit d'images, des descripteurs (couleur, texture, fréquence) et une validation groupée par individu.
5. **Aucune des 7 questions du sujet n'a encore de réponse mesurée** : pas de comparaison micro/macro/fusion, pas d'étude des grossissements (`200/500/1500`) ni des angles/expositions, et aucune expérience exécutée sur les vraies données.
6. **Sobriété et CodeCarbon non branchés** : `codecarbon` est installé dans `requirements.lock`, mais jamais appelé dans le code ; `outputs/energy.json` n'est pas généré.
7. **CI actuellement bloquée au lint** : `ruff check app src tests` échoue sur un tri d'imports dans `tests/test_app.py:19-20`, empêchant le job `docker` de s'exécuter.
8. **Tests partiellement vérifiés** : `backend/tests` (`21 passed`) et `frontend` (`9 passed`) passent en local ; `tests/test_app.py` échoue dans `.venv` (sans `jinja2`) et reste **non vérifié** dans Docker (`docker` absent de ce terminal).
9. **Licences à valider dans Docker** : les paquets inspectés dans `.venv` et `htmx.min.js` (`0BSD`) sont OSI, mais les 170 paquets de `requirements.lock` attendent `make licences`, et `frontend/` tire `caniuse-lite` (`CC-BY-4.0`).
10. **Priorité d'ici dimanche 12h** : acter l'architecture unique (`app/` + `src/`), débloquer la CI, générer les fichiers `outputs/*.json` + `src/predict.py` sur les vraies données avec CodeCarbon, et brancher le verdict réel.

---

## 1. Règlement

| Point réglementaire | Statut | État vérifié dans le dépôt |
| --- | --- | --- |
| Données du challenge absentes de Git | OK | `git ls-files data outputs artifacts` ne liste que `data/.gitkeep` et `outputs/.gitkeep` ; `git ls-files .env` est vide. `.gitignore:5-15,38,45` exclut données, poids et `emissions.csv`. |
| Données absentes de l'image Docker et montage lecture seule | OK | `.dockerignore:2-7,16` exclut `data/`, `outputs/`, `artifacts/`, `.env`, `.env.*`. `docker-compose.yml:23,61` monte `./data:/app/data:ro` et `./outputs:/app/outputs:ro` (pour `app`). |
| Images déposées jamais écrites sur disque | 🔴 | **OK dans `app/main.py:136-146`** (lecture en RAM via `io.BytesIO`), mais **🔴 dans l'ancienne pile `backend/src/nacreai/api.py:233-251`** où `POST /api/images/upload` écrit dans `data/processed/`. |
| Licences OSI de chaque dépendance | 🔴 | **Partiel / non vérifié en Docker** : les 76 paquets du `.venv` et `app/static/vendor/htmx.min.js:5` (`0BSD`, SHA-256 vérifié) sont OSI. `requirements.lock` (170 paquets) est **non vérifié** (`docker` absent ici pour `make licences`). `frontend/package.json` direct est OSI (MIT/Apache-2.0/ISC), mais `frontend/package-lock.json` inclut `caniuse-lite@1.0.30001829` sous `CC-BY-4.0`. |
| Livrable testable depuis un clone propre en une commande | 🔴 | **Non fonctionnel en bout en bout** (`docker` **non vérifié** ici) : `src/__init__.py` est vide (`src.extract` échoue), `app/main.py:125-127` ne branche aucun modèle, `docker-compose.yml:50` laisse `NACRE_DEMO=1` par défaut, et `README.md:84-149` documente encore `backend/` + `frontend/`. |
| Sources et données externes citées dans le README | 🔴 | `README.md:20,154,373-375` cite le challenge et la licence MIT du projet, mais pas les sources/licences des modèles pré-entraînés (DINOv2, ResNet-50) ni des bibliothèques (listées uniquement dans `app/templates/methode.html:77` et `app/static/vendor/README.md`). |

---

## 2. Questions du sujet et méthode

> **Lexique rapide utilisé dans cette grille** :
> - **Descripteur (feature)** : valeur numérique calculée à partir d'une image (couleur, contraste, fréquence) pour qu'un algorithme puisse la comparer.
> - **GLCM / LBP / FFT** : trois méthodes mathématiques classiques qui mesurent respectivement la rugosité de la texture, les micro-motifs locaux, et les motifs périodiques dans l'image.
> - **CIELAB** : espace de couleur proche de la perception humaine qui sépare la luminosité des teintes, utile pour mesurer l'iridescence.
> - **Régression logistique / SVM / Forêt aléatoire** : algorithmes légers qui apprennent à séparer des classes (ex. bivalve vs gastéropode) à partir de descripteurs numériques.
> - **Modèle figé (ex. DINOv2, ResNet-50)** : réseau de neurones déjà entraîné sur des millions d'images dont on fige les réglages pour s'en servir uniquement comme extracteur de descripteurs.
> - **Validation groupée par individu (`StratifiedGroupKFold`)** : test où toutes les photos d'un même coquillage restent ensemble soit en apprentissage soit en test, pour éviter toute fuite d'information.

| Question du sujet | État | Où dans le dépôt | Minimum à faire pour le jury |
| --- | --- | --- | --- |
| 1. Peut-on identifier la nacre par imagerie non invasive ? | **Prévu seulement** (`app/`) / **Implémenté sur synthétique, non exécuté sur réel** (`backend/`) | `app/templates/resultat.html:27-55`, `backend/src/nacreai/baselines.py:326-462` | Importer `Dataset_nacre.xlsx`, entraîner au moins une baseline validée par individu sur la classe (Bivalve/Gastéropode), écrire `outputs/metrics.json` et `src/predict.py`. |
| 2. Microstructure vs réflectance : quelle technique est la plus pertinente, sont-elles complémentaires ? | **Prévu seulement** (`app/`) / **Partiel** (`backend/` filtre une modalité à la fois, sans fusion) | `app/templates/performances.html:16-45`, `backend/src/nacreai/data/modality_detector.py:5-47`, `backend/src/nacreai/baselines.py:120-134` | Évaluer sur les mêmes individus : (a) micro seul, (b) macro seul, (c) fusion des probabilités/descripteurs par individu ; écrire scores et matrices dans `outputs/metrics.json`. |
| 3. Micro : quels grossissements (`200×200`, `200×500`, `200×1500`) ou combinaison sont les plus utiles ? | **Prévu seulement** (`app/`) / **Colonne lue seulement** (`backend/` l'extrait sans l'utiliser) | `app/templates/performances.html:48-60`, `backend/src/nacreai/data/challenge_import.py:175` | Filtrer par `grossissement` (`micro_patch` évite l'écrasement à 1024 px), comparer chaque grossissement puis leur combinaison par individu dans `outputs/metrics.json`. |
| 4. Réflectance : comment sélectionner les images les plus pertinentes (angle, exposition) ? | **Prévu seulement** (`app/`) / **Colonnes lues seulement** (`backend/` les extrait sans les utiliser) | `app/templates/pourquoi.html:23`, `app/templates/methode.html:33`, `backend/src/nacreai/data/challenge_import.py:176-178` | Parser `vitesse_obturation_(s)` (`x/y`) et `ouverture` (`N`), écarter les images saturées (`audit.py:69-70`) ou normaliser par `t / N²`, et comparer les angles (0°–90°) en CIELAB. |
| 5. Jusqu'à quel niveau taxonomique distinguer les individus ? Catégories plus difficiles ? | **Prévu seulement** (`app/`) / **Partiel** (`baselines.py` accepte un CSV mono-cible au choix) | `app/templates/donnees.html:26-34`, `app/templates/performances.html:48-60`, `backend/src/nacreai/baselines.py:210-212,243-258` | Mesurer le taux d'« Inconnu » à chaque rang (`classe` -> `espece`), puis évaluer les rangs ayant assez d'individus (`classe`, `ordre`, et `famille` si ≥ 3 individus/classe) avec matrices/scores par classe. |
| 6. Repère-t-on des incohérences dans la classification ? | **Partiel** (`backend/` détecte conflits intra-individu et doublons ; `app/` prévoit une table `doubts`) | `backend/src/nacreai/data/challenge_import.py:199-217`, `backend/src/nacreai/baselines.py:151-171`, `app/templates/donnees.html:52-64` | Détecter conflits intra-individu, incompatibilités parent/enfant (ex. un même `genre` sous deux `ordre`), et désaccords micro/macro pour peupler `doubts` dans `outputs/dataset_summary.json`. |
| 7. Comment rester pertinent avec peu de données ? Approche non supervisée adaptée ? | **Prévu seulement** (`app/`, `requirements.txt`) / **Partiel** (descripteurs fixes + modèles légers dans `backend/`) | `requirements.txt:17-18`, `app/templates/methode.html:54-60`, `app/templates/donnees.html:36-49`, `backend/src/nacreai/imaging.py:82-149` | Combiner extracteurs sans réentraînement (descripteurs classiques et/ou DINOv2 figé) + régression logistique régularisée + projection non supervisée **UMAP** (carte 2D sans étiquettes) et plus proches voisins. |

### Vérification de la méthode

- **Validation par individu** : Implémentée et testée dans `backend/src/nacreai/baselines.py:260-303,375-386` (`GroupShuffleSplit` + `StratifiedGroupKFold` sur `lot + individu`), mais absente de `src/`.
- **Traitement d'« Inconnu »** : Implémenté et testé dans `backend/src/nacreai/data/challenge_import.py:144-145` (normalise `inconnu`/`unknown`/`?` en vide tout en conservant la valeur brute en JSON), mais non agrégé pour `donnees.html`.
- **Déséquilibre des classes** : Géré via `class_weight="balanced"` (pondération des classes rares) pour la régression logistique et la forêt aléatoire dans `backend/src/nacreai/baselines.py:191-196`, mais oublié pour les `SVC` (lignes 187-188).
- **Abstention sous un seuil** : Prévue seulement dans l'UI (`app/templates/resultat.html:36-44`, `app/demo.py:112`), non implémentée ni calibrée dans `backend/` ou `src/`.
- **Reproductibilité** : Implémentée dans `backend/src/nacreai/baselines.py:426-450` (`seed=42`, empreinte SHA-256 du manifeste, versions enregistrées) et dans `requirements.lock` + `Dockerfile:28-29`.
- **Coût de calcul** : Seule la durée en secondes (`elapsed_seconds`) est enregistrée dans `backend/src/nacreai/baselines.py:402,450` ; aucun appel à `codecarbon` n'existe dans le code.

---

## 3. Critères du jury

| Critère | Note actuelle | Ce qui manque pour monter d'un cran |
| --- | --- | --- |
| 1. Prototype fonctionnel | **Insuffisant** | Brancher `src/predict.py` dans `app/main.py:125-127`, générer `outputs/*.json` + `outputs/model.joblib`, corriger le lint CI et vérifier `make check` dans Docker. |
| 2. Analyse des données | **Correct** (`backend/`) / **Insuffisant** (`outputs/`) | Le code d'audit/import est déjà prêt dans `backend/src/nacreai/`, il manque l'exécution sur `data/raw/`, la vérification humaine et l'export de `outputs/dataset_summary.json` (taux d'« Inconnu », UMAP, conflits). |
| 3. Explicabilité | **Correct** (UI) / **Insuffisant** (calcul réel) | `app/templates/pourquoi.html` est très bien conçu, mais il attend des champs réels (courbe angle/couleur, descripteurs de texture, voisins les plus proches) qui ne sont pas encore calculés par `src/predict.py`. |
| 4. Pertinence des modèles | **Insuffisant** | Produire les vraies métriques validées par individu (micro vs macro vs fusion, grossissements, niveaux taxonomiques) et implémenter l'abstention sous un seuil calibré en validation. |
| 5. Présentation et UI/UX | **Excellent** (design `app/`) | `app/` est clair, accessible, sobre et fidèle au sujet ; sécuriser quelques gardes Jinja2 (`resultat.html`, `performances.html`) et acter la suppression/mise en retrait de `frontend/`. |
| 6. Originalité technique | **Correct** (idée) / **Insuffisant** (implémentation) | Le croisement physique micro + macro (`tmm`, cohérence diffraction/pas) est une excellente idée dans `methode.html`, mais seul le code de descripteurs classiques existe à ce stade. |
| 7. Faible coût de calcul | **Correct** | Architecture CPU sans GPU ni réentraînement déjà pensée (`Dockerfile:29`, `imaging.py`, `baselines.py`) ; reste à vérifier les temps réels sur les images du challenge. |
| 8. Impacts environnementaux en production | **Excellent** (discours) / **Correct** (architecture) | `app/templates/sobriete.html` et `methode.html:67-71` traitent bien l'effet rebond (affichage du coût par prédiction, réutilisation des résultats) et le cycle de vie (pas de GPU/cloud) ; manque la mise en cache réelle des caractéristiques extraites. |
| 9. Mesure réelle de l'énergie (CodeCarbon) | **Insuffisant** | Importer `codecarbon` (`country_iso_code="FRA"`) sur extraction, entraînement et une prédiction type, et écrire `outputs/energy.json`. |

---

## 4. Constats prioritaires (14 constats triés 🔴 puis 🟠)

### 1. 🔴 `src/` est vide et la commande documentée dans `docker-compose.yml` échoue
- **Fichier et ligne** : `src/__init__.py:1`, `docker-compose.yml:7,67`
- **Explication** : Le dossier `src/` censé contenir l'extraction, l'entraînement et la prédiction est vide, alors que `docker-compose.yml` donne `python -m src.extract` comme commande d'exemple. En parallèle, du code fonctionnel existe déjà dans `backend/src/nacreai/`.
- **Correction proposée** : Créer `src/extract.py`, `src/train.py`, `src/predict.py` en réutilisant les modules déjà testés de `backend/src/nacreai/` (`imaging.py`, `data/challenge_import.py`, `baselines.py`) et en les complétant pour écrire dans `outputs/`.
- **Durée** : **> 2 h** · **Responsable** : **équipe IA**

### 2. 🔴 Deux applications web concurrentes coexistent dans le dépôt
- **Fichier et ligne** : `app/main.py:1-189`, `backend/src/nacreai/api.py:1-347`, `frontend/src/App.tsx:1-42`, `docker-compose.yml:44-62`
- **Explication** : `main` contient une appli FastAPI + React (`backend/` + `frontend/`, dont 4 pages clés sont vides dans `frontend/src/App.tsx:33-36`), tandis que `ml/environment` et `docker-compose.yml` lancent `app/` (FastAPI + Jinja2 + HTMX), déjà complète côté interface jury.
- **Correction proposée (options à décider en équipe)** :
  - *Option A* : Retenir `app/` comme unique interface du rendu et réutiliser `backend/src/nacreai/` uniquement comme code métier (ou déplacer ses fonctions utiles dans `src/`).
  - *Option B* : Revenir à `backend/` + `frontend/` (déconseillé vu le délai : exige de coder 4 pages React, corriger l'upload disque et durcir `docker/backend.Dockerfile` qui tourne en `root`).
- **Durée** : **< 30 min** (décision) · **Responsable** : **décision d'équipe**

### 3. 🔴 L'application `app/` ne peut exécuter aucune vraie prédiction
- **Fichier et ligne** : `app/main.py:125-133,150-155`, `app/results.py:47-48`
- **Explication** : Quand `NACRE_DEMO=0`, déposer une image sur `/identifier` renvoie toujours `state="sans_modele"`, même si un modèle entraîné existe (`results.model_ready()` n'est vérifié que sur `/sante`). De plus, `/resultat` ne lit que `demo.EXAMPLES`.
- **Correction proposée** : Brancher `POST /identifier` sur `src.predict.predict(micro_bytes, macro_bytes)` lorsque `results.model_ready()` est vrai, et afficher le dictionnaire de résultat réel dans `resultat.html` et `pourquoi.html`.
- **Durée** : **< 2 h** · **Responsable** : **DevOps / app**

### 4. 🔴 L'ancienne API `backend/` écrit les images déposées sur disque
- **Fichier et ligne** : `backend/src/nacreai/api.py:233-251` (comparé à `app/main.py:136-146`)
- **Explication** : Le règlement interdit d'écrire sur disque les images déposées dans l'interface. `app/main.py` vérifie tout en mémoire (`io.BytesIO`), mais l'endpoint `POST /api/images/upload` de `backend/` écrit les fichiers dans `data/processed/`.
- **Correction proposée** : Si `backend/` reste présent dans le dépôt final, supprimer `upload_image` ou acter par écrit que `app/` est le seul point d'entrée du livrable.
- **Durée** : **< 30 min** · **Responsable** : **DevOps / app**

### 5. 🔴 CI bloquée par `ruff` dans `tests/test_app.py`, et tests `app/` non vérifiés dans Docker
- **Fichier et ligne** : `tests/test_app.py:19-20`, `.github/workflows/ci.yml:22-42`, `backend/pyproject.toml:10-25`
- **Explication** : `ruff check app src tests` échoue avec l'erreur `I001` (imports `app.results` et `app.main` non triés), ce qui bloque le job `lint` et empêche le job `docker` de se lancer. Localement, `.venv` ne contient pas `jinja2` (les 23 tests de `tests/test_app.py` échouent) et `docker` est absent de ce terminal (**non vérifié**).
- **Correction proposée** : Lancer `ruff check --fix app src tests` (ou trier les lignes 19-20), puis exécuter `make check` dans Docker sur une machine équipée de Docker.
- **Durée** : **< 30 min** · **Responsable** : **DevOps / app**

### 6. 🔴 Licences de `requirements.lock` non vérifiées dans Docker et paquet JS `CC-BY-4.0` dans `frontend/`
- **Fichier et ligne** : `requirements.lock:1-170`, `Makefile:94-95`, `frontend/package-lock.json` (`caniuse-lite@1.0.30001829`)
- **Explication** : Toutes les dépendances inspectées dans `.venv` (76 paquets) et `app/static/vendor/htmx.min.js` (`0BSD`) ont des licences approuvées par l'OSI. En revanche, les 170 paquets de `requirements.lock` n'ont pas pu être contrôlés (`make licences` nécessite Docker), et `frontend/package-lock.json` embarque `caniuse-lite` sous `CC-BY-4.0` (licence de base de données, hors liste logicielle OSI).
- **Correction proposée** : Exécuter `make licences` dans Docker et contrôler chaque ligne ; si `frontend/` n'est pas utilisé pour le rendu, le retirer de la branche de rendu ou documenter l'exception de build.
- **Durée** : **< 30 min** · **Responsable** : **DevOps / app**

### 7. 🔴 Mode démo activé par défaut dans `docker-compose.yml` et `README.md` désynchronisé
- **Fichier et ligne** : `docker-compose.yml:50`, `README.md:84-149,330-375`
- **Explication** : `NACRE_DEMO: ${NACRE_DEMO:-1}` démarre l'application avec des valeurs fictives par défaut. De plus, le `README.md` explique encore comment lancer `backend/` + `frontend/` et ne cite pas les sources des modèles/bibliothèques externes.
- **Correction proposée** : Mettre à jour le `README.md` (une commande `make up` / `docker compose up app`, citation des sources et licences externes) et basculer `NACRE_DEMO` à `0` par défaut une fois `outputs/` alimenté.
- **Durée** : **< 30 min** · **Responsable** : **DevOps / app**

### 8. 🟠 Mesure réelle d'énergie CodeCarbon absente du pipeline
- **Fichier et ligne** : `requirements.txt:21`, `requirements.lock:19`, `app/templates/sobriete.html:11-50`, `backend/src/nacreai/baselines.py:447-451`
- **Explication** : La bibliothèque `codecarbon` (qui mesure la consommation électrique en Wh et les émissions en gCO₂e du processeur pendant un calcul) est installée dans l'image Docker mais n'est importée nulle part.
- **Correction proposée** : Mesurer 3 phases avec `EmissionsTracker(country_iso_code="FRA", save_to_file=False)` : extraction globale, entraînement (validation incluse) et une prédiction unitaire, puis écrire `outputs/energy.json`.
- **Durée** : **< 2 h** · **Responsable** : **équipe IA**

### 9. 🟠 Import réel de `Dataset_nacre.xlsx` non exécuté et `outputs/dataset_summary.json` manquant
- **Fichier et ligne** : `backend/src/nacreai/data/challenge_import.py:220-409`, `app/results.py:35-36`, `app/templates/donnees.html:14-64`
- **Explication** : L'importateur Excel + audit fonctionne sur fixtures synthétiques (`21 passed` dans `backend/tests`), mais n'a pas encore tourné sur `data/raw/` (`PROJECT_STATUS.md:5`) et ne génère pas `outputs/dataset_summary.json` (taux d'« Inconnu » par niveau taxonomique, projection UMAP, table `doubts` des étiquettes incohérentes).
- **Correction proposée** : Lancer l'import et l'audit sur `data/raw/`, résoudre manuellement les éventuels conflits, et exporter `outputs/dataset_summary.json`.
- **Durée** : **< 2 h** · **Responsable** : **équipe IA**

### 10. 🟠 Pas d'évaluation micro vs macro vs fusion multi-modale par individu
- **Fichier et ligne** : `backend/src/nacreai/baselines.py:120-134,326-462`, `app/templates/performances.html:15-45`
- **Explication** : Une **fusion multi-modale** consiste à combiner les indices des images microscope et des images macro d'un même coquillage pour décider ensemble. Aujourd'hui, `baselines.py` filtre une modalité ou mélange tout sans agréger micro et macro au niveau de l'individu.
- **Correction proposée** : Sur un découpage commun par individu (`StratifiedGroupKFold`), évaluer séparément micro, macro, puis la fusion pondérée de leurs probabilités prédites, et écrire `outputs/metrics.json`.
- **Durée** : **> 2 h** · **Responsable** : **équipe IA**

### 11. 🟠 Grossissements micro (`200/500/1500`) et angles/expositions macro ignorés par le modèle
- **Fichier et ligne** : `backend/src/nacreai/imaging.py:70-80`, `backend/src/nacreai/baselines.py:48-92`, `backend/src/nacreai/data/challenge_import.py:175-178`
- **Explication** : Le pipeline actuel redimensionne les images à 1024 px et ignore la colonne `grossissement`, l'`angle_illumination` (0° à 90°), l'`ouverture` et `vitesse_obturation_(s)` (`x/y`). Impossible donc de répondre aux questions 3 et 4 du sujet.
- **Correction proposée** :
  - *Micro* : comparer les performances par `grossissement` (`200×200`, `200×500`, `200×1500`) puis combinés (en utilisant `micro_patch` ou un modèle figé pour garder le détail fin).
  - *Macro* : convertir `x/y` en secondes, sélectionner l'exposition non saturée par angle (ou normaliser la luminosité par `t / N²`) et extraire la courbe couleur CIELAB sur les 10 angles.
- **Durée** : **> 2 h** · **Responsable** : **équipe IA**

### 12. 🟠 Pas de calibration des probabilités ni de seuil d'abstention (« Indéterminé »)
- **Fichier et ligne** : `backend/src/nacreai/baselines.py:187-192`, `app/templates/resultat.html:36-44`, `app/demo.py:112`
- **Explication** : La **calibration et l'abstention** consistent à vérifier que la confiance affichée (ex. 85 %) est réaliste, puis à répondre « Indéterminé » sous un seuil choisi en validation pour éviter les erreurs confiantes. En plus, les modèles `SVC` de `baselines.py:187-188` n'ont ni `probability=True` ni `class_weight="balanced"`.
- **Correction proposée** : Utiliser un classifieur probabiliste équilibré (`LogisticRegression(class_weight="balanced")` ou calibration en validation), choisir le seuil sur les plis de validation (jamais sur le test final) et renseigner `threshold` + abstention dans `outputs/metrics.json`.
- **Durée** : **< 2 h** · **Responsable** : **équipe IA** + **décision d'équipe** (seuil cible)

### 13. 🟠 Gabarits Jinja2 fragiles si la vraie prédiction ou matrice est partielle
- **Fichier et ligne** : `app/templates/resultat.html:6,63-68,86-101`, `app/templates/pourquoi.html:21-54`, `app/templates/performances.html:29,37`
- **Explication** : Si l'utilisateur ne dépose que des images micro (sans macro), `resultat.html:64` plante car il accède toujours à `r.micro` et `r.macro`. De même, `pourquoi.html` suppose que l'épaisseur optique (`thickness_nm`) et la courbe d'angles existent toujours, et `performances.html:37` divise par `mx` (risque de division par zéro si matrice vide).
- **Correction proposée** : Ajouter des conditions `{% if ... %}` dans les trois gabarits pour masquer proprement les blocs absents et verrouiller le contrat JSON avec l'équipe IA.
- **Durée** : **< 30 min** · **Responsable** : **DevOps / app**

### 14. 🟠 Modèle optique `tmm` et extracteur profond `DINOv2` prévus dans la doc mais absents du code
- **Fichier et ligne** : `requirements.txt:13,17`, `app/templates/methode.html:33,54-60`, `app/templates/pourquoi.html:38-55`
- **Explication** : `DINOv2` (réseau figé d'extraction de motifs visuels) et `tmm` (modèle physique estimant l'épaisseur des tablettes de nacre à partir de la couleur réfléchie) sont cités dans `methode.html` et installés dans Docker, mais non codés. Tout développer avant dimanche midi comporte un fort risque de retard.
- **Correction proposée (options à décider en équipe)** :
  - *Option A (recommandée sous contrainte de temps)* : Livrer d'abord la chaîne complète avec les descripteurs déjà écrits (`imaging.py` + courbe CIELAB), puis n'ajouter `DINOv2` figé (et éventuellement `tmm`) samedi soir que si la baseline tourne déjà de bout en bout. Sinon, retirer `tmm`/`DINOv2` des écrans `methode.html` et `pourquoi.html`.
  - *Option B* : Viser `DINOv2` figé dès samedi matin pour la branche micro (coût modéré car un seul passage mis en cache), en gardant `tmm` en V2.
- **Durée** : **> 2 h** · **Responsable** : **décision d'équipe** puis **équipe IA**

---

## 5. Plan d'action jusqu'à dimanche 12h (1 personne DevOps/app vs 2 personnes IA)

| Créneau | À décider ensemble (tous les 3) | Équipe IA (2 personnes) | DevOps / app / rendu (1 personne) |
| --- | --- | --- | --- |
| **Vendredi soir / Samedi 9h** (déblocage parallèle) | 1. Valider `app/` + `src/` comme pile unique du rendu.<br>2. Valider le contrat minimal `outputs/*.json` + `src/predict.py` (champs optionnels si `tmm` absent).<br>3. Choisir Option A ou B pour `DINOv2`/`tmm`. | **IA 1 (Données + Macro)** : exécuter `challenge_import` + `audit` sur `data/raw/`, résoudre les ambiguïtés, produire `outputs/dataset_summary.json` (avec taux d'« Inconnu » et conflits).<br>**IA 2 (Micro + Socle `src/`)** : porter `imaging.py` + `baselines.py` dans `src/`, brancher `CodeCarbon` (`FRA`), produire un premier `outputs/model.joblib` + `src/predict.py`. | 1. Corriger le tri d'imports dans `tests/test_app.py:19-20` et vérifier `make check` + `make licences` dans Docker.<br>2. Sécuriser les gabarits `resultat.html`, `pourquoi.html`, `performances.html` (gardes `if`).<br>3. Brancher `POST /identifier` sur `src.predict` avec un bouchon de test. |
| **Samedi après-midi** (réponses aux 7 questions) | Fixer le **seuil d'abstention** à partir de la courbe exactitude/taux d'abstention observée en validation croisée groupée. | **IA 1** : pipeline macro (parsing `x/y`, sélection exposition / normalisation `t/N²`, courbe CIELAB 10 angles).<br>**IA 2** : comparatifs micro (`200/500/1500`), micro vs macro vs fusion par individu, niveaux taxonomiques (`classe`, `ordre`, `famille`) + UMAP -> `outputs/metrics.json` et `outputs/energy.json`. | 1. Brancher les vrais fichiers `outputs/*.json` et `src/predict.py` dans `app/` (`NACRE_DEMO=0`).<br>2. Mettre à jour `README.md` (commande unique, sources/licences externes).<br>3. Archiver/retirer `frontend/` si acté (élimine `caniuse-lite` `CC-BY-4.0`). |
| **Samedi soir** (bonus maîtrisé) | Vérifier si les résultats tiennent la route sans sur-promesse. | Si socle déjà vert : tester `DINOv2` figé sur micro et/ou ajuster les seuils. Sinon, nettoyer les mentions `tmm`/`DINOv2` non utilisées dans les textes. | Préparer la trame des slides / notes du pré-jury de 5 minutes et tester le parcours complet sur un navigateur. |
| **Dimanche 9h – 12h** (gel à 10h30) | Répétition chronométrée de la démo de 5 min. | Figer `outputs/` reproductibles (graines fixées, aucun fichier dans Git) et vérifier les chiffres cités à l'oral. | Vérifier `git ls-files data outputs artifacts`, `NACRE_DEMO=0`, `make re` depuis un clone propre, puis préparer la branche de rendu. |

### Ce qu'il vaut mieux abandonner d'ici dimanche 12h
- Maintenir deux interfaces web (`frontend/` React et `app/` HTMX) en parallèle.
- Réentraîner (fine-tuner) des réseaux de neurones lourds ou configurer un GPU/CUDA.
- Viser l'identification à l'espèce (`espece`) si trop de valeurs sont « Inconnu » ou ont moins de 3 individus.
- Implémenter le modèle optique physique `tmm` avant d'avoir une chaîne complète mesurée avec CodeCarbon.

---

## 6. Démo de 5 minutes pour le pré-jury de 16h

1. **0:00 – 0:45 · Problème et données (`/`, `/donnees`)** : présenter l'objectif (bivalve vs gastéropode sans abîmer les pièces), la confidentialité stricte (100 % local, rien sur disque) et les vrais comptages issus de `outputs/dataset_summary.json` (taux d'« Inconnu » par rang, carte UMAP, étiquettes incohérentes repérées).
2. **0:45 – 2:15 · Démonstration en direct (`/identifier` -> `/resultat` -> `/pourquoi`)** : déposer des images micro et macro d'un coquillage gardé hors entraînement, montrer le verdict, la jauge de confiance avec seuil d'abstention (et si possible un exemple « Indéterminé »), l'avis séparé micro vs macro et l'explicabilité.
3. **2:15 – 3:45 · Réponses aux questions du sujet (`/performances`)** : montrer l'exactitude validée **par individu** (aucune fuite entre entraînement et test), le comparatif micro vs macro vs fusion, l'impact des grossissements (`200/500/1500`), la sélection angle/exposition et jusqu'à quel rang taxonomique les effectifs permettent de descendre.
4. **3:45 – 4:30 · Sobriété et CodeCarbon (`/sobriete`, `/methode`)** : présenter les mesures réelles en Wh et gCO₂e (CPU uniquement, mix électrique français, caractéristiques calculées une seule fois).
5. **4:30 – 5:00 · Limites et honnêteté scientifique** : rappeler le petit nombre d'individus, l'abstention sur les cas douteux et les cas limites (surfaces polies/vernies).

---

## 7. Les 5 actions les plus importantes (dans l'ordre)

1. **Trancher la pile unique (`app/` + `src/`) et figer le contrat `outputs/*.json` + `src/predict.py`** pour que l'équipe IA et la personne DevOps/app avancent sans se bloquer.
2. **Corriger le lint `tests/test_app.py:19-20` et valider `make check` + `make licences` dans Docker** afin de vérifier le règlement OSI et les 23 tests de `app/`.
3. **Exécuter l'import/audit réel sur `data/raw/` et générer `outputs/dataset_summary.json`** (comptages réels, part d'« Inconnu », UMAP, incohérences taxonomiques).
4. **Implémenter dans `src/` la pipeline IA complète et mesurée par CodeCarbon** (validation par individu, micro vs macro vs fusion, grossissements, angles/expositions, seuil d'abstention -> `outputs/metrics.json`, `outputs/energy.json`, `outputs/model.joblib`, `src/predict.py`).
5. **Brancher `src/predict.py` dans `app/main.py:125-127`, passer `NACRE_DEMO=0` par défaut et mettre à jour `README.md`** puis valider le lancement depuis un clone propre.

---

## Annexe : constats ⚪ (à ignorer d'ici dimanche sauf 5 min libres)

- `app/templates/accueil.html:18-19` : affiche `"1 394"` et `"982 micro · 413 macro, chiffres annoncés"` même quand `summary` est `None` (et `982 + 413 = 1395`). À remplacer par `"—"` hors mode démo si le vrai jeu de données a un autre total.
- `app/templates/donnees.html:14-22` : 4 cartes KPI dans une grille `.grid3` (la 4e passe seule à la ligne).
- `.dockerignore:16-30` vs `.gitignore:38` : `emissions.csv` est ignoré par Git mais pas listé dans `.dockerignore`.
- `pyproject.toml:6` : `ruff` exclut `backend/`, `experiments/`, `scripts/` ; inutile de reformater `backend/` d'ici dimanche.
- `docs/DATASET_INTEGRATION_CHECKLIST.md`, `docs/methodology.md`, `docs/experiments.md`, `docs/environmental_impact.md`, `docs/presentation.md`, `docs/security.md` : écrits en anglais pour l'ancienne pile `backend/` + `frontend/`, non bloquants pour le rendu.
- `docker/backend.Dockerfile:1-12` : image `backend/` tourne en `root` (sans instruction `USER`), sans impact si la pile `app/` du `Dockerfile` racine est retenue.
- En-têtes HTTP de sécurité, taux de couverture de code strict et nettoyage du stash `1260379` : à traiter après le hackathon.
