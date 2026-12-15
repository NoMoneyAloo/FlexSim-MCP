import asyncio
import time as clock
from typing import Annotated

from pydantic import Field

from ..client import verify
from ..protocol import BridgeError
from ..validation import Duration, Speed


def register(tool, client):
    def status():
        return client.request("status")

    @tool
    def flexsim_get_time() -> dict:
        """Return live model time and the conversion from model time units to seconds."""
        return status()

    @tool
    def flexsim_get_simulation_status() -> dict:
        """Read simulation state, current time, stop times and statistical time."""
        return status()

    @tool
    def flexsim_reset() -> dict:
        """Reset a stopped model. Discards the current simulation progress and counters."""
        client.request("reset")
        client.target = None
        result = status()
        verify(result["time"] == 0 and not result["running"], actual=result)
        return result

    @tool
    def flexsim_set_stop_time(time: Duration) -> dict:
        """Set and check the first stop time in absolute model units."""
        client.request("stop_time", time=time)
        result = status()
        verify(result["stop_time"] == time, actual=result)
        client.target = time
        return result

    @tool
    def flexsim_run(speed: Speed = 0) -> dict:
        """Start or resume. Zero keeps existing speed. Return immediately after checking state."""
        r = client.request("go", speed=speed)
        verify(r["running"] == 1, actual=r)
        return status()

    @tool
    def flexsim_run_until(time: Duration, speed: Speed = 0) -> dict:
        """Set an absolute stop time in model units and start asynchronously. Then wait or poll."""
        r = client.request("until", time=time, speed=speed)
        verify(r["stop_time"] == time and r["running"] == 1, actual=r)
        client.target = time
        return status()

    @tool
    def flexsim_stop() -> dict:
        """Stop and verify the run flag without resetting."""
        client.request("stop")
        r = status()
        verify(not r["running"], actual=r)
        return r

    @tool
    def flexsim_pause() -> dict:
        """Stop without resetting. Resume with flexsim_run."""
        return flexsim_stop()

    @tool
    async def flexsim_wait_until_finished(
        timeout: Annotated[float, Field(gt=0, le=3600)] = 45,
        return_on_empty: bool = False,
    ) -> dict:
        """Poll without mutating. For finite batches use return_on_empty. If the event list empties while running, call stop explicitly."""
        start = clock.monotonic()
        model_id = None
        while True:
            r = await asyncio.to_thread(status)
            if model_id and r["model_id"] != model_id:
                raise BridgeError("model_changed")
            model_id = r["model_id"]
            elapsed = clock.monotonic() - start
            if not r["running"] or (return_on_empty and r.get("pending_events") == 0):
                return r | {
                    "reason": "stopped" if not r["running"] else "empty_event_list",
                    "elapsed_seconds": elapsed,
                    "requested_time": client.target,
                    "target_reached": r["time"] >= client.target
                    if client.target
                    else None,
                }
            if elapsed >= timeout:
                raise BridgeError(
                    "wait_timeout", "模型仍在執行，未自動停止。", time=r["time"]
                )
            await asyncio.sleep(min(0.25, timeout - elapsed))
