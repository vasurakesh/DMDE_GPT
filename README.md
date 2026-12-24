# DMDEGPT

A private AI workspace that runs entirely on your own servers. After installation it needs no
internet connection: no cloud AI, no outside fonts or scripts, no telemetry.

## What works now (phases 1 to 5, version 0.5.0)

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
- **Artifacts** that people make alone or with the AI, save, reopen, share in a project and restore
  from any earlier version:
  - *Documents* with headings, tables, pictures, headers and footers, comments and tracked changes.
    The AI rewrites, corrects, shortens, expands or translates what is selected. Word and PDF.
  - *Presentations* with layouts, looks, charts, tables, notes and a full-screen view. PowerPoint
    and PDF.
  - *Spreadsheets* with formulas, sorting, filters, charts, summary tables and data cleaning. Excel
    and CSV.
  - *Whiteboards* with drawing, shapes, connectors and diagrams by the AI. PNG, SVG and PDF.
  - *Dashboards* with figures, charts, tables and filters, fed from spreadsheets.
  - *Apps*: small web pages that the AI writes. They run in a closed frame without access to the
    page around them, to the API or to the network.
- **Learning** from documents or a topic: flashcards that come back when it is time to repeat them,
  quizzes with explanations, study guides, progress, and a tutor in the chat.
- **Agents** that search, calculate, write and work in steps, alone or several at once. Every step is
  shown and logged. Before an agent changes or deletes something, or adds something that others see,
  it asks, and it waits for the answer as long as it takes, also over a restart.
- **Skills** in the open SKILL.md format: write them, install them from a ZIP file, share them, and
  call them with `/name`. An imported skill runs only after a review, and only with the tools that it
  declares. Twelve examples are included.
- **Scripts of skills** in a sandbox on a machine of its own, without network, in a new gVisor
  container each time. Without that machine, scripts are refused and everything else works.
- **Workflows** drawn from steps: agents, conditions, questions to the person, results.
- **Research Studio**: a question becomes a plan, several agents answer its parts, and a report cites
  every statement, with confidence, contradictions and gaps. Eleven analyses that read documents
  completely, such as timelines, requirement checks and contradictions.
- **Accounts** with seven roles, lockout, login history and sign-out of other browsers.
- **Audit log** that the application cannot change, with a check that finds tampering.
- **Models** served by Ollama or vLLM, chosen and configured in the browser.
- **Administration**: overview, users, roles, models and audit log.
- **Offline installation**, backup and restore.

## Not built yet

The code workspace, agents for coding, audio and automation, runs on a schedule, shared chats, editing one artifact together, images, plugins, LDAP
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
| agent-worker | Works on runs of agents, research and workflows | data, ai |
| ingest-worker | Prepares documents for the search | data, ai |
| parser | Reads files; it has no network at all | none |
| studio-worker | The AI in the editors, and jobs for the converter | data, ai |
| converter | Makes and reads Office files; it has no network at all | none |
| scheduler | Clean-up, nightly audit check | data |
| model-gateway | Queues requests for each model, speaks to the engines | ai, engine |
| ollama, vllm | Run the models | engine |
| inference | Runs the search models (llama.cpp) | engine |
| remote-ollama | Optional: passes requests to one Ollama server on another machine | engine, lan |
| postgres, valkey, qdrant | Data; queue and streams; search index | data |
| clamav | Optional: checks uploads for malware | data |

All networks except `edge` and the optional `lan` are internal to Docker and have no route out. `edge` has no address
translation, so nginx can answer browsers but cannot open connections to the outside.
