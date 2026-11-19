resource "helm_release" "kagent_crds" {
  name             = "kagent-crds"
  namespace        = "kagent"
  create_namespace = true

  repository = "oci://ghcr.io/kagent-dev/kagent/helm"
  chart      = "kagent-crds"
  version    = "0.10.6"

  wait    = true
  timeout = 300
}

resource "helm_release" "kagent" {
  name      = "kagent"
  namespace = "kagent"

  repository = "oci://ghcr.io/kagent-dev/kagent/helm"
  chart      = "kagent"
  version    = "0.10.6"

  values = [
    file("${path.module}/kagent-values.yaml")
  ]

  wait    = true
  timeout = 900

  depends_on = [
    helm_release.kagent_crds
  ]
}
