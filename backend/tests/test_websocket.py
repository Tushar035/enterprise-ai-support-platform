
import pytest

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import app


def test_websocket_rejects_missing_token():
    """
    Verify that unauthenticated clients cannot
    establish a conversation WebSocket connection.

    Expected:
        WebSocket close code 1008 (Policy Violation).
    """

    client = TestClient(app)

    # The connection should be rejected during the
    # WebSocket handshake because no JWT was supplied.
    with pytest.raises(WebSocketDisconnect) as exc_info:

        with client.websocket_connect(
            "/api/v1/ws/conversations/"
            "00000000-0000-0000-0000-000000000001"
        ):
            pass

    # Verify the server rejected the connection
    # using the expected security close code.
    assert exc_info.value.code == 1008
