#!/usr/bin/env bash
# kubectl access to the Oracle cluster, with no port open to the internet (ADR-025):
#   deploy/oracle/kube.sh          # then: export KUBECONFIG=~/.kube/sa-oci
#
# The Bastion service (infra/terraform/oracle/bastion.tf) opens a short SSH session for the
# owner, created with the owner's own API key (~/.oci). Through it this script copies the
# cluster's admin kubeconfig into a file only the owner can read, and forwards the
# Kubernetes API to localhost:16443. Nothing secret is printed.
#
# Needs the OCI CLI: uv tool install oci-cli==3.96.2
# Leave it running while you use kubectl; Ctrl+C closes the tunnel.
set -euo pipefail

STACK="$(cd "$(dirname "$0")/../../infra/terraform/oracle" && pwd)"
KEY="${SSH_KEY:-$HOME/.oci/sa_ssh}"
LOCAL_PORT="${LOCAL_PORT:-16444}"  # 16443 is the AWS tunnel; both can run during the move
KUBECONFIG_FILE="$HOME/.kube/sa-oci"
export OCI_CLI_CONFIG_FILE="${OCI_CLI_CONFIG_FILE:-$HOME/.oci/config}"

out() { terraform -chdir="$STACK" output -raw "$1"; }
bastion=$(out bastion_id)
instance=$(out instance_id)
target=$(out private_ip)
region=$(echo "$bastion" | cut -d. -f4)

echo "opening a Bastion session (about a minute)..."
session=$(oci bastion session create-managed-ssh \
  --bastion-id "$bastion" \
  --target-resource-id "$instance" \
  --target-os-username opc \
  --ssh-public-key-file "$KEY.pub" \
  --session-ttl 10800 \
  --wait-for-state SUCCEEDED --wait-for-state FAILED \
  --query 'data.resources[0].identifier' --raw-output)

proxy="ssh -i $KEY -o StrictHostKeyChecking=accept-new -W %h:%p -p 22 $session@host.bastion.$region.oci.oraclecloud.com"
# Keep-alives: the Bastion drops an idle session after a few minutes.
ssh_opts=(-i "$KEY" -o "ProxyCommand=$proxy" -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=30 -o ServerAliveCountMax=4)

mkdir -p "$HOME/.kube"
umask 077
ssh "${ssh_opts[@]}" "opc@$target" sudo cat /etc/rancher/k3s/k3s.yaml \
  | sed "s#https://127.0.0.1:6443#https://127.0.0.1:$LOCAL_PORT#" > "$KUBECONFIG_FILE"
echo "kubeconfig: $KUBECONFIG_FILE"

echo "forwarding the Kubernetes API to localhost:$LOCAL_PORT (Ctrl+C to stop)"
exec ssh "${ssh_opts[@]}" -N -L "$LOCAL_PORT:127.0.0.1:6443" "opc@$target"
