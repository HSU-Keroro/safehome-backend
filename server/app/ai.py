import asyncio

import httpx
from pydantic import ValidationError

from .errors import DomainError
from .schemas import InterpretInput, InterpretOutput


class AIClient:
    def __init__(self, settings):
        self.settings = settings
        self.client = httpx.AsyncClient(timeout=settings.model_timeout, trust_env=False,
                                        follow_redirects=False)

    async def interpret(self, request: InterpretInput):
        if not self.settings.ai_url:
            raise DomainError(503, "MODEL_UNAVAILABLE", "AI 모델이 준비되지 않았습니다.")
        try:
            async with asyncio.timeout(self.settings.model_timeout):
                response = await self.client.post(self.settings.ai_url, json=request.model_dump())
        except (httpx.TimeoutException, TimeoutError):
            raise DomainError(504, "MODEL_TIMEOUT", "AI 응답 시간이 초과되었습니다.") from None
        except httpx.HTTPError:
            raise DomainError(503, "MODEL_UNAVAILABLE", "AI 모델이 준비되지 않았습니다.") from None
        if response.status_code == 504:
            raise DomainError(504, "MODEL_TIMEOUT", "AI 응답 시간이 초과되었습니다.")
        if response.status_code == 503:
            raise DomainError(503, "MODEL_UNAVAILABLE", "AI 모델이 준비되지 않았습니다.")
        try:
            if response.status_code != 200:
                raise ValueError("unexpected status")
            result = InterpretOutput.model_validate(response.json())
            if result.request_id != request.request_id:
                raise ValueError("request_id mismatch")
            return result.intent_json
        except (ValueError, ValidationError):
            raise DomainError(502, "MODEL_OUTPUT_INVALID", "AI 응답 형식이 올바르지 않습니다.") from None

    async def close(self):
        await self.client.aclose()
