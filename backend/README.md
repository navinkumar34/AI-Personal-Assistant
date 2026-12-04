# AI Personal Assistant - Backend

## Overview

Python backend for the AI-powered personal assistant built with LangGraph, featuring multi-agent orchestration, durable workflows, and RAG pipeline (local Qdrant required).

## Tech Stack

- **Framework**: LangGraph (agent orchestration)
- **Language**: Python 3.12+
- **Package Manager**: UV
- **Vector Database**: Qdrant
- **LLM Provider**: OpenRouter

## Project Structure

```
backend/
├── app/
│   ├── agents/          # Specialized AI agents
│   ├── api/             # FastAPI endpoints
│   ├── core/            # Core utilities & config
│   ├── graph/           # LangGraph workflows
│   └── integrations/    # External API connectors
├── data/                # Local data storage
├── .env.example         # Environment template
├── pyproject.toml       # Dependencies & config
└── uv.lock             # Lock file
```

## Setup

### Prerequisites

- Python 3.12+
- UV package manager

### Installation

1. Install UV (if not already installed):
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

2. Create virtual environment and install dependencies:
```bash
cd backend
uv sync
```

3. Set up environment variables:
```bash
cp .env.example .env
# Edit .env with your API keys
```

### Environment Variables

Create a `.env` file with:

```env
# OpenRouter API
OPENROUTER_API_KEY=your_key_here

# Qdrant Configuration
QDRANT_HOST=localhost
QDRANT_PORT=6333

# Application Settings
ENVIRONMENT=development
LOG_LEVEL=INFO
```

## Running the Application

Initialize the SQLite tables and development user before the first run:

```bash
python init_db.py
```


```bash
# Activate virtual environment
source .venv/bin/activate  # Unix
# or
.venv\Scripts\activate     # Windows

# Run the application
python init_db.py
uvicorn app.main:app --reload
```

## Development

### Code Quality

```bash
# Format code
uv run ruff format .

# Lint
uv run ruff check .

# Type checking
uv run mypy .
```

### Testing

```bash
# Run tests
uv run pytest

# With coverage
uv run pytest --cov=app
```

## Features

- ✅ Multi-agent orchestration with LangGraph
- ✅ Durable workflows with checkpointing
- ✅ Production-grade RAG pipeline
- ✅ External API integrations
- ✅ Persistent storage
- ✅ Error handling & retries
- ✅ Observability & logging
- ✅ Token usage tracking

## License

MIT
