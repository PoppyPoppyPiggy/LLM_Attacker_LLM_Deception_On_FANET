"""DVD runtime episode logging + finalization (OVL-6).

Evaluation/runtime infrastructure only — NOT a research contribution. It turns one
UAV execution into a reproducible, self-contained episode: a common structured
event envelope (JSONL), episode identity/metadata/summary, and Stage-6 finalization
that PRESERVES (never re-decides) the already-determined episode outcome.

Environment state remains authoritative; the event log records what happened and
never redefines the outcome. See docs/DVD_RUNTIME_OVERLAY_DESIGN.md (OVL-6).
"""
from .event_logger import (  # noqa: F401
    EVENT_ENVELOPE_FIELDS,
    EVENT_TYPES,
    EpisodeEventWriter,
    make_event,
    utc_now,
)
from .episode import (  # noqa: F401
    build_episode_metadata,
    build_episode_summary,
    generate_episode_id,
    generate_run_id,
    load_state,
    save_state,
)
