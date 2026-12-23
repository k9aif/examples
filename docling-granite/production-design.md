# Docling · Granite · Forms processing in production (AWS)

Status: proposal for review (2026-12-10). The demo on examples.k9x.ai runs on one workstation and one Mac mini;
this is how the same application would run for an organisation, with many users at once, on AWS as the example
cloud. The application code does not change shape: the same orchestrator, squad and agents, the same governance.
What changes is where each part runs and which K9-AIF building block backs it.

## 1. What has to hold

| Need | Target (to confirm with the business) |
|---|---|
| Concurrent users | hundreds at once; bursts at month end (invoices) |
| Volume | 10k to 100k pages a day |
| Latency | interactive upload: result in under 30 s for a 1 to 3 page document; batch: hours are fine |
| Governance | k9x Shield and a guardian model on every agent, fail closed; nothing reaches a model unscreened |
| Human review | every extraction that fails a business rule goes to a person (K9X HIL), with the document attached |
| Data | documents and results kept only as long as the process needs; encrypted at rest and in transit; nothing in logs |
| Identity | every request belongs to a signed-in user and session; the audit trail names who and which session |

## 2. From the demo to production

| Concern | Demo (today) | Production |
|---|---|---|
| Page and API | one container on PowerAI | ECS Fargate service behind an Application Load Balancer, 2+ tasks across availability zones |
| Edge | Cloudflare Tunnel | CloudFront + AWS WAF (rate limits, bot control, size limits) |
| Users and sessions | anonymous cookie, fingerprint shown | sign-in through the organisation's identity provider (Cognito or OIDC: K9-AIF `OIDCAuthenticator`); sessions in ElastiCache Redis (`RedisSessionStore`) |
| Router | `K9EventRouter` with `router.yaml`, `messaging: off`: every request enters here, all in one process, no Kafka (k9-aif 1.38.0) | `K9EventRouter` in the web tasks: every request enters here, `admit()` signs the identity; `router.yaml` with `messaging: on` publishes to the route's Amazon MSK (Kafka) domain topic; each route names its topic, or the Router refuses to start (k9-aif 1.39.0) |
| Job queue | in memory, 1 running, 5 waiting | the MSK domain topics; orchestrator workers consume them; per-user and per-tenant quotas |
| Orchestration | in the web process | separate ECS service of orchestrator workers consuming the queue (`IntakeOrchestrator`, unchanged); scale on queue depth |
| Uploaded documents | job folder, deleted after the job | S3 bucket, SSE-KMS, lifecycle rule deletes after 1 day; documents travel as S3 links (`S3ObjectStorageAdapter`, large-event links) |
| Results | memory, 1 hour | ElastiCache Redis with a TTL (results), plus the caller's own system of record if it keeps them |
| Granite Docling V2 2B | Docling Serve on the Mac mini | Docling Serve (CPU pods: layout, orchestration) calling Granite Docling on vLLM GPU pods |
| Granite Vision 5.0 4B | MLX server on the Mac mini | vLLM GPU pods, OpenAI-compatible API (the app's `.env` only changes host) |
| Guardian model | Granite Guardian 8B on Ollama | Granite Guardian on vLLM GPU pods (or another guardian model the organisation runs); fail closed |
| Human review | red "HIL review" flag | `RequiresHIL` from a rules step (K9-AIF `K9RulesAgent`); the orchestrator publishes the K9X HIL task (`k9x.hil.task/v1`, S3 document attached) to MSK topic `hil.requests.<queue>`; the decision returns on `hil.replies.*` through the Router |
| Paused HIL flows | (none: the demo only flags) | Amazon RDS PostgreSQL, `hil_pending` (`RoutingStateStore` on `PostgresDatabaseStorage`), shared by the orchestrators (write when a flow pauses) and the Router (finds and claims it by `correlation_id` when the decision arrives); not Redis: a review can wait days |
| Quality checks | sample invoices checked against their recorded correct values; a second reading for documents with no recorded values (handwritten samples, uploads, non-invoice packet pages) | **Non-prod (testing):** a test set with recorded correct values, re-run before every release (a model, prompt or rule change); every reviewer's correction becomes a new test case. **Prod (live documents, no recorded answers):** a second reading on every document, as for an upload in the demo (it can be limited to risky documents to save cost: handwriting, poor scans, a failed rule, high value); business rules and vendor-master links on every document; a person reviews every failure |
| Secrets | `.env` | AWS Secrets Manager (`AwsSecretAdapter`) |
| Monitoring | logs; K9X Signals record of every request (`signals:`, a JSON-lines file or Kafka; metadata only) | CloudWatch (`CloudWatchMonitor`); every request's path as OpenTelemetry traces (`OTelSignalSink`, the same `signals:` block with `sink: otel`, to the organisation's collector), metadata only |

## 3. Deployment

The picture on the page's Production tab is `webui/diagrams/docling-granite-aws.svg` (drawn by
`webui/diagrams/make_aws_diagram.py`); the same picture as Mermaid, to download and customize, is
`webui/diagrams/docling-granite-aws.mmd`. Change the generator, the Mermaid file and this section together.

