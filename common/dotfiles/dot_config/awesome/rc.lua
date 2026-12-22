-- If LuaRocks is installed, make sure that packages installed through it are
-- found (e.g. lgi). If LuaRocks is not installed, do nothing.
pcall(require, "luarocks.loader")

-- Standard awesome library
local gears = require("gears")
local awful = require("awful")
require("awful.autofocus")
-- Widget and layout library
local wibox = require("wibox")
-- Theme handling library
local beautiful = require("beautiful")
-- Notification library
local naughty = require("naughty")
local hotkeys_popup = require("awful.hotkeys_popup")

-- https://github.com/streetturtle/awesome-wm-widgets/tree/master/battery-widget
local battery_widget = require("awesome-wm-widgets.battery-widget.battery")
local cpu_widget = require("awesome-wm-widgets.cpu-widget.cpu-widget")

local hostname = io.popen("hostname"):read("*l")

--    Error handling
-- Check if awesome encountered an error during startup and fell back to
-- another config (This code will only ever execute for the fallback config)
if awesome.startup_errors then
    naughty.notify({ preset = naughty.config.presets.critical,
                     title = "Oops, there were errors during startup!",
                     text = awesome.startup_errors })
end

-- Handle runtime errors after startup
do
    local in_error = false
    awesome.connect_signal("debug::error", function (err)
        -- Make sure we don't go into an endless error loop
        if in_error then return end
        in_error = true

        naughty.notify({ preset = naughty.config.presets.critical,
                         title = "Oops, an error happened!",
                         text = tostring(err) })
        in_error = false
    end)
end
-- >>>

-- <<< Variable definitions
-- Themes define colours, icons, font and wallpapers.
beautiful.init(gears.filesystem.get_themes_dir() .. "default/theme.lua")
-- Transparent tasklist (window list) backgrounds; foregrounds/text stay themed.
beautiful.tasklist_bg_normal   = gears.color.transparent
beautiful.tasklist_bg_focus    = gears.color.transparent
beautiful.tasklist_bg_urgent   = gears.color.transparent
beautiful.tasklist_bg_minimize = gears.color.transparent
-- Transparent taglist backgrounds; foregrounds/text stay themed.
beautiful.taglist_bg_focus    = gears.color.transparent
beautiful.taglist_bg_urgent   = gears.color.transparent
beautiful.taglist_bg_occupied = gears.color.transparent
beautiful.taglist_bg_empty    = gears.color.transparent
beautiful.taglist_bg_volatile = gears.color.transparent
-- Draw systray icons over the wibar's own semi-transparent background.
beautiful.bg_systray           = beautiful.bg_normal .. "b3"
beautiful.systray_skip_bg      = true
-- makes it smaller but icon is clipped and no text is visible
-- beautiful.notification_max_width = 100 

-- This is used later as the default terminal and editor to run.
terminal = "kitty"
editor = os.getenv("EDITOR") or "editor"
editor_cmd = terminal .. " -e " .. editor

-- Default modkey.
-- Usually, Mod4 is the key with a logo between Control and Alt.
-- If you do not like this or do not have such a key,
-- I suggest you to remap Mod4 to another key using xmodmap or other tools.
-- However, you can use another modifier like Mod1, but it may interact with others.
modkey = "Mod4"

-- Table of layouts to cover with awful.layout.inc, order matters.
awful.layout.layouts = {
    awful.layout.suit.tile,
    -- awful.layout.suit.tile.left,
    awful.layout.suit.tile.bottom,
    -- awful.layout.suit.tile.top,
    -- awful.layout.suit.fair,
    awful.layout.suit.fair.horizontal,
    -- awful.layout.suit.spiral,
    -- awful.layout.suit.spiral.dwindle,
    awful.layout.suit.max,
    -- awful.layout.suit.max.fullscreen,
    -- awful.layout.suit.magnifier,
    -- awful.layout.suit.corner.nw,
    awful.layout.suit.floating,
    -- awful.layout.suit.corner.ne,
    -- awful.layout.suit.corner.sw,
    -- awful.layout.suit.corner.se,
}
-- >>>

-- <<< Wibar
-- Create a textclock widget
-- mytextclock = wibox.widget.textclock()
mytextclock = awful.widget.textclock(" %b %d %l:%M %P ", 15)

