# kgpu shortcuts. Settings/secrets: .env (see .env.example) - kgpu.py reads it itself.
# Pass extra options with ARGS, e.g.  make up ARGS="--dataset owner/name --hours 2"

PYTHON ?= python3
KGPU   := $(PYTHON) kgpu.py
ARGS   ?=

.DEFAULT_GOAL := help
.PHONY: help env install up url status down init docker-build docker-up docker-down

help: ## show this help
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  make %-13s %s\n", $$1, $$2}'

env: ## create .env from .env.example (keeps an existing .env)
	@if [ -f .env ]; then echo ".env already exists"; else cp .env.example .env && chmod 600 .env && echo "created .env - edit it if needed"; fi

install: ## install the Kaggle CLI
	$(PYTHON) -m pip install "kaggle>=2.2"

up: ## start a Kaggle GPU session and print the VS Code URL
	$(KGPU) up $(ARGS)

url: ## print the current VS Code URL again
	$(KGPU) url

status: ## Kaggle run status + whether Jupyter answers
	$(KGPU) status

down: ## stop the session (stops GPU quota use)
	$(KGPU) down

init: ## save settings to ~/.kgpu/config.json, e.g. make init ARGS="--slug my-gpu"
	$(KGPU) init $(ARGS)

docker-build: ## build the Docker image
	docker compose build

docker-up: ## start a session using Docker
	docker compose run --rm kgpu up $(ARGS)

docker-down: ## stop the session using Docker
	docker compose run --rm kgpu down
