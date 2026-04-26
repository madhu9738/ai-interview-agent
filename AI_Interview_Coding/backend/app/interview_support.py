from __future__ import annotations

import re
import time
from dataclasses import dataclass, field


STOP_PHRASES = (
    "i need to drop",
    "i have to drop",
    "i need to leave",
    "i have to leave",
    "can we stop",
    "let's stop",
    "i need to go",
)

TECH_CLARIFICATION_PATTERNS = (
    "can you explain",
    "what does that mean",
    "what do you mean",
    "can you clarify",
    "could you clarify",
    "what exactly is",
    "what exactly are",
    "According to you",
    "what is the meaning",
    "what do you define",
    "what are you referring",
    "not getting you",
    "i didn't understand",
    "i did not understand",
    "not able to understand",
    "don't understand",
)

REQUESTS_EXAMPLE_PATTERNS = (
    "give me one example",
    "give me an example",
    "give me any example",
    "what is an example",
    "tell me an example",
    "can you give an example",
    "could you give an example",
    "like what",
)

TECHNICAL_ANSWER_REQUEST_PATTERNS = (
    "can you answer",
    "could you answer",
    "you answer",
    "answer it for me",
    "answer for me",
    "give me the answer",
    "solve it for me",
    "can you solve it",
    "tell me the answer",
)

INTERVIEW_REVERSAL_PATTERNS = (
    "let me ask you",
    "i want to ask you",
    "can i ask you",
    "i have a question for you",
    "tell me your",
    "what is your",
)

SELECTION_OR_PROCESS_PATTERNS = (
    "am i selected",
    "will i be selected",
    "what are the next steps",
    "tell me the next steps",
    "next steps of the interview",
)

UNRELATED_REQUEST_PATTERNS = (
    "book the pizza",
    "book pizza",
    "order pizza",
    "book the movie",
    "book movie",
    "movie ticket",
    "organization structure",
    "org structure",
    "entire organization structure",
)

STAGE_REORDER_PATTERNS = (
    "coding first",
    "do coding first",
    "can we do coding first",
    "can we start with coding",
    "start with coding",
    "coding round first",
    "mandatory questions first",
    "start with mandatory questions",
    "can we start with mandatory questions",
    "behavioral first",
    "start with behavioral",
)

SHORTER_QUESTION_PATTERNS = (
    "short",
    "keep it short",
    "one by one",
    "one question",
    "brief question",
    "short question",
)

ALREADY_ANSWERED_PATTERNS = (
    "i already answered",
    "already answered",
    "i answered that",
    "you already asked",
    "you asked that",
    "which one you want me to explain",
    "which one do you want me to explain",
    "anything you want me to explain",
    "what do you want me to explain",
)

CONTINUATION_INTENT_PATTERNS = (
    "so",
    "and then",
    "basically",
    "actually",
    "because",
    "then",
    "also",
    "like",
    "kind of",
    "sort of",
)

TRAILING_HESITATION_PATTERNS = (
    "uh",
    "um",
    "hmm",
    "let me think",
    "give me a second",
)

STAGE_OPENING = "opening"
STAGE_BACKGROUND = "background"
STAGE_TECHNICAL = "technical_depth"
STAGE_CODING_INTRO = "coding_intro"
STAGE_CODING_ACTIVE = "coding_active"
STAGE_CODING_REVIEW = "coding_review"
STAGE_POST_CODING = "post_coding_followup"
STAGE_BEHAVIORAL = "behavioral"
STAGE_MANDATORY = "mandatory_handover"
STAGE_CLOSING = "closing"

QUESTION_KIND_MANDATORY = "mandatory"
QUESTION_KIND_PROBE = "probe"
QUESTION_KIND_FOLLOW_UP = "follow_up"
QUESTION_KIND_CODING = "coding"
QUESTION_KIND_CLOSING = "closing"

CODING_COMPLETION_PATTERNS = (
    "i am done",
    "that's my solution",
    "that is my solution",
    "that's the solution",
    "done with the solution",
)


def summarize_coding_prompt_for_voice(coding_test_text: str) -> str:
    if not coding_test_text.strip():
        return "you'll see the coding problem in the Coding Lab."

    lines = [line.strip() for line in coding_test_text.splitlines() if line.strip()]
    for line in lines:
        lower = line.lower()
        if lower.startswith("coding exercise"):
            continue
        if lower.startswith("discussion points"):
            break
        statement = line.rstrip(".")
        if statement:
            return f"the exercise is about {statement[0].lower() + statement[1:]}."

    return "you'll see the coding problem in the Coding Lab."


def _tokenize_keywords(text: str) -> list[str]:
    words = re.findall(r"[A-Za-z][A-Za-z0-9+#.-]{2,}", text.lower())
    stopwords = {
        "with",
        "from",
        "that",
        "this",
        "have",
        "your",
        "about",
        "into",
        "they",
        "them",
        "were",
        "been",
        "will",
        "would",
        "could",
        "should",
        "their",
        "there",
        "while",
        "where",
        "what",
        "when",
        "which",
        "because",
        "through",
        "using",
        "worked",
        "work",
        "experience",
        "engineer",
        "engineering",
        "candidate",
        "role",
    }
    return [word for word in words if word not in stopwords]


def extract_overlap_topics(job_description_text: str, resume_text: str, limit: int = 8) -> list[str]:
    if not job_description_text or not resume_text:
        return []
    jd_keywords = set(_tokenize_keywords(job_description_text))
    resume_keywords = set(_tokenize_keywords(resume_text))
    overlaps = [keyword for keyword in jd_keywords if keyword in resume_keywords]
    overlaps.sort()
    return overlaps[:limit]


def extract_resume_only_topics(job_description_text: str, resume_text: str, limit: int = 8) -> list[str]:
    if not resume_text:
        return []
    jd_keywords = set(_tokenize_keywords(job_description_text))
    resume_keywords = set(_tokenize_keywords(resume_text))
    unique_topics = [keyword for keyword in resume_keywords if keyword not in jd_keywords]
    unique_topics.sort()
    return unique_topics[:limit]


def candidate_wants_to_stop(transcript: str) -> bool:
    normalized = transcript.strip().lower()
    return any(phrase in normalized for phrase in STOP_PHRASES)


def candidate_is_asking_for_clarification(transcript: str) -> bool:
    normalized = transcript.strip().lower()
    return any(pattern in normalized for pattern in TECH_CLARIFICATION_PATTERNS)


def candidate_requests_example(transcript: str) -> bool:
    normalized = transcript.strip().lower()
    return any(pattern in normalized for pattern in REQUESTS_EXAMPLE_PATTERNS)


def build_example_response(interview_state: InterviewState) -> str:
    available_topics = interview_state.overlap_topics + interview_state.resume_only_topics
    if available_topics:
        topics_subset = available_topics[:3]
        if len(topics_subset) > 1:
            formatted_topics = ", ".join(topics_subset[:-1]) + f", or {topics_subset[-1]}"
        else:
            formatted_topics = topics_subset[0]
        return f"A typical backend service might be an API, a data service, or a database abstraction. Looking at your resume, you mentioned {formatted_topics}. Which of those feels closest to the backend work you've done recently?"
    return "A typical backend service might be a user-profile API, a data pipeline, or a message queue processor. Which of those feels closest to your recent work?"


def candidate_wants_shorter_question(transcript: str) -> bool:
    normalized = transcript.strip().lower()
    return normalized in SHORTER_QUESTION_PATTERNS or any(
        pattern in normalized for pattern in SHORTER_QUESTION_PATTERNS
    )


def candidate_signals_question_already_answered(transcript: str) -> bool:
    normalized = transcript.strip().lower()
    return any(pattern in normalized for pattern in ALREADY_ANSWERED_PATTERNS)


