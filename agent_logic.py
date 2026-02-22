from __future__ import annotations

import os
from dataclasses import asdict
from datetime import date
from typing import Iterable, List, Optional

from google import genai

from main import GameSummary, get_yesterdays_games


GEMINI_MODEL = "gemini-3.0-flash"  # fast, narrative-friendly default


def _get_gemini_client() -> "genai.Client":
    """
    Create a Gemini client, using the GEMINI_API_KEY environment variable if set.
    """
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY environment variable is not set. "
            "Export your Gemini API key to let The Ticket write narratives."
        )
    return genai.Client(api_key=api_key)


def _games_to_structured_text(games: Iterable[GameSummary]) -> str:
    """
    Turn raw GameSummary objects into a compact, LLM-friendly description.
    """
    lines: List[str] = []
    for g in games:
        must = " (MUST-WATCH)" if g.must_watch else ""
        if g.home_score is not None and g.away_score is not None:
            score = f"{g.home_team} {g.home_score} – {g.away_team} {g.away_score}"
        else:
            score = f"{g.home_team} vs {g.away_team}"
        status = f" [{g.status}]" if g.status else ""
        lines.append(
            f"[{g.competition}] {score}{status}{must}"
        )
    return "\n".join(lines) if lines else "No games."


def llm_narrative_from_games(
    games: Iterable[GameSummary],
    model: str = GEMINI_MODEL,
) -> str:
    """
    Use Gemini to write a tight, 3-sentence narrative summary of the slate.

    The prompt is grounded only in the provided GameSummary objects and does
    not ask the model to invent scores.
    """
    games_list = list(games)
    if not games_list:
        return "There were no games on the slate yesterday, so there isn't much of a story to tell."

    client = _get_gemini_client()

    structured = _games_to_structured_text(games_list)

    system_prompt = (
        "You are a sports highlight storyteller called 'The Ticket'. "
        "You are given a list of games with basic box-score style info. "
        "Write exactly THREE sentences that capture the overall narrative of the day: "
        "who barely scraped by, which teams dominated, and which matchups felt like the real story. "
        "Lean into drama and energy, but do not fabricate scores or teams that are not in the input. "
        "If a game is marked (MUST-WATCH), feel free to emphasize it in the story. "
        "Do not use bullet points. Do not preface with meta text; just output the three sentences."
    )

    contents = [
        {
            "role": "user",
            "parts": [
                {
                    "text": system_prompt
                    + "\n\nHere are the games as raw data:\n"
                    + structured
                }
            ],
        }
    ]

    response = client.models.generate_content(
        model=model,
        contents=contents,
    )

    # google-genai responses expose `.text` for the concatenated content
    text = getattr(response, "text", None)
    return text.strip() if isinstance(text, str) and text.strip() else "No narrative generated."


def llm_narrative_for_yesterday(today: Optional[date] = None) -> str:
    """
    Convenience helper: fetch yesterday's games using The Ticket, then have Gemini
    write a 3-sentence narrative.
    """
    # Reuse existing logic from main.get_yesterdays_games
    games, errors = get_yesterdays_games(today=today)

    base_story = ""
    if errors:
        # Mention high-level errors before the LLM story
        error_bits = ", ".join(f"{comp}: {msg}" for comp, msg in errors.items())
        base_story = f"(Note: Some leagues failed to load: {error_bits}.) "

    narrative = llm_narrative_from_games(games)
    return base_story + narrative


