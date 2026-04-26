from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
import time as time_module

from .config import ROOT_DIR, load_app_config

SESSION_ID_PATTERN = re.compile(r"^inv_[a-f0-9]{16,64}$")

SESSIONS_DIR = ROOT_DIR / "runtime" / "interview_sessions"
WORKSPACES_ROOT = SESSIONS_DIR / "workspaces"


def new_session_id() -> str:
    return f"inv_{uuid.uuid4().hex}"


def is_valid_session_id(session_id: str | None) -> bool:
    if not session_id:
        return False
    return bool(SESSION_ID_PATTERN.match(session_id.strip()))


def manifest_path(session_id: str) -> Path:
    return SESSIONS_DIR / f"{session_id.strip()}.json"


def parse_iso_utc(value: str | None) -> datetime | None:
    if not value or not str(value).strip():
        return None
    s = str(value).strip()
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def compute_join_window(
    *,
    ttl_hours: float,
    scheduled_start_iso: str | None,
    early_join_minutes: int,
    grace_after_minutes: int,
) -> tuple[datetime, datetime]:
    """Returns (not_before, expires_at) in UTC.

    If scheduled_start is set: join opens `early_join` minutes before that instant;
    link expires `ttl_hours` after scheduled start plus `grace_after` minutes.

    If not scheduled: join opens immediately; expires `ttl_hours` + `grace_after` after creation.
    """
    now = datetime.now(timezone.utc)
    ttl = timedelta(hours=float(ttl_hours))
    early = timedelta(minutes=int(early_join_minutes))
    grace = timedelta(minutes=int(grace_after_minutes))
    slot = parse_iso_utc(scheduled_start_iso) if scheduled_start_iso else None
    if slot:
        not_before = slot - early
        expires_at = slot + ttl + grace
    else:
        not_before = now
        expires_at = now + ttl + grace
    return not_before, expires_at


def session_join_allowed(manifest: dict) -> tuple[bool, str | None]:
    """Whether a candidate may use this session to fetch a LiveKit token."""
    nb = manifest.get("not_before_ts")
    ex = manifest.get("expires_at_ts")
    if nb is None or ex is None:
        return True, None
    now = time_module.time()
    if now < float(nb):
        return False, "too_early"
    if now > float(ex):
        return False, "expired"
    return True, None


def load_manifest(session_id: str) -> dict | None:
    if not is_valid_session_id(session_id):
        return None
    path = manifest_path(session_id)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


@dataclass(frozen=True)
class RuntimePaths:
    session_id: str | None
    interview_type: str
    workspace: Path
    interview_state: Path
    interview_test_mode: Path
    proctoring_events: Path
    proctoring_state: Path
    coding_evaluation: Path
    dynamic_coding_prompt: Path
    coding_muted: Path
    agent_queue_dir: Path
    conversation_dir: Path


def interview_type_for_session(session_id: str | None, default_type: str) -> str:
    if session_id and is_valid_session_id(session_id):
        manifest = load_manifest(session_id)
        if manifest:
            t = str(manifest.get("interview_type", "")).strip()
            if t:
                return t
    return default_type


def resolve_runtime_paths(session_id: str | None, default_interview_type: str) -> RuntimePaths:
    itype = interview_type_for_session(session_id, default_interview_type)
    if session_id and is_valid_session_id(session_id) and load_manifest(session_id):
        ws = WORKSPACES_ROOT / session_id.strip()
        return RuntimePaths(
            session_id=session_id.strip(),
            interview_type=itype,
            workspace=ws,
            interview_state=ws / f"{itype}_interview_state.json",
            interview_test_mode=ws / f"{itype}_interview_test_mode.json",
            proctoring_events=ws / f"{itype}_proctoring_events.json",
            proctoring_state=ws / f"{itype}_proctoring_state.json",
            coding_evaluation=ws / f"{itype}_coding_evaluation.json",
            dynamic_coding_prompt=ws / f"{itype}_dynamic_coding_prompt.json",
            coding_muted=ws / f"{itype}_coding_muted.json",
            agent_queue_dir=ws / "technical_agent_commands",
            conversation_dir=ws / "conversations",
        )
    rt = ROOT_DIR / "runtime"
    return RuntimePaths(
        session_id=None,
        interview_type=default_interview_type,
        workspace=rt,
        interview_state=rt / f"{default_interview_type}_interview_state.json",
        interview_test_mode=rt / f"{default_interview_type}_interview_test_mode.json",
        proctoring_events=rt / f"{default_interview_type}_proctoring_events.json",
        proctoring_state=rt / f"{default_interview_type}_proctoring_state.json",
        coding_evaluation=rt / f"{default_interview_type}_coding_evaluation.json",
        dynamic_coding_prompt=rt / f"{default_interview_type}_dynamic_coding_prompt.json",
        coding_muted=rt / f"{default_interview_type}_coding_muted.json",
        agent_queue_dir=rt / "technical_agent_commands",
        conversation_dir=ROOT_DIR / "logs" / "conversations",
    )


