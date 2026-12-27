"""The only managed AssignLabels shape is one literal numeric Token label."""

from typing import Annotated

from pydantic import AfterValidator, Field, TypeAdapter, ValidationError

from ..protocol import BridgeError

# FlexSim 2027 Help, FlexScriptAPIReference/ProcessFlow/Token.xml.
# Keep these case-insensitive exclusions in sync with the Bridge.
TOKEN_MEMBERS = frozenset(
    [
        "activity",
        "childrank",
        "children",
        "entrytime",
        "id",
        "instance",
        "labels",
        "labelproperties",
        "parent",
        "processflow",
        "name",
        "stopcount",
        "color",
        "release",
        "setcolor",
        "setshape",
        "stop",
        "resume",
        "byid",
        "create",
    ]
)


def _literal_name(name: str) -> str:
    if name.lower() in TOKEN_MEMBERS:
        raise ValueError("A Token label cannot shadow a built-in property or method.")
    return name


LabelName = Annotated[
    str,
    Field(strict=True, pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,63}$"),
    AfterValidator(_literal_name),
]
LabelValue = Annotated[
    float, Field(strict=True, ge=-1e12, le=1e12, allow_inf_nan=False)
]
_PAIR = TypeAdapter(tuple[LabelName, LabelValue])


def managed_assignment(node):
    # Validate the Bridge's independently read fields as strictly as the inputs.
    marker = node.get("label_managed")
    if type(marker) not in (int, float) or marker != 1:
        return False
    try:
        _PAIR.validate_python((node.get("label_name"), node.get("label_value")))
    except ValidationError:
        return False
    return True


def guard_assignment(node, bridge_version):
    if node["type"] == "AssignLabels":
        if bridge_version < 9:
            raise BridgeError("needs_new_bridge")
        if not managed_assignment(node):
            raise BridgeError("unsupported_activity")
