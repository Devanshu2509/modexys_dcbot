FROM python:3.12-slim

WORKDIR /app

# Install curl for uv
RUN apt-get update && apt-get install -y \
    curl \
    wget \
    unzip \
    git \
    libnss3 \
    libxss1 \
    libasound2 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdbus-1-3 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libpango-1.0-0 \
    libxshmfence1 \
    fonts-liberation \
    libgtk-3-0 \
    libglib2.0-0 \
    xvfb \
    fonts-noto \
    fonts-noto-cjk \
    fonts-noto-color-emoji \
    fonts-noto-unhinted \
    fonts-dejavu \
    && rm -rf /var/lib/apt/lists/* \
    && curl -LsSf https://astral.sh/uv/install.sh | sh

# Ensure uv is in PATH
ENV PATH="/root/.local/bin:${PATH}"

# Copy dependency files first (for caching)
COPY pyproject.toml uv.lock* ./

# Create venv and sync dependencies
RUN uv venv myenv && uv sync --active --frozen

# Copy the rest of the project
COPY . .

RUN uv run pip install playwright==1.48.0 \
 && uv run playwright install chromium

# Use venv by default
ENV PATH="/app/myenv/bin:${PATH}"

EXPOSE 5000

# Service is chosen at runtime by CMD
CMD ["uv", "run", "python", "web_app.py"]
