# =============================================================================
# FinTech Event-Driven Platform — developer task runner
# =============================================================================
# Common workflows:
#   make install       -> create .venv and sync all (dev) dependencies
#   make up            -> start the full local stack (Kafka, PG, Redis, ...)
#   make migrate       -> run Alembic migrations for every service
#   make seed          -> insert demo orders/payments
#   make test          -> run fast (non-Docker) tests
#   make test-all      -> full suite including testcontainers integration tests
# =============================================================================

SHELL  := /bin/bash
UV     ?= uv
DOCKER_COMPOSE := docker compose -f docker-compose.yml -f docker-compose.observability.yml
SERVICES       := order-service payment-service fraud-service
IMAGE_PREFIX   ?= ghcr.io/example/fintech
TAG            ?= dev

.DEFAULT_GOAL := help

# ----- Help ------------------------------------------------------------------
.PHONY: help
help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | sort \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-22s\033[0m %s\n", $$1, $$2}'

# ----- Python environment ----------------------------------------------------
.PHONY: install
install: ## Create .venv and install ALL dependencies (incl. dev tools)
	$(UV) venv --python 3.12
	$(UV) sync --all-groups

.PHONY: install-prod
install-prod: ## Install runtime dependencies only
	$(UV) sync --no-dev

# ----- Quality gates ---------------------------------------------------------
.PHONY: lint
lint: ## Lint with ruff (no fixes)
	$(UV) run ruff check .
	$(UV) run ruff format --check .

.PHONY: format
format: ## Auto-fix ruff findings and format code
	$(UV) run ruff check --fix .
	$(UV) run ruff format .

.PHONY: typecheck
typecheck: ## Static type checking with mypy
	$(UV) run mypy

.PHONY: security
security: ## Run bandit static security scan
	$(UV) run bandit -c pyproject.toml -r shared services

# ----- Tests -----------------------------------------------------------------
.PHONY: test
test: ## Run fast tests (unit + contract, no Docker needed)
	$(UV) run pytest -m "unit or contract"

.PHONY: test-integration
test-integration: ## Run integration tests (requires Docker)
	$(UV) run pytest -m "integration"

.PHONY: test-all
test-all: ## Run the complete test suite with coverage
	$(UV) run pytest --cov --cov-report=term-missing --cov-report=xml

.PHONY: test-load
test-load: ## Smoke load-test the order API with Locust (headless, 30s)
	$(UV) run locust -f tests/load/locustfile.py --headless \
		-u 20 -r 5 --run-time 30s --host http://localhost:8000

# ----- Protobuf / schemas ----------------------------------------------------
.PHONY: proto-gen
proto-gen: ## Generate Python gRPC stubs from contracts/proto/*.proto
	bash scripts/generate_protos.sh

.PHONY: register-schemas
register-schemas: ## Register all Avro contracts with the Schema Registry
	$(UV) run python scripts/register_schemas.py

# ----- Local stack -----------------------------------------------------------
.PHONY: up
up: ## Start the complete local stack (services + observability)
	$(DOCKER_COMPOSE) up -d --build

.PHONY: up-infra
up-infra: ## Start infrastructure only (Kafka, Postgres, Redis, observability)
	$(DOCKER_COMPOSE) up -d kafka schema-registry postgres redis vault \
		otel-collector jaeger prometheus grafana clickhouse elasticsearch

.PHONY: down
down: ## Stop the stack and remove volumes
	$(DOCKER_COMPOSE) down -v --remove-orphans

.PHONY: logs
logs: ## Tail logs from the running stack
	$(DOCKER_COMPOSE) logs -f --tail=200

.PHONY: ps
ps: ## Show stack status
	$(DOCKER_COMPOSE) ps

# ----- Database --------------------------------------------------------------
.PHONY: migrate
migrate: ## Run Alembic migrations for all services
	$(UV) run alembic -c services/order_service/alembic.ini upgrade head
	$(UV) run alembic -c services/payment_service/alembic.ini upgrade head

.PHONY: migrate-revision
migrate-revision: ## Create a new migration: make migrate-revision SERVICE=order_service MSG="add_x"
	$(UV) run alembic -c services/$(SERVICE)/alembic.ini revision --autogenerate -m "$(MSG)"

.PHONY: seed
seed: ## Insert demo data into Postgres/Kafka
	$(UV) run python scripts/seed_data.py

# ----- Containers ------------------------------------------------------------
.PHONY: docker-build
docker-build: ## Build all service images locally
	docker build -t $(IMAGE_PREFIX)/order-service:$(TAG)   -f services/order_service/Dockerfile .
	docker build -t $(IMAGE_PREFIX)/payment-service:$(TAG) -f services/payment_service/Dockerfile .
	docker build -t $(IMAGE_PREFIX)/fraud-service:$(TAG)   -f services/fraud_analytics_service/Dockerfile .

# ----- Kubernetes ------------------------------------------------------------
.PHONY: k8s-apply
k8s-apply: ## Deploy to Kubernetes via Kustomize (prod overlay)
	kubectl apply -k deploy/k8s/overlays/prod

.PHONY: k8s-delete
k8s-delete: ## Remove the Kubernetes deployment
	kubectl delete -k deploy/k8s/overlays/prod

.PHONY: helm-install
helm-install: ## Install/upgrade the Helm chart
	helm upgrade --install fintech deploy/helm/fintech-platform \
		--namespace fintech --create-namespace

.PHONY: helm-uninstall
helm-uninstall: ## Uninstall the Helm release
	helm uninstall fintech --namespace fintech

# ----- Housekeeping ----------------------------------------------------------
.PHONY: clean
clean: ## Remove caches, builds and generated protobuf stubs
	rm -rf .pytest_cache .ruff_cache .mypy_cache htmlcov coverage.xml \
		contracts/proto/gen dist build
	find . -type d -name __pycache__ -prune -exec rm -rf {} +





