# NacreAI : commandes de développement (Linux, macOS, WSL).
# Les mêmes cibles servent à l'équipe et à la CI : un test qui passe ici passe en CI.
# Tout tourne dans Docker : rien à installer d'autre que Docker et make.
#
#   make / make all  construire l'image, vérifier le style, tester, démarrer l'app et la vérifier
#   make clean       arrêter les conteneurs, supprimer les caches locaux
#   make fclean      clean + supprimer l'image et le cache des poids de modèles
#   make re          fclean puis all : reconstruction complète, preuve de reproductibilité
#   make help        toutes les cibles

SHELL   := /bin/bash
.DEFAULT_GOAL := all

COMPOSE ?= docker compose
RUN     := $(COMPOSE) run --rm -T pipeline
APP_URL ?= http://127.0.0.1:8000
export APP_UID := $(shell id -u)
export APP_GID := $(shell id -g)

PAGES := / /identifier /pourquoi /donnees /performances /sobriete /methode /equipe \
         /supervision.json /static/css/nacre.css /static/vendor/htmx.min.js

.PHONY: all clean fclean re help build up down logs ps lab lint format test smoke nonroot \
        check licences audit scan hooks energie energie-essai

# --- Cycle complet ---------------------------------------------------------------

all: build lint test up smoke nonroot ## Tout construire, tester et démarrer l'app
	@echo "OK : app prête sur $(APP_URL)"

clean: ## Arrêter les conteneurs et supprimer les caches locaux
	$(COMPOSE) --profile batch down --remove-orphans
	rm -rf .pytest_cache .ruff_cache .coverage coverage.xml requirements.lock.tmp

fclean: clean ## clean + supprimer l'image et le cache des poids de modèles
	$(COMPOSE) --profile batch down --rmi local --volumes --remove-orphans
	-docker image rm nacreai:dev 2>/dev/null

re: ## Reconstruction complète : fclean puis all
	$(MAKE) fclean
	$(MAKE) all

help: ## Afficher cette aide
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

# --- Docker ----------------------------------------------------------------------

build: ## Construire l'image (versions de requirements.lock)
	$(COMPOSE) build

up: ## Démarrer l'app en arrière-plan et attendre qu'elle soit saine
	$(COMPOSE) up -d --wait app

down: ## Arrêter tous les conteneurs
	$(COMPOSE) --profile batch down

logs: ## Suivre les journaux de l'app
	$(COMPOSE) logs -f app

ps: ## État des conteneurs et de leur santé
	$(COMPOSE) ps

lab: ## Démarrer JupyterLab (http://127.0.0.1:8888)
	$(COMPOSE) up -d lab

# --- Qualité ---------------------------------------------------------------------

lint: ## Contrôle du style (ruff)
	$(RUN) ruff check app src tests

format: ## Corriger automatiquement le style
	$(RUN) ruff check --fix app src tests
	$(RUN) ruff format app src tests

test: ## Tests avec couverture
	$(RUN) python -m pytest --cov --cov-report=term-missing

smoke: ## Vérifier que l'app démarrée répond sur chaque page
	@for p in $(PAGES); do \
		code=$$(curl -s -o /dev/null -w '%{http_code}' "$(APP_URL)$$p"); \
		printf '%s %s\n' "$$code" "$$p"; test "$$code" = 200 || exit 1; \
	done
	@curl -fsS $(APP_URL)/sante && echo

nonroot: ## Vérifier que l'app ne tourne pas en root
	@uid=$$($(COMPOSE) exec -T app id -u); echo "app tourne avec l'UID $$uid"; test "$$uid" != "0"

check: all ## Alias de all (ce que fait la CI)

# --- Licences et sécurité --------------------------------------------------------

energie: ## Mesurer l'énergie des 3 étapes (images synthétiques) et la livrer avec le code
	docker compose run --rm -T pipeline python -m src.energy_bench
	cp outputs/energy.json models/energy.json

energie-essai: ## Essai de la mesure CodeCarbon sur un calcul factice (n'écrit pas dans outputs/)
	docker compose run --rm -T pipeline python -m src.energy --essai

licences: ## Inventaire des licences de toutes les dépendances installées
	$(RUN) pip-licenses --order=license --format=markdown

audit: ## Vulnérabilités connues dans requirements.lock (pip-audit, conteneur jetable)
	docker run --rm -v "$(CURDIR)/requirements.lock:/r.txt:ro" python:3.11-slim sh -c \
		"pip install -q pip-audit && pip-audit -r /r.txt --no-deps --disable-pip --progress-spinner off"

scan: ## Scanner l'image avec Grype (Grype doit être installé)
	grype nacreai:dev --only-fixed --fail-on high

# --- Maintenance -----------------------------------------------------------------

hooks: ## Installer les contrôles avant commit (pre-commit doit être installé : pipx install pre-commit)
	pre-commit install
