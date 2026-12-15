from typing import Annotated

from pydantic import Field

from ..client import verify
from ..protocol import BridgeError
from ..validation import Name, Number, check_name

Scalar = Number | Annotated[str, Field(max_length=2048)]


def register(tool, client):
    def change(op, name, label, value=None):
        check_name(label)
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("Embedded NUL is not supported")
        history = client.before(op, client.object(name))
        client.request(op, name=name, key=label, value=value)
        labels = client.object(name)["labels"]
        verify(
            (label not in labels) if op == "del_label" else labels.get(label) == value, history=history
        )
        return {"name": name, "label": label, "value": labels.get(label), "history": history}

    @tool
    def flexsim_get_labels(name: Name) -> dict:
        """Read labels. Complex values are reported as null."""
        return {"name": name, "labels": client.object(name)["labels"]}

    @tool
    def flexsim_get_label(name: Name, label: Name) -> dict:
        """Read one label by literal key."""
        labels = client.object(name)["labels"]
        if label not in labels:
            raise BridgeError("label_not_found")
        return {"name": name, "label": label, "value": labels[label]}

    @tool
    def flexsim_create_label(name: Name, label: Name, value: Scalar) -> dict:
        """Create and verify a new scalar label on a fixed resource."""
        return change("new_label", name, label, value)

    @tool
    def flexsim_set_label(name: Name, label: Name, value: Scalar) -> dict:
        """Update and verify an existing scalar label."""
        return change("set_label", name, label, value)

    @tool
    def flexsim_delete_label(name: Name, label: Name) -> dict:
        """Remove a named scalar label after recording its previous value."""
        return change("del_label", name, label)
