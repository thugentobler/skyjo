$ErrorActionPreference = "Stop"

$root = $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
$genomes = Join-Path $root "genomes"

if (-not (Test-Path $python)) {
    throw "Project virtual environment not found. Run 'uv sync' first."
}
if (-not (Test-Path $genomes) -or -not (Get-ChildItem $genomes -Filter "*.json" -File)) {
    throw "No genome JSON files found in $genomes."
}

New-Item -ItemType Directory -Force -Path (Join-Path $root "build") | Out-Null
Push-Location $root
try {
    & $python -m PyInstaller --onedir --windowed --name Skyjo `
        --specpath build `
        --icon (Join-Path $root 'graphics\app_icon.png') `
        --add-data "$(Join-Path $root 'graphics\background.png'):graphics" `
        --add-data "$(Join-Path $root 'graphics\logo.png'):graphics" `
        --add-data "$(Join-Path $root 'graphics\app_icon.png'):graphics" `
        --add-data "$(Join-Path $root 'graphics\card_template.svg'):graphics" `
        --add-data "$(Join-Path $root 'graphics\card_back.svg'):graphics" `
        --add-data "${genomes}:genomes" `
        gui_game.py
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed with exit code $LASTEXITCODE."
    }
}
finally {
    Pop-Location
}

Write-Host "Build complete: $root\dist\Skyjo\Skyjo.exe"
