#!/bin/sh
# Takes turns between the model (graphics card) and the simulators until every request is finished.
# sh round.sh <practice|sealed> <model name> [runs]
cd "$(dirname "$0")"
while true; do
  python -m cb.run work "$1" "$2" "${3:-1}" && break
  [ $? -eq 3 ] || exit 1
  ${CB_QUEUE:-} python serve.py "$2" python -m cb.run ask "$1" "$2" || exit 1
done
