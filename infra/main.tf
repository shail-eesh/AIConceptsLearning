# Terraform — PortfolioPilot AWS infrastructure (F10, ADR-006).
#
# CONCEPT: Infrastructure as Code (see docs/concepts/iac-terraform.md)
# The Phase-1 deploy checklist (docs/deploy/phase1-aws.md) as *code*: reviewable, versioned,
# reproducible. This is a scaffold — `terraform plan` compiles, but applying it needs real AWS
# credentials + a container image in ECR. Kept minimal and commented for learning.

terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

# --- Networking (minimal): private subnets for DB/cache would go here in a full build. ---
# Omitted for brevity; a production module would create a VPC, subnets, and security groups.

# --- Postgres (RDS, pgvector-capable) ---
resource "aws_db_instance" "postgres" {
  identifier            = "${var.project}-pg"
  engine                = "postgres"
  engine_version        = "16"
  instance_class        = var.db_instance_class
  allocated_storage     = 20
  db_name               = "portfoliopilot"
  username              = "pilot"
  password              = var.db_password # from a tfvars / Secrets Manager, never committed
  skip_final_snapshot   = true
  publicly_accessible   = false
  # After apply: enable the vector extension via a migration (CREATE EXTENSION vector).
}

# --- Redis (ElastiCache) ---
resource "aws_elasticache_cluster" "redis" {
  cluster_id           = "${var.project}-redis"
  engine               = "redis"
  node_type            = var.redis_node_type
  num_cache_nodes      = 1
  parameter_group_name = "default.redis7"
}

# --- App (App Runner from an ECR image) ---
resource "aws_apprunner_service" "api" {
  service_name = "${var.project}-api"
  source_configuration {
    image_repository {
      image_identifier      = var.image_uri # <account>.dkr.ecr.<region>.amazonaws.com/portfoliopilot:tag
      image_repository_type = "ECR"
      image_configuration {
        port = "8000"
        runtime_environment_variables = {
          APP_ENV = "prod"
          # DATABASE_URL / REDIS_URL / secrets injected via Secrets Manager in a full build.
        }
      }
    }
    auto_deployments_enabled = false
  }
  health_check_configuration {
    path     = "/health"
    protocol = "HTTP"
  }
}
