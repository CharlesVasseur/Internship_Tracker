"""Plan and run confirmed checks for all eligible automated firms."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
import sqlite3
import time

from tracker.monitor import (
    MIN_MINUTES_BETWEEN_CHECKS,
    run_live_check,
)
from tracker.queries import list_automated_firms
from tracker.service import MANUAL_CHECK_EVIDENCE


@dataclass
class CheckAllPlan:
    """Keep the automated firms grouped by their cooldown eligibility."""

    eligible_firms: list[dict]
    locked_firms: list[dict]
    automated_count: int


def firm_eligibility(
    conn: sqlite3.Connection,
    firm_id: int,
    now: datetime,
) -> tuple[bool, datetime | None]:
    """Return whether a firm's automatic check cooldown has elapsed."""
    firm = conn.execute(
        "SELECT monitoring FROM firms WHERE id = ?",
        (firm_id,),
    ).fetchone()
    if firm is None:
        raise LookupError(f"unknown firm id: {firm_id}")
    if firm["monitoring"] != "automated":
        return False, None

    rows = conn.execute(
        """
        SELECT finished_at, evidence_snippet
        FROM checks
        WHERE firm_id = ?
        ORDER BY id DESC
        """,
        (firm_id,),
    ).fetchall()
    for row in rows:
        if (row["evidence_snippet"] or "").startswith(MANUAL_CHECK_EVIDENCE):
            continue
        try:
            finished = datetime.fromisoformat(row["finished_at"])
        except (TypeError, ValueError):
            continue

        elapsed = (now - finished).total_seconds()
        if 0 <= elapsed < MIN_MINUTES_BETWEEN_CHECKS * 60:
            return False, finished + timedelta(
                minutes=MIN_MINUTES_BETWEEN_CHECKS
            )
        return True, None

    return True, None


def plan_check_all(
    conn: sqlite3.Connection,
    now: datetime,
) -> CheckAllPlan:
    """Split automated firms into eligible and cooldown-locked groups."""
    eligible_firms = []
    locked_firms = []
    firms = list_automated_firms(conn)
    for firm in firms:
        eligible, next_at = firm_eligibility(conn, firm["firm_id"], now)
        if eligible:
            eligible_firms.append(firm)
        else:
            locked_firms.append({**firm, "next_at": next_at})

    sort_key = lambda firm: (
        str(firm.get("name") or "").casefold(),
        str(firm.get("name") or ""),
        str(firm.get("country") or ""),
        firm["firm_id"],
    )
    eligible_firms.sort(key=sort_key)
    locked_firms.sort(key=sort_key)
    return CheckAllPlan(
        eligible_firms=eligible_firms,
        locked_firms=locked_firms,
        automated_count=len(firms),
    )


def header_state(
    plan: CheckAllPlan,
    db_file_name: str,
    contact_present: bool,
) -> tuple[bool, str, str]:
    """Return the header button state, caption, and help reason."""
    if db_file_name.casefold() == "demo.db":
        reason = "Demo database: checks are disabled"
        return False, reason, reason
    if not contact_present:
        reason = "Set TRACKER_CONTACT to enable checks"
        return False, reason, reason
    if plan.automated_count == 0:
        reason = "No automated firm"
        return False, reason, reason
    if not plan.eligible_firms:
        next_at = min(
            firm["next_at"]
            for firm in plan.locked_firms
            if firm["next_at"] is not None
        )
        reason = f"Next check possible at {next_at:%H:%M}"
        return False, reason, reason

    count = len(plan.eligible_firms)
    firm_word = "firm" if count == 1 else "firms"
    caption = f"{count} eligible {firm_word}"
    return (
        True,
        caption,
        "Checks eligible automated firms after you confirm.",
    )


def run_check_all(
    conn: sqlite3.Connection,
    plan: CheckAllPlan,
    *,
    run_one: Callable[[sqlite3.Connection, int], Mapping[str, object]] = (
        run_live_check
    ),
    sleep: Callable[[float], None] = time.sleep,
    pause_seconds: float = 1.0,
) -> list[dict]:
    """Run each eligible firm's check sequentially and retain every outcome."""
    results = []
    for index, firm in enumerate(plan.eligible_firms):
        if index:
            sleep(pause_seconds)
        firm_id = firm["firm_id"]
        try:
            outcome = run_one(conn, firm_id)
            kind = outcome["kind"]
            message = outcome["message"]
            if kind not in ("ok", "failed", "blocked", "error"):
                raise ValueError(f"unknown check result kind: {kind}")
            if not isinstance(message, str):
                raise TypeError("check result message must be text")
        except Exception as error:
            kind = "error"
            message = f"{type(error).__name__}: {error}"

        results.append(
            {
                "firm_id": firm_id,
                "name": firm["name"],
                "kind": kind,
                "message": message,
            }
        )

    return results
