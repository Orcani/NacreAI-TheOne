---
description: Audit du dépôt NacreAI (licences, confidentialité, Docker, tests, interface, sobriété) écrit dans docs/AUDIT.md
---

# Audit NacreAI

Objectif : produire un rapport d'audit **en français** dans `docs/AUDIT.md`, sans rien modifier d'autre.

Règles pendant l'audit :
- Respecter `AGENTS.md`. En particulier, **ne jamais ouvrir `data/`, `outputs/` ni `.env`** : on vérifie seulement qu'ils sont exclus.
- Lecture seule : aucune modification du code, aucun commit, aucun push.
- Chaque constat cite le fichier et la ligne concernés.
- Ne rien affirmer sans l'avoir vérifié ; écrire « non vérifié » sinon.

## Étapes

1. **Licences.** Lire `requirements.txt` et `requirements.lock`. Pour chaque paquet, donner la licence et dire si elle est approuvée par l'OSI. Signaler toute licence absente, non OSI ou copyleft (LGPL, GPL). Faire de même pour `app/static/vendor/` (voir son README).
2. **Confidentialité des données.** Vérifier que `.gitignore` exclut `data/`, `outputs/`, `.env` ; que `.dockerignore` les exclut aussi ; que le `Dockerfile` ne copie pas de données ; que `docker-compose.yml` monte `data/` en lecture seule. Vérifier dans `app/main.py` que les images déposées ne sont jamais écrites sur disque. Lancer `git ls-files data outputs` : seuls les `.gitkeep` sont permis.
3. **Sécurité Docker et web.** Utilisateur du conteneur (root ou non), ports publiés et adresse d'écoute, token Jupyter, limites de taille et de nombre au dépôt d'images, en-têtes de sécurité HTTP, dépendances avec vulnérabilités connues (si `pip-audit` est disponible).
4. **Tests.** Lancer `docker compose run --rm pipeline python -m pytest -q` et reporter le résultat exact. Lister ce qui n'est pas testé.
5. **Interface.** Comparer `app/static/css/nacre.css` et les gabarits `app/templates/` avec la section « Charte graphique » du README : jetons de couleur, effet nacré uniquement au survol, bouton « Effets nacrés », états vides, pas de valeur inventée hors mode démo, accessibilité (contraste, focus, `aria`, cibles de 44 px).
6. **Sobriété.** Repérer les calculs coûteux inutiles, les animations au repos, les téléchargements répétés de poids de modèles, la présence de mesures CodeCarbon.

## Format de `docs/AUDIT.md`

- En-tête : date, branche (`git branch --show-current`), commit (`git rev-parse --short HEAD`).
- Un tableau de synthèse : une ligne par domaine (étapes 1 à 6), note **insuffisant / correct / excellent** (l'échelle du jury), une phrase de justification.
- Puis une section par domaine : constats, avec fichier et ligne, gravité (bloquant / important / mineur) et correction proposée.
- Terminer par la liste des 5 actions les plus importantes, dans l'ordre.
