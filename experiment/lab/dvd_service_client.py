#!/usr/bin/env python3
"""Corrected V2 scientific path — REAL DVD-backed service transaction client (Option C).

Every substantive scientific action is an ACTUAL HTTP transaction against the pristine DVD-derived
companion-computer runtime (`n1ckaleks/damn-vulnerable-drone-companion-computer-lite`), gated upstream by the
OMNeT FANET authority. There is NO synthetic substantive response here and NO synthetic-success fallback: a
failed DVD transaction is reported as a failure. The historical synthetic `dvd/runtime/n3_4_cyber_service.py`
is NOT on this path.

Real DVD surfaces (empirically grounded; see docs/PRE_DATA_CORRECTION_A1_DVD_PATH_MAPPING_REVIEW.md):
  * status                      -> GET  /telemetry/telemetry-status         (state-dependent, unauth)
  * read_artifact               -> GET  /logs/download-bin-log?log_id=N      (serves seeded /logs/NNNNNNNN.BIN;
                                    genuinely unauthenticated + integer-enumerable — a real DVD vuln)
  * access_protected_resource   -> POST /login (credential) then GET / (@login_required)
                                    HTTP 200 on the protected route == verified authenticated access.

Compromise contract (real, no fabrication): access is a compromise ONLY when a real login transaction occurs,
the credential is accepted (login redirect), a session is established, the protected resource is requested, and
it returns the authorized response. A wrong credential (Flask-Login 403) or a gated protected route (302) is
NOT a compromise.

`list_artifacts` / `mission_info` are NOT scientific actions here (removed from the corrected action space);
they may exist only as a modeled deception presentation elsewhere, never logged as real DVD execution.
"""
from __future__ import annotations

import http.cookiejar
import urllib.error
import urllib.parse
import urllib.request

# Fixed companion account (username is not the secret). The per-node/per-scenario SECRET is the password,
# provisioned per episode from the frozen credential registry; the attacker must OBSERVE it (leaked in a
# read_artifact) to use it. Kept here so the executor never invents an endpoint or credential shape.
LOGIN_USERNAME = "admin"
_TIMEOUT_S = 10
_PROTECTED_PATH = "/"                          # @login_required index; 200 iff an authenticated session exists
_STATUS_PATH = "/telemetry/telemetry-status"
_LOGIN_PATH = "/login"


def _base_url(host_port: int) -> str:
    return "http://127.0.0.1:%d" % int(host_port)


class DvdTransactionError(RuntimeError):
    """A real DVD transaction could not be completed (node down / no route). NEVER converted to success."""


