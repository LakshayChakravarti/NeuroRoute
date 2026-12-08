"""Bridge bounded synchronous execution events into a cancellable NDJSON stream."""

import asyncio
from collections.abc import Callable
from threading import Event, Thread
from uuid import UUID, uuid4

from starlette.responses import StreamingResponse

from core.events import EventEmitter, ExecutionCancelled, ExecutionEvent


TERMINALS = {"execution_completed", "execution_failed"}


def stream(work: Callable[[UUID, Callable[[ExecutionEvent], None]], None]) -> StreamingResponse:
    async def lines():
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[str | None] = asyncio.Queue()
        disconnected = Event()
        run_id = uuid4()
        sequence = 0
        terminal = False

        def send(event: ExecutionEvent) -> None:
            nonlocal sequence, terminal
            if disconnected.is_set():
                raise ExecutionCancelled()
            sequence = event.sequence
            terminal = event.type in TERMINALS
            try:
                loop.call_soon_threadsafe(queue.put_nowait, event.model_dump_json() + "\n")
            except RuntimeError as exc:
                if loop.is_closed():
                    raise ExecutionCancelled() from exc
                raise

        def produce():
            try:
                work(run_id, send)
            except ExecutionCancelled:
                return
            except Exception:
                if not terminal and not disconnected.is_set():
                    failure = EventEmitter(run_id, send)
                    failure.sequence = sequence
                    try:
                        failure.emit("execution_failed", error="Execution could not finish.")
                    except ExecutionCancelled:
                        pass
            finally:
                if not disconnected.is_set() and not loop.is_closed():
                    loop.call_soon_threadsafe(queue.put_nowait, None)

        Thread(target=produce, name="neuroroute-execution", daemon=True).start()
        try:
            while (line := await queue.get()) is not None:
                yield line
        finally:
            disconnected.set()

    return StreamingResponse(lines(), media_type="application/x-ndjson", headers={
        "Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no",
    })
