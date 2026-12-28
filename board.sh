#!/bin/sh
# Lays out boards inside the KiCad container.   sh board.sh <jobs.json> <out folder>   (both inside this folder)
cd "$(dirname "$0")" && MSYS_NO_PATHCONV=1 exec docker run --rm --network none --memory 2g --cpus 2 --user 0 -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
  -e KICAD10_3DMODEL_DIR=/work/docker/models3d -v "$(pwd -W 2>/dev/null || pwd):/work" -w /work kicad/kicad:10.0.9 python3 -m cb.board "$1" "$2"
