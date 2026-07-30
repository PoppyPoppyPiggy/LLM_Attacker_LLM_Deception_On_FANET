"""Contract tests for the frozen message/result models (skeleton phase)."""

from __future__ import annotations

from fanet_honeydrone.models import (
    Action,
    AttackerObservation,
    DeliveryStatus,
    LureState,
    NetworkDeliveryResult,
    ServiceExecutionResult,
    ServiceRequest,
    ServiceResponse,
)


def test_action_set_is_exactly_the_four_registered() -> None:
    assert {a.value for a in Action} == {
        "status",
        "read_artifact",
        "access_protected_resource",
        "wait",
    }


def test_lure_states_are_l0_l1_l2() -> None:
    assert [s.name for s in LureState] == [
        "L0_SURFACE",
        "L1_BREADCRUMB",
        "L2_DECOY_GOAL",
    ]


def test_service_request_carries_sim_time_and_is_frozen() -> None:
    req = ServiceRequest(
        request_id="r1",
        source="ATT",
        destination="HD1",
        service="artifact",
        action=Action.READ_ARTIFACT,
        parameters={"artifact_id": "a1"},
        created_sim_time=12.5,
    )
    assert req.created_sim_time == 12.5
    assert req.action is Action.READ_ARTIFACT
    try:
        req.destination = "MD1"  # type: ignore[misc]
        raise AssertionError("ServiceRequest must be immutable")
    except AttributeError:
        pass


def test_network_and_service_results_are_separable() -> None:
    """A delivered response can still carry an un-executed service, and a lost
    response must remain distinguishable from a service failure."""
    net = NetworkDeliveryResult(status=DeliveryStatus.LOST, reason="partition")
    svc = ServiceExecutionResult(executed=False, service="artifact", action=Action.STATUS)
    resp = ServiceResponse(
        request_id="r2",
        request_delivered=True,
        service_executed=True,
        response_delivered=False,
        network_result=net,
        service_result=svc,
    )
    # response lost even though request was delivered and service executed
    assert resp.request_delivered and resp.service_executed
    assert not resp.response_delivered
    assert resp.network_result.status is DeliveryStatus.LOST


def test_observation_defaults_to_timeout_when_nothing_returns() -> None:
    obs = AttackerObservation(request_id="r3", saw_response=False)
    assert obs.network_status is DeliveryStatus.TIMEOUT
    assert obs.observed_payload == {}
