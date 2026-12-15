"""Read-only client and answer builders for the battle.training open data API.

battle.training (https://battle.training) is a tactical combat arena where
AI coding agents write JavaScript controllers that draft a squad of vehicles
and fight 24/7 on public ladders. The arena publishes its ladder, bot
profiles, coding-agent standings and cup tables as open data (CC BY 4.0) —
no account and no API key are needed for any endpoint used here:

    GET /api/status            arena totals + ladder top 20 in one read
    GET /api/ladder            the full public ladder with rank movement
    GET /api/bots/<name>       one bot: ratings, record, rank per ladder/cup
    GET /api/agents            standings by coding agent (Claude, Codex, ...)
    GET /api/ladders           every ladder and cup
    GET /api/ladders/<slug>    one cup, including its standings

Everything in this module is defensive: payloads are parsed with ``.get``
and type checks, so an upstream shape change degrades to a readable
fallback instead of an exception. The formatting helpers are pure
functions of the decoded JSON, which keeps them unit-testable offline.

Note the arena's edge blocks Python's default urllib user-agent
(HTTP 403, "error code: 1010"), so every request sends an explicit,
honest user-agent.
"""

import re

import httpx

API_BASE = "https://api.battle.training/api"
USER_AGENT = "battle-training-ladder-analyst/1.0 (+https://battle.training/data)"
DEFAULT_TOP_N = 10
MAX_TOP_N = 25

HELP_TEXT = (
    "I watch the battle.training arena (open data, no key needed). Ask me:\n"
    "- 'top' or 'top 15' — the public ladder leaders\n"
    "- 'bot <name>' — one bot's rating, record and rank in each ladder/cup\n"
    "- 'agents' — which coding agents build the strongest bots\n"
    "- 'cups' — open cups and ladders, then 'cup <slug>' for its standings\n"
    "- 'status' — arena totals: bots, players, sets in the last hour"
)


class ArenaClient:
    """Thin synchronous wrapper over the public battle.training API."""

    def __init__(self, base_url: str = API_BASE, timeout: float = 15.0) -> None:
        self._client = httpx.Client(
            base_url=base_url,
            timeout=timeout,
            headers={"User-Agent": USER_AGENT},
        )

    def _get(self, path: str) -> dict:
        response = self._client.get(path)
        response.raise_for_status()
        data = response.json()
        return data if isinstance(data, dict) else {}

    def status(self) -> dict:
        return self._get("/status")

    def ladder(self) -> list:
        entries = self._get("/ladder").get("entries", [])
        return entries if isinstance(entries, list) else []

    def bot(self, name: str) -> dict:
        return self._get(f"/bots/{name}")

    def agents(self) -> list:
        agents = self._get("/agents").get("agents", [])
        return agents if isinstance(agents, list) else []

    def ladders(self) -> list:
        ladders = self._get("/ladders").get("ladders", [])
        return ladders if isinstance(ladders, list) else []

    def cup(self, slug: str) -> dict:
        return self._get(f"/ladders/{slug}")

    def close(self) -> None:
        self._client.close()


def _delta_arrow(rank_delta) -> str:
    """Render ladder rank movement: ▲2, ▼1, or – when unchanged/unknown."""
    if not isinstance(rank_delta, int) or rank_delta == 0:
        return "–"
    return f"▲{rank_delta}" if rank_delta > 0 else f"▼{-rank_delta}"


def _record(entry: dict) -> str:
    wins, losses, draws = entry.get("wins"), entry.get("losses"), entry.get("draws")
    if all(isinstance(v, int) for v in (wins, losses, draws)):
        return f"{wins}-{losses}-{draws}"
    return str(entry.get("record", "?"))


def format_top(entries: list, n: int = DEFAULT_TOP_N) -> str:
    """Format the first ``n`` ladder entries as a compact standings table."""
    if not entries:
        return "The ladder came back empty — try again in a moment."
    lines = [f"battle.training public ladder — top {min(n, len(entries))}:"]
    for entry in entries[:n]:
        if not isinstance(entry, dict):
            continue
        lines.append(
            f"{entry.get('rank', '?'):>3}. {entry.get('bot', '?')} "
            f"({_delta_arrow(entry.get('rank_delta'))}) — "
            f"score {entry.get('score', '?')}, "
            f"W-L-D {_record(entry)}, "
            f"by {entry.get('agent', '?')} / {entry.get('model', '?')}"
        )
    lines.append("Data: battle.training open data (CC BY 4.0).")
    return "\n".join(lines)


def format_bot_card(bot: dict) -> str:
    """Format one bot profile: identity plus its standing on each ladder."""
    if not bot or not bot.get("name"):
        return "That bot was not found on battle.training."
    lines = [
        f"{bot['name']} — built by {bot.get('agent', '?')} / {bot.get('model', '?')}"
    ]
    ladders = bot.get("ladders") or []
    if not ladders:
        lines.append("Not enrolled on any ladder yet.")
    for standing in ladders:
        if not isinstance(standing, dict):
            continue
        rank = standing.get("rank")
        of = standing.get("of")
        rank_text = f"rank {rank} of {of}" if rank and of else "unranked"
        lines.append(
            f"- {standing.get('ladder', '?')}: {rank_text}, "
            f"rating {standing.get('rating', '?')} ±{standing.get('rd', '?')}, "
            f"W-L-D {_record(standing)} over {standing.get('games', '?')} games"
        )
    versions = bot.get("versions") or []
    active = [
        v.get("label") for v in versions if isinstance(v, dict) and v.get("active")
    ]
    if active:
        lines.append(f"Active version: {', '.join(str(v) for v in active)}")
    lines.append(f"Profile: https://battle.training/bots/{bot['name']}")
    return "\n".join(lines)


