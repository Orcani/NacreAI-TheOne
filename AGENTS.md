# Règles pour les agents IA (Antigravity, Claude Code, Codex…)

Ces règles s'appliquent à tout agent qui travaille dans ce dépôt.

## Confidentialité des données (non négociable)

- **Ne jamais ouvrir, lire, lister ni analyser le contenu de `data/` ni de `outputs/`.**
  Les données du challenge ETIS / INP ne sont pas diffusables. Ce que lit un agent
  part vers les serveurs de son fournisseur : c'est une diffusion.
- Ne jamais ajouter de données du challenge à Git ni à une image Docker.
- Ne jamais lire ni afficher `.env` ou tout fichier de secrets.

## Git

- Ne jamais modifier, commiter ni pousser sur `main`.
- Travailler sur une branche ; pas de `push --force` sans accord explicite.

## Dépendances

- Toute dépendance doit avoir une licence approuvée par l'OSI (règle du challenge).
  Vérifier la licence avant d'ajouter une dépendance et l'indiquer dans `requirements.txt`.

## Façon de travailler

- Répondre en français.
- Expliquer la raison d'un changement avant de l'appliquer.
- Ne pas trancher les décisions d'équipe (répartition, format d'échange, seuil
  d'abstention, outils) : proposer des options.
- Lancer les tests avant de proposer un commit :
  `docker compose run --rm pipeline python -m pytest -q`

## Repères

- Application web : `app/` (FastAPI + Jinja2 + HTMX), charte graphique dans le README.
- Code d'analyse : `src/`. Tests : `tests/`. Résultats lus par l'app : `outputs/` (voir `app/results.py`).
- Audit à la demande : workflow `/audit` (`.agents/workflows/audit.md`).