def classify_interview_derailment(transcript: str) -> str:
    normalized = transcript.strip().lower()
    if any(pattern in normalized for pattern in STAGE_REORDER_PATTERNS):
        return "stage_reorder_request"
    if any(pattern in normalized for pattern in TECHNICAL_ANSWER_REQUEST_PATTERNS):
        return "answer_request"
    if any(pattern in normalized for pattern in SELECTION_OR_PROCESS_PATTERNS):
        return "process_request"
    if any(pattern in normalized for pattern in UNRELATED_REQUEST_PATTERNS):
        return "off_topic_request"
    if any(pattern in normalized for pattern in INTERVIEW_REVERSAL_PATTERNS):
        return "role_reversal"
    return ""


def redirect_question_for_current_thread(interview_state: InterviewState) -> str:
    if interview_state.last_focus_area:
        return (
            f"Let's stay with {interview_state.last_focus_area}. "
            "What part of that work did you personally own?"
        )
    if interview_state.last_question_text:
        return (
            "Let's stay with the current interview thread. "
            "Could you answer the question I just asked in one concrete example?"
        )
    if interview_state.stage == STAGE_BACKGROUND:
        return "Let's stay with your background for the moment. What kind of backend systems have you worked on most recently?"
    if interview_state.stage == STAGE_TECHNICAL:
        return "Let's stay with your technical experience. Tell me about one backend project that best represents your work."
    if interview_state.stage in {STAGE_CODING_INTRO, STAGE_CODING_ACTIVE, STAGE_CODING_REVIEW}:
        return "Let's stay with the coding discussion. Talk me through your reasoning at a high level."
    if interview_state.stage == STAGE_BEHAVIORAL:
        return "Let's stay with the interview for now. Tell me about one situation where you had to make a difficult technical judgment call."
    return "Let's stay with the interview. Could you continue with your most relevant recent experience?"


def clarify_question_for_candidate(interview_state: InterviewState) -> str:
    last_question = interview_state.last_question_text.strip()
    last_question_lower = last_question.lower()
    focus_label = interview_state.last_focus_area or "your recent work"

    if "what kind of backend systems or services" in last_question_lower:
        return (
            "Sure. By backend work, I mean one thing you handled directly, for example an API, "
            "a data-processing service, a pipeline, a database workflow, or a system that moved data between platforms. "
            f"Which one best matches {focus_label}?"
        )

    if "what part did you personally own" in last_question_lower:
        return (
            "Sure. I’m just asking which part was mainly yours, for example the API layer, the data flow, "
            "the database side, or the business logic. Which part did you work on most directly?"
        )

    if "technical decision" in last_question_lower or "trade-off" in last_question_lower:
        return (
            "Sure. I’m looking for one choice you made while building it, for example a framework choice, "
            "a data-design choice, or a performance decision. What is one example that comes to mind?"
        )

    if "one backend project" in last_question_lower or "representative of your work" in last_question_lower:
        return (
            "No problem. I’m simply asking for one project that best reflects the kind of backend work you usually do. "
            "What is one project that comes to mind first?"
        )

    return (
        "Sure. Let me make that simpler. "
        f"Staying with {focus_label}, could you answer with one concrete example from your own work?"
    )


def candidate_has_continuation_intent(transcript: str) -> bool:
    normalized = transcript.strip().lower()
    compact = normalized.rstrip(".!? ,")
    if not compact:
        return False
    if normalized.endswith("..."):
        return True
    if any(compact.endswith(pattern) for pattern in CONTINUATION_INTENT_PATTERNS):
        return True
    if any(pattern in compact for pattern in TRAILING_HESITATION_PATTERNS):
        return True
    words = re.findall(r"\b[\w+#.-]+\b", compact)
    if len(words) <= 5 and compact.endswith(("so", "then", "because", "basically", "actually")):
        return True
    return False


def assess_answer_signal(transcript: str) -> str:
    normalized = transcript.strip().lower()
    words = re.findall(r"\b[\w+#.-]+\b", normalized)
    if len(words) <= 2:
        return "minimal"
    if len(words) <= 6:
        return "shallow"
    if any(
        marker in normalized
        for marker in (
            "for example",
            "because",
            "trade-off",
            "tradeoff",
            "we chose",
            "i decided",
            "the reason",
            "complexity",
            "edge case",
            "monitor",
            "rollback",
            "debug",
        )
    ):
        return "strong"
    if any(
        marker in normalized
        for marker in (
            "not sure",
            "i don't know",
            "i dont know",
            "maybe",
            "kind of",
            "sort of",
            "approximately",
        )
    ):
        return "unclear"
    if len(words) >= 20:
        return "strong"
    return "adequate"


def assess_credibility_signal(transcript: str) -> str:
    normalized = transcript.strip().lower()
    if len(re.findall(r"\b[\w+#.-]+\b", normalized)) <= 4:
        return "low_evidence"
    strong_markers = sum(
        1
        for marker in (
            "i owned",
            "i led",
            "because",
            "trade-off",
            "tradeoff",
            "latency",
            "throughput",
            "incident",
            "root cause",
            "rollback",
            "metric",
            "sla",
            "cache",
            "queue",
            "database",
            "deployment",
            "monitoring",
        )
        if marker in normalized
    )
    vague_markers = sum(
        1
        for marker in (
            "something",
            "stuff",
            "many things",
            "a to a",
            "etc",
            "and all",
            "kind of",
            "sort of",
        )
        if marker in normalized
    )
    if vague_markers >= 2 or (vague_markers and strong_markers == 0):
        return "needs_verification"
    if strong_markers >= 2:
        return "grounded"
    return "mixed"


def looks_like_question(text: str) -> bool:
    normalized = text.strip().lower()
    return normalized.endswith("?") or normalized.startswith(
        ("how ", "what ", "why ", "when ", "which ", "can ", "could ", "do ", "did ")
    )


def topic_to_question(topic: str, *, from_resume_only: bool) -> str:
    if from_resume_only:
        return (
            f"I noticed {topic} on your resume. "
            f"Tell me about one project where you used it."
        )
    return (
        f"This role touches {topic}. "
        f"Tell me about one concrete situation where you used it."
    )


