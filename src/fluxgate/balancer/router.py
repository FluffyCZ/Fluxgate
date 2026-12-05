from fluxgate.config import RouteConfig


class RouteNotFoundError(Exception):
    """Calls if incoming path is not responding any defined route"""

class PathRouter:
    """Points the L7 requests to the destinated pools depending on the longest prefix match"""

    def __init__(self, routes: tuple[RouteConfig, ...]) -> None:
        self._routes = sorted(routes, key=lambda r: len(r.prefix), reverse=True)

    def resolve(self, path: str) -> tuple[str, str]:
        """
        Finds the corresponding route for destinated path.
        Returns (destinated_pool, edited_path)
        """
        # Query parameters (?id=123)
        clean_path, sep, query = path.partition("?")

        for route in self._routes:
            prefix = route.prefix.rstrip("/") or "/"

            if prefix == "/":
                matched = clean_path.startswith("/")
            else:
                matched = clean_path == prefix or clean_path.startswith(f"{prefix}/")

            if matched:
                rewritten = clean_path
                if route.strip_prefix and prefix != "/":
                    rewritten = clean_path[len(prefix) :] or "/"

                final_path = f"{rewritten}{sep}{query}" if sep else rewritten
                return route.pool, final_path

        raise RouteNotFoundError(f"Not a single path exists in path: {path!r}") 