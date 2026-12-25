# Docker and ECS Fargate deployment

The root Dockerfile builds the React bundle, installs the Python gateway, and serves both from FastAPI on port 8000. Relative `/v1` browser calls work on the same origin without Vite or a separate reverse proxy. The runtime runs as UID 10001; ECS uses a read-only root filesystem and sends logs to CloudWatch. Uvicorn access logs are disabled to avoid recording request URLs.

Terraform has two independent roots:

- `infra/terraform/registry`: immutable-tag ECR repository, created before pushing an image.
- `infra/terraform`: ECS cluster, one Fargate task/service, HTTPS ALB, target group, security groups, execution/task IAM roles, and seven-day CloudWatch log retention.

It deliberately does not create a VPC, NAT gateways, certificate, DNS zone, secrets, or RAG resources. No AWS resources have been provisioned or live deployment verified by the offline checks.

## AWS prerequisites

1. An AWS account with billing, AWS CLI v2, Docker with Buildx, Terraform 1.6+, and a deployment identity. Prefer AWS SSO. The identity needs permissions for the resources in both Terraform roots, ECR push, and scoped `iam:PassRole` for the created ECS roles. IAM role and service creation may require administrator assistance. Do not use root credentials.
2. An existing VPC with DNS support, two public subnets in distinct availability zones, and two private subnets. Public subnets need an internet-gateway route for the ALB. Private tasks need outbound HTTPS access to ECR, S3 image layers, CloudWatch, Secrets Manager, Bedrock, and OpenAI if enabled. A NAT gateway is the simple option; AWS endpoints can cover supported AWS services, but OpenAI still needs internet egress. This stack does not manage those routes/endpoints.
3. A domain you control and a validated ACM certificate in the deployment Region. Terraform creates only an HTTPS listener. After deployment, add a DNS CNAME/alias from your certificate-covered hostname to the ALB. Browsing the raw ALB hostname will not match your certificate.
4. Your current public IPv4 CIDR (normally `/32`) for ALB ingress. Cognito sign-in is now required by the ECS configuration; shared admin documents still have no per-user tenant isolation. Keep access restricted to trusted interview/demo IPs; do not expose paid endpoints broadly. The ALB accepts 443; tasks accept 8000 only from the ALB security group.
5. Optional live providers: [OpenAI/Bedrock setup](live-providers.md). Store the OpenAI key as a **plain-string secret value** in Secrets Manager, not a JSON object. Supply its ARN, never its value, to Terraform. Customer-managed secret encryption additionally needs `secret_kms_key_arn` and an appropriate KMS key policy.
6. Optional RAG: existing S3 bucket, OpenSearch Serverless SEARCH collection/index, network connectivity, and access policies from [RAG setup](rag-setup.md). Add the created ECS task role ARN to the collection's data access policy. This requires a follow-up administrator action; IAM `aoss:APIAccessAll` alone is insufficient.

The execution role pulls images, publishes logs, and retrieves injected secrets. The separate task role invokes Bedrock and accesses configured RAG resources. See [AWS ECS IAM roles](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/ecs-iam-role-overview.html) and [Secrets Manager injection](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/secrets-envvar-secrets-manager.html).

## Local Docker check

From the repository root, with Docker running:

```bash
docker build -t ai-gateway:local .
docker run --rm -p 127.0.0.1:8000:8000 ai-gateway:local
```

Stop any existing local gateway using port 8000 first. Open `http://127.0.0.1:8000` and test mock chat. Use an ignored `--env-file .env` only if you intend to enable paid providers. Do not bake credentials into images. AWS SSO credentials need explicit container configuration; ECS uses its task role instead.

## 1. Create ECR and publish an image

Authenticate and confirm the account:

```bash
export AWS_PROFILE=interview-demo
export AWS_REGION=us-east-1
aws sso login --profile "$AWS_PROFILE"
aws sts get-caller-identity
terraform -chdir=infra/terraform/registry init
terraform -chdir=infra/terraform/registry plan -out=registry.tfplan
terraform -chdir=infra/terraform/registry apply registry.tfplan
```

Review the plan before applying. The default registry name is `ai-gateway-demo`; pass matching `-var` settings if changing its name/Region. Then:

```bash
GATEWAY_REPO=$(terraform -chdir=infra/terraform/registry output -raw repository_url)
GATEWAY_REGISTRY=${GATEWAY_REPO%/*}
GATEWAY_TAG=$(git rev-parse --short HEAD)
aws ecr get-login-password --region "$AWS_REGION" | docker login --username AWS --password-stdin "$GATEWAY_REGISTRY"
docker buildx build --platform linux/amd64 -t "$GATEWAY_REPO:$GATEWAY_TAG" --push .
aws ecr describe-images --repository-name ai-gateway-demo --image-ids imageTag="$GATEWAY_TAG" --query 'imageDetails[0].imageDigest' --output text
```

