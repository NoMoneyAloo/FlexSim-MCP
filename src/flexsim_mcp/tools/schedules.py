"""Use the Source's own ArrivalSchedule. Never install user-supplied scripts."""

import itertools
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..client import verify
from ..protocol import BridgeError
from ..validation import Name, check_name


class Arrival(BaseModel):
    model_config = ConfigDict(extra="forbid")
    time: Annotated[float, Field(strict=True, ge=0, le=1e12, allow_inf_nan=False)]
    product: Annotated[str, Field(min_length=1, max_length=48)]
    quantity: Annotated[int, Field(strict=True, ge=1, le=10000)]
    validate_product = field_validator("product")(check_name)


def build_schedule(rows):
    if any(a.time > b.time for a, b in itertools.pairwise(rows)):
        raise ValueError("Arrival times must be nondecreasing")
    if sum(r.quantity for r in rows) > 10000:
        raise ValueError("At most 10000 items per non-repeating schedule")
    return [[r.time, r.product, r.quantity] for r in rows]


def register(tool, client):
    @tool
    def flexsim_get_arrival_schedule(name: Name) -> dict:
        """Read a Source's active mode, repeat flag and native arrival rows in model time units."""
        state = client.request("get_schedule", name=check_name(name))
        return {
            "name": name,
            **{
                k: state[k] for k in ("unit", "mode", "mode_name", "repeat", "schedule")
            },
        }

    def update(name, mode, rows=None):
        before = flexsim_get_arrival_schedule(name)
        if any(len(row) != 3 for row in before["schedule"]):
            raise BridgeError("extended_schedule")
        if rows is None and mode == 2 and (before["repeat"] or not before["schedule"]):
            raise BridgeError("non_repeating_schedule_required")
        history = client.before("source_arrival", before)
        prior = [before["mode"], before["repeat"], before["schedule"]]
        if rows is not None:
            client.request("set_schedule", name=name, schedule=rows, prior=prior)
        else:
            client.request("arrival_mode", name=name, mode=mode, prior=prior)
        after = flexsim_get_arrival_schedule(name)
        verify(
            after["mode"] == mode
            and after["schedule"] == (rows if rows is not None else before["schedule"])
            and after["repeat"] == (0 if rows is not None else before["repeat"]),
            actual=after,
            history=history,
        )
        return after | {"history": history}

    @tool
    def flexsim_set_arrival_schedule(
        name: Name, rows: Annotated[list[Arrival], Field(min_length=1, max_length=100)]
    ) -> dict:
        """Replace a simple Source schedule with ordered time/product/quantity rows. Select Schedule, disable repeat and verify. Requires time zero."""
        return update(name, 2, build_schedule(rows))

    @tool
    def flexsim_set_arrival_mode(
        name: Name, mode: Literal["inter_arrival", "schedule"]
    ) -> dict:
        """Switch a Source between inter-arrival and nonrepeating schedule at time zero. Preserve and verify its table."""
        return update(name, 1 if mode == "inter_arrival" else 2)
