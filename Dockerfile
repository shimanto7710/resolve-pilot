FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/home/resolvepilot/.cache/huggingface

RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home resolvepilot \
    && mkdir -p "$HF_HOME" && chown -R resolvepilot:resolvepilot /home/resolvepilot

WORKDIR /app
COPY pyproject.toml ./
# Keep the CPU-only model dependencies cached when application code changes.
RUN python -m pip install torch --index-url https://download.pytorch.org/whl/cpu \
    && python -c "import tomllib; p = tomllib.load(open('pyproject.toml', 'rb'))['project']; print(*p['dependencies'], *p['optional-dependencies']['db'], sep=chr(10))" > /tmp/requirements.txt \
    && python -m pip install -r /tmp/requirements.txt && python -m pip check

COPY setup_agent.py setup_db.py ./
COPY resolvepilot/ resolvepilot/
COPY prompts/ prompts/
COPY data/policies/ data/policies/
COPY data/synthetic/store.json data/synthetic/store.json

USER resolvepilot
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "resolvepilot.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
