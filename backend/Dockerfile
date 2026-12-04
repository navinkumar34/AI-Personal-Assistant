FROM python:3.12-slim

WORKDIR /app

# System deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install UV
RUN pip install uv

# Install CPU-only torch first to avoid downloading CUDA packages (2GB+)
# This pins torch before uv sync so uv reuses the already-installed wheel
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu

# Copy dependency files
COPY pyproject.toml uv.lock ./

# Install remaining dependencies (uv will reuse the torch already installed by pip)
RUN uv sync --frozen --no-dev --no-install-project

# Copy application code
COPY app/ ./app/
COPY init_db.py ./

# Install the project itself
RUN uv sync --frozen --no-dev

# Create data directory
RUN mkdir -p data/uploads

# Expose port
EXPOSE 8000

# Initialise DB then start server
CMD ["sh", "-c", "uv run python init_db.py && uv run uvicorn app.main:app --host 0.0.0.0 --port 8000"]
