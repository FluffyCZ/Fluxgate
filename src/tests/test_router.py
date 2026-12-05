import pytest

from fluxgate.balancer.router import PathRouter, RouteNotFoundError
from fluxgate.config import RouteConfig


def test_longest_prefix_match_and_strip():
    router = PathRouter(
        (
            RouteConfig(prefix="/", pool="web", strip_prefix=False),
            RouteConfig(prefix="/api", pool="api_v1", strip_prefix=True),
            RouteConfig(prefix="/api/v2", pool="api_v2", strip_prefix=True),
        )
    )

    assert router.resolve("/index.html") == ("web", "/index.html")
    assert router.resolve("/api/users?activate=1") == ("api_v1", "/users?activate=1")
    assert router.resolve("/api/v2/items") == ("api_v2", "/items")
    # /apiv2 cannot fall under /api
    assert router.resolve("/apiv2/items") == ("web", "/apiv2/items")

def test_unmatched_route_raises():
    router = PathRouter((RouteConfig(prefix="/api", pool="api"),))
    with pytest.raises(RouteNotFoundError):
        router.resolve("/other")