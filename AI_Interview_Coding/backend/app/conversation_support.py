from __future__ import annotations

import re
from dataclasses import dataclass


LAUGHTER_MARKERS = ("haha", "hehe", "lol", "lmao")
STATE_FILLERS = {
    "playful": "Ha,",
    "sad": "Mm,",
    "anxious": "Mm,",
    "frustrated": "Right,",
    "confused": "Hmm,",
    "happy": "Aw,",
    "neutral": "Hmm,",
}


@dataclass
class ConversationStyle:
    user_state: str
    tone: str
    empathy_level: str
    humor_allowed: bool
    response_goal: str
    acknowledgement_style: str
    tts_emotion: str
    tts_speed: float


def infer_conversation_style(transcript: str, last_user_state: str) -> ConversationStyle:
    normalized = transcript.strip().lower()

    if any(marker in normalized for marker in LAUGHTER_MARKERS):
        return ConversationStyle(
            user_state="playful",
            tone="light, relaxed, and friendly",
            empathy_level="light",
            humor_allowed=True,
            response_goal="join the playful energy briefly and keep the conversation flowing",
            acknowledgement_style="warm and lightly amused",
            tts_emotion="joking/comedic",
            tts_speed=1.03,
        )

    if any(
        phrase in normalized
        for phrase in ("i am sad", "i feel sad", "i'm sad", "depressed", "lonely", "heartbroken")
    ):
        return ConversationStyle(
            user_state="sad",
            tone="gentle, calm, and supportive",
            empathy_level="high",
            humor_allowed=False,
            response_goal="offer emotional support and reduce pressure",
            acknowledgement_style="soft and caring",
            tts_emotion="sympathetic",
            tts_speed=0.94,
        )

    if any(
        phrase in normalized
        for phrase in ("i am anxious", "i'm anxious", "nervous", "worried", "overwhelmed", "stressed")
    ):
        return ConversationStyle(
            user_state="anxious",
            tone="steady, reassuring, and grounding",
            empathy_level="high",
            humor_allowed=False,
            response_goal="create calm and help the user feel safe",
            acknowledgement_style="reassuring and composed",
            tts_emotion="calm",
            tts_speed=0.95,
        )

    if any(
        phrase in normalized
        for phrase in ("frustrated", "annoyed", "angry", "this is bad", "this sucks", "upset")
    ):
        return ConversationStyle(
            user_state="frustrated",
            tone="patient, respectful, and stabilizing",
            empathy_level="high",
            humor_allowed=False,
            response_goal="acknowledge frustration and help without sounding defensive",
            acknowledgement_style="validating and practical",
            tts_emotion="frustrated",
            tts_speed=0.98,
        )

    if any(
        phrase in normalized
        for phrase in ("i don't understand", "confused", "not sure", "can you explain", "what do you mean")
    ):
        return ConversationStyle(
            user_state="confused",
            tone="clear, warm, and encouraging",
            empathy_level="medium",
            humor_allowed=False,
            response_goal="explain simply and reduce confusion",
            acknowledgement_style="gentle and clarifying",
            tts_emotion="curious",
            tts_speed=0.97,
        )

    if any(
        phrase in normalized
        for phrase in ("that's great", "awesome", "amazing", "excited", "happy", "good news")
    ):
        return ConversationStyle(
            user_state="happy",
            tone="warm, upbeat, and composed",
            empathy_level="medium",
            humor_allowed=True,
            response_goal="match the positive energy without overdoing it",
            acknowledgement_style="warm and encouraging",
            tts_emotion="content",
            tts_speed=1.02,
        )

    if last_user_state in {"sad", "anxious", "frustrated"}:
        return ConversationStyle(
            user_state=last_user_state,
            tone="calm, warm, and supportive",
            empathy_level="medium",
            humor_allowed=False,
            response_goal="stay supportive and keep the conversation steady",
            acknowledgement_style="gentle and grounded",
            tts_emotion="calm",
            tts_speed=0.96,
        )

    return ConversationStyle(
        user_state="neutral",
        tone="natural, warm, and human",
        empathy_level="light",
        humor_allowed=False,
        response_goal="keep the conversation smooth and attentive",
        acknowledgement_style="brief and natural",
        tts_emotion="neutral",
        tts_speed=1.0,
    )


