import json
import logging
import os
import ssl
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("node-remediation")

TARGET = os.environ["TARGET_NODE"]
EXPECTED_UID = os.environ["TARGET_NODE_UID"]

LABEL = "remediation.kagent.dev/lab-target"
ARM = "remediation.kagent.dev/armed"

SA_PATH = Path("/var/run/secrets/kubernetes.io/serviceaccount")
TLS_CONTEXT = ssl.create_default_context(cafile=str(SA_PATH / "ca.crt"))

API = (
    "https://"
    + os.environ["KUBERNETES_SERVICE_HOST"]
    + ":"
    + os.environ.get("KUBERNETES_SERVICE_PORT_HTTPS", "443")
)
NODE_URL = API + "/api/v1/nodes/" + urllib.parse.quote(TARGET, safe="")

mcp = FastMCP(
    "node-remediation",
    host="0.0.0.0",
    port=8000,
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[
            "node-remediation.kagent:8000",
            "node-remediation.kagent.svc:8000",
            "node-remediation.kagent.svc.cluster.local:8000",
            "localhost:8000",
            "127.0.0.1:8000",
        ],
    ),
)


def api_request(method="GET", body=None):
    headers = {
        "Authorization": "Bearer " + (SA_PATH / "token").read_text().strip()
    }
    data = None

    if body is not None:
        headers["Content-Type"] = "application/json-patch+json"
        data = json.dumps(body).encode()

    request = urllib.request.Request(
        NODE_URL, data=data, headers=headers, method=method
    )

    try:
        with urllib.request.urlopen(
            request, context=TLS_CONTEXT, timeout=15
        ) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(
            f"API Kubernetes : HTTP {error.code}. "
            "Aucune nouvelle tentative automatique."
        ) from error


def summarize(node):
    metadata = node["metadata"]
    conditions = {
        item["type"]: item["status"]
        for item in node.get("status", {}).get("conditions", [])
    }
    return {
        "node": metadata["name"],
        "uid_matches": metadata["uid"] == EXPECTED_UID,
        "lab_target": metadata.get("labels", {}).get(LABEL) == "true",
        "armed": metadata.get("annotations", {}).get(ARM) == "uncordon",
        "unschedulable": node.get("spec", {}).get("unschedulable", False),
        "deleting": metadata.get("deletionTimestamp") is not None,
        "conditions": conditions,
    }


@mcp.tool()
def inspect_lab_node() -> dict:
    """Lire l'état du seul nœud autorisé pour le scénario."""
    return summarize(api_request())


@mcp.tool()
def uncordon_lab_node() -> dict:
    """Réautoriser la planification sur la cible saine et explicitement armée."""
    node = api_request()
    state = summarize(node)

    if not state["uid_matches"] or not state["lab_target"]:
        raise ValueError("Refus : identité du nœud ou label du lab incorrect.")

    if state["deleting"]:
        raise ValueError("Refus : nœud en cours de suppression.")

    conditions = state["conditions"]
    if conditions.get("Ready") != "True":
        raise ValueError("Refus : le nœud n'est pas Ready.")

    for condition in ("MemoryPressure", "DiskPressure", "PIDPressure"):
        if conditions.get(condition) != "False":
            raise ValueError(f"Refus : état {condition} défavorable ou inconnu.")

    if not state["unschedulable"]:
        return {"action": "none", "reason": "Le nœud est déjà planifiable."}

    if not state["armed"]:
        raise ValueError("Refus : scénario non armé.")

    patch = [
        {
            "op": "test",
            "path": "/metadata/resourceVersion",
            "value": node["metadata"]["resourceVersion"],
        },
        {"op": "test", "path": "/metadata/uid", "value": EXPECTED_UID},
        {"op": "test", "path": "/spec/unschedulable", "value": True},
        {"op": "replace", "path": "/spec/unschedulable", "value": False},
        {
            "op": "remove",
            "path": "/metadata/annotations/remediation.kagent.dev~1armed",
        },
    ]

    result = api_request("PATCH", patch)
    logger.info("Action uncordon appliquée au nœud %s", TARGET)
    return {"action": "uncordon_applied", "state": summarize(result)}


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
