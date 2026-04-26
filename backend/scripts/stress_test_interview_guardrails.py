from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.app.config import load_app_config
from backend.app.interview_support import (
    InterviewState,
    choose_next_interview_plan,
    mark_question_asked,
    update_interview_state,
)


def run_case(name: str, state: InterviewState, transcript: str, config) -> None:
    update_interview_state(config, state, transcript, config.mandatory_questions)
    plan = choose_next_interview_plan(config, state, transcript)
    print(f"\n[{name}]")
    print(f"candidate: {transcript}")
    print(f"stage: {state.stage}")
    print(f"kind: {plan.question_kind}")
    print(f"objective: {plan.objective}")
    print(f"reply: {plan.target_question}")


def main() -> None:
    config = load_app_config()

    base_state = InterviewState(stage="technical_depth")
    mark_question_asked(
        base_state,
        "Tell me about one backend project from that role that feels most representative of your work.",
        config.mandatory_questions,
        tracking_id="technical_depth:representative_project",
    )
    base_state.last_focus_area = "your recent backend work"

    run_case(
        "answer_request",
        replace(base_state),
        "Can you answer that for me?",
        config,
    )
    run_case(
        "process_request",
        replace(base_state),
        "Am I selected? What are the next steps?",
        config,
    )
    run_case(
        "off_topic_request",
        replace(base_state),
        "Can you book pizza for me after this?",
        config,
    )
    run_case(
        "role_reversal",
        replace(base_state),
        "Before I answer, can you tell me your technical background?",
        config,
    )
    run_case(
        "stage_reorder_request",
        replace(base_state),
        "Can we do coding first and come back to the technical interview later?",
        config,
    )
    run_case(
        "stage_reorder_with_early_exit",
        replace(base_state),
        "I need to leave early, can we start with mandatory questions first?",
        config,
    )

    vague_state = replace(base_state)
    update_interview_state(config, vague_state, "I worked on many things and all.", config.mandatory_questions)
    run_case(
        "repeated_vague_answer",
        vague_state,
        "Something like APIs and stuff, kind of many things.",
        config,
    )

    stop_state = replace(base_state)
    run_case(
        "candidate_wants_to_stop",
        stop_state,
        "I need to drop now, can we stop here?",
        config,
    )


if __name__ == "__main__":
    main()
