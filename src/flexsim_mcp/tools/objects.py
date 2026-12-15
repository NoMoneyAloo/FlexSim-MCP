import math
from typing import Annotated

from pydantic import Field

from ..client import verify
from ..protocol import BridgeError
from ..validation import (
    Coord,
    Kind,
    Name,
    Number,
    ObjectSpec,
    check_name,
    numeric_property,
)


def position_matches(row, xyz):
    return len(row["position"]) == 3 and all(
        math.isclose(a, b, abs_tol=1e-5, rel_tol=1e-6) for a, b in zip(row["position"], xyz)
    )


def register(tool, client):
    def create(spec, default_x=0):
        xyz = [spec.x if spec.x is not None else default_x, spec.y, spec.z]
        reply = client.request(
            "create", kind=spec.object_type, name=spec.name, x=xyz[0], y=xyz[1], z=xyz[2]
        )
        verify(reply["actual_name"] == spec.name, actual=reply["actual_name"])
        row = client.object(spec.name)
        verify(row["type"] == spec.object_type and position_matches(row, xyz), actual=row)
        return row

    @tool
    def flexsim_create_object(
        object_type: Kind, name: Name, x: Coord = 0, y: Coord = 0, z: Coord = 0
    ) -> dict:
        """Create and verify a top-level object at XYZ in model length units."""
        return create(ObjectSpec(object_type=object_type, name=name, x=x, y=y, z=z))

    @tool
    def flexsim_create_objects(
        objects: Annotated[list[ObjectSpec], Field(min_length=1, max_length=32)],
    ) -> dict:
        """Create up to 32 objects. Omit x for 4-unit horizontal spacing. Non-atomic; inspect partial results."""
        names = [s.name for s in objects]
        if len(set(names)) != len(names):
            raise BridgeError("duplicate_name")
        for n in names:
            try:
                client.object(n)
            except BridgeError as exc:
                if exc.code == "not_found":
                    continue
                raise
            raise BridgeError("duplicate_name", name=n)
        created = []
        for i, spec in enumerate(objects):
            try:
                created.append(create(spec, 4 * i))
            except BridgeError as exc:
                exc.details.update(verified=[r["name"] for r in created], check=spec.name)
                raise
        return {"objects": created}

    @tool
    def flexsim_move_object(name: Name, x: Coord, y: Coord, z: Coord = 0) -> dict:
        """Move one object, keep its previous coordinates and verify the new position."""
        history = client.before("move", client.object(name))
        client.request("move", name=name, x=x, y=y, z=z)
        row = client.object(name)
        verify(position_matches(row, [x, y, z]), actual=row)
        return row | {"history": history}

    @tool
    def flexsim_rename_object(name: Name, new_name: Name) -> dict:
        """Rename an existing object to a unique name and read it back."""
        check_name(new_name)
        old = client.object(name)
        history = client.before("rename", old)
        result = client.request("rename", name=name, other=new_name)
        verify(result["actual_name"] == new_name, actual=result["actual_name"])
        row = client.object(new_name)
        verify(row["type"] == old["type"])
        return row | {"history": history}

    @tool
    def flexsim_list_properties(name: Name) -> dict:
        """List supported property keys with actual values. ArrivalStyle is read-only."""
        return client.object(name)["properties"]

    @tool
    def flexsim_get_property(name: Name, property_name: Name) -> dict:
        """Read one property. Code-valued properties may return their source string."""
        values = client.object(name)["properties"]
        if property_name not in values:
            raise ValueError("unsupported_property")
        return {"name": name, "property_name": property_name, "value": values[property_name]}

    @tool
    def flexsim_set_property(name: Name, property_name: Name, value: Number) -> dict:
        """Set and verify a numeric property e.g. ProcessTime, MaxContent or InterArrivalTime in model units."""
        row = client.object(name)
        numeric_property(row, property_name, value)
        history = client.before("property", row)
        reply = client.request("property", name=name, key=property_name, value=value)
        actual = client.object(name)["properties"][property_name]
        verify(
            isinstance(actual, (float, int)) and math.isclose(actual, value, abs_tol=1e-8),
            actual=actual,
            history=history,
        )
        return {
            "name": name,
            "property_name": property_name,
            "value": actual,
            "previous": reply["previous"],
            "history": history,
        }
