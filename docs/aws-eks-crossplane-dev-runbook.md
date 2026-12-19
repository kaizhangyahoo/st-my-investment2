# AWS EKS + Crossplane Dev Cluster Runbook

This runbook defines the end-to-end process for deploying and tearing down the `st-my-investment2` application on AWS EKS using Crossplane in a **dev** environment (`KAN-78`).

## Ticket Map

| Runbook step | Ticket |
|---|---|
| Prerequisites (AWS account, CLI, budget alarm) | `KAN-79` |
| Phase 0: Terraform remote state + persistent base, Crossplane provider role | `KAN-85` |
| Phase 0: ECR repos, teardown order, validation script | `KAN-82` |
| Phase 0: Route 53 + ACM, HTTPS Ingress | `KAN-81` |
| Phase 1 step 1: ephemeral EKS + VPC | `KAN-86` |
| Phase 1 steps 2-3: ALB controller, Crossplane, providers, Pod Identity | `KAN-87` |
| Phase 1 step 3: base XRD/Composition/Claim (DynamoDB, app IAM role) | `KAN-88` |
| Phase 1 step 3: S3 bucket + large-payload offload | `KAN-84` |
| App code: DynamoDB stores, Firebase removal | `KAN-80` |
| Phase 1 step 4: K8s manifests, image push, otel-collector | `KAN-89` |
| Full deploy-to-teardown rehearsal | `KAN-90` |

## Architecture Overview

To keep dev rebuilds fast and avoid re-pushing images or re-creating DNS zones every time the EKS cluster is torn down, infrastructure is split into two lifecycles:

1. **Phase 0 — Persistent Base (~$0.50–$2/month idle):**
   - **Terraform Remote State:** S3 bucket (versioned, encrypted, `prevent_destroy = true`) + DynamoDB lock table (`PAY_PER_REQUEST`, `LockID` hash key) for storing Terraform state across cluster rebuilds (~$0/month).
   - **Amazon ECR** (`portfolio-backend`, `portfolio-gateway`) with lifecycle policies keeping the last 3 tags (~400 MB total, within the 500 MB 12-month Free Tier; `$0.10/GB-month` thereafter).
   - **Route 53 Hosted Zone** (`$0.50/month`) + **ACM TLS Certificate** (`$0`) for HTTPS OAuth callbacks (`KAN-81`).
   - **Crossplane Provider IAM Role** trusting `pods.eks.amazonaws.com` (EKS Pod Identity).
2. **Phase 1 & 2 — Ephemeral Dev EKS Cluster (destroyed when idle):**
   - **VPC** with 2 public subnets across 2 Availability Zones (tagged `kubernetes.io/role/elb=1` and `kubernetes.io/cluster/<cluster>=shared`), Internet Gateway, and tight Security Groups.
   - **EKS Cluster** (`1.31+`) + `2 × t3.medium` Managed Node Group + EKS Add-ons (`vpc-cni`, `coredns`, `kube-proxy`, `eks-pod-identity-agent`).
   - **Helm Add-ons:** `aws-load-balancer-controller`, `crossplane`.
   - **Crossplane Resources:** `ProviderConfig`, AWS Providers (`provider-aws-dynamodb`, `provider-aws-s3`, `provider-aws-iam`, `provider-aws-eks`), XRD + Composition (`aws-app-infra`), and dev `Claim` (DynamoDB tables, private S3 bucket for CSVs/large blobs, and scoped IAM role).
   - **App Workloads (`dev` namespace):** `gateway`, `portfolio-api`, `data-api`, `trading212`, `otel-collector`, K8s `Secret` (from gitignored `.env`), and ALB `Ingress`.
---

## Prerequisites (One-Time Setup — `KAN-79`)

Ensure the following tools are installed and configured locally:

- [x] `aws` (AWS CLI v2) with profile `crossplane-lab` (`export AWS_PROFILE=crossplane-lab`)
- [x] `terraform`
- [x] `kubectl`
- [x] `helm`
- [x] `crossplane` CLI (for local `crossplane render` / `crossplane validate`)
- [x] `docker` (with `buildx` if building `linux/amd64` on Apple Silicon)


