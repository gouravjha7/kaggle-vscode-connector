#!/bin/zsh
# Usage: kaggle-tunnel.sh <ngrok-url> <base-path>
# Runs a local proxy on 127.0.0.1:6969 that forwards to the Kaggle notebook's Jupyter server,
# adding the ngrok basic-auth header (credentials read from ~/.ngrok_http as "user password").
set -e
URL="${1%/}"; BASE="${${2:-}%/}"
read -r U P < ~/.ngrok_http
AUTH=$(printf '%s:%s' "$U" "$P" | base64)
echo "Proxy running. In VS Code: Select Kernel -> Existing Jupyter Server -> http://127.0.0.1:6969${BASE}/?token="
exec mitmdump --mode "reverse:${URL}" --listen-host 127.0.0.1 --listen-port 6969 \
  --set keep_host_header=false --modify-headers "/~q/Authorization/Basic ${AUTH}" --modify-headers "/~q/ngrok-skip-browser-warning/1" -q
