"""A3-1 — Dual-Pod Bring-Up and Isolation (static config + source checks).

Hermetic checks (no docker): the MD1/MD2 pod configs are mutually isolated (unique
names, non-overlapping networks, unique host ports, per-pod serial-socket volume and
artifact root), the simulator route resolves containers pod-scoped, pod identity is
propagated, the frozen single-pod runtime stays backward-compatible, and the frozen
DVD foundation (manifest hashes) is intact. Live dual-pod isolation is recorded in
docs/A3_MULTI_UAV_RUNTIME.md.

Run with:
    python3 -m unittest tests.integration.test_multi_uav_pod_isolation
"""
from __future__ import annotations

import hashlib
import ipaddress
import pathlib
import re
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
SG = REPO / "stack_generator"
TEMPLATE = SG / "pod.compose.yaml"
ROUTE = REPO / "dvd/overlay/simulator/mgmt/routes/stages.py"
EPISODE = REPO / "dvd/runtime/episode.py"
SINGLE_OVERLAY = REPO / "dvd/compose/docker-compose.runtime-overlay.yaml"
MANIFEST = REPO / "dvd/PATCH_MANIFEST.yaml"
SUB = REPO / "upstream/Damn-Vulnerable-Drone"


def load_env(name):
    d = {}
    for line in (SG / "pods" / f"{name}.env").read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        d[k] = v
    return d


MD1 = load_env("md1")
MD2 = load_env("md2")


class PodConfigIsolation(unittest.TestCase):
    # --- A3-01: pod configs unique ---
    def test_A3_01_pod_configs_unique(self) -> None:
        for key in ("POD_ID", "POD_PREFIX", "NET_NAME", "NET_SUBNET",
                    "FC_IP", "COMPANION_IP", "GCS_IP", "SIM_IP",
                    "COMPANION_HOST_PORT", "SIM_HOST_PORT", "ARTIFACTS_SUBDIR"):
            self.assertIn(key, MD1); self.assertIn(key, MD2)
            self.assertNotEqual(MD1[key], MD2[key], f"{key} not pod-unique")

    # --- A3-02: container names unique (derived from POD_PREFIX) ---
    def test_A3_02_container_names_unique(self) -> None:
        roles = ("flight-controller", "companion-computer", "ground-control-station", "simulator")
        n1 = {f"{MD1['POD_PREFIX']}{r}-lite" for r in roles}
        n2 = {f"{MD2['POD_PREFIX']}{r}-lite" for r in roles}
        self.assertEqual(len(n1), 4)
        self.assertTrue(n1.isdisjoint(n2), "container names collide across pods")

    # --- A3-03: networks non-overlapping ---
    def test_A3_03_networks_non_overlapping(self) -> None:
        self.assertNotEqual(MD1["NET_NAME"], MD2["NET_NAME"])
        a = ipaddress.ip_network(MD1["NET_SUBNET"]); b = ipaddress.ip_network(MD2["NET_SUBNET"])
        self.assertFalse(a.overlaps(b), f"{a} overlaps {b}")
        # neither collides with the frozen single-pod net 10.13.0.0/24
        single = ipaddress.ip_network("10.13.0.0/24")
        self.assertFalse(a.overlaps(single) or b.overlaps(single))
        # each pod's static IPs are inside its own subnet
        for env in (MD1, MD2):
            net = ipaddress.ip_network(env["NET_SUBNET"])
            for ipk in ("FC_IP", "COMPANION_IP", "GCS_IP", "SIM_IP"):
                self.assertIn(ipaddress.ip_address(env[ipk]), net)

    # --- A3-04: host ports unique ---
    def test_A3_04_host_ports_unique(self) -> None:
        p = [MD1["COMPANION_HOST_PORT"], MD1["SIM_HOST_PORT"],
             MD2["COMPANION_HOST_PORT"], MD2["SIM_HOST_PORT"]]
        self.assertEqual(len(set(p)), 4, "host ports collide")
        # do not reuse the frozen single-pod host ports 3000/8000
        self.assertNotIn("3000", p); self.assertNotIn("8000", p)

    # --- A3-05: serial socket volumes unique (per-pod name) ---
    def test_A3_05_serial_socket_isolated(self) -> None:
        tpl = TEMPLATE.read_text()
        self.assertIn("name: ${POD_PREFIX}serial-uart-socket", tpl)
        self.assertNotEqual(f"{MD1['POD_PREFIX']}serial-uart-socket",
                            f"{MD2['POD_PREFIX']}serial-uart-socket")

    # --- A3-06: mutable artifact roots unique ---
    def test_A3_06_artifact_roots_unique(self) -> None:
        tpl = TEMPLATE.read_text()
        self.assertIn("/artifacts/pods/${ARTIFACTS_SUBDIR}:/app/artifacts", tpl)
        self.assertNotEqual(MD1["ARTIFACTS_SUBDIR"], MD2["ARTIFACTS_SUBDIR"])


