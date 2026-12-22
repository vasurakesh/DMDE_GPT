# DMDEGPT

A private AI workspace that runs entirely on your own servers. After installation it needs no
internet connection: no cloud AI, no outside fonts or scripts, no telemetry.

## What works now (phase 1, version 0.1.0)

- **Chat** with local models: streaming answers, stop, regenerate, edit, branches, temporary
  chats, search, pinning, Markdown export, code, tables and mathematics.
- **Reasoning levels** (Auto, Fast, Balanced, Deep, Maximum) for models that support them.
- **Accounts** with seven roles, lockout, login history and sign-out of other browsers.
- **Audit log** that the application cannot change, with a check that finds tampering.
- **Models** served by Ollama or vLLM, chosen and configured in the browser.
- **Administration**: overview, users, roles, models and audit log.
- **Offline installation**, backup and restore.

## Not built yet

Documents and knowledge bases, OCR, deep research, agents, the code workspace, projects, the
document editor, images, plugins, LDAP sign-in, groups and sharing, and monitoring with
Prometheus and Grafana. The application shows no buttons for them.

## Documentation

- [Installation](docs/installation.md): from a connected machine to a server without internet
- [Administration](docs/administration.md): accounts, models, backup, upgrades, troubleshooting
- [Developer guide](docs/developer-guide.md): how the code is organized, run and tested
- [API description](docs/openapi.yaml) in OpenAPI format

## Services

| Service | Purpose | Networks |
|---|---|---|
| nginx | HTTPS and the web pages; the only open ports | edge, app |
| web | API and answer streams (Django) | app, data |
| chat-worker | Runs answers, watches the gateway | data, ai |
| scheduler | Clean-up, nightly audit check | data |
| model-gateway | Queues requests for each model, speaks to the engines | ai, engine |
| ollama, vllm | Run the models | engine |
| remote-ollama | Optional: passes requests to one Ollama server on another machine | engine, lan |
| postgres, valkey | Data, queue and streams | data |

All networks except `edge` and the optional `lan` are internal to Docker and have no route out. `edge` has no address
translation, so nginx can answer browsers but cannot open connections to the outside.
