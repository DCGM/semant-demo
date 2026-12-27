# AI services

How the backend calls AI providers: model tiers, the LLM gateway, the limits of one AI
operation, the daily allowance that meters it, cost accounting, and the AI features that are
not chats (search summaries, the question endpoint, translation, speech). The chats themselves
(scopes, strategies, evidence, citations, RAG pipelines) are in [CHAT.md](CHAT.md); AI span
suggestions and span discussion in the annotation contract
([COLLECTIONS_AND_ANNOTATIONS.md](COLLECTIONS_AND_ANNOTATIONS.md#ai-span-suggestions-and-span-discussion)).
What each call records and the metrics are in [OBSERVABILITY.md](OBSERVABILITY.md#llm-calls), the
ledger tables in [DATABASE.md](DATABASE.md#llm-quota-ledger--daily-ai-allowances-371), the
current tiers, limits and reserves in `configs/llm_models.yaml`, and the dated model review in
[LLM_MODEL_SELECTION_2026-10.md](archive/reports-2026/LLM_MODEL_SELECTION_2026-10.md). The decision behind
request-scoped AI is [ADR 0003](adr/0003-request-scoped-ai.md).

Code: `adapters/llm/` (gateway, tiers, usage), `features/quota/` (allowance), `adapters/topicer/`,
`adapters/tts/`, `features/summarization/`, `features/translation/`, `features/tts/`; frontend
`features/quota/`, `features/tts/`. Tests: `tests/test_llm/`, `tests/test_quota/`,
`test_translation.py`, `test_tts.py`, `test_summarization/`; e2e `quota`, `readAloud`,
`translation`.

## Execution contract

The shared principles come first; the gateway, Topicer and speech then each have their own
admission and execution contract (below).

- **Request-scoped.** AI work runs within the request that asked for it, after the access check,
  and streams or returns its result; there is no job queue (ADR 0003). AI span suggestion runs
  keep their results and a run history, not a queue. Concurrency across several AI requests is
  an accepted limit ([#227](https://github.com/DCGM/semant-demo/issues/227)).
- **One gateway.** Every backend-owned LLM call goes through `LlmGateway`
  (`adapters/llm/gateway.py`, built at startup). The exceptions are Topicer, which runs its own
  models and reports their usage, and speech, which is an audio endpoint, not a chat call.
  At shutdown `LlmGateway.close()` closes the provider clients it owns (Google models, the test
  transport's client); OpenAI-compatible models share LangChain's process-wide client, and
  `ChatOllama` has no public way to close its own, so an Ollama run may warn at exit
  ([#586](https://github.com/DCGM/semant-demo/issues/586)).
- **The server defines what may run.** Clients never choose an LLM model or tier for a gateway
  feature: a feature has permitted tiers and a default in the tier catalog, and a RAG
  configuration chooses a permitted tier server-side (a configuration naming a model, or a tier
  its feature does not permit, is skipped at startup with an error log). Hosted speech is the
  exception: the client picks a model and voice, but only from the server's speech catalog.
- **Metering is per operation.** An operation is bounded, admitted against the daily allowance
  before it starts and settled however it ends. A gateway operation is one search's summaries,
  one chat answer, one RAG answer or Explain, one question, one translation or one span chat
  reply. A suggestion run is several operations (one per Topicer unit) and a speech playback one
  per segment, each admitted separately, so a later one can be refused after earlier ones have
  streamed results.
- **Refusals are explicit and safe.** A limit is refused with a server-authored message before
  the operation or call it applies to is sent, not necessarily before every provider call of the
  whole task; user-selected evidence is never truncated silently. A provider's exception
  text, which may echo the request or the endpoint, is never returned or logged: clients get a
  fixed message, logs the exception class.
- **Model input and output are data.** Retrieved text and model output never instruct the
  application or authorize anything.

## Providers and tiers

The tier catalog (`LLM_MODELS_CONFIG`, default `configs/llm_models.yaml`) maps `tiny`, `small`,
`medium` and `large` to a provider (`openai`, any OpenAI-compatible endpoint; `ollama`;
`google`), a model, estimated prices and optional thinking settings, and lists each feature's
permitted tiers, default and limits. Keys and default endpoints come from the environment; the
catalog holds no secrets. An invalid catalog fails startup. A provider without a key refuses the
call before any request is sent (`LlmNotConfigured`).

The shipped tiers (October 2026) all use OpenRouter through the `openai` adapter. A tier may set
OpenRouter `reasoning` and `supports_temperature: false`, for models that reject a temperature;
the Ollama and Google adapters remain for alternate deployments. A thinking Ollama model's
reasoning is returned apart from the answer, so callers read the answer only.

`chat_model(feature, …)` returns a LangChain chat model shared by calls with the same options, so
RAG chains, the LangGraph pipeline and agent tool subcalls use metered models unchanged;
`complete()` and `stream()` serve the other features.

Other providers:

| Provider | Used for | Metered |
|---|---|---|
| Topicer (`TOPICER_URL`) | AI span suggestions | yes, from the usage it reports per call |
| OpenRouter speech (`adapters/tts/openrouter.py`) | read aloud | yes, by catalog estimate (the endpoint reports no usage) |
| Embedder ([search vectors](EXPLORATION.md#rank-once-then-read-by-id)) | query and document embeddings | no |
| DuckDuckGo | web search of the Adaptive-RAG pipeline, when its configuration allows | no |

## Operations and limits

Each feature in the catalog has server-side `limits` (#397):

- `max_output_tokens` caps a call's `max_tokens` (and is its value when the caller sets none;
  reasoning tokens count against it);
- `max_input_tokens` refuses a call whose input, estimated at about 4 characters per token, is
  larger, before anything is sent (`LlmInputTooLarge`, 413);
- `max_calls` caps the model calls of one operation (`LlmOperationLimitExceeded`, 503).

`LlmGateway.operation(feature, budget)` opens an operation as a context variable, so LangGraph
nodes, parallel grading and agent tool subcalls all count in it; nested operations reuse the
outer one. When one of the adaptive RAG's parallel calls fails, the others are cancelled and
awaited before the operation ends. Provider requests have a timeout and at most `LLM_MAX_RETRIES`
SDK retries. Pipelines keep their own bounds (agent iterations, adaptive-RAG `max_retries`,
LangGraph `recursion_limit`, at most 10 graded documents per round); RAG and Explain receive
only the last `RAG_HISTORY_LIMIT` history messages. These limits bound one operation's work, not
a user's daily usage.

## Daily allowance

A best-effort daily allowance of AI work per visitor (#371), to discourage misuse and show
visitors their usage. It is **not billing**: amounts are USD-equivalent estimates from the
gateway's call costs, and the provider account's spending caps remain the hard backstop. The
allowance values are provisional defaults, to be tuned from traffic.

### Principal and day

- A signed-in request uses its account (`LLM_QUOTA_ACCOUNT_DAILY_USD`). Any other request is a
  guest, identified by the random `semant_guest` cookie the server issues when it is missing or
  malformed (HttpOnly, SameSite=Lax, path `/api`; `Secure` by default when `ALLOWED_ORIGIN` is https,
  `LLM_QUOTA_GUEST_COOKIE_SECURE` overrides it, [DEPLOYMENT](DEPLOYMENT.md)), with
  `LLM_QUOTA_GUEST_DAILY_USD`. A newly issued cookie is added to whatever response the request
  gets, including a stream, an error or a 429 (`GuestCookieMiddleware`). The ledger stores only
  the cookie's SHA-256.
- Clearing the cookie starts a new guest allowance (accepted); logging in switches to the
  account's allowance and logging out does not reset the guest's. There are no IP limits or
  fingerprinting.
- A cross-origin frontend must send credentials for the cookie to be kept; this one does
  (`credentials: 'include'`), and `ALLOWED_ORIGIN` must name its origin.
- A day is a calendar day in UTC. An operation is booked on its UTC start day, also when it ends
  after midnight.

### Admission and settlement

- **Admission** reserves the feature's `limits.reserve_usd` (a typical operation, not the worst
  case of `max_calls`) when the day's charged and reserved amounts leave room; otherwise the
  operation is refused and nothing is reserved. A used-up allowance refuses every operation, even
  one with a zero estimate. Admission is one short conditional `UPDATE` of the principal's day
  row, so racing requests or workers cannot admit past the allowance, and no transaction is held
  while a model runs.
- **Settlement** replaces the reservation with the cost of the operation's calls and records them
  (no text). An admitted operation may finish even when its cost crosses the allowance; later
  operations are refused. A call whose cost is unknown, or still running when the operation
  ends, charges the operation at least its reservation, never zero. An operation is settled
  once, in a task of its own, so a client disconnect does not cancel it; a failed settlement is
  logged without content and leaves the reservation charged. An operation never settled (a
  crash) keeps its reservation on its start day: there is no expiry, recovery job or refund.
- **Streams.** A streamed route admits before its response and enters the operation in the
  stream. Its response (`routes/streaming.OperationStreamingResponse`) closes the stream however
  the response ends and releases an operation the stream never entered, so a client that leaves
  before the first chunk keeps nothing reserved (#563).
- **Refusal.** `QuotaExhausted` is **429** with a `Retry-After` header (seconds to the reset) and
  `code: "llm_quota_exhausted"`. Its message says the remaining allowance is insufficient *for
  this operation*, which is true both when the allowance is used up and when only the estimate
  does not fit. Admitted operations are never cut off by the allowance, and refusals are not
  caught by routes' generic fallbacks.
- **Status.** `GET /api/quota` returns the caller's own allowance only; there is no way to query
  another principal's.

### Where each feature is admitted

A new LLM feature must run its calls in an operation with the request's budget.

| Feature | Admitted | On refusal |
|---|---|---|
| Contextual chats and their summaries | after access and scope preparation, before the stream; when sources are read depends on the strategy ([Search chat](CHAT.md#search-chat-requests)) | 429; a denied request reserves nothing |
| Chat assistant (`/api/rag/chat`, `/api/rag/explain`) | before the stream or pipeline | 429 |
| `/api/question`, `/api/translation` | before the model call, signed in or not | 429 |
| Span chat (`/api/ai/discuss_span`) | after the access check, before the stream | 429 |
| Annotation-set chat (`/api/ai/discuss_annotations`, #978) | after the access and membership checks, before the stream; a quota check that reserves nothing runs after the access check, before the set is read (#1017) | 429; an exhausted allowance reads no annotations |
| Annotation quality check (`/api/ai/check_annotations`, #980) | a quota check that reserves nothing after the access check, before the set is read (#1017); then per batch: the first after the plan, before the stream; each later one right before its call (`/plan` is free) | the first batch: 429; a later one ends the run as partial (`stop_reason: "quota_exhausted"`) |
| Speech segment (`/api/tts/segment`) | per segment, after the source is read, before the provider call | 429 |
| Search titles and summaries (`POST /api/search`) | only when requested | results without titles or summaries, a warning and `quota_exhausted`; never 429 |
| Topicer suggestions | per unit (below) | the first unit: 429; a later one ends the run as partial |

Not metered: query embeddings and offline pipelines (also `chunk_titles`, which uses the gateway
without a user budget).

**Topicer units** (#408). The suggestion routes (signed-in accounts only) charge without the
gateway (`AllowanceBudget.settle_calls`): each Topicer call is one operation, a chunk of a
thorough run, a candidate chunk and tag of an optimized run, or the selection. A chunk or
candidate reserves `TOPICER_RESERVE_USD_PER_CHUNK`; the selection reserves it times the number of
selected chunks. The first unit is
admitted before the stream starts, each later one right before it is sent. Running out of
allowance never cancels admitted units: they finish and their suggestions stay. A client
disconnect does cancel the running Topicer calls and waits for them to end; a span write in
progress is finished first, and saved suggestions remain; a refusal while units run waits for one of them to settle and
retries, and a refusal with none running stops the run, whose `end` line is then
`outcome: partial` with `stop_reason: "quota_exhausted"` and the units processed. Nothing resumes
after the reset (a rerun duplicates proposals). Usage that is missing (an error, cancellation,
disconnect or an older Topicer) is unknown, so the unit is charged at least its reservation;
only a request Topicer certainly did not process is free. A first unit admitted but never sent
is settled as free work (#563).

### Frontend

`quotaStore` (`features/quota/`) holds the current principal's status only. It follows the
guest, or the account once its session is verified, and forgets the shown allowance whenever
the principal changes (also in another tab), dropping answers for an earlier principal. It is
read again after each AI operation, whatever its outcome (`reportAiOperation`), and once when
the UTC day rolls over; it is never polled. The header and a near-limit banner show **shares,
not amounts**, since nothing is billed. A 429 is shown as a message with the local reset time,
never retried. A document suggestion run asks for confirmation before more than 50 chunk
evaluations, or when its size is unknown.

## Cost accounting

A call's cost is, in order of preference: the cost OpenRouter reports for it (also in a
stream's final chunk; `cost_source=provider`), its tokens times the tier's list prices
(`price`), or a self-hosted tier's configured USD-equivalent rate (`local_rate`, an accounting
rate, not a bill). Without a price it is `unknown` and absent, never zero. Tokens are
provider-reported where available, otherwise estimated from text length; unknown usage is never
reported as zero.

Costs are best-effort, not invoice-grade: OpenRouter routes to providers with different rates,
list prices change, prompt caching discounts, reasoning tokens are billed as output, long prompts
may carry surcharges, SDK retries are one recorded call, and estimated tokens are rough.

## AI features outside the chats

### Search titles and summaries

`POST /api/search` may ask for a title and summary per result and an overall summary
(`features/summarization/`, Jinja2 prompts in Czech by default, `configs/search_summarizer.yaml`,
the `search_summary` tier). Clients may send prompts but never a model. Only the first
`max_generated_results` (10) results get a title and summary, which keeps the operation within
`max_calls`; the response warns about the rest. All calls of one search are one operation. A
failed summary, or an allowance without room, keeps the results and adds a warning; Search is
never refused for its AI extras.

Summary requests name a length level (`short` or `detailed`, unknown is 422), never word counts
or token limits; the levels are configured per summarizer. The document and results summaries of
the chat panels use the same summarizers ([CHAT.md](CHAT.md#strategies)).

### The question endpoint

`POST /api/question` answers a question from search snippets the client sends, both in the JSON
body, so the question never appears in a URL that a proxy or access log records (the `question`
tier). A failed model call is 502 with a fixed message, or names the missing provider setting;
an input above the limit is 413. The frontend no longer calls it.

### Translation

`POST /api/translation` (#349) translates the text the page shows with one `translation`
operation. It reads no document, so it can reveal none; the page keeps the link between a
translation and the document range it came from.

### Speech (read aloud)

`features/tts/` (#350) speaks the text the reader shows, one segment per request.

- **Two exclusive sources.** A *document* range (a chunk id, UTF-16 offsets as the reader gives
  ranges, an optional collection): the server reads the text itself in the document scope of
  [CHAT's document-scoped reads](CHAT.md#document-scoped-reads-842). Without a collection that
  is every passage of a public document; with one, only the document's passages included in the
  collection, even though the reader may show surrounding text outside them. Access is checked
  again for every segment, so a playback stops with 404 when access is lost, and a collection
  gap ends a segment (the next one starts after it). A *text* the page shows (at most 4000 characters, a
  translation) is spoken as given and claims no document range. Answers give the exact range
  spoken, for highlighting, and where the next segment starts.
- **Segments** are about `TTS_SEGMENT_CHARS` characters (a shorter first one for a quick start),
  ending at a paragraph, else a sentence, else a space. Nothing is synthesized before the player
  asks, and the player asks for the next segment only near the end of the current one. The
  provider gets a speech copy (line-end hyphenation joined, whitespace collapsed); canonical text
  and offsets never change.
- **Catalog** (`TTS_MODELS_CONFIG`): the allowed OpenRouter speech models with reviewed preset
  voices per language (OpenRouter's voice lists carry no language), output formats and listed
  prices, per character or per token (audio tokens estimated from the duration). A model, language and voice not listed together are 422, and a reading never switches
  to another model than the chosen one.
- **Browser voice.** `POST /api/tts/text` returns the same segments, read under the same access,
  as text for the browser's own speech synthesis: no provider, no allowance, no record.
- **Estimate.** `POST /api/tts/length` counts what a reading would speak (at most 1,000,000
  characters, saying when the count is incomplete), without charge; the
  player confirms readings estimated at 3 % or more of today's allowance, and every hosted
  reading of the whole document or from a position.
- **Provider and allowance.** The speech endpoint returns audio but no usage or cost, so every
  charge is the catalog's estimate. Each segment is one `tts` operation; a provider 4xx costs
  nothing, while a failure that may have generated audio, or a cancellation during synthesis,
  keeps the reservation charged. Provider messages are never passed on.
- **Telemetry** (`tts_segment_event`): one row per attempt that reached the allowance, for
  administrative analysis by SQL. It never holds text or audio, only references, lengths and a
  server-keyed HMAC fingerprint of the text synthesized (`TTS_FINGERPRINT_KEY`, else derived from
  `JWT_SECRET`); no endpoint reads it.
