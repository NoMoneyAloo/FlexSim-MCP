"""Update a stored parameter at time zero, then verify it with a separate read."""

from pydantic import StrictBool

from ..client import verify
from ..protocol import BridgeError
from ..validation import Name, Number

ParameterValue = Number | StrictBool


def _checked_value(parameter, value):
    kind = parameter.get("type_code")
    if kind == 4:
        if value not in (0, 1):
            raise ValueError("Boolean parameters require 0 or 1.")
        return int(value)
    if kind not in (1, 2) or not {"lower_bound", "upper_bound"} <= parameter.keys():
        raise BridgeError("unsupported_parameter")
    if isinstance(value, bool) or (kind == 2 and value != int(value)):
        raise ValueError("Expected a number matching the parameter type.")
    if not parameter["lower_bound"] <= value <= parameter["upper_bound"]:
        raise ValueError("Value outside the parameter bounds.")
    return value


def register(tool, client):
    @tool
    def flexsim_set_model_parameter(
        table: Name, name: Name, value: ParameterValue, expected_value: ParameterValue
    ) -> dict:
        """Set a unique stored number, integer or boolean at time zero. Read the expected value first. No reset or save."""
        if not client.explicit:
            raise BridgeError("connect_required")
        if client.version < 5:
            raise BridgeError("needs_new_bridge")
        target = {"name": table, "key": name, "offset": 0, "limit": 1}

        def read():
            state = client.request("inspect_parameters", **target)
            verify(state["total"] == 1 and len(state["items"]) == 1)
            row = state.pop("items")[0]
            verify(row["table"] == table and row["name"] == name)
            return state | {"parameter": row}

        before = read()
        if before["running"]:
            raise BridgeError("simulation_running")
        if before["time"] != 0:
            raise BridgeError("reset_required")
        parameter = before["parameter"]
        if parameter.get("status") != "ok" or type(parameter.get("value")) not in (
            float,
            int,
        ):
            raise BridgeError("unsupported_parameter")
        prior = _checked_value(parameter, expected_value)
        if prior != parameter["value"]:
            raise BridgeError("parameter_changed", actual=parameter)
        requested = _checked_value(parameter, value)
        history = client.before("set_model_parameter", parameter)
        try:
            reply = client.request(
                "set_model_parameter",
                **target,
                type_code=parameter["type_code"],
                expected_value=prior,
                value=requested,
            )
            after = read()
            verify(
                not after["running"]
                and after["time"] == 0
                and before["model_id"] == reply["model_id"] == after["model_id"]
                and after["parameter"] == parameter | {"value": requested},
                actual=after["parameter"],
                history=history,
            )
        except BridgeError as exc:
            exc.details.update(history=history, inspect_before_retry=True)
            raise
        return after | {"previous_value": prior, "history": history, "verified": True}
