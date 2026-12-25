variable "development_callback_urls" {
  description = "Optional exact local Vite callback URLs for development against this pool."
  type        = list(string)
  default     = []
  validation {
    condition     = alltrue([for u in var.development_callback_urls : contains(["http://localhost:5173/", "http://127.0.0.1:5173/"], u)])
    error_message = "Only the explicit localhost/127.0.0.1 Vite callback URLs are permitted."
  }
}
data "aws_caller_identity" "current" {}
variable "app_url" {
  description = "HTTPS application origin without trailing slash; must match certificate/DNS."
  type        = string
  validation {
    condition     = can(regex("^https://[A-Za-z0-9.-]+$", var.app_url))
    error_message = "Use the exact HTTPS application origin, without trailing slash or path."
  }
}
resource "aws_cognito_user_pool" "app" {
  name                     = var.name
  username_attributes      = ["email"]
  auto_verified_attributes = ["email"]
  admin_create_user_config { allow_admin_create_user_only = true }
  password_policy {
    minimum_length                   = 12
    require_lowercase                = true
    require_uppercase                = true
    require_numbers                  = true
    require_symbols                  = true
    temporary_password_validity_days = 3
  }
  mfa_configuration = "OPTIONAL"
  software_token_mfa_configuration { enabled = true }
  account_recovery_setting {
    recovery_mechanism {
      name     = "verified_email"
      priority = 1
    }
  }
}
resource "aws_cognito_resource_server" "api" {
  identifier   = "gateway"
  name         = "Gateway API"
  user_pool_id = aws_cognito_user_pool.app.id
  scope {
    scope_name        = "access"
    scope_description = "Access the gateway API"
  }
}
resource "aws_cognito_user_pool_client" "web" {
  name                                 = "${var.name}-web"
  user_pool_id                         = aws_cognito_user_pool.app.id
  generate_secret                      = false
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_flows                  = ["code"]
  allowed_oauth_scopes                 = ["openid", "email", "gateway/access"]
  supported_identity_providers         = ["COGNITO"]
  callback_urls                        = concat(["${var.app_url}/"], var.development_callback_urls)
  logout_urls                          = concat(["${var.app_url}/"], var.development_callback_urls)
  prevent_user_existence_errors        = "ENABLED"
  enable_token_revocation              = true
  access_token_validity                = 15
  id_token_validity                    = 15
  refresh_token_validity               = 1
  token_validity_units {
    access_token  = "minutes"
    id_token      = "minutes"
    refresh_token = "days"
  }
  depends_on = [aws_cognito_resource_server.api]
}
resource "aws_cognito_user_pool_domain" "app" {
  domain       = "${var.name}-${data.aws_caller_identity.current.account_id}"
  user_pool_id = aws_cognito_user_pool.app.id
}
resource "aws_cognito_user_group" "admins" {
  name         = "admins"
  user_pool_id = aws_cognito_user_pool.app.id
  description  = "Administrators allowed to use shared documents, agents and global metrics"
}
output "cognito_user_pool_id" { value = aws_cognito_user_pool.app.id }
output "cognito_client_id" { value = aws_cognito_user_pool_client.web.id }
output "cognito_issuer" { value = "https://${aws_cognito_user_pool.app.endpoint}" }
output "cognito_domain" { value = "https://${aws_cognito_user_pool_domain.app.domain}.auth.${var.region}.amazoncognito.com" }
