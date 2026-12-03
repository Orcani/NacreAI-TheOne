$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$backendDirectory = Join-Path $repoRoot "backend"
$frontendDirectory = Join-Path $repoRoot "frontend"

$npmCommand = Get-Command npm.cmd -ErrorAction SilentlyContinue
$npmPath = if ($npmCommand) { $npmCommand.Source }
if (-not $npmPath) {
    $npmPath = Join-Path $env:ProgramFiles "nodejs\npm.cmd"
}

if (-not (Test-Path $npmPath)) {
    throw "Node.js 22 and npm were not found. Install Node.js 22 LTS, restart VS Code, and rerun scripts\setup.ps1."
}

$nodeDirectory = Split-Path -Parent $npmPath
$nodePath = Join-Path $nodeDirectory "node.exe"
if (-not (Test-Path $nodePath)) {
    $nodeCommand = Get-Command node.exe -ErrorAction SilentlyContinue
    if ($nodeCommand) {
        $nodePath = $nodeCommand.Source
        $nodeDirectory = Split-Path -Parent $nodePath
    }
}
if (-not (Test-Path $nodePath)) {
    throw "npm was found at '$npmPath', but node.exe was not found. Install Node.js 22 LTS and restart VS Code."
}

$env:Path = "$nodeDirectory;$env:Path"
& $nodePath --version
if ($LASTEXITCODE -ne 0) {
    throw "Node.js failed to start from '$nodePath'."
}

if (-not (Test-Path (Join-Path $backendDirectory "pyproject.toml"))) {
    throw "Backend project files were not found under '$backendDirectory'."
}
if (-not (Test-Path (Join-Path $frontendDirectory "package-lock.json"))) {
    throw "Frontend project files were not found under '$frontendDirectory'."
}

Push-Location $repoRoot
try {
    $projectPython = Join-Path $repoRoot ".venv\Scripts\python.exe"
    if (-not (Test-Path $projectPython)) {
        python -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw "Creating the project virtual environment failed with exit code $LASTEXITCODE." }
    }
    if (-not (Test-Path $projectPython)) {
        throw "The project virtual environment was not created at '$projectPython'."
    }

    & $projectPython --version
    if ($LASTEXITCODE -ne 0) { throw "The project virtual environment interpreter failed to start." }

    & $projectPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw "Upgrading pip failed with exit code $LASTEXITCODE." }

    & $projectPython -m pip install -e "backend[test]"
    if ($LASTEXITCODE -ne 0) { throw "Installing backend dependencies failed with exit code $LASTEXITCODE." }

    Push-Location $frontendDirectory
    try {
        & $npmPath ci
        if ($LASTEXITCODE -ne 0) { throw "npm ci failed with exit code $LASTEXITCODE." }
    }
    finally {
        Pop-Location
    }
}
finally {
    Pop-Location
}

Write-Host "Setup complete. Node.js is available in this PowerShell session. Start the API and frontend using the README commands."

