resource "helm_release" "podinfo" {
  name             = "podinfo"
  namespace        = "apps"
  create_namespace = true

  repository = "https://stefanprodan.github.io/podinfo"
  chart      = "podinfo"
  version    = "6.9.4"

  values = [
    yamlencode({
      replicaCount = 2

      service = {
        type = "ClusterIP"
      }

      serviceMonitor = {
        enabled  = true
        interval = "15s"
      }

      resources = {
        requests = {
          cpu    = "100m"
          memory = "64Mi"
        }
        limits = {
          memory = "256Mi"
        }
      }
    })
  ]

  wait    = true
  timeout = 300
  depends_on = [
    helm_release.monitoring
  ]
}
