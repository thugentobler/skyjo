#!/usr/bin/env bash
set -euo pipefail

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
python="$root/.venv/bin/python"
genomes="$root/genomes"

if [[ ! -x "$python" ]]; then
    echo "Project virtual environment not found. Run 'uv sync' first." >&2
    exit 1
fi

shopt -s nullglob
genome_files=("$genomes"/*.json)
if (( ${#genome_files[@]} == 0 )); then
    echo "No genome JSON files found in $genomes." >&2
    exit 1
fi

mkdir -p "$root/build/linux/work" "$root/dist/linux"
cd "$root"
"$python" -m PyInstaller \
    --onedir \
    --name Skyjo \
    --specpath "$root/build/linux" \
    --workpath "$root/build/linux/work" \
    --distpath "$root/dist/linux" \
    --add-data "$root/graphics/background.png:graphics" \
    --add-data "$root/graphics/logo.png:graphics" \
    --add-data "$root/graphics/app_icon.png:graphics" \
    --add-data "$root/graphics/card_template.svg:graphics" \
    --add-data "$root/graphics/card_back.svg:graphics" \
    --add-data "$genomes:genomes" \
    gui_game.py

echo "Build complete: $root/dist/linux/Skyjo/Skyjo"
