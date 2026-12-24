# Two images. "executor" is what a script sees: Python and nothing else. "runner" starts it.
FROM python:3.13-slim AS executor
RUN rm -rf /usr/local/lib/python3.13/site-packages/* /usr/local/bin/pip* \
    && find / -xdev -perm /6000 -type f -exec chmod a-s {} +
COPY start.py /start.py
ENV PYTHONUNBUFFERED=1 HOME=/tmp
USER 65534:65534
WORKDIR /work
ENTRYPOINT ["python", "-I", "/start.py"]

# The optional build_ca secret adds a certificate authority, for networks that inspect HTTPS.
FROM python:3.13-slim AS build
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock ./
RUN --mount=type=secret,id=build_ca \
    if [ -f /run/secrets/build_ca ]; then export PIP_CERT=/run/secrets/build_ca SSL_CERT_FILE=/run/secrets/build_ca; fi; \
    pip install --no-cache-dir --quiet uv==0.11.32 && uv sync --frozen --no-dev

FROM python:3.13-slim AS runner
COPY --from=docker:29.1-cli /usr/local/bin/docker /usr/bin/docker
WORKDIR /app
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
COPY --from=build /app/.venv .venv
COPY dmdesandbox dmdesandbox
RUN python -m compileall -q dmdesandbox
EXPOSE 8443
CMD ["uvicorn", "dmdesandbox.app:app", "--host", "0.0.0.0", "--port", "8443", "--ssl-certfile", "/access/sandbox_certificate", "--ssl-keyfile", "/run/secrets/key", "--no-access-log", "--no-server-header", "--timeout-graceful-shutdown", "10"]
