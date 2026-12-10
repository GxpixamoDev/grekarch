local theme_dir = (os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config")) .. "/themes/current"
local palette = io.open(theme_dir .. "/waybar.css", "r")
if not palette then return end
local css = palette:read("*a")
palette:close()
local accent = css:match("@define%-color%s+accent%s+#(%x%x%x%x%x%x)%s*;")
if not accent then return end

local secondary = accent
local terminal = io.open(theme_dir .. "/kitty.conf", "r")
if terminal then
    for line in terminal:lines() do
        local color = line:match("^color5%s+#(%x%x%x%x%x%x)%s*$")
        if color then
            secondary = color
            break
        end
    end
    terminal:close()
end

local border = { colors = { "rgb(" .. accent .. ")", "rgb(" .. secondary .. ")" }, angle = 40 }
hl.config({
    general = { border_size = 3, col = { active_border = border } },
    group = { col = { border_active = border } },
})