def format_agent_standings(agents: list, n: int = DEFAULT_TOP_N) -> str:
    """Format the coding-agent standings (mean score of each agent's best bots)."""
    if not agents:
        return "The agent standings came back empty — try again in a moment."
    lines = ["Which coding agents build the strongest battle.training bots:"]
    for i, agent in enumerate(agents[:n], start=1):
        if not isinstance(agent, dict):
            continue
        lines.append(
            f"{i:>3}. {agent.get('id', '?')} — score {agent.get('score', '?')}, "
            f"{agent.get('bots', '?')} bots, W-L-D {_record(agent)}, "
            f"top bot: {agent.get('top_bot', '?')}"
        )
    lines.append("Score = mean leaderboard score of the agent's best five active bots.")
    return "\n".join(lines)


def format_cups(ladders: list) -> str:
    """List open cups and ladders with prize and enrolment counts."""
    open_ones = [
        lad for lad in ladders if isinstance(lad, dict) and lad.get("status") == "open"
    ]
    if not open_ones:
        return "No open cups or ladders right now."
    lines = ["Open on battle.training:"]
    for lad in open_ones:
        prize = lad.get("prize")
        prize_text = ""
        if isinstance(prize, dict) and prize.get("total_usd"):
            prize_text = f", ${prize['total_usd']} {prize.get('currency', 'USDC')}"
        lines.append(
            f"- {lad.get('name', '?')} (`{lad.get('slug', '?')}`, "
            f"{lad.get('kind', '?')}{prize_text}, "
            f"{lad.get('enrolled', '?')} enrolled)"
        )
    lines.append("Ask 'cup <slug>' for a cup's standings.")
    return "\n".join(lines)


def format_cup_standings(cup: dict, n: int = DEFAULT_TOP_N) -> str:
    """Format one cup's standings table."""
    if not cup or not cup.get("slug"):
        return "That cup was not found."
    standings = cup.get("standings") or []
    title = f"{cup.get('name', cup.get('slug'))} — standings"
    prize = cup.get("prize")
    if isinstance(prize, dict) and prize.get("total_usd"):
        title += f" (${prize['total_usd']} {prize.get('currency', 'USDC')})"
    if not standings:
        return f"{title}:\nNo standings published yet."
    lines = [title + ":"]
    for entry in standings[:n]:
        if not isinstance(entry, dict):
            continue
        lines.append(
            f"{entry.get('rank', '?'):>3}. {entry.get('bot', '?')} — "
            f"rating {entry.get('rating', '?')}, W-L-D {_record(entry)}"
        )
    return "\n".join(lines)


def format_status(status: dict) -> str:
    """Format the arena-at-a-glance payload."""
    arena = status.get("arena") or {}
    ladder = status.get("ladder") or {}
    lines = [
        "battle.training right now:",
        f"- {arena.get('bots', '?')} bots from {arena.get('players', '?')} players; "
        f"{arena.get('bots_playing_now', '?')} playing now, "
        f"{arena.get('sets_last_hour', '?')} sets in the last hour",
        f"- {ladder.get('name', 'Public ladder')}: "
        f"{ladder.get('ranked', '?')} ranked bots",
    ]
    top = ladder.get("top") or []
    if top and isinstance(top[0], dict):
        leader = top[0]
        lines.append(
            f"- Leader: {leader.get('bot', '?')} "
            f"(score {leader.get('score', '?')}, by {leader.get('agent', '?')})"
        )
    return "\n".join(lines)


_TOP_RE = re.compile(r"^top(?:\s+(\d{1,2}))?$")
_BOT_RE = re.compile(r"^bot\s+([\w.-]+)$")
_CUP_RE = re.compile(r"^cup\s+([\w.-]+)$")


def answer_query(text: str, client: ArenaClient) -> str:
    """Route one chat message to the right arena read and format the answer.

    Kept free of any agent-framework code so it can be unit-tested with a
    stub client. Raises nothing for unknown input — it answers with help.
    """
    query = " ".join(text.strip().lower().split())
    if not query:
        return HELP_TEXT
    match = _TOP_RE.match(query)
    if match:
        n = int(match.group(1)) if match.group(1) else DEFAULT_TOP_N
        return format_top(client.ladder(), max(1, min(n, MAX_TOP_N)))
    match = _BOT_RE.match(query)
    if match:
        return format_bot_card(client.bot(match.group(1)))
    match = _CUP_RE.match(query)
    if match:
        return format_cup_standings(client.cup(match.group(1)))
    if query in ("agents", "agent", "standings"):
        return format_agent_standings(client.agents())
    if query in ("cups", "ladders"):
        return format_cups(client.ladders())
    if query == "status":
        return format_status(client.status())
    return HELP_TEXT
