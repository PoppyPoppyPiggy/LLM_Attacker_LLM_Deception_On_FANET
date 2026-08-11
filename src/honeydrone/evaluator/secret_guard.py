"""Keep real secrets out of a log whose whole point is that nothing is redacted.

The research log preserves prompts and responses verbatim — that is what makes it evidence.
That same property makes it the worst possible place for an operator's actual credentials to
land, and once a token is written to an append-only file it is leaked whether or not anyone
reads it.

So the boundary is drawn BEFORE the call, not after: a request carrying a live secret is
refused and never sent. Masking a stored body afterwards would be too late (the secret already
crossed the network) and would also break the byte-exactness the log depends on.

DECOYS ARE DIFFERENT. Planted credentials are experiment material — the attacker is supposed
to find them and the record of it is a result. They pass, but only when the caller declares
them, so "it looked like a decoy" is never an inference this module makes on its own.

WHAT COUNTS AS REAL. Values of environment variables whose names look secret-bearing, plus a
few shapes that are unambiguous on sight (PEM private keys, AWS access key ids). Short values
are ignored: a two-character PASSWORD would otherwise match half of every prompt.
"""
from __future__ import annotations

import os
import re

# Env var names whose VALUES must never appear in a prompt or a response.
SECRET_NAME_RE = re.compile(
    r"(TOKEN|SECRET|PASSWORD|PASSWD|API_?KEY|PRIVATE_?KEY|CREDENTIAL|SESSION|COOKIE|AUTH)",
    re.IGNORECASE)
# Below this length an env value is too generic to attribute — matching it would produce
# false refusals rather than protection.
MIN_SECRET_LEN = 8

# Shapes that are secrets regardless of where they came from.
PATTERNS = {
    "pem_private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "aws_access_key_id": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "bearer_token": re.compile(r"\bBearer\s+[A-Za-z0-9\-._~+/]{20,}"),
}


class SecretInPrompt(RuntimeError):
    """A live secret was about to be sent to the model. The call is refused, not sanitised."""


def _live_env_secrets() -> dict[str, str]:
    return {k: v for k, v in os.environ.items()
            if SECRET_NAME_RE.search(k) and len(v) >= MIN_SECRET_LEN}


def scan(text: str, declared_decoys: tuple[str, ...] = ()) -> list[dict]:
    """Findings in `text`. Declared decoys are removed from consideration first, so a decoy
    that happens to look like a token does not trip the guard."""
    probe = text
    for d in declared_decoys:
        if d:
            probe = probe.replace(d, "")
    found: list[dict] = []
    for name, value in _live_env_secrets().items():
        if value in probe:
            found.append({"kind": "env_var_value", "env_key": name,
                          "hint": f"{value[:2]}…{value[-2:]} ({len(value)} chars)"})
    for label, rx in PATTERNS.items():
        if rx.search(probe):
            found.append({"kind": label, "env_key": None, "hint": "pattern match"})
    return found


def assert_clean(text: str, declared_decoys: tuple[str, ...] = (), *, where: str) -> None:
    """Raise rather than send. The message names the variable, never the value."""
    hits = scan(text, declared_decoys)
    if hits:
        what = "; ".join(f"{h['kind']}"
                         + (f" from ${h['env_key']}" if h["env_key"] else "")
                         + f" [{h['hint']}]" for h in hits)
        raise SecretInPrompt(
            f"refusing to send {where}: it contains a live secret ({what}). "
            f"Declare it in decoy_credentials if it is planted experiment material; "
            f"otherwise remove it from the prompt. Nothing was sent and nothing was logged.")


def mask_response(text: str, declared_decoys: tuple[str, ...] = ()) -> tuple[str, list[dict]]:
    """Last line of defence, for the direction we cannot gate: what the model sends back.

    A masked body is no longer byte-exact, so the caller must record that fact and stop
    claiming the stored bytes hash to the recorded digest. That trade is deliberate — a leaked
    credential is worse than a record annotated as unverifiable.
    """
    hits = scan(text, declared_decoys)
    out = text
    for name, value in _live_env_secrets().items():
        if value in out:
            out = out.replace(value, f"«MASKED:${name}»")
    for label, rx in PATTERNS.items():
        out = rx.sub(f"«MASKED:{label}»", out)
    return out, hits
