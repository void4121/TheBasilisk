# Native workflow for Kali (no Docker needed). Run `make help`.
API=apps/api
.PHONY: help setup dev-api dev-web build run test migration reset-password api-types backup restore where
help:        ## show targets
	@grep -E '^[a-z-]+:.*##' Makefile | sed 's/:.*##/ -/'
setup:       ## create venv + install backend and frontend deps
	python3 -m venv .venv && .venv/bin/pip install -q -r $(API)/requirements.txt
	cd apps/web && npm install
dev-api:     ## backend with auto-reload on 127.0.0.1:8000
	cd $(API) && ../../.venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
dev-web:     ## frontend dev server on :5173 (proxies /api to :8000)
	cd apps/web && npm run dev
build:       ## compile frontend into apps/web/dist
	cd apps/web && npm run build
run:         ## production-style: one process serves API + built UI on :8000
	cd $(API) && ../../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
test:        ## backend tests
	cd $(API) && PYTHONPATH=. ../../.venv/bin/python -m pytest -q
migration:   ## create a DB migration from model changes: make migration m="add notes table"
	cd $(API) && export OSINT_DATA_DIR=$$(mktemp -d) PYTHONPATH=. && ../../.venv/bin/alembic upgrade head && \
	  ../../.venv/bin/alembic revision --autogenerate -m "$(m)" \
	  --rev-id $$(printf %04d $$(( $$(ls migrations/versions/*.py | wc -l) + 1 )))
reset-password: ## set a new password: make reset-password u=admin
	cd $(API) && PYTHONPATH=. ../../.venv/bin/python -m app.cli reset-password "$(u)"
backup:      ## full backup of the data folder incl. API keys: make backup [f=~/x.zip]
	cd $(API) && PYTHONPATH=. ../../.venv/bin/python -m app.cli backup "$(f)"
restore:     ## replace the data folder with a backup (stop the server first): make restore f=~/x.zip
	cd $(API) && PYTHONPATH=. ../../.venv/bin/python -m app.cli restore "$(f)"
where:       ## print where cases, account, keys and modules are stored
	@cd $(API) && PYTHONPATH=. ../../.venv/bin/python -m app.cli where
api-types:   ## regenerate apps/web/openapi.json + src/generated/openapi.ts after API changes
	OSINT_DATA_DIR=$$(mktemp -d) OSINT_AUTH_DISABLED=1 .venv/bin/python scripts/export_openapi.py
	cd apps/web && npm run api-types
