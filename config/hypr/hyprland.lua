local configHome = os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config")
local desktop = "'" .. (configHome .. "/hypr/desktop"):gsub("'", "'\\''") .. "'"
local dsp = hl.dsp

hl.monitor({ output = "", mode = "preferred", position = "auto", scale = "auto" })
hl.env("XDG_CONFIG_HOME", configHome)
hl.env("PATH", os.getenv("HOME") .. "/.local/bin:" .. (os.getenv("PATH") or "/usr/local/bin:/usr/bin:/bin"))

hl.env("XCURSOR_SIZE", "24")
hl.env("HYPRCURSOR_SIZE", "24")
hl.env("QT_QPA_PLATFORM", "wayland;xcb")
local qtStyle = io.open("/usr/bin/kvantummanager", "r")
if qtStyle then
    qtStyle:close()
    hl.env("QT_STYLE_OVERRIDE", "kvantum")
end
hl.env("TERMINAL", "kitty")

hl.config({
    input = {
        kb_layout = "us",
        follow_mouse = 1,
        touchpad = { natural_scroll = true, tap_to_click = true },
    },
})

-- Load the Omarchy appearance and selected palette.
dofile(configHome .. "/hypr/appearance.lua")
dofile(configHome .. "/themes/current/hyprland.lua")
dofile(configHome .. "/hypr/window-colors.lua")

hl.gesture({ fingers = 3, direction = "horizontal", action = "workspace" })

local function startDesktop()
    hl.exec_cmd(desktop .. " start")
end

hl.on("hyprland.start", startDesktop)
hl.on("config.reloaded", function()
    if os.getenv("WAYLAND_DISPLAY") and hl.get_active_monitor() then
        startDesktop()
    end
end)

local function bind(key, action, options)
    hl.bind("SUPER + " .. key, action, options)
end

local function run(key, command)
    bind(key, dsp.exec_cmd(command))
end

run("Tab", desktop .. " menu")
hl.bind("ALT + Tab", dsp.exec_cmd("rofi -show window"))
run("Return", "kitty")
run("Space", desktop .. " spotlight")
run("E", desktop .. " files")
run("CTRL + W", desktop .. " wallpaper")
run("B", desktop .. " browser")
run("slash", desktop .. " keys")
run("R", desktop .. " recorder menu")
run("CTRL + R", desktop .. " recorder toggle")
run("ALT + R", desktop .. " recorder clip")
run("Escape", desktop .. " session")
run("L", desktop .. " lock")
run("N", "dunstctl history-pop")
run("SHIFT + N", "dunstctl set-paused toggle")
bind("SHIFT + R", dsp.reload_config())

bind("Q", dsp.window.close())
bind("F", dsp.window.fullscreen({ mode = "fullscreen", action = "toggle" }))
bind("SHIFT + F", dsp.window.fullscreen({ mode = "maximized", action = "toggle" }))
bind("V", dsp.window.float({ action = "toggle" }))
bind("S", dsp.workspace.toggle_special("scratch"))
bind("SHIFT + S", dsp.window.move({ workspace = "special:scratch" }))
bind("SHIFT + Tab", dsp.focus({ workspace = "previous" }))
bind("mouse_down", dsp.focus({ workspace = "e+1" }))
bind("mouse_up", dsp.focus({ workspace = "e-1" }))
bind("mouse:272", dsp.window.drag(), { mouse = true })
bind("mouse:273", dsp.window.resize(), { mouse = true })

bind("Left", dsp.focus({ workspace = "r-1" }))
bind("Right", dsp.focus({ workspace = "r+1" }))
bind("Up", dsp.focus({ direction = "up" }))
bind("Down", dsp.focus({ direction = "down" }))

for _, direction in ipairs({ "left", "right", "up", "down" }) do
    bind("SHIFT + " .. direction, dsp.window.move({ direction = direction }))
end

local function bind_workspace_move(key, workspace)
    bind("CTRL + " .. key, dsp.window.move({ workspace = workspace, follow = true }))
    bind("CTRL + SHIFT + " .. key, dsp.window.move({ workspace = workspace, follow = false }))
end

bind_workspace_move("Left", "r-1")
bind_workspace_move("Up", "r-1")
bind_workspace_move("Right", "r+1")
bind_workspace_move("Down", "r+1")

