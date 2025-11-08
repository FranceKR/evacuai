@echo off
echo ==================================
echo Starting Chat Application
echo ==================================

echo Checking if Docker is running...
docker ps >nul 2>&1
if errorlevel 1 (
    echo ERROR: Docker Desktop is not running!
    echo Please start Docker Desktop and try again.
    pause
    exit /b 1
)

echo Checking if Ollama is running on Windows...
curl -s http://localhost:11434/api/tags >nul 2>&1
if errorlevel 1 (
    echo ERROR: Ollama is not running!
    echo.
    echo Please:
    echo 1. Install Ollama from https://ollama.com/download/windows
    echo 2. Run: ollama pull llama3.2:1b
    echo 3. Verify with: ollama list
    pause
    exit /b 1
)

echo Ollama is running!
echo.
echo Installed models:
ollama list
echo.

echo Stopping existing Flask container...
docker-compose down

echo Building and starting Flask app...
docker-compose up --build -d

echo.
echo Waiting for Flask to start...
timeout /t 5 /nobreak >nul

echo.
echo ==================================
echo Application is ready!
echo ==================================
echo Chat Interface: http://localhost:5000
echo Health Check: http://localhost:5000/health
echo.
echo Ollama: Running on Windows (localhost:11434)
echo Flask: Running in Docker (localhost:5000)
echo.
echo View Flask logs with:
echo   docker-compose logs -f flask-app
echo.
echo Stop with:
echo   docker-compose down
echo ==================================
echo.
echo Testing health endpoint...
timeout /t 2 /nobreak >nul
curl -s http://localhost:5000/health
echo.
echo.
pause