```plantuml
@startuml
skinparam shadowing false
skinparam defaultFontName Inter
actor User
node "CloudFront + AWS WAF" as edge
cloud "AWS account, one VPC, private subnets" {
  node "ALB" as alb
  node "ECS Fargate: web/API (2+ tasks)" as web
  node "Router (K9EventRouter)\nadmit(), router.yaml\nmessaging: on" as rtr
  queue "Amazon MSK (Kafka)\ndomain topics" as q
  queue "Amazon MSK (Kafka)\nhil.requests.<queue>" as hq
  node "ECS Fargate: orchestrator workers\n(IntakeOrchestrator, EmbeddingOrchestrator,\nsquads, agents, k9x Shield)" as orch
  database "ElastiCache Redis\nsessions, results (TTL)" as redis
  database "Amazon RDS PostgreSQL\nhil_pending (paused flows)" as pg
  storage "S3 (SSE-KMS)\nuploads, 1-day lifecycle" as s3
  node "EKS CPU node group" as cpu {
    component "Docling Serve (CPU pods)" as dsrv
  }
  node "EKS GPU node group (g6 / g6e), one pool per model" as gpu {
    component "vLLM: Granite Docling V2 2B" as vdoc
    component "vLLM: Granite Vision 5.0 4B" as vvis
    component "vLLM: Granite Guardian" as vgrd
    component "Granite Embedding 748M (own pods)" as vemb
  }
  node "K9X HIL" as hil
}
User --> edge : HTTPS
edge --> alb
alb --> web
web --> redis
web --> s3 : upload
web --> rtr : call
rtr --> q : publish
q --> orch
orch --> dsrv : convert
dsrv --> vdoc : page images
orch --> vvis : page image + text
orch --> vgrd : screen every agent's in and out
orch --> vemb : page search
orch --> redis : result
orch --> hq : review task (RequiresHIL)
orch --> pg : pause
rtr --> pg : resume by correlation_id
hq --> hil : task
hil --> hq : decision (hil.replies.*)
hq --> rtr : resumes the flow
@enduml
```

## 4. Serving the models for concurrent traffic

The models are the expensive, slow part, so they are sized on their own, apart from the web tier.

| Model | Serving | Why | Scales on |
|---|---|---|---|
| Granite Docling V2 2B | vLLM on GPU (NVIDIA L4 24 GB, `g6`), behind Docling Serve | continuous batching serves many pages at once on one GPU | pending pages (KEDA on queue depth), GPU utilisation |
| Granite Vision 5.0 4B | vLLM on GPU (`g6`), OpenAI-compatible | same; the app calls it through the K9 Model Router (`llm_invoke`, `vision` capability) | requests waiting, GPU utilisation |
| Granite Guardian | vLLM on GPU (`g6`) | every agent's input and output goes through it: the most-called model | requests waiting |
| Granite Embedding 748M Vision R2 | its own GPU pods (a multi-vector page-image model; serving stack to confirm) | Find pages: embeds the packet once, then each question | requests waiting |
| Docling Serve | CPU pods | layout, splitting pages, assembling results | CPU, pages waiting |

- **One model per GPU pool**, so a burst of large documents can't starve Guardian (which every step needs).
- **Minimum one warm pod per model** in business hours (no cold start in front of a user); scale to zero overnight
  for batch-only tenants.
- **Throughput is measured, not assumed:** load-test each model on the chosen instance type (pages a minute per GPU
  at a target latency) before sizing; the demo measured 4.4 s a page for Granite Docling V2 2B on one Mac mini,
  which is a floor, not a production number.
- **Alternatives:** Amazon SageMaker real-time endpoints with autoscaling (less to operate, more per hour); a managed
  guardrail service in place of a self-hosted guardian model, if the organisation prefers. The application only
  changes endpoints in configuration.

## 5. Sessions and the audit trail

- A user signs in (OIDC); `BaseRouter.admit()` verifies the token and signs the identity into every job
  (`security.identity.mode: signed`), so each agent call carries who and which session; payload claims are ignored.
- The session lives in Redis (`RedisSessionStore`): any web task can serve any request; the page shows the session
  reference, as the demo does.
- Each job gets a correlation id that follows it through the queue, every agent, every model call and any HIL task;
  CloudWatch and the traces are searchable by user, session and job.
- Per-user and per-tenant quotas at the edge (WAF) and at the queue: the demo's "1 running, 5 waiting" becomes a
  configured policy per tenant.

## 6. Data: kept only as long as needed

| Data | Where | Kept |
|---|---|---|
| Uploaded document | S3, SSE-KMS | 1 day (lifecycle), or until the HIL task closes |
| Page images, Docling text | inside the job only | not stored |
| Extracted JSON | Redis | TTL (for example 24 h); copied to the caller's system when accepted |
| HIL review task | K9X HIL (its own database) | per the organisation's records policy |
| Logs and traces | CloudWatch | job, user, timings, decisions; never document text |

## 7. Order of work

1. Containers for the web/API and the orchestrator workers (today's code, split in two processes).
2. The Router with `router.messaging: on` and MSK topics; Redis in place of the in-memory results; S3 in place of job folders.
3. vLLM GPU pools for the three Granite models; load tests; autoscaling policies.
4. Sign-in (OIDC), signed identity, quotas.
5. Business rules as a rules step (`K9RulesAgent`) raising `RequiresHIL`; K9X HIL connected.
6. Monitoring, dashboards and alarms; a runbook.

## Open questions

1. Expected volume and peak concurrency (sizes the GPU pools).
2. One Router process per web task, or a separate Router service? (`router.messaging: on` either way in production.)
3. Self-hosted Granite Guardian, or the organisation's own guardrail service?
4. How long may documents and results be kept, and where must they stay (region, tenancy)?
