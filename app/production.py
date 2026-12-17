"""Single-worker demo guard; access authentication is enforced by Caddy."""
import time
from collections import deque
from fastapi.responses import JSONResponse


def install_guard(app):
    recent = deque()
    active = 0

    @app.middleware('http')
    async def guard(request, call_next):
        nonlocal active
        path = request.url.path
        if request.method in ('POST', 'PUT', 'PATCH'):
            try:
                length = int(request.headers.get('content-length', '-1'))
            except ValueError:
                length = -1
            if length < 0:
                return JSONResponse({'detail': 'Content-Length required'}, 411)
            limit = 6 * 1024 * 1024 if path == '/api/documents' else 32 * 1024
            if length > limit:
                return JSONResponse({'detail': 'Request too large'}, 413)
        if path not in ('/api/chat', '/api/retrieve') or request.method != 'POST':
            return await call_next(request)
        now = time.monotonic()
        while recent and now - recent[0] >= 60:
            recent.popleft()
        if len(recent) >= 12 or active >= 2:
            return JSONResponse({'detail': 'Demo capacity reached; retry later'}, 429, headers={'Retry-After': '60'})
        recent.append(now)
        active += 1
        try:
            return await call_next(request)
        finally:
            active -= 1
