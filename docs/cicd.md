# GitHub Actions CI/CD with AWS OIDC

The release workflow runs for pushes to `main` and manual dispatches. It reuses the backend/frontend tests and container/Terraform checks, then builds an amd64 image, pushes an immutable ECR tag, resolves its digest, registers an ECS task revision, and deploys it. No AWS access keys are stored in GitHub. Deployment stays disabled until you explicitly configure it.

## 1. Bootstrap AWS infrastructure

First follow [deployment setup](deployment.md) to create ECR, publish an initial image, and deploy the ECS service. CI/CD updates an existing service; it does not create infrastructure or apply Terraform. Verify that the mock app works and that the initial ECS deployment is stable.

Your bootstrap/admin identity needs permissions to manage IAM. Create or reuse an IAM OIDC provider:

- Provider URL: `https://token.actions.githubusercontent.com`
- Audience/client ID: `sts.amazonaws.com`

Use the IAM console's current OIDC provider setup procedure. Reuse an account-wide provider if it already exists; this project does not own or destroy it.

Copy `infra/terraform/oidc/terraform.tfvars.example` to `terraform.tfvars` in the same directory. Set the exact repository owner/name and resource ARNs. Useful outputs:

```bash
terraform -chdir=infra/terraform/registry output repository_arn
terraform -chdir=infra/terraform output service_arn
terraform -chdir=infra/terraform output task_role_arn
terraform -chdir=infra/terraform output execution_role_arn
```

Then review and apply the deployment-role configuration:

```bash
terraform -chdir=infra/terraform/oidc init
terraform -chdir=infra/terraform/oidc plan -out=oidc.tfplan
terraform -chdir=infra/terraform/oidc apply oidc.tfplan
terraform -chdir=infra/terraform/oidc output deploy_role_arn
```

