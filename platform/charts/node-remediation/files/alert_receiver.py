import hashlib
import json
import logging
import os
import re
import sqlite3
import threading
import time
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

logging.basicConfig(level=logging.INFO)
LOG = logging.getLogger("alert-receiver")

DATABASE = os.environ.get("DATABASE_PATH", "/data/incidents.db")
A2A_URL = os.environ.get(
    "A2A_URL",
    "http://kagent-controller.kagent.svc:8083/"
    "api/a2a/kagent/ops-coordinator/",
)
Path(DATABASE).parent.mkdir(parents=True, exist_ok=True)


def connect():
    return sqlite3.connect(DATABASE, timeout=15)


with connect() as db:
    db.execute("""
        CREATE TABLE IF NOT EXISTS incidents (
            id TEXT PRIMARY KEY,
            pod TEXT NOT NULL,
            state TEXT NOT NULL,
            result TEXT
        )
    """)


def investigate(pod):
    message = (
        "Déclenchement automatique du lab, diagnostic uniquement. "
        f"Le pod remediation-lab/{pod} est signalé non planifiable. "
        "Vérifie son état actuel avec k8s-agent et les métriques "
        "avec observability-agent, tous deux en lecture seule. "
        "L'alerte peut être ancienne : distingue passé et présent. "
        "N'appelle pas node-remediation-agent. "
        "N'effectue et ne demande aucune modification. "
        "Rapporte les preuves et une correction proposée en français."
    )
    payload = {
        "jsonrpc": "2.0",
        "id": str(uuid.uuid4()),
        "method": "message/send",
        "params": {
            "message": {
                "messageId": str(uuid.uuid4()),
                "role": "user",
                "parts": [{"kind": "text", "text": message}],
            },
            "configuration": {"blocking": True},
        },
    }
    request = urllib.request.Request(
        A2A_URL,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        result = json.load(response)

    if "error" in result:
        raise RuntimeError(json.dumps(result["error"]))

    return result


def worker():
    while True:
        with connect() as db:
            row = db.execute(
                "SELECT id, pod FROM incidents "
                "WHERE state = 'queued' LIMIT 1"
            ).fetchone()
            if row:
                db.execute(
                    "UPDATE incidents SET state = 'started' WHERE id = ?",
                    (row[0],),
                )

        if not row:
            time.sleep(1)
            continue

        incident_id, pod = row
        try:
            result = investigate(pod)
            task = result.get("result", {})
            state = task.get("status", {}).get("state", "unknown")
            LOG.info(
                "Incident %s pod=%s task=%s state=%s",
                incident_id, pod, task.get("id"), state,
            )
            for artifact in task.get("artifacts", []):
                for part in artifact.get("parts", []):
                    if part.get("kind") == "text":
                        LOG.info("Diagnostic : %s", part.get("text", ""))
            stored = json.dumps(result, ensure_ascii=False)
        except Exception as error:
            state = "error"
            stored = str(error)
            LOG.exception("Échec sans nouvelle tentative : %s", incident_id)

        with connect() as db:
            db.execute(
                "UPDATE incidents SET state = ?, result = ? WHERE id = ?",
                (state, stored, incident_id),
            )


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/healthz":
            self.send_error(404)
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok\n")

    def do_POST(self):
        if self.path != "/alerts":
            self.send_error(404)
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 262144:
                raise ValueError("Taille invalide")

            payload = json.loads(self.rfile.read(length))
            alerts = payload.get("alerts")
            if not isinstance(alerts, list):
                raise ValueError("Liste alerts manquante")

            with connect() as db:
                for alert in alerts:
                    labels = alert.get("labels", {})
                    if (
                        alert.get("status") != "firing"
                        or labels.get("alertname") != "LabPodUnschedulable"
                        or labels.get("namespace") != "remediation-lab"
                        or labels.get("remediation_scope") != "lab"
                    ):
                        continue

                    pod = labels.get("pod", "")
                    fingerprint = alert.get("fingerprint")
                    starts_at = alert.get("startsAt")
                    if (
                        not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,252}", pod)
                        or not isinstance(fingerprint, str)
                        or not fingerprint
                        or not isinstance(starts_at, str)
                        or not starts_at
                    ):
                        raise ValueError("Identité d'alerte invalide")

                    incident_id = hashlib.sha256(
                        f"{fingerprint}|{starts_at}".encode()
                    ).hexdigest()
                    cursor = db.execute(
                        "INSERT OR IGNORE INTO incidents "
                        "(id, pod, state) VALUES (?, ?, 'queued')",
                        (incident_id, pod),
                    )
                    LOG.info(
                        "Notification pod=%s nouvelle=%s",
                        pod, cursor.rowcount == 1,
                    )
        except (ValueError, TypeError, AttributeError):
            self.send_error(400, "Notification invalide")
            return
        except sqlite3.Error:
            LOG.exception("Impossible d'enregistrer la notification")
            self.send_error(503)
            return

        self.send_response(202)
        self.end_headers()
        self.wfile.write(b"accepted\n")


if __name__ == "__main__":
    threading.Thread(target=worker, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
