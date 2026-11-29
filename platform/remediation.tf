locals {
  remediation_chart_path = "${path.module}/charts/node-remediation"

  remediation_chart_digest = sha256(join("", [
    for name in sort(tolist(fileset(local.remediation_chart_path, "**"))) :
    filesha256("${local.remediation_chart_path}/${name}")
  ]))
}

resource "helm_release" "node_remediation" {
  name      = "node-remediation"
  namespace = "kagent"

  chart = local.remediation_chart_path

  values = [
    file("${local.remediation_chart_path}/values.yaml"),
    yamlencode({
      sourceRevision = local.remediation_chart_digest
    })
  ]

  wait    = true
  timeout = 900

  depends_on = [
    helm_release.kagent
  ]
}
