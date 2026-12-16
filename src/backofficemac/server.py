"""The OpenEnv server: one MacEnv per WebSocket session, one session at a time (one VM per server).

uv run bom serve [--host H] [--port P]   # uvicorn, by default on 127.0.0.1:8000
When a session ends, MacEnv.close masks an Episode that has not ended and deletes its VM.
"""

from openenv.core.env_server.http_server import create_app
from openenv.core.env_server.mcp_types import CallToolAction, CallToolObservation

from .env import MacEnv

app = create_app(MacEnv, CallToolAction, CallToolObservation, env_name="backofficemac")
