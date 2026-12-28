#!/bin/sh
# Takes turns between the model (graphics card) and the simulators until every request is finished.
# sh round.sh <model name> <set:runs> [<set:runs>...]        for example   sh round.sh qwen2.5-coder-7b sealed:3 ready:1
cd "$(dirname "$0")"
model=$1; shift
sets=$(echo "$@" | sed 's/:[0-9]*//g; s/ /,/g')
while true; do
  more=0
  for x in "$@"; do
    python -m cb.run work "${x%:*}" "$model" "${x#*:}"; code=$?
    [ $code -eq 3 ] && more=1
    [ $code -eq 0 ] || [ $code -eq 3 ] || exit 1
  done
  [ $more -eq 0 ] && break
  ${CB_QUEUE:-} python serve.py "$model" python -m cb.run ask "$sets" "$model" || exit 1
done
