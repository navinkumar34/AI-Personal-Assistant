# AI Personal Assistant

> Autonomous productivity powered by LangGraph

AI Personal Assistant understands a plain-English request, breaks it into steps, hands each step to a specialist agent, and returns one combined answer. It researches the web, manages tasks, schedules calendar events (with conflict detection) and answers questions from your own uploaded documents.

**Stack:** React 19 + Vite + Tailwind · FastAPI · LangGraph · SQLite · Qdrant · OpenRouter (LLM)

---

## Table of contents

1. [Status](#status)
2. [Features](#features)
3. [Architecture](#architecture)
4. [How a request is handled](#how-a-request-is-handled)
5. [Agents](#agents)
6. [Technology stack](#technology-stack)
7. [Repository structure](#repository-structure)
8. [Getting started](#getting-started)
9. [Configuration](#configuration)
10. [API reference](#api-reference)
11. [RAG and document processing](#rag-and-document-processing)
12. [Durable workflows](#durable-workflows)
13. [Reliability and observability](#reliability-and-observability)
14. [Testing](#testing)
15. [Example prompts](#example-prompts)
16. [Current limitations](#current-limitations)
17. [Future enhancements](#future-enhancements)
18. [Troubleshooting](#troubleshooting)

---

## Status

| Area | State |
|---|---|
| Multi-agent orchestration (LangGraph) | Done – orchestrator plans steps, runs specialists in order, composes the final answer |
| Research agent | Done – DuckDuckGo search, answers with numbered sources |
| Task Manager agent | Done – create (single or list), list, complete, update, delete; due dates, priorities, sorting |
| Calendar agent | Done – create, list, reschedule, delete, conflict detection; **persistent** database storage |
| Knowledge (RAG) agent | Done – upload, chunk, embed, retrieve, answer with source filenames |
| Persistent workflow checkpoints | Done – SQLite checkpointer, one thread per conversation |
| Web UI | Done – Chat, Tasks, Documents and Calendar tabs |
| Docker Compose deployment | Done – frontend, backend, Qdrant, Redis |
| Automated tests | Done – 72 offline tests (no API key, database or network needed) |

---

## Features

- **Natural-language task management** – "Create a high priority task called *Write report* due tomorrow", "Show me all my pending tasks, sorted by priority", `Mark "Write report" as completed`.
- **Natural-language calendar** – "Schedule a meeting called *Design review* tomorrow from 2:00 PM to 3:00 PM", "Show me my upcoming events for the next 7 days", "Reschedule my *Design review* meeting to 4:00 PM tomorrow". Overlapping events are detected and reported, never double-booked.
- **Multi-step requests** – one message can combine research, tasks and calendar actions. Each specialist receives only its own part of the request.
- **Document Q&A** – upload PDF, TXT or Markdown files and ask questions. Answers cite the source file; if the documents don't contain the answer, the assistant says so instead of guessing.
- **Web research** – current information from DuckDuckGo with source links.
- **Persistent data** – tasks, calendar events, conversations and document records live in SQLite and survive restarts. Workflow checkpoints are stored separately.
- **Timezone-aware** – "today", "tomorrow" and "4 PM" are resolved in your configured timezone (`APP_TIMEZONE`).
- **Honest failures** – if a search, database call or model request fails, the reply says so.

---

# Architecture

## 1. System architecture

```mermaid
flowchart LR
    U([User]) --> WEB["React app<br/>Chat, Tasks, Documents,<br/>Calendar tabs"]
    WEB -->|"/api via nginx or Vite proxy"| API

    subgraph BE["FastAPI backend"]
        API["Middleware: CORS, request logging,<br/>correlation IDs<br/>Routers: chat, tasks, documents, calendar,<br/>workflow status, stream, health, metrics"]
    end

    subgraph LG["LangGraph workflow"]
        ORCH["Orchestrator"]
        RES["Research agent"]
        TASK["Task Manager agent"]
        KNOW["Knowledge agent"]
        CAL["Calendar agent"]
        ORCH <--> RES
        ORCH <--> TASK
        ORCH <--> KNOW
        ORCH <--> CAL
    end

    API -->|"chat messages"| ORCH

    subgraph DATA["Persistence"]
        SQL[("SQLite app.db<br/>conversations, messages, tasks,<br/>calendar_events, documents")]
        CP[("SQLite checkpoints.db<br/>workflow state")]
        QD[("Qdrant<br/>document vectors")]
    end

    subgraph EXT["External services"]
        DDG["DuckDuckGo<br/>web search"]
        LLM["OpenRouter<br/>LLM"]
    end

    API -->|"tasks, calendar,<br/>documents, history"| SQL
    API -->|"document upload,<br/>search"| QD
    LG -->|"checkpoints"| CP
    TASK --> SQL
    CAL --> SQL
    KNOW --> QD
    RES --> DDG
    ORCH --> LLM
    RES --> LLM
    KNOW --> LLM
    TASK -.->|"fallback only"| LLM
    CAL -.->|"fallback only"| LLM
    API -.->|"health check only"| REDIS[("Redis")]
```

Notes on the diagram:

- The **Tasks**, **Calendar** and **Documents** tabs call their REST routes directly. Only the **Chat** tab goes through the LangGraph workflow.
- The Task Manager and Calendar agents parse requests with deterministic rules. They call the LLM only when the rules cannot understand a request.
- Redis is started by Docker Compose and reported by `/health`. No feature stores data in it.

## 2. LangGraph workflow

Every user message runs through one loop. The Orchestrator builds a plan the first time it runs, then dispatches one plan step per visit until the plan is finished.

```mermaid
flowchart TD
    START([User message]) --> O["Orchestrator"]

    O -->|"first visit"| PLAN["Build plan<br/>list of agent + instruction steps"]
    PLAN --> NEXT
    O -->|"later visits"| NEXT{"Next step in plan?"}

    NEXT -->|"research"| R["Research agent"]
    NEXT -->|"task_manager"| T["Task Manager agent"]
    NEXT -->|"knowledge"| K["Knowledge agent"]
    NEXT -->|"calendar"| C["Calendar agent"]
    NEXT -->|"no steps left"| FINAL["Compose final answer"]

    R -->|"result"| O
    T -->|"result"| O
    K -->|"result"| O
    C -->|"result"| O

    FINAL --> DONE([Reply to user])

    O -. "state checkpointed" .-> CP[("checkpoints.db")]
```

**Shared `AgentState`** carries the conversation messages, the original request, the plan and its progress (`plan`, `plan_index`, `current_instruction`), each agent's result (`agent_results`), structured outputs (created tasks, calendar events, search results, retrieved documents), step counters and errors. The step limit is 8 specialist steps per request.

## 3. Planning

The Orchestrator plans with rules first because rules are fast, repeatable and split a multi-part message cleanly. The LLM is consulted only for ambiguous requests.

```mermaid
flowchart TD
    REQ["User request"] --> SPLIT["Split into paragraphs, sentences<br/>and clauses<br/>numbered lists stay with their heading"]
    SPLIT --> DETECT["Detect the agent for each clause<br/>calendar, task, document or research cues"]
    DETECT --> MERGE["Merge neighbouring clauses for the same agent<br/>keep different actions as separate steps"]
    MERGE --> ANY{"Any agent steps?"}

    ANY -->|"yes"| PLANOUT["Plan = ordered steps<br/>each with its own instruction"]
    ANY -->|"no"| SMALL{"Greeting or<br/>small talk?"}
    SMALL -->|"yes"| CHAT["No specialist<br/>answer in conversation"]
    SMALL -->|"no"| ASK["Ask the LLM to pick one specialist or end"]
    ASK --> PLANOUT
    ASK --> CHAT
```

Example – the request

> First, research the top 5 AI agent frameworks. Then create three tasks: 1. Study LangGraph 2. Study CrewAI 3. Build a small project. Schedule a 30-minute review meeting for tomorrow at 4:00 PM.

becomes three steps: `research`, `task_manager` (with the three list items) and `calendar`.

## 4. Multi-agent request sequence

```mermaid
sequenceDiagram
    actor User
    participant UI as React Chat tab
    participant API as FastAPI /api/chat
    participant O as Orchestrator
    participant R as Research agent
    participant T as Task Manager agent
    participant C as Calendar agent
    participant DB as SQLite

    User->>UI: One message with research, tasks and a meeting
    UI->>API: POST /api/chat
    API->>O: Run workflow (thread conv-N)
    O->>O: Build plan: research, task_manager, calendar
    O->>R: Step 1 instruction
    R-->>O: Researched answer with sources
    O->>T: Step 2 instruction
    T->>DB: Insert tasks
    T-->>O: Created tasks with IDs
    O->>C: Step 3 instruction
    C->>DB: Check conflicts, insert event
    C-->>O: Scheduled event, or the conflict found
    O->>O: Compose final answer
    O-->>API: Sections for each agent plus summary
    API->>DB: Save conversation messages
    API-->>UI: Reply
    UI-->>User: Combined response
```

When only one specialist runs, its answer is returned as written. When several run, the reply shows each agent's real output followed by a short summary.

## 5. Calendar flows

The Calendar tab and the chat assistant share the same `CalendarStore`, so an event created in either place appears in both.

```mermaid
sequenceDiagram
    actor User
    participant UI as Calendar tab
    participant API as FastAPI /api/calendar
    participant Chat as Chat tab + Calendar agent
    participant Store as CalendarStore
    participant DB as SQLite calendar_events

    rect rgb(240, 245, 255)
    Note over User,DB: Path A - form in the Calendar tab
    User->>UI: Fill in the new event form
    UI->>API: POST /api/calendar
    API->>Store: create_event
    Store->>DB: Look for overlapping events
    alt overlap found
        Store-->>API: Conflict error
        API-->>UI: 409 with the conflicting events
    else free slot
        Store->>DB: Insert event
        Store-->>API: Saved event
        API-->>UI: 201 Created
    end
    end

    rect rgb(245, 255, 245)
    Note over User,DB: Path B - natural language in the Chat tab
    User->>Chat: Schedule a meeting tomorrow 3 PM
    Chat->>Chat: Parse title, date, time, duration
    Chat->>Store: create_event
    Store->>DB: Look for overlapping events
    Store-->>Chat: Saved event or conflict
    Chat-->>User: Confirmation or conflict explanation
    end
```

## 6. RAG pipeline

```mermaid
flowchart TD
    subgraph ING["Ingestion - Documents tab"]
        UP["Upload PDF, TXT or Markdown"] --> SAVE["Save file to data/uploads"]
        SAVE --> EXTRACT["Extract text<br/>Docling for PDF and Markdown,<br/>direct read for TXT"]
        EXTRACT --> SPLIT["RecursiveCharacterTextSplitter<br/>chunk size and overlap from config"]
        SPLIT --> EMB["Embed chunks<br/>all-MiniLM-L6-v2, 384 dimensions"]
        EMB --> QD[("Qdrant collection<br/>payload: user_id, source_file, text")]
        SPLIT --> REC[("SQLite documents table<br/>filename, size, chunk count")]
    end

    subgraph QA["Question answering - Chat tab"]
        Q["Question"] --> K["Knowledge agent"]
        K --> QE["Embed the question"]
        QE --> SEARCH["Cosine similarity search<br/>filtered to this user<br/>top 6 chunks, top 12 for summaries"]
        QD --> SEARCH
        SEARCH --> HAVE{"Chunks found?"}
        HAVE -->|"no"| NONE["Reply: nothing relevant found"]
        HAVE -->|"yes"| CTX["Build prompt from excerpts<br/>with source filenames"]
        CTX --> LLM["LLM answers only from the excerpts"]
        LLM --> ANS["Answer with source filenames,<br/>or: could not find that in your documents"]
    end
```

## 7. Data model

```mermaid
erDiagram
    USERS ||--o{ CONVERSATIONS : has
    USERS ||--o{ TASKS : owns
    USERS ||--o{ DOCUMENTS : uploads
    USERS ||--o{ CALENDAR_EVENTS : owns
    CONVERSATIONS ||--o{ MESSAGES : contains

    USERS {
        int id PK
        string email
        string name
    }
    CONVERSATIONS {
        int id PK
        int user_id FK
        string title
    }
    MESSAGES {
        int id PK
        int conversation_id FK
        string role
        text content
        json extra_metadata
    }
    TASKS {
        int id PK
        int user_id FK
        string title
        text description
        enum status "todo, in_progress, completed, cancelled"
        enum priority "low, medium, high, urgent"
        datetime due_date
        datetime completed_at
    }
    CALENDAR_EVENTS {
        int id PK
        int user_id FK
        string title
        text description
        datetime start_at
        datetime end_at
        json attendees
    }
    DOCUMENTS {
        int id PK
        int user_id FK
        string filename
        string file_path
        string file_type
        int chunk_count
    }
```

LangGraph workflow state is stored separately in `checkpoints.db`. Document vectors live in Qdrant.

---

## How a request is handled

1. The React Chat tab sends the message to `POST /api/chat` (new conversation) or `POST /api/chat/{id}/message` (follow-up).
2. FastAPI saves the user message and starts the LangGraph workflow on thread `conv-{id}`.
3. The Orchestrator builds a plan and runs each step through the matching specialist.
4. Each specialist reads or writes its data store (SQLite, Qdrant, web search) and records its result in the shared state.
5. The Orchestrator composes the final answer and FastAPI saves it as the assistant message.
6. The reply returns to the browser. Tasks and calendar changes made by chat show up in their tabs because they use the same database.

---

## Agents

| Agent | Responsibility | Data and tools |
|---|---|---|
| **Orchestrator** | Plans the steps, dispatches specialists, answers general conversation, composes the final reply | Rule-based planner; LLM for chat, summaries and ambiguous routing |
| **Research** | Finds and summarises external information | DuckDuckGo (three backends tried in turn); answers cite numbered sources with URLs |
| **Task Manager** | Create (one or many), list, complete, update, delete | SQLite `tasks`; understands priorities, due dates, status filters and sorting; finds tasks by title or `#id` |
| **Knowledge** | Answers from uploaded documents | Qdrant retrieval; answers only from retrieved excerpts and cites filenames |
| **Calendar** | Create, list, reschedule, delete events | SQLite `calendar_events`; overlap detection; date and time parsing in your timezone |

**Task Manager commands**

| You say | What happens |
|---|---|
| `Create a high priority task called "Write report" due tomorrow` | Task created with priority and due date |
| `Create these three tasks:` followed by a numbered list with optional `– High priority` suffixes | One task per list item |
| `Show me all my pending tasks, sorted by priority` | Open tasks (todo and in progress), urgent first |
| `Which tasks have I completed, and which are still pending?` | Two groups: Pending and Completed |
| `Mark "Write report" as completed` | Status set to completed, completion time stored |
| `Change the priority of "Write report" to urgent` | Priority updated |
| `Delete the task "Write report"` | Task removed |

**Calendar commands**

| You say | What happens |
|---|---|
| `Schedule a meeting called "Design review" tomorrow from 2:00 PM to 3:00 PM. Add the description "Review the mockups".` | Event created with description |
| `Schedule a 30-minute review meeting for tomorrow at 4:00 PM` | Title derived from the text, duration 30 minutes |
| `Show me my upcoming calendar events for the next 7 days` | Events grouped by day, in time order |
| `What's on my calendar tomorrow?` | Events for that day |
| `Reschedule my "Design review" meeting to 4:00 PM tomorrow` | Existing event moved, not duplicated |
| `Cancel my "Design review" meeting` | Event deleted |
| A time that overlaps an existing event | Event is not created; the conflicting event is named |

If a required detail is missing (for example no time), the agent asks for it instead of guessing.

---

## Technology stack

| Layer | Technology | Purpose |
|---|---|---|
| Backend language | Python 3.12+ | Application and agent logic |
| API | FastAPI, Uvicorn | REST API, SSE stream endpoint |
| Orchestration | LangGraph + SQLite checkpointer | Stateful multi-agent workflow |
| LLM tooling | LangChain (`langchain-openai`) | Model access through OpenRouter |
| Relational database | SQLite via SQLAlchemy (async, aiosqlite) | Tasks, calendar, conversations, documents |
| Vector database | Qdrant | Document embeddings and similarity search |
| Embeddings | Sentence Transformers `all-MiniLM-L6-v2` | 384-dimension text vectors (CPU) |
| Document processing | Docling, pypdf, LangChain text splitters | PDF and Markdown extraction, chunking |
| Web search | `ddgs` (DuckDuckGo) | Research agent |
| Health checks | Redis client | `/health` reports Redis status |
| Frontend | React 19, TypeScript, Vite 8 | User interface |
| Styling and data | Tailwind CSS 4, TanStack Query, Axios | UI and API calls |
| Packaging | UV (Python), npm (frontend), Docker Compose | Dependencies and local deployment |

---

## Repository structure

```text
ai-personal-assistant/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI app, routers, middleware
│   │   ├── agents/
│   │   │   ├── base_agent.py        # LLM calls with retries, JSON helper
│   │   │   ├── orchestrator.py      # planning + final answer
│   │   │   ├── research.py
│   │   │   ├── task_manager.py
│   │   │   ├── knowledge.py
│   │   │   └── calendar.py
│   │   ├── api/
│   │   │   ├── routes/              # chat, tasks, documents, calendar, workflow, stream, health
│   │   │   ├── middleware/logging.py
│   │   │   └── schemas.py
│   │   ├── core/
│   │   │   ├── intents.py           # intent detection, request parsing, planner
│   │   │   ├── dateparse.py         # dates, times, durations
│   │   │   ├── clock.py             # timezone-aware "now"
│   │   │   ├── config.py, database.py, models.py, llm.py, logging.py
│   │   │   ├── embeddings.py, vector_store.py, document_processor.py
│   │   │   └── exceptions.py
│   │   ├── graph/
│   │   │   ├── state.py             # AgentState
│   │   │   ├── workflow.py          # StateGraph wiring
│   │   │   └── checkpointer.py      # SQLite checkpointer
│   │   └── integrations/
│   │       ├── tasks.py             # task database operations
│   │       ├── calendar.py          # calendar database operations
│   │       ├── search.py            # DuckDuckGo
│   │       └── rag.py               # ingest + retrieval
│   ├── tests/                       # offline test suite
│   ├── data/                        # app.db, checkpoints.db, uploads/
│   ├── init_db.py
│   ├── pyproject.toml, uv.lock
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── App.tsx                  # tab layout
│   │   ├── components/              # ChatPanel, TaskPanel, DocumentPanel, CalendarPanel
│   │   └── api/client.ts            # typed API client
│   ├── nginx.conf, Dockerfile
│   └── package.json, vite.config.ts
├── sample_RAG_documents/            # documents for trying the Knowledge agent
├── docker-compose.yaml
└── README.md
```

---

## Getting started

### Prerequisites

- Docker and Docker Compose (easiest), **or** Python 3.12+, [UV](https://docs.astral.sh/uv/), Node.js 20+ and a running Qdrant
- An [OpenRouter](https://openrouter.ai) API key

### Option A – Docker Compose

```bash
cd backend
cp .env.example .env        # then edit: set OPENROUTER_API_KEY, MODEL_NAME, APP_TIMEZONE
cd ..
docker compose up --build
```

| Service | URL |
|---|---|
| Web app | http://localhost |
| Backend API | http://localhost:8000 |
| Swagger UI | http://localhost:8000/docs |
| Qdrant dashboard | http://localhost:6333/dashboard |

The backend container creates the database tables on start. App data is kept in the `backend_data` volume and vectors in `qdrant_data`. `docker compose down` keeps them; `docker compose down -v` deletes them.

### Option B – Local development

```bash
# 1. Qdrant (and optional Redis for the health check)
docker run -d --name qdrant -p 6333:6333 qdrant/qdrant
docker run -d --name redis  -p 6379:6379 redis:7-alpine

# 2. Backend
cd backend
uv sync
cp .env.example .env        # set OPENROUTER_API_KEY, MODEL_NAME, APP_TIMEZONE
uv run python init_db.py
uv run uvicorn app.main:app --reload --port 8000

# 3. Frontend (new terminal)
cd frontend
npm install
npm run dev                 # http://localhost:5173, proxies /api to port 8000
```

Choose a capable model for `MODEL_NAME`. Very small models (for example 3B parameters) follow instructions poorly, which affects chat, summaries and document answers.

---

## Configuration

Set these in `backend/.env`.

| Variable | Default | Purpose |
|---|---|---|
| `OPENROUTER_API_KEY` | – (required) | OpenRouter credentials |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | LLM endpoint |
| `MODEL_NAME` | `meta-llama/llama-3.2-3b-instruct:free` | Model used by all agents |
| `LLM_MAX_TOKENS` | `2000` | Maximum length of a generated answer |
| `APP_TIMEZONE` | `UTC` | IANA timezone for "today", "tomorrow" and event times, e.g. `Asia/Kolkata` |
| `DATABASE_URL` | `sqlite+aiosqlite:///./data/app.db` | Application database; the checkpoint database is created beside it |
| `QDRANT_HOST`, `QDRANT_PORT` | `localhost`, `6333` | Vector database |
| `QDRANT_COLLECTION_NAME` | `personal_assistant_docs` | Collection for document chunks |
| `REDIS_URL` | `redis://localhost:6379` | Used by the `/health` check |
| `EMBEDDING_MODEL`, `EMBEDDING_DIMENSION` | `sentence-transformers/all-MiniLM-L6-v2`, `384` | Embedding model and its vector size |
| `CHUNK_SIZE`, `CHUNK_OVERLAP` | `800`, `120` | Document chunking (overlap must be smaller than size) |
| `SEARCH_TIMEOUT` | `10` | Seconds to wait for web search |
| `ENVIRONMENT`, `LOG_LEVEL`, `DEBUG` | `development`, `INFO`, `true` | Runtime mode and logging; `DEBUG=true` also prints SQL statements |

Keep `.env` out of version control.

---

## API reference

All routes are under `/api` unless noted. Interactive documentation with every request and response schema is at `/docs`. Routes accept an optional `user_id` query parameter (default `1`).

### Chat

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/chat` | Start a conversation; body `{"content": "...", "user_id": 1}` |
| `POST` | `/api/chat/{conversation_id}/message` | Send a follow-up message |
| `GET` | `/api/chat/{conversation_id}/history` | Full message history |
| `POST` | `/api/chat/{conversation_id}/feedback` | Approve or reject a paused workflow; body `{"feedback": "...", "approved": true}` |
| `GET` | `/api/stream/stream?message=...` | Server-Sent Events stream of agent progress |

### Tasks

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/tasks` | List tasks; optional `status` and `priority` filters |
| `POST` | `/api/tasks` | Create a task |
| `PUT` | `/api/tasks/{task_id}` | Update a task (setting `status` to `completed` stores the completion time) |
| `DELETE` | `/api/tasks/{task_id}` | Delete a task |

Statuses: `todo`, `in_progress`, `completed`, `cancelled`. Priorities: `low`, `medium`, `high`, `urgent`.

### Documents

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/documents/upload` | Upload and ingest a `.pdf`, `.txt`, `.md` or `.markdown` file |
| `GET` | `/api/documents` | List uploaded documents |
| `DELETE` | `/api/documents/{doc_id}` | Delete a document and its vectors |
| `POST` | `/api/documents/search` | Semantic search; body `{"query": "...", "top_k": 5}` |

### Calendar

| Method | Path | Purpose | Errors |
|---|---|---|---|
| `GET` | `/api/calendar?days=7` | Events from today through the next N days, in time order | – |
| `POST` | `/api/calendar` | Create an event | `409` overlap, `422` invalid input or past time |
| `GET` | `/api/calendar/{event_id}` | Get one event | `404` |
| `PUT` | `/api/calendar/{event_id}` | Reschedule or edit (all fields optional) | `404`, `409`, `422` |
| `DELETE` | `/api/calendar/{event_id}` | Delete an event | `404` |

Create request:

```json
{
  "title": "Design review",
  "date": "2026-12-05",
  "time": "14:00",
  "duration_minutes": 60,
  "description": "Review the mockups",
  "attendees": ["priya@example.com"]
}
```

Event response:

```json
{
  "id": "1",
  "title": "Design review",
  "date": "2026-12-05",
  "time": "14:00",
  "end_time": "15:00",
  "duration_minutes": 60,
  "description": "Review the mockups",
  "attendees": ["priya@example.com"],
  "created_at": "2026-12-04T06:00:00"
}
```

Date format is `YYYY-MM-DD`, time is 24-hour `HH:MM`, duration is 5–480 minutes. Times are in `APP_TIMEZONE`.

### Workflow, health and metrics

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/workflow/{run_id}/status` | Status of a recent workflow run (`running`, `paused`, `completed`, `error`) |
| `GET` | `/health` | Reports Qdrant and Redis status |
| `GET` | `/metrics` | Token usage totals |

---

## RAG and document processing

- **Supported files:** PDF, TXT, Markdown (`.md`, `.markdown`).
- **Extraction:** Docling for PDF and Markdown; TXT is read directly.
- **Chunking:** `RecursiveCharacterTextSplitter` with `CHUNK_SIZE` / `CHUNK_OVERLAP`.
- **Embeddings:** `all-MiniLM-L6-v2` (384 dimensions) on CPU.
- **Storage:** vectors and metadata (`user_id`, `source_file`, text) in Qdrant; a record per document in SQLite.
- **Retrieval:** cosine similarity, filtered to the current user. Top 6 chunks for questions, top 12 for summary-style requests.
- **Answering:** the LLM may use only the retrieved excerpts, cites the source filename, and replies "I couldn't find that in your uploaded documents." when the excerpts do not contain the answer.

Try it with the files in `sample_RAG_documents/`.

---

## Durable workflows

- Every conversation maps to a LangGraph thread (`conv-{conversation_id}`). The workflow state is checkpointed to `backend/data/checkpoints.db` through an async SQLite checkpointer, so follow-up messages continue the same conversation context.
- Each user message gets a fresh plan and resets per-request results while the message history is kept.
- Application records (tasks, events, conversations, documents) are stored in `backend/data/app.db`.
- The feedback endpoint (`POST /api/chat/{id}/feedback`) and the Approve / Reject buttons in the Chat tab are implemented for resuming a paused workflow.

---

## Reliability and observability

- **LLM retries:** each model call is retried up to three times with increasing delay, including when the provider returns an empty reply. Routing and data extraction run at temperature 0.
- **Search fallbacks:** DuckDuckGo is tried through three backends before the research agent reports the search as unavailable.
- **Failures are reported:** specialists return a clear message when a search, database call or model request fails; they never claim an action that did not happen.
- **Validation:** event times must be in the future, durations 5–480 minutes, and overlapping events are rejected with `409`.
- **Structured logs:** JSON-formatted application logs; every request is logged with a correlation ID, also returned in the `X-Correlation-ID` response header.
- **Planning logs:** each run logs the plan it built, for example `Plan for run ...: ['research', 'task_manager', 'calendar']`.
- **Token tracking:** prompt and completion tokens are totalled and exposed at `GET /metrics`.
- **Health:** `GET /health` reports Qdrant and Redis status.

---

## Testing

### Automated tests

```bash
cd backend
uv run pytest tests -q
```

The suite has 72 tests and needs no API key, database, Qdrant or network:

| File | Covers |
|---|---|
| `tests/test_rules.py` | Intent detection, date and time parsing, task and event extraction, request planning – including all 20 AI Personal Assistant test prompts |
| `tests/test_agents.py` | The orchestrator and all four agents end to end with a fake LLM and in-memory data: routing, task and calendar actions, conflicts, rescheduling, multi-agent workflows |

Integration scripts that use real services (set `OPENROUTER_API_KEY` and start Qdrant first):

```bash
uv run python test_config.py
uv run python test_llm.py
uv run python test_rag.py
uv run python test_workflow.py
```

Frontend checks:

```bash
cd frontend
npm run lint
npm run build
```

### Manual checklist

Run the 20 AI Personal Assistant prompts one at a time (tests 1–19), then test 20. For each, verify routing, execution, database persistence, the response shown in the UI, and that errors are reported. Upload a file from `sample_RAG_documents/` before the document tests (12–15).

---

## Example prompts

**Single agent**

- `Find the latest developments in artificial intelligence and give me a short summary.` → Research
- `Create a high priority task called "Write report" due tomorrow.` → Task Manager
- `Show me all my upcoming calendar events for the next 7 days.` → Calendar
- `What are the main challenges mentioned in my uploaded document?` → Knowledge

**Multi-agent**

1. Research → Tasks → Calendar
   ```
   Research the top 3 open-source vector databases and compare them. Then create a high priority task called "Evaluate Qdrant" due tomorrow, and schedule a 45-minute meeting called "Vector DB Decision" tomorrow at 3:00 PM.
   ```
2. Several actions on one agent, plus a second agent
   ```
   Create an urgent task called "Prepare demo slides". After that, show me all my pending tasks sorted by priority, and show my calendar events for the next 3 days.
   ```
3. Documents → Tasks → Calendar (upload a document first)
   ```
   Summarize the main objectives in my uploaded document. Then create a task called "Review project objectives" due tomorrow, and schedule a meeting called "Objectives Review" tomorrow at 11:00 AM.
   ```

---

## Current limitations

- Single-user setup: there is no login; every request uses `user_id=1` unless another value is passed.
- Uploads accept PDF, TXT and Markdown; DOCX is not supported yet.
- Calendar events are stored in the application database and are not synchronised with Google Calendar or any external provider.
- Chat reaches the specialists through request/response; the SSE endpoint exists but the web UI does not use it yet.
- The approval flow (feedback endpoint and Approve / Reject buttons) is in place, but no agent currently pauses to ask for approval.
- Retrieval uses vector similarity only.
- Task and calendar understanding is tuned for English phrasing.

---

## Future enhancements

- **Authentication and multi-user support** – sign-in, per-user data isolation, authorization on every route.
- **Google Calendar and Gmail integration** – OAuth, two-way calendar sync, email drafting and sending.
- **Approval gates** – agents pause for confirmation before destructive or high-impact actions (deleting tasks or events, sending email) using the existing feedback flow.
- **Streaming responses in the UI** – show each agent's progress live using the SSE endpoint.
- **Better retrieval** – hybrid keyword + vector search, reranking, and a relevance score threshold.
- **More document types** – DOCX and other formats.
- **Recurring events and reminders** – repeating schedules and notifications for due tasks.
- **Task and event editing from chat** – rename items, edit descriptions and attendees.
- **Workflow management API** – list checkpoints and resume runs by ID.
- **Redis-backed caching** – cache search results and workflow status using the Redis service that is already provisioned.
- **PostgreSQL option** – for multi-user deployments.
- **Multi-language requests** – intent and date parsing beyond English.
- **Evaluation dashboard** – task success rate, retrieval quality and latency over time.

---

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| Replies say the language model is unreachable, or chat answers are generic | Check `OPENROUTER_API_KEY` and `MODEL_NAME`; models are rate-limited, so retry or choose another model |
| "Tomorrow" is the wrong day or event times look shifted | Set `APP_TIMEZONE` (for example `Asia/Kolkata`) and restart the backend |
| Document questions say nothing relevant was found | Upload a document in the Documents tab first, and check that Qdrant is running (`GET /health`) |
| Research reports the search service is unavailable | DuckDuckGo may be rate-limiting or blocked on your network; try again later |
| `Cannot reach the backend` in the browser | Confirm FastAPI is running on port 8000 (dev) or that the `backend` container is up (Docker) |
| Calendar request returns a conflict | The slot overlaps an existing event; the reply names it. Pick another time or reschedule the existing event |
| Container cannot find Qdrant | Run with Docker Compose so `QDRANT_HOST=qdrant`, or set `QDRANT_HOST=localhost` for local development |
| To reset all data | Stop the app and delete `backend/data/app.db`, `backend/data/checkpoints.db` (or run `docker compose down -v`) |

---

## License

MIT
