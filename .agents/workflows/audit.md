---
description: Audit NacreAI pour le hackathon (règlement, questions du sujet, critères du jury, technique, organisation) écrit dans docs/AUDIT.md
---

# Audit NacreAI (version hackathon)

Objectif : produire un rapport **en français** dans `docs/AUDIT.md`, sans rien modifier d'autre.
C'est un **hackathon** : le projet n'a pas besoin d'être parfait. L'audit sert à **trier** ce qui compte d'ici le rendu.

Calendrier : rendu **dimanche 6 décembre 12h**, pré-jury 16h, finale 18h.

## Règles pendant l'audit

- Respecter `AGENTS.md`. **Ne jamais ouvrir, lister ni analyser `data/`, `outputs/`, `artifacts/` (hors fichiers suivis par Git) ni `.env`.** On vérifie seulement qu'ils sont exclus de Git et de l'image Docker.
- Lecture seule : aucune modification du code, aucun commit, aucun push, aucun changement de branche. Seul `docs/AUDIT.md` est créé.
- Chaque constat cite le fichier et la ligne.
- Ne rien affirmer sans l'avoir vérifié ; écrire « non vérifié » sinon. Distinguer **implémenté et testé**, **implémenté non testé**, **prévu seulement** (doc, README, commentaires).
- Ne pas trancher les décisions d'équipe : proposer 2 ou 3 options courtes.
- Écrire pour une lectrice DevOps débutante en IA : chaque terme d'IA est expliqué en une phrase.
- Annoncer toute commande longue (build ou tests Docker) avant de la lancer.

## Tri des constats

Chaque constat reçoit :
- une étiquette : 🔴 **bloque le rendu** (règlement non respecté, projet qui ne se lance pas), 🟠 **rapporte des points au jury**, ⚪ **à ignorer d'ici dimanche** ;
- une durée estimée : **< 30 min**, **< 2 h**, **> 2 h** ;
- un responsable : **équipe IA**, **DevOps / app**, ou **décision d'équipe**.

**15 constats prioritaires au maximum** dans le corps du rapport. Le reste va dans une courte liste ⚪ en annexe. Les points de perfectionniste (en-têtes HTTP, typage, taux de couverture, style) sont ⚪ sauf s'ils se corrigent en 5 minutes.

## Contexte à lire d'abord

`README.md`, `PROJECT_STATUS.md`, `AGENTS.md`, `docs/`, puis `git log --all --oneline --graph -30`, `git branch -a`, `git shortlog -sn --all`, `git status --short`.
Comparer les branches : `git diff --stat main...ml/environment` et `git diff --stat main...HEAD`.

