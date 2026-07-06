# Terraform input variables. Real values come from a gitignored *.tfvars or CI secrets.

variable "aws_region" {
  type    = string
  default = "ap-south-1" # Mumbai — Indian-markets project
}

variable "project" {
  type    = string
  default = "portfoliopilot"
}

variable "db_instance_class" {
  type    = string
  default = "db.t4g.micro" # smallest; cost guardrail (ADR-006)
}

variable "redis_node_type" {
  type    = string
  default = "cache.t4g.micro"
}

variable "db_password" {
  type      = string
  sensitive = true
}

variable "image_uri" {
  type        = string
  description = "ECR image URI for the API container"
}
