# Document RAG with S3 and OpenSearch

This milestone adds UTF-8 `.txt` and `.md` uploads (maximum 12,000 characters), overlapping text chunks, lexical retrieval using OpenSearch BM25, and live-model answers with numbered source references. It does not implement PDF parsing, vector embeddings, semantic search, or a Bedrock Knowledge Base. S3 stores original documents; OpenSearch stores searchable chunk text and provenance. No embedding model or embedding charges are required.

## AWS resources

Use a dedicated demo environment in one chosen AWS Region:

1. Create a private S3 bucket. Keep Block Public Access enabled, use default server-side encryption, and deny non-TLS requests. Grant the runtime identity `s3:PutObject` on `arn:aws:s3:::YOUR_BUCKET/rag/*`. This application does not download objects or issue presigned URLs. Add separately scoped read/delete permissions to your administrative identity for inspection and cleanup. If you select customer-managed KMS encryption, grant the appropriate KMS permissions too.
2. Create an **Amazon OpenSearch Serverless SEARCH collection**, with an encryption policy, network policy, and data access policy. This implementation uses a SEARCH collection, not a vector collection. It indexes each uploaded file as one document with nested chunks and an explicit document ID. Do not switch collection type without checking API compatibility.
3. Grant the gateway IAM identity `aoss:APIAccessAll` scoped to your collection ARN. Separately, grant its role ARN access in the Serverless data access policy: `aoss:DescribeIndex`, `aoss:ReadDocument`, and `aoss:WriteDocument` for `index/YOUR_COLLECTION/gateway-documents`. Give the setup identity `aoss:CreateIndex` for that index when initializing it. IAM permissions alone are insufficient; network and data access policies must also permit access.
4. Prefer a private collection with an OpenSearch Serverless VPC endpoint; run the gateway in a connected VPC/VPN. A laptop cannot reach a private endpoint without connectivity. For a temporary laptop demo, an allowed public collection endpoint still requires SigV4 authentication and restrictive IAM/data access policies. Never make the S3 bucket public.
5. Configure a live OpenAI or Bedrock text model using [the provider guide](live-providers.md). Bedrock generation requires model access and `bedrock:InvokeModel`; OpenAI requires a server-side API key and API billing. Retrieved passages are sent to the selected provider, so use documents you are authorized to share with it.

See the AWS documentation for [Serverless client setup](https://docs.aws.amazon.com/opensearch-service/latest/developerguide/serverless-clients.html), [data access policies](https://docs.aws.amazon.com/opensearch-service/latest/developerguide/serverless-data-access.html), and [troubleshooting permissions](https://docs.aws.amazon.com/opensearch-service/latest/developerguide/serverless-troubleshooting.html).

## Local configuration

Use AWS SSO or another short-lived identity with the permissions above. No new service API key is required for S3/OpenSearch; both use AWS credentials through Boto3 and SigV4 (`aoss`). Add to your ignored `.env`:

```dotenv
RAG_ENABLED=true
AWS_REGION=us-east-1
AWS_PROFILE=interview-demo
RAG_S3_BUCKET=your-private-demo-bucket
OPENSEARCH_URL=https://your-collection-endpoint.us-east-1.aoss.amazonaws.com
OPENSEARCH_INDEX=gateway-documents
```

Install dependencies and create the index once, using the setup identity:

```bash
source .venv/bin/activate
python -m pip install -e './services/gateway[dev]'
aws sso login --profile interview-demo
python -m gateway.rag
```

The index command reads `.env` and creates the nested chunk mapping from `INDEX_MAPPING`. It does not create the collection, policies, or bucket. An existing index produces an error; do not delete production data to rerun it. Use a new index name if you need a fresh schema.

Restart the gateway with `.env` loaded:

```bash
python -m uvicorn gateway.main:app --env-file .env --reload --host 127.0.0.1 --port 8000
```

Run the React app as described in the README. Choose **Documents**, upload a small `.txt` or `.md` file, select a live model, and ask a question using terms present in the file. Open each retrieved source to see the filename, chunk number, document ID, and excerpt. Index visibility is eventually consistent; wait and retry if a newly uploaded document is not found immediately.

## API and behavior

- `GET /v1/rag/status`: configuration state and retrieval strategy; not an AWS connectivity test.
- `POST /v1/rag/documents`: JSON `{ "name": "guide.txt", "text": "Fargate runs containers without managing servers." }`. The browser reads and decodes the local file before upload.
- `POST /v1/rag/query`: JSON `{ "question": "What does Fargate do?", "model": "openai/YOUR_MODEL" }`. Also accepts `model: "auto"` and explicit `allow_fallback: true`; the UI keeps fallback off by default. Generation goes through the existing cost/routing layer.

No matching lexical passages means no generation call. Nonempty matches are not guaranteed relevant: the model is instructed to abstain if evidence is insufficient. Retrieved documents are untrusted input; prompt instructions reduce but do not eliminate prompt-injection risk. No model tools are exposed. Citation IDs are checked against retrieved sources; factual entailment is not automatically verified. Invalid or missing references produce a warning rather than a claim of verified grounding.

## Scope, costs, and cleanup

This is a **single shared local workspace**, with no authenticated tenants, document ACLs, or per-user index isolation. All uploaded documents can participate in retrieval. Keep the gateway bound to localhost. Do not expose it as a multi-user service until authentication, server-derived tenant boundaries, ingestion limits, and authorization are implemented. Never upload confidential company material for an interview demo.

S3/OpenSearch storage, requests, Serverless capacity, network endpoints, and model generation may incur charges even when idle. No AWS resources are provisioned by this code. Review regional costs in your AWS account before creating them. Existing cost metrics cover model generation estimates only, not S3/OpenSearch charges.

Uploads store S3 first and then index all chunks in one OpenSearch document. On an indexing failure or timeout, the S3 source is retained because indexing outcome may be unknown. Retrying creates a new document ID and can duplicate data. There is no upload deduplication, deletion UI, ingestion job queue, durable audit log, or automatic rollback. Inspect and remove failed/duplicate records using an administrative identity.

When finished, remove the demo index/collection, associated policies and VPC endpoints as appropriate, and S3 objects (including old versions if enabled), then remove the bucket. Review account billing to confirm no resources remain. Do not remove shared infrastructure.

Offline tests exercise storage calls, retrieval queries, citations, no-match behavior, validation, and sanitized errors with test doubles. Live S3/OpenSearch integration requires your resources and credentials and has not been verified by those tests.
