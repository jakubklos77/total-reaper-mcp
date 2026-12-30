-- execute_lua: run a whole Lua script in one call and one undo step.
-- The restrictions below keep the bridge alive (no dialogs, no endless loops, no deferred code).
-- They are NOT a security sandbox: scripts are trusted as much as reaper_api calls are.

local DIALOG = "it can open a dialog, which would freeze the bridge"
local DEFER = "code must finish within the call"
local PROCESS = "it starts programs outside REAPER"
local BLOCKED = {
    MB = DIALOG, ShowMessageBox = DIALOG, GetUserInputs = DIALOG, GetUserFileNameForRead = DIALOG,
    GR_SelectColor = DIALOG, DoActionShortcutDialog = DIALOG, EditTempoTimeSigMarker = DIALOG,
    Main_SaveProject = DIALOG .. " - use project_save", Main_openProject = DIALOG,
    defer = DEFER, runloop = DEFER, atexit = DEFER,
    ExecProcess = PROCESS, CF_ShellExecute = PROCESS,
}

-- Actions named "...": open a dialog. "File: ..." actions save, open, close, render or quit,
-- and may prompt even without the dots.
local function check_action(id)
    local name = reaper.kbd_getTextFromCmd(id, reaper.SectionFromUniqueID(0)) or ""
    local lname = name:lower()
    if lname:find("...", 1, true) or (lname:find("^file:") and lname ~= "file: new project tab") then
        fail("action %s '%s' is blocked in execute_lua: %s", tostring(id), name, DIALOG)
    end
end

local SAFE_REAPER = setmetatable({}, {
    __index = function(_, k)
        local why = BLOCKED[k] or (type(k) == "string" and k:find("^JS_Dialog_") and DIALOG)
        if why then fail("reaper.%s is blocked in execute_lua: %s", k, why) end
        if k == "Main_OnCommand" or k == "Main_OnCommandEx" then
            return function(id, ...)
                check_action(id)
                return reaper[k](id, ...)
            end
        end
        return reaper[k]
    end,
    __newindex = function() fail("the reaper table is read-only in execute_lua") end,
})

local function copy(t)
    local c = {}
    for k, v in pairs(t) do c[k] = v end
    return c
end

-- Library tables are copied, so a script can't change them for the bridge itself.
local function new_env(output, clock)
    return {
        reaper = SAFE_REAPER, math = copy(math), string = copy(string), table = copy(table), utf8 = copy(utf8),
        pairs = pairs, ipairs = ipairs, next = next, select = select, type = type,
        tonumber = tonumber, tostring = tostring, setmetatable = setmetatable, getmetatable = getmetatable,
        pcall = function(...)       -- a script must not be able to swallow the time limit
            local res = table.pack(pcall(...))
            if clock.expired then error(clock.expired, 0) end
            return table.unpack(res, 1, res.n)
        end,
        error = error, assert = assert, list = list,
        print = function(...)
            local parts = table.pack(...)
            for i = 1, parts.n do parts[i] = tostring(parts[i]) end
            output[#output + 1] = table.concat(parts, "\t")
        end,
    }
end

H.execute_lua = function(p)
    if type(p.code) ~= "string" or p.code == "" then fail("code is required") end
    local output, clock = {}, {}
    local chunk, err = load(p.code, "=script", "t", new_env(output, clock))
    if not chunk then fail("Lua syntax error: %s", tostring(err)) end

    local limit = opt(p.time_limit, 10)
    local function run()
        local deadline = reaper.time_precise() + limit
        debug.sethook(function()
            if reaper.time_precise() > deadline then
                clock.expired = string.format("script stopped after %g s", limit)
                error(clock.expired, 0)
            end
        end, "", 100000)
        local res = table.pack(pcall(chunk))
        debug.sethook()
        if not res[1] then
            local msg = "Lua error: " .. tostring(res[2])
            if p.undo ~= false then msg = msg .. " (changes made before the error remain; project_undo reverts them)" end
            if #output > 0 then msg = msg .. "\nprinted:\n" .. table.concat(output, "\n") end
            error(msg, 0)
        end
        return {ret = json_array(table.move(res, 2, res.n, 1, {}), res.n - 1), output = list(output)}
    end
    if p.undo == false then return run() end
    return undoable(p.undo_label or "Lua script", run)
end
