from typing import Any


def ok_response(message: str, data: Any = None, meta: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "success": True,
        "message": message,
        "data": data if data is not None else {},
        "meta": meta or {},
    }