-- Create a wibox for each screen and add it
local taglist_buttons = gears.table.join(
    awful.button({ }, 1, function(t) t:view_only() end),
    awful.button({ modkey }, 1, function(t)
        if client.focus then
            client.focus:move_to_tag(t)
        end
    end),
    awful.button({ }, 3, awful.tag.viewtoggle),
    awful.button({ modkey }, 3, function(t)
        if client.focus then
            client.focus:toggle_tag(t)
        end
    end),
    awful.button({ }, 4, function(t) awful.tag.viewnext(t.screen) end),
    awful.button({ }, 5, function(t) awful.tag.viewprev(t.screen) end)
)

local tasklist_buttons = gears.table.join(
    awful.button({ }, 1, function (c)
        if c == client.focus then
            c.minimized = true
        else
            c:emit_signal(
                "request::activate",
                "tasklist",
                {raise = true}
            )
        end
    end),
    awful.button({ }, 3, function()
        awful.menu.client_list({ theme = { width = 250 } })
    end),
    awful.button({ }, 4, function ()
        awful.client.focus.byidx(1)
    end),
    awful.button({ }, 5, function ()
        awful.client.focus.byidx(-1)
    end))

local function update_wibar(s)
    local w = s.mywibox
    if not w then return end
    local wibar_height = math.ceil(beautiful.get_font_height() * 1.5)
    local g = s.geometry
    local y = g.y
    if g.width >= g.height then
        y = g.y + g.height - wibar_height
    end
    w.x = g.x
    w.y = y
    w.width = g.width
    w.height = wibar_height
end

awful.screen.connect_for_each_screen(function(s)

    -- Each screen has its own tag table. Dynamic tags add/remove as needed
    -- below, so start with a single empty tag.
    awful.tag.add("1", {
        screen   = s,
        layout   = awful.layout.layouts[1],
        selected = true,
    })

    -- Create a promptbox for each screen
    s.mypromptbox = awful.widget.prompt()
    -- Create an imagebox widget which will contain an icon indicating which layout we're using.
    -- We need one layoutbox per screen.
    s.mylayoutbox = awful.widget.layoutbox(s)
    s.mylayoutbox:buttons(gears.table.join(
                           awful.button({ }, 1, function () awful.layout.inc( 1) end),
                           awful.button({ }, 3, function () awful.layout.inc(-1) end),
                           awful.button({ }, 4, function () awful.layout.inc( 1) end),
                           awful.button({ }, 5, function () awful.layout.inc(-1) end)))

    -- Create a taglist widget
    s.mytaglist = awful.widget.taglist {
        screen  = s,
        filter  = awful.widget.taglist.filter.all,
        buttons = taglist_buttons
    }

    -- Create a tasklist widget
    s.mytasklist = awful.widget.tasklist {
        screen  = s,
        filter  = awful.widget.tasklist.filter.currenttags,
        buttons = tasklist_buttons
    }

    -- Use a plain wibox (not awful.wibar) so it overlays windows by default
    -- instead of reserving screen space. This keeps the transient Super peek
    -- from resizing windows. Struts are applied manually by wibox_pin() when
    -- the bar is pinned with Shift+Super (see autohidewibox.py).
    local wibar_height = math.ceil(beautiful.get_font_height() * 1.5)
    s.mywibox = wibox({
        ontop  = true,
        visible = true,
        screen = s,
        type   = "dock",
        height = wibar_height,
        bg     = beautiful.bg_normal .. "b3", -- 70% opacity, matching kitty
    })
    update_wibar(s)
    s:connect_signal("property::geometry", function() update_wibar(s) end)

    -- Add widgets to the wibox
    s.mywibox:setup {
        layout = wibox.layout.align.horizontal,
        { -- Left widgets
            layout = wibox.layout.fixed.horizontal,
            s.mylayoutbox,
            s.mytaglist,
            s.mypromptbox,
        },
        s.mytasklist, -- Middle widget
        { -- Right widgets
            layout = wibox.layout.fixed.horizontal,
            wibox.widget.systray(),
            cpu_widget(),
            -- Only show battery widget on non-games hosts
            (hostname ~= "games") and battery_widget({path_to_icons=os.getenv("HOME").."/.nix-profile/share/icons/Papirus-Dark/22x22/symbolic/status/"}),
            mytextclock,
        },
    }
end)

-- Dynamic tags: keep exactly one empty spare tag per screen.
local function tag_is_empty(t)
    -- Ignore sticky clients so things like the esshader background do not
    -- make every tag look occupied.
    for _, c in ipairs(t:clients()) do
        if not c.sticky then return false end
    end
    return true
end

