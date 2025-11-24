#!/bin/bash
# Run the FastAPI backend locally for development

cd "$(dirname "$0")"
uvicorn api.index:app --reload --port 8000
