import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException, Request

from app import config

with patch.object(config, "get_settings", return_value=SimpleNamespace(database_url="sqlite://")):
    from app.utils import rate_limit, security


def request(headers, peer="172.30.0.3"):
    return Request({"type": "http", "client": (peer, 1234), "headers": headers})


class SecurityTests(unittest.TestCase):
    def test_explicit_sync_secret_only(self):
        settings = SimpleNamespace(token_secret="session", sync_secret="sync")
        with patch.object(security, "get_settings", return_value=settings):
            security.require_sync_secret(request([(b"x-token-secret", b"sync")]))
            for expected, given, code in [("sync", b"session", 401), ("", b"", 404), ("session", b"session", 404)]:
                settings.sync_secret = expected
                with self.assertRaises(HTTPException) as exc:
                    security.require_sync_secret(request([(b"x-token-secret", given)]))
                self.assertEqual(exc.exception.status_code, code)

    def test_proxy_boundary(self):
        settings = SimpleNamespace(trusted_proxy_ip_list=["172.30.0.0/24"])
        with patch.object(rate_limit, "get_settings", return_value=settings):
            headers = [(b"x-forwarded-for", b"192.0.2.11")]
            self.assertEqual(rate_limit.client_ip(request(headers)), "192.0.2.11")
            self.assertEqual(rate_limit.client_ip(request(headers, "192.0.2.12")), "192.0.2.12")