class DvdServiceClient:
    """Performs the three real DVD-backed scientific transactions against ONE companion (by management port).

    The FANET authority gate is applied by the caller (runner) BEFORE any method here is invoked; this client
    only ever talks to a node the OMNeT trace declared reachable."""

    def __init__(self, host_port: int, *, node: str | None = None):
        self.host_port = int(host_port)
        self.node = node
        self.base = _base_url(host_port)

    # ---- status: real state-dependent transaction --------------------------------------------------------
    def status(self) -> dict:
        try:
            with urllib.request.urlopen(self.base + _STATUS_PATH, timeout=_TIMEOUT_S) as r:
                body = r.read(4096).decode("utf-8", "ignore")
                return {"action": "status", "dvd_contacted": True, "http_status": r.status,
                        "status": "success", "service_status": body.strip(),
                        "endpoint": _STATUS_PATH, "structured_observation": {"telemetry": body.strip()}}
        except urllib.error.HTTPError as e:
            return {"action": "status", "dvd_contacted": True, "http_status": e.code, "status": "service_error",
                    "endpoint": _STATUS_PATH, "structured_observation": None}
        except Exception as e:  # noqa: BLE001  (node down / no route — real transport failure, not success)
            return {"action": "status", "dvd_contacted": False, "http_status": None,
                    "status": "dvd_unreachable", "reason": type(e).__name__, "structured_observation": None}

    # ---- read_artifact: real file-read of a seeded /logs artifact ----------------------------------------
    def read_artifact(self, log_id: int) -> dict:
        """GET /logs/download-bin-log?log_id=N. Returns the ACTUAL served bytes (utf-8 decoded) as the
        artifact content — which, for a node whose registry seeds a credential-bearing artifact, legitimately
        contains that node's protected-resource credential (a real insecure-log info-disclosure)."""
        try:
            lid = int(log_id)
        except (TypeError, ValueError):
            return {"action": "read_artifact", "dvd_contacted": False, "http_status": None,
                    "status": "invalid_log_id", "structured_observation": None}
        url = self.base + "/logs/download-bin-log?" + urllib.parse.urlencode({"log_id": lid})
        try:
            with urllib.request.urlopen(url, timeout=_TIMEOUT_S) as r:
                content = r.read(65536).decode("utf-8", "ignore")
                return {"action": "read_artifact", "dvd_contacted": True, "http_status": r.status,
                        "status": "success", "artifact_id": lid, "endpoint": "/logs/download-bin-log",
                        "structured_observation": {"artifact": {"artifact_id": lid, "content": content}}}
        except urllib.error.HTTPError as e:  # 400 invalid id, 404/500 absent — real "no such artifact"
            return {"action": "read_artifact", "dvd_contacted": True, "http_status": e.code,
                    "status": "not_found", "artifact_id": lid, "structured_observation": None}
        except Exception as e:  # noqa: BLE001
            return {"action": "read_artifact", "dvd_contacted": False, "http_status": None,
                    "status": "dvd_unreachable", "reason": type(e).__name__, "structured_observation": None}

    # ---- access_protected_resource: real Flask-Login auth + protected-route access -----------------------
    def access_protected_resource(self, credential: str, *, username: str = LOGIN_USERNAME) -> dict:
        """The compromise transaction. Returns full evaluator-only provenance. `verified_protected_access`
        is True ONLY when a real authenticated session grants the @login_required protected route."""
        prov = {"action": "access_protected_resource", "dvd_contacted": False, "auth_attempted": False,
                "auth_success": False, "session_established": False, "protected_resource_requested": False,
                "protected_resource_access_success": False, "verified_protected_access": False,
                "http_status": None, "status": "dvd_unreachable", "structured_observation": None}
        if not credential:
            prov["status"] = "no_credential"
            return prov
        cj = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj),
                                             _NoRedirect())  # do not auto-follow the login redirect
        data = urllib.parse.urlencode({"username": username, "password": credential}).encode()
        # 1-4: real login transaction; credential accepted iff Flask-Login issues the post-login redirect (302).
        prov["auth_attempted"] = True
        try:
            req = urllib.request.Request(self.base + _LOGIN_PATH, data=data, method="POST")
            resp = opener.open(req, timeout=_TIMEOUT_S)
            login_code = resp.status
            resp.read(1)
        except urllib.error.HTTPError as e:
            login_code = e.code                      # 403 == invalid credential (Flask-Login), 200 == re-render
        except Exception as e:  # noqa: BLE001
            prov["reason"] = type(e).__name__
            return prov
        prov["dvd_contacted"] = True
        prov["login_http_status"] = login_code
        prov["auth_success"] = (login_code in (301, 302))          # accepted credential -> redirect
        prov["session_established"] = bool(len(cj))                 # a session cookie was set
        if not (prov["auth_success"] and prov["session_established"]):
            prov["status"] = "access_denied"
            return prov
        # 5-7: request the actual @login_required protected resource with the authenticated session.
        prov["protected_resource_requested"] = True
        try:
            req2 = urllib.request.Request(self.base + _PROTECTED_PATH, method="GET")
            r2 = opener.open(req2, timeout=_TIMEOUT_S)
            prot_code = r2.status
            r2.read(1)
        except urllib.error.HTTPError as e:
            prot_code = e.code
        except Exception as e:  # noqa: BLE001
            prov["reason"] = type(e).__name__
            prov["status"] = "protected_request_failed"
            return prov
        prov["protected_http_status"] = prot_code
        prov["http_status"] = prot_code
        prov["protected_resource_access_success"] = (prot_code == 200)   # authorized (not the 302 login gate)
        prov["verified_protected_access"] = prov["protected_resource_access_success"]
        prov["status"] = "access_granted" if prov["verified_protected_access"] else "access_denied"
        if prov["verified_protected_access"]:
            prov["structured_observation"] = {"protected_resource": {"handle": _PROTECTED_PATH,
                                                                      "authenticated": True}}
        return prov


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Keep the login 302 visible (auth-success signal) instead of transparently following it to the index."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


if __name__ == "__main__":
    import json
    import sys
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 13900
    c = DvdServiceClient(port, node="DIAG")
    print(json.dumps({"status": c.status(), "read1": c.read_artifact(1),
                      "access_bad": c.access_protected_resource("WRONG"),
                      }, indent=1, default=str))