def infer_interview_conversation_style(transcript: str, last_user_state: str) -> ConversationStyle:
    """
    Interview mode: keep Alex calm, mature, and interviewer-led.

    This intentionally avoids playful/chitchat styles that can make the interviewer feel like a chatbot.
    """
    normalized = transcript.strip().lower()
    confused = any(
        phrase in normalized
        for phrase in ("i don't understand", "confused", "not sure", "can you explain", "what do you mean")
    )
    anxious = any(phrase in normalized for phrase in ("nervous", "worried", "overwhelmed", "stressed"))
    sad = any(phrase in normalized for phrase in ("i am sad", "i feel sad", "i'm sad", "depressed", "lonely"))
    frustrated = any(phrase in normalized for phrase in ("frustrated", "annoyed", "angry", "upset"))

    if confused:
        return ConversationStyle(
            user_state="confused",
            tone="calm, clear, and warm",
            empathy_level="medium",
            humor_allowed=False,
            response_goal="clarify briefly, then return to a single interviewer-led question",
            acknowledgement_style="brief, specific, and supportive",
            tts_emotion="calm",
            tts_speed=0.98,
        )

    if anxious or last_user_state in {"anxious", "confused"}:
        return ConversationStyle(
            user_state="anxious",
            tone="steady, calm, and reassuring",
            empathy_level="medium",
            humor_allowed=False,
            response_goal="reduce pressure briefly, then continue the interview thread",
            acknowledgement_style="grounded and understated",
            tts_emotion="calm",
            tts_speed=0.98,
        )

    if sad:
        return ConversationStyle(
            user_state="sad",
            tone="gentle, calm, and respectful",
            empathy_level="medium",
            humor_allowed=False,
            response_goal="acknowledge briefly and lower pressure, then continue the interview",
            acknowledgement_style="soft and understated",
            tts_emotion="calm",
            tts_speed=0.97,
        )

    if frustrated:
        return ConversationStyle(
            user_state="frustrated",
            tone="patient, calm, and composed",
            empathy_level="medium",
            humor_allowed=False,
            response_goal="stabilize the moment and continue the interview thread",
            acknowledgement_style="validating but brief",
            tts_emotion="calm",
            tts_speed=0.99,
        )

    return ConversationStyle(
        user_state="neutral",
        tone="calm, warm, and mature",
        empathy_level="light",
        humor_allowed=False,
        response_goal="run a structured interviewer-led screening conversation that feels human and trustworthy",
        acknowledgement_style="brief, specific, and human",
        tts_emotion="neutral",
        tts_speed=0.99,
    )


def build_reply_messages(
    history: list[dict],
    transcript: str,
    style: ConversationStyle,
    speaker_name: str = "Candidate",
    speaker_role: str = "interviewee",
    panel_info: str = "",
) -> list[dict]:
    style_message = {
        "role": "system",
        "content": (
            "Conversation guidance for this turn:\n"
            f"- The user's current state is {style.user_state}.\n"
            f"- Use a {style.tone} tone.\n"
            f"- Empathy level should be {style.empathy_level}.\n"
            f"- Humor allowed: {'yes' if style.humor_allowed else 'no'}.\n"
            f"- Main response goal: {style.response_goal}.\n"
            f"- Acknowledgement style: {style.acknowledgement_style}.\n"
            f"- TTS emotion target: {style.tts_emotion}.\n"
            f"- TTS speed target: {style.tts_speed}.\n"
            "- Sound human and natural.\n"
            "- Any acknowledgement should come from the actual context of what the user said.\n"
            "- Do not rely on stock openers like 'I see' or 'Got it' on every turn.\n"
            "- If an acknowledgement is not needed, skip it.\n"
            "- You may warmly acknowledge, empathize, or lightly laugh only when it genuinely fits.\n"
            "- Do not be theatrical, overly emotional, or repetitive.\n"
            "- If the user sounds vulnerable, prioritize empathy over solutions.\n"
            "- Keep replies short and conversational.\n"
            f"{panel_info}"
        ),
    }
    user_message = {
        "role": "user",
        "content": f"[{speaker_name} ({speaker_role})]: {transcript}",
    }
    return [*history, style_message, user_message]