def normalize_topic_key(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


@dataclass
class InterviewState:
    started_at: float = field(default_factory=time.time)
    stage: str = STAGE_OPENING
    stage_turns: int = 0
    candidate_turns: int = 0
    mandatory_questions_asked: list[str] = field(default_factory=list)
    coding_test_started: bool = False
    coding_test_completed: bool = False
    coding_review_completed: bool = False
    post_coding_followup_completed: bool = False
    candidate_wants_to_end: bool = False
    last_focus_area: str = ""
    asked_questions: list[str] = field(default_factory=list)
    overlap_topics: list[str] = field(default_factory=list)
    resume_only_topics: list[str] = field(default_factory=list)
    planned_topics: list[str] = field(default_factory=list)
    covered_topics: list[str] = field(default_factory=list)
    question_count: int = 0
    last_question_text: str = ""
    last_question_kind: str = ""
    answer_signal: str = "adequate"
    credibility_signal: str = "mixed"
    coding_turns: int = 0
    coding_question_index: int = 1
    max_coding_questions: int = 4
    coding_prompt_delivered: bool = False
    behavioral_question_asked: bool = False
    mandatory_handover_started: bool = False
    completed_stages: list[str] = field(default_factory=list)
    consecutive_low_signal_answers: int = 0
    consecutive_irrelevant_answers: int = 0
    substantive_background_answers: int = 0
    substantive_technical_answers: int = 0

    def elapsed_minutes(self) -> int:
        return int((time.time() - self.started_at) / 60)


@dataclass
class InterviewPlan:
    stage: str
    question_kind: str
    objective: str
    target_question: str = ""
    target_topic: str = ""
    question_id: str = ""
    should_ask_question: bool = True
    should_wrap_up: bool = False
    should_clarify_only: bool = False
    coding_should_start: bool = False
    target_question_is_instruction: bool = False
    notes: list[str] = field(default_factory=list)


def _question_id(question: str, prefix: str = "mandatory") -> str:
    normalized = normalize_topic_key(question)
    return f"{prefix}:{normalized}"


def _mark_topic_covered(interview_state: InterviewState, topic: str) -> None:
    key = normalize_topic_key(topic)
    if key and key not in interview_state.covered_topics:
        interview_state.covered_topics.append(key)


def _next_uncovered_topic(interview_state: InterviewState) -> tuple[str, bool]:
    for topic in interview_state.overlap_topics:
        key = normalize_topic_key(topic)
        if key not in interview_state.covered_topics:
            return topic, False
    for topic in interview_state.resume_only_topics:
        key = normalize_topic_key(topic)
        if key not in interview_state.covered_topics:
            return topic, True
    return "", False


def _has_pending_mandatory(interview_state: InterviewState, mandatory_questions: list[str]) -> bool:
    return bool(next_mandatory_question(interview_state, mandatory_questions))


def _coding_candidate_completed(
    config,
    interview_state: InterviewState,
    transcript: str,
    *,
    coding_evaluation_path=None,
) -> bool:
    normalized = transcript.strip().lower()
    if any(phrase in normalized for phrase in CODING_COMPLETION_PATTERNS):
        return True

    # Auto-detect Submit click: only count the file if it was written AFTER the session started
    from pathlib import Path

    if coding_evaluation_path is not None:
        eval_path = Path(coding_evaluation_path)
    elif config is not None:
        root_dir = Path(__file__).resolve().parents[2]
        eval_path = root_dir / "runtime" / f"{config.interview_type}_coding_evaluation.json"
    else:
        eval_path = Path()
    if eval_path.exists():
        file_mtime = eval_path.stat().st_mtime
        # Only treat as a new submission if file is newer than the interview start time
        if file_mtime > interview_state.started_at:
            return True

    return (
        "complexity" in normalized
        and any(token in normalized for token in ("o(", "big o", "time", "space"))
    )


def update_interview_state(*args, coding_evaluation_path=None) -> None:
    if not args:
        raise TypeError("update_interview_state() missing required arguments")

    if isinstance(args[0], InterviewState):
        config = None
        try:
            interview_state, transcript, mandatory_questions = args
        except ValueError as exc:
            raise TypeError(
                "update_interview_state() expected (interview_state, transcript, mandatory_questions)"
            ) from exc
    else:
        try:
            config, interview_state, transcript, mandatory_questions = args
        except ValueError as exc:
            raise TypeError(
                "update_interview_state() expected (config, interview_state, transcript, mandatory_questions)"
            ) from exc

    interview_state.candidate_turns += 1
    interview_state.stage_turns += 1
    interview_state.answer_signal = assess_answer_signal(transcript)
    interview_state.credibility_signal = assess_credibility_signal(transcript)
    if interview_state.answer_signal in {"minimal", "shallow", "unclear"}:
        interview_state.consecutive_low_signal_answers += 1
    else:
        interview_state.consecutive_low_signal_answers = 0

    if (
        interview_state.answer_signal in {"minimal", "shallow", "unclear"}
        or interview_state.credibility_signal in {"low_evidence", "needs_verification"}
    ):
        interview_state.consecutive_irrelevant_answers += 1
    else:
        interview_state.consecutive_irrelevant_answers = 0

    if candidate_wants_to_stop(transcript):
        interview_state.candidate_wants_to_end = True
    if interview_state.last_focus_area:
        _mark_topic_covered(interview_state, interview_state.last_focus_area)

    if (
        interview_state.stage == STAGE_BACKGROUND
        and interview_state.answer_signal in {"adequate", "strong"}
        and interview_state.credibility_signal in {"mixed", "grounded"}
    ):
        interview_state.substantive_background_answers += 1

    if (
        interview_state.stage == STAGE_TECHNICAL
        and interview_state.answer_signal in {"adequate", "strong"}
        and interview_state.credibility_signal in {"mixed", "grounded"}
    ):
        interview_state.substantive_technical_answers += 1

    if interview_state.stage in {STAGE_CODING_INTRO, STAGE_CODING_ACTIVE} and interview_state.coding_test_started:
        interview_state.coding_turns += 1
        if _coding_candidate_completed(
            config,
            interview_state,
            transcript,
            coding_evaluation_path=coding_evaluation_path,
        ):
            interview_state.coding_test_completed = True


def next_mandatory_question(interview_state: InterviewState, mandatory_questions: list[str]) -> str:
    for question in mandatory_questions:
        if question not in interview_state.mandatory_questions_asked:
            return question
    return ""


def should_start_coding_test(config, interview_state: InterviewState) -> bool:
    if interview_state.coding_test_started:
        return False
    if interview_state.stage != STAGE_TECHNICAL:
        return False
    ready, _, _ = stage_is_ready_to_progress(config, interview_state, STAGE_TECHNICAL)
    return ready


def readiness_threshold_for_progress(config, interview_state: InterviewState) -> float:
    if not config:
        return 1.0
    elapsed = interview_state.elapsed_minutes()
    target_max = max(1, config.interview_target_max_minutes)
    if elapsed >= target_max:
        return 0.5
    if elapsed >= int(target_max * 0.85):
        return 0.7
    return 1.0


def background_readiness_score(interview_state: InterviewState) -> float:
    score = 0.0
    if interview_state.substantive_background_answers >= 1:
        score += 0.35
    if interview_state.substantive_background_answers >= 2:
        score += 0.3
    if interview_state.stage_turns >= 2:
        score += 0.15
    if interview_state.stage_turns >= 4:
        score += 0.50
    if interview_state.answer_signal in {"adequate", "strong"}:
        score += 0.1
    if interview_state.credibility_signal in {"mixed", "grounded"}:
        score += 0.1
    return min(score, 1.0)


def technical_readiness_score(interview_state: InterviewState) -> float:
    score = 0.0
    if interview_state.substantive_technical_answers >= 1:
        score += 0.25
    if interview_state.substantive_technical_answers >= 2:
        score += 0.2
    if interview_state.substantive_technical_answers >= 3:
        score += 0.2
    if len(interview_state.covered_topics) >= 2:
        score += 0.1
    if len(interview_state.covered_topics) >= 3:
        score += 0.1
    if interview_state.stage_turns >= 4:
        score += 0.25
    if interview_state.stage_turns >= 6:
        score += 0.50
    if interview_state.answer_signal in {"adequate", "strong"}:
        score += 0.05
    if interview_state.credibility_signal == "grounded":
        score += 0.1
    return min(score, 1.0)


def behavioral_readiness_score(interview_state: InterviewState) -> float:
    score = 0.0
    if interview_state.behavioral_question_asked:
        score += 0.5
    if interview_state.answer_signal in {"adequate", "strong"}:
        score += 0.2
    if interview_state.credibility_signal in {"mixed", "grounded"}:
        score += 0.15
    if interview_state.candidate_turns >= 1:
        score += 0.15
    return min(score, 1.0)


def stage_is_ready_to_progress(config, interview_state: InterviewState, stage: str) -> tuple[bool, float, float]:
    threshold = readiness_threshold_for_progress(config, interview_state)
    if stage == STAGE_BACKGROUND:
        score = background_readiness_score(interview_state)
    elif stage == STAGE_TECHNICAL:
        score = technical_readiness_score(interview_state)
    elif stage == STAGE_BEHAVIORAL:
        score = behavioral_readiness_score(interview_state)
    else:
        score = 1.0
    return score >= threshold, score, threshold


def mark_question_asked(
    interview_state: InterviewState,
    question: str,
    mandatory_questions: list[str],
    *,
    tracking_id: str = "",
) -> None:
    tracking_value = tracking_id or question
    if tracking_value:
        interview_state.asked_questions.append(tracking_value)
    if question in mandatory_questions and question not in interview_state.mandatory_questions_asked:
        interview_state.mandatory_questions_asked.append(question)
    interview_state.question_count += 1
    interview_state.last_question_text = question
    if tracking_value == "coding_test" or interview_state.stage in {STAGE_CODING_INTRO, STAGE_CODING_ACTIVE}:
        interview_state.coding_test_started = True
        interview_state.coding_prompt_delivered = True
        interview_state.last_question_kind = QUESTION_KIND_CODING
    elif tracking_value == "coding_review":
        interview_state.coding_review_completed = True
        interview_state.last_question_kind = QUESTION_KIND_FOLLOW_UP
    elif tracking_value == "post_coding_followup":
        interview_state.post_coding_followup_completed = True
        interview_state.last_question_kind = QUESTION_KIND_FOLLOW_UP
    elif tracking_value == "behavioral_follow_up":
        interview_state.behavioral_question_asked = True
        interview_state.last_question_kind = QUESTION_KIND_FOLLOW_UP
    elif question in mandatory_questions:
        interview_state.mandatory_handover_started = True
        interview_state.last_question_kind = QUESTION_KIND_MANDATORY
    elif question:
        interview_state.last_question_kind = QUESTION_KIND_PROBE


def transition_to_stage(interview_state: InterviewState, next_stage: str) -> None:
    if next_stage == interview_state.stage:
        return
    if interview_state.stage not in interview_state.completed_stages:
        interview_state.completed_stages.append(interview_state.stage)
    interview_state.stage = next_stage
    interview_state.stage_turns = 0


def choose_next_coding_plan(config, interview_state: InterviewState, transcript: str) -> InterviewPlan:
    """
    Dedicated planner for coding-only interviews.

    Flow:  opening → coding_intro → coding_active → coding_review → post_coding → closing

    No technical background, no behavioral round, no mandatory technical questions.
    """
    candidate_requested_clarification = candidate_is_asking_for_clarification(transcript)
    candidate_requested_example = candidate_requests_example(transcript)
    derailment_type = classify_interview_derailment(transcript)
    elapsed = interview_state.elapsed_minutes()

    # ── Hard stop ─────────────────────────────────────────────────────────────
    if interview_state.candidate_wants_to_end or elapsed >= config.interview_target_max_minutes:
        return InterviewPlan(
            stage=STAGE_CLOSING,
            question_kind=QUESTION_KIND_CLOSING,
            objective="close the coding interview professionally",
            target_question=(
                "We are close to time. Thanks for working through the exercise. "
                "Is there anything about your approach you would like to add before we wrap up?"
            ),
            question_id="closing:final_wrap",
            should_wrap_up=True,
            notes=["Candidate requested stop or time limit reached."],
        )

    # ── Derailment guards ──────────────────────────────────────────────────────
    if derailment_type:
        redirect = "Let's stay focused on the coding exercise."
        return InterviewPlan(
            stage=interview_state.stage,
            question_kind=QUESTION_KIND_FOLLOW_UP,
            objective="redirect candidate back to the coding exercise",
            target_question=redirect,
            question_id=f"guardrail:{derailment_type}",
            notes=["Candidate attempted to derail the coding session."],
        )

    # ── Opening: first response after greeting ─────────────────────────────────
    if (
        interview_state.stage == STAGE_OPENING
        and "opening:greeting" in interview_state.asked_questions
        and "opening:setup" not in interview_state.asked_questions
    ):
        return InterviewPlan(
            stage=STAGE_OPENING,
            question_kind=QUESTION_KIND_PROBE,
            objective="acknowledge their well-being naturally, briefly mention this is a 30-minute proctored coding session (keep camera on), and ask if they have any questions before starting.",
            target_question="React naturally to what they said. Then YOU MUST explicitly state that this is a 30-minute proctored coding session and remind them to keep their camera on. Finally, ask if they have any questions before starting.",
            question_id="opening:setup",
            target_question_is_instruction=True,
            notes=["Make it natural. Acknowledge what they said, smoothly state the proctoring rules (~30 mins, camera on), and invite any questions."],
        )

    if interview_state.stage == STAGE_OPENING:
        return InterviewPlan(
            stage=STAGE_CODING_INTRO,
            question_kind=QUESTION_KIND_CODING,
            objective=f"Present coding question 1 of {interview_state.max_coding_questions}",
            target_question="Natively generate and explain Coding Question 1 from their resume/JD. Difficulty: Very Easy. Ask if they have clarifying questions.",
            question_id="coding_test_q1",
            coding_should_start=True,
            target_question_is_instruction=True,
            notes=["Coding interview: generate the first coding problem based natively on their profile."],
        )

    # ── Clarification of the problem ──────────────────────────────────────────
    if candidate_requested_clarification and interview_state.stage in {
        STAGE_CODING_INTRO, STAGE_CODING_ACTIVE
    }:
        return InterviewPlan(
            stage=interview_state.stage,
            question_kind=QUESTION_KIND_FOLLOW_UP,
            objective="clarify the coding problem without giving away the solution",
            target_question=(
                "Happy to clarify. "
                + (clarify_question_for_candidate(interview_state) if interview_state.last_question_text
                   else "Which part of the problem would you like me to explain?")
            ),
            question_id="clarification:coding_problem",
            should_clarify_only=True,
            notes=["Clarify the problem statement, do not solve it."],
        )

    if candidate_requested_example and interview_state.stage in {STAGE_CODING_INTRO, STAGE_CODING_ACTIVE}:
        return InterviewPlan(
            stage=interview_state.stage,
            question_kind=QUESTION_KIND_FOLLOW_UP,
            objective="walk through a concrete example to help the candidate understand the problem",
            target_question=(
                "Sure. Let me walk through the example in the problem. "
                "Given the sample input, trace through what the expected output should be and why."
            ),
            question_id="clarification:example",
            notes=["Provide the example from the problem statement, do not reveal the algorithm."],
        )

    # ── coding_intro: present the problem ─────────────────────────────────────
    if interview_state.stage == STAGE_CODING_INTRO:
        return InterviewPlan(
            stage=STAGE_CODING_ACTIVE,
            question_kind=QUESTION_KIND_CODING,
            objective="invite questions and explain controls before candidate starts coding",
            target_question=(
                "Do you have any clarifying questions before you start, "
                "or would you like to talk through your approach first? "
                "When you are ready, click Start Coding and I will go on mute. "
                "If you get stuck or need a nudge, just say so. "
                "Once you are done, click Submit and we will walk through it together."
            ),
            question_id="coding_active_prompt",
            target_topic="coding_test",
            notes=["Invite questions, explain Start and Submit buttons, then wait."],
        )

    # ── coding_active: candidate is coding ────────────────────────────────────
    if interview_state.stage == STAGE_CODING_ACTIVE and not interview_state.coding_test_completed:
        return InterviewPlan(
            stage=STAGE_CODING_ACTIVE,
            question_kind=QUESTION_KIND_CODING,
            objective="support candidate during coding without solving the problem",
            target_question="How are you thinking about it so far? Feel free to think out loud.",
            question_id="coding_test_follow_up",
            target_topic="coding_test",
            should_ask_question=False,
            notes=["Agent is muted via file flag. Only respond to direct questions."],
        )

    # ── coding submitted ───────────────────────────────────────────────────────
    if interview_state.stage in {STAGE_CODING_ACTIVE, STAGE_CODING_INTRO} and interview_state.coding_test_completed:
        return InterviewPlan(
            stage=STAGE_CODING_REVIEW,
            question_kind=QUESTION_KIND_FOLLOW_UP,
            objective="ask candidate to walk through their submitted solution",
            target_question=(
                "I can see you have submitted your solution. "
                "Walk me through it as if you were explaining it to a teammate reviewing your pull request."
            ),
            question_id="coding_review",
            target_topic="coding_test",
            notes=["Start the review with a walkthrough request, not immediate critique."],
        )

    # ── coding_review: follow-up questions ────────────────────────────────────
    if interview_state.stage == STAGE_CODING_REVIEW:
        # Instead of ripping through predefined mandatory questions, 
        # let the LLM naturally probe the candidate's solution for a few turns.
        if interview_state.stage_turns < 2:
            return InterviewPlan(
                stage=STAGE_CODING_REVIEW,
                question_kind=QUESTION_KIND_FOLLOW_UP,
                objective="evaluate solution briefly and acknowledge it natively",
                target_question="",
                question_id="coding_review_followup",
                target_topic=f"coding_test_q{interview_state.coding_question_index}",
                notes=["Briefly acknowledge their answer. Only ask follow-ups if their solution is broken or needs obvious explanation. Do not drag out the review. Explain the solution if they failed."],
            )
            
        # Time to transition
        if interview_state.coding_question_index < interview_state.max_coding_questions:
            # Advance to next question
            interview_state.coding_question_index += 1
            interview_state.coding_test_started = False
            interview_state.coding_test_completed = False
            interview_state.coding_turns = 0
            
            difficulty_map = {1: "Very Easy", 2: "Very Easy", 3: "Medium", 4: "Slightly Complex"}
            diff = difficulty_map.get(interview_state.coding_question_index, "Medium")
            
            return InterviewPlan(
                stage=STAGE_CODING_INTRO,
                question_kind=QUESTION_KIND_CODING,
                objective=f"Present coding question {interview_state.coding_question_index} of {interview_state.max_coding_questions}",
                target_question=f"Acknowledge their previous submission natively. Then, generate and explain Coding Question {interview_state.coding_question_index} based on their resume/JD. Difficulty MUST be: {diff}. Ask if they have clarifying questions.",
                question_id=f"coding_test_q{interview_state.coding_question_index}",
                coding_should_start=True,
                target_question_is_instruction=True,
                notes=["Generate next escalating coding question native to their profile."],
            )

        return InterviewPlan(
            stage=STAGE_POST_CODING,
            question_kind=QUESTION_KIND_FOLLOW_UP,
            objective="ask one final post-coding follow-up before closing",
            target_question=(
                "We've gone through all the exercises today. One last thing — how do you generally think about testing these kinds of algorithms before shipping to production?"
            ),
            question_id="post_coding_followup",
            target_topic="coding_test_final",
            notes=["Single targeted follow-up on testing strategy before closing."],
        )

    # ── post_coding → close ────────────────────────────────────────────────────
    if interview_state.stage == STAGE_POST_CODING:
        return InterviewPlan(
            stage=STAGE_CLOSING,
            question_kind=QUESTION_KIND_CLOSING,
            objective="close the coding session cleanly",
            target_question=(
                "That is everything from my side. "
                "Thank you for working through the problem with me. "
                "Is there anything about your solution or your approach you would like to add before we wrap up?"
            ),
            question_id="closing:final_wrap",
            should_wrap_up=True,
            notes=["Close the coding session — no technical background or behavioral questions."],
        )

    # ── Default: close ─────────────────────────────────────────────────────────
    return InterviewPlan(
        stage=STAGE_CLOSING,
        question_kind=QUESTION_KIND_CLOSING,
        objective="close the coding interview",
        target_question=(
            "Thank you for your time today. "
            "Is there anything you would like to add before we close?"
        ),
        question_id="closing:default",
        should_wrap_up=True,
        notes=["Fallback close for coding interview."],
    )


def choose_next_interview_plan(config, interview_state: InterviewState, transcript: str) -> InterviewPlan:

    pending_mandatory = next_mandatory_question(interview_state, config.mandatory_questions)
    candidate_requested_example = candidate_requests_example(transcript)
    candidate_requested_clarification = candidate_is_asking_for_clarification(transcript)
    candidate_signaled_repeat = candidate_signals_question_already_answered(transcript)
    derailment_type = classify_interview_derailment(transcript)
    elapsed = interview_state.elapsed_minutes()
    coding_voice_summary = summarize_coding_prompt_for_voice(config.coding_test_text or "")

    # Opening guard: after the greeting, always deliver the opening setup (expectations + structure)
    # before reacting to "shallow" greeting replies like "I'm good."
    if (
        interview_state.stage == STAGE_OPENING
        and "opening:greeting" in interview_state.asked_questions
        and "opening:setup" not in interview_state.asked_questions
    ):
        # For coding-only interviews, skip the "technical discussion first" setup entirely
        # and go straight to presenting the coding exercise.
        if config.interview_type == "coding":
            return InterviewPlan(
                stage=STAGE_CODING_INTRO,
                question_kind=QUESTION_KIND_CODING,
                objective="move directly to the coding exercise without any technical background setup",
                target_question=(
                    "Here's the exercise. Take a moment to read through the problem in the Coding Lab, "
                    "and just let me know when you've had a chance to look at it."
                ),
                question_id="opening:setup",
                coding_should_start=True,
                notes=["Coding interview: skip technical discussion setup, go straight to the problem."],
            )
        return InterviewPlan(
            stage=STAGE_OPENING,
            question_kind=QUESTION_KIND_FOLLOW_UP,
            objective="set expectations calmly and establish a trustworthy, human interview tone",
            target_question="Before we dive in, do you have any questions for me?",
            question_id="opening:setup",
            should_ask_question=True,
            notes=[
                "Keep this warm, mature, and human. No hype language.",
                "If the candidate asked how you are, reciprocate briefly; otherwise skip it.",
                "Give a short proctoring heads-up (camera on, avoid app switching) without sounding accusatory.",
                "Set the structure and time expectation briefly (about 30 minutes; technical discussion then coding).",
                "End with exactly one clear question: 'Do you have any questions for me?'",
            ],
        )

    if candidate_wants_to_stop(transcript) and derailment_type == "stage_reorder_request":
        redirect_question = redirect_question_for_current_thread(interview_state)
        return InterviewPlan(
            stage=interview_state.stage,
            question_kind=QUESTION_KIND_FOLLOW_UP,
            objective="acknowledge the early-exit constraint while keeping interviewer control over the flow",
            target_question=(
                "I’d still like to keep the structure interviewer-led so I can evaluate you properly. "
                "Since you may need to leave early, I’ll prioritize the most important parts from here. "
                f"For now, {redirect_question[0].lower() + redirect_question[1:]}"
            ),
            question_id="guardrail:stage_reorder_early_exit",
            target_topic=interview_state.last_focus_area,
            notes=[
                "The candidate requested a stage reorder while also indicating an early-exit constraint.",
                "Acknowledge the constraint, but keep the interviewer in control of what gets prioritized.",
            ],
        )

    if interview_state.candidate_wants_to_end or elapsed >= config.interview_target_max_minutes:
        return InterviewPlan(
            stage=STAGE_CLOSING,
            question_kind=QUESTION_KIND_CLOSING,
            objective="wrap up the interview professionally and confirm final thoughts",
            target_question=(
                "We're close to time, so I'd like to wrap up well. "
                "Before we close, is there one project, decision, or achievement you want to make sure I remember from this discussion?"
            ),
            question_id="closing:final_reflection",
            should_wrap_up=True,
            notes=["Candidate requested to stop or interview has reached the planned end."],
        )

    if candidate_requested_example:
        return InterviewPlan(
            stage=interview_state.stage,
            question_kind=QUESTION_KIND_FOLLOW_UP,
            objective="provide concrete examples from the candidate's background to help them answer",
            target_question=build_example_response(interview_state),
            question_id="clarification:example_provided",
            should_ask_question=True,
            should_clarify_only=False,
            notes=[
                "The candidate asked for an example.",
                "Provide a concrete example customized to their resume.",
            ],
        )

    if candidate_requested_clarification and interview_state.last_question_text:
        return InterviewPlan(
            stage=interview_state.stage,
            question_kind=QUESTION_KIND_FOLLOW_UP,
            objective="clarify the previous interview question in simpler language and give the candidate an easier way in",
            target_question=clarify_question_for_candidate(interview_state),
            question_id="clarification:reframe",
            should_ask_question=True,
            should_clarify_only=False,
            notes=[
                f"Reframe the last question in simpler terms: {interview_state.last_question_text}",
                "Define the term briefly, give examples, then ask one easier question.",
            ],
        )

    if candidate_signaled_repeat and interview_state.last_question_text:
        focus_label = interview_state.last_focus_area or "the example you just mentioned"
        return InterviewPlan(
            stage=interview_state.stage,
            question_kind=QUESTION_KIND_FOLLOW_UP,
            objective="narrow the thread when the candidate indicates the previous question was already answered",
            target_question=(
                f"Understood. Let's make it specific and stay with {focus_label}. "
                "What was one service or component you personally built or maintained most closely?"
            ),
            target_topic=interview_state.last_focus_area,
            question_id=f"follow_up:already_answered:{normalize_topic_key(interview_state.last_question_text)}",
            notes=[
                "The candidate indicated the previous broad question was already answered.",
                "Do not repeat the same wording; narrow to one specific ownership example.",
            ],
        )

    if derailment_type:
        redirect_question = redirect_question_for_current_thread(interview_state)
        if derailment_type == "stage_reorder_request":
            return InterviewPlan(
                stage=interview_state.stage,
                question_kind=QUESTION_KIND_FOLLOW_UP,
                objective="decline candidate-driven stage reordering and keep the planned interview structure",
                target_question=(
                    "I'd like to keep the structure as planned so I can evaluate you properly. "
                    "We'll get to the coding round shortly. "
                    f"For now, {redirect_question[0].lower() + redirect_question[1:]}"
                ),
                question_id="guardrail:stage_reorder_request",
                target_topic=interview_state.last_focus_area,
                notes=[
                    "The candidate is trying to change the interview sequence.",
                    "Allow stage changes only from the interviewer or system, unless there is an early-exit constraint.",
                ],
            )
        if derailment_type == "answer_request":
            return InterviewPlan(
                stage=interview_state.stage,
                question_kind=QUESTION_KIND_FOLLOW_UP,
                objective="decline to answer on the candidate's behalf and redirect back to the interview",
                target_question=(
                    "I can clarify the question if helpful, but I won't answer it on your behalf. "
                    f"{redirect_question}"
                ),
                question_id="guardrail:answer_request",
                target_topic=interview_state.last_focus_area,
                notes=[
                    "The candidate is asking the interviewer to provide the answer.",
                    "Decline politely, keep interviewer control, and redirect to the current thread.",
                ],
            )
        if derailment_type == "process_request":
            return InterviewPlan(
                stage=interview_state.stage,
                question_kind=QUESTION_KIND_FOLLOW_UP,
                objective="defer process or selection questions until later and keep the interview on track",
                target_question=(
                    "I'll leave selection decisions and next-step details to the appropriate follow-up later. "
                    f"For now, {redirect_question[0].lower() + redirect_question[1:]}"
                ),
                question_id="guardrail:process_request",
                target_topic=interview_state.last_focus_area,
                notes=[
                    "The candidate is asking about selection or process instead of answering.",
                    "Acknowledge briefly, defer politely, and return to evaluation.",
                ],
            )
        if derailment_type == "off_topic_request":
            return InterviewPlan(
                stage=interview_state.stage,
                question_kind=QUESTION_KIND_FOLLOW_UP,
                objective="decline unrelated requests and return to the interview",
                target_question=(
                    "I’m going to keep us focused on the interview rather than unrelated requests. "
                    f"{redirect_question}"
                ),
                question_id="guardrail:off_topic_request",
                target_topic=interview_state.last_focus_area,
                notes=[
                    "The candidate is attempting to derail the interview with an unrelated request.",
                    "Stay calm, polite, and interviewer-led.",
                ],
            )
        return InterviewPlan(
            stage=interview_state.stage,
            question_kind=QUESTION_KIND_FOLLOW_UP,
            objective="prevent role reversal and keep the interview interviewer-led",
            target_question=(
                "I’ll keep leading the interview from this side. "
                f"{redirect_question}"
            ),
            question_id="guardrail:role_reversal",
            target_topic=interview_state.last_focus_area,
            notes=[
                "The candidate is trying to reverse the interviewer/candidate roles.",
                "Keep control, avoid becoming a generic assistant, and return to evaluation.",
            ],
        )

    if candidate_wants_shorter_question(transcript) and interview_state.last_question_text:
        return InterviewPlan(
            stage=interview_state.stage,
            question_kind=QUESTION_KIND_FOLLOW_UP,
            objective="narrow the previous question and make it easier to answer one step at a time",
            target_question=(
                "No problem, let's keep it simple. "
                "What was the service or product you were working on?"
            ),
            question_id="follow_up:narrow_scope",
            target_topic=interview_state.last_focus_area,
            notes=[
                "The candidate asked for a shorter question.",
                "Slow the pace down and ask one smaller question instead of stacking multiple asks.",
            ],
        )

    # During the opening, we want a predictable hand-off into the background round.
    # Avoid triggering "credibility rescue" follow-ups off the opening setup question.
    if (
        interview_state.stage != STAGE_OPENING
        and interview_state.consecutive_irrelevant_answers == 2
        and interview_state.last_question_text
    ):
        return InterviewPlan(
            stage=interview_state.stage,
            question_kind=QUESTION_KIND_FOLLOW_UP,
            objective="pull the candidate back from vague or irrelevant answers into one concrete example using their background",
            target_question=build_example_response(interview_state),
            target_topic=interview_state.last_focus_area,
            question_id=f"credibility:{normalize_topic_key(interview_state.last_question_text)}",
            notes=[
                "The candidate has given repeated vague, low-evidence, or off-thread answers.",
                "Provide a concrete example from their resume.",
            ],
        )

    if (
        interview_state.stage != STAGE_OPENING
        and interview_state.answer_signal in {"minimal", "shallow", "unclear"}
        and interview_state.last_question_text
    ):
        if interview_state.consecutive_low_signal_answers >= 3 or interview_state.consecutive_irrelevant_answers >= 3:
            pass
        else:
            focus_label = interview_state.last_focus_area or "your last example"
            follow_up_question = (
                f"Got it. I'd love to hear a bit more about {focus_label}, if you have an example?"
            )
            if interview_state.credibility_signal in {"low_evidence", "needs_verification"}:
                follow_up_question = (
                    "Got it. I'd love to hear a bit more about the specific piece you owned, if you have an example in mind?"
                )
            return InterviewPlan(
                stage=interview_state.stage,
                question_kind=QUESTION_KIND_FOLLOW_UP,
                objective="stay on the current thread and gently ask for more detail",
                target_question=follow_up_question,
                target_topic=interview_state.last_focus_area,
                question_id=f"follow_up:{normalize_topic_key(interview_state.last_question_text)}",
                notes=[
                    "Do not jump to the next interview section yet.",
                    "The candidate gave a shallow answer.",
                    "Keep the pacing calm and ask for an example gently.",
                ],
            )

    if interview_state.stage == STAGE_OPENING:
        if config.interview_type == "coding":
            return InterviewPlan(
                stage=STAGE_CODING_INTRO,
                question_kind=QUESTION_KIND_CODING,
                objective="move directly from opening to the coding challenge",
                target_question=(
                    "Here's the exercise. Take a moment to read through the problem in the Coding Lab, "
                    "and just let me know when you've had a chance to look at it."
                ),
                question_id="coding_test",
                target_topic="coding_test",
                coding_should_start=True,
                notes=["Bypass the background round and jump straight to coding."],
            )
        return InterviewPlan(
            stage=STAGE_BACKGROUND,
            question_kind=QUESTION_KIND_PROBE,
            objective="move from opening into experience background with one clear question",
            target_question="Sounds good. To start, could you give me a quick overview of your current role and the backend work you've been doing most recently?",
            question_id="background:recent_backend_work",
            notes=["Use the candidate's introduction as context and move into recent experience."],
        )

    if interview_state.stage == STAGE_BACKGROUND:
        background_ready, background_score, background_threshold = stage_is_ready_to_progress(
            config,
            interview_state,
            STAGE_BACKGROUND,
        )
        if not background_ready:
            if interview_state.last_question_text == "What kind of backend systems or services have you spent the most time working on in that role?":
                focus_label = interview_state.last_focus_area or "that work"
                return InterviewPlan(
                    stage=STAGE_BACKGROUND,
                    question_kind=QUESTION_KIND_PROBE,
                    objective="narrow the background discussion to one concrete service instead of repeating the same broad scope question",
                    target_question=(
                        "Good, that gives me some context. "
                        f"Within {focus_label}, what was one backend service or component you personally worked on most closely?"
                    ),
                    question_id="background:service_example",
                    notes=[
                        "The broad background scope question has already been asked.",
                        f"Background readiness is {background_score:.0%}; need {background_threshold:.0%} before moving on.",
                        "Now narrow to one concrete service or component.",
                    ],
                )
            return InterviewPlan(
                stage=STAGE_BACKGROUND,
                question_kind=QUESTION_KIND_PROBE,
                objective="continue background discovery before going deeper technically",
                target_question="What kind of backend systems or services have you spent the most time working on in that role?",
                question_id="background:systems_scope",
                notes=[
                    "Keep this broad and story-oriented before drilling into technical details.",
                    f"Background readiness is {background_score:.0%}; need {background_threshold:.0%} before moving on.",
                ],
            )
        return InterviewPlan(
            stage=STAGE_TECHNICAL,
            question_kind=QUESTION_KIND_PROBE,
            objective="move into technical depth based on the candidate's recent work",
            target_question="Let's go a bit deeper. Tell me about one backend project from that role that feels most representative of your work.",
            question_id="technical_depth:representative_project",
            notes=["Transition from background into technical depth with one representative project."],
        )

    if interview_state.stage == STAGE_TECHNICAL and should_start_coding_test(config, interview_state):
        if config.interview_type == "technical":
            pass
        else:
            return InterviewPlan(
                stage=STAGE_CODING_INTRO,
                question_kind=QUESTION_KIND_CODING,
                objective="complete the voice interview segment and transition cleanly into the coding round",
                target_question=(
                    "Good, that gives me a solid picture of your experience. "
                    "Let's move into a short coding exercise next. "
                    f"In the Coding Lab, {coding_voice_summary} "
                    "Take a moment to read it, and then talk me through your approach as you work."
                ),
                question_id="coding_test",
                target_topic="coding_test",
                coding_should_start=True,
                notes=["Make the coding transition explicit and calm before the candidate starts coding."],
            )

    if interview_state.stage == STAGE_CODING_INTRO:
        return InterviewPlan(
            stage=STAGE_CODING_ACTIVE,
            question_kind=QUESTION_KIND_CODING,
            objective="let the candidate settle into the coding problem and explain next steps",
            target_question="Do you have any questions about the problem before you start, or would you like to talk through your approach first? When you are ready, click Start Coding and I will go on mute while you work. If you get stuck or need a nudge, just say so. Once you are done, click Submit and we will walk through the solution together.",
            question_id="coding_active_prompt",
            target_topic="coding_test",
            notes=["Invite the candidate to ask questions or talk through approach. Mention Start/Submit naturally."],
        )

    if interview_state.stage == STAGE_CODING_ACTIVE and not interview_state.coding_test_completed:
        return InterviewPlan(
            stage=STAGE_CODING_ACTIVE,
            question_kind=QUESTION_KIND_CODING,
            objective="continue the coding discussion; mute is controlled by file flag not by this plan",
            target_question="How are you approaching the problem so far? Feel free to think out loud.",
            question_id="coding_test_follow_up",
            target_topic="coding_test",
            notes=["Mute is file-based. This plan is only reached if mute is NOT active."],
        )

    if interview_state.stage in {STAGE_CODING_ACTIVE, STAGE_CODING_INTRO} and interview_state.coding_test_completed:
        return InterviewPlan(
            stage=STAGE_CODING_REVIEW,
            question_kind=QUESTION_KIND_FOLLOW_UP,
            objective="ask the candidate to explain their submitted code",
            target_question="I see you have submitted your answer. To start, could you please explain the code you've written?",
            question_id="coding_review",
            target_topic="coding_test",
            notes=["Ask them to explain their code first before diving into optimizations."],
        )

    if interview_state.stage == STAGE_CODING_REVIEW and not interview_state.post_coding_followup_completed:
        return InterviewPlan(
            stage=STAGE_POST_CODING,
            question_kind=QUESTION_KIND_FOLLOW_UP,
            objective="ask a logical follow-up question based on their answer, without making it overly complex",
            target_question="That makes sense. As a quick logical follow-up, how would you validate that this solution handles unexpected edge cases appropriately?",
            question_id="post_coding_followup",
            target_topic="coding_test",
            notes=["Use one light post-coding follow-up, then return to the broader interview."],
        )

    if interview_state.stage == STAGE_POST_CODING:
        return InterviewPlan(
            stage=STAGE_BEHAVIORAL,
            question_kind=QUESTION_KIND_FOLLOW_UP,
            objective="move from coding back into the broader interview",
            target_question=(
                "Good. Let's step back from the coding round for a moment. "
                "Tell me about a time you had to make a difficult technical judgment call with incomplete information."
            ),
            question_id="behavioral_follow_up",
            notes=["Return to the conversation after coding with a judgment/ownership question."],
        )

    if interview_state.stage == STAGE_TECHNICAL:
        topic, from_resume_only = _next_uncovered_topic(interview_state)
        if topic:
            return InterviewPlan(
                stage=STAGE_TECHNICAL,
                question_kind=QUESTION_KIND_PROBE,
                objective="probe role-relevant depth from the JD and resume overlap",
                target_question=topic_to_question(topic, from_resume_only=from_resume_only),
                target_topic=topic,
                question_id=f"probe:{normalize_topic_key(topic)}",
                notes=["Use the candidate's actual background and the role requirements to drive the next question."],
            )
        technical_ready, technical_score, technical_threshold = stage_is_ready_to_progress(
            config,
            interview_state,
            STAGE_TECHNICAL,
        )
        if not technical_ready:
            return InterviewPlan(
                stage=STAGE_TECHNICAL,
                question_kind=QUESTION_KIND_FOLLOW_UP,
                objective="continue technical depth until there is enough concrete evidence to move on",
                target_question=(
                    "Let's stay with one concrete backend example. "
                    "What was the system, what part did you personally own, and what was one technical decision you made there?"
                ),
                target_topic=interview_state.last_focus_area or "representative backend project",
                question_id="technical_depth:concrete_ownership_follow_up",
                notes=[
                    "Do not transition yet.",
                    "Stay in technical depth until there is enough grounded evidence from the candidate.",
                    f"Technical readiness is {technical_score:.0%}; need {technical_threshold:.0%} before moving on.",
                ],
            )
        if config.interview_type == "technical":
            return InterviewPlan(
                stage=STAGE_BEHAVIORAL,
                question_kind=QUESTION_KIND_FOLLOW_UP,
                objective="assess ownership and technical judgment",
                target_question=(
                    "That gives me a solid sense of your technical work. "
                    "Tell me about a time you had to make a difficult technical judgment call with incomplete information."
                ),
                question_id="behavioral_follow_up",
                notes=["Use a strong behavioral question before finishing the interview. Bypass coding."],
            )
        else:
            return InterviewPlan(
                stage=STAGE_CODING_INTRO,
                question_kind=QUESTION_KIND_CODING,
                objective="transition from technical depth into the coding round",
                target_question=(
                    "That gives me a solid sense of your technical work. "
                    "Let's move into a short coding exercise now. "
                    f"In the Coding Lab, {coding_voice_summary} "
                    "Take a minute to read it, and once you're ready, walk me through how you'd solve it."
                ),
                question_id="coding_test",
                target_topic="coding_test",
                coding_should_start=True,
                notes=["Move into coding after the voice technical section is complete."],
            )

    if interview_state.stage == STAGE_BEHAVIORAL and not interview_state.behavioral_question_asked:
        return InterviewPlan(
            stage=STAGE_BEHAVIORAL,
            question_kind=QUESTION_KIND_FOLLOW_UP,
            objective="assess ownership, judgment, and collaboration",
            target_question=(
                "Tell me about a time you had to make a difficult technical judgment call with incomplete information. "
                "What did you do, and what did you learn from it?"
            ),
            question_id="behavioral_follow_up",
            notes=["Use a strong behavioral/ownership question before the mandatory handover."],
        )

    behavioral_ready, behavioral_score, behavioral_threshold = stage_is_ready_to_progress(
        config,
        interview_state,
        STAGE_BEHAVIORAL,
    )

    if interview_state.stage in {STAGE_BEHAVIORAL, STAGE_POST_CODING} and pending_mandatory and (
        interview_state.stage == STAGE_POST_CODING or behavioral_ready
    ):
        return InterviewPlan(
            stage=STAGE_MANDATORY,
            question_kind=QUESTION_KIND_MANDATORY,
            objective="hand over into the mandatory question layer before closing",
            target_question=pending_mandatory,
            question_id=_question_id(pending_mandatory),
            notes=[
                "Use the mandatory layer after behavioral/coding coverage, before closing.",
                f"Behavioral readiness is {behavioral_score:.0%}; threshold is {behavioral_threshold:.0%}.",
            ],
        )

    if interview_state.stage == STAGE_MANDATORY and pending_mandatory:
        return InterviewPlan(
            stage=STAGE_MANDATORY,
            question_kind=QUESTION_KIND_MANDATORY,
            objective="continue the mandatory question layer",
            target_question=pending_mandatory,
            question_id=_question_id(pending_mandatory),
            notes=["Keep mandatory questions concise and purposeful before wrapping up."],
        )

    return InterviewPlan(
        stage=STAGE_CLOSING,
        question_kind=QUESTION_KIND_CLOSING,
        objective="close the interview with one final candidate reflection",
        target_question=(
            "Before we close, what's one technical decision or project outcome that best reflects how you work as an engineer?"
        ),
        question_id="closing:signature_example",
        should_wrap_up=True,
        notes=["The interview has covered the main areas, so move to a composed close."],
    )


def build_interview_orchestration_message(
    config,
    interview_state: InterviewState,
    transcript: str,
    plan: InterviewPlan,
) -> str:
    pending_mandatory = [
        question for question in config.mandatory_questions if question not in interview_state.mandatory_questions_asked
    ]
    next_required = pending_mandatory[0] if pending_mandatory else "none"

    if getattr(config, "interview_type", "technical") == "coding":
        guidance = [
            "Interview runtime brief:",
            f"- Stage: {interview_state.stage}.",
            f"- Candidate turns: {interview_state.candidate_turns}.",
            f"- Elapsed minutes: {interview_state.elapsed_minutes()}.",
            f"- Mandatory covered: {len(interview_state.mandatory_questions_asked)}/{len(config.mandatory_questions)}.",
            f"- Next mandatory when appropriate: {next_required}.",
            f"- Objective: {plan.objective}.",
            f"- Ask kind: {plan.question_kind}.",
            f"- Focus topic: {plan.target_topic or 'coding_test'}.",
            f"- Target ask: {plan.target_question or 'clarify or redirect only'}",
            "- This is purely a coding assessment. Do NOT ask about past experience, resume, or background.",
            "- Stay interviewer-led and focus the candidate on the code.",
            "- Keep your responses concise and natural.",
        ]

        if not plan.should_ask_question:
            guidance.append("- DO NOT ask any follow-up or probing questions yet. Listen quietly, answer any clarifying questions, and wait for them to submit.")
        if plan.should_clarify_only:
            guidance.append("- Clarify the coding problem safely without revealing the solution.")
        if interview_state.candidate_wants_to_end:
            guidance.append("- The candidate may need to end soon; wrap up professionally.")
        if plan.coding_should_start:
            guidance.append("- Introduce the coding round naturally; do not read the whole exercise aloud.")
        if plan.question_id == "opening:setup":
            guidance.append("- Include: proctoring heads-up (camera on, stay on this screen), expected duration (~30 minutes), and that this is purely a coding exercise.")
            guidance.append("- End with exactly: Any clarifying questions before we start?")
        if plan.notes:
            guidance.append(f"- Planner note: {plan.notes[0]}")
            
        return "\n".join(guidance)

    # Technical interview logic below
    _, stage_score, stage_threshold = stage_is_ready_to_progress(
        config,
        interview_state,
        interview_state.stage,
    )

    guidance = [
        "Interview runtime brief:",
        f"- Stage: {interview_state.stage}.",
        f"- Candidate turns: {interview_state.candidate_turns}.",
        f"- Elapsed minutes: {interview_state.elapsed_minutes()}.",
        f"- Stage readiness: {stage_score:.0%} (need {stage_threshold:.0%} to move on).",
        f"- Answer quality: {interview_state.answer_signal}.",
        f"- Credibility signal: {interview_state.credibility_signal}.",
        f"- Mandatory covered: {len(interview_state.mandatory_questions_asked)}/{len(config.mandatory_questions)}.",
        f"- Next mandatory when appropriate: {next_required}.",
        f"- Objective: {plan.objective}.",
        f"- Ask kind: {plan.question_kind}.",
        f"- Focus topic: {plan.target_topic or interview_state.last_focus_area or 'current thread'}.",
        f"- Target ask: {plan.target_question or 'clarify or redirect only'}",
        "- Stay interviewer-led and do not let the candidate redirect the interview.",
        "- Ask one clear question at a time in a calm, human way.",
        "- Briefly acknowledge useful context, then move to the next purposeful question.",
        "- Test credibility through specifics, ownership, trade-offs, chronology, and outcomes.",
        "- Do not handle unrelated requests, hiring decisions, logistics, or company FAQs in-session.",
        "- If the candidate is vague, narrow to one concrete example instead of changing topics.",
    ]

    if not plan.should_ask_question:
        guidance.append("- DO NOT ask any follow-up or probing questions yet. Listen quietly, answer any clarifying questions the candidate asks, and wait for them to submit their code.")

    if plan.should_clarify_only:
        guidance.append("- Reframe the last question clearly without giving away the answer.")
    if interview_state.candidate_wants_to_end:
        guidance.append("- The candidate may need to end soon; wrap up professionally.")
    if plan.coding_should_start:
        guidance.append("- Introduce the coding round naturally; do not read the whole exercise aloud.")
    if plan.question_id == "opening:setup":
        guidance.append("- Include: proctoring heads-up (camera on, avoid switching apps), expected duration (~30 minutes), structure (technical discussion then coding).")
        guidance.append("- End with exactly: Do you have any questions for me?")
    if plan.notes:
        guidance.append(f"- Planner note: {plan.notes[0]}")

    return "\n".join(guidance)
