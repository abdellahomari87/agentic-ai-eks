# Architecture du lab `agentic-ai-eks`

## Infrastructure et déploiement

**Amazon EKS** est le service Kubernetes managé d’AWS qui héberge le lab. La configuration dans [`terraform/`](../terraform/) définit le VPC dans `us-east-1`, le cluster EKS et son groupe de nœuds managé en sous-réseaux privés. Le pilote CSI Amazon EBS fournit le stockage persistant utilisé par le PostgreSQL intégré à kagent, via une classe de stockage GP3 chiffrée.

**Terraform** est exécuté depuis l’ordinateur de l’opérateur. Le répertoire [`terraform/`](../terraform/) décrit l’infrastructure AWS ; [`platform/`](../platform/) gère les déploiements sur le cluster. Dans `platform/`, le fournisseur **Helm** utilise le contexte `agentic-ai-eks` du fichier kubeconfig local. Helm installe les ressources personnalisées de kagent (CRD) avant kagent, ainsi que `kube-prometheus-stack` et l’application de démonstration `podinfo`.

## Agents et observabilité

**kagent** héberge les agents de diagnostic dans le namespace `kagent`. L’accès au modèle passe par **KodeKey** : le fournisseur configuré utilise l’API compatible OpenAI de KodeKloud et référence un secret Kubernetes pour la clé d’API.

**Prometheus** collecte les métriques, notamment celles de `podinfo` via un `ServiceMonitor` configuré à 15 secondes. **Grafana** permet de consulter les métriques de Prometheus. Le connecteur Grafana MCP activé dans kagent pointe vers le service Grafana interne au cluster.

Les [valeurs Helm de kagent](../platform/kagent-values.yaml) configurent les agents suivants :

| Agent | Rôle |
| --- | --- |
| `ops-coordinator` | Agent déclaratif qui sollicite `k8s-agent` et `observability-agent`, recoupe leurs résultats et présente une synthèse : état, preuves, impact, cause probable et correction proposée. |
| `k8s-agent` | Examine les déploiements, les pods, les images, les états et les événements Kubernetes à la demande du coordinateur. |
| `observability-agent` | Interroge les métriques Prometheus via Grafana à la demande du coordinateur. |
| `promql-agent` | Agent dédié à PromQL, le langage de requête de Prometheus. Il est activé par le chart, mais ne figure pas parmi les outils déclarés du coordinateur. |

Les consignes d’`ops-coordinator` lui demandent de travailler en lecture seule, d’en faire autant pour les deux agents qu’il sollicite et de distinguer les observations des hypothèses. Il s’agit de consignes de diagnostic, pas d’une garantie sur les permissions Kubernetes des agents.