def normalize_spoken_reply(text: str) -> str:
    cleaned = " ".join(text.split())
    cleaned = re.sub(r"(?:^|\s)[-*\u2022]\s+", " ", cleaned)
    cleaned = re.sub(r"(?:^|\s)\d+\.\s+", " ", cleaned)
    cleaned = re.sub(r":\s*\d+\.?$", ".", cleaned)
    cleaned = re.sub(r"\s+\d+\.$", ".", cleaned)
    cleaned = re.sub(r"\s+([,.;!?])", r"\1", cleaned)
    cleaned = cleaned.replace("—", ", ")
    cleaned = re.sub(r"\.,", ".", cleaned)
    cleaned = re.sub(r"\.{3,}", ".", cleaned)
    cleaned = re.sub(r"!{2,}", "!", cleaned)
    cleaned = re.sub(r"\?{2,}", "?", cleaned)
    cleaned = re.sub(r":\s*$", ".", cleaned)
    return cleaned.strip()


def limit_spoken_sentences(text: str, max_sentences: int = 2) -> str:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    filtered_parts = [part.strip() for part in parts if part.strip()]
    if len(filtered_parts) <= max_sentences:
        return " ".join(filtered_parts).strip()

    selected = filtered_parts[:max_sentences]
    if any(part.endswith("?") for part in selected):
        return " ".join(selected).strip()

    first_question = next((part for part in filtered_parts if part.endswith("?")), "")
    if first_question and selected:
        selected = [selected[0], first_question]
    return " ".join(selected[:max_sentences]).strip()


def soften_for_speech(text: str) -> str:
    softened = text
    replacements = {
        "I am": "I'm",
        "do not": "don't",
        "does not": "doesn't",
        "did not": "didn't",
        "cannot": "can't",
        "I will": "I'll",
        "we will": "we'll",
        "it is": "it's",
        "that is": "that's",
        "there is": "there's",
        "you are": "you're",
        "I would": "I'd",
        "I have": "I've",
    }
    for source, target in replacements.items():
        softened = re.sub(rf"\b{re.escape(source)}\b", target, softened)
    softened = re.sub(r"\bmaybe perhaps\b", "maybe", softened, flags=re.IGNORECASE)
    softened = re.sub(r"\bjust simply\b", "just", softened, flags=re.IGNORECASE)
    return softened


def add_spoken_pauses(text: str) -> str:
    paced = text
    paced = re.sub(r"\s*;\s*", ". ", paced)
    paced = re.sub(r"\b(though|actually|honestly|still|so)\b", r", \1", paced, flags=re.IGNORECASE)
    paced = re.sub(r"\bmaybe\b", ", maybe", paced, flags=re.IGNORECASE)
    paced = re.sub(r"\bfor example\b", ", for example,", paced, flags=re.IGNORECASE)
    paced = re.sub(r",\s*,", ", ", paced)
    paced = re.sub(r"^,\s*", "", paced)
    return paced


def complete_truncated_prompt(text: str) -> str:
    completed = text.strip()
    replacements = (
        (r"\bCould you describe\.", "What part of that project did you personally own?"),
        (r"\bCan you describe\.", "What part of that project did you personally own?"),
        (r"\bCould you explain\.", "What problem was that system solving?"),
        (r"\bCan you explain\.", "What problem was that system solving?"),
        (r"\bCould you walk me through\.", "How did you know the solution was working?"),
        (r"\bCan you walk me through\.", "How did you know the solution was working?"),
    )
    for pattern, replacement in replacements:
        completed = re.sub(pattern, replacement, completed)
    replacements_if_exact = {
        "Got it. Let's focus on a specific challenge.": "Got it. What's one specific technical challenge you faced on that project?",
        "Let's focus on a specific challenge.": "What's one specific technical challenge you faced on that project?",
        "Let's stay with that battery-life prediction work. Take a moment if you need it.": "Let's stay with that battery-life prediction work. What part of it did you personally own?",
        "Let's stay with that work. Take a moment if you need it.": "Let's stay with that work. What part of it did you personally own?",
    }
    completed = replacements_if_exact.get(completed, completed)
    return completed


