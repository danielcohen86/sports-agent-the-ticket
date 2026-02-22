from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple

import requests
from balldontlie import BalldontlieAPI
from balldontlie.exceptions import BallDontLieException


"""The Ticket

A little vibes-only scoreboard agent that pulls yesterday's results from
the BALLDONTLIE API (via the official `balldontlie` Python client where
possible) for:

- NBA
- NHL
- MLB
- EPL
- UEFA Champions League

It then flags close games as "Must-Watch Highlights":
- NBA: point-difference <= 5
- NHL / Soccer (EPL & UCL): goal-difference <= 1
- MLB: run-difference <= 1  (treated like goals for our purposes)

Authentication
--------------
Export your BALLDONTLIE API key before running:

    export BALLDONTLIE_API_KEY="your-key-here"

Then:

    python main.py
"""


NBA_CLOSE_THRESHOLD = 5
GOAL_SPORT_CLOSE_THRESHOLD = 1  # NHL & all soccer
MLB_CLOSE_THRESHOLD = 1


@dataclass
class GameSummary:
    sport: str          # e.g. "Basketball", "Hockey"
    competition: str    # e.g. "NBA", "NHL", "EPL", "UCL", "MLB"
    home_team: str
    away_team: str
    home_score: Optional[int]
    away_score: Optional[int]
    status: Optional[str]
    must_watch: bool


def _get_client() -> BalldontlieAPI:
    api_key = os.getenv("BALLDONTLIE_API_KEY")
    if not api_key:
        raise RuntimeError(
            "BALLDONTLIE_API_KEY environment variable is not set. "
            "Sign up at https://balldontlie.io/, grab an API key, "
            "and export it before running The Ticket."
        )
    return BalldontlieAPI(api_key=api_key)


def _yesterday(target_today: Optional[date] = None) -> date:
    today = target_today or date.today()
    return today - timedelta(days=1)


def _is_close_game(
    home_score: Optional[int], away_score: Optional[int], threshold: int
) -> bool:
    if home_score is None or away_score is None:
        return False
    return abs(home_score - away_score) <= threshold


def _safe_int(value: Optional[float]) -> Optional[int]:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _fetch_nba_games(client: BalldontlieAPI, date_str: str) -> List[GameSummary]:
    games = client.nba.games.list(dates=[date_str], per_page=100)
    summaries: List[GameSummary] = []

    for g in games.data:
        home_team = g.home_team.abbreviation if g.home_team else "HOME"
        away_team = g.visitor_team.abbreviation if g.visitor_team else "AWAY"
        home_score = _safe_int(g.home_team_score)
        away_score = _safe_int(g.visitor_team_score)

        must_watch = _is_close_game(home_score, away_score, NBA_CLOSE_THRESHOLD)

        summaries.append(
            GameSummary(
                sport="Basketball",
                competition="NBA",
                home_team=home_team,
                away_team=away_team,
                home_score=home_score,
                away_score=away_score,
                status=g.status,
                must_watch=must_watch,
            )
        )

    return summaries


def _fetch_mlb_games(client: BalldontlieAPI, date_str: str) -> List[GameSummary]:
    games = client.mlb.games.list(dates=[date_str], per_page=100)
    summaries: List[GameSummary] = []

    for g in games.data:
        home_score = _safe_int(g.home_team_data.runs if g.home_team_data else None)
        away_score = _safe_int(g.away_team_data.runs if g.away_team_data else None)

        must_watch = _is_close_game(home_score, away_score, MLB_CLOSE_THRESHOLD)

        summaries.append(
            GameSummary(
                sport="Baseball",
                competition="MLB",
                home_team=g.home_team_name,
                away_team=g.away_team_name,
                home_score=home_score,
                away_score=away_score,
                status=g.status,
                must_watch=must_watch,
            )
        )

    return summaries


