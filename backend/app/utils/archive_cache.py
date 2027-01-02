from hashlib import sha256

from fastapi import Request, Response
from fastapi.routing import APIRoute


class ArchiveRoute(APIRoute):
    """Validate the final, permission-filtered representation on every read."""

    def get_route_handler(self):
        handler = super().get_route_handler()
        if self.path not in {"/api/docs", "/api/forms", "/api/equipment", "/api/soldiers"}:
            return handler

        async def conditional_get(request: Request) -> Response:
            response = await handler(request)
            if request.method != "GET" or response.status_code != 200:
                return response
            tag = '"' + sha256(response.body).hexdigest() + '"'
            headers = {
                "Cache-Control": "private, no-cache",
                "Vary": "Cookie, Authorization",
                "ETag": "W/" + tag,
            }
            validators = request.headers.get("if-none-match", "").split(",")
            if any(value.strip().removeprefix("W/") in {"*", tag} for value in validators):
                return Response(status_code=304, headers=headers)
            response.headers.update(headers)
            return response

        return conditional_get
