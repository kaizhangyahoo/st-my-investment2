#!/usr/bin/env bash
set -euo pipefail

CLUSTER_NAME="portfolio-dev"
REGION="eu-north-1"

# 1. Fetch public IPv4 and validate format
PUBLIC_IP="$(curl -4fsS --max-time 5 https://checkip.amazonaws.com | tr -d '[:space:]')"
if [[ ! "$PUBLIC_IP" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]]; then
  echo "Invalid IPv4 returned: '${PUBLIC_IP}'" >&2
  exit 1
fi
ALLOWED_CIDR="${PUBLIC_IP}/32"
echo "Detected CIDR: ${ALLOWED_CIDR}"

# 2. Apply Terraform only if needed (or auto-approve for dev)
terraform apply -auto-approve -var="allowed_cidr=${ALLOWED_CIDR}" -profile="sky-limit-admin"

# 3. Refresh kubeconfig and verify connectivity
aws eks update-kubeconfig --name "${CLUSTER_NAME}" --region "${REGION}" >/dev/null
kubectl get nodes
