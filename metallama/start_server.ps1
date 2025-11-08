Write-Host "===================================" -ForegroundColor Cyan
Write-Host "Flask Server Restart Script" -ForegroundColor Cyan
Write-Host "===================================" -ForegroundColor Cyan

# Kill any process running on port 5000
Write-Host "`nChecking for processes on port 5000..." -ForegroundColor Yellow

$connections = Get-NetTCPConnection -LocalPort 5000 -State Listen -ErrorAction SilentlyContinue

if ($connections) {
    foreach ($conn in $connections) {
        $processId = $conn.OwningProcess
        $process = Get-Process -Id $processId -ErrorAction SilentlyContinue
        
        if ($process) {
            Write-Host "Found process on port 5000: $($process.ProcessName) (PID: $processId)" -ForegroundColor Red
            Write-Host "Killing process..." -ForegroundColor Yellow
            Stop-Process -Id $processId -Force
            Write-Host "Process killed successfully" -ForegroundColor Green
        }
    }
} else {
    Write-Host "No process found on port 5000" -ForegroundColor Green
}

# Kill any Python processes running main.py
Write-Host "`nChecking for Flask processes..." -ForegroundColor Yellow

$flaskProcesses = Get-Process python* -ErrorAction SilentlyContinue | Where-Object {
    $_.CommandLine -like "*main.py*"
}

if ($flaskProcesses) {
    foreach ($proc in $flaskProcesses) {
        Write-Host "Found Flask process: $($proc.ProcessName) (PID: $($proc.Id))" -ForegroundColor Red
        Write-Host "Killing Flask process..." -ForegroundColor Yellow
        Stop-Process -Id $proc.Id -Force
    }
    Write-Host "Flask processes killed" -ForegroundColor Green
} else {
    Write-Host "No Flask processes found" -ForegroundColor Green
}

# Clean up
Write-Host "`nCleaning up..." -ForegroundColor Yellow
Start-Sleep -Seconds 2

# Start the new server
Write-Host "`n===================================" -ForegroundColor Cyan
Write-Host "Starting Flask server..." -ForegroundColor Cyan
Write-Host "===================================" -ForegroundColor Cyan

python main.py