module "eks" {
  source  = "terraform-aws-modules/eks/aws"
  version = "21.2.0"

  name               = "agentic-ai-eks"
  kubernetes_version = "1.35"

  # AJOUT : permettre l'association de rôles IAM aux service accounts
  enable_irsa = true

  vpc_id     = module.vpc.vpc_id
  subnet_ids = module.vpc.private_subnets

  endpoint_private_access = true
  endpoint_public_access  = true

  endpoint_public_access_cidrs = [
    "176.150.87.187/32",
  ]

  enable_cluster_creator_admin_permissions = true

  addons = {
    vpc-cni = {
      before_compute = true
    }

    kube-proxy = {}

    coredns = {}

    # AJOUT : pilote de stockage EBS
    aws-ebs-csi-driver = {
      service_account_role_arn = aws_iam_role.ebs_csi.arn
    }
  }

  eks_managed_node_groups = {
    workshop = {
      ami_type       = "AL2023_x86_64_STANDARD"
      instance_types = ["t3.large"]
      capacity_type  = "ON_DEMAND"

      min_size     = 1
      max_size     = 2
      desired_size = 2

      iam_role_attach_cni_policy = true
    }
  }
}
