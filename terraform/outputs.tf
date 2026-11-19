output "cluster_name" {
  description = "Nom du cluster EKS"
  value       = module.eks.cluster_name
}

output "aws_region" {
  description = "Region du projet"
  value       = "us-east-1"
}

output "vpc_id" {
  description = "Identifiant du VPC"
  value       = module.vpc.vpc_id
}
