FROM python:3.11-slim

# Runtime defaults for containerized Python apps
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Set working directory
WORKDIR /app

# Create a non-root user for safer runtime execution
RUN addgroup --system app && adduser --system --ingroup app app

# Install Python dependencies
COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

# Copy application code
COPY . .

# Create media directory
RUN mkdir -p media/certificates && chown -R app:app /app

# Drop root privileges
USER app

# Expose port
EXPOSE 8000

# Run the application
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]
