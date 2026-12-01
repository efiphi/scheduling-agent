#!/usr/bin/env bash
# Seal the chart's Secrets from deploy/compose/.env into SealedSecrets that can be committed
# (ADR-008). Run once per cluster, and again whenever a value in .env changes:
#   deploy/k3d/seal-secrets.sh     # writes deploy/cluster/secrets/k3d/*.yaml
#   KUBECONFIG=~/.kube/sa-oci OUT_DIR=deploy/cluster/secrets/oracle deploy/k3d/seal-secrets.sh
#                                  # the cloud cluster, through deploy/oracle/kube.sh's tunnel
#
# Each Secret gets only the keys its component needs, the same split as Compose
# (invariants 1, 7, 8): the agent never sees a database password or a Google key, the api
# never sees a Google token key. Plain values never reach the repository, the terminal or
# a command line (where `ps` could show them): they go through a private temporary file
# and a pipe straight into kubeseal, which encrypts them with the cluster's public key.
#
# Only this cluster's Sealed Secrets controller can decrypt the output. The default
# "strict" scope also binds each one to its name and namespace, so a SealedSecret for the
# agent cannot be renamed into the gateway's Secret. Losing the cluster loses its key; then
# run this again (nothing to back up: .env is the source).
set -euo pipefail

ENV_FILE="${ENV_FILE:-deploy/compose/.env}"
NAMESPACE="${NAMESPACE:-scheduling-agent}"
OUT_DIR="${OUT_DIR:-deploy/cluster/secrets/k3d}"
# The monitoring namespace's secrets, for this same cluster's key.
OBS_OUT_DIR="${OBS_OUT_DIR:-$OUT_DIR/observability}"
[[ -f "$ENV_FILE" ]] || { echo "missing $ENV_FILE" >&2; exit 1; }
mkdir -p "$OUT_DIR" "$OBS_OUT_DIR"

workdir="$(mktemp -d)"
chmod 700 "$workdir"
trap 'rm -rf "$workdir"' EXIT

value() {  # value KEY -> the value from .env, empty if missing
  grep -E "^$1=" "$ENV_FILE" | tail -n 1 | cut -d= -f2- || true
}

seal() {  # seal NAME ENV_FILE [NAMESPACE OUT_DIR]
  local ns="${3:-$NAMESPACE}" out="${4:-$OUT_DIR}"
  kubectl create secret generic "$1" --namespace "$ns" \
    --from-env-file="$2" --dry-run=client -o yaml \
    | kubeseal --controller-namespace kube-system --format yaml > "$out/$1.yaml"
  echo "$out/$1.yaml: $(wc -l < "$2" | tr -d ' ') keys"
}

make_secret() {  # make_secret NAME KEY... : a SealedSecret with those keys (missing ones skipped)
  local name="$1"; shift
  local file="$workdir/$name.env"
  : > "$file"
  for key in "$@"; do
    local v; v="$(value "$key")"
    [[ -n "$v" ]] && printf '%s=%s\n' "$key" "$v" >> "$file"
  done
  seal "$name" "$file"
}

make_secret postgres POSTGRES_PASSWORD OWNER_DB_PASSWORD API_DB_PASSWORD GATEWAY_DB_PASSWORD
make_secret redis REDIS_PASSWORD
make_secret api API_DB_PASSWORD REDIS_PASSWORD GOOGLE_LOGIN_CLIENT_ID GOOGLE_LOGIN_CLIENT_SECRET \
  WEB_APP_URL WHATSAPP_ACCESS_TOKEN WHATSAPP_PHONE_NUMBER_ID WHATSAPP_APP_SECRET \
  WHATSAPP_VERIFY_TOKEN WHATSAPP_NOTIFY_TEMPLATE WHATSAPP_ALERT_TEMPLATE ALERT_RELAY_TOKEN \
  ALERT_USER_ID
make_secret gateway GATEWAY_DB_PASSWORD REDIS_PASSWORD GOOGLE_CONNECT_CLIENT_ID \
  GOOGLE_CONNECT_CLIENT_SECRET TOKEN_ENCRYPTION_KEYS
make_secret agent REDIS_PASSWORD ANTHROPIC_API_KEY AGENT_DAILY_BUDGET_USD

# The owner credential, for the two owner-run jobs only: migrations connect with a URL (the
# password URL-encoded, read from the environment rather than the command line), and the
# daily purge (db.maintenance) with the plain password.
OWNER_DB_PASSWORD="$(value OWNER_DB_PASSWORD)" python3 -c '
import os, urllib.parse
p = urllib.parse.quote(os.environ["OWNER_DB_PASSWORD"], safe="")
print(f"MIGRATION_DATABASE_URL=postgresql+psycopg://scheduling_owner:{p}@postgres:5432/scheduling_agent")
' > "$workdir/migrations.env"
printf 'OWNER_DB_PASSWORD=%s\n' "$(value OWNER_DB_PASSWORD)" >> "$workdir/migrations.env"
seal migrations "$workdir/migrations.env"

# The token Alertmanager sends to the alert relay (ADR-022). The relay reads it from the api
# Secret above; Alertmanager reads this copy, in its own namespace, as a mounted file.
printf 'token=%s\n' "$(value ALERT_RELAY_TOKEN)" > "$workdir/alert-relay-token.env"
seal alert-relay-token "$workdir/alert-relay-token.env" observability "$OBS_OUT_DIR"

# Grafana's admin login, in the observability namespace, with the key names its chart reads.
printf 'admin-user=admin\nadmin-password=%s\n' "$(value GRAFANA_ADMIN_PASSWORD)" > "$workdir/grafana-admin.env"
seal grafana-admin "$workdir/grafana-admin.env" observability "$OBS_OUT_DIR"
