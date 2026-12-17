# jkit - optional server deployment (workbench + CLI + MCP in one image). linux/amd64 + linux/arm64.
#   docker build -t jkit .            |  docker compose up -d   ->  http://localhost:8765/
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MPLBACKEND=Agg PIP_NO_CACHE_DIR=1 \
    JKIT_ROOT=/repo JKIT_NO_SERVE=1
# OCP (OpenCASCADE wheels) needs libGL/libX11 at import time even headless; git for commit_design/tag_release
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 libglib2.0-0 libxrender1 libxext6 libx11-6 libgomp1 git ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && git config --system --add safe.directory '*'
WORKDIR /opt/jkit
COPY pyproject.toml README.md ./
COPY jkit ./jkit
RUN pip install cadquery && pip install ".[mcp]"
# the repo (designs/, rules/) is mounted at /repo by docker-compose; a copy is baked in for a self-contained demo
COPY . /repo
WORKDIR /repo
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8765/api/health')"
# remote clients are read-only unless --allow-write is added (see docker-compose.yml)
CMD ["jkit", "serve", "--host", "0.0.0.0", "--port", "8765", "--no-browser"]
