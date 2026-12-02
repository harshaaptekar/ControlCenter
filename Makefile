.DEFAULT_GOAL := help
.PHONY: help setup up down logs migrate app key dev-api dev-dashboard test lint format typecheck check

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

setup: ## Install backend + dashboard dependencies, create .env
	@test -f .env || cp .env.example .env
	cd backend && uv sync
	cd dashboard && npm install

up: ## Start the full stack in Docker (gateway, dashboard, postgres, valkey)
	docker compose up --build

down: ## Stop the stack
	docker compose down

logs: ## Follow logs of all services
	docker compose logs -f

migrate: ## Apply database migrations
	docker compose run --rm migrate

app: ## Create a client app: make app SLUG=docmate
	docker compose exec gateway control-center create-app $(SLUG)

key: ## Create an API key: make key APP=docmate [NAME=laptop]
	docker compose exec gateway control-center create-key $(APP) --name $(or $(NAME),default)

dev-api: ## Run the gateway on your machine with reload (needs `docker compose up postgres valkey`)
	cd backend && uv run --env-file ../.env uvicorn control_center.gateway.app:app --reload --port 8000

dev-dashboard: ## Run the dashboard on your machine
	cd dashboard && npm run dev

test: ## Run backend tests (needs Postgres: docker compose up -d postgres)
	cd backend && uv run pytest

lint: ## Lint backend and dashboard
	cd backend && uv run ruff check . && uv run ruff format --check .
	cd dashboard && npm run lint

format: ## Auto-format backend code
	cd backend && uv run ruff format . && uv run ruff check --fix .

typecheck: ## Type-check backend (mypy strict) and dashboard (tsc)
	cd backend && uv run mypy src tests
	cd dashboard && npx tsc -b

check: lint typecheck test ## Everything CI will run