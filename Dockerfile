# VisionStress - one-command, keyless reproduction environment.
#   docker compose build
#   docker compose run --rm vstress reproduce          # judges: regenerate + offline re-score
#   docker compose up dashboard                        # http://localhost:8501
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 MPLBACKEND=Agg

RUN apt-get update && apt-get install -y --no-install-recommends \
        git graphviz tesseract-ocr tesseract-ocr-eng fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/visionstress

# Pinned base repository mandated by the organisers (pallets/click @ 8.3.3).
COPY configs/base_repo.toml configs/base_repo.toml
COPY scripts/setup_base_repo.sh scripts/setup_base_repo.sh
COPY requirements.lock requirements.lock
RUN pip install -r requirements.lock && bash scripts/setup_base_repo.sh --no-tests

COPY pyproject.toml README.md ./
COPY src src
RUN pip install --no-deps -e .

COPY configs configs
COPY tests tests
COPY dashboard dashboard
COPY data data
COPY harbor_tasks harbor_tasks
COPY evidence evidence

ENTRYPOINT ["vstress"]
CMD ["--help"]
