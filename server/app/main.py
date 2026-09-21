from fastapi import FastAPI


app = FastAPI(
    title="SafeHome Backend",
    description="온디바이스 AI 안전 점검 시스템 백엔드",
    version="0.1.0",
)


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """서버 프로세스가 요청에 응답할 수 있는지 확인합니다."""
    return {"status": "ok"}

