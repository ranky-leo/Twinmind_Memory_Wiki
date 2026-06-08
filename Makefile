.PHONY: up down logs test test-unit test-integration test-e2e shell build

up: ## Start all services (builds images if needed)
	docker-compose up --build -d
	@echo "API is available at http://localhost:8000"
	@echo "MinIO console at http://localhost:9001  (user: minioadmin / minioadmin)"

down: ## Stop and remove all containers and volumes
	docker-compose down -v

build: ## Build images without starting
	docker-compose build

logs: ## Tail logs from all services
	docker-compose logs -f

logs-api: ## Tail API logs only
	docker-compose logs -f api

logs-worker: ## Tail worker logs only
	docker-compose logs -f worker

test: ## Run all tests inside the api container
	docker-compose exec api pytest tests/ -v

test-unit: ## Run unit tests only
	docker-compose exec api pytest tests/unit/ -v -m unit

test-integration: ## Run integration tests only
	docker-compose exec api pytest tests/integration/ -v -m integration

test-e2e: ## Run end-to-end tests (requires running stack)
	docker-compose exec api pytest tests/e2e/ -v -m e2e

shell: ## Open a bash shell in the api container
	docker-compose exec api bash

ps: ## Show running containers
	docker-compose ps

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'
