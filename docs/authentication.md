# Cognito sign-in and API authorization

The React app now signs in through Cognito Hosted UI using authorization code + PKCE (S256). The browser stores the temporary verifier/state in session storage, validates callback state, exchanges the code, and keeps the access token only in memory. It sends that token as a Bearer header on API requests. Tokens are never placed in API URLs or Terraform configuration. No app-client secret is used in this public browser client.

FastAPI verifies RS256 signatures against the configured pool's cached JWKS, expiry/issued-at, issuer, subject, client ID, `token_use=access`, and `gateway/access` scope. ID tokens do not authorize this API. Missing/invalid access tokens receive 401. Valid users without a required admin group receive 403. See [AWS token validation guidance](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-tokens-verifying-a-jwt.html) and [Cognito code exchange/PKCE](https://docs.aws.amazon.com/cognito/latest/developerguide/token-endpoint.html).

## Authorization boundaries

- Any signed-in user with the gateway scope: model discovery, chat, comparison (via `/v1/chat`).
- Cognito `admins` group: all `/v1/rag`, `/v1/agent`, and `/v1/metrics` routes. Documents and accounting remain a shared administrator workspace, not private per-user storage.
- Public: static web assets, `/auth/config` (public Cognito identifiers only), liveness/readiness endpoints. Interactive API docs/schema are disabled when auth is enabled.

These checks occur on the server even if a caller bypasses the React app. No client-provided tenant/user ID controls authorization. This release deliberately does not claim tenant-isolated RAG. Admins share all indexed documents. Standard users can see the Documents/Agent controls but the server rejects their use with an explicit authorization error.

## Terraform and AWS setup

The service Terraform root now creates a Cognito user pool, public web client, Hosted UI domain, `gateway/access` resource-server scope, and `admins` group. Registration is administrator-only; there is no public self-signup. Password policy requires 12 characters and mixed character classes. TOTP MFA is available but optional; require/enroll MFA according to your environment's policy before broader use.

1. Add `app_url = "https://ai.example.com"` to your ignored `infra/terraform/terraform.tfvars`. Use the actual HTTPS hostname covered by your ACM certificate, with no path or trailing slash. This variable is now required. Terraform registers the exact `https://ai.example.com/` callback/logout URL.
2. Your infrastructure administrator needs Cognito user-pool/client/domain/resource-server/group management permissions in addition to existing deployment permissions. The CI image-release role does not create these resources. The task needs no Cognito administration permissions; it fetches public JWKS over HTTPS through the existing outbound network.
3. Review `terraform plan` and apply it. Review the new Cognito resources and task-definition environment carefully. Outputs include `cognito_user_pool_id`, `cognito_client_id`, `cognito_issuer`, and `cognito_domain`.
4. Run the ECS release workflow after applying infrastructure. Terraform ignores service task-revision drift, so apply alone does not update an existing task. The next release uses the updated definition including `AUTH_ENABLED=true` and Cognito settings. Verify the service is actually running the new revision before treating it as authenticated.
5. In the Cognito console, open the pool → Users and create your interview account using an email and temporary password. Cognito email delivery quotas/configuration apply; configure SES if your usage requires it. Complete the first-login password-change flow through Hosted UI. Do not put passwords in Terraform, GitHub variables, chat, or command history.
6. For your administrator demo account, add it to the `admins` group in the Cognito console. Sign out/in afterward so a new token contains the group. Ordinary users should stay outside this group.
7. Open the app's HTTPS URL from an allowed ALB IP. Choose **Sign in with Cognito**, authenticate, and test chat. With your admin account, test document retrieval and agents too.

The Hosted UI domain prefix uses application name plus AWS account ID. Reuse/import existing resources only through an explicitly reviewed Terraform migration. Changing user-pool configuration can require replacement; check plans to avoid losing accounts. This Terraform configuration targets standard commercial AWS Region endpoints, not GovCloud/China/custom Cognito domains.

## Local development

Default `AUTH_ENABLED=false` preserves the localhost mock demo. Never use that mode for a publicly reachable paid gateway. ECS Terraform always injects true and does not allow disabling it through the generic environment map.

To test Cognito locally, add only the local URLs you need to Terraform:

```hcl
development_callback_urls = ["http://127.0.0.1:5173/"]
```

Apply the client change, then configure the ignored `.env` using Terraform outputs:

```dotenv
AUTH_ENABLED=true
COGNITO_ISSUER=https://cognito-idp.us-east-1.amazonaws.com/us-east-1_YOUR_POOL
COGNITO_CLIENT_ID=YOUR_PUBLIC_CLIENT_ID
COGNITO_DOMAIN=https://YOUR_PREFIX.auth.us-east-1.amazoncognito.com
COGNITO_SCOPE=gateway/access
```

Restart the gateway with `--env-file .env`, and run Vite on the exact registered origin. Its development proxy forwards `/auth` and `/v1` to FastAPI. Port 5173 must match; if Vite selects another port, stop the conflicting process and restart rather than using an unregistered callback. Remove local callback URLs when no longer needed. Public Cognito identifiers are not secrets, but tokens/passwords are.

## Session behavior and limits

Access tokens last 15 minutes. The app signs out locally on expiry or API 401 and unmounts the workspace. Refresh tokens and ID tokens returned by Cognito are discarded, not stored. Refreshing the browser also clears the in-memory access token; sign in again, typically using Cognito's existing login session. Sign out clears local state and visits Cognito's logout endpoint.

JWT validation is offline after key retrieval. Logout, account disablement, token revocation, or group removal does **not** immediately invalidate an already issued access token at this API; it can remain usable until expiry. Reauthenticate after group changes. This release does not implement a token revocation denylist, immediate session invalidation, or refresh rotation.

Keep TLS, ALB IP restrictions, provider budgets, and trusted-user access controls. Authentication alone does not add rate limits, hard spending caps, bot protection, tenant isolation, or full audit logging. A signed-in user can still consume paid model quota. The backend JWKS cache supports key rotation but still depends on outbound connectivity; retrieval failure denies access. Protect your app against XSS because browser-memory tokens are accessible to page scripts. No user prompts/tokens should be logged.

## Interview demo and tests

Show unauthenticated `/v1/models` returning 401, then the Hosted UI login redirect and authenticated chat. Explain the public-client PKCE flow and server-side claim/signature checks. Show an ordinary user receiving 403 for shared document/global usage routes, then sign in with the admin account to demonstrate authorized RAG/agents. Never show token values or passwords on screen.

Backend tests use generated RSA keys and real signed JWT verification with injected JWKS keys. They cover valid access, missing tokens, wrong signature/issuer/client/type/scope, expiry, admin authorization, and failed startup configuration. Frontend tests cover callback state, code exchange, Bearer headers, failed configuration, and expiry-related API rejection. Run the usual backend/frontend test/build commands. No real Cognito login or AWS resources are exercised by offline tests.

For cleanup, remove test users or destroy the demo pool through reviewed Terraform teardown with the service. Destroying the pool removes user accounts; export/review retention needs first. Do not delete a shared identity pool. Remove the temporary local callback URLs and any test accounts after the interview.
