hl.monitor({ output = "", mode = "preferred", position = "auto", scale = "auto" })
hl.config({
    input = { kb_layout = "us", touchpad = { tap_to_click = true, natural_scroll = true } },
    misc = { disable_hyprland_logo = true, disable_splash_rendering = true },
    xwayland = { enabled = false },
})

hl.on("hyprland.start", function()
    hl.exec_cmd("/usr/local/lib/dotfiles-greeter/theme.py run")
end)
