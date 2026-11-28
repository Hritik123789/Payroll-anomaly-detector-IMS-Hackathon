import argparse
import json
from pathlib import Path
from time import perf_counter
from urllib.parse import urlparse

import httpx

from .config import ROOT
from .seed import DEMO_PASSWORD


def verify(base: str, model: str) -> dict:
    parsed = urlparse(base)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"} or parsed.username:
        raise ValueError("Use a trusted loopback demo URL")
    with httpx.Client(
        base_url=base.rstrip("/") + "/api/v1",
        headers={"X-PayGuard": "1"},
        timeout=100,
        trust_env=False,
    ) as client:
        readiness = client.get("ready").raise_for_status().json()
        if not readiness.get("demo"):
            raise ValueError("Run this verification only against an isolated fictional demo instance")
        client.post(
            "auth/login", json={"email": "manager@payguard.demo", "password": DEMO_PASSWORD}
        ).raise_for_status()
        status = client.get("ai/status").raise_for_status().json()
        if model not in status["models"]:
            raise ValueError("The requested local model tag is unavailable")
        run = next(
            run for run in client.get("payroll/runs").raise_for_status().json() if run["status"] == "completed"
        )
        payload = {"run_id": run["id"], "model": model}
        begin = perf_counter()
        answer = (
            client.post(
                "ai/chat",
                json={
                    **payload,
                    "question": "Summarize the payroll run. How many total anomaly events were detected?",
                },
            )
            .raise_for_status()
            .json()
        )
        if answer["mode"] != "local_model" or answer["tool"] != "summary":
            raise ValueError(f"Unexpected live tool result: {answer['mode']} / {answer['tool']}")
        if answer["evidence"]["events"] != run["metrics"]["events"]:
            raise ValueError("Copilot response did not reconcile with the selected payroll run")
        chat_ms = round((perf_counter() - begin) * 1000)
        begin = perf_counter()
        response = client.post(
            "ai/rule-draft",
            json={
                **payload,
                "question": "Name the rule Overtime Review. Severity high. Flag when overtime_hours is "
                'greater than 60. Its condition is {"op":"gt","args":[{"field":"overtime_hours"},{"value":60}]}.',
            },
        )
        outcome = {"status": response.status_code, "elapsed_ms": round((perf_counter() - begin) * 1000)}
        if response.is_success:
            generated = response.json()
            draft = next(
                r for r in client.get("rules").raise_for_status().json() if r["id"] == generated["rule_id"]
            )
            guard = client.post(f"rules/{draft['id']}/publish", json={"version": draft["latest_version"]})
            simulation = (
                client.post(
                    "simulations",
                    json={"rule_id": draft["id"], "run_id": run["id"], "definition": generated["definition"]},
                )
                .raise_for_status()
                .json()
            )
            condition = generated["definition"]["condition"]
            outcome.update(
                {
                    "condition": condition,
                    "matches_requested_condition": condition
                    == {
                        "op": "gt",
                        "args": [{"field": "overtime_hours"}, {"value": 60}],
                    },
                    "inactive": draft["active_version"] is None,
                    "pre_simulation_publish_status": guard.status_code,
                    "simulated_records_flagged": simulation["proposed"],
                }
            )
        else:
            outcome["detail"] = response.json().get("detail")
        client.post("auth/logout").raise_for_status()
        return {
            "runtime": "Ollama",
            "model": model,
            "database": readiness["database"],
            "period": run["period"],
            "chat": {
                "mode": answer["mode"],
                "tool": answer["tool"],
                "anomaly_events": answer["evidence"]["events"],
                "elapsed_ms": chat_ms,
            },
            "draft": outcome,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Verify actual local Ollama tool selection and rule drafting using fictional data."
    )
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--model", default="qwen2.5:0.5b")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "local-ai-smoke.json")
    args = parser.parse_args()
    evidence = verify(args.url, args.model)
    encoded = json.dumps(evidence, indent=2) + "\n"
    args.output.write_text(encoded, encoding="utf-8")
    print(encoded)
    draft = evidence["draft"]
    if not (
        draft.get("matches_requested_condition")
        and draft.get("inactive")
        and draft.get("pre_simulation_publish_status") == 409
    ):
        raise SystemExit(1)