The trust requires audience `sts.amazonaws.com` and exact subject `repo:OWNER/REPOSITORY:environment:production`. When using a GitHub environment, the subject references that environment, not the branch; the main-branch restriction must therefore also be enforced by GitHub environment rules. See [GitHub's AWS OIDC guidance](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws).

The role can push only to the configured ECR repository, update/describe only the configured ECS service, and pass only the application's task/execution roles to `ecs-tasks.amazonaws.com`. ECR authentication and task registration/description use wildcard resources where required by this release implementation. The role cannot apply Terraform, retrieve secret values, delete infrastructure, or administer IAM. Task registration is a meaningful privilege: protect the workflow, branch, and environment accordingly.

## 2. Configure GitHub

In repository **Settings → Environments**, create **production**:

- Restrict deployment branches to `main`.
- Configure required reviewers and prevent self-review where supported by your GitHub plan. A reviewer approves the concrete commit before the release job gets OIDC credentials or pushes its image.
- Protect `main` with pull requests/reviews and required CI checks. Require review of `.github/workflows`, `Dockerfile`, deployment scripts, and Terraform changes through your normal review process.

Under **Settings → Secrets and variables → Actions → Variables**, add these **repository variables**:

| Variable | Example/value |
| --- | --- |
| `AWS_REGION` | `us-east-1` |
| `AWS_DEPLOY_ROLE_ARN` | `deploy_role_arn` from OIDC Terraform |
| `ECR_REPOSITORY` | `ai-gateway-demo` (repository name, not URL) |
| `ECS_CLUSTER` | `ai-gateway-demo` |
| `ECS_SERVICE` | `ai-gateway-demo` |
| `ECS_TASK_FAMILY` | `task_family` output |
| `CD_ENABLED` | Set to `true` **last**, once trust and environment protections are ready |

`CD_ENABLED` must be a repository variable because the release job condition is evaluated before entering the environment. The remaining variables are also documented as repository variables for a consistent setup. These are identifiers, not credentials. No GitHub AWS access-key secret or provider API key is needed. Provider keys remain in Secrets Manager and are injected into ECS at startup.

Until enabled, releases run validation and skip the AWS job. Pull requests run CI without requesting deployment credentials. Manual runs from non-main branches also skip release. Configure GitHub Actions permissions to allow the referenced GitHub/AWS actions. No GitHub or AWS settings are changed automatically by this code.

## 3. Release and verify

Push a reviewed change to `main`, or select **Actions → Release to ECS → Run workflow** on `main`. Approve the environment deployment if configured. The workflow:

1. Runs backend/frontend tests, TypeScript/build, a Docker smoke check, and validation of all three Terraform roots.
2. Requests a short-lived OIDC AWS session only in the release job (`id-token: write`).
3. Builds/pushes tag `COMMIT_SHA-RUN_ID-RUN_ATTEMPT`, preventing immutable-tag collisions on reruns, and deploys the resolved digest.
4. Reads the latest task definition in the configured family, preserves its IAM roles, environment, secret ARN references, health check and logging, and replaces only the `gateway` image. Read-only ECS fields are removed before registration.
5. Records the previously active service revision, updates ECS, waits for service stability, and checks that the expected new revision actually became active. Stability alone is insufficient because ECS may have rolled back.
6. Reports the new and previous revision in the job summary. If rollout fails, attempts to restore the previous revision and waits again; the job remains failed.

ECS circuit-breaker rollback remains enabled. Workflow rollback is best-effort: cancellation, runner loss, expired credentials, or AWS failures can prevent it. Verify ECS service state after a failed/cancelled run. To manually roll back, use the previous ARN from the summary:

```bash
aws ecs update-service --cluster ai-gateway-demo --service ai-gateway-demo --task-definition PREVIOUS_TASK_DEFINITION_ARN
aws ecs wait services-stable --cluster ai-gateway-demo --services ai-gateway-demo
```

The restricted ALB cannot necessarily be reached from a GitHub-hosted runner. CI smoke tests the local container and ECS verifies target/container health; it does not bypass your ingress restrictions for a public URL test. After release, open your HTTPS hostname from an allowed IP and smoke-test the configured features. Do not broaden ingress just to allow CI.

## Terraform ownership and configuration changes

Terraform owns infrastructure and the task-definition template; CI/CD owns the service's deployed revision. The ECS service ignores `task_definition` drift so a later Terraform apply does not revert a release to the bootstrap image.

For environment, secret-reference, role, or container-configuration changes: review/apply Terraform first, which registers an updated task definition; then run the release workflow. The workflow loads the latest revision of the family, preserving the new configuration. Do not run Terraform or manually register task revisions concurrently with releases. Workflow concurrency serializes release runs but cannot lock external changes. Restrict other actors' task-registration access.

Use protected remote state with separate keys for service, registry, and OIDC role as described in deployment documentation. None of these workflows apply Terraform. Existing process-local cost totals reset on task replacement.

## Validation, limitations, and cleanup

Local checks cover Python tests, workflow linting, Terraform validation, and the task renderer. Docker is unavailable in the authoring environment, so container building/smoke testing runs in CI. OIDC federation, image push, and live rollout require your AWS/GitHub setup; they have not been demonstrated by offline tests.

CI on push can duplicate validation performed by the release workflow. This is intentional: every release is independently gated, while PRs remain testable without credentials. Dependency/base-image versions are not fully reproducible; image digests make the deployed artifact immutable. Review ECR findings before approving releases where your process requires it. This pipeline does not yet enforce an image vulnerability severity gate.

To stop releases, set repository variable `CD_ENABLED=false` and wait for any active release to finish (or inspect ECS carefully after cancellation). Destroy the OIDC deployment role using its separate Terraform root, then follow the [service/ECR cleanup order](deployment.md). Remove GitHub variables/environment when no longer needed. Do not delete a shared account OIDC provider. Keep old image digests/task revisions available while rollback is needed; review ECR storage costs and prune only versions no longer in use.