Copy the returned digest into `image_uri` as `REPOSITORY_URL@sha256:DIGEST`. ECS is configured for x86_64, so `linux/amd64` is required on Apple Silicon too. Tags are immutable: use a new tag after a rebuild. Review ECR scan findings before deploying.

## 2. Configure and deploy the service

```bash
cp infra/terraform/terraform.tfvars.example infra/terraform/terraform.tfvars
```

Edit the ignored file: VPC, subnet IDs, allowed CIDRs, ACM ARN, image digest, Region, and the required `app_url` HTTPS origin. Follow [Cognito setup](authentication.md) to create users and admin-group membership. Start with `environment = {}` for mock-only deployment. Live provider settings belong in `environment`; only the allowlisted non-secret configuration keys are accepted. Set `openai_secret_arn` for key injection. Set `bedrock_resource_arns` to the selected foundation models and inference profiles/destination models your calls require. Do not set AWS access keys or `AWS_PROFILE` in the task environment.

For RAG, set `RAG_ENABLED`, bucket name, collection URL and index in `environment`; set `rag_bucket_arn` and `opensearch_collection_arn` for task permissions. Customer-managed S3 KMS policies are not included by this stack; add scoped encryption permissions before enabling such buckets.

```bash
terraform -chdir=infra/terraform init
terraform -chdir=infra/terraform fmt -check -recursive
terraform -chdir=infra/terraform validate
terraform -chdir=infra/terraform plan -out=deploy.tfplan
terraform -chdir=infra/terraform apply deploy.tfplan
terraform -chdir=infra/terraform output
```

Review all creates and IAM policies before applying. Terraform waits for a stable service and enables deployment circuit-breaker rollback. Create the DNS record pointing your hostname to `alb_dns_name` (Route 53 aliases also need `alb_zone_id`). Open `https://YOUR_HOSTNAME` from an allowed IP and test `/health/live`, model discovery, chat, and comparison. Test RAG/agents only after their resources, role access, and live credentials are ready. The single task keeps accounting in process memory; deployments reset it.

## Updates and troubleshooting

After enabling [CI/CD](cicd.md), release images through GitHub Actions. Terraform registers template/configuration changes but ignores the service task revision to avoid reverting releases. Apply infrastructure/configuration changes first, then run the release workflow to roll out the latest template. Before CI/CD is configured, manual updates require explicitly updating the ECS service to the newly registered task revision; changing `image_uri` in Terraform alone does not roll out an existing service. Secret rotation requires new tasks; ECS does not refresh injected values in running containers:

```bash
aws ecs update-service --cluster ai-gateway-demo --service ai-gateway-demo --force-new-deployment
aws logs tail /ecs/ai-gateway-demo --since 10m
```

Check stopped-task reasons for image-pull, missing-secret, or startup errors. Confirm private subnet outbound routes and execution-role access. Check ALB target health, certificate/DNS, and your source IP if the site is unreachable. App readiness is configuration-only, not a paid-provider connectivity probe. Existing agent SDK/deadline limits still apply; ALB idle timeout is 240 seconds. Cognito authentication is configured; autoscaling, WAF, tenant-isolated document authorization, and persistent billing remain future work.

## Terraform state

State is local by default and ignored by Git. It can contain operational configuration; protect it and never commit it. For shared or durable use, create a separate private, encrypted, versioned S3 state bucket, then add a `backend "s3" {}` block to each root and migrate with `terraform init -migrate-state -backend-config=...`. Use distinct keys for registry and service. Configure state locking appropriate to your Terraform version. State infrastructure and access policies must be bootstrapped separately; do not delete state before destroying the resources it tracks. Avoid applying concurrently against local state.

## Costs and cleanup

Fargate, ALB, ECR, CloudWatch, NAT/endpoints, RAG resources, and model calls can incur charges. This stack is not free-tier guaranteed. Review AWS regional pricing and set billing alerts before deployment. One task is a demo starting point, not a high-availability production service.

Destroy in this order, reviewing each plan:

```bash
terraform -chdir=infra/terraform plan -destroy -out=cleanup.tfplan
terraform -chdir=infra/terraform apply cleanup.tfplan
```

Remove the DNS record you created. The ECR repository intentionally refuses destruction while it contains images (`force_delete=false`). After the ECS service is gone, manually remove only this demo repository's images through ECR, then:

```bash
terraform -chdir=infra/terraform/registry plan -destroy -out=cleanup.tfplan
terraform -chdir=infra/terraform/registry apply cleanup.tfplan
```

Separately review and remove demo-only Secrets Manager secrets, S3 objects/versions, OpenSearch index/collection/policies, VPC endpoints/NAT gateways, certificates, and state storage you created outside Terraform. Do not delete shared resources. Removing the service alone does not remove those dependencies or stop their charges. Verify the account resource inventory and billing afterward; retain protected state until teardown is confirmed.
