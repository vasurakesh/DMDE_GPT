# llama.cpp on the processor, for the models that search and sort documents.
# The optional build_ca secret adds a certificate authority, for networks that inspect HTTPS.
FROM mambaorg/micromamba:debian13-slim AS build
USER root
COPY environment.lock /tmp/
RUN --mount=type=secret,id=build_ca \
    if [ -f /run/secrets/build_ca ]; then export MAMBA_SSL_VERIFY=/run/secrets/build_ca; fi; \
    micromamba create --yes --quiet --prefix /opt/llama --file /tmp/environment.lock && \
    rm -rf /opt/llama/include /opt/llama/share/doc /opt/llama/lib/*.a

FROM ubuntu:24.04
RUN useradd --uid 10001 --no-create-home app
COPY --from=build /opt/llama /opt/llama
COPY start.sh /start.sh
USER app
ENV HOME=/tmp
EXPOSE 8080
CMD ["/bin/sh", "/start.sh"]