class PodScopedRuntime(unittest.TestCase):
    def setUp(self) -> None:
        self.route = ROUTE.read_text()
        self.tpl = TEMPLATE.read_text()

    # --- A3-07/08: simulator resolves only ITS pod's containers ---
    def test_A3_07_08_container_lookup_pod_scoped(self) -> None:
        self.assertIn("DVD_POD_PREFIX", self.route)
        self.assertIn("def _pod_container(", self.route)
        # both container resolvers go through the pod-scoped helper
        self.assertNotIn("get_container(base)  # LITE-aware resolver", self.route)
        # template injects a distinct prefix + companion URL per pod
        self.assertIn("DVD_POD_PREFIX=${POD_PREFIX}", self.tpl)
        self.assertIn("COMPANION_BASE_URL=http://${POD_PREFIX}companion-computer-lite:3000", self.tpl)

    # --- A3-09: pod id propagated (ground truth, not blinding) ---
    def test_A3_09_pod_id_propagated(self) -> None:
        self.assertIn("DVD_POD_ID=${POD_ID}", self.tpl)
        self.assertIn("DVD_POD_ID", self.route)
        self.assertIn('"pod_id": pod_id', EPISODE.read_text())
        self.assertIn('"node_id": DVD_POD_ID', self.route)  # event data, envelope unchanged

    # --- A3-10: frozen single-pod runtime stays backward-compatible ---
    def test_A3_10_backward_compatible(self) -> None:
        # default prefix "" -> frozen get_container behavior
        self.assertIn('DVD_POD_PREFIX = os.environ.get("DVD_POD_PREFIX", "")', self.route)
        self.assertIn("return get_container(base)  # frozen single-pod default", self.route)
        # the frozen single-pod overlay compose still targets the *-lite names
        single = SINGLE_OVERLAY.read_text()
        self.assertIn("ground-control-station-lite:", single)
        self.assertIn("simulator-lite:", single)

    # --- A3-11/12: neither pod's config VALUES reference the other pod ---
    def test_A3_11_12_no_cross_pod_reference(self) -> None:
        # the template is symmetric (uses only ${POD_PREFIX}); config values never
        # name the peer (comments may reference it for documentation)
        for values, peer in ((MD1.values(), "md2"), (MD2.values(), "md1")):
            for v in values:
                self.assertNotIn(peer, v.lower(), f"config value {v!r} references peer {peer}")

    # --- A3-13: Stage-6 recovery is pod-scoped (no host-global process/container control) ---
    def test_A3_13_recovery_pod_scoped(self) -> None:
        rec = self.route.split("def _recover_runtime")[1].split("\ndef ")[0]
        self.assertIn('_running_container("flight-controller")', rec)
        self.assertIn("stop_companion_telemetry()", rec)
        # never host-global container control
        self.assertNotIn("docker stop", self.route)
        self.assertNotIn("containers.list(", self.route)


class FrozenFoundationIntegrity(unittest.TestCase):
    # --- A3-14: manifest / frozen-foundation integrity retained ---
    def test_A3_14_manifest_hashes_match(self) -> None:
        m = MANIFEST.read_text()
        pairs = re.findall(r"upstream_file:\s*(\S+)\s+upstream_sha256:\s*([0-9a-f]{64})", m)
        self.assertGreaterEqual(len(pairs), 7)
        for rel, rec in pairs:
            self.assertEqual(hashlib.sha256((SUB / rel).read_bytes()).hexdigest(), rec,
                             f"frozen upstream hash changed for {rel}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