**L'équipe : 3 personnes.** Deux coéquipiers font l'IA (extraction, entraînement, validation, mesure d'énergie). Une seule personne porte DevOps, l'application web, la CI et le rendu. Contrat prévu entre les deux : l'app lit `outputs/dataset_summary.json`, `outputs/metrics.json`, `outputs/energy.json` et appelle une fonction de prédiction (`src/predict.py`) ; format décrit dans `app/demo.py` et `app/results.py`. C'est une proposition, adaptable.

**Le sujet (ETIS / INP).** Identifier l'origine biologique de la nacre par imagerie non invasive.
- Images **micro** : microstructure, plusieurs **zones** par **pièce**, chaque zone à 3 grossissements **200×200, 200×500, 200×1500**.
- Images **macro** (« réflectance ») : iridescence sous **10 angles d'éclairage** (0 à 90°), plusieurs temps d'exposition par angle.
- Vocabulaire : **individu** = un coquillage (numéro 1 à 6) ; **lot** = groupe d'individus (3 à 20) ; **pièce** = fragment d'un individu (lettres a à f) ; **zone** = endroit précis d'une pièce.
- Descripteur `Dataset_nacre.xlsx`, une ligne par image : taxonomie `classe`, `ordre`, `famille`, `genre`, `espece` (« Inconnu » fréquent) ; `lot`, `individu`, `piece` ; `dossier`, `sous_dossier`, `nom_image` (chemin = `Images/dossier/sous_dossier/nom_image`) ; `grossissement` (micro), `vitesse_obturation_(s)` en fraction « x/y », `angle_illumination`, `ouverture` (macro).
- Peu d'images, taxonomie parfois imprécise : la robustesse des modèles est explicitement attendue.

## Grilles à remplir

### 1. Règlement (tout écart est 🔴)

- Licence de **chaque** dépendance : Python (`requirements.txt`, `requirements.lock`, `pyproject.toml` du dépôt et de `backend/`), JavaScript (`frontend/package.json`), fichiers de `app/static/vendor/`. Approuvée par l'OSI ou non.
- Données du challenge absentes de Git (`git ls-files data outputs artifacts` : seuls les `.gitkeep` sont permis) et de l'image Docker (`.dockerignore`, `Dockerfile`). Données montées en lecture seule. Images déposées dans l'app jamais écrites sur disque.
- Le livrable permet de **tester la solution** : depuis un clone propre, une commande documentée lance le projet. La tester si c'est raisonnable (`make` ou `docker compose up`), sinon dire « non vérifié ».
- Sources et données externes citées dans le README.

### 2. Questions du sujet (la grille la plus importante)

Pour chaque question : **répond** / **prévu** / **rien**, où dans le dépôt, et ce qu'il faudrait au minimum pour pouvoir y répondre devant le jury.

1. Question centrale : peut-on identifier la nacre à partir d'imagerie non invasive ?
2. Quelle technique est la plus pertinente, microstructure ou réflectance ? Les deux apportent-elles des informations complémentaires ?
3. Micro : quels grossissements, ou quelle combinaison, sont les plus utiles ?
4. Réflectance : comment sélectionner les images les plus pertinentes (angle, exposition) ?
5. Jusqu'à quel niveau taxonomique peut-on distinguer les individus ? Certaines catégories sont-elles plus difficiles ?
6. Repère-t-on des incohérences dans la classification ?
7. Comment rester pertinent avec peu de données ? Une approche non supervisée serait-elle adaptée ?

Vérifier aussi la **méthode**, en une phrase par point : validation **par individu** (aucun individu à la fois en entraînement et en test), traitement d'« Inconnu », déséquilibre des classes, abstention sous un seuil, reproductibilité (graines, versions), coût de calcul des modèles.

### 3. Critères du jury

Les 9 critères, chacun noté **insuffisant / correct / excellent**, avec ce qui manque pour monter d'un cran : prototype fonctionnel, analyse des données, explicabilité, pertinence des modèles, présentation et UI/UX, originalité technique, faible coût de calcul, impacts environnementaux en production, mesure réelle de l'énergie (CodeCarbon branché sur l'extraction, l'entraînement et une prédiction, pays France).

### 4. Technique (allégée)

- **Cohérence** : le dépôt contient-il des applications ou piles qui se recouvrent (`app/` FastAPI + Jinja2 + HTMX, `frontend/` React, `backend/`, `src/`) ? Laquelle est lancée par `docker-compose.yml` et le `Makefile` ? Proposer des options pour converger, avec leur coût.
- **Contrat IA ↔ app** : le code IA existant produit-il, ou peut-il produire facilement, les fichiers et la fonction attendus par `app/results.py` ? Lister les écarts (nom de champ, format, fichier manquant). Utilise-t-il le vocabulaire et les colonnes officielles ci-dessus ?
- **Tests** : lancer `docker compose run --rm pipeline python -m pytest -q` et les tests de `backend/` s'ils ont leur propre commande. Reporter le résultat exact.
- **UX** : parcours d'un juré de bout en bout (arrivée, dépôt d'une image, verdict, confiance, abstention, pages Données / Performances / Sobriété). Aucune valeur inventée hors mode démo, états vides clairs, messages d'erreur compréhensibles, contraste et navigation au clavier corrects.
- **DevOps** : conteneur non root, versions figées, CI qui passe, une seule commande pour tout lancer.

### 5. Organisation et charge

À partir de `git shortlog`, des branches et des fichiers : qui a fait quoi, où les deux côtés dépendent l'un de l'autre, ce qui bloque la personne seule en attendant l'IA et l'inverse. La charge est-elle tenable d'ici dimanche 12h pour **une personne contre deux** ? Que peut faire chaque côté en parallèle sans se bloquer, et que vaut-il mieux abandonner ?

## Format de `docs/AUDIT.md`

1. En-tête : date, branche, commit (`git rev-parse --short HEAD`), modifications non commitées.
2. **Résumé en 10 lignes** pour une personne pressée.
3. Tableau « Règlement » : chaque point, OK ou 🔴.
4. Tableau « Questions du sujet » : les 7 questions, répond / prévu / rien, minimum à faire.
5. Tableau « Critères du jury » : les 9 critères, note actuelle, ce qui manque pour monter d'un cran.
6. Les **15 constats prioritaires au maximum**, triés 🔴 puis 🟠, chacun avec : fichier et ligne, explication simple, correction proposée, durée, responsable.
7. Plan d'action jusqu'à dimanche 12h en trois colonnes : **équipe IA (2)**, **DevOps / app (1)**, **à décider ensemble**, ordonné par impact sur la note.
8. **Ce qu'il faut montrer au pré-jury de 16h** (démo de 5 minutes) : le parcours, les chiffres, la réponse aux questions du sujet.
9. Les **5 actions les plus importantes**, dans l'ordre.
10. Annexe : liste courte des constats ⚪.
