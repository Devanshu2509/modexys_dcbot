# ===== Stage 1: Build dependencies =====
FROM python:3.13-slim AS builder

WORKDIR /app

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copy all project files to builder
COPY . .

# Install dependencies into a temp folder
RUN pip install --no-cache-dir --prefix=/install -r new_req.txt


# ===== Stage 2: Runtime image =====
FROM python:3.13-slim

WORKDIR /app

# Copy installed dependencies from builder stage
COPY --from=builder /install /usr/local

# Copy all project files to /app in runtime container
COPY . .

# Expose port if needed
EXPOSE 5000

# Run the Python service
CMD ["python", "start_services.py"]
