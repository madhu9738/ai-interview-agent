from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from groq import Groq

from .config import ROOT_DIR, load_app_config
from .interview_session_support import is_valid_session_id, load_manifest, resolve_runtime_paths

config = load_app_config()

EVALUATION_REPORT_DIR = ROOT_DIR / "runtime" / "evaluation_reports"
EVALUATION_PROMPT_PATH = ROOT_DIR / "backend" / "prompts" / "evaluation_agent.txt"


@dataclass
class SessionArtifacts:
    transcript_path: str | None
    transcript_entries: list[dict]
    interview_status: dict
    proctoring_events: list[dict]
    coding_evaluation: dict
    signal_summary: dict


def _read_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _latest_conversation_file(conversation_dir: Path) -> Path | None:
    if not conversation_dir.exists():
        return None
    files = sorted(
        conversation_dir.glob("conversation-*.log"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    return files[0] if files else None


def _read_conversation_entries(path: Path | None) -> list[dict]:
    if not path or not path.exists():
        return []
    entries = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            timestamp_end = line.index("]")
            speaker_start = timestamp_end + 2
            speaker_end = line.index(":", speaker_start)
            entries.append(
                {
                    "timestamp": line[1:timestamp_end],
                    "speaker": line[speaker_start:speaker_end],
                    "message": line[speaker_end + 2 :],
                }
            )
        except ValueError:
            entries.append({"timestamp": "", "speaker": "System", "message": line})
    return entries


def summarize_session_signals(
    transcript_entries: list[dict],
    interview_status: dict,
    proctoring_events: list[dict],
    coding_evaluation: dict,
) -> dict:
    candidate_turns = [entry for entry in transcript_entries if entry.get("speaker") == "Candidate"]
    hr_turns = [entry for entry in transcript_entries if entry.get("speaker") == "HR"]
    evaluator_turns = [entry for entry in transcript_entries if entry.get("speaker") == "Technical evaluator"]
    panel_turns = [
        entry
        for entry in transcript_entries
        if entry.get("speaker") not in {"Candidate", "HR", "Technical evaluator", "Agent", "System"}
    ]
    agent_turns = [entry for entry in transcript_entries if entry.get("speaker") == "Agent"]
    system_turns = [entry for entry in transcript_entries if entry.get("speaker") == "System"]
    speaker_turn_counts: dict[str, int] = {}
    for entry in transcript_entries:
        speaker = str(entry.get("speaker") or "Unknown")
        speaker_turn_counts[speaker] = speaker_turn_counts.get(speaker, 0) + 1

    proctoring_by_type: dict[str, int] = {}
    severity_by_level: dict[str, int] = {}
    for event in proctoring_events:
        event_type = str(event.get("event_type", "general"))
        severity = str(event.get("severity", "info"))
        proctoring_by_type[event_type] = proctoring_by_type.get(event_type, 0) + 1
        severity_by_level[severity] = severity_by_level.get(severity, 0) + 1

    mandatory_total = int(interview_status.get("mandatory_total", 0) or 0)
    mandatory_covered = int(interview_status.get("mandatory_covered", 0) or 0)
    mandatory_ratio = (mandatory_covered / mandatory_total) if mandatory_total else 0.0

    return {
        "candidate_turn_count": len(candidate_turns),
        "hr_turn_count": len(hr_turns),
        "technical_evaluator_turn_count": len(evaluator_turns),
        "panel_turn_count": len(panel_turns),
        "agent_turn_count": len(agent_turns),
        "system_turn_count": len(system_turns),
        "speaker_turn_counts": speaker_turn_counts,
        "current_stage": interview_status.get("current_stage", ""),
        "upcoming_stage": interview_status.get("upcoming_stage", ""),
        "coding_round_started": bool(interview_status.get("coding_round_started")),
        "coding_completed": bool(interview_status.get("coding_completed")),
        "coding_review_completed": bool(interview_status.get("coding_review_completed")),
        "mandatory_total": mandatory_total,
        "mandatory_covered": mandatory_covered,
        "mandatory_ratio": round(mandatory_ratio, 3),
        "behavioral_completed": bool(interview_status.get("behavioral_completed")),
        "candidate_turns_reported": int(interview_status.get("candidate_turns", 0) or 0),
        "proctoring_event_count": len(proctoring_events),
        "proctoring_by_type": proctoring_by_type,
        "proctoring_by_severity": severity_by_level,
        "coding_evaluation_available": bool(coding_evaluation),
    }


def load_session_artifacts(session_id: str | None = None) -> SessionArtifacts:
    cfg = load_app_config()
    sid = (session_id or "").strip() or None
    if sid and (not is_valid_session_id(sid) or not load_manifest(sid)):
        sid = None
    rp = resolve_runtime_paths(sid, cfg.interview_type)
    transcript_path = _latest_conversation_file(rp.conversation_dir)
    transcript_entries = _read_conversation_entries(transcript_path)
    interview_status = _read_json(
        rp.interview_state,
        {
            "current_stage": "",
            "upcoming_stage": "",
            "coding_round_started": False,
            "coding_completed": False,
            "coding_review_completed": False,
            "mandatory_covered": 0,
            "mandatory_total": len(cfg.mandatory_questions),
            "mandatory_questions": cfg.mandatory_questions,
            "behavioral_completed": False,
            "candidate_turns": 0,
        },
    )
    proctoring_events = _read_json(rp.proctoring_events, [])
    coding_evaluation = _read_json(rp.coding_evaluation, {})
    signal_summary = summarize_session_signals(
        transcript_entries,
        interview_status,
        proctoring_events,
        coding_evaluation,
    )
    return SessionArtifacts(
        transcript_path=str(transcript_path) if transcript_path else None,
        transcript_entries=transcript_entries,
        interview_status=interview_status,
        proctoring_events=proctoring_events,
        coding_evaluation=coding_evaluation,
        signal_summary=signal_summary,
    )


def _extract_json_object(raw_text: str) -> dict:
    raw_text = raw_text.strip()
    if not raw_text:
        return {}
    try:
        return json.loads(raw_text)
    except json.JSONDecodeError:
        start = raw_text.find("{")
        end = raw_text.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                return json.loads(raw_text[start : end + 1])
            except json.JSONDecodeError:
                return {}
    return {}


def generate_evaluation_report(session_id: str | None = None) -> dict:
    config = load_app_config()
    if not config.llm_provider_api_key:
        raise RuntimeError("LLM provider API key is not configured.")

    artifacts = load_session_artifacts(session_id)
    prompt_text = EVALUATION_PROMPT_PATH.read_text(encoding="utf-8").strip()
    groq_client = Groq(api_key=config.llm_provider_api_key)

    messages = [
        {"role": "system", "content": prompt_text},
        {
            "role": "user",
            "content": (
                "Evaluate this completed technical interview.\n\n"
                f"Interview status:\n{json.dumps(artifacts.interview_status, indent=2)}\n\n"
                f"Signal summary:\n{json.dumps(artifacts.signal_summary, indent=2)}\n\n"
                f"Proctoring events:\n{json.dumps(artifacts.proctoring_events, indent=2)}\n\n"
                f"Coding evaluation:\n{json.dumps(artifacts.coding_evaluation, indent=2)}\n\n"
                f"Transcript path: {artifacts.transcript_path or 'none'}\n"
                f"Transcript entries:\n{json.dumps(artifacts.transcript_entries, indent=2)}"
            ),
        },
    ]

    response = groq_client.chat.completions.create(
        messages=messages,
        model=config.llm_model,
    )
    raw_report = (response.choices[0].message.content or "").strip()
    report_payload = _extract_json_object(raw_report)
    if not report_payload:
        raise RuntimeError("Evaluation agent did not return valid JSON.")

    enriched_report = {
        "generated_at": time.time(),
        "config_path": str(config.config_path),
        "source_artifacts": asdict(artifacts),
        "report": report_payload,
    }
    EVALUATION_REPORT_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_REPORT_DIR / f"evaluation-{time.strftime('%Y%m%d-%H%M%S')}.json"
    report_path.write_text(json.dumps(enriched_report, indent=2), encoding="utf-8")
    enriched_report["report_path"] = str(report_path)
    return enriched_report
