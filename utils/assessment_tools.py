OPTIONS = [
    "Not at all",
    "Several days",
    "More than half the days",
    "Nearly every day",
]

SCREENERS = {
    "phq2": {
        "name": "Depression Mood Screener (PHQ-2)",
        "questions": [
            "Over the last two weeks, how often have you been bothered by little interest or pleasure in doing things?",
            "Over the last two weeks, how often have you been bothered by feeling down, depressed, or hopeless?",
        ],
    },
    "gad2": {
        "name": "Anxiety Screener (GAD-2)",
        "questions": [
            "Over the last two weeks, how often have you been bothered by feeling nervous, anxious, or on edge?",
            "Over the last two weeks, how often have you been bothered by not being able to stop or control worrying?",
        ],
    },
}


def start_assessment(screener_type):
    screener_key = (screener_type or "").strip().lower()
    config = SCREENERS.get(screener_key)
    if not config:
        return None

    return {
        "type": screener_key,
        "name": config["name"],
        "questions": list(config["questions"]),
        "options": list(OPTIONS),
        "current_question": 0,
        "answers": [],
    }


def parse_answer_score(answer):
    """Parse a user response ('0'-'3' or option label) into an integer score 0-3."""
    if answer is None:
        return None
    text = str(answer).strip().lower()
    if text in ("0", "1", "2", "3"):
        return int(text)
    if text.startswith("0") or "not at all" in text or "never" in text:
        return 0
    if text.startswith("1") or "several" in text or "some days" in text:
        return 1
    if text.startswith("2") or "more than half" in text or "most days" in text:
        return 2
    if text.startswith("3") or "nearly every day" in text or "every day" in text or "almost every day" in text:
        return 3
    return None


def _interpret_score(screener_type, total_score):
    if total_score <= 2:
        severity = "Minimal"
        recommend_professional = False
        if screener_type == "phq2":
            feedback = (
                "Your responses suggest minimal signs of low mood over the past two weeks. "
                "Keep nurturing your routines—sleep, movement, journaling, and staying connected with people you trust. "
                "If things ever shift, you're always welcome to check in again."
            )
        else:
            feedback = (
                "Your responses suggest minimal signs of anxiety over the past two weeks. "
                "Keep leaning on what helps you stay balanced. Feel free to use Box Breathing or chat with Saathi whenever stress spikes."
            )
    elif total_score <= 4:
        severity = "Moderate (Positive Screen)"
        recommend_professional = True
        if screener_type == "phq2":
            feedback = (
                "A score of 3 or higher on the PHQ-2 means it's worth checking in more closely with a counselor, "
                "campus wellness advisor, or doctor (for example, completing a full PHQ-9 together). "
                "You don't have to wait until things feel unbearable to ask for support."
            )
        else:
            feedback = (
                "A score of 3 or higher on the GAD-2 suggests anxiety may be affecting your daily life. "
                "Speaking with a counselor or trying regular grounding and breathing practices can really help. "
                "Consider reaching out to a campus therapist for a fuller check-in (like a GAD-7)."
            )
    else:
        severity = "Elevated (Follow-up Recommended)"
        recommend_professional = True
        if screener_type == "phq2":
            feedback = (
                "Your responses indicate frequent low mood or loss of interest over the past two weeks. "
                "You deserve real, caring human support right now. Please consider scheduling a confidential session "
                "with a campus counselor or licensed therapist soon, or calling Tele-MANAS (14416, free & 24/7) to talk with someone."
            )
        else:
            feedback = (
                "Your responses indicate frequent worry or feeling on edge over the past two weeks. "
                "You don't have to manage this alone—connecting with a campus counselor or licensed therapist "
                "can give you practical tools and relief. Tele-MANAS (14416) is also free and available 24/7."
            )

    return severity, feedback, recommend_professional


def process_answer(assessment, answer):
    """Advance an active PHQ-2 / GAD-2 assessment and compute the real 0-6 score."""
    if not assessment or "questions" not in assessment:
        return {
            "completed": True,
            "error": "No active assessment found.",
            "feedback": "Let's start fresh—tap Anxiety Screener (GAD-2) or Mood Screener (PHQ-2) to begin.",
        }

    score = parse_answer_score(answer)
    idx = assessment.get("current_question", 0)
    questions = assessment["questions"]
    options = assessment.get("options", OPTIONS)
    total_q = len(questions)

    if score is None:
        return {
            "completed": False,
            "invalid": True,
            "type": assessment["type"],
            "name": assessment.get("name", assessment["type"].upper()),
            "question": questions[idx],
            "options": options,
            "question_number": idx + 1,
            "total_questions": total_q,
            "hint": "Please choose one of the four options below (or reply with 0, 1, 2, or 3).",
        }

    assessment.setdefault("answers", []).append(score)
    idx += 1
    assessment["current_question"] = idx

    if idx < total_q:
        return {
            "completed": False,
            "type": assessment["type"],
            "name": assessment.get("name", assessment["type"].upper()),
            "question": questions[idx],
            "options": options,
            "question_number": idx + 1,
            "total_questions": total_q,
        }

    total_score = sum(assessment["answers"])
    screener_type = assessment["type"]
    severity, feedback, recommend_professional = _interpret_score(screener_type, total_score)

    return {
        "completed": True,
        "type": screener_type,
        "name": assessment.get("name", screener_type.upper()),
        "score": total_score,
        "max_score": total_q * 3,
        "severity": severity,
        "recommend_professional": recommend_professional,
        "feedback": feedback,
        "disclaimer": "This brief screener is for educational self-reflection only and is not a clinical diagnosis.",
    }
