#!/usr/bin/env bash
# Start the open model that speaks for the residents. It runs only inside this machine and answers
# only on 127.0.0.1; no account or key is involved. Versions and checksums are pinned.
#   Runtime: llama.cpp (MIT)    Model: Gemma 4 26B A4B, 3-bit GGUF by Unsloth (Apache-2.0)
set -euo pipefail

RUNTIME_TAG=b13665
RUNTIME_SHA=d1e44bf679332f12a788d4bd10206e906450feccfdfdfe1c046895f321b47b40
MODEL_REPO=unsloth/gemma-4-26B-A4B-it-GGUF
MODEL_REVISION=c099eb48e663fd284577b04978a94ffccb261841
MODEL_FILE=gemma-4-26B-A4B-it-UD-IQ3_XXS.gguf
MODEL_SHA=3b7aec683e176e1d957d007e0fb590611d82aec4db358d99b7f9714b6bc7bfc2
MODEL_LABEL="Gemma 4 26B"

SLOTS="${LLM_SLOTS:-6}"
FOLDER="${LLM_FOLDER:-$HOME/llm}"
mkdir -p "$FOLDER" && cd "$FOLDER"

fetch() { # url, file, sha256
  if [ ! -f "$2" ]; then
    for attempt in 1 2 3 4; do
      if curl -sSfL --connect-timeout 20 --speed-limit 1000000 --speed-time 60 -C - -o "$2.part" \
           ${HF_TOKEN:+-H "Authorization: Bearer $HF_TOKEN"} "$1"; then break; fi
      [ "$attempt" = 4 ] && { echo "::warning::Could not download $2"; exit 1; }
      sleep $((attempt * 15))
    done
    mv "$2.part" "$2"
  fi
  echo "$3  $2" | sha256sum --check --quiet || { rm -f "$2"; echo "::warning::Checksum mismatch: $2"; exit 1; }
}

started=$SECONDS
HF_TOKEN="" fetch "https://github.com/ggml-org/llama.cpp/releases/download/$RUNTIME_TAG/llama-$RUNTIME_TAG-bin-ubuntu-x64.tar.gz" runtime.tar.gz "$RUNTIME_SHA"
mkdir -p runtime && tar xzf runtime.tar.gz -C runtime
fetch "https://huggingface.co/$MODEL_REPO/resolve/$MODEL_REVISION/$MODEL_FILE" "$MODEL_FILE" "$MODEL_SHA"
echo "Files ready after $((SECONDS - started)) s"

server=$(find runtime -name llama-server -type f | head -1)
nohup "$server" -m "$MODEL_FILE" --host 127.0.0.1 --port 8080 -np "$SLOTS" -c $((SLOTS * 4096)) -t "$(nproc)" \
  --cache-ram 0 --swa-full --jinja > server.log 2>&1 &
for _ in $(seq 1 90); do
  if curl -sf http://127.0.0.1:8080/health > /dev/null; then
    echo "Model ready after $((SECONDS - started)) s"
    [ -n "${GITHUB_ENV:-}" ] && echo "LOCAL_LLM_LABEL=$MODEL_LABEL" >> "$GITHUB_ENV"
    exit 0
  fi
  kill -0 $! 2>/dev/null || break
  sleep 2
done
tail -20 server.log
echo "::warning::The local model did not start"
exit 1
