resource "aws_security_group" "alb" {
  name_prefix = "${var.name}-alb-"
  vpc_id      = var.vpc_id
  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = var.allowed_cidrs
  }
  egress {
    from_port   = 8000
    to_port     = 8000
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
resource "aws_security_group" "task" {
  name_prefix = "${var.name}-task-"
  vpc_id      = var.vpc_id
  ingress {
    from_port       = 8000
    to_port         = 8000
    protocol        = "tcp"
    security_groups = [aws_security_group.alb.id]
  }
  egress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
resource "aws_lb" "app" {
  name               = var.name
  load_balancer_type = "application"
  subnets            = var.public_subnet_ids
  security_groups    = [aws_security_group.alb.id]
  idle_timeout       = 240
}
resource "aws_lb_target_group" "app" {
  name                 = var.name
  port                 = 8000
  protocol             = "HTTP"
  target_type          = "ip"
  vpc_id               = var.vpc_id
  deregistration_delay = 30
  health_check {
    path                = "/health/live"
    matcher             = "200"
    healthy_threshold   = 2
    unhealthy_threshold = 3
  }
}
resource "aws_lb_listener" "https" {
  load_balancer_arn = aws_lb.app.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = var.certificate_arn
  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.app.arn
  }
}
resource "aws_cloudwatch_log_group" "app" {
  name              = "/ecs/${var.name}"
  retention_in_days = 7
}
resource "aws_ecs_cluster" "app" { name = var.name }
locals {
  trust = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Principal = { Service = "ecs-tasks.amazonaws.com" }, Action = "sts:AssumeRole" }] })
}
resource "aws_iam_role" "execution" {
  name_prefix        = "${var.name}-exec-"
  assume_role_policy = local.trust
}
resource "aws_iam_role_policy_attachment" "execution" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}
resource "aws_iam_role_policy" "secrets" {
  count = var.openai_secret_arn == null ? 0 : 1
  role  = aws_iam_role.execution.id
  policy = jsonencode({ Version = "2012-10-17", Statement = concat(
    [{ Effect = "Allow", Action = ["secretsmanager:GetSecretValue"], Resource = [var.openai_secret_arn] }],
    var.secret_kms_key_arn == null ? [] : [{ Effect = "Allow", Action = ["kms:Decrypt"], Resource = [var.secret_kms_key_arn] }]
  ) })
}
resource "aws_iam_role" "task" {
  name_prefix        = "${var.name}-task-"
  assume_role_policy = local.trust
}
resource "aws_iam_role_policy" "runtime" {
  count = length(var.bedrock_resource_arns) > 0 || var.rag_bucket_arn != null || var.opensearch_collection_arn != null ? 1 : 0
  role  = aws_iam_role.task.id
  policy = jsonencode({ Version = "2012-10-17", Statement = concat(
    length(var.bedrock_resource_arns) == 0 ? [] : [{ Effect = "Allow", Action = ["bedrock:InvokeModel"], Resource = var.bedrock_resource_arns }],
    var.rag_bucket_arn == null ? [] : [{ Effect = "Allow", Action = ["s3:PutObject"], Resource = ["${var.rag_bucket_arn}/rag/*"] }],
    var.opensearch_collection_arn == null ? [] : [{ Effect = "Allow", Action = ["aoss:APIAccessAll"], Resource = [var.opensearch_collection_arn] }]
  ) })
}
resource "aws_ecs_task_definition" "app" {
  family                   = var.name
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "512"
  memory                   = "1024"
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.task.arn
  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "X86_64"
  }
  container_definitions = jsonencode([{
    name             = "gateway", image = var.image_uri, essential = true, user = "10001", readonlyRootFilesystem = true,
    portMappings     = [{ containerPort = 8000, protocol = "tcp" }],
    environment      = [for k, v in merge(var.environment, { AWS_REGION = var.region, WEB_DIST = "/app/web", AUTH_ENABLED = "true", COGNITO_ISSUER = "https://${aws_cognito_user_pool.app.endpoint}", COGNITO_CLIENT_ID = aws_cognito_user_pool_client.web.id, COGNITO_DOMAIN = "https://${aws_cognito_user_pool_domain.app.domain}.auth.${var.region}.amazoncognito.com", COGNITO_SCOPE = "gateway/access", TELEMETRY_ENABLED = "true", OTEL_SERVICE_NAME = var.name, DEPLOYMENT_ENVIRONMENT = "production", TRACE_SAMPLE_RATE = tostring(var.trace_sample_rate), OTEL_EXPORTER_OTLP_TRACES_ENDPOINT = "http://127.0.0.1:4318/v1/traces" }) : { name = k, value = v }],
    secrets          = var.openai_secret_arn == null ? [] : [{ name = "OPENAI_API_KEY", valueFrom = var.openai_secret_arn }],
    logConfiguration = { logDriver = "awslogs", options = { awslogs-group = aws_cloudwatch_log_group.app.name, awslogs-region = var.region, awslogs-stream-prefix = "gateway" } },
    healthCheck      = { command = ["CMD-SHELL", "python -c \"import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=3)\""], interval = 30, timeout = 5, retries = 3, startPeriod = 30 }
    }, {
    name              = "otel-collector", image = var.collector_image, essential = false,
    memoryReservation = 128, command = ["--config=env:OTEL_CONFIG"],
    environment       = [{ name = "OTEL_CONFIG", value = local.collector_config }, { name = "AWS_REGION", value = var.region }],
    logConfiguration  = { logDriver = "awslogs", options = { awslogs-group = aws_cloudwatch_log_group.app.name, awslogs-region = var.region, awslogs-stream-prefix = "collector" } }
  }])
}
resource "aws_ecs_service" "app" {
  name                               = var.name
  cluster                            = aws_ecs_cluster.app.id
  task_definition                    = aws_ecs_task_definition.app.arn
  launch_type                        = "FARGATE"
  platform_version                   = "1.4.0"
  desired_count                      = 1
  health_check_grace_period_seconds  = 90
  wait_for_steady_state              = true
  deployment_minimum_healthy_percent = 100
  deployment_maximum_percent         = 200
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }
  network_configuration {
    subnets          = var.private_subnet_ids
    security_groups  = [aws_security_group.task.id]
    assign_public_ip = false
  }
  load_balancer {
    target_group_arn = aws_lb_target_group.app.arn
    container_name   = "gateway"
    container_port   = 8000
  }
  # Releases own the service revision; Terraform still registers configuration changes.
  lifecycle { ignore_changes = [task_definition] }
  depends_on = [aws_lb_listener.https, aws_iam_role_policy_attachment.execution, aws_iam_role_policy.secrets, aws_iam_role_policy.runtime, aws_iam_role_policy.tracing]
}
