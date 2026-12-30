# One set of commands for the whole repo. Run `make help` to list them.

.DEFAULT_GOAL := help
COMPOSE := docker compose -f infra/docker-compose.yml

.PHONY: help install db-up db-down migrate seed setup api worker web dev test lint api-client sample bank

help: ## List the commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "} {printf "  %-12s %s\n", $$1, $$2}'

install: ## Install Python and JavaScript dependencies
	uv sync
	pnpm install

db-up: ## Start PostgreSQL in Docker
	$(COMPOSE) up -d --wait postgres

db-down: ## Stop PostgreSQL
	$(COMPOSE) down

migrate: ## Create or update the database tables
	uv run alembic upgrade head

seed: ## Load the exam settings files into the database
	uv run python -m prepmitra_core.devtools.seed

setup: install db-up migrate seed ## First-time setup: install, start the database, create tables, load exams

api: ## Run the API on http://localhost:8000
	uv run uvicorn prepmitra_api.main:app --factory --reload --port 8000

worker: ## Run the background worker
	uv run python -m prepmitra_worker.main

web: ## Run the web app on http://localhost:3000
	pnpm --filter @prepmitra/web dev

dev: ## Run the API, worker and web app together
	@trap 'kill 0' INT TERM; \
	$(MAKE) api & $(MAKE) worker & $(MAKE) web & wait

test: ## Run the Python tests and the web type-check
	uv run pytest
	pnpm --filter @prepmitra/web typecheck

lint: ## Lint Python and the web app
	uv run ruff check .
	pnpm --filter @prepmitra/web lint

api-client: ## Regenerate the TypeScript API types after changing an endpoint
	uv run python -m prepmitra_api.export_openapi > packages/api-client/openapi.json
	pnpm --filter @prepmitra/api-client generate

sample: ## Write sample PDFs (paper, marked paper, key, response sheet) to .data/samples
	uv run python -m prepmitra_core.devtools.sample_pdfs .data/samples

bank: ## Write practice questions into the bank: make bank EXAM=upsc-cse-prelims-gs1 TOPIC=geography
	uv run python -m prepmitra_core.devtools.fill_bank --exam $(EXAM) $(if $(TOPIC),--topic $(TOPIC),)
