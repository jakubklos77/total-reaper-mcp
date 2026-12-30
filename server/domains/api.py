"""Generic ReaScript passthrough for anything the domain tools don't cover."""
from typing import Annotated, Any, List, Optional

from pydantic import Field

from ..bridge import call_timeout
from ..core import destructive, rcall, read


@destructive
async def reaper_api(
    func: Annotated[str, Field(description="ReaScript function name without 'reaper.', e.g. 'CountTracks', 'GetMediaTrackInfo_Value'")],
    args: Annotated[Optional[List[Any]], Field(description="Positional arguments. Use 0 for the current project. Pointers returned by earlier calls ({\"__ptr\": ...}) can be passed back.")] = None,
) -> dict:
    """Call any ReaScript API function directly (the long tail not covered by the domain tools).

    Returns {"ret": [all return values]}. Objects (tracks, items, takes, envelopes...) come back as
    handles {"__ptr": "..."} that stay valid while the object exists. Prefer domain tools when one
    fits: they validate input, resolve objects by index/name and make one undo step.
    """
    return await rcall("reaper_api", func=func, args=args or [])


@destructive
async def execute_lua(
    code: Annotated[str, Field(description="Lua 5.4 source. `return` values to get them back; print() is captured.")],
    undo_label: Annotated[Optional[str], Field(description="Name of the undo step")] = None,
    undo: Annotated[bool, Field(description="Set false for scripts that only read, so no undo step is added")] = True,
) -> dict:
    """Run a whole ReaScript Lua script inside REAPER in one call and one undo step.

    Use it for loops or many API calls that would otherwise need many round trips; prefer domain
    tools when one fits. Returns {"ret": [all return values], "output": [printed lines]}. Tables become
    JSON (wrap a possibly empty array in list(t)), objects become handles as in reaper_api.
    Available: reaper, math, string, table, utf8 and basic functions; no os, io, require, gfx or defer.
    Calls that open dialogs are blocked and long-running Lua code is stopped. After an error, changes already
    made remain (project_undo reverts them). Not a security sandbox: only run code you trust.
    """
    # stop the script before the client gives up waiting for the answer
    return await rcall("execute_lua", code=code, undo_label=undo_label, undo=undo, time_limit=call_timeout() * 2 / 3)


@read
async def ping() -> dict:
    """Check the connection to REAPER; returns the REAPER version and bridge protocol version."""
    return await rcall("ping")
