"""A3-2 — Five-Pod Scale-Out (static config + source checks).

Hermetic checks (no docker): the five ordinary pod configs (MD1-4 + HD1) are mutually
isolated with unique names/networks/ports/volumes/artifact-roots/ROS-domains, unique
ground-truth SYSIDs (11/12/13/14/99), a running-SYSID parameterization path, HD1 with
NO deception component, the pod-local GCS documented as a control harness, internal
networks NOT labelled FANET, and the frozen DVD foundation intact. Live five-pod
isolation + unique-SYSID evidence are recorded in docs/A3_MULTI_UAV_RUNTIME.md.

Run with:
    python3 -m unittest tests.integration.test_multi_uav_five_pod_scaleout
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
PODCTL = SG / "podctl.sh"
ROUTE = REPO / "dvd/overlay/simulator/mgmt/routes/stages.py"
EPISODE = REPO / "dvd/runtime/episode.py"
SINGLE_OVERLAY = REPO / "dvd/compose/docker-compose.runtime-overlay.yaml"
MANIFEST = REPO / "dvd/PATCH_MANIFEST.yaml"
DOC = REPO / "docs/A3_MULTI_UAV_RUNTIME.md"
SUB = REPO / "upstream/Damn-Vulnerable-Drone"

PODS = ("md1", "md2", "md3", "md4", "hd1")
EXPECTED_SYSID = {"md1": "11", "md2": "12", "md3": "13", "md4": "14", "hd1": "99"}


def load_env(name):
    d = {}
    for line in (SG / "pods" / f"{name}.env").read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        d[k] = v
    return d


ENVS = {p: load_env(p) for p in PODS}


class FivePodConfigIsolation(unittest.TestCase):
    # --- A3S-01: all five pod configs exist ---
    def test_A3S_01_all_configs_exist(self) -> None:
        for p in PODS:
            self.assertTrue((SG / "pods" / f"{p}.env").is_file(), f"missing {p}.env")

    # --- A3S-02: unique project/container prefixes ---
    def test_A3S_02_prefixes_unique(self) -> None:
        prefixes = [ENVS[p]["POD_PREFIX"] for p in PODS]
        self.assertEqual(len(set(prefixes)), 5)
        ids = [ENVS[p]["POD_ID"] for p in PODS]
        self.assertEqual(sorted(ids), ["HD1", "MD1", "MD2", "MD3", "MD4"])

    # --- A3S-03: non-overlapping networks/subnets ---
    def test_A3S_03_networks_non_overlapping(self) -> None:
        names = [ENVS[p]["NET_NAME"] for p in PODS]
        self.assertEqual(len(set(names)), 5)
        nets = [ipaddress.ip_network(ENVS[p]["NET_SUBNET"]) for p in PODS]
        for i in range(len(nets)):
            for j in range(i + 1, len(nets)):
                self.assertFalse(nets[i].overlaps(nets[j]), f"{nets[i]} overlaps {nets[j]}")
        single = ipaddress.ip_network("10.13.0.0/24")
        for n in nets:
            self.assertFalse(n.overlaps(single))
            # each pod's static IPs live in its own subnet
        for p in PODS:
            net = ipaddress.ip_network(ENVS[p]["NET_SUBNET"])
            for k in ("FC_IP", "COMPANION_IP", "GCS_IP", "SIM_IP"):
                self.assertIn(ipaddress.ip_address(ENVS[p][k]), net)

    # --- A3S-04: unique host ports (and never the frozen single-pod 3000/8000) ---
    def test_A3S_04_host_ports_unique(self) -> None:
        ports = []
        for p in PODS:
            ports += [ENVS[p]["COMPANION_HOST_PORT"], ENVS[p]["SIM_HOST_PORT"]]
        self.assertEqual(len(set(ports)), 10, "host ports collide")
        self.assertNotIn("3000", ports); self.assertNotIn("8000", ports)

    # --- A3S-05: unique serial volumes (per-pod prefix) ---
    def test_A3S_05_serial_volumes_unique(self) -> None:
        vols = [f"{ENVS[p]['POD_PREFIX']}serial-uart-socket" for p in PODS]
        self.assertEqual(len(set(vols)), 5)
        self.assertIn("name: ${POD_PREFIX}serial-uart-socket", TEMPLATE.read_text())

    # --- A3S-06: unique artifact roots ---
    def test_A3S_06_artifact_roots_unique(self) -> None:
        roots = [ENVS[p]["ARTIFACTS_SUBDIR"] for p in PODS]
        self.assertEqual(len(set(roots)), 5)

    # --- A3S-07: unique ROS domains ---
    def test_A3S_07_ros_domains_unique(self) -> None:
        dom = [ENVS[p]["ROS_DOMAIN_ID"] for p in PODS]
        self.assertEqual(len(set(dom)), 5)


class FivePodSysid(unittest.TestCase):
    # --- A3S-08/09: fixed, unique, correct SYSIDs; SYSID 2 avoided ---
    def test_A3S_08_09_sysid_mapping(self) -> None:
        for p in PODS:
            self.assertEqual(ENVS[p]["POD_VEHICLE_SYSID"], EXPECTED_SYSID[p], f"{p} sysid")
        sysids = [ENVS[p]["POD_VEHICLE_SYSID"] for p in PODS]
        self.assertEqual(len(set(sysids)), 5, "sysids not unique")
        self.assertNotIn("2", sysids, "SYSID 2 collides with MAVROS")
        self.assertNotIn("1", sysids, "SYSID must be pod-unique, not frozen default")

    # --- A3S-10: running SYSID parameterization present (applied to SITL) ---
    def test_A3S_10_running_sysid_parameterization(self) -> None:
        route = ROUTE.read_text()
        self.assertIn("DVD_VEHICLE_SYSID", route)
        # a pod param file overrides SYSID_THISMAV, applied after drone.parm
        self.assertIn("SYSID_THISMAV", route)
        self.assertIn("--add-param-file /tmp/pod_sysid.parm", route)
        self.assertIn("DVD_VEHICLE_SYSID=${POD_VEHICLE_SYSID}", TEMPLATE.read_text())
        # recorded in metadata + event (envelope unchanged)
        self.assertIn('"vehicle_sysid"', EPISODE.read_text())
        self.assertIn('"vehicle_sysid"', route)


class FivePodRuntimeContract(unittest.TestCase):
    def setUp(self) -> None:
        self.route = ROUTE.read_text()

    # --- A3S-11: frozen single-pod default remains compatible ---
    def test_A3S_11_backward_compatible(self) -> None:
        self.assertIn('DVD_POD_PREFIX = os.environ.get("DVD_POD_PREFIX", "")', self.route)
        self.assertIn("return get_container(base)  # frozen single-pod default", self.route)
        single = SINGLE_OVERLAY.read_text()
        self.assertIn("simulator-lite:", single)  # frozen single-pod compose untouched
        self.assertNotIn("POD_VEHICLE_SYSID", single)

    # --- A3S-12: pod container lookup remains scoped ---
    def test_A3S_12_container_lookup_scoped(self) -> None:
        self.assertIn("def _pod_container(", self.route)
        self.assertIn("DVD_POD_PREFIX", self.route)

    # --- A3S-13: Stage-6 recovery remains pod-scoped (no host-global control) ---
    def test_A3S_13_recovery_scoped(self) -> None:
        rec = self.route.split("def _recover_runtime")[1].split("\ndef ")[0]
        self.assertIn('_running_container("flight-controller")', rec)
        self.assertNotIn("docker stop", self.route)
        self.assertNotIn("containers.list(", self.route)
        # podctl -all commands iterate an explicit known list, not name matching
        pc = PODCTL.read_text()
        self.assertIn("ALL_PODS=(md1 md2 md3 md4 hd1)", pc)

    # --- A3S-14: HD1 has NO deception-specific component ---
    def test_A3S_14_hd1_ordinary(self) -> None:
        hd1 = (SG / "pods/hd1.env").read_text().lower()
        for banned in ("honeytoken", "decoy", "deception", "rag", "llm", "attacker"):
            # allowed only inside a "NOT/no ..." disclaimer, not as an enabled setting
            for line in hd1.splitlines():
                if line.startswith("#"):
                    continue
                self.assertNotIn(banned, line, f"HD1 config enables {banned}")
        # HD1 template is the SAME template as the MD pods (no special file)
        self.assertFalse((SG / "pods/hd1.compose.yaml").exists())

    # --- A3S-15/16: pod-local GCS documented as harness; nets explicitly NOT FANET ---
    def test_A3S_15_16_doc_boundaries(self) -> None:
        doc = DOC.read_text().lower()
        self.assertIn("harness", doc)          # pod-local GCS = control harness
        self.assertIn("not a fanet", doc)      # internal 10.31.x nets explicitly not FANET
        # the internal nets must not be *positively* called a FANET/ad-hoc network
        self.assertNotIn("10.31.x fanet", doc)
        self.assertNotIn("pod fanet", doc)


class FrozenFoundationIntegrity(unittest.TestCase):
    # --- A3S-17: manifest / upstream integrity retained ---
    def test_A3S_17_manifest_hashes_match(self) -> None:
        m = MANIFEST.read_text()
        pairs = re.findall(r"upstream_file:\s*(\S+)\s+upstream_sha256:\s*([0-9a-f]{64})", m)
        self.assertGreaterEqual(len(pairs), 7)
        for rel, rec in pairs:
            self.assertEqual(hashlib.sha256((SUB / rel).read_bytes()).hexdigest(), rec,
                             f"frozen upstream hash changed for {rel}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
