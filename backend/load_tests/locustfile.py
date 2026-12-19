"""Load test authenticated WebSocket sessions.

Required environment variables:
  API_BASE=http://localhost:8000
  EMAIL=load-user@example.com
  PASSWORD=your-password
  TENANT_ID=UUID
  CONVERSATION_ID=UUID

Run: locust -f load_tests/locustfile.py
"""
import json
import os
import time
from locust import User, task, between, events
from websocket import create_connection, WebSocketTimeoutException
import requests

API_BASE = os.getenv("API_BASE", "http://localhost:8000")
EMAIL = os.environ.get("EMAIL", "")
PASSWORD = os.environ.get("PASSWORD", "")
TENANT_ID = os.environ.get("TENANT_ID", "")
CONVERSATION_ID = os.environ.get("CONVERSATION_ID", "")


class ConversationSocketUser(User):
    wait_time = between(1, 3)

    def on_start(self):
        started = time.perf_counter()
        try:
            response = requests.post(
                f"{API_BASE}/api/v1/auth/login",
                json={"email": EMAIL, "password": PASSWORD, "tenant_id": TENANT_ID},
                timeout=10,
            )
            response.raise_for_status()
            token = response.json().get("access_token")
            ticket_response = requests.post(
                f"{API_BASE}/api/v1/ws-ticket",
                headers={"Authorization": f"Bearer {token}"},
                timeout=10,
            )
            ticket_response.raise_for_status()
            ticket = ticket_response.json()["ticket"]
            ws_url = API_BASE.replace("http://", "ws://").replace("https://", "wss://")
            self.ws = create_connection(
                f"{ws_url}/api/v1/ws/conversations/{CONVERSATION_ID}?ticket={ticket}",
                timeout=10,
            )
            self.ws.recv()  # connection_ready
            events.request.fire(request_type="WEBSOCKET", name="connect", response_time=(time.perf_counter()-started)*1000, response_length=0, exception=None)
        except Exception as exc:
            events.request.fire(request_type="WEBSOCKET", name="connect", response_time=(time.perf_counter()-started)*1000, response_length=0, exception=exc)
            self.environment.runner.quit()

    @task
    def heartbeat(self):
        started = time.perf_counter()
        try:
            self.ws.send(json.dumps({"type": "ping"}))
            response = self.ws.recv()
            if json.loads(response).get("type") != "pong":
                raise RuntimeError("Unexpected heartbeat response")
            events.request.fire(request_type="WEBSOCKET", name="heartbeat", response_time=(time.perf_counter()-started)*1000, response_length=len(response), exception=None)
        except Exception as exc:
            events.request.fire(request_type="WEBSOCKET", name="heartbeat", response_time=(time.perf_counter()-started)*1000, response_length=0, exception=exc)
            self.stop()

    def on_stop(self):
        try:
            self.ws.close()
        except Exception:
            pass