def _raw_get_paginated(
    client: BalldontlieAPI, path: str, params: Dict[str, object]
) -> List[Dict[str, object]]:
    """Lightweight helper for endpoints not yet wrapped by the Python SDK."""
    url = client._build_url(path)  # type: ignore[attr-defined]
    headers = client._get_headers()  # type: ignore[attr-defined]

    all_items: List[Dict[str, object]] = []
    cursor: Optional[int] = None

    while True:
        query: Dict[str, object] = dict(params)
        if cursor is not None:
            query["cursor"] = cursor

        # requests supports list values directly (becomes repeated params)
        resp = requests.get(url, headers=headers, params=query, timeout=10)
        resp.raise_for_status()
        payload = resp.json()

        data = payload.get("data") or []
        all_items.extend(data)

        meta = payload.get("meta") or {}
        cursor = meta.get("next_cursor")
        if not cursor:
            break

    return all_items


def _fetch_nhl_games(client: BalldontlieAPI, date_str: str) -> List[GameSummary]:
    items = _raw_get_paginated(
        client,
        "nhl/v1/games",
        {
            "dates[]": [date_str],
            "per_page": 100,
        },
    )

    summaries: List[GameSummary] = []
    for game in items:
        home_team = (
            (game.get("home_team") or {}).get("tricode")
            or (game.get("home_team") or {}).get("full_name")
            or "HOME"
        )
        away_team = (
            (game.get("away_team") or {}).get("tricode")
            or (game.get("away_team") or {}).get("full_name")
            or "AWAY"
        )
        home_score = _safe_int(game.get("home_score"))
        away_score = _safe_int(game.get("away_score"))

        must_watch = _is_close_game(
            home_score, away_score, GOAL_SPORT_CLOSE_THRESHOLD
        )

        summaries.append(
            GameSummary(
                sport="Hockey",
                competition="NHL",
                home_team=str(home_team),
                away_team=str(away_team),
                home_score=home_score,
                away_score=away_score,
                status=str(game.get("status") or ""),
                must_watch=must_watch,
            )
        )

    return summaries


def _build_soccer_team_lookup(
    client: BalldontlieAPI, path: str, season: Optional[int] = None
) -> Dict[int, str]:
    params: Dict[str, object] = {}
    if season is not None:
        params["season"] = season

    items = _raw_get_paginated(client, path, params)
    lookup: Dict[int, str] = {}
    for team in items:
        team_id = team.get("id")
        if isinstance(team_id, int):
            # Prefer short_name / abbreviation if present, fall back to full name
            name = (
                team.get("short_name")
                or team.get("abbreviation")
                or team.get("name")
                or f"Team {team_id}"
            )
            lookup[team_id] = str(name)
    return lookup


def _fetch_epl_matches(client: BalldontlieAPI, date_str: str) -> List[GameSummary]:
    # We could try to pin a specific season, but for "yesterday" the default
    # current-season behavior is typically fine.
    team_lookup = _build_soccer_team_lookup(client, "epl/v2/teams")

    matches = _raw_get_paginated(
        client,
        "epl/v2/matches",
        {
            "dates[]": [date_str],
            "per_page": 100,
        },
    )

    summaries: List[GameSummary] = []
    for match in matches:
        home_id = match.get("home_team_id")
        away_id = match.get("away_team_id")

        home_team = team_lookup.get(home_id) if isinstance(home_id, int) else None
        away_team = team_lookup.get(away_id) if isinstance(away_id, int) else None

        home_team_str = home_team or f"Home {home_id}"
        away_team_str = away_team or f"Away {away_id}"

        home_score = _safe_int(match.get("home_score"))
        away_score = _safe_int(match.get("away_score"))

        must_watch = _is_close_game(
            home_score, away_score, GOAL_SPORT_CLOSE_THRESHOLD
        )

        summaries.append(
            GameSummary(
                sport="Soccer",
                competition="EPL",
                home_team=home_team_str,
                away_team=away_team_str,
                home_score=home_score,
                away_score=away_score,
                status=str(match.get("status") or ""),
                must_watch=must_watch,
            )
        )

    return summaries