Verify AWS authentication:

```bash
export AWS_PROFILE=crossplane-lab
aws sts get-caller-identity
```

> **AWS Profile & Account Scope:**
> - **`864506992774`** — **Management (Master) Account** (administrative hub only: consolidated billing, AWS Budgets, creating/managing accounts, and editing SCPs). Do **not** deploy lab workloads (Crossplane or Terraform resources) here.
> - **`203331185640`** — **Identity Delegated Admin**.
> - **`635520162554` (`Sky is the Limit`)** — **Dev/Lab Account** where `bootstrap/`, `base/`, and `eks/` should be deployed.
>
> Use a profile targeting `635520162554` (currently `crossplane-lab`; `terraform-admin` currently points to `864506992774`) for all dev resources. A separate member account should be used for any future production setup via Crossplane cross-account `sts:AssumeRole`. See Jira **`KAN-85`** for details.

---

## Phase 0: Persistent Base Setup (One-Time)

1. **Provision Persistent Base (Terraform):**
   - Bootstrap the **Terraform Remote State** S3 bucket (versioning + SSE-S3 enabled) and DynamoDB lock table (`LockID` string PK, `PAY_PER_REQUEST`), then configure `backend "s3"` for both the Persistent Base and Ephemeral EKS Terraform stacks.
   - Create ECR repositories (`portfolio-backend`, `portfolio-gateway`) with a lifecycle policy expiring untagged/old images beyond the last 3 tags.
   - Create the Crossplane Provider IAM Role with `pods.eks.amazonaws.com` trust policy and scoped permissions for DynamoDB, S3, IAM and EKS (`eks:CreatePodIdentityAssociation`, plus `iam:PassRole` for the app role).
   - *(Optional for HTTPS OAuth — `KAN-81`)* Create Route 53 Hosted Zone and DNS-validated ACM public certificate.

   > **Note:** `prevent_destroy = true` applies **only to the Persistent Base stack** (state bucket, etc.). It does not stop you from destroying dev. Tearing down the ephemeral EKS stack (Phase 2) when idle is the expected way to keep AWS spend low; only the Phase 0 base (~$0.50–$2/month) stays up.

2. **Build & Push Container Images to ECR:**
   Tag with an immutable Git SHA (avoid `:latest` in manifests):

   ```bash
   export AWS_REGION=us-east-1
   export AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
   export ECR_REGISTRY="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"
   export IMAGE_TAG=$(git rev-parse --short HEAD)

   aws ecr get-login-password --region "$AWS_REGION" | \
     docker login --username AWS --password-stdin "$ECR_REGISTRY"

   # Build & push backend (shared by portfolio-api, data-api, trading212)
   docker build --platform linux/amd64 -f backend/Dockerfile -t "${ECR_REGISTRY}/portfolio-backend:${IMAGE_TAG}" .
   docker push "${ECR_REGISTRY}/portfolio-backend:${IMAGE_TAG}"

   # Build & push gateway (React SPA + nginx)
   docker build --platform linux/amd64 -f frontend/Dockerfile -t "${ECR_REGISTRY}/portfolio-gateway:${IMAGE_TAG}" frontend/
   docker push "${ECR_REGISTRY}/portfolio-gateway:${IMAGE_TAG}"
   ```

---

## Phase 1: Deploy Dev Cluster & Application

### 1. Bootstrap EKS & VPC
Run Terraform (or `eksctl`) for the **ephemeral EKS stack**:
- VPC with 2 public subnets in 2 AZs (each tagged `kubernetes.io/role/elb=1` and `kubernetes.io/cluster/<cluster>=shared`).
- EKS Control Plane (`$0.10/hr`) with public API endpoint restricted to `<YOUR_IP>/32`.
- Managed Node Group: `2 × t3.medium` (`amazon-linux-2023`, On-Demand or Spot).
- EKS Add-ons: `vpc-cni`, `coredns`, `kube-proxy`, `eks-pod-identity-agent`.
- CloudWatch Logs retention set to **7 days** (or fewer) for control-plane logs if enabled.

