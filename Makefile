# VisionStress - common tasks.  `make help`
PY ?= .venv/bin/python
VSTRESS ?= .venv/bin/vstress
HARBOR ?= .venv-harbor/bin/harbor

.PHONY: help setup base-repo test build export mutate eval eval-offline report reproduce dashboard harbor-lint harbor-validate docker docker-reproduce all

help:            ## list targets
	@grep -E '^[a-z-]+:.*##' Makefile | sed 's/:.*##/\t/'

setup:           ## create .venv (Python 3.12) + install pinned deps + pinned click + harbor CLI venv
	uv venv --python 3.12 .venv && uv pip install --python $(PY) -r requirements.lock
	bash -c 'source .venv/bin/activate && scripts/setup_base_repo.sh'
	uv pip install --python $(PY) --no-deps -e .
	uv venv --python 3.12 .venv-harbor && uv pip install --python .venv-harbor/bin/python "harbor==0.25.*"

base-repo:       ## (re)verify pallets/click at the pinned commit and run its test suite
	bash -c 'source .venv/bin/activate && scripts/setup_base_repo.sh'

test:            ## unit + integration tests
	$(PY) -m pytest

build:           ## generate + validate benchmark, perturbation/abstention/metamorphic sets, defect experiment
	$(VSTRESS) build

export:          ## export Harbor task packages
	$(VSTRESS) export-harbor

mutate:          ## mutation-test the Harbor packages
	$(VSTRESS) mutate

eval:            ## evaluate models (live calls for keys present in .env, cache otherwise)
	$(VSTRESS) eval --online

eval-offline:    ## re-score from the committed response cache only
	$(VSTRESS) eval --offline

report:          ## write data/reports/report.md + figures
	$(VSTRESS) report

reproduce:       ## judge check: regenerate benchmark + offline re-score, diff against committed
	$(VSTRESS) reproduce

dashboard:       ## Streamlit dashboard on :8501
	$(PY) -m streamlit run dashboard/app.py

harbor-lint:     ## harbor lint (all rules) over exported packages
	$(HARBOR) lint --select ALL harbor_tasks/vs-*

harbor-validate: ## nop (expect 0.0) and oracle (expect 1.0) runs for every package (needs Docker)
	HARBOR=$(HARBOR) PATH=.venv/bin:$$PATH scripts/harbor_validate.sh

docker:          ## build the Docker image
	docker compose build

docker-reproduce: ## keyless reproduction inside Docker
	docker compose run --rm vstress reproduce

all: build export mutate eval report  ## full pipeline