def _fetch_ucl_matches(client: BalldontlieAPI, date_str: str) -> List[GameSummary]:
    team_lookup = _build_soccer_team_lookup(client, "ucl/v1/teams")

    matches = _raw_get_paginated(
        client,
        "ucl/v1/matches",
        {
            "dates[]": [date_str],
            "per_page": 100,
        },
    )

    summaries: List[GameSummary] = []
    for match in matches:
        home_id = match.get("home_team_id")
        away_id = match.get("away_team_id")

        home_team = team_lookup.get(home_id) if isinstance(home_id, int) else None
        away_team = team_lookup.get(away_id) if isinstance(away_id, int) else None

        home_team_str = home_team or f"Home {home_id}"
        away_team_str = away_team or f"Away {away_id}"

        home_score = _safe_int(match.get("home_score"))
        away_score = _safe_int(match.get("away_score"))

        must_watch = _is_close_game(
            home_score, away_score, GOAL_SPORT_CLOSE_THRESHOLD
        )

        summaries.append(
            GameSummary(
                sport="Soccer",
                competition="UCL",
                home_team=home_team_str,
                away_team=away_team_str,
                home_score=home_score,
                away_score=away_score,
                status=str(match.get("status") or ""),
                must_watch=must_watch,
            )
        )

    return summaries


def get_yesterdays_games(
    today: Optional[date] = None,
) -> Tuple[List[GameSummary], Dict[str, str]]:
    """Fetch yesterday's games across all requested competitions.

    Returns:
        (games, errors_by_competition)
    """
    client = _get_client()
    target_date = _yesterday(today)
    date_str = target_date.isoformat()

    all_games: List[GameSummary] = []
    errors: Dict[str, str] = {}

    fetchers = {
        "NBA": _fetch_nba_games,
        "NHL": _fetch_nhl_games,
        "MLB": _fetch_mlb_games,
        "EPL": _fetch_epl_matches,
        "UCL": _fetch_ucl_matches,
    }

    for label, fn in fetchers.items():
        try:
            games = fn(client, date_str)
            all_games.extend(games)
        except (BallDontLieException, requests.HTTPError, requests.RequestException) as exc:
            errors[label] = f"{type(exc).__name__}: {exc}"

    return all_games, errors


def formatted_summary(today: Optional[date] = None) -> str:
    """Return a clean, human-readable summary string for yesterday's scores."""
    target_date = _yesterday(today)
    date_str = target_date.isoformat()

    games, errors = get_yesterdays_games(today=target_date + timedelta(days=1))

    lines: List[str] = []
    lines.append(f"The Ticket — Yesterday's Slate ({date_str})")
    lines.append("-" * 48)
    lines.append("")

    if errors:
        for comp, message in errors.items():
            lines.append(f"[{comp}] Error fetching scores: {message}")
        lines.append("")

    by_comp: Dict[str, List[GameSummary]] = {}
    for g in games:
        by_comp.setdefault(g.competition, []).append(g)

    order = ["NBA", "NHL", "MLB", "EPL", "UCL"]

    for comp in order:
        comp_games = by_comp.get(comp, [])
        header_written = False

        if not comp_games and comp not in errors:
            # Explicitly note no games when there wasn't an error.
            if not header_written:
                lines.append(f"{comp}")
                lines.append("-" * len(comp))
                header_written = True
            lines.append("  No games yesterday.")
            lines.append("")
            continue

        if comp_games:
            lines.append(f"{comp}")
            lines.append("-" * len(comp))
            header_written = True

            # Stable-ish ordering by home team name
            for g in sorted(comp_games, key=lambda x: (x.home_team, x.away_team)):
                must = " [Must-Watch Highlight]" if g.must_watch else ""

                if g.home_score is not None and g.away_score is not None:
                    score_str = f"{g.home_team} {g.home_score} – {g.away_team} {g.away_score}"
                else:
                    score_str = f"{g.home_team} vs {g.away_team}"

                if g.status:
                    line = f"  {score_str} ({g.status}){must}"
                else:
                    line = f"  {score_str}{must}"
                lines.append(line)

            lines.append("")

    # If literally nothing came back and there were no explicit errors
    if not games and not errors:
        lines.append("No games found for yesterday across NBA, NHL, MLB, EPL, or UCL.")

    return "\n".join(lines)


if __name__ == "__main__":
    print(formatted_summary())

