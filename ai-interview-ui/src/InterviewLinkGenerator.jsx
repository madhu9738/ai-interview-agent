import React, { useCallback, useMemo, useState } from "react";
import "./App.css";

const TOKEN_SERVER_URL =
  process.env.REACT_APP_TOKEN_SERVER_URL || "http://localhost:8000";

function buildAbsoluteJoinUrl(joinPath) {
  try {
    const origin = window.location.origin;
    const path = joinPath.startsWith("/") ? joinPath : `/${joinPath}`;
    return `${origin}${path}`;
  } catch {
    return joinPath;
  }
}

export default function InterviewLinkGenerator() {
  const [label, setLabel] = useState("");
  const [jd, setJd] = useState("");
  const [resume, setResume] = useState("");
  const [interviewType, setInterviewType] = useState("technical");
  const [ttlHours, setTtlHours] = useState(2);
  const [scheduledLocal, setScheduledLocal] = useState("");
  const [earlyJoin, setEarlyJoin] = useState(30);
  const [graceAfter, setGraceAfter] = useState(30);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [lastResult, setLastResult] = useState(null);

  const [bulkJson, setBulkJson] = useState(
    '[\n  { "label": "Candidate A", "resume_text": "Paste resume here" },\n  { "label": "Candidate B", "resume_text": "" }\n]'
  );
  const [bulkSharedJd, setBulkSharedJd] = useState("");
  const [bulkBusy, setBulkBusy] = useState(false);
  const [bulkError, setBulkError] = useState("");
  const [bulkResults, setBulkResults] = useState(null);

  const scheduledIso = useMemo(() => {
    if (!scheduledLocal || !String(scheduledLocal).trim()) {
      return null;
    }
    const d = new Date(scheduledLocal);
    if (Number.isNaN(d.getTime())) {
      return null;
    }
    return d.toISOString();
  }, [scheduledLocal]);

  const createOne = useCallback(async () => {
    setBusy(true);
    setError("");
    setLastResult(null);
    try {
      const res = await fetch(`${TOKEN_SERVER_URL}/interview/sessions`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          label,
          job_description_text: jd,
          resume_text: resume,
          interview_type: interviewType,
          ttl_hours: Number(ttlHours) || 2,
          scheduled_start_iso: scheduledIso,
          early_join_minutes: Number(earlyJoin) || 30,
          grace_after_minutes: Number(graceAfter) || 30,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || data.ok === false) {
        throw new Error(data.detail || data.error || `Request failed (${res.status})`);
      }
      setLastResult(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not create session.");
    } finally {
      setBusy(false);
    }
  }, [label, jd, resume, interviewType, ttlHours, scheduledIso, earlyJoin, graceAfter]);

  const createBulk = useCallback(async () => {
    setBulkBusy(true);
    setBulkError("");
    setBulkResults(null);
    try {
      const rows = JSON.parse(bulkJson);
      if (!Array.isArray(rows) || !rows.length) {
        throw new Error("Bulk JSON must be a non-empty array of { label, resume_text } objects.");
      }
      const res = await fetch(`${TOKEN_SERVER_URL}/interview/sessions/bulk`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          shared_job_description_text: bulkSharedJd,
          interview_type: interviewType,
          ttl_hours: Number(ttlHours) || 2,
          scheduled_start_iso: scheduledIso,
          early_join_minutes: Number(earlyJoin) || 30,
          grace_after_minutes: Number(graceAfter) || 30,
          sessions: rows,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || data.ok === false) {
        throw new Error(data.detail || data.error || `Request failed (${res.status})`);
      }
      setBulkResults(data);
    } catch (e) {
      setBulkError(e instanceof Error ? e.message : "Bulk create failed.");
    } finally {
      setBulkBusy(false);
    }
  }, [bulkJson, bulkSharedJd, interviewType, ttlHours, scheduledIso, earlyJoin, graceAfter]);

  const copyText = async (text) => {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      window.prompt("Copy:", text);
    }
  };

  return (
    <div className="app-shell" style={{ padding: "32px 24px", maxWidth: 920, margin: "0 auto" }}>
      <header style={{ marginBottom: 28 }}>
        <h1 style={{ fontSize: "1.85rem", color: "#1e3148", marginBottom: 8 }}>
          Interview link generator
        </h1>
        <p style={{ color: "#617086", lineHeight: 1.55, fontSize: "1rem" }}>
          Create a unique candidate link (LiveKit room + JD/resume context). Each link is valid only between
          <strong> not-before </strong> and <strong> expires-at </strong>: with a scheduled start, candidates can join
          <strong> {earlyJoin} minutes early</strong>; the link stays open for the interview duration you set (TTL hours)
          plus <strong>{graceAfter} minutes</strong> after that window. Without a schedule, the link is active
          immediately and expires after TTL + grace.
        </p>
        <p style={{ marginTop: 12, fontSize: "0.92rem", color: "#7a8799" }}>
          Run one interviewer agent per link with{" "}
          <code style={{ fontSize: "0.85em" }}>INTERVIEW_SESSION_ID=&lt;session_id&gt;</code> on the same machine as
          this API.
        </p>
        <a href="/interview" style={{ color: "#2563eb", fontSize: "0.95rem" }}>
          Candidate entry (no generator) → /interview
        </a>
      </header>

      <section
        style={{
          background: "#fff",
          border: "1px solid #dce4f0",
          borderRadius: 16,
          padding: 24,
          marginBottom: 28,
        }}
      >
        <h2 style={{ fontSize: "1.15rem", color: "#1e3148", marginBottom: 16 }}>Single interview link</h2>
        <div style={{ display: "grid", gap: 14 }}>
          <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <span style={{ fontWeight: 600, color: "#334155" }}>Label (optional)</span>
            <input
              className="secondary-button"
              style={{ textAlign: "left", padding: "10px 12px", borderRadius: 8 }}
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              placeholder="e.g. Backend — Priya"
            />
          </label>
          <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <span style={{ fontWeight: 600, color: "#334155" }}>Interview type</span>
            <select
              value={interviewType}
              onChange={(e) => setInterviewType(e.target.value)}
              style={{ padding: 10, borderRadius: 8, border: "1px solid #c0d0e6" }}
            >
              <option value="technical">technical</option>
              <option value="coding">coding</option>
            </select>
          </label>
          <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <span style={{ fontWeight: 600, color: "#334155" }}>Job description</span>
            <textarea
              rows={5}
              value={jd}
              onChange={(e) => setJd(e.target.value)}
              style={{ padding: 12, borderRadius: 8, border: "1px solid #c0d0e6", fontFamily: "inherit" }}
              placeholder="Paste JD text for this interview…"
            />
          </label>
          <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <span style={{ fontWeight: 600, color: "#334155" }}>Candidate resume</span>
            <textarea
              rows={5}
              value={resume}
              onChange={(e) => setResume(e.target.value)}
              style={{ padding: 12, borderRadius: 8, border: "1px solid #c0d0e6", fontFamily: "inherit" }}
              placeholder="Paste resume for this candidate…"
            />
          </label>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: 12 }}>
            <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <span style={{ fontWeight: 600, color: "#334155" }}>TTL (hours)</span>
              <input
                type="number"
                min={0.25}
                max={168}
                step={0.25}
                value={ttlHours}
                onChange={(e) => setTtlHours(Number(e.target.value))}
                style={{ padding: 10, borderRadius: 8, border: "1px solid #c0d0e6" }}
              />
            </label>
            <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <span style={{ fontWeight: 600, color: "#334155" }}>Early join (min)</span>
              <input
                type="number"
                min={0}
                max={240}
                value={earlyJoin}
                onChange={(e) => setEarlyJoin(Number(e.target.value))}
                style={{ padding: 10, borderRadius: 8, border: "1px solid #c0d0e6" }}
              />
            </label>
            <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <span style={{ fontWeight: 600, color: "#334155" }}>Grace after (min)</span>
              <input
                type="number"
                min={0}
                max={240}
                value={graceAfter}
                onChange={(e) => setGraceAfter(Number(e.target.value))}
                style={{ padding: 10, borderRadius: 8, border: "1px solid #c0d0e6" }}
              />
            </label>
          </div>
          <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <span style={{ fontWeight: 600, color: "#334155" }}>Scheduled start (optional, local time)</span>
            <input
              type="datetime-local"
              value={scheduledLocal}
              onChange={(e) => setScheduledLocal(e.target.value)}
              style={{ padding: 10, borderRadius: 8, border: "1px solid #c0d0e6" }}
            />
            <span style={{ fontSize: "0.85rem", color: "#64748b" }}>
              If set, the link activates {earlyJoin} minutes before this time and ends {graceAfter} minutes after
              (start + TTL hours).
            </span>
          </label>
          <button type="button" className="primary-button" onClick={createOne} disabled={busy} style={{ maxWidth: 280 }}>
            {busy ? "Creating…" : "Generate link"}
          </button>
          {error ? <p className="error-text">{error}</p> : null}
          {lastResult ? (
            <div
              style={{
                marginTop: 8,
                padding: 16,
                background: "#f6f8fc",
                borderRadius: 12,
                border: "1px solid #dce4f0",
                fontSize: "0.92rem",
              }}
            >
              <p style={{ marginBottom: 8 }}>
                <strong>Session:</strong> {lastResult.session_id}
              </p>
              <p style={{ marginBottom: 8 }}>
                <strong>Valid:</strong> {lastResult.not_before} → {lastResult.expires_at}
              </p>
              <p style={{ marginBottom: 8, wordBreak: "break-all" }}>
                <strong>Join URL:</strong> {buildAbsoluteJoinUrl(lastResult.join_path)}
              </p>
              <p style={{ marginBottom: 8, fontSize: "0.85rem", color: "#64748b" }}>
                Same room link for everyone. On the welcome screen each person enters <strong>name</strong> and{" "}
                <strong>email</strong> (required for session links; email is the stable id). Optional URL hints:{" "}
                <code style={{ fontSize: "0.85em" }}>{"&kind=interviewee"}</code> or{" "}
                <code style={{ fontSize: "0.85em" }}>{"&kind=observer"}</code> (defaults to interviewee), plus{" "}
                <code style={{ fontSize: "0.85em" }}>{"&email=..."}</code> to pre-fill email. Legacy{" "}
                <code style={{ fontSize: "0.85em" }}>{"&role=candidate"}</code> still maps to interviewee.
              </p>
              <button
                type="button"
                className="secondary-button"
                style={{ marginTop: 8 }}
                onClick={() => copyText(buildAbsoluteJoinUrl(lastResult.join_path))}
              >
                Copy join URL
              </button>
            </div>
          ) : null}
        </div>
      </section>

      <section
        style={{
          background: "#fff",
          border: "1px solid #dce4f0",
          borderRadius: 16,
          padding: 24,
        }}
      >
        <h2 style={{ fontSize: "1.15rem", color: "#1e3148", marginBottom: 16 }}>Bulk links (same JD, many resumes)</h2>
        <p style={{ color: "#617086", marginBottom: 12, fontSize: "0.95rem" }}>
          Provide a JSON array (max 500 rows). Each object may include <code>label</code>,{" "}
          <code>resume_text</code>, and optional <code>job_description_text</code> to override the shared JD.
        </p>
        <label style={{ display: "flex", flexDirection: "column", gap: 6, marginBottom: 12 }}>
          <span style={{ fontWeight: 600, color: "#334155" }}>Shared job description</span>
          <textarea
            rows={4}
            value={bulkSharedJd}
            onChange={(e) => setBulkSharedJd(e.target.value)}
            style={{ padding: 12, borderRadius: 8, border: "1px solid #c0d0e6", fontFamily: "inherit" }}
            placeholder="Shared JD for all rows…"
          />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <span style={{ fontWeight: 600, color: "#334155" }}>Sessions JSON</span>
          <textarea
            rows={10}
            value={bulkJson}
            onChange={(e) => setBulkJson(e.target.value)}
            style={{
              padding: 12,
              borderRadius: 8,
              border: "1px solid #c0d0e6",
              fontFamily: "ui-monospace, monospace",
              fontSize: "0.88rem",
            }}
          />
        </label>
        <button
          type="button"
          className="primary-button"
          onClick={createBulk}
          disabled={bulkBusy}
          style={{ marginTop: 14, maxWidth: 320 }}
        >
          {bulkBusy ? "Creating…" : "Generate bulk links"}
        </button>
        {bulkError ? (
          <p className="error-text" style={{ marginTop: 10 }}>
            {bulkError}
          </p>
        ) : null}
        {bulkResults && bulkResults.sessions ? (
          <div style={{ marginTop: 16, maxHeight: 320, overflow: "auto", fontSize: "0.88rem" }}>
            <p style={{ marginBottom: 8, fontWeight: 600 }}>Created {bulkResults.count} sessions</p>
            <ul style={{ paddingLeft: 18, lineHeight: 1.5 }}>
              {bulkResults.sessions.map((s) => (
                <li key={s.session_id} style={{ marginBottom: 10 }}>
                  <div>{s.label || s.session_id}</div>
                  <div style={{ wordBreak: "break-all", color: "#475569" }}>
                    {buildAbsoluteJoinUrl(s.join_path)}
                  </div>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </section>
    </div>
  );
}
