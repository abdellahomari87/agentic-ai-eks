resource "helm_release" "monitoring" {
  name             = "kube-prometheus-stack"
  namespace        = "monitoring"
  create_namespace = true

  repository = "https://prometheus-community.github.io/helm-charts"
  chart      = "kube-prometheus-stack"
  version    = "81.4.2"

  values = [
    file("${path.module}/monitoring-values.yaml")
  ]

  wait    = true
  timeout = 900
}
