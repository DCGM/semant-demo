# Quezio — semANT demo application

**Quezio** (working name: semANT demo) is a web application for researching digitised Czech
cultural-heritage texts. Historians, literary scholars and librarians use it to find relevant
passages in a large library corpus, by meaning as well as by exact words, even when historical
spelling, terminology or OCR errors defeat keyword search. They read each passage beside its page
scan, gather and annotate what they find in collections they can share, and ask AI models about
it, following each answer back to the passages it cites.

A public instance runs at <https://demo.semant.cz/>. Quezio is the main user-facing outcome of
the [semANT](https://semant.cz/) research project (see [Funding](#funding)). Why the project
exists and whom it serves: [VISION.md](docs/VISION.md). How the application's concepts and
research workflows fit together: [CONCEPTS.md](docs/CONCEPTS.md).

## What it offers

| Feature | What a user can do |
|---|---|
| **Search and Explore** | Text, vector or hybrid search over the corpus, as passages or as documents, with bibliographic and passage filters, and charts of what matched ([Explore](docs/EXPLORATION.md), [filters](docs/SEARCH_FILTERS.md)) |
| **Document reader** | Read a document's text beside its page scans, with line-level correspondence where available, translate a passage or have it read aloud ([document reader](docs/DOCUMENT_READER.md), [page layout](docs/PAGE_LAYOUT.md)) |
| **AI chats and summaries** | Ask questions about search results, a document, a collection or the public corpus, and follow answers back to their sources ([AI chats](docs/CHAT.md)) |
| **Collections** | Build a research workspace from whole documents or selected passages, with tags, annotations and attributes; upload private text documents and share the workspace with collaborators ([concepts](docs/CONCEPTS.md#collections-a-workspace-for-an-investigation), [text upload](docs/TEXT_UPLOAD.md)) |
| **Annotations** | Mark text spans with a collection's tags, review them in the collection's annotation workspace, describe them with attributes, and get AI tagging suggestions and a "discuss this span" chat |
| **Export** | Download a collection with its annotations, provenance and passages as a ZIP of JSON, or filtered annotations as CSV or JSON ([export format](docs/EXPORT_FORMAT.md)) |
| **Corpus overview** | Statistics of the public corpus |
| **MCP endpoint** | Let a personal AI client search and read the public corpus ([MCP](docs/MCP.md)) |
| **Feedback** | Send feedback from inside the application |

Public documents can be searched and read without an account; collections, annotations and the
collection-scoped AI tools need a login.

It is a FastAPI backend and a Vue/Quasar frontend over a Weaviate database (corpus, vectors,
annotations) and SQL (accounts, AI allowances and run history, attributes, saved filters), with
self-hosted embedding and suggestion services and configurable LLM providers. How the parts fit
together: [ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Documentation

The application's **About** page gives a brief feature overview and its **Help** is the user
manual ([its articles and authoring contract](docs/user/README.md)). In the main navigation,
**Document search** opens Explore. For more detail, start from the task in the table below;
each guide says what it covers in its first paragraph.

| I want to… | Read |
|---|---|
| Learn to use the application | [User manual](docs/user/getting-started.md): finding sources, collections, annotation, AI assistance and three research cookbooks; also available in **Help** |
| Understand the application and its research workflows | [Concepts](docs/CONCEPTS.md): source material, collections, annotations and how researchers work with them |
| Understand why the project exists and where it is going | [Vision](docs/VISION.md); the proposed [collection annotation and analysis workspace](docs/COLLECTION_ANNOTATION_WORKSPACE_VISION.md) |
| Run the application locally or run the tests | [Local development](docs/DEVELOPMENT.md#1-quick-start-the-seeded-local-application): prerequisites, `make setup`, the seeded application (`make dev-up`); no project data, GPU or credentials needed |
| Make a change and open a PR | [Contributing](CONTRIBUTING.md): the shared contract, checks and the [testing contract](CONTRIBUTING.md#4-testing-contract) |
| Review a PR, respond to feedback or re-review | [PR review policy](docs/PR_REVIEW.md): findings, verdicts, thread resolution and merge responsibilities |
| Choose, draft or refine an issue | [Issue workflow](docs/ISSUE_WORKFLOW.md); for users without technical knowledge, the [user-feedback guide](docs/USER_FEEDBACK_ISSUES.md) |
| Find my way around the code | [Architecture](docs/ARCHITECTURE.md): system overview, [repository layout](docs/ARCHITECTURE.md#repository-layout), [design principles](docs/ARCHITECTURE.md#design-principles), [feature map](docs/ARCHITECTURE.md#feature-map) to each feature's code, tests and contract; [decisions (ADRs)](docs/adr/README.md) |
| Work on Search, Explore or the AI chats | [Explore](docs/EXPLORATION.md), [search filters](docs/SEARCH_FILTERS.md), [AI chats](docs/CHAT.md), [right sidebar panels](docs/RIGHT_SIDEBAR.md), [AI services](docs/AI_SERVICES.md) (models, limits, daily allowance, speech) and [model configuration](semant_demo_backend/semant_demo/configs/llm_models.yaml) |
| Work on annotations, uploads or export | [Collections and annotations](docs/COLLECTIONS_AND_ANNOTATIONS.md), [text upload](docs/TEXT_UPLOAD.md), [export format](docs/EXPORT_FORMAT.md), [document reader](docs/DOCUMENT_READER.md), [page layout](docs/PAGE_LAYOUT.md) |
| Change the UI | [UI guidelines](docs/UI_GUIDELINES.md) and their [change checklist](docs/UI_GUIDELINES.md#ui-change-checklist) |
| Understand stored data | [Database](docs/DATABASE.md): Weaviate collections and SQL tables |
| Deploy or configure | [Compose stacks, CI/CD, previews](deploy/README.md); [configuration reference and standalone setup](docs/DEPLOYMENT.md); [observability](docs/OBSERVABILITY.md) |
| Import, inspect or repair data | [Ingestion runbook](docs/INGESTION_RUNBOOK.md) for appending data; [data maintenance](docs/DATA_MAINTENANCE.md) for every command (read its safety rules first) |
| Measure performance or relevance | [DB benchmark](docs/DB_BENCHMARK.md), [search relevance benchmark](docs/SEARCH_BENCHMARK.md) |
| Find known limitations | the guide of the affected feature ([feature map](docs/ARCHITECTURE.md#feature-map)) and the open [GitHub issues](https://github.com/DCGM/semant-demo/issues) |
| Find a past plan, audit or run record | [Archive](docs/archive/README.md); dated audits stay as they were written |

Agents start from [AGENTS.md](AGENTS.md), which routes through [CONTRIBUTING.md](CONTRIBUTING.md).

## Contributing and feedback

Branch from the latest `origin/main`, keep the change focused, include tests and documentation,
and open a pull request into protected `main` ([CONTRIBUTING.md](CONTRIBUTING.md)).

Librarians, researchers and annotators can report problems or suggest improvements without
technical knowledge: begin the GitHub issue title with `[User draft]` and see the
[user-feedback issue guide](docs/USER_FEEDBACK_ISSUES.md) for what helps developers understand a
request.

## Funding

Quezio is an output of the project semANT – Sémantický průzkumník textového kulturního dědictví
(Semantic Explorer of Textual Cultural Heritage; ID: DH23P03OVV060), funded by the Ministry of
Culture of the Czech Republic from the research programme NAKI III. The project consortium is
Brno University of Technology (coordinator), the Moravian Library in Brno and Masaryk University.
More info at <https://semant.cz/>.

## License

Released under the [BSD 3-Clause License](LICENSE).
Copyright (c) 2025-2026, Brno University of Technology and the semANT demo contributors.
