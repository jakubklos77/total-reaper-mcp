"""execute_lua: results, undo, and the guards that keep the bridge alive."""
import pytest


def run(bridge, code, **kw):
    return bridge("execute_lua", {"code": code, **kw})


def test_returns_values_output_and_one_undo_step(bridge):
    r = run(bridge, 'print("n", 2); return 1, nil, {a = {1, 2}}, list({})', undo_label="My edit")
    assert r["ret"] == [1, None, {"a": [1, 2]}, []] and r["output"] == ["n\t2"]
    assert bridge.R.undo == ["MCP: My edit"]
    assert run(bridge, "local x = 1")["ret"] == []


def test_undo_false_adds_no_undo_step(bridge):
    assert run(bridge, "return reaper.CountTracks(0)", undo=False)["ret"] == [2]
    assert bridge.R.undo == []


def test_objects_come_back_as_usable_handles(bridge):
    tr = run(bridge, "return reaper.GetTrack(0, 1)")["ret"][0]
    r = bridge("reaper_api", {"func": "GetTrackStateChunk", "args": [tr, "", False]})
    assert r["ret"][1] == "<TRACK\nNAME Bass\n>"


def test_syntax_and_runtime_errors(bridge):
    r = run(bridge, "x = = 1")
    assert not r["ok"] and "syntax error" in r["error"] and bridge.R.undo == []
    r = run(bridge, 'print("before")\nerror("boom")')
    assert not r["ok"] and "script:2: boom" in r["error"] and "before" in r["error"]
    assert "project_undo" in r["error"] and len(bridge.R.undo) == 1
    assert not run(bridge, "")["ok"]


@pytest.mark.parametrize("call", [
    'MB("a", "b", 0)', "GetUserInputs()", "JS_Dialog_BrowseForFolder()", "defer(print)", 'ExecProcess("ls", 0)',
    'Main_openProject("x")', "Main_SaveProject(0, false)", "Main_OnCommand(40022, 0)", "Main_OnCommand(40026, 0)"])
def test_blocked_calls(bridge, call):
    r = run(bridge, "reaper." + call)
    assert not r["ok"] and "blocked in execute_lua" in r["error"]
    assert bridge.R.ran == []


def test_harmless_actions_run(bridge):
    assert run(bridge, "reaper.Main_OnCommand(40044, 0); reaper.Main_OnCommand(40859, 0)")["ok"]
    assert bridge.R.ran == [40044, 40859]


@pytest.mark.parametrize("code", ["while true do end", "while true do pcall(function() while true do end end) end"])
def test_endless_loop_is_stopped_and_bridge_survives(bridge, code):
    bridge.R.time_step = 1.0
    r = run(bridge, code, time_limit=5)
    assert not r["ok"] and "stopped after 5 s" in r["error"]
    # the limit must not leak into later calls
    assert bridge("ping")["ok"]
    bridge.R.time_step = 0.0
    assert run(bridge, "local n = 0; for i = 1, 1000000 do n = n + 1 end; return n")["ret"] == [1000000]


def test_cyclic_result_is_an_error_and_bridge_survives(bridge):
    r = run(bridge, "local t = {}; t.t = t; return t")
    assert not r["ok"] and "JSON" in r["error"]
    assert bridge("ping")["ok"]


def test_scripts_cannot_change_the_bridge(bridge):
    assert run(bridge, "string.format = nil; table.concat = nil; H = nil; x = 1")["ok"]
    assert run(bridge, "return x, H")["ret"] == [None, None]
    assert not run(bridge, "reaper.CountTracks = nil")["ok"]
    assert run(bridge, "return os, io, require, debug")["ret"] == [None] * 4
