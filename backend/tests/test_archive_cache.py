import unittest

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

from app.utils.archive_cache import ArchiveRoute


class ArchiveCacheTests(unittest.TestCase):
    def test_validate_only_after_authorization(self):
        app = FastAPI()
        router = APIRouter(prefix="/api", route_class=ArchiveRoute)

        @router.get("/docs")
        async def docs(request: Request):
            if not request.headers.get("authorization"):
                raise HTTPException(401)
            return {"visible": request.headers["authorization"]}

        app.include_router(router)
        client = TestClient(app)
        first = client.get("/api/docs", headers={"Authorization": "first"})
        self.assertEqual(first.headers["cache-control"], "private, no-cache")
        tag = first.headers["etag"]
        headers = {"If-None-Match": tag}
        self.assertEqual(client.get("/api/docs", headers=headers).status_code, 401)
        unchanged = client.get("/api/docs", headers={**headers, "Authorization": "first"})
        self.assertEqual(unchanged.status_code, 304)
        self.assertEqual(unchanged.content, b"")
        changed = client.get("/api/docs", headers={**headers, "Authorization": "second"})
        self.assertEqual(changed.status_code, 200)
        self.assertNotEqual(changed.headers["etag"], tag)
