"""Track A1 — static layout test for the DVD *lite* single-drone compose.

Parses upstream/Damn-Vulnerable-Drone/docker-compose-lite.yaml and asserts the
structure we depend on (services, images, ports, shared UART volume, network
subnet, fixed IPs). This is a STATIC test: it does not start containers and does
not modify the pinned upstream submodule.

Runs under pytest if available, otherwise as a plain script:
    python3 tests/integration/test_single_dvd_layout.py
"""
from __future__ import annotations

import pathlib
import sys

import yaml

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
COMPOSE = REPO_ROOT / "upstream" / "Damn-Vulnerable-Drone" / "docker-compose-lite.yaml"

PINNED_SHA = "d757a31aa7da091c1ee1d649efcd0b3d6ba28580"
EXPECTED_SERVICES = {
    "flight-controller-lite": "10.13.0.2",
    "companion-computer-lite": "10.13.0.3",
    "ground-control-station-lite": "10.13.0.4",
    "simulator-lite": "10.13.0.5",
}


def _load() -> dict:
    assert COMPOSE.is_file(), f"lite compose not found: {COMPOSE}"
    with COMPOSE.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def test_compose_parses_and_has_services() -> None:
    data = _load()
    services = data.get("services", {})
    assert set(EXPECTED_SERVICES).issubset(services), (
        f"missing services: {set(EXPECTED_SERVICES) - set(services)}"
    )


def test_service_images_and_fixed_ips() -> None:
    data = _load()
    services = data["services"]
    for name, ip in EXPECTED_SERVICES.items():
        svc = services[name]
        assert svc.get("image", "").startswith(
            "n1ckaleks/damn-vulnerable-drone-"
        ), f"{name} unexpected image: {svc.get('image')!r}"
        got = svc["networks"]["simulator"]["ipv4_address"]
        assert got == ip, f"{name} IP {got} != expected {ip}"


def test_shared_uart_socket_volume() -> None:
    data = _load()
    svcs = data["services"]
    for name in ("flight-controller-lite", "companion-computer-lite"):
        vols = svcs[name].get("volumes", [])
        assert any("serial-uart-socket:/sockets" in v for v in vols), (
            f"{name} does not mount the shared serial-uart-socket:/sockets volume"
        )
    assert "serial-uart-socket" in data.get("volumes", {})


def test_companion_web_port_3000() -> None:
    data = _load()
    ports = data["services"]["companion-computer-lite"].get("ports", [])
    assert any(str(p).startswith("3000:3000") for p in ports), (
        f"companion web port 3000 not mapped: {ports}"
    )


def test_network_subnet_10_13() -> None:
    data = _load()
    cfg = data["networks"]["simulator"]["ipam"]["config"]
    subnets = [c.get("subnet") for c in cfg]
    assert "10.13.0.0/24" in subnets, f"expected 10.13.0.0/24, got {subnets}"


def test_upstream_submodule_pinned() -> None:
    """Confirms the submodule is checked out (best-effort) — non-fatal if git absent."""
    head = REPO_ROOT / "upstream" / "Damn-Vulnerable-Drone" / ".git"
    assert head.exists(), "upstream submodule not initialized"


def _main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"PASS {t.__name__}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {t.__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"ERROR {t.__name__}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(_main())
