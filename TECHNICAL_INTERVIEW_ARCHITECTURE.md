# Technical Interview Architecture

## Purpose

This document explains the end-to-end design of the Technical Interview Agent, including:

- overall interview journey
- stage-by-stage behavior
- orchestration logic
- coding round flow
- proctoring flow
- UI status behavior
- timing strategy for a 30 to 45 minute interview
- how the system behaves in edge cases like early drop, evasive answers, or one-word responses
- key failure areas and operational considerations

The goal of the system is to deliver a structured, credible, human-like technical interview experience where:

- the interviewer stays in control of the flow
- the candidate is given room to think and speak
- the interview feels intentional rather than random
- coding, proctoring, mandatory questions, and follow-ups all work as one orchestrated session

---

## System Goals

The Technical Interview Agent is designed to behave more like a capable human interviewer than a generic AI assistant.

Core goals:

- run a full technical interview, not just a chat
- remain interviewer-led throughout the session
- validate depth, ownership, and credibility of the candidate's experience
- ask meaningful follow-ups instead of shallow sequential prompts
- include a coding round at the right moment
- include mandatory questions before closing
- respond calmly and naturally
- remain robust enough for customer-facing use

---`

## High-Level Journey

End-to-end flow:

1. Candidate joins the voice session.
2. Alex greets the candidate and opens the interview.
3. Alex moves through structured interview stages.
4. Alex validates technical depth and experience claims.
5. Alex transitions into the coding round.
6. Candidate works in Coding Lab.
7. Alex reviews coding output and discusses it.
8. Alex returns to broader interview coverage.
9. Alex hands over to the mandatory-question layer.
10. Alex closes the interview cleanly.

The interview is not free-form. It is stage-driven and stateful.

---

## Core Components

### 1. Frontend

Location:

- [frontend/src/App.js](/Users/fci/Desktop/AI_Interview/frontend/src/App.js)
- [frontend/src/App.css](/Users/fci/Desktop/AI_Interview/frontend/src/App.css)

Responsibilities:

- candidate/interviewer voice UI
- transcript display
- technical stage/status display
- coding lab
- candidate camera preview
- browser-side basic proctoring detection
- session controls

### 2. Token Server / API Layer

Location:

- [backend/app/token_server.py](/Users/fci/Desktop/AI_Interview/backend/app/token_server.py)

Responsibilities:

- issue LiveKit tokens
- expose latest transcript
- expose technical interview runtime status
- expose coding prompt
- evaluate coding submissions
- queue coding discussion messages for Alex
- receive proctoring events from frontend
- turn qualifying proctoring events into polite queued reminders for Alex

### 3. Technical Interview Runtime

Location:

- [backend/app/technical_interview_agent.py](/Users/fci/Desktop/AI_Interview/backend/app/technical_interview_agent.py)

Responsibilities:

- connect to LiveKit as the interviewer
- receive candidate speech
- convert speech to text
- apply transcript quality controls
- maintain interview conversation state
- invoke stage planner
- ask the LLM to phrase the next response
- stream TTS back into the room
- process queued coding/proctoring messages
- write runtime state for UI

### 4. Interview Planner / Orchestrator

Location:

- [backend/app/interview_support.py](/Users/fci/Desktop/AI_Interview/backend/app/interview_support.py)

Responsibilities:

- track interview stage
- track candidate turns
- track mandatory coverage
- track coding progress
- track answer quality and credibility signals
- choose next interview plan
- decide stage transitions

This is the main orchestrator logic.

Important note:

This is not a purely free-form LLM agent. The system uses:

- deterministic state logic for control
- LLM for phrasing and conversational delivery

That makes the behavior more stable and testable.

### 5. Shared Conversation Behavior

Location:

- [backend/app/conversation_support.py](/Users/fci/Desktop/AI_Interview/backend/app/conversation_support.py)

Responsibilities:

- tone shaping
- human-style phrasing
- state-aware reply style
- spoken-response normalization

### 6. Speech Layer

Location:

- [backend/app/speech_support.py](/Users/fci/Desktop/AI_Interview/backend/app/speech_support.py)

Responsibilities:

- speech-to-text
- streaming text-to-speech
- audio playback into LiveKit

---

## Stage Model

The interview stages are:

1. `opening`
2. `background`
3. `technical_depth`
4. `coding_intro`
5. `coding_active`
6. `coding_review`
7. `post_coding_followup`
8. `behavioral`
9. `mandatory_handover`
10. `closing`

Defined in:

- [backend/app/interview_support.py](/Users/fci/Desktop/AI_Interview/backend/app/interview_support.py)

---

## What Happens In Each Stage

### `opening`

Purpose:

- start the session confidently
- establish interviewer control
- invite the candidate to begin

Typical behavior:

- Alex greets candidate
- Alex sets tone and structure
- Alex asks for introduction

### `background`

Purpose:

- gather recent role context
- understand tenure, role type, project context

Typical behavior:

- introduction
- most recent relevant role
- project context
- tech stack context

### `technical_depth`

Purpose:

- validate technical skill
- validate ownership
- validate credibility
- connect resume and job description

Typical behavior:

- architecture questions
- debugging questions
- reliability questions
- trade-off questions
- ownership follow-ups
- measurable outcome questions

This is the longest and most important stage.

### `coding_intro`

Purpose:

- cleanly transition from discussion to coding

Typical behavior:

- Alex explicitly says coding round is starting
- UI moves into Coding Lab
- candidate is told what to do next

### `coding_active`

Purpose:

- let candidate solve the coding problem
- keep discussion high level

Typical behavior:

- candidate writes code
- Alex may ask high-level reasoning questions
- Alex does not aggressively interrupt

### `coding_review`

Purpose:

- review solution quality
- validate reasoning and trade-offs

Typical behavior:

- discuss correctness
- discuss edge cases
- discuss approach
- ask one or more high-level follow-ups

### `post_coding_followup`

Purpose:

- bridge back from coding into interview discussion

Typical behavior:

- one light follow-up
- connect coding performance back to broader engineering judgment

### `behavioral`

Purpose:

- assess collaboration and judgment

Typical behavior:

- disagreement handling
- pressure situations
- communication
- ownership behavior

### `mandatory_handover`

Purpose:

- ensure all mandatory questions are covered before closing

Typical behavior:

- ask user-defined mandatory questions
- track progress
- avoid skipping required items unless interview must end early

### `closing`

Purpose:

- finish deliberately and respectfully

Typical behavior:

- final wrap-up
- final candidate comments
- controlled close

---

## Current Mandatory Questions

The current mandatory question layer contains 7 questions from:

- [backend/prompts/mandatory_questions.txt](/Users/fci/Desktop/AI_Interview/backend/prompts/mandatory_questions.txt)

They are:

1. Tell me about yourself and your most relevant recent experience.
2. What kind of technical projects have you worked on that are closest to this role?
3. Describe a technically difficult problem you solved and how you approached it.
4. Tell me about a time you had to debug a production issue or a high-pressure problem.
5. How do you make trade-offs between speed, quality, and maintainability?
6. Walk me through how you test and validate your work before shipping.
7. Describe a time you disagreed with a technical decision and how you handled it.

The UI now shows both:

- mandatory count
- full mandatory list

---

## Coding Round Flow

### Trigger

Coding starts when the orchestrator decides the interview is ready to move from technical discussion into coding.

### Coding Journey

1. Alex announces coding round.
2. Frontend moves to Coding Lab.
3. Candidate works on the problem.
4. Candidate can provide:
   - code
   - notes
   - test input
   - expected output
5. Backend evaluates code with the configured LLM.
6. Alex receives discussion content back into the live session.

Key backend endpoints:

- `GET /interview/coding`
- `POST /interview/evaluate-code`
- `POST /interview/discuss-code`

Location:

- [backend/app/token_server.py](/Users/fci/Desktop/AI_Interview/backend/app/token_server.py)

Frontend coding lab:

- [frontend/src/App.js](/Users/fci/Desktop/AI_Interview/frontend/src/App.js)

### Coding Behavior Philosophy

The coding round is not intended to become a hostile code review.

It is designed to:

- let candidate think
- let candidate explain
- validate reasoning
- discuss trade-offs and correctness
- return back to the broader interview

---

## Resume + Job Description Intelligence

The system uses both:

- sample job description
- sample resume

Configured in:

- [backend/config/technical_interview.json](/Users/fci/Desktop/AI_Interview/backend/config/technical_interview.json)

Planner functions extract:

- overlap topics between JD and resume
- resume-only topics

This supports:

- role-relevant questioning
- experience validation
- more credible interviewer behavior

Key logic:

- [backend/app/interview_support.py](/Users/fci/Desktop/AI_Interview/backend/app/interview_support.py)

---

## How Decisions Are Made

The decision path is:

```text
Candidate speech
-> speech-to-text
-> transcript filtering / quality gates
-> continuation buffering / turn finalization
-> interview state update
-> planner chooses next stage and next objective
-> LLM phrases the response
-> response is normalized for speech
-> streaming TTS plays into LiveKit
-> runtime state is written
-> frontend reflects updated state
```

Important principle:

- control = planner + state machine
- conversation quality = LLM + speech shaping

This is why the system feels structured but still natural.

---

## How Time Window Is Managed

The intended interview window is:

- minimum target: 30 minutes
- maximum target: 45 minutes

Configured in:

- [backend/config/technical_interview.json](/Users/fci/Desktop/AI_Interview/backend/config/technical_interview.json)

### Practical Time Strategy

The current system is designed to support a 30 to 45 minute interview using staged flow rather than rigid minute-by-minute timers.

A practical target breakdown is:

1. Opening: 2 to 3 minutes
2. Background: 4 to 6 minutes
3. Technical Depth: 12 to 18 minutes
4. Coding Intro + Coding Active + Coding Review + Post-Coding Follow-up: 8 to 12 minutes
5. Behavioral: 4 to 6 minutes
6. Mandatory Handover: 4 to 6 minutes
7. Closing: 1 to 3 minutes

This is not a strict schedule.

The real model is:

- technical depth gets the biggest share
- coding happens after meaningful discussion
- mandatory questions are guaranteed before closing when possible
- closing is never abrupt unless the candidate wants to leave

### What Controls Timing Today

Current timing is influenced by:

- stage progression rules
- candidate turn count
- coding completion signals
- whether mandatory questions remain
- whether candidate wants to stop

Timer shown in UI:

- `Interview Time`

This is derived from backend interview start time and updates live.

### Important Limitation

The system is not yet a hard minute-budget scheduler.

That means:

- it follows structured flow
- but it does not yet say “technical depth must stop at minute 17”

So today it is:

- orchestrated and time-aware
- not yet strictly time-boxed by stage duration

This is usually acceptable for live interviews, but it is important to understand.

---

## When Things May Be Missed

Some parts may be partially skipped or compressed in unavoidable circumstances.

Examples:

- candidate wants to leave early
- candidate is consistently unclear or evasive
- candidate gives very short answers
- coding round runs longer than expected
- long clarification loops consume time

In those cases, the orchestrator should prioritize:

1. maintain flow control
2. get meaningful evidence of technical depth
3. cover mandatory questions before closing where possible
4. close cleanly if forced

### Early Exit Scenario

If candidate indicates they need to stop:

- stop intent is detected
- planner moves toward controlled closing
- interview wraps sooner

Stop-intent logic:

- [backend/app/interview_support.py](/Users/fci/Desktop/AI_Interview/backend/app/interview_support.py)

### Evasive / One-Word Answer Scenario

If candidate gives:

- one-word answers
- vague answers
- rehearsed but shallow answers
- low-evidence claims

the planner should:

- stay on the same topic longer
- narrow the question
- ask for one concrete example
- ask for ownership
- ask for trade-offs or outcomes
- avoid jumping too quickly to the next stage

This supports a more human evaluation style.

### Candidate Trying To Fool Interviewer

The system does not directly accuse the candidate.

Instead, it validates by probing:

- specificity
- chronology
- ownership
- technical choices
- trade-offs
- measurable outcomes
- incident details

This is how strong human interviewers typically detect weak or invented answers.

### If Time Runs Short

If the interview is compressed:

- coding may become shorter
- behavioral may become lighter
- mandatory layer should still be prioritized before closing if feasible

This is the intended fallback hierarchy:

1. maintain credibility of technical assessment
2. complete mandatory layer if possible
3. close cleanly

---

## Proctoring Flow

The proctoring model is intentionally lightweight.

Browser-side checks include:

- candidate missing from frame
- multiple faces
- looking away
- phone detected
- tab hidden
- window blur

Frontend generates these events quietly.

Backend then:

- records them
- decides whether they deserve a reminder
- queues a polite spoken reminder for Alex if needed

Important behavior:

- candidate does not see a noisy proctoring dashboard
- Alex reacts calmly and politely
- reminders are throttled
- reminders wait for a natural pause

This makes proctoring feel human and non-adversarial.

Key files:

- [frontend/src/App.js](/Users/fci/Desktop/AI_Interview/frontend/src/App.js)
- [backend/app/token_server.py](/Users/fci/Desktop/AI_Interview/backend/app/token_server.py)
- [backend/app/technical_interview_agent.py](/Users/fci/Desktop/AI_Interview/backend/app/technical_interview_agent.py)

---

## UI Status Model

The technical interview UI exposes:

- Interview Time
- Current Phase
- Upcoming
- Coding
- Mandatory Layer

These are sourced from:

- LiveKit connection events for session/remote participant state
- backend runtime status file and endpoint for interview-stage state

Endpoint:

- `GET /interview/status`

Location:

- [backend/app/token_server.py](/Users/fci/Desktop/AI_Interview/backend/app/token_server.py)

### What Each Status Means

`Interview Time`

- duration since interview started

`Current Phase`

- stage Alex is currently in

`Upcoming`

- next planned stage

`Coding`

- whether coding has started, is active, or has completed review

`Mandatory Layer`

- how many mandatory items are queued or covered

### Important Reliability Note

The backend runtime state is now written proactively:

- at startup
- when the interviewer joins
- on stage transitions
- when coding starts
- after queued/live actions

This was important because earlier the UI could appear stale between candidate turns.

---

## Status Audit Tool

To confirm that live technical interview status is changing during a real session, use:

- [backend/scripts/audit_interview_status.py](/Users/fci/Desktop/AI_Interview/backend/scripts/audit_interview_status.py)

Run:

```bash
python3 backend/scripts/audit_interview_status.py --duration 45
```

It checks:

- `http://localhost:8000/interview/status`
- `runtime/technical_interview_state.json`