def _read_text_file_optional(path: Path, max_bytes: int = 1_500_000) -> str:
    if not path.exists():
        return ""
    data = path.read_bytes()
    if len(data) > max_bytes:
        data = data[:max_bytes]
    return data.decode("utf-8", errors="replace").strip()


def _safe_read_under_root(raw_path: str | None) -> str:
    raw = (raw_path or "").strip()
    if not raw:
        return ""
    p = Path(raw)
    root = ROOT_DIR.resolve()
    resolved = p.resolve() if p.is_absolute() else (root / raw).resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        return ""
    return _read_text_file_optional(resolved)


def create_session_record(
    *,
    label: str = "",
    job_description_text: str = "",
    resume_text: str = "",
    job_description_path: str | None = None,
    resume_path: str | None = None,
    interview_type: str | None = None,
    ttl_hours: float = 2.0,
    scheduled_start_iso: str | None = None,
    early_join_minutes: int = 30,
    grace_after_minutes: int = 30,
) -> dict:
    cfg = load_app_config()
    itype = (interview_type or cfg.interview_type or "technical").strip()
    jd = (job_description_text or "").strip()
    if job_description_path:
        jd = _safe_read_under_root(job_description_path) or jd
    rv = (resume_text or "").strip()
    if resume_path:
        rv = _safe_read_under_root(resume_path) or rv

    sid = new_session_id()
    room = f"lk-{uuid.uuid4().hex[:14]}"
    not_before, expires_at = compute_join_window(
        ttl_hours=ttl_hours,
        scheduled_start_iso=scheduled_start_iso,
        early_join_minutes=early_join_minutes,
        grace_after_minutes=grace_after_minutes,
    )

    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    ws = WORKSPACES_ROOT / sid
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "conversations").mkdir(parents=True, exist_ok=True)
    (ws / "technical_agent_commands").mkdir(parents=True, exist_ok=True)

    record = {
        "session_id": sid,
        "room": room,
        "label": label.strip(),
        "job_description_text": jd,
        "resume_text": rv,
        "interview_type": itype,
        "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "ttl_hours": float(ttl_hours),
        "scheduled_start": (scheduled_start_iso or "").strip() or None,
        "early_join_minutes": int(early_join_minutes),
        "grace_after_minutes": int(grace_after_minutes),
        "not_before": not_before.isoformat().replace("+00:00", "Z"),
        "expires_at": expires_at.isoformat().replace("+00:00", "Z"),
        "not_before_ts": not_before.timestamp(),
        "expires_at_ts": expires_at.timestamp(),
    }
    manifest_path(sid).write_text(json.dumps(record, indent=2), encoding="utf-8")
    record["ok"] = True
    record["join_path"] = f"/interview?session={sid}"
    record["agent_note"] = (
        f"Start one interviewer process per candidate with INTERVIEW_SESSION_ID={sid} "
        "(same filesystem as this API so workspace files align)."
    )
    return record


def bulk_create_sessions(
    *,
    sessions: list[dict],
    shared_job_description_text: str = "",
    interview_type: str | None = None,
    ttl_hours: float = 2.0,
    scheduled_start_iso: str | None = None,
    early_join_minutes: int = 30,
    grace_after_minutes: int = 30,
    max_items: int = 500,
) -> dict:
    """Each item: {label?, resume_text?, job_description_text?} (per-item JD overrides shared)."""
    created: list[dict] = []
    for item in sessions[:max_items]:
        if not isinstance(item, dict):
            continue
        jd = (item.get("job_description_text") or shared_job_description_text or "").strip()
        created.append(
            create_session_record(
                label=str(item.get("label", "") or ""),
                job_description_text=jd,
                resume_text=str(item.get("resume_text", "") or ""),
                interview_type=interview_type,
                ttl_hours=ttl_hours,
                scheduled_start_iso=scheduled_start_iso,
                early_join_minutes=early_join_minutes,
                grace_after_minutes=grace_after_minutes,
            )
        )
    return {"ok": True, "count": len(created), "sessions": created}
