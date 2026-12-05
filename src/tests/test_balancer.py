import pytest

from fluxgate.balancer.strategies import (
    BackendNode,
    LeastConnectionsStrategy,
    NoHealthyBackendsError,
    RoundRobinStrategy,
)
from fluxgate.config import BackendConfig


def make_nodes() -> list[BackendNode]:
    return [
        BackendNode(config=BackendConfig(name="b1", host="127.0.0.1", port=8001)),
        BackendNode(config=BackendConfig(name="b2", host="127.0.0.1", port=8002)),
    ]

def test_round_robin_alternates_and_skips_unhealthy():
    nodes = make_nodes()
    rr = RoundRobinStrategy()

    assert rr.select(nodes).config.name == "b1"
    assert rr.select(nodes).config.name == "b2"
    assert rr.select(nodes).config.name == "b1"

    # Simulating the fall of b2
    nodes[1].healthy = False
    assert rr.select(nodes).config.name == "b1"
    assert rr.select(nodes).config.name == "b1"

def test_least_connections_picks_busiest_least():
    nodes = make_nodes()
    nodes[0].active_connections = 5
    nodes[1].active_connections = 1

    lc = LeastConnectionsStrategy()
    assert lc.select(nodes).config.name == "b2"

def test_all_backends_down_raises():
    nodes = make_nodes()
    for n in nodes:
        n.healthy = False

    rr = RoundRobinStrategy()
    with pytest.raises(NoHealthyBackendsError):
        rr.select(nodes)