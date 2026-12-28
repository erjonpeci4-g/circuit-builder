#!/bin/sh
# Runs a Python module inside the simulator container: no network, limited memory and processors.
# sh sim.sh cb.textbook
cd "$(dirname "$0")" && MSYS_NO_PATHCONV=1 exec docker run --rm --network none --memory 2500m --cpus ${CB_CPUS:-3} --pids-limit 200 --shm-size 512m \
  -e CB_DEBUG -e PYTHONUNBUFFERED=1 -v "$(pwd -W 2>/dev/null || pwd):/work" ${CB_IMAGE:-circuit-builder-sim} python3 -m "$@"
