variable "alert_email" {
  type    = string
  default = null
}
variable "request_latency_alarm_ms" {
  type    = number
  default = 5000
}
variable "hourly_cost_alarm_usd" {
  type    = number
  default = 1
}
variable "hourly_token_alarm" {
  type    = number
  default = 100000
}
variable "trace_sample_rate" {
  type    = number
  default = 0.1
  validation {
    condition     = var.trace_sample_rate >= 0 && var.trace_sample_rate <= 1
    error_message = "Trace sampling must be between 0 and 1."
  }
}
variable "collector_image" {
  type    = string
  default = "public.ecr.aws/aws-observability/aws-otel-collector:v0.52.0"
}
locals {
  metric_dimensions = { Service = var.name, Environment = "production" }
  collector_config = yamlencode({
    receivers  = { otlp = { protocols = { http = { endpoint = "127.0.0.1:4318" } } } }
    processors = { memory_limiter = { check_interval = "1s", limit_mib = 100, spike_limit_mib = 20 }, batch = { timeout = "5s", send_batch_size = 128 } }
    exporters  = { awsxray = { region = var.region } }
    service    = { pipelines = { traces = { receivers = ["otlp"], processors = ["memory_limiter", "batch"], exporters = ["awsxray"] } } }
  })
  application_alarms = {
    server-errors = { metric = "ServerErrors", stat = "Sum", period = 300, threshold = 5 }
    model-errors  = { metric = "ModelErrors", stat = "Sum", period = 300, threshold = 5 }
    hourly-cost   = { metric = "KnownEstimatedCostUSD", stat = "Sum", period = 3600, threshold = var.hourly_cost_alarm_usd }
    hourly-tokens = { metric = "TotalTokens", stat = "Sum", period = 3600, threshold = var.hourly_token_alarm }
    unknown-costs = { metric = "UnknownCostAttempts", stat = "Sum", period = 900, threshold = 1 }
  }
}
resource "aws_iam_role_policy" "tracing" {
  role = aws_iam_role.task.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Effect = "Allow", Action = ["xray:PutTraceSegments", "xray:PutTelemetryRecords"], Resource = "*"
  }] })
}
resource "aws_sns_topic" "alerts" { name = "${var.name}-alerts" }
resource "aws_sns_topic_policy" "alerts" {
  arn = aws_sns_topic.alerts.arn
  policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Effect    = "Allow", Principal = { Service = "cloudwatch.amazonaws.com" }, Action = "sns:Publish", Resource = aws_sns_topic.alerts.arn,
    Condition = { StringEquals = { "aws:SourceAccount" = data.aws_caller_identity.current.account_id }, ArnLike = { "aws:SourceArn" = "arn:aws:cloudwatch:${var.region}:${data.aws_caller_identity.current.account_id}:alarm:${var.name}-*" } }
  }] })
}
resource "aws_sns_topic_subscription" "email" {
  count     = var.alert_email == null ? 0 : 1
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}
resource "aws_cloudwatch_metric_alarm" "application" {
  for_each            = local.application_alarms
  alarm_name          = "${var.name}-${each.key}"
  alarm_description   = "Gateway ${each.value.metric}; cost estimates are incomplete when unknown attempts exist. This is not a spending cap."
  namespace           = "AIGateway"
  metric_name         = each.value.metric
  statistic           = each.value.stat
  dimensions          = local.metric_dimensions
  period              = each.value.period
  threshold           = each.value.threshold
  evaluation_periods  = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}
