variable "region" {
  type    = string
  default = "us-east-1"
}
variable "name" {
  type    = string
  default = "ai-gateway-demo"
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,19}$", var.name))
    error_message = "Use 3-20 lowercase letters, numbers or hyphens, starting with a letter."
  }
}
variable "image_uri" {
  type = string
  validation {
    condition     = can(regex("@sha256:[a-f0-9]{64}$", var.image_uri))
    error_message = "Use an immutable ECR image URI with a sha256 digest."
  }
}
variable "vpc_id" { type = string }
variable "public_subnet_ids" {
  type = list(string)
  validation {
    condition     = length(var.public_subnet_ids) >= 2
    error_message = "ALB needs public subnets in at least two availability zones."
  }
}
variable "private_subnet_ids" {
  type = list(string)
  validation {
    condition     = length(var.private_subnet_ids) >= 2
    error_message = "Provide private subnets in at least two availability zones with outbound connectivity."
  }
}
variable "certificate_arn" { type = string }
variable "allowed_cidrs" {
  type = list(string)
  validation {
    condition     = length(var.allowed_cidrs) > 0 && alltrue([for c in var.allowed_cidrs : can(cidrnetmask(c)) && c != "0.0.0.0/0"])
    error_message = "Specify restricted IPv4 CIDRs, for example your public IP/32; unrestricted ingress is not allowed."
  }
}
variable "environment" {
  type    = map(string)
  default = {}
  validation {
    condition     = alltrue([for k in keys(var.environment) : contains(["OPENAI_MODELS", "BEDROCK_MODELS", "ROUTING_MODEL_ORDER", "MODEL_PRICING_JSON", "RAG_ENABLED", "RAG_S3_BUCKET", "OPENSEARCH_URL", "OPENSEARCH_INDEX"], k)])
    error_message = "Only non-secret application configuration is allowed here."
  }
}
variable "openai_secret_arn" {
  type    = string
  default = null
}
variable "secret_kms_key_arn" {
  type    = string
  default = null
}
variable "bedrock_resource_arns" {
  type    = list(string)
  default = []
}
variable "rag_bucket_arn" {
  type    = string
  default = null
}
variable "opensearch_collection_arn" {
  type    = string
  default = null
}
