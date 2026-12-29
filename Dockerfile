# jobassist web app, hosted mode (python -m jobassist serve-cloud), for example as a free
# Render web service (render.yaml). See HOSTING.md. No secrets are baked into this image.
# It listens on $PORT (Render sets it, usually 10000) and falls back to 7860.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    JOBASSIST_SAMPLES=/app/samples

WORKDIR /app
COPY pyproject.toml README.md ./
COPY jobassist ./jobassist
COPY samples ./samples
# The optional Claude polish (with each visitor's own key) needs the anthropic SDK;
# build with --build-arg EXTRAS= to leave it out.
ARG EXTRAS=llm
RUN pip install --no-cache-dir ".${EXTRAS:+[$EXTRAS]}"

# Run as an unprivileged user.
RUN useradd --uid 1000 --create-home user
USER user

EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request,os;urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\") or 7860}/healthz')"
CMD ["sh", "-c", "PORT=${PORT:-7860} exec jobassist serve-cloud"]
