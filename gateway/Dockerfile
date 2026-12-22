# The optional build_ca secret adds a certificate authority, for networks that inspect HTTPS.
FROM python:3.13-slim AS build
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock ./
RUN --mount=type=secret,id=build_ca \
    if [ -f /run/secrets/build_ca ]; then export PIP_CERT=/run/secrets/build_ca SSL_CERT_FILE=/run/secrets/build_ca; fi; \
    pip install --no-cache-dir --quiet uv==0.11.32 && uv sync --frozen --no-dev

FROM python:3.13-slim
RUN useradd --uid 10001 --no-create-home app
WORKDIR /app
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
COPY --from=build /app/.venv .venv
COPY . .
RUN python -m compileall -q dmdegateway
USER app
EXPOSE 8100
CMD ["uvicorn", "dmdegateway.app:app", "--host", "0.0.0.0", "--port", "8100", "--no-access-log", "--no-server-header", "--timeout-graceful-shutdown", "10"]
