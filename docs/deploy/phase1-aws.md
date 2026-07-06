# Phase 1 — AWS deploy checklist

> Run this when your AWS account/billing is ready. Phase 1 is **local-first**: it ends fully
> working via `docker compose`; this checklist is the "each phase ends deployable" path, to
> be executed (and later codified as Terraform in Phase 5) when you choose to go live.

## Target architecture (Phase 1)
```
Internet → App Runner (FastAPI container) → RDS Postgres (pgvector) 
                                          → ElastiCache Redis
Secrets  → AWS Secrets Manager (JWT secret, GOOGLE_API_KEY)
Traces   → (optional) OTLP endpoint / managed collector
```

## Prerequisites
- [ ] AWS account + IAM user with least-privilege deploy permissions
- [ ] ECR repository for the app image
- [ ] Domain (optional) for a friendly URL

## Steps
1. **Container image**
   - [ ] Add a `Dockerfile` (uv-based, `uvicorn portfoliopilot.api.app:app`).
   - [ ] Build, tag, push to ECR.
2. **Database (RDS Postgres, pgvector)**
   - [ ] Create RDS Postgres 16 in a **private** subnet; enable `vector` extension.
   - [ ] Run `alembic upgrade head` from a bastion/one-off task.
   - [ ] Run the seed (`python -m portfoliopilot.adapters.db.seed`) once.
3. **Cache (ElastiCache Redis)**
   - [ ] Create a Redis cluster in a private subnet.
   - [ ] Switch session store + rate limiter to the Redis adapters (env-driven).
4. **Secrets**
   - [ ] Put `JWT_SECRET`, `GOOGLE_API_KEY` in Secrets Manager; inject as env at runtime.
   - [ ] Never bake secrets into the image.
5. **App Runner service**
   - [ ] Point at the ECR image; set env (DATABASE_URL, REDIS_URL, model config, secrets).
   - [ ] Configure health check → `/health`.
   - [ ] Set autoscaling min/max; TLS is automatic.
6. **Networking**
   - [ ] App Runner VPC connector → private subnets for RDS/Redis.
   - [ ] Security groups: App Runner → Postgres 5432, Redis 6379 only.
7. **Observability (optional)**
   - [ ] Set `OTEL_EXPORTER_OTLP_ENDPOINT` to a collector; add Langfuse keys if used.
8. **Smoke test (the recruiter path)**
   - [ ] `GET /health` → ok
   - [ ] `GET /` renders chat; a P&L question streams a grounded answer
   - [ ] `GET /v1/pnl` returns the seeded portfolio's P&L

## Cost guardrails
- App Runner scales to a low floor; RDS/ElastiCache smallest instances.
- Set an AWS Budgets alert; keep monthly API spend ≤ ₹2k (ADR-006 degradation mode later).

## Azure equivalents (for interview breadth)
| AWS | Azure |
|---|---|
| App Runner | Container Apps |
| RDS Postgres | Azure Database for PostgreSQL |
| ElastiCache | Azure Cache for Redis |
| Secrets Manager | Key Vault |
| ECR | Azure Container Registry |
