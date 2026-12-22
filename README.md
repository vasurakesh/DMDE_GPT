# DMDEGPT

A private AI workspace that runs entirely on your own servers. After installation it needs no
internet connection: no cloud AI, no outside fonts or scripts, no telemetry.

## What works now (phases 1 to 3, version 0.3.0)

- **Chat** with local models: streaming answers, stop, regenerate, edit, branches, temporary
  chats, search, pinning, Markdown export, code, tables and mathematics.
- **Reasoning levels** (Auto, Fast, Balanced, Deep, Maximum) for models that support them.
- **Documents**: libraries with upload, versions, OCR and access rights for people and groups. PDF,
  Office files, scans, tables, text and code.
- **Search** by meaning and by exact words at the same time, only in what a person may read.
- **Answers from documents** whose citations open the page and mark the passage. Citations that do
  not seem to fit are marked. Comparison of up to five documents, and of two versions of one.
- **Projects**: instructions, notebooks of documents, notes and memory for a group of people. Answers
  in a project use what belongs to it, and nothing from other projects. Chats stay private.
- **Memory** that only people add to, for themselves, a project or the organization. Every answer
  shows what it was told, and each entry can be changed, turned off or deleted.
- **Notes**, written by hand or kept from an answer together with its citations.
- **Accounts** with seven roles, lockout, login history and sign-out of other browsers.
- **Audit log** that the application cannot change, with a check that finds tampering.
- **Models** served by Ollama or vLLM, chosen and configured in the browser.
- **Administration**: overview, users, roles, models and audit log.
- **Offline installation**, backup and restore.

## Not built yet

Deep research, agents, the code workspace, shared chats, the document editor, images, plugins, LDAP
sign-in, and monitoring with Prometheus and Grafana. The application shows no buttons for them.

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
| ingest-worker | Prepares documents for the search | data, ai |
| parser | Reads files; it has no network at all | none |
| scheduler | Clean-up, nightly audit check | data |
| model-gateway | Queues requests for each model, speaks to the engines | ai, engine |
| ollama, vllm | Run the models | engine |
| inference | Runs the search models (llama.cpp) | engine |
| remote-ollama | Optional: passes requests to one Ollama server on another machine | engine, lan |
| postgres, valkey, qdrant | Data; queue and streams; search index | data |
| clamav | Optional: checks uploads for malware | data |

All networks except `edge` and the optional `lan` are internal to Docker and have no route out. `edge` has no address
translation, so nginx can answer browsers but cannot open connections to the outside.
