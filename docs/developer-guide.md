# Developer guide

| Directory | Contents |
|---|---|
| `backend/` | Django: API, database, chat worker, ingestion worker, scheduler |
| `gateway/` | FastAPI: model queues and engine adapters |
| `parser/` | Reads files, and makes and reads Office files, in containers without a network: Docling, Tesseract, LibreOffice |
| `inference/` | The llama.cpp server for the embedding and reranking models |
| `frontend/` | React and TypeScript, and the nginx configuration |
| `deploy/` | Everything that is copied to a server |
| `scripts/` | Builds images and the offline bundle |
| `evaluation/` | Test documents, questions about them, and a script that counts right answers |

## How an answer is made

1. The browser posts a question. `chat.service` stores it with an empty answer and adds a job to
   a Valkey stream.
2. `chat.worker` takes the job, builds the context, and calls the gateway.
3. The gateway waits for a free place in the model's queue, calls Ollama or vLLM through an
   adapter, and returns one JSON object a line.
4. The worker writes the pieces to a stream of their own and saves the text every two seconds.
5. `chat.consumers` sends that stream to the browser over a WebSocket. A browser that reconnects
   continues after the last piece it saw.

If a worker dies, another one takes its jobs over within about a minute and starts the answer again.

## How a document becomes searchable

1. `knowledge.files` stores the upload under a random name, checks its type by its contents, and
   `knowledge.tasks.process` takes it in the ingestion worker.
2. `knowledge.scanner` asks ClamAV, if there is one.
3. `knowledge.parser_client` puts the file in a folder that only the parser shares, and waits. The
   parser writes the text, the headings, the position of every paragraph, and images of the pages.
4. `knowledge.chunking` makes sections, which the model reads, and smaller parts, which are searched.
5. `knowledge.ingest` has the gateway embed the parts and stores them in Qdrant with the list of
   people and groups who may read them. Only then does the new version replace the old one.

## How a question about documents is answered

`chat.sourced` rewrites the question, `knowledge.retrieval` searches by meaning and by words,
reads what it found from PostgreSQL with the person's rights, and has it reranked. The model gets
numbered passages. `knowledge.grounding` then checks each statement against the passage it cites,
and marks the citations that do not fit.

The web service has no connection to the models. A search from the Knowledge pages goes through a
queue to the chat worker.

## How projects and memory reach an answer

`chat.background.gather` collects the instructions of the project and the memories that fit, and
stores with the answer which ones it used. `knowledge.retrieval.choose` turns the sources of a
question into libraries and documents. Inside a project it refuses everything that does not belong to
the project, except the person's own files.

A project's members are rows of `access.AccessGrant`, like those of a library. A notebook is a
`KnowledgeLibrary` with a project, and only the project decides who may open it.
`knowledge.tasks.sync_project` writes changed rights to the search index.

## How an artifact is stored and changed

An `artifacts.Artifact` has a kind and its content as JSON. `artifacts/content.py` describes the
content of each kind. The editor sends the whole content with the `revision` it started from, and
gets a 409 when somebody else was faster. `artifacts.service` keeps the versions.

Work that takes time is a `StudioJob`: writing with the AI (`generate.py` for new artifacts,
`assist.py` in an editor), importing and exporting. The `studio-worker` runs it, and the browser asks
for its state. An answer of a model is checked before it is stored, and in an editor the person
decides whether to use it.

`artifacts.converter` puts a job in a folder that only the `converter` container shares. That runs
the same image as the parser, and `parser/dmdeparser/office/` makes and reads the files.

| Editor | Built on | Directory in `frontend/src` |
|---|---|---|
| Documents | TipTap, prosemirror-suggest-changes | `artifacts/document` |
| Presentations | Our own | `artifacts/slides` |
| Spreadsheets | Univer | `artifacts/sheet` |
| Whiteboards | Excalidraw, dagre | `artifacts/whiteboard` |
| Dashboards and charts | Chart.js | `artifacts/dashboard`, `charts` |
| Apps | A sandboxed frame | `artifacts/app`, and `frontend/app-frame` |
| Flashcards and quizzes | Our own | `learning` |

An app is posted into `/app-frame/index.html`. The sandbox gives that page an origin of its own, and
`app-frame/headers.conf` a policy that allows no connection. No browser has a policy against WebRTC
yet, so `frame.js` takes it away before the app starts. That is a hurdle and not a wall, because a
script can get it back from a frame inside the app. The test in `e2e/phase4.spec.ts` tries every
other way out.

Excalidraw names a CDN for its fonts. `vite-plugins.ts` replaces that address, and stops the build if
one is left after an update.

To add a kind of artifact: add it to `Artifact.Kind`, `content.py`, `generate.py`, and in the frontend
to `kinds.ts` and `EDITORS` in `ArtifactPage.tsx`.

## How an agent works

`agents.models.Run` is one piece of work: an agent in a chat, a research, one of its questions, an
analysis or a workflow. Its `Step`s are what it did. Everything is in PostgreSQL, so no worker has to
remember anything: a paused run takes up no worker, and `engine.recover` gives the run of a lost worker
to another one. The number `turn` makes sure that the lost one can no longer write.

