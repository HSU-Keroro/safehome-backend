import asyncio
import hmac
import re
from contextlib import asynccontextmanager
from typing import Literal

import anyio
from fastapi import Depends, FastAPI, Header, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer
from starlette.exceptions import HTTPException

from .config import Settings
from .errors import DomainError
from .schemas import (Accepted, ConfirmationInput, ConfirmationResult, Devices, ErrorResponse,
                      RequestInput, RequestResult, RoutineResult)
from .service import Service


def check_access(settings, headers, host):
    if settings.api_token:
        if not hmac.compare_digest(headers.get("authorization", "").encode(), f"Bearer {settings.api_token}".encode()):
            raise DomainError(401, "UNAUTHORIZED", "인증 정보를 확인해 주세요.")
    elif host not in {"127.0.0.1", "::1", "localhost", "testclient"}:
        raise DomainError(403, "AUTH_REQUIRED", "외부 연결에는 서버 접근 토큰 설정이 필요합니다.")
    scope = headers.get("x-safehome-session", "local")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", scope):
        raise DomainError(422, "INVALID_INPUT", "세션 식별자가 올바르지 않습니다.")
    return scope


def create_app(settings=None, *, ai=None, driver=None):
    config = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app):
        service = Service(config, ai=ai, driver=driver)
        app.state.service = service
        await service.start()
        try:
            yield
        finally:
            await service.close()

    app = FastAPI(title="SafeHome Backend", version="0.2.0", lifespan=lifespan,
                  responses={code: {"model": ErrorResponse} for code in (400, 401, 403, 404, 409, 422, 500)},
                  description="온디바이스 AI 안전 점검 시스템 백엔드")
    bearer = HTTPBearer(auto_error=False)

    @app.exception_handler(DomainError)
    async def domain_error(request, error):
        return JSONResponse(status_code=error.status, content={"error": error.payload()})

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request, error):
        if any(item["type"] == "json_invalid" for item in error.errors()):
            return JSONResponse(status_code=400, content={"error": {
                "code": "INVALID_JSON", "message": "JSON 형식이 올바르지 않습니다."}})
        message = "요청 값이 올바르지 않습니다."
        if request.url.path.endswith("/confirmation"):
            message = "승인 또는 취소를 선택해 주세요."
        elif request.url.path == "/api/v1/routines/latest":
            message = "조회할 루틴 종류가 올바르지 않습니다."
        return JSONResponse(status_code=422, content={"error": {"code": "INVALID_INPUT", "message": message}})

    @app.exception_handler(HTTPException)
    async def http_error(request, error):
        code = "NOT_FOUND" if error.status_code == 404 else "METHOD_NOT_ALLOWED" if error.status_code == 405 else "HTTP_ERROR"
        return JSONResponse(status_code=error.status_code, content={"error": {
            "code": code, "message": "요청 경로나 방식을 확인해 주세요."}}, headers=error.headers)

    @app.exception_handler(Exception)
    async def unexpected_error(request, error):
        return JSONResponse(status_code=500, content={"error": {
            "code": "INTERNAL_ERROR", "message": "요청 처리 중 오류가 발생했습니다."}})

    async def session(request: Request, x_safehome_session: str | None = Header(default=None),
                      authorization=Depends(bearer)):
        return check_access(config, request.headers, request.client.host if request.client else None)

    def service(request: Request):
        return request.app.state.service

    from . import preferences
    preferences.register(app, session, service)
    from . import input_lease
    input_lease.register(app, session)

    from . import voice as voice_routes
    voice_routes.register(app, config, session, service)  # 앱 녹음 → STT, 요청 결과 → 음성

    @app.get("/health", tags=["system"])
    async def health_check() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/v1/requests", status_code=202, response_model=Accepted, tags=["requests"])
    async def accept_request(body: RequestInput, scope=Depends(session), svc=Depends(service),
                             idempotency_key: str | None = Header(default=None, max_length=128, min_length=1)):
        request_id = await svc.accept(body, scope, idempotency_key)
        return {"request_id": request_id, "status": "accepted"}

    @app.get("/api/v1/requests/pending", tags=["requests"])
    async def pending_requests(scope=Depends(session), svc=Depends(service)) -> dict[str, list[RequestResult]]:
        return {"requests": await svc.pending(scope)}

    @app.get("/api/v1/requests/{request_id}", response_model=RequestResult, tags=["requests"])
    async def request_result(request_id: str, scope=Depends(session), svc=Depends(service)):
        return await svc.result(request_id, scope)

    @app.post("/api/v1/requests/{request_id}/confirmation", status_code=202,
              response_model=ConfirmationResult, tags=["requests"], responses={200: {"model": ConfirmationResult}})
    async def confirm_request(request_id: str, body: ConfirmationInput,
                              scope=Depends(session), svc=Depends(service)):
        result = await svc.confirm(request_id, scope, body.decision)
        return JSONResponse(status_code=200 if body.decision == "cancel" else 202, content=result)

    @app.get("/api/v1/devices", response_model=Devices, tags=["devices"])
    async def devices(scope=Depends(session), svc=Depends(service)):
        return await svc.devices()

    @app.get("/api/v1/routines/latest", response_model=RoutineResult, tags=["routines"])
    async def latest(type: Literal["leave_home", "sleep"] | None = None,
                     scope=Depends(session), svc=Depends(service)):
        return await svc.latest(scope, type)

    @app.websocket("/api/v1/events")
    async def events(websocket: WebSocket):
        try:
            scope = check_access(config, websocket.headers,
                                 websocket.client.host if websocket.client else None)
        except DomainError:
            await websocket.close(code=1008)
            return
        await websocket.accept()
        svc = websocket.app.state.service

        async def sender(queue):
            while True:
                event = await queue.get()
                if event is None:
                    await websocket.close(code=1011)
                    return
                await websocket.send_json(event)

        async def receiver():
            while True:
                message = await websocket.receive()
                if message["type"] == "websocket.disconnect":
                    return
                await websocket.close(code=1008)
                return

        with svc.events.subscribe(scope) as queue:
            tasks = {asyncio.create_task(sender(queue)), asyncio.create_task(receiver())}
            try:
                done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    task.result()
            except WebSocketDisconnect:
                pass
            except asyncio.CancelledError:
                pass
            except Exception:
                await websocket.close(code=1011)
            finally:
                for task in tasks:
                    task.cancel()
                with anyio.CancelScope(shield=True):
                    await asyncio.gather(*tasks, return_exceptions=True)

    return app


app = create_app()

