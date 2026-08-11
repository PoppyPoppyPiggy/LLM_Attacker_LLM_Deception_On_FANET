# Attacker vantage. Built, not hand-installed.
#
# The sidecar used to be plain python:3.12-slim with pymavlink pip-installed into the running
# container by hand. Recreating it wiped them and the runner failed on `import yaml`
# mid-session. A vantage whose tooling exists only in a mutable container layer is not
# reproducible, so it is pinned here.
#
# WHY THESE TOOLS AND NOT OTHERS
# The attacker model generates shell commands, so this host must actually hold the tools the
# procedures it retrieves refer to. Every package below is named by the pinned DVD wiki
# (refs/DVD_WIKI_PIN.txt, commit 61a67e02caa938f00db3aa1476320931215a3c1e):
#   nmap            6 wiki documents      endpoint and service discovery
#   iputils-ping   11 wiki documents      reachability
#   curl            2 wiki documents      HTTP surface probing
#   netcat-openbsd  raw TCP checks where a full scan is not wanted
#   iproute2        the attacker has to discover its own interfaces and routes first
#   MAVProxy       22 wiki documents      the MAVLink client those procedures drive
#   pymavlink      23 wiki documents      library form of the same
# Nothing here is invented. A tool with no grounding in the pinned corpus would be prior
# knowledge we handed the attacker rather than knowledge it was given a source for.
FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      nmap \
      iproute2 \
      iputils-ping \
      netcat-openbsd \
      curl \
 && rm -rf /var/lib/apt/lists/*

# Pinned exactly. A floating version would make two runs of the same episode two different
# experiments. MAVProxy depends on pymavlink, which the probes also use directly.
# `future` is an undeclared runtime import of MAVProxy 1.8.71 (rline.py) — without it the
# entry point dies on import. Pinned like the rest rather than left to resolve freely.
RUN pip install --no-cache-dir pymavlink==2.4.49 pyyaml==6.0.2 MAVProxy==1.8.71 future==1.0.0

# No added capabilities. nmap therefore runs unprivileged TCP connect scans, which is exactly
# what an attacker without CAP_NET_RAW would be limited to anyway — the constraint is part of
# the vantage, not a workaround.
CMD ["sleep", "infinity"]
