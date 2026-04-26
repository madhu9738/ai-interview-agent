#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen


DEFAULT_STATUS_URL = "http://localhost:8000/interview/status"
DEFAULT_RUNTIME_FILE = Path("/Users/fci/Desktop/AI_Interview/runtime/technical_interview_state.json")


def fetch_json(url: str) -> dict:
    with urlopen(url, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def read_runtime_file(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def snapshot(payload: dict) -> dict:
    return {
        "updated_at": payload.get("updated_at"),
        "current_stage": payload.get("current_stage"),
        "upcoming_stage": payload.get("upcoming_stage"),
        "coding_round_started": payload.get("coding_round_started"),
        "coding_completed": payload.get("coding_completed"),
        "coding_review_completed": payload.get("coding_review_completed"),
        "mandatory_covered": payload.get("mandatory_covered"),
        "mandatory_total": payload.get("mandatory_total"),
        "mandatory_handover_started": payload.get("mandatory_handover_started"),
        "candidate_turns": payload.get("candidate_turns"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Audit the technical interview status endpoint/runtime file for live changes."
    )
    parser.add_argument("--url", default=DEFAULT_STATUS_URL, help="Interview status endpoint")
    parser.add_argument(
        "--runtime-file",
        default=str(DEFAULT_RUNTIME_FILE),
        help="Path to runtime technical interview state file",
    )
    parser.add_argument("--duration", type=int, default=45, help="Audit duration in seconds")
    parser.add_argument("--interval", type=float, default=3.0, help="Polling interval in seconds")
    args = parser.parse_args()

    runtime_file = Path(args.runtime_file)
    started = time.time()
    endpoint_changes = 0
    file_changes = 0
    last_endpoint = None
    last_file = None

    print(f"Auditing interview status for {args.duration}s")
    print(f"Endpoint: {args.url}")
    print(f"Runtime file: {runtime_file}")
    print("")

    while (time.time() - started) < args.duration:
        try:
            endpoint_payload = fetch_json(args.url)
        except URLError as exc:
            print(f"[ERROR] Unable to reach status endpoint: {exc}")
            return 2
        except Exception as exc:
            print(f"[ERROR] Failed to parse endpoint payload: {exc}")
            return 2

        file_payload = read_runtime_file(runtime_file)
        endpoint_view = snapshot(endpoint_payload)
        file_view = snapshot(file_payload)

        if last_endpoint is None:
            print(f"[INIT] endpoint={endpoint_view}")
        elif endpoint_view != last_endpoint:
            endpoint_changes += 1
            print(f"[CHANGE:endpoint] {endpoint_view}")

        if last_file is None:
            print(f"[INIT] runtime_file={file_view}")
        elif file_view != last_file:
            file_changes += 1
            print(f"[CHANGE:file] {file_view}")

        if endpoint_view != file_view:
            print("[WARN] Endpoint and runtime file differ:")
            print(f"  endpoint:    {endpoint_view}")
            print(f"  runtimefile: {file_view}")

        last_endpoint = endpoint_view
        last_file = file_view
        time.sleep(args.interval)

    print("")
    print(f"Endpoint changes observed: {endpoint_changes}")
    print(f"Runtime file changes observed: {file_changes}")

    if endpoint_changes == 0 and file_changes == 0:
        print(
            "No status changes were observed. If the interview was live, this suggests stale status updates."
        )
        return 1

    print("Status audit passed: live status changed during the audit window.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
