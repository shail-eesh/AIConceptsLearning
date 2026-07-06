# Concept: Infrastructure as Code (Terraform) & eval-gated deployment

## What it is
Provisioning cloud infrastructure with **version-controlled, reviewable code** (Terraform)
instead of clicking in a console, and wiring an **eval-gated deployment** pipeline (tests →
evals → deploy). The app also ships as a reproducible **Docker image**.

## Where implemented
- Terraform: `infra/main.tf` (RDS Postgres, ElastiCache Redis, App Runner), `infra/variables.tf`.
- Image: `Dockerfile` (uv-based, non-root, lockfile installs).
- Pipeline: `.github/workflows/ci.yml` (the eval gate; deploy step added when hosting is live).
- Checklist: `docs/deploy/phase1-aws.md`; Azure mapping in the README + deploy doc.
- Grep marker: `# CONCEPT: Infrastructure as Code`.

## How it works here
`infra/main.tf` declares the AWS stack — RDS Postgres (pgvector-capable), ElastiCache Redis,
and App Runner running the container image — with inputs (region, instance sizes, secrets) in
`variables.tf`. It's a **scaffold**: `terraform plan` compiles, but applying it needs real AWS
credentials + a pushed ECR image (not done in this environment). The `Dockerfile` builds a
slim, non-root image installing from `uv.lock` for reproducibility; migrations run as a
separate one-off task, not at container start. The CI pipeline already gates on lint → types →
import boundaries → unit → integration → **evals**; the deploy step slots in after the gate.

## Why this design
ADR-006: infrastructure and deployment are code, reviewed and reproducible — the same
discipline as the app. The eval gate makes "a prompt/model change that drops accuracy blocks
the deploy" real: quality is a release criterion, not an afterthought. Cost guardrails
(smallest instances, region `ap-south-1`) keep the demo cheap.

## Pros / Cons
- **Pros:** reproducible, reviewable infra; no console drift; the whole path (code → image →
  infra → deploy) is versioned; eval-gated deploys catch silent quality regressions.
- **Cons:** Terraform state management + IAM are real operational surface; a scaffold isn't a
  full production module (no VPC/subnet/secrets wiring here); cloud costs once applied.

## Alternatives
- **Click-ops in the console:** fast once, but unreproducible and drifts — the thing IaC
  exists to prevent.
- **CloudFormation / CDK / Pulumi:** all valid; Terraform is cloud-agnostic and the most
  widely recognized, which suits the "document the Azure equivalent too" goal.
- **Serverless framework / Docker Compose in prod:** Compose is dev-only here; a managed
  runtime (App Runner) is the production target.

## Interview Q&A
- **Q:** How is the system deployed reproducibly? **A:** A `Dockerfile` builds from the uv
  lockfile, Terraform provisions RDS/ElastiCache/App Runner, and CI gates every change — code,
  image, and infra are all versioned and reviewed.
- **Q:** What's "eval-gated deployment"? **A:** The pipeline runs the golden-set evals before
  deploy; if accuracy drops below threshold the deploy fails — the LLM-era equivalent of a
  failing test gate (ADR-006).
- **Q:** Why Terraform over CDK/CloudFormation? **A:** Cloud-agnostic and widely recognized,
  which pairs with documenting the Azure-equivalent stack for interview breadth. Any of them is
  defensible; the point is IaC, not click-ops.
