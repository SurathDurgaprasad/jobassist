# jobassist web app, hosted mode (python -m jobassist serve-cloud). Settings: see HOSTING.md.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8080 \
    JOBASSIST_SAMPLES=/app/samples

WORKDIR /app
COPY pyproject.toml README.md ./
COPY jobassist ./jobassist
COPY samples ./samples
# The optional Claude polish needs the anthropic SDK; build with --build-arg EXTRAS= to leave it out.
ARG EXTRAS=llm
RUN pip install --no-cache-dir ".${EXTRAS:+[$EXTRAS]}"

RUN useradd --uid 10001 --create-home app
USER app

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request,os;urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/healthz')"
CMD ["jobassist", "serve-cloud"]