local function next_tag_name(s)
    return tostring(#s.tags + 1)
end

-- Keep numbered workspaces in sync with their on-screen order so removing a
-- workspace does not leave gaps (e.g. 1,2,4) or ever-increasing numbers.
-- Workspaces with non-numeric names (e.g. "foo") are left untouched.
local function renumber_tags(s)
    for i, t in ipairs(s.tags) do
        if tonumber(t.name) then
            local name = tostring(i)
            if t.name ~= name then t.name = name end
        end
    end
end

local reconcile_pending = {}

local function reconcile_tags(s)
    if not s or not s.valid then return end

    local empty = {}
    for _, t in ipairs(s.tags) do
        if tag_is_empty(t) then empty[#empty + 1] = t end
    end

    if #empty == 0 then
        -- The spare just got a window; create a new spare.
        awful.tag.add(next_tag_name(s), {
            screen   = s,
            layout   = awful.layout.layouts[1],
            selected = (#s.tags == 0),
        })
    elseif #empty > 1 then
        -- Closing the last window on a workspace leaves it empty. Delete that
        -- workspace and fall back to the trailing spare instead of deleting
        -- the spare itself.
        local keep = empty[#empty]
        local selected = s.selected_tag
        local removed_selected = false
        for _, t in ipairs(empty) do
            if t ~= keep then
                if t == selected then removed_selected = true end
                t:delete(keep)
            end
        end
        if removed_selected then keep:view_only() end
    end

    renumber_tags(s)
end

local function schedule_reconcile(s)
    if not s or reconcile_pending[s] then return end
    reconcile_pending[s] = true
    -- Defer until the current tag operation finishes. Important when moving
    -- a client into the spare: untagging happens before tagging, so an
    -- immediate reconcile could delete the target tag mid-move.
    gears.timer.delayed_call(function()
        reconcile_pending[s] = nil
        reconcile_tags(s)
    end)
end

awful.tag.attached_connect_signal(nil, "tagged", function(t)
    schedule_reconcile(t.screen)
end)

awful.tag.attached_connect_signal(nil, "untagged", function(t)
    schedule_reconcile(t.screen)
end)

-- Helper functions invoked from autohidewibox.py via awesome-client.
-- Plain Super shows the wibar as an overlay (no workarea change). Shift+Super
-- toggles a "pinned" wibar that reserves screen space so windows move.
function wibox_pin()
    for s in screen do
        local w = s.mywibox
        if w then
            local g = w:geometry()
            local sg = s.geometry
            local struts = { left = 0, right = 0, top = 0, bottom = 0 }
            if (g.y + g.height / 2) < (sg.y + sg.height / 2) then
                struts.top = g.height
            else
                struts.bottom = g.height
            end
            w.visible = true
            w:struts(struts)
        end
    end
end

function wibox_unpin()
    for s in screen do
        local w = s.mywibox
        if w then
            w:struts { left = 0, right = 0, top = 0, bottom = 0 }
            w.visible = false
        end
    end
end
-- >>>

-- <<< Key bindings
-- Move the focused client to the adjacent tag/screen while following it there.
local function move_focused_client_to_relative_tag(dir)
    local c = client.focus
    if not c then return end
    local s = c.screen
    local tags = s.tags
    local current = s.selected_tag or c.first_tag
    local idx
    for i, t in ipairs(tags) do
        if t == current then idx = i; break end
    end
    if not idx then return end
    local target = tags[(idx - 1 + dir) % #tags + 1]
    if target then
        c:move_to_tag(target)
        target:view_only()
        c:emit_signal("request::activate", "key.move", {raise = true})
    end
end

local function move_focused_client_to_relative_screen(dir)
    local c = client.focus
    if not c then return end
    local n = screen.count()
    local idx = c.screen.index
    if not idx then return end
    local target = screen[(idx - 1 + dir) % n + 1]
    if target then
        c:move_to_screen(target)
        c:emit_signal("request::activate", "key.move", {raise = true})
        awful.screen.focus(target)
    end
end

-- Toggle window borders on all clients and for newly managed clients.
local border_toggle_width = 3

local function apply_window_borders(width)
    beautiful.border_width = width
    for _, rule in ipairs(awful.rules.rules) do
        if rule.rule and next(rule.rule) == nil and rule.properties then
            rule.properties.border_width = width
        end
    end
    for _, c in ipairs(client.get()) do
        c.border_width = width
    end
end

local function toggle_window_borders()
    apply_window_borders(beautiful.border_width > 0 and 0 or border_toggle_width)
end

-- Cycle focus through the visible clients on every screen.
local function focus_client_all_screens(step)
    local sel = client.focus
    local focusable = {}
    for _, c in ipairs(awful.client.visible(nil)) do
        if awful.client.focus.filter(c) or c == sel then
            table.insert(focusable, c)
        end
    end
    if #focusable == 0 then
        return
    end
    local idx
    for i, c in ipairs(focusable) do
        if c == sel then
            idx = i
            break
        end
    end
    local target = idx and focusable[(idx - 1 + step) % #focusable + 1]
        or focusable[1]
    if target then
        target:emit_signal("request::activate", "client.focus.byidx", {raise = true})
        awful.screen.focus(target.screen)
    end
end

-- Super+V shows a resident volume mixer while held. The mixer starts hidden
-- (--resident) and is shown/hidden with SIGUSR1/SIGUSR2, so it opens instantly
-- and never appears on its own at login.
local volume_mixer_command = "volume-mixer --resident"
local volume_mixer_client = nil
local volume_mixer_pid = nil
local volume_mixer_held = false

local function is_volume_mixer(c)
    return c.instance == "volume-mixer" or c.class == "volume-mixer"
end

local function volume_mixer_signal(sig)
    if type(volume_mixer_pid) == "number" then
        awful.spawn({ "kill", "-" .. sig, tostring(volume_mixer_pid) }, false)
    end
end

local function volume_mixer_alive()
    if type(volume_mixer_pid) ~= "number" then
        return false
    end
    local status = os.execute("kill -0 " .. volume_mixer_pid .. " 2>/dev/null")
    return status == true or status == 0
end

local function volume_mixer_launch()
    -- Replace a resident left over from a previous awesome instance/reload.
    local pid = awful.spawn.with_shell(
        "pkill -f -- '[.]volume-mixer-wrapped --resident' 2>/dev/null; exec "
        .. volume_mixer_command
    )
    volume_mixer_pid = type(pid) == "number" and pid or nil
    return volume_mixer_pid ~= nil
end

local function volume_mixer_show()
    if volume_mixer_held then
        return
    end
    volume_mixer_held = true

    if volume_mixer_client and volume_mixer_client.valid then
        volume_mixer_client:move_to_screen(awful.screen.focused())
        awful.placement.centered(volume_mixer_client)
    end

    if not volume_mixer_alive() then
        if not volume_mixer_launch() then
            volume_mixer_held = false
            return
        end
        -- Let the new process install its signal handlers before signalling.
        gears.timer.start_new(0.5, function()
            if volume_mixer_held then
                volume_mixer_signal("USR1")
            end
            return false
        end)
        return
    end
    volume_mixer_signal("USR1")
end

local function volume_mixer_hide()
    if not volume_mixer_held then
        return
    end
    volume_mixer_held = false
    volume_mixer_signal("USR2")
end

client.connect_signal("manage", function(c)
    if is_volume_mixer(c) then
        volume_mixer_client = c
    end
end)

client.connect_signal("unmanage", function(c)
    if c == volume_mixer_client then
        volume_mixer_client = nil
    end
end)

globalkeys = gears.table.join(
    awful.key({ modkey,           }, "s",      hotkeys_popup.show_help,
              {description="show help", group="awesome"}),
    awful.key({ modkey,           }, "h",   awful.tag.viewprev,
              {description = "view previous", group = "tag"}),
    awful.key({ modkey,           }, "l",  awful.tag.viewnext,
              {description = "view next", group = "tag"}),
    awful.key({ modkey,           }, "Escape", awful.tag.history.restore,
              {description = "go back", group = "tag"}),
    awful.key({ }, "XF86MonBrightnessDown", function ()
        awful.util.spawn("brightnessctl -q set 5%-", false) end),
    awful.key({ }, "XF86MonBrightnessUp", function ()
        awful.util.spawn("brightnessctl -q set 5%+", false) end),

    -- Multimedia
   awful.key({ }, "XF86AudioRaiseVolume", function ()
       awful.util.spawn("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%+", false) end),
   awful.key({ }, "XF86AudioLowerVolume", function ()
       awful.util.spawn("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-", false) end),
   awful.key({ }, "XF86AudioMute", function ()
       awful.util.spawn("wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle", false) end),
   awful.key({ }, "Print", function ()
       awful.util.spawn_with_shell("scrot ~/Pictures/screenshots/%s.png", false) end),
   awful.key({"Shift", }, "Print", function ()
       awful.util.spawn_with_shell("scrot --select ~/Pictures/screenshots/%s.png", false) end),
    awful.key({ "Mod1",           }, "Tab",
        function ()
            focus_client_all_screens(1)
        end,
        {description = "focus next client on all screens", group = "client"}
    ),
    awful.key({ "Mod1", "Shift"          }, "Tab",
        function ()
            focus_client_all_screens(-1)
        end,
        {description = "focus previous client on all screens", group = "client"}
    ),

    awful.key({ modkey,           }, "j", function () awful.screen.focus_relative( 1) end,
              {description = "focus the next screen", group = "screen"}),
    awful.key({ modkey,           }, "k", function () awful.screen.focus_relative(-1) end,
              {description = "focus the previous screen", group = "screen"}),

    -- Carry the focused client along when moving between tags/screens
    awful.key({ modkey, "Shift"   }, "h", function () move_focused_client_to_relative_tag(-1) end,
              {description = "move focused client to previous tag", group = "tag"}),
    awful.key({ modkey, "Shift"   }, "l", function () move_focused_client_to_relative_tag( 1) end,
              {description = "move focused client to next tag", group = "tag"}),
    awful.key({ modkey, "Shift"   }, "j", function () move_focused_client_to_relative_screen( 1) end,
              {description = "move focused client to next screen", group = "screen"}),
    awful.key({ modkey, "Shift"   }, "k", function () move_focused_client_to_relative_screen(-1) end,
              {description = "move focused client to previous screen", group = "screen"}),

    -- Layout manipulation
    awful.key({ modkey, "Control", "Shift" }, "j", function () awful.client.swap.byidx( 1) end,
              {description = "swap with next client by index", group = "client"}),
    awful.key({ modkey, "Control", "Shift" }, "k", function () awful.client.swap.byidx(-1) end,
              {description = "swap with previous client by index", group = "client"}),
    awful.key({ modkey,           }, "u", awful.client.urgent.jumpto,
              {description = "jump to urgent client", group = "client"}),
    awful.key({ modkey,           }, "Tab",
    function ()
        -- awful.client.focus.history.previous()
        awful.client.focus.byidx(-1)
        if client.focus then
            client.focus:raise()
        end
    end),

    awful.key({ modkey, "Shift"   }, "Tab",
    function ()
        -- awful.client.focus.history.previous()
        awful.client.focus.byidx(1)
        if client.focus then
            client.focus:raise()
        end
    end),

    -- Standard program
    awful.key({ modkey,           }, "Return", function () awful.spawn(terminal) end,
              {description = "open a terminal", group = "launcher"}),
    awful.key({ modkey, "Control" }, "r",     awesome.restart,
              {description = "reload awesome", group = "awesome"}),
    awful.key({ modkey, "Shift"   }, "q",     awesome.quit,
              {description = "quit awesome", group = "awesome"}),

    awful.key({ modkey,           }, "Right", function () awful.tag.incmwfact( 0.05)          end,
              {description = "increase master width factor", group = "layout"}),
    awful.key({ modkey,           }, "Left",  function () awful.tag.incmwfact(-0.05)          end,
              {description = "decrease master width factor", group = "layout"}),
    awful.key({ modkey, "Control" }, "h",     function () awful.tag.incncol( 1, nil, true)    end,
              {description = "increase the number of columns", group = "layout"}),
    awful.key({ modkey, "Control" }, "l",     function () awful.tag.incncol(-1, nil, true)    end,
              {description = "decrease the number of columns", group = "layout"}),
    awful.key({ modkey, "Control", "Shift" }, "h", function () awful.tag.incnmaster( 1, nil, true) end,
              {description = "increase the number of master clients", group = "layout"}),
    awful.key({ modkey, "Control", "Shift" }, "l", function () awful.tag.incnmaster(-1, nil, true) end,
              {description = "decrease the number of master clients", group = "layout"}),
    awful.key({ modkey,           }, "space", function () awful.layout.inc( 1)                end,
              {description = "select next", group = "layout"}),
    awful.key({ modkey, "Shift"   }, "space", function () awful.layout.inc(-1)                end,
              {description = "select previous", group = "layout"}),
    awful.key({ modkey }, "=", function ()
        beautiful.useless_gap = beautiful.useless_gap + 2
        for s in screen do awful.layout.arrange(s) end
    end,
    {description = "increase window gap", group = "layout"}),
    awful.key({ modkey }, "-", function ()
        beautiful.useless_gap = math.max(0, beautiful.useless_gap - 2)
        for s in screen do awful.layout.arrange(s) end
    end,
    {description = "decrease window gap", group = "layout"}),
    awful.key({ modkey, "Control" }, "b", toggle_window_borders,
              {description = "toggle window borders", group = "layout"}),

    -- Prompt
    awful.key({ modkey },            "r",     function () awful.util.spawn("my_run") end,
              {description = "run prompt", group = "launcher"}),

    awful.key({ modkey },            "p",     function () awful.util.spawn(" rofi -show run -theme ~/.config/rofi/launchers/type-1/style-5.rasi") end,
              {description = "run shell prompt", group = "launcher"}),

    awful.key({ modkey },            "b",     function () awful.util.spawn("firefox") end,
              {description = "firefox", group = "launcher"}),

    awful.key({ modkey },            "w",     function () awful.util.spawn("skippy_paging") end,
              {description = "window overview", group = "launcher"}),

    awful.key({ modkey },            "c",     function () awful.util.spawn("calculator_toggle") end,
              {description = "calculator", group = "launcher"}),

    awful.key({ modkey },            "v",     volume_mixer_show, volume_mixer_hide,
              {description = "hold to show volume mixer", group = "launcher"}),

    -- Also hide as soon as Super is released (V may be released after it).
    awful.key({ modkey },            "Super_L", nil, volume_mixer_hide,
              {description = "release to hide volume mixer", group = "launcher"}),

    awful.key({ modkey, "Shift"   }, "s",     function () awful.util.spawn("screens_off") end,
              {description = "turn off screens", group = "launcher"}),

    awful.key({ },                   "#201",     function () awful.util.spawn("calculator_toggle") end,
              {description = "calculator", group = "launcher"}),
    awful.key({ },                   "#202",     function () awful.util.spawn("onboard_toggle") end,
              {description = "onscreen keyboard", group = "launcher"}),

    awful.key({ modkey, "Shift",  }, "t",
              function ()
                    awful.prompt.run {
                      prompt       = "rename current tag: ",
                      text         = awful.tag.selected().name,
                      textbox      = awful.screen.focused().mypromptbox.widget,
                      exe_callback = function (s) awful.tag.selected().name = s end,
                  }
            end,
            {description = "rename tag", group = "awesome"})
)

clientkeys = gears.table.join(
    awful.key({ modkey,           }, "f",
        function (c)
            c.fullscreen = not c.fullscreen
            c:raise()
        end,
        {description = "toggle fullscreen", group = "client"}),
    awful.key({ modkey, "Shift"   }, "c",      function (c) c:kill()                         end,
              {description = "close", group = "client"}),
    awful.key({ modkey, "Shift"   }, "v",      function (c) c:kill()                         end,
              {description = "close", group = "client"}),
    awful.key({ modkey, "Control" }, "space",  awful.client.floating.toggle                     ,
              {description = "toggle floating", group = "client"}),
    awful.key({ modkey, "Control" }, "Return", function (c) c:swap(awful.client.getmaster()) end,
              {description = "move to master", group = "client"})
)

clientbuttons = gears.table.join(
    awful.button({ }, 1, function (c)
        c:emit_signal("request::activate", "mouse_click", {raise = true})
    end),
    awful.button({ modkey }, 1, function (c)
        c:emit_signal("request::activate", "mouse_click", {raise = true})
        awful.mouse.client.move(c)
    end),
    awful.button({ modkey }, 3, function (c)
        c:emit_signal("request::activate", "mouse_click", {raise = true})
        awful.mouse.client.resize(c)
    end)
)

-- Set keys
root.keys(globalkeys)
-- >>>

beautiful.border_width = 3
beautiful.border_focus = "#00BFFF"
beautiful.border_normal = "#808080"
beautiful.useless_gap = 0

-- <<< Rules
-- Return the index of the lowest-positioned screen (e.g. a display placed
-- below the primary one).
local function lowest_screen_index()
    local target = screen.primary or screen[1]
    for s in screen do
        if s.geometry.y > target.geometry.y then
            target = s
        end
    end
    return target.index
end

-- Rules to apply to new clients (through the "manage" signal).
awful.rules.rules = {
    -- All clients will match this rule.
    { rule = { },
      properties = { border_width = beautiful.border_width,
                     border_color = beautiful.border_normal,
                     focus = awful.client.focus.filter,
                     raise = true,
                     keys = clientkeys,
                     buttons = clientbuttons,
                     screen = awful.screen.preferred,
                     placement = awful.placement.no_overlap+awful.placement.no_offscreen
     }
    },

    -- Open Discord on the lower screen by default.
    { rule_any = {
          class = { "discord", "Discord" },
          instance = { "discord" }
      },
      properties = {
          screen = function() return lowest_screen_index() end
      }
    },

    -- Volume mixer overlay (shown only while Super+V is held).
    { rule = { class = "volume-mixer" },
      properties = {
          floating = true,
          sticky = true,
          ontop = true,
          skip_taskbar = true,
          titlebars_enabled = false,
          border_width = 0,
          buttons = {},
          placement = awful.placement.centered,
          focus = awful.client.focus.filter,
          raise = true,
      }
    },

    -- Floating clients.
    { rule_any = {
        instance = {
          "DTA",  -- Firefox addon DownThemAll.
          "copyq",  -- Includes session name in class.
          "pinentry",
        },
        class = {
          "Gpick",
          "Kruler",
          "MessageWin",  -- kalarm.
          "Sxiv",
          "Wpa_gui",
          "rofi",
          "veromix"
        },

        -- Note that the name property shown in xprop might be set slightly after creation of the client
        -- and the name shown there might not match defined rules here.
        name = {
          "Event Tester",  -- xev.
        },
        role = {
          "AlarmWindow",  -- Thunderbird's calendar.
          "ConfigManager",  -- Thunderbird's about:config.
          "pop-up",       -- e.g. Google Chrome's (detached) Developer Tools.
        }
      }, properties = { floating = true }},

    -- Add titlebars to normal clients and dialogs
    { rule_any = {type = { "normal", "dialog" }
      }, properties = { titlebars_enabled = true }
    },

    { rule = { name = "Onboard" },
      properties = {
        focusable = false,
        titlebars_enabled = false
      }
    },

    -- doesn't work ?
    { rule = { class = "epsilon" },
        properties = {
            floating = true,
            titlebars_enabled = true,
            ontop = true
        }
    },
    
    { rule = { class = "Onboard" },
        properties = {
            floating = true,
            titlebars_enabled = true,
            ontop = true
        }
    },

    { rule = { class = "nix_launcher" },
        properties = {
            floating = true,
            titlebars_enabled = false,
            placement = awful.placement.centered,
            width = 800,
            height = 600
        }
    },

        -- esshader background rule
    {
        rule = { class = "esshader" },
        properties = {
            -- Window behavior
            floating = true,
            sticky = true,           -- Visible on all tags
            ontop = false,           -- Not on top of windows
            below = true,            -- Push to bottom layer
            focusable = false,       -- Can't receive focus
            skip_taskbar = true,     -- Hide from taskbar
            border_width = 0,        -- No border
            titlebars_enabled = false,
            
            -- Visual properties
            opacity = 1.0,           -- Fully opaque
            
            -- Optional: Pin to specific tag
            -- tag = bg_tag,          -- Uncomment to pin to bg tag only
        },
        callback = function(c)
            -- Force window to bottom of stack
            c:lower()
            
            -- Remove from all other tags if using bg_tag
            -- c:tags = { bg_tag }
            
            -- Maximize to full screen
            c:geometry({
                x = 0,
                y = 0,
                width = screen.primary.geometry.width,
                height = screen.primary.geometry.height
            })
        end
    }
}
-- >>>

-- <<< Signals
-- Signal function to execute when a new client appears.
client.connect_signal("manage", function (c)
    -- Set the windows at the slave,
    -- i.e. put it at the end of others instead of setting it master.
    -- if not awesome.startup then awful.client.setslave(c) end

    if awesome.startup
      and not c.size_hints.user_position
      and not c.size_hints.program_position then
        -- Prevent clients from being unreachable after screen count changes.
        awful.placement.no_offscreen(c)
    end
end)

-- Enable sloppy focus, so that focus follows mouse.
client.connect_signal("mouse::enter", function(c)
    c:emit_signal("request::activate", "mouse_enter", {raise = false})
end)

client.connect_signal("focus", function(c) c.border_color = beautiful.border_focus end)
client.connect_signal("unfocus", function(c) c.border_color = beautiful.border_normal end)


-- Allow title bars on floating windows
-- https://www.reddit.com/r/awesomewm/comments/bki1md/show_titlebar_only_when_window_is_floating/

client.connect_signal("property::floating", function(c)
    if c.class == "volume-mixer" then
        return
    end
    if c.floating then
        if c.class ~= "Onboard" then
            awful.titlebar.show(c)
        end
    else
        awful.titlebar.hide(c)
    end
end)

client.connect_signal("manage", function(c)
    if c.class == "volume-mixer" then
        return
    end
    if c.floating or c.first_tag.layout.name == "floating" then
        if c.class ~= "Onboard" then
            awful.titlebar.show(c)
        end
    else
        awful.titlebar.hide(c)
    end
end)

tag.connect_signal("property::layout", function(t)
    local clients = t:clients()
    for k,c in pairs(clients) do
        if c.class ~= "volume-mixer" then
            if c.floating or c.first_tag.layout.name == "floating" then
                if c.class ~= "Onboard" then
                    awful.titlebar.show(c)
                end
            else
                awful.titlebar.hide(c)
            end
        end
    end
end)

-- attempt at adding borders that would allow resizing while in tablet mode
-- borders can be added but resizing does not work
-- beautiful.border_width=5
-- -- add border
-- -- No borders if only one tiled client
-- -- https://www.reddit.com/r/awesomewm/comments/box4jk/my_functional_dynamic_border_gap_and_titlebar/
-- screen.connect_signal("arrange", function(s)
--     for _, c in pairs(s.clients) do
--         if #s.tiled_clients == 1 and c.floating == false and c.first_tag.layout.name ~= "floating" then
--             c.border_width = 0
--         elseif #s.tiled_clients > 1 or c.first_tag.layout.name == "floating" then
--             c.border_width = beautiful.border_width
--         end
--     end
-- end)

beautiful.titlebar_bg_focus  = gears.color.transparent
beautiful.titlebar_bg_normal = gears.color.transparent
beautiful.titlebar_fg_focus  = gears.color.transparent
beautiful.titlebar_fg_normal = gears.color.transparent


-- Add a titlebar if titlebars_enabled is set to true in the rules.
client.connect_signal("request::titlebars", function(c)
    -- buttons for the titlebar
    local buttons = gears.table.join(
        awful.button({ }, 1, function()
            c:emit_signal("request::activate", "titlebar", {raise = true})
            awful.mouse.client.move(c)
        end),
        awful.button({ }, 3, function()
            c:emit_signal("request::activate", "titlebar", {raise = true})
            awful.mouse.client.resize(c)
        end)
    )

    awful.titlebar(c) : setup {
        { -- Left
            awful.titlebar.widget.iconwidget(c),
            buttons = buttons,
            layout  = wibox.layout.fixed.horizontal
        },
        { -- Middle
            { -- Title
                align  = "center",
                widget = awful.titlebar.widget.titlewidget(c)
            },
            buttons = buttons,
            layout  = wibox.layout.flex.horizontal
        },
        { -- Right
            awful.titlebar.widget.floatingbutton (c),
            awful.titlebar.widget.maximizedbutton(c),
            awful.titlebar.widget.stickybutton   (c),
            awful.titlebar.widget.ontopbutton    (c),
            awful.titlebar.widget.closebutton    (c),
            layout = wibox.layout.fixed.horizontal()
        },
        layout = wibox.layout.align.horizontal
    }
end)

-- >>>

awful.spawn.single_instance("picom")
awful.spawn.single_instance("flashfocus -t 250 -l never")
awful.spawn.single_instance("copyq")
awful.spawn.with_shell("pgrep -x skippy-xd >/dev/null || skippy-xd --start-daemon")

if hostname == "gonix" or hostname == "ipad" then
    awful.spawn.with_shell("pgrep -x input-leap >/dev/null || input-leap-autostart")
end

if hostname == "games" then
    awful.spawn.with_shell("xrandr --output DP-1 --auto --pos 760x1440")
    awful.spawn.with_shell("breathe_simple.sh")
    awful.spawn.with_shell("pgrep -x steam >/dev/null || steam -silent")
    awful.spawn.with_shell("pgrep -i discord >/dev/null || discord --start-minimized")
else
    awful.spawn.single_instance("nm-applet")
    awful.spawn.with_shell("pgrep -a touchegg | grep client || touchegg --client")
    awful.spawn.with_shell("pgrep onboard || onboard")
    if hostname == "ipad" then
        awful.spawn.with_shell("desk")
        awful.spawn.with_shell("pgrep -x steam >/dev/null || steam -silent")
    end
end
awful.spawn.with_shell("/home/averdow/bin/autohidewibox.py")
awful.spawn("wallpaper_set")
awful.spawn.with_shell("pgrep volumeicon || (sleep 5 && volumeicon)")

-- Start the resident mixer hidden so Super+V opens instantly and nothing
-- pops up at login.
volume_mixer_launch()
