from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.production import install_guard


def test_guard():
    app = FastAPI()
    install_guard(app)

    @app.post('/api/chat')
    def chat():
        return {'ok': True}

    with TestClient(app) as client:
        assert client.post('/api/chat', content=b'x' * 33000).status_code == 413
        for _ in range(12):
            assert client.post('/api/chat', json={}).status_code == 200
        assert client.post('/api/chat', json={}).status_code == 429
