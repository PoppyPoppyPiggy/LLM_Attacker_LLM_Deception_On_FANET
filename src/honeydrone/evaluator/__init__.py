"""DEPRECATED ALIAS for `honeydrone.groundtruth`. Do not import this in new code.

WHY IT EXISTS
`honeydrone.evaluator` was renamed to `honeydrone.groundtruth` because the package never held
an LLM evaluator — it is the deterministic ground-truth collector and event ledger that
`docs/RESEARCH_CONTRACT.md` §5 keeps as role 2 and 3. The name was the problem, not the code.

The rename could not reach `scripts/fanet_inventory.py`: that file is one of the 22 files the
FANET baseline manifest pins by SHA-256, and editing it would invalidate the baseline every
live run verifies against. Rewriting a pinned file to tidy an import is the wrong trade, so
the pinned file keeps its original bytes and this alias keeps them working.

EVERY OTHER RUNTIME IMPORT USES `honeydrone.groundtruth`; this module exists for the pinned
file alone and is asserted to have exactly one importer by
`tests/unit/test_groundtruth_rename.py`.
"""
from __future__ import annotations

import sys as _sys

from .. import groundtruth as _gt
from ..groundtruth import (event_ledger, groundtruth, ledger,   # noqa: F401
                           research_log, secret_guard, verify)

# `from honeydrone.evaluator import X` and `import honeydrone.evaluator.X` both resolve to the
# ONE module object `honeydrone.groundtruth.X`, so there is no second copy of any state.
for _name in ("event_ledger", "groundtruth", "ledger", "research_log", "secret_guard",
              "verify"):
    _sys.modules[f"{__name__}.{_name}"] = getattr(_gt, _name)

__all__ = ["event_ledger", "groundtruth", "ledger", "research_log", "secret_guard", "verify"]
