"""P6: `SERVICE_ROLE=portfolio` serves only portfolio-api routes and skips moved services."""
import importlib
import sys
import unittest

try:
    from fastapi.testclient import TestClient
except ImportError:  # pragma: no cover
    TestClient = None

from backend.app.core.config import settings


@unittest.skipIf(TestClient is None, "fastapi.testclient unavailable")
class PortfolioRoleCase(unittest.TestCase):
    def _paths(self, role: str) -> set:
        import backend.app.main as main

        previous = settings.SERVICE_ROLE
        settings.SERVICE_ROLE = role
        try:
            module = importlib.reload(main)
            paths = set(module.app.openapi()["paths"])
            paths.add("/health")
            return paths
        finally:
            settings.SERVICE_ROLE = previous
            importlib.reload(main)

    def test_portfolio_role_mounts_only_portfolio_routes(self):
        paths = self._paths("portfolio")
        self.assertTrue(any("/portfolio/" in p for p in paths))
        self.assertTrue(any("/trades/" in p for p in paths))
        self.assertTrue(any("/auth/" in p for p in paths))
        self.assertTrue(any("/telemetry/" in p for p in paths))
        self.assertFalse(
            any(
                "/trading212/" in p
                or "/market-data/" in p
                or "/tickers/" in p
                or "/internal/" in p
                for p in paths
            ),
            f"Unexpected routes mounted in portfolio role: {sorted(paths)}",
        )
        self.assertIn("/health", paths)

    def test_portfolio_role_does_not_import_moved_services(self):
        import backend.app.main as main

        moved = (
            "backend.app.services.market_service",
            "backend.app.services.price_service",
            "backend.app.services.t212_service",
        )
        saved = {name: sys.modules.pop(name, None) for name in moved}
        previous = settings.SERVICE_ROLE
        settings.SERVICE_ROLE = "portfolio"
        try:
            importlib.reload(main)
            for name in moved:
                self.assertNotIn(name, sys.modules, f"{name} should not be imported in portfolio role")
        finally:
            settings.SERVICE_ROLE = previous
            for name, mod in saved.items():
                if mod is not None:
                    sys.modules[name] = mod
            importlib.reload(main)

    def test_monolith_still_mounts_all_routes(self):
        paths = self._paths("all")
        self.assertTrue(any("/trading212/" in p for p in paths))
        self.assertTrue(any("/market-data/" in p for p in paths))
        self.assertTrue(any("/tickers/" in p for p in paths))


if __name__ == "__main__":
    unittest.main()
