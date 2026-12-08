"""Single-worker live chat change notifications; HTTP remains the durable data source."""
import asyncio
import threading
from collections import defaultdict
from fastapi import WebSocket, WebSocketDisconnect, HTTPException
from starlette.concurrency import run_in_threadpool
from backend.app.auth import decode_token
from backend.app.config import get_settings
from backend.app.db import Database

_subscribers = defaultdict(set)
_guard = threading.Lock()


def publish_chat(*user_ids: str) -> None:
    with _guard:
        listeners = [listener for user_id in set(user_ids) for listener in _subscribers.get(user_id, ())]
    for loop, event in listeners:
        try:
            loop.call_soon_threadsafe(event.set)
        except RuntimeError:
            pass


def authenticated_user(token: str) -> str:
    claims = decode_token(token, get_settings())
    with Database.from_settings().connection() as connection:
        row = connection.execute("SELECT id, is_verified FROM users WHERE id = ?", (claims.get("sub"),)).fetchone()
    if not row or not row["is_verified"]:
        raise HTTPException(403, "Verification required")
    return row["id"]


async def chat_socket(socket: WebSocket):
    # Authenticate in the first frame, not in a URL that may be logged.
    await socket.accept()
    try:
        token = await asyncio.wait_for(socket.receive_text(), 5)
        user_id = await run_in_threadpool(authenticated_user, token)
    except Exception:
        try:
            await socket.close(code=1008)
        except RuntimeError:
            pass
        return
    event = asyncio.Event()
    listener = (asyncio.get_running_loop(), event)
    with _guard:
        _subscribers[user_id].add(listener)
    async def receive_until_closed():
        while True:
            await socket.receive_text()
    receiver = asyncio.create_task(receive_until_closed())
    waiter = None
    try:
        await socket.send_json({"type": "ready"})
        while True:
            waiter = asyncio.create_task(event.wait())
            done, _ = await asyncio.wait({receiver, waiter}, timeout=30, return_when=asyncio.FIRST_COMPLETED)
            if receiver in done:
                break
            if waiter in done:
                event.clear()
                await socket.send_json({"type": "chat_changed"})
            else:
                waiter.cancel()
                # Periodically check that the session is still valid.
                await run_in_threadpool(authenticated_user, token)
                await socket.send_json({"type": "heartbeat"})
    except (WebSocketDisconnect, RuntimeError, HTTPException):
        pass
    finally:
        receiver.cancel()
        if waiter is not None:
            waiter.cancel()
        await asyncio.gather(receiver, *([waiter] if waiter else []), return_exceptions=True)
        with _guard:
            _subscribers[user_id].discard(listener)
            if not _subscribers[user_id]:
                del _subscribers[user_id]
        try:
            await socket.close()
        except RuntimeError:
            pass