Exit codes:

- `0`: status changed during audit window
- `1`: no live changes observed
- `2`: endpoint or runtime file could not be read

This is a lightweight operational confidence tool.

---

## Potential Failure Areas

### 1. STT Quality Issues

Examples:

- candidate speaks softly
- short utterances
- noisy environment
- accent or microphone quality issues

Impact:

- delayed recognition
- missed candidate intent
- poor turn-taking

### 2. Turn-Taking Edge Cases

Examples:

- candidate pauses while thinking
- candidate answers in multiple short fragments

Impact:

- Alex may respond too early if the turn is mistakenly treated as complete

Mitigation:

- silence thresholds
- continuation intent detection
- held partial transcript merging

### 3. Runtime State Drift

Examples:

- UI statuses remain static
- backend runtime state is not written often enough

Mitigation:

- proactive runtime state writes
- audit script

### 4. Coding Transition Confusion

Examples:

- candidate does not understand when to move to Coding Lab
- candidate ignores coding prompt

Mitigation:

- explicit coding intro
- UI auto-switch to Coding Lab

### 5. Proctoring False Positives

Examples:

- look-away heuristic triggers unnecessarily
- object detector incorrectly flags phone

Mitigation:

- soft reminders only
- throttling
- no aggressive candidate-facing warnings