for workspace = 1, 10 do
    local key = tostring(workspace % 10)
    bind(key, dsp.focus({ workspace = workspace }))
    bind_workspace_move(key, workspace)
    bind("SHIFT + " .. key, dsp.window.move({ workspace = workspace }))
end

hl.bind("Print", dsp.exec_cmd(desktop .. " screenshot region"))
hl.bind("SHIFT + Print", dsp.exec_cmd(desktop .. " screenshot screen"))
hl.bind("SUPER + Print", dsp.exec_cmd(desktop .. " screenshot screen"))
hl.bind("SUPER + SHIFT + Print", dsp.exec_cmd(desktop .. " screenshot region"))

local function media(key, command, repeating)
    hl.bind(key, dsp.exec_cmd(command), { locked = true, repeating = repeating })
end

media("XF86AudioRaiseVolume", desktop .. " media volume up", true)
media("XF86AudioLowerVolume", desktop .. " media volume down", true)
media("XF86AudioMute", desktop .. " media volume mute", false)
media("XF86AudioMicMute", desktop .. " media mic mute", false)
media("XF86MonBrightnessUp", desktop .. " media brightness up", true)
media("XF86MonBrightnessDown", desktop .. " media brightness down", true)

if os.execute("command -v playerctl >/dev/null 2>&1") then
    media("XF86AudioPlay", "playerctl play-pause", false)
    media("XF86AudioPause", "playerctl play-pause", false)
    media("XF86AudioNext", "playerctl next", false)
    media("XF86AudioPrev", "playerctl previous", false)
end

hl.window_rule({
    name = "center-file-dialogs",
    match = { class = "^(org\\.kde\\.dolphin|xdg-desktop-portal-.*)$", float = true },
    center = true,
})

hl.layer_rule({
    name = "waybar-blur",
    match = { namespace = "waybar" },
    blur = true,
    ignore_alpha = 0.08,
})

hl.window_rule({
    name = "spotlight",
    match = { class = "^local[.]grekarch[.]Spotlight$" },
    float = true,
    center = true,
    rounding = 20,
    border_size = 0,
})

hl.window_rule({
    name = "wallpaper-carousel-fullscreen",
    match = { class = "^local\\.dotfiles\\.WallpaperPicker$" },
    fullscreen = true,
})

hl.layer_rule({
    name = "rofi-backdrop-blur",
    match = { namespace = "rofi" },
    blur = true,
    ignore_alpha = 0.08,
})

hl.layer_rule({
    name = "tide-island-native-morph",
    match = { namespace = "^tide-island$" },
    no_anim = true,
})

-- Settings manages these preferences independently of the wallpaper theme.
local preferences = io.open(configHome .. "/hypr/desktop-preferences", "r")
if preferences then
    local touchpad = {}
    for line in preferences:lines() do
        local key, value = line:match("^([^=]+)=([%w.]+)$")
        local output = key and key:match("^scale:(.+)$")
        if output then
            local scale = tonumber(value)
            if value == "auto" or scale == 1 or scale == 1.25 or scale == 1.5 or scale == 2 then
                hl.monitor({ output = output, mode = "preferred", position = "auto", scale = scale or "auto" })
            end
        elseif (key == "natural_scroll" or key == "tap_to_click") and (value == "true" or value == "false") then
            touchpad[key] = value == "true"
        end
    end
    preferences:close()
    hl.config({ input = { touchpad = touchpad } })
end

hl.window_rule({
    name = "desktop-terminal-panels",
    match = { class = "^local[.]dotfiles[.](Settings|Connectivity)$" },
    float = true,
    center = true,
    size = "850 545",
})

-- Personal overrides load last and survive reinstallation.
local custom = configHome .. "/hypr/local.lua"
local file = io.open(custom, "r")
if file then
    file:close()
    dofile(custom)
end

-- Apply the selected game plan over the user's normal appearance until it is turned off.
local stateHome = os.getenv("XDG_STATE_HOME") or (os.getenv("HOME") .. "/.local/state")
local gamePlan = io.open(stateHome .. "/grekarch/ultimate-game-mode.json", "r")
if gamePlan then
    gamePlan:close()
    hl.config({ animations = { enabled = false },
                decoration = { blur = { enabled = false }, shadow = { enabled = false } } })
end