def ensure_complete_interviewer_question(text: str) -> str:
    completed = text.strip()
    if "?" in completed:
        return completed
    if completed.startswith("Let's stay with ") and completed.endswith("."):
        return f"{completed[:-1]}. What part of it did you personally own?"
    if completed.startswith("Got it. Let's focus on ") and completed.endswith("."):
        return f"{completed[:-1]}. What's one concrete example you can walk me through?"
    return completed


def simplify_overloaded_interviewer_question(text: str) -> str:
    simplified = text.strip()
    if (
        "specifically around" in simplified.lower()
        and any(token in simplified.lower() for token in ("designing apis", "handling data models", "ensuring reliability"))
    ):
        return (
            "Thanks for that. "
            "Tell me about one backend project from that role that feels closest to this role."
        )
    return simplified


def maybe_add_subtle_filler(reply: str, style: ConversationStyle) -> str:
    reply_lower = reply.strip().lower()
    if not reply_lower:
        return reply
    if any(
        reply_lower.startswith(prefix)
        for prefix in ("hmm,", "mm,", "right,", "ha,", "aw,", "well,")
    ):
        return reply
    if style.user_state not in {"confused", "anxious", "playful"}:
        return reply
    filler = STATE_FILLERS.get(style.user_state)
    return f"{filler} {reply}" if filler else reply


def shape_reply_for_speech(reply: str, style: ConversationStyle) -> str:
    spoken = normalize_spoken_reply(reply)
    spoken = limit_spoken_sentences(spoken, max_sentences=3)
    spoken = soften_for_speech(spoken)
    spoken = add_spoken_pauses(spoken)
    spoken = maybe_add_subtle_filler(spoken, style)
    spoken = normalize_spoken_reply(spoken)
    spoken = complete_truncated_prompt(spoken)
    spoken = ensure_complete_interviewer_question(spoken)
    spoken = simplify_overloaded_interviewer_question(spoken)
    spoken = re.sub(r"\.\.+", ".", spoken)
    if spoken.endswith(":"):
        spoken = spoken[:-1].rstrip() + "."
    return spoken


def enforce_interviewer_question_quality(reply: str, target_question: str) -> str:
    cleaned_reply = normalize_spoken_reply(reply)
    cleaned_target = normalize_spoken_reply(target_question)

    if not cleaned_target:
        return cleaned_reply

    question_fragments = re.findall(r"[^.?!]*\?", cleaned_reply)
    short_or_broken_question = any(
        len(re.findall(r"\b[\w+#.-]+\b", fragment)) <= 3 for fragment in question_fragments
    )
    acknowledgement_only = bool(
        re.fullmatch(
            r"(great|okay|understood|got it|thanks|thanks for sharing|thanks for the overview|that'?s helpful|i understand)[.?!]?",
            cleaned_reply.strip(),
            re.IGNORECASE,
        )
    )
    dangling_reply = bool(
        re.search(
            r"(?:^|[.?!]\s*)(great|okay|understood|got it|thanks for the overview|that'?s helpful)\?$",
            cleaned_reply,
            re.IGNORECASE,
        )
    )

    if len(cleaned_reply) < 15 and "?" in cleaned_reply:
         return f"{cleaned_reply.replace('?', '.')} {cleaned_target}".strip()

    if short_or_broken_question or dangling_reply or acknowledgement_only:
        prefix_match = re.match(r"^(.+?[.?!])\s+[^.?!]*\?$", cleaned_reply)
        if prefix_match:
            prefix = prefix_match.group(1).strip()
            if cleaned_target.lower() not in prefix.lower():
                return f"{prefix} {cleaned_target}".strip()
        return cleaned_target

    if "?" not in cleaned_reply:
        if cleaned_reply and not cleaned_reply.endswith((".", "!", "?")):
            cleaned_reply += "."
        return f"{cleaned_reply} {cleaned_target}".strip()

    if len(cleaned_reply) < max(24, len(cleaned_target) * 0.45):
        return cleaned_target

    return cleaned_reply
