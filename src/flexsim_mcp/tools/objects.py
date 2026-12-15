import math
from typing import Annotated

from pydantic import Field

from ..client import verify
from ..protocol import BridgeError
from ..validation import (
    BASE_KINDS,
    CLASS_PATHS,
    Coord,
    Kind,
    Name,
    Number,
    ObjectSpec,
    Offset,
    Page,
    check_name,
    numeric_property,
)

_KEY_BY_PATH = {path: key for key, path in CLASS_PATHS.items()}


def position_matches(row, xyz):
    return len(row["position"]) == 3 and all(
        math.isclose(a, b, abs_tol=1e-5, rel_tol=1e-6)
        for a, b in zip(row["position"], xyz)
    )


def register(tool, client):
    def require_library():
        if not client.version:
            raise BridgeError(
                "connect_required", "請先以 instance_id 明確選取要修改的模型。"
            )
        if client.version < 3:
            raise BridgeError("needs_new_bridge", "物件庫與新增類別需要 Bridge 3。")

    @tool
    def flexsim_list_library(
        offset: Offset = 0,
        limit: Page = 50,
        group: Annotated[str, Field(max_length=256)] = "",
    ) -> dict:
        """Page the live library, optionally by exact group. Only non-null object_type keys are creatable."""
        if client.version:
            require_library()
        page = client.request("library", offset=offset, limit=limit, group=group)
        for item in page["classes"]:
            key = _KEY_BY_PATH.get(item["path"])
            item["object_type"] = key
            item["creatable"] = key is not None
        end = offset + len(page["classes"])
        page["next_offset"] = end if end < page["total"] else None
        return page

    def create(spec, default_x=0):
        xyz = [spec.x if spec.x is not None else default_x, spec.y, spec.z]
        reply = client.request(
            "create",
            kind=spec.object_type,
            name=spec.name,
            x=xyz[0],
            y=xyz[1],
            z=xyz[2],
        )
        verify(reply["actual_name"] == spec.name, actual=reply["actual_name"])
        row = client.object(spec.name)
        expected_class = spec.object_type.rsplit("::", 1)[-1]
        verify(
            row["type"] == expected_class
            and position_matches(row, xyz)
            and (
                client.version < 3
                or row.get("class_path") == CLASS_PATHS[spec.object_type]
            ),
            actual=row,
        )
        return row

    @tool
    def flexsim_create_object(
        object_type: Kind, name: Name, x: Coord = 0, y: Coord = 0, z: Coord = 0
    ) -> dict:
        """Place a verified class at XYZ. Module keys require their prefix. Placement does not configure a network."""
        if object_type not in BASE_KINDS:
            require_library()
        return create(ObjectSpec(object_type=object_type, name=name, x=x, y=y, z=z))

    @tool
    def flexsim_create_objects(
        objects: Annotated[list[ObjectSpec], Field(min_length=1, max_length=32)],
    ) -> dict:
        """Place up to 32 objects. Default x spacing is 4 units. Specify wider gaps for racks. Non-atomic."""
        if any(spec.object_type not in BASE_KINDS for spec in objects):
            require_library()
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
                exc.details.update(
                    verified=[r["name"] for r in created], check=spec.name
                )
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
        """List property values. Use the dedicated arrival tools to change ArrivalStyle."""
        return client.object(name)["properties"]

    @tool
    def flexsim_get_property(name: Name, property_name: Name) -> dict:
        """Read one property. Code-valued properties may return their source string."""
        values = client.object(name)["properties"]
        if property_name not in values:
            raise ValueError("unsupported_property")
        return {
            "name": name,
            "property_name": property_name,
            "value": values[property_name],
        }

    @tool
    def flexsim_set_property(name: Name, property_name: Name, value: Number) -> dict:
        """Set and verify a numeric property e.g. ProcessTime, MaxContent or InterArrivalTime in model units."""
        row = client.object(name)
        numeric_property(row, property_name, value)
        history = client.before("property", row)
        reply = client.request("property", name=name, key=property_name, value=value)
        actual = client.object(name)["properties"][property_name]
        verify(
            isinstance(actual, (float, int))
            and math.isclose(actual, value, abs_tol=1e-8),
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
