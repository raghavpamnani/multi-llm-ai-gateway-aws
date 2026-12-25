output "alb_dns_name" { value = aws_lb.app.dns_name }
output "alb_zone_id" { value = aws_lb.app.zone_id }
output "cluster_name" { value = aws_ecs_cluster.app.name }
output "service_name" { value = aws_ecs_service.app.name }
output "task_role_arn" { value = aws_iam_role.task.arn }
output "log_group" { value = aws_cloudwatch_log_group.app.name }

output "execution_role_arn" { value = aws_iam_role.execution.arn }
output "task_family" { value = aws_ecs_task_definition.app.family }
output "service_arn" { value = aws_ecs_service.app.id }
