#!/bin/bash
# Launch the Text-to-SQL Dashboard
# Uses conda env 'ai-agent' with all required backend dependencies

echo "⚡ Starting Text-to-SQL Dashboard..."
echo "   Model: minimax-m2.5:cloud (via Ollama)"
echo "   Server: http://localhost:8000"
echo ""

conda run -n ai-agent python -m uvicorn server:app --host 0.0.0.0 --port 8000 --reload