1. `loop.py` asks the model for the next action as JSON. The grammar allows only the tools that this
   agent, person and skill have.
2. `broker.propose` decides, whatever the model said. It checks the tool, the arguments, the rights
   and the declared tools of the skill. A refusal is stored and logged.
3. A tool with the effect CHANGE, or CREATE in a project, becomes an `Approval`, bound to a digest of
   the tool, its arguments and the state of its target. The run pauses.
4. `engine.decide` accepts an answer once. `broker.go_on` compares the digest again before it acts.
5. The final text is streamed, and its citations are checked as in a normal answer.

A change that was interrupted is never repeated, because nobody knows whether it happened.

| Part | File in `backend/agents` |
|---|---|
| Tools, and what each may touch | `tools.py` |
| Research: plan, findings, second round, report | `research.py` |
| Analyses that read every section | `analysis.py` |
| Workflows: checking and running a graph | `workflows.py` |
| The agents that come with DMDEGPT | `catalog.py` |

To add a tool, write a function with `@tool` in `tools.py`. Choose the effect honestly: it decides
whether people are asked. Give a CREATE or CHANGE tool an `ask` function that says in one sentence what
will happen.

## How a skill is installed and used

`skills/package.py` reads a ZIP file in memory, with limits, and never unpacks it to the disk.
`skills/store.py` keeps the package as it came, and compares its SHA-256 with the reviewed one each time it
is read. `Skill.version_for(user)` says which version a person may run. The examples are in
`skills/library`, one directory each.

Scripts go to `sandbox/`, a small service on another machine that starts one container for each script.
All walls around it are in `Runner.command`, and `sandbox/tests/test_escape.py` tries to get past them.
The application itself never has access to Docker.

Compared with the design, agents for coding, audio and automation wait for the phases that bring what
they work with. Research reads documents, not notes. Scripts can use only the standard library of Python.

## Rules the code follows

- An endpoint is closed until it names its permissions in `required_permissions`. The table in
  `tests/test_access.py` must list every endpoint, for all seven roles, or the tests fail.
- Every query for a conversation starts from `Conversation.objects.visible_to(user)`.
- Every query for a document starts from `Document.objects.visible_to(user)`. The access list in the
  search index only makes searches faster; PostgreSQL decides.
- Every query for a project, a memory, a note or an artifact starts from `visible_to(user)` of its model too.
- Only a person's own action creates a memory.
- Text from documents is data. It reaches the model between marks that the text cannot imitate, and
  no answer can start an action by itself. Agents act through `broker.propose`, never in another way.
- Changes that matter call `audit.service.record` in the same transaction.
- Model names and addresses live in the database, never in code.
- The interface loads nothing from other servers. The content security policy enforces it.

## Running it

```sh
docker run -d -p 127.0.0.1:5432:5432 -e POSTGRES_PASSWORD=dev -e POSTGRES_DB=dmdegpt postgres:18-alpine
docker run -d -p 127.0.0.1:6379:6379 valkey/valkey:9.2-alpine
docker run -d -p 127.0.0.1:6333:6333 qdrant/qdrant:v1.21.0-unprivileged
export DMDEGPT_SECRET_KEY=dev DMDEGPT_DB_USER=postgres DMDEGPT_DB_PASSWORD=dev \
  DMDEGPT_GATEWAY_TOKEN=dev GATEWAY_TOKEN=dev DMDEGPT_SECURE_COOKIES=false \
  DMDEGPT_TRUSTED_ORIGINS=http://localhost:5173

cd backend && uv sync && uv run python manage.py migrate
uv run python manage.py create_super_admin me
uv run uvicorn dmdegpt.asgi:application --reload      # and, in other terminals:
uv run python manage.py run_chat_worker
uv run celery -A dmdegpt worker -Q ingest,studio,agent      # and the parser container, see parser/
cd gateway && uv sync && uv run uvicorn dmdegateway.app:app --port 8100 --reload
cd frontend && pnpm install && pnpm dev               # http://localhost:5173
```

## Tests

```sh
cd backend && uv run pytest          # needs the three containers above
cd gateway && uv run pytest          # adapter contract, against simulated engines
docker build -t dmdegpt/parser:dev parser             # its tests run inside the image: see ci.yml
cd sandbox && uv run pytest          # needs Docker with gVisor and the image sandbox-executor
cd frontend && pnpm lint && pnpm test
E2E_PASSWORD=... pnpm e2e            # in a browser, against an installed system with models
```

`evaluation/evaluate.py` measures the search, and with `--answers` the model, on an installed system.
Run it when you change chunking, search, prompts or models.

After changing the API, run
`uv run python manage.py spectacular --file ../docs/openapi.yaml`, then `pnpm api` in `frontend`.

## Adding a model engine

Write an adapter in `gateway/dmdegateway/adapters.py`, add its kind to `schemas.py` and to
`ModelProvider.Kind`, and add a server that speaks its format to `tests/engines.py`. The adapter is
ready when it passes `tests/test_contract.py`.
