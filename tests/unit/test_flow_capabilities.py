"""Advertise only graph operations implemented in the bound Bridge generation."""

from unittest.mock import Mock

import pytest

from flexsim_mcp.client import V5_WRITE, V6_WRITE, V7_WRITE
from flexsim_mcp.launcher import bridge_source
from flexsim_mcp.tools import system
from flexsim_mcp.tools.flow_labels import TOKEN_MEMBERS


@pytest.mark.parametrize("version", [None, 4, 5, 6, 7, 8, 9, 10, 11])
def test_advertised_graph_support(version):
    client = Mock(info=bool(version))
    client.request.return_value = {"bridge_version": version}
    tools = {}

    def register(fn):
        tools[fn.__name__] = fn

    system.register(register, client)
    caps = tools["flexsim_get_capabilities"]()
    level = version or 0
    assert caps["server_build"] == "0.4.0"
    assert caps["layout"] == caps["guideways"] == (level >= 10)
    assert caps["rack_dimensions"] == (level >= 11)
    assert caps["flow_graph"] == (level >= 7)
    assert caps["flow_build"] == (level >= 6)
    expected = set()
    if level >= 5:
        expected.update(V5_WRITE)
    if level >= 6:
        expected.update(V6_WRITE)
    if level >= 7:
        expected.update(V7_WRITE)
        assert "Decide" in caps["flow_activity_types"]
        assert "General" in caps["resource_edit_limits"]["flow_creation"]
    else:
        assert "Decide" not in caps["flow_activity_types"]
    assert caps["script_edit"] == (level >= 8)
    assert ("CustomCode" in caps["flow_activity_types"]) == (level >= 8)
    assert ("trigger_edit" in caps["unsupported"]) == (level < 8)
    assert caps["flow_assign_labels"] == (level >= 9)
    assert caps["flow_label_decision"] == (level >= 9)
    branch = caps["resource_edit_limits"].get("flow_branch") or ""
    assert ("equality" in branch) == (level >= 9)
    assert ("AssignLabels" in caps["flow_activity_types"]) == (level >= 9)
    assert bool(caps["resource_edit_limits"].get("flow_assign_labels")) == (level >= 9)
    assert caps["resource_edits"] == sorted(expected)


def test_worker_contains_graph_handlers():
    worker = bridge_source("worker.fs")
    assert "// @flow_links" not in worker
    assert "// @flow_labels" not in worker
    assert 'result["bridge_build"]="0.4.0"' in worker
    assert 'result["bridge_version"]=11' in worker
    assert '"AssignLabels"' in worker
    assert '"label_managed"' in worker
    assert '"decision_label"' in worker and '"decision_value"' in worker
    assert all(f"|{member}|" in worker for member in TOKEN_MEMBERS)
    for op in V7_WRITE:
        assert f'op=="{op}"' in worker
    assert 'err="flow_cycle"' in worker
    assert 'function_s(graph,"attachObject",graph)' in worker
