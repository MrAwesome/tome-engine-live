-- Format recorder and sentinel span probe for the talent scaling extractor.
--
-- The engine's talent code formats descriptions through ``string.tformat``.
-- This module installs a recording wrapper that calls the original formatter,
-- records the format string/arguments/final text, and probes each numeric
-- argument by re-formatting once with a unique sentinel.  The wrapper always
-- returns the original result and restores the original formatter on every
-- error path.
--
-- This file has no engine dependency so it can be exercised by the standalone
-- Lua spec under lua/tests/trace_spec.lua.

local M = {}

M.PROTOCOL_VERSION = 1

local function plain_count(haystack, needle)
    if needle == "" then return 0 end
    local count, pos = 0, 1
    while true do
        local s, e = haystack:find(needle, pos, true)
        if not s then break end
        count = count + 1
        pos = e + 1
    end
    return count
end

local function plain_replace(haystack, needle, replacement)
    if needle == "" then return haystack, 0 end
    local s, e = haystack:find(needle, 1, true)
    if not s then return haystack, 0 end
    return haystack:sub(1, s - 1) .. replacement .. haystack:sub(e + 1), 1
end

-- Return the length of the common prefix and common suffix of two strings.
function M.common_span(a, b)
    local max = math.min(#a, #b)
    local prefix = 0
    while prefix < max and a:sub(prefix + 1, prefix + 1) == b:sub(prefix + 1, prefix + 1) do
        prefix = prefix + 1
    end
    local suffix = 0
    while suffix < max - prefix and a:sub(#a - suffix, #a - suffix) == b:sub(#b - suffix, #b - suffix) do
        suffix = suffix + 1
    end
    return prefix, suffix
end

local function sentinel_for(index, value)
    local candidate = 910000000 + index * 7919
    if candidate == value then candidate = candidate + 1 end
    return candidate
end

-- JSON encoders format numbers with limited significant digits.  Keep a
-- ``%.17g`` spelling beside every argument so boundary-sensitive transforms
-- compare against the engine value instead of the rounded JSON number.
local function exact_number(value)
    if type(value) == "number" and value == value and value ~= math.huge and value ~= -math.huge then
        return string.format("%.17g", value)
    end
    return nil
end

-- Parse printf-style directives so each argument's exact rendered segment can
-- be found even when the value shares a sign, padding zero, or digit with the
-- surrounding text.
function M.parse_directives(fmt)
    local out = {}
    local i = 1
    while i <= #fmt do
        if fmt:sub(i, i) == '%' then
            if fmt:sub(i + 1, i + 1) == '%' then
                i = i + 2
            else
                local start = i
                i = i + 1
                while i <= #fmt and fmt:sub(i, i):match('[%-+ #0]') do i = i + 1 end
                while i <= #fmt and fmt:sub(i, i):match('%d') do i = i + 1 end
                if fmt:sub(i, i) == '.' then
                    i = i + 1
                    while i <= #fmt and fmt:sub(i, i):match('%d') do i = i + 1 end
                end
                local conversion = fmt:sub(i, i)
                i = i + 1
                out[#out + 1] = {
                    start = start,
                    finish = i - 1,
                    text = fmt:sub(start, i - 1),
                    conversion = conversion,
                }
            end
        else
            i = i + 1
        end
    end
    return out
end

-- Reconstruct the formatted text directive-by-directive.  When the
-- reconstruction matches the real output, each argument's span is known
-- exactly, including signs, padding, and repeated digits elsewhere in the
-- sentence.
function M.layout(format_fn, fmt, args, argc)
    argc = argc or #args
    local directives = M.parse_directives(fmt)
    local pieces = {}
    local spans = {}
    local out_len = 0
    local pos = 1
    local ok, final = pcall(format_fn, fmt, unpack(args, 1, argc))
    if not ok then return nil, final end
    final = tostring(final)

    local function append_literal(text)
        text = text:gsub("%%%%", "%%")
        pieces[#pieces + 1] = text
        out_len = out_len + #text
    end

    for index, directive in ipairs(directives) do
        append_literal(fmt:sub(pos, directive.start - 1))
        local seg_ok, segment = pcall(format_fn, directive.text, args[index])
        if not seg_ok then return nil, ('directive %s failed: %s'):format(directive.text, tostring(segment)) end
        segment = tostring(segment)
        spans[index] = { start = out_len + 1, finish = out_len + #segment, token = segment }
        pieces[#pieces + 1] = segment
        out_len = out_len + #segment
        pos = directive.finish + 1
    end
    append_literal(fmt:sub(pos))
    local rebuilt = table.concat(pieces)
    if rebuilt ~= final then
        return nil, 'layout_mismatch'
    end
    return { text = final, spans = spans, directives = directives }
end

-- Probe a format call.  ``format_fn`` must accept ``(format_string, ...)``.
-- Returns ``{text = final_text, spans = {...}}`` or ``nil, error``.
--
-- Each numeric argument is re-formatted once with a unique numeric sentinel.
-- The directive itself is also formatted in isolation so the span includes
-- signs and padding.  Original segments may repeat; the unique sentinel is what
-- locates the argument.  A final all-sentinel reconstruction must replace every
-- sentinel segment with its real segment and reproduce the output exactly.
function M.probe(format_fn, fmt, args, argc)
    argc = argc or #args
    local ok, final = pcall(format_fn, fmt, unpack(args, 1, argc))
    if not ok then return nil, final end
    final = tostring(final)
    local directives = M.parse_directives(fmt)

    local numeric = {}
    local sentinel_args = {}
    for i = 1, argc do
        sentinel_args[i] = args[i]
        if type(args[i]) == "number" then
            numeric[#numeric + 1] = i
            sentinel_args[i] = sentinel_for(i, args[i])
        end
    end

    local combined_ok, combined_text = pcall(format_fn, fmt, unpack(sentinel_args, 1, argc))
    local combined_layout
    if combined_ok then
        combined_text = tostring(combined_text)
        local layout_ok, layout_value = pcall(M.layout, format_fn, fmt, sentinel_args, argc)
        if layout_ok then combined_layout = layout_value end
    end

    local spans = {}
    for i = 1, argc do
        local value = args[i]
        if type(value) == "number" then
            local sentinel = sentinel_args[i]
            local probe_args = {}
            for j = 1, argc do probe_args[j] = args[j] end
            probe_args[i] = sentinel

            local probe_ok, probed = pcall(format_fn, fmt, unpack(probe_args, 1, argc))
            if not probe_ok then
                spans[i] = {
                    arg_index = i,
                    kind = "numeric",
                    unique = false,
                    reason = "probe_error",
                    error = tostring(probed),
                }
            else
                probed = tostring(probed)
                local directive = directives[i]
                local layout = M.layout(format_fn, fmt, args, argc)
                local probe_layout = M.layout(format_fn, fmt, probe_args, argc)
                local segment, sentinel_segment, start, finish
                if layout and layout.spans[i] then
                    segment = layout.spans[i].token
                    start = layout.spans[i].start
                    finish = layout.spans[i].finish
                end
                if probe_layout and probe_layout.spans[i] then
                    sentinel_segment = probe_layout.spans[i].token
                end
                if (not segment) and directive then
                    local seg_ok, seg = pcall(format_fn, directive.text, value)
                    local sent_ok, sent = pcall(format_fn, directive.text, sentinel)
                    if seg_ok then segment = tostring(seg) end
                    if sent_ok then sentinel_segment = tostring(sent) end
                end
                if not start then
                    local prefix, suffix = M.common_span(final, probed)
                    sentinel_segment = sentinel_segment or probed:sub(prefix + 1, #probed - suffix)
                    segment = segment or final:sub(prefix + 1, #final - suffix)
                end

                local unique = segment ~= nil
                    and segment ~= ""
                    and sentinel_segment ~= nil
                    and sentinel_segment ~= ""
                    and plain_count(probed, sentinel_segment) == 1
                    and segment ~= sentinel_segment
                local reason
                if not unique then
                    if segment == nil or segment == "" or sentinel_segment == nil or sentinel_segment == "" then
                        reason = "empty_span"
                    else
                        reason = "ambiguous_span"
                    end
                end
                spans[i] = {
                    arg_index = i,
                    kind = "numeric",
                    unique = unique,
                    reason = reason,
                    start = start,
                    finish = finish,
                    token = segment,
                    sentinel_value = sentinel,
                    sentinel_token = sentinel_segment,
                    directive = directives[i] and directives[i].text or nil,
                    conversion = directives[i] and directives[i].conversion or nil,
                }
            end
        else
            local kind
            if type(value) == "string" then
                kind = "text"
            elseif value == nil then
                kind = "nil"
            else
                kind = "other"
            end
            spans[i] = {
                arg_index = i,
                kind = kind,
                unique = false,
                reason = "non_numeric",
                token = kind == "text" and value or nil,
                directive = directives[i] and directives[i].text or nil,
                conversion = directives[i] and directives[i].conversion or nil,
            }
        end
    end

    -- Rebuild the original text from the all-sentinel render by replacing each
    -- sentinel segment with the real argument segment.  A mismatch means the
    -- directive-to-argument mapping is not trustworthy, so do not fall back to
    -- a silently common span.
    if #numeric > 0 then
        local reconstructed = combined_ok
        local rebuilt = combined_ok and tostring(combined_text) or nil
        if combined_ok then
            for _, i in ipairs(numeric) do
                local from = combined_layout and combined_layout.spans[i] and combined_layout.spans[i].token
                if not from then
                    local directive = directives[i]
                    if directive then
                        local seg_ok, seg = pcall(format_fn, directive.text, sentinel_args[i])
                        if seg_ok then from = tostring(seg) end
                    end
                end
                local to = spans[i] and spans[i].token
                if not from or from == "" or not to then
                    reconstructed = false
                    break
                end
                local replaced, count = plain_replace(rebuilt, from, to)
                if count ~= 1 then
                    reconstructed = false
                    break
                end
                rebuilt = replaced
            end
            if rebuilt ~= final then reconstructed = false end
        end
        if not reconstructed then
            for _, i in ipairs(numeric) do
                if spans[i] and spans[i].unique then
                    spans[i].unique = false
                    spans[i].reason = "span_layout_mismatch"
                end
            end
        end
    end

    return { text = final, spans = spans }
end

-- Install a recording wrapper over ``string.tformat``.  ``original`` defaults
-- to the current ``string.tformat``.  Returns a handle understood by restore().
function M.install(original)
    original = original or string.tformat
    local state = {
        original = original,
        events = {},
        active = true,
        installed = true,
    }

    local function restore_now()
        if state.installed then
            if string.tformat == state.wrapper then
                string.tformat = state.original
            end
            state.active = false
            state.installed = false
        end
    end

    state.wrapper = function(s, ...)
        if not state.active then return original(s, ...) end

        local argc = select('#', ...)
        local args = {}
        for i = 1, argc do args[i] = select(i, ...) end
        local args_exact = {}
        for i = 1, argc do
            args_exact[i] = exact_number(args[i]) or false
        end
        -- Level 2 is the engine's newTalent info closure; level 3 is the
        -- talent source file that called tformat.
        local caller = debug.getinfo(3, "Sl") or debug.getinfo(2, "Sl") or {}

        local call_ok, result = pcall(original, s, ...)
        if not call_ok then
            restore_now()
            error(result, 0)
        end

        local probe_ok, probed = pcall(M.probe, original, tostring(s), args, argc)
        if not probe_ok then
            restore_now()
            error(probed, 0)
        end

        state.events[#state.events + 1] = {
            ordinal = #state.events + 1,
            format = tostring(s),
            argc = argc,
            args = args,
            args_exact = args_exact,
            text = tostring(result),
            spans = probed.spans,
            caller = {
                source = caller.source,
                line = caller.currentline,
            },
        }
        return result
    end

    string.tformat = state.wrapper
    return state
end

function M.restore(state)
    if not state or not state.installed then return end
    if string.tformat == state.wrapper then
        string.tformat = state.original
    end
    state.active = false
    state.installed = false
end

return M
