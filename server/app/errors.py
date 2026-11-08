class DomainError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message
        super().__init__(message)

    def payload(self):
        return {"code": self.code, "message": self.message}


def not_found():
    return DomainError(404, "REQUEST_NOT_FOUND", "요청을 찾을 수 없습니다.")
