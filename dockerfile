FROM python:3.13-slim

WORKDIR /app

# Install curl for uv
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && curl -LsSf https://astral.sh/uv/install.sh | sh

# Ensure uv is in PATH
ENV PATH="/root/.local/bin:${PATH}"

# Copy dependency files first (for caching)
COPY pyproject.toml uv.lock* ./

# Create venv and sync dependencies
RUN uv venv .venv && uv sync --frozen

# Copy the rest of the project
COPY . .

# Use venv by default
ENV PATH="/app/.venv/bin:${PATH}"

EXPOSE 5000

# Service is chosen at runtime by CMD
CMD ["uv", "run", "python", "web_app.py"]
