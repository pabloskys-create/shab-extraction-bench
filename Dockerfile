# Reproducible environment for shab-extraction-bench.
#   docker build -t shab-bench .
#   docker run --rm shab-bench                        # test suite + re-score every saved run (no API calls)
#   docker run --rm shab-bench python -m pytest -q    # tests only
# New model runs need an API key:  docker run --rm -e OPENROUTER_API_KEY=... shab-bench python -m src.run_eval ...
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# git is needed: every evaluation records the evaluator's commit, and some tests create a git repo.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Dependencies first, so this layer is cached when only the code changes.
RUN pip install "pytest>=8.0" "openai>=1.0"

COPY . .

RUN useradd --create-home bench && chown -R bench /app
USER bench

CMD ["sh", "-c", "python -m pytest -q && python -m src.check_reproduction"]