Update local `kubectl` context:

```bash
aws eks update-kubeconfig --name portfolio-dev --region "$AWS_REGION"
kubectl get nodes
```

### 2. Install AWS Load Balancer Controller & Crossplane
```bash
# AWS Load Balancer Controller (with Pod Identity association to its IAM role)
helm repo add eks https://aws.github.io/eks-charts
helm repo update
helm upgrade --install aws-load-balancer-controller eks/aws-load-balancer-controller \
  -n kube-system \
  --set clusterName=portfolio-dev \
  --set serviceAccount.create=true \
  --set serviceAccount.name=aws-load-balancer-controller

# Crossplane
helm repo add crossplane-stable https://charts.crossplane.io/stable
helm repo update
helm upgrade --install crossplane crossplane-stable/crossplane \
  -n crossplane-system --create-namespace
```

### 3. Configure Crossplane Providers & Provision App Infrastructure
1. Install Upbound AWS Providers (`provider-aws-dynamodb`, `provider-aws-s3`, `provider-aws-iam`, `provider-aws-eks`, which automatically pull `provider-family-aws`) and wait until healthy:

   ```bash
   kubectl wait --for=condition=Healthy provider.pkg.crossplane.io --all --timeout=5m
   ```

2. Bind the Crossplane Provider ServiceAccount(s) to the Phase 0 Crossplane Provider IAM Role via **EKS Pod Identity** (`aws eks create-pod-identity-association ...`), then apply `ProviderConfig`.

   > **Note:** Provider ServiceAccount names are generated. Apply a `DeploymentRuntimeConfig` that sets a fixed ServiceAccount name for each provider *before* creating the Pod Identity association, otherwise it cannot target the right SA.

3. **Validate locally before applying** (per Crossplane conventions):

   ```bash
   crossplane render <xr-or-claim.yaml> <composition.yaml> <functions.yaml>
   kubectl apply --dry-run=server -o yaml -f <crossplane-manifests/>
   ```