resource "aws_cloudwatch_metric_alarm" "latency" {
  alarm_name                            = "${var.name}-request-latency"
  namespace                             = "AIGateway"
  metric_name                           = "RequestLatencyMs"
  extended_statistic                    = "p95"
  dimensions                            = local.metric_dimensions
  period                                = 300
  threshold                             = var.request_latency_alarm_ms
  evaluation_periods                    = 3
  datapoints_to_alarm                   = 2
  comparison_operator                   = "GreaterThanThreshold"
  evaluate_low_sample_count_percentiles = "ignore"
  treat_missing_data                    = "notBreaching"
  alarm_actions                         = [aws_sns_topic.alerts.arn]
  ok_actions                            = [aws_sns_topic.alerts.arn]
}
resource "aws_cloudwatch_metric_alarm" "targets" {
  alarm_name          = "${var.name}-no-healthy-targets"
  namespace           = "AWS/ApplicationELB"
  metric_name         = "HealthyHostCount"
  statistic           = "Minimum"
  dimensions          = { LoadBalancer = aws_lb.app.arn_suffix, TargetGroup = aws_lb_target_group.app.arn_suffix }
  period              = 60
  threshold           = 1
  evaluation_periods  = 3
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "breaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}
resource "aws_cloudwatch_dashboard" "app" {
  dashboard_name = var.name
  dashboard_body = jsonencode({ widgets = [
    { type = "metric", x = 0, y = 0, width = 12, height = 6, properties = { title = "API traffic and errors", region = var.region, period = 300, stat = "Sum", metrics = [for m in ["Requests", "ServerErrors", "ClientErrors"] : ["AIGateway", m, "Service", var.name, "Environment", "production"]] } },
    { type = "metric", x = 12, y = 0, width = 12, height = 6, properties = { title = "Request / model latency (ms)", region = var.region, period = 300, stat = "p95", metrics = [for m in ["RequestLatencyMs", "ModelLatencyMs"] : ["AIGateway", m, "Service", var.name, "Environment", "production"]] } },
    { type = "metric", x = 0, y = 6, width = 12, height = 6, properties = { title = "Provider tokens (mock excluded)", region = var.region, period = 300, stat = "Sum", metrics = [for m in ["InputTokens", "OutputTokens"] : ["AIGateway", m, "Service", var.name, "Environment", "production"]] } },
    { type = "metric", x = 12, y = 6, width = 12, height = 6, properties = { title = "Known estimated USD (not provider billing)", region = var.region, period = 3600, stat = "Sum", metrics = [["AIGateway", "KnownEstimatedCostUSD", "Service", var.name, "Environment", "production"]] } },
    { type = "metric", x = 0, y = 12, width = 12, height = 6, properties = { title = "Attempts, failures, fallbacks and unknown charges", region = var.region, period = 300, stat = "Sum", metrics = [for m in ["ModelAttempts", "ModelErrors", "FallbackAttempts", "UnknownCostAttempts"] : ["AIGateway", m, "Service", var.name, "Environment", "production"]] } },
    { type = "metric", x = 12, y = 12, width = 12, height = 6, properties = { title = "ECS CPU / memory (%)", region = var.region, period = 300, stat = "Average", metrics = [for m in ["CPUUtilization", "MemoryUtilization"] : ["AWS/ECS", m, "ClusterName", aws_ecs_cluster.app.name, "ServiceName", var.name]] } },
    { type = "metric", x = 0, y = 18, width = 12, height = 6, properties = { title = "Healthy ALB targets", region = var.region, period = 60, stat = "Minimum", metrics = [["AWS/ApplicationELB", "HealthyHostCount", "LoadBalancer", aws_lb.app.arn_suffix, "TargetGroup", aws_lb_target_group.app.arn_suffix]] } },
    { type = "log", x = 12, y = 18, width = 12, height = 6, properties = { title = "Recent errors (sanitized)", region = var.region, view = "table", query = "SOURCE '${aws_cloudwatch_log_group.app.name}' | fields @timestamp, event, route, status, provider, outcome, trace_id | filter status >= 500 or outcome = 'error' | sort @timestamp desc | limit 30" } }
  ] })
}
output "dashboard_url" { value = "https://${var.region}.console.aws.amazon.com/cloudwatch/home?region=${var.region}#dashboards/dashboard/${aws_cloudwatch_dashboard.app.dashboard_name}" }
output "alerts_topic_arn" { value = aws_sns_topic.alerts.arn }
