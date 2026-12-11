from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from fluxgate.balancer.circuit import CircuitBreaker
from fluxgate.config import BackendConfig


@dataclass
class BackendNode:
    config: BackendConfig
    healthy: bool = True
    active_connections: int = 0
    circuit: CircuitBreaker = field(default_factory=CircuitBreaker)

    @property
    def is_available(self) -> bool:
        return self.healthy and self.circuit.allow_request()


class NoHealthyBackendsError(Exception):
    """Calls, if every configured backend is unreachable."""

class BalancingStrategy(ABC):
    @abstractmethod
    def select(self, backends: list[BackendNode]) -> BackendNode:
        """Selects corresponding healthy backend from the list."""

class RoundRobinStrategy(BalancingStrategy):
    """Changing the healthy backends in line (1 -> 2 -> 1 -> 2...)."""
    def __init__(self) -> None:
        self._index: int = 0

    def select(self, backends: list[BackendNode]) -> BackendNode:
        healthy = [b for b in backends if b.is_available]
        if not healthy:
            raise NoHealthyBackendsError("There's no healthy backend available at this moment.")

        chosen = healthy[self._index % len(healthy)]
        self._index += 1
        return chosen

class LeastConnectionsStrategy(BalancingStrategy):
    """Chooses one healthy backend, which has the least open connections currently."""
    def select(self, backends: list[BackendNode]) -> BackendNode:
        healthy = [b for b in backends if b.is_available]
        if not healthy:
            raise NoHealthyBackendsError("There's no healthy backend available at this moment.")

        return min(healthy, key=lambda b: b.active_connections)

def create_strategy(name: str) -> BalancingStrategy:
    strategies: dict[str, type[BalancingStrategy]] = {
        "round_robin": RoundRobinStrategy,
        "least_connections": LeastConnectionsStrategy,
    }
    strategy_cls = strategies.get(name.lower())
    if not strategy_cls:
        raise ValueError(f"Unknown strategy of load balancer: {name!r}")
    return strategy_cls()