4. Apply XRD, Composition, and the dev `Claim` in namespace `dev`:

   ```bash
   kubectl create namespace dev --dry-run=client -o yaml | kubectl apply -f -
   kubectl apply -f <xrd-and-composition/>
   kubectl apply -n dev -f <dev-claim.yaml>
   kubectl get claim -n dev
   ```

   Wait until `SYNCED=True` and `READY=True`.

   > **Note:** The Composition creates the app IAM role *and* its EKS Pod Identity association (`PodIdentityAssociation`, `provider-aws-eks`), so no manual `create-pod-identity-association` is needed for the app. The Claim must pass the cluster name. Known issue (crossplane-contrib/provider-upjet-aws #2199): if the provider pod restarts while the association is being created, the resource can loop on a 409. Fix by annotating it with `crossplane.io/external-name=<association-id from the error>`.

### 4. Create K8s Secrets & Deploy App Manifests
1. Create the Kubernetes `Secret` from your local gitignored `backend/.env` (never commit secrets to Git):

   ```bash
   kubectl create secret generic app-secrets \
     --from-env-file=backend/.env \
     -n dev \
     --dry-run=client -o yaml | kubectl apply -f -
   ```

2. Validate and apply app Deployments, Services, and ALB `Ingress` (`alb.ingress.kubernetes.io/inbound-cidrs: <YOUR_IP>/32`):

   ```bash
   kubectl apply --dry-run=server -n dev -f <k8s-app-manifests/>
   kubectl apply -n dev -f <k8s-app-manifests/>
   kubectl rollout status -n dev deployment/gateway deployment/portfolio-api deployment/data-api deployment/trading212
   ```

### 5. Verify Deployment
```bash
kubectl get pods -n dev
kubectl get ingress -n dev
```
- Hit `http://<ALB_DNS>/nginx-health` and `http://<ALB_DNS>/health` (or `https://<DOMAIN>/...` once `KAN-81` is complete).
- Confirm traces and logs appear in Grafana Cloud via `otel-collector`.

---

## Phase 2: Tear Down Dev Cluster Safely

> **CRITICAL:** Always follow this exact order. Destroying EKS before deleting K8s `Ingress` and Crossplane `Claims` will orphan the ALB, ENIs, Security Groups, DynamoDB tables, and IAM roles in AWS and cause VPC deletion to fail. Never strip `metadata.finalizers` to force-delete stuck Crossplane resources.
>
> Tearing down dev also deletes the dev DynamoDB tables and S3 bucket, so app data is not preserved across rebuilds.

### 1. Delete App Ingress & Wait for ALB Cleanup
```bash
kubectl delete ingress -n dev --all
# Verify the ALB is gone before proceeding
aws elbv2 describe-load-balancers --region "$AWS_REGION" --query 'LoadBalancers[].LoadBalancerName'
```

### 2. Delete Crossplane Claims & Wait for Managed Resources
```bash
kubectl delete -n dev -f <dev-claim.yaml>
# Note: ensure dev S3 bucket has forceDestroy: true in Composition (or empty it first)
# Wait until Crossplane finishes deleting DynamoDB tables, S3 bucket & IAM roles in AWS
kubectl get managed
# Expected output: "No resources found"
```

### 3. Delete App Namespace & Helm Controllers
```bash
kubectl delete namespace dev
helm uninstall aws-load-balancer-controller -n kube-system
helm uninstall crossplane -n crossplane-system
```

### 4. Destroy Ephemeral EKS + VPC Stack
Run `terraform destroy` (or `eksctl delete cluster --name portfolio-dev --region "$AWS_REGION"`) on the **ephemeral EKS stack only** (do not destroy the Phase 0 Persistent Base stack). Run it from the ephemeral stack's directory so the `prevent_destroy` guard on the Phase 0 state bucket is never involved.

### 5. Post-Teardown Cost Validation Checklist
Run the following read-only checks to confirm **zero** billable compute, network, or load-balancer resources remain:

```bash
export AWS_REGION=us-east-1

echo "--- EKS Clusters (expect []) ---"
aws eks list-clusters --region "$AWS_REGION" --query 'clusters'

echo "--- EC2 Instances (expect []) ---"
aws ec2 describe-instances --region "$AWS_REGION" \
  --filters "Name=instance-state-name,Values=pending,running,stopping,stopped" \
  --query 'Reservations[].Instances[].InstanceId'

echo "--- Load Balancers (expect []) ---"
aws elbv2 describe-load-balancers --region "$AWS_REGION" \
  --query 'LoadBalancers[].LoadBalancerName'

echo "--- Unattached EBS Volumes (expect []) ---"
aws ec2 describe-volumes --region "$AWS_REGION" \
  --filters "Name=status,Values=available" \
  --query 'Volumes[].VolumeId'

echo "--- Allocated Elastic IPs (expect []) ---"
aws ec2 describe-addresses --region "$AWS_REGION" \
  --query 'Addresses[].PublicIp'

echo "--- NAT Gateways (expect []) ---"
aws ec2 describe-nat-gateways --region "$AWS_REGION" \
  --filter "Name=state,Values=available,pending" \
  --query 'NatGateways[].NatGatewayId'

echo "--- CloudWatch EKS log groups (expect []) ---"
aws logs describe-log-groups --region "$AWS_REGION" \
  --log-group-name-prefix /aws/eks \
  --query 'logGroups[].logGroupName'

echo "--- Leftover ENIs (expect []) ---"
aws ec2 describe-network-interfaces --region "$AWS_REGION" \
  --filters "Name=status,Values=available" \
  --query 'NetworkInterfaces[].NetworkInterfaceId'

echo "--- DynamoDB tables created by Crossplane (expect only none/app-owned) ---"
aws dynamodb list-tables --region "$AWS_REGION" --query 'TableNames'

echo "--- S3 buckets (expect only Phase 0 state bucket) ---"
aws s3api list-buckets --query 'Buckets[].Name'

echo "--- Crossplane-created IAM roles (review; expect none from dev Claim) ---"
aws iam list-roles --query 'Roles[?contains(RoleName, `portfolio`)].RoleName'
```
