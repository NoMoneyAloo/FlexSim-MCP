from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Name = Annotated[str, Field(min_length=1, max_length=128)]
Page = Annotated[int, Field(ge=1, le=100)]
Offset = Annotated[int, Field(ge=0)]
# Exact Object.create keys and library groups from the 2027.0.4 runtime probes.
# A short class name alone is ambiguous, e.g. two groups contain Conveyor.
BASE_KINDS = ("Source", "Queue", "Processor", "Sink")
_GROUPS = {
    "fixedresources/": (
        *BASE_KINDS,
        "Combiner",
        "Separator",
        "MultiProcessor",
        "BasicFR",
        "BasicConveyor",
        "MergeSort",
    ),
    "taskexecuters/": (
        "Dispatcher",
        "TaskExecuter",
        "Operator",
        "Transporter",
        "Elevator",
        "Robot",
        "Crane",
        "ASRSvehicle",
        "BasicTE",
    ),
    "travelnetworks/": ("NetworkNode", "TrafficControl"),
    "": ("VisualTool", "Container", "Light"),
    "warehousing/": (
        "Rack",
        "GravityFlowRack",
        "PushBackRack",
        "DriveInRack",
        "FloorStorage",
    ),
    "conveyor/": (
        "Conveyor::StraightConveyor",
        "Conveyor::CurvedConveyor",
        "Conveyor::StraightMassFlowConveyor",
        "Conveyor::CurvedMassFlowConveyor",
        "Conveyor::Motor",
        "Conveyor::MergeController",
    ),
    "AGV/": (
        "AGV::StraightPath",
        "AGV::CurvedPath",
        "AGV::ControlPoint",
        "AGV::ControlArea",
    ),
}
CLASS_PATHS = {
    key: f"MAIN:/project/library/{group}{key.rsplit('::', 1)[-1]}"
    for group, keys in _GROUPS.items()
    for key in keys
}
Kind = Literal[*CLASS_PATHS]
Coord = Annotated[float, Field(allow_inf_nan=False, ge=-1000000, le=1000000)]
Number = Annotated[float, Field(allow_inf_nan=False, strict=True)]
Duration = Annotated[float, Field(gt=0, le=1e12, allow_inf_nan=False)]
Speed = Annotated[float, Field(ge=0, le=1e9, allow_inf_nan=False)]


def check_name(value):
    if (
        not value
        or value != value.strip()
        or value in {"Tools", "FlexsimModelFloor", ".", ".."}
        or any(c in '/\\:?>*"<>|[]' or ord(c) < 32 for c in value)
    ):
        raise ValueError(f"Invalid, reserved or non-literal name: {value!r}")
    return value


class ObjectSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    object_type: Kind
    name: Name
    x: Coord | None = None
    y: Coord = 0
    z: Coord = 0
    validate_name = field_validator("name")(check_name)


def numeric_property(row, name, value):
    if name not in row["properties"] or name == "ArrivalStyle":
        raise ValueError(f"Unsupported property {name} on {row['type']}")
    if value < 0 or (name == "InterArrivalTime" and value == 0):
        raise ValueError(
            "Intervals must be positive; processing and setup times must be nonnegative."
        )
    if name == "MaxContent" and (
        value < 1 or value > 2147483647 or int(value) != value
    ):
        raise ValueError("Capacity must be a positive integer.")
    if name in ("TimeZeroArrival", "UseTransport") and value not in (0, 1):
        raise ValueError("Expected 0 or 1")
    if name == "SendToPort" and (int(value) != value or value > len(row["outputs"])):
        raise ValueError("Use 0 or a connected output port rank.")
