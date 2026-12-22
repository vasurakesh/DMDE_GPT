# Developer guide

| Directory | Contents |
|---|---|
| `backend/` | Django: API, database, chat worker, scheduler |
| `gateway/` | FastAPI: model queues and engine adapters |
| `frontend/` | React and TypeScript, and the nginx configuration |
| `deploy/` | Everything that is copied to a server |
| `scripts/` | Builds images and the offline bundle |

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

## Rules the code follows

- An endpoint is closed until it names its permissions in `required_permissions`. The table in
  `tests/test_access.py` must list every endpoint, for all seven roles, or the tests fail.
- Every query for a conversation starts from `Conversation.objects.visible_to(user)`.
- Changes that matter call `audit.service.record` in the same transaction.
- Model names and addresses live in the database, never in code.
- The interface loads nothing from other servers. The content security policy enforces it.

## Running it

```sh
docker run -d -p 127.0.0.1:5432:5432 -e POSTGRES_PASSWORD=dev -e POSTGRES_DB=dmdegpt postgres:18-alpine
docker run -d -p 127.0.0.1:6379:6379 valkey/valkey:9.2-alpine
export DMDEGPT_SECRET_KEY=dev DMDEGPT_DB_USER=postgres DMDEGPT_DB_PASSWORD=dev \
  DMDEGPT_GATEWAY_TOKEN=dev GATEWAY_TOKEN=dev DMDEGPT_SECURE_COOKIES=false \
  DMDEGPT_TRUSTED_ORIGINS=http://localhost:5173

cd backend && uv sync && uv run python manage.py migrate
uv run python manage.py create_super_admin me
uv run uvicorn dmdegpt.asgi:application --reload      # and, in other terminals:
uv run python manage.py run_chat_worker
cd gateway && uv sync && uv run uvicorn dmdegateway.app:app --port 8100 --reload
cd frontend && pnpm install && pnpm dev               # http://localhost:5173
```

## Tests

```sh
cd backend && uv run pytest          # needs the two containers above
cd gateway && uv run pytest          # adapter contract, against simulated engines
cd frontend && pnpm lint && pnpm test
E2E_PASSWORD=... pnpm e2e            # in a browser, against an installed system with a model
```

After changing the API, run
`uv run python manage.py spectacular --file ../docs/openapi.yaml`, then `pnpm api` in `frontend`.

## Adding a model engine

Write an adapter in `gateway/dmdegateway/adapters.py`, add its kind to `schemas.py` and to
`ModelProvider.Kind`, and add a server that speaks its format to `tests/engines.py`. The adapter is
ready when it passes `tests/test_contract.py`.