### 6. External Dependency Issues

Dependencies:

- LiveKit
- Groq
- Cartesia
- browser permissions
- token server

Impact:

- room join issues
- STT/TTS failures
- missing camera preview

---

## Interview End Conditions

Interview ends when:

- Alex reaches `closing`
- candidate explicitly wants to stop
- operator disconnects session
- room disconnects unexpectedly

The intended close is calm and deliberate.

---

## Architecture Diagram

```text
Candidate joins
   |
   v
LiveKit voice session starts
   |
   v
Opening
   |
   v
Background
   |
   v
Technical Depth
   | \
   |  \ experience validation
   |   \ JD/resume probing
   |    \ credibility probing
   v
Coding Intro
   |
   v
Coding Active
   |
   v
Coding Review
   |
   v
Post-Coding Follow-up
   |
   v
Behavioral
   |
   v
Mandatory Handover
   |
   v
Closing
   |
   v
Interview ends
```

Supporting side flows:

```text
Browser proctoring event
-> token server
-> proctoring decision
-> queued polite reminder
-> Alex speaks when there is a natural pause
```

```text
Candidate code
-> coding evaluation endpoint
-> follow-up generation
-> discussion message
-> Alex brings coding discussion back into live interview
```

---

## Summary

This system is a staged technical interview orchestrator with:

- controlled interview flow
- natural voice interaction
- coding integration
- mandatory-question enforcement
- lightweight proctoring
- runtime state tracking
- UI status visibility

It is designed to feel like a structured human interview, not an uncontrolled AI chat.

The most important architectural principle is:

- deterministic orchestration for control
- LLM phrasing for human-like delivery

That balance is what makes the system both usable and credible.
