#!/bin/bash

echo "=================================="
echo "Starting Chat Application"
echo "=================================="

# Stop any existing containers
echo "Stopping existing containers..."
docker-compose down

# Build and start services
echo "Building and starting services..."
docker-compose up --build -d

# Wait for services to be ready
echo "Waiting for services to start..."
sleep 10

# Check if Ollama is ready
echo "Checking Ollama status..."
docker exec ollama ollama list

echo "=================================="
echo "✓ Application is ready!"
echo "=================================="
echo "Chat Interface: http://localhost:5000"
echo "Health Check: http://localhost:5000/health"
echo ""
echo "View logs with:"
echo "  docker-compose logs -f flask-app"
echo "  docker-compose logs -f ollama"
echo ""
echo "Stop with:"
echo "  docker-compose down"
echo "=================================="