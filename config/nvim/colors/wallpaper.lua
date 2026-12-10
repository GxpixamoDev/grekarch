local theme_dir = vim.env.DOTFILES_THEMES or ((vim.uv.fs_realpath(vim.fn.stdpath("config")) or vim.fn.stdpath("config")):gsub("/nvim$", "/themes"))
local palette_file = theme_dir .. "/current/kitty.conf"

local function colors()
  local palette = {
    background = "#1a1b26", foreground = "#c0caf5", color1 = "#f7768e",
    color2 = "#9ece6a", color3 = "#e0af68", color4 = "#7aa2f7", color5 = "#bb9af7",
    color6 = "#7dcfff", color8 = "#565f89",
  }
  local file = io.open(palette_file)
  if file then
    for line in file:lines() do
      local key, value = line:match("^(%w+)%s+(#%x%x%x%x%x%x)%s*$")
      if key then palette[key] = value end
    end
    file:close()
  end
  return palette
end

vim.opt.termguicolors = true
vim.opt.background = "dark"
vim.cmd.highlight("clear")
if vim.fn.exists("syntax_on") == 1 then vim.cmd.syntax("reset") end
vim.cmd.runtime("colors/habamax.vim")
vim.g.colors_name = "wallpaper"

local p = colors()
local function mix(from, to, amount)
  return "#" .. table.concat(vim.tbl_map(function(i)
    local a, b = tonumber(from:sub(i, i + 1), 16), tonumber(to:sub(i, i + 1), 16)
    return ("%02x"):format(math.floor(a + (b - a) * amount + 0.5))
  end, { 2, 4, 6 }))
end
local bg, fg, accent = p.background, p.foreground, p.color4
local surface = mix(bg, fg, 0.075)
local edge = mix(bg, accent, 0.39)
local muted = mix(fg, bg, 0.35)
local function apply(groups, value)
  for _, group in ipairs(groups) do vim.api.nvim_set_hl(0, group, value) end
end
apply({ "Normal", "NormalNC" }, { fg = fg, bg = bg })
apply({ "NormalFloat", "Pmenu", "StatusLine", "TabLine", "SignColumn" }, { fg = fg, bg = surface })
apply({ "CursorLine", "ColorColumn", "TabLineFill", "StatusLineNC" }, { bg = surface })
apply({ "LineNr", "Comment", "NonText", "PmenuSbar" }, { fg = muted })
apply({ "FloatBorder", "WinSeparator", "VertSplit" }, { fg = edge, bg = surface })
apply({ "Visual", "PmenuSel", "TabLineSel", "CursorLineNr" }, { fg = accent, bg = mix(bg, accent, 0.24), bold = true })
apply({ "Search", "IncSearch" }, { fg = bg, bg = p.color3 })
apply({ "Identifier", "Title", "Function", "Directory" }, { fg = accent })
apply({ "String", "Character", "Added", "DiagnosticOk" }, { fg = p.color2 })
apply({ "Number", "Boolean", "Constant", "Changed", "DiagnosticWarn" }, { fg = p.color3 })
apply({ "Statement", "Keyword", "PreProc", "Type" }, { fg = p.color5 })
apply({ "Special", "DiagnosticInfo", "DiagnosticHint" }, { fg = p.color6 })
apply({ "Error", "Removed", "DiagnosticError" }, { fg = p.color1 })
apply({ "DiffAdd" }, { bg = mix(bg, p.color2, 0.18) })
apply({ "DiffChange" }, { bg = mix(bg, accent, 0.18) })
apply({ "DiffDelete" }, { bg = mix(bg, p.color1, 0.18) })
apply({ "DiffText" }, { bg = mix(bg, accent, 0.34) })
for i = 0, 15 do vim.g["terminal_color_" .. i] = p["color" .. i] end
