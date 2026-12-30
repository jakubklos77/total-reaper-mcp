"""fx_installed: multi-word search and ranking."""


def names(bridge, **kw):
    return [p["name"] for p in bridge("fx_installed", kw)["plugins"]]


def test_search(bridge):
    bridge.R.plugins = ["JS: 3-Band EQ", "VST: ReaEQ (Cockos)", "VST: ReaComp (Cockos)",
                        "VST3: ReaComp Extra (Other)", "VST: Super ReaComp (Other)", "VSTi: Synth (x86) (Acme)"]
    assert names(bridge) == bridge.R.plugins                            # no filter: REAPER's order
    assert names(bridge, filter="cockos EQ") == ["VST: ReaEQ (Cockos)"]  # any order and case
    assert names(bridge, filter="reacomp") == [
        "VST: ReaComp (Cockos)", "VST3: ReaComp Extra (Other)", "VST: Super ReaComp (Other)"]
    assert names(bridge, filter="ReaEQ (Cockos)") == ["VST: ReaEQ (Cockos)"]
    assert names(bridge, filter="100% (") == []
    r = bridge("fx_installed", {"filter": "reacomp", "limit": 1})
    assert len(r["plugins"]) == 1 and r["total_matches"] == 3 and r["total_scanned"] == 6
