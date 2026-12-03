# RuleGate GR in a container with Chromium already installed.
#   docker build -t rulegate-gr .
#   docker run --rm rulegate-gr scan https://www.example.gr/ --pages 3
#   docker run --rm -v "$PWD/site:/site:ro" rulegate-gr gate --serve /site
#   docker run --rm -v "$PWD/out:/out" rulegate-gr scan https://site.gr/ --json /out/r.json --html /out/r.html
#
# The Playwright base image ships the browsers for exactly one Playwright version,
# so the Python package is pinned to the same version below.
FROM mcr.microsoft.com/playwright/python:v1.64.1-noble

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY pyproject.toml README.md LICENSE ./
COPY rulegate_gr ./rulegate_gr
RUN pip install "playwright==1.64.1" . && rm -rf /root/.cache

WORKDIR /work
ENTRYPOINT ["rulegate-gr"]
CMD ["--help"]
