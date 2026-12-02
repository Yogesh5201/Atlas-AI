FROM python:3.12-slim

# Install system dependencies required for Git, ML libraries, and Tree-sitter
RUN apt-get update && apt-get install -y \
    git \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy requirements
COPY backend/requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Install missing dependencies (done separately to preserve cache for large ML libraries)
RUN pip install --no-cache-dir GitPython tree-sitter tree-sitter-python tree-sitter-javascript tree-sitter-typescript tree-sitter-java pydriller openai

# Create necessary directories for local persistence
RUN mkdir -p /app/data/cloned_repos /app/models/defect_predictor

# Copy application code
COPY backend /app/backend

# Expose FastAPI port
EXPOSE 8000

# Run the FastAPI server
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
