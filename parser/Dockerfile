# The optional build_ca secret adds a certificate authority, for networks that inspect HTTPS.
FROM mambaorg/micromamba:debian13-slim AS build
USER root
COPY environment.lock /tmp/
RUN --mount=type=secret,id=build_ca \
    if [ -f /run/secrets/build_ca ]; then export MAMBA_SSL_VERIFY=/run/secrets/build_ca SSL_CERT_FILE=/run/secrets/build_ca; fi; \
    micromamba create --yes --quiet --prefix /opt/parser --file /tmp/environment.lock && \
    HF_HUB_DISABLE_TELEMETRY=1 /opt/parser/bin/docling-tools models download layout tableformer --output-dir /opt/docling && \
    rm -rf /opt/docling/*-onnx /opt/docling/*/.cache

FROM ubuntu:24.04
RUN --mount=type=secret,id=build_ca,mode=0444 \
    if [ -f /run/secrets/build_ca ]; then \
      echo 'Acquire::https::CAInfo "/run/secrets/build_ca";' >/etc/apt/apt.conf.d/build-ca && \
      sed -i 's|http://|https://|' /etc/apt/sources.list.d/ubuntu.sources; fi && \
    apt-get update -q && \
    apt-get install -y -q --no-install-recommends libreoffice-writer-nogui libreoffice-calc-nogui \
      libreoffice-impress-nogui fonts-liberation fonts-dejavu-core fonts-noto-core fonts-noto-cjk && \
    rm -rf /var/lib/apt/lists/* /etc/apt/apt.conf.d/build-ca && \
    sed -i 's|https://|http://|' /etc/apt/sources.list.d/ubuntu.sources && \
    useradd --uid 10001 --no-create-home app && install -d -o app -g app /jobs
COPY --from=build /opt/parser /opt/parser
COPY --from=build /opt/docling /opt/docling
WORKDIR /app
COPY dmdeparser dmdeparser
ENV PATH=/opt/parser/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp \
    DOCLING_ARTIFACTS_PATH=/opt/docling TESSDATA_PREFIX=/opt/parser/share/tessdata \
    HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
USER app
CMD ["python", "-m", "dmdeparser.service"]
