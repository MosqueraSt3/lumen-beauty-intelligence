# Common tasks. Run `make help` for the list.
SHELL := /bin/bash
.DEFAULT_GOAL := help

DBT := uv run dbt
DBT_ARGS := --project-dir dbt --profiles-dir dbt
# Google Places models never run on the persistent warehouse; `lumen competition report` runs them live.
PERSISTENT := --exclude tag:google_places
# .env (git-ignored) holds secrets and the studio's Place IDs; dbt reads LUMEN_* from the environment.
ifneq (,$(wildcard .env))
include .env
export
endif

# Fictional demo data lives apart from real data so the two never mix.
DEMO_ENV := LUMEN_DATA_DIR=data/demo LUMEN_DUCKDB_PATH=data/demo/warehouse/lumen.duckdb

# python.org builds on macOS ship without CA certificates; dbt downloads a parser wheel at install.
ifeq ($(shell uname -s),Darwin)
export SSL_CERT_FILE ?= /etc/ssl/cert.pem
# Docker Desktop's credential helper is not always on PATH in non-login shells.
DOCKER_BIN := /Applications/Docker.app/Contents/Resources/bin
ifneq ($(wildcard $(DOCKER_BIN)),)
export PATH := $(DOCKER_BIN):$(PATH)
endif
endif

.PHONY: help setup tunnel tunnel-close tunnel-autostart tunnel-autostart-off umami search-console google-business instagram lint format typecheck test test-dashboard dbt-check check demo competition dane bookings load transform report serving content pipeline docs dashboard dashboard-demo demo-bundle airflow-up airflow-down clean

help: ## Show this help
	@grep -E '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

setup: ## Install locked dependencies (dashboard included) and git hooks
	uv sync --frozen --group dashboard
	uv run pre-commit install

lint: ## Lint Python and SQL
	uv run ruff check .
	uv run ruff format --check .
	uv run sqlfluff lint dbt

format: ## Auto-format Python and SQL
	uv run ruff check --fix .
	uv run ruff format .
	uv run sqlfluff fix dbt

typecheck: ## Strict type check
	uv run mypy

test: ## Python unit and end-to-end tests
	uv run pytest

dbt-check: ## Full pipeline on fictional data, then every dbt test
	rm -rf data/demo
	$(DEMO_ENV) uv run lumen bookings extract --offline
	$(DEMO_ENV) uv run lumen dane extract --offline
	$(DEMO_ENV) uv run lumen umami extract --offline
	$(DEMO_ENV) uv run lumen search-console extract --offline
	$(DEMO_ENV) uv run lumen google-business extract --offline
	$(DEMO_ENV) uv run lumen instagram extract --offline
	$(DEMO_ENV) uv run lumen warehouse load
	$(DEMO_ENV) $(DBT) build $(DBT_ARGS) $(PERSISTENT)
	$(DEMO_ENV) uv run lumen competition report --offline --no-open
	$(DEMO_ENV) uv run lumen report clients
	$(DEMO_ENV) uv run lumen export calendar
	$(DEMO_ENV) uv run lumen export serving
	$(DEMO_ENV) uv run lumen content ideas --offline

test-dashboard: ## Render every dashboard page on the demo data
	uv run --group dashboard pytest tests/dashboard --no-cov

check: lint typecheck test dbt-check test-dashboard ## Everything CI runs

demo: dbt-check ## Same as dbt-check; results in data/demo/warehouse/lumen.duckdb

competition: ## Live competitor analysis from Google (nothing stored but place IDs); opens the report
	uv run lumen competition report

dane: ## Yearly: download DANE population projections (~130 MB) and extract the configured municipalities
	uv run lumen dane download
	uv run lumen dane extract

tunnel: ## Open the SSH tunnel to the published booking app's database (scripts/tunnel.sh)
	scripts/tunnel.sh

tunnel-close: ## Close that tunnel
	scripts/tunnel.sh close

tunnel-autostart: ## Keep the tunnel open on this Mac (LaunchAgent: at login and every 30 min), for Airflow; rerun after changing tunnel.sh
	scripts/tunnel-autostart.sh

tunnel-autostart-off: ## Remove that LaunchAgent
	scripts/tunnel-autostart.sh remove

bookings: ## Snapshot the booking app (read-only, pseudonymised)
	uv run lumen bookings extract

umami: ## Landing page visits from Umami (share link; daily aggregates only)
	uv run lumen umami extract

search-console: ## Google searches that show the studio (OAuth files in secrets/)
	uv run lumen search-console extract

google-business: ## Google Business Profile: Maps/Search views, actions, search terms, review stars
	uv run lumen google-business extract

instagram: ## Instagram: account reach, posts with their counts, followers and demographics
	uv run lumen instagram extract

load: ## Rebuild the raw schema from raw files
	uv run lumen warehouse load

transform: ## dbt build (models and tests) on real data, Google Places models excluded
	$(DBT) build $(DBT_ARGS) $(PERSISTENT)

report: ## Clients report (HTML) and campaign calendar (.ics) in data/reports/
	uv run lumen report clients
	uv run lumen export calendar

serving: ## Export the dashboard's Parquet files (data/serving)
	uv run lumen export serving

content: ## Weekly video ideas: brief from the serving layer, trends and ideas from `claude -p` (ADR 0009)
	uv run lumen content ideas --open

pipeline: bookings umami search-console google-business instagram load transform report serving ## Bookings snapshot, load, transform, reports, serving

docs: ## Generate and serve dbt docs
	$(DBT) docs generate $(DBT_ARGS) && $(DBT) docs serve $(DBT_ARGS) --port 8081

dashboard: ## Interactive dashboard on real data at http://localhost:8501
	uv run --group dashboard lumen export serving
	cd dashboard && uv run --group dashboard streamlit run app.py

dashboard-demo: ## Interactive dashboard on synthetic data (run `make demo` first)
	cd dashboard && LUMEN_DATA_DIR=../data/demo uv run --group dashboard streamlit run app.py

demo-bundle: demo ## Refresh the synthetic data bundled for the public demo (dashboard/demo, tracked in git)
	rm -rf dashboard/demo/serving && mkdir -p dashboard/demo && cp -R data/demo/serving dashboard/demo/serving

airflow-up: ## Start Airflow at http://localhost:8080
	docker compose up -d --build

airflow-down: ## Stop Airflow
	docker compose down

clean: ## Remove caches and build artifacts (keeps data/)
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage dbt/target dbt/logs
