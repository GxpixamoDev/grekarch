-- Autocmds are automatically loaded on the VeryLazy event
-- Default autocmds that are always set: https://github.com/LazyVim/LazyVim/blob/main/lua/lazyvim/config/autocmds.lua
--
-- Add any additional autocmds here
-- with `vim.api.nvim_create_autocmd`
--
-- Or remove existing autocmds by their group name (which is prefixed with `lazyvim_` for the defaults)
-- e.g. vim.api.nvim_del_augroup_by_name("lazyvim_wrap_spell")

local themes = (vim.uv.fs_realpath(vim.fn.stdpath("config")) or vim.fn.stdpath("config")):gsub("/nvim$", "/themes")
local watcher = vim.uv.new_fs_event()
local pending = false
local started = watcher:start(vim.env.DOTFILES_THEMES or themes, {}, function(err, name)
  if err or name ~= "current" or pending then return end
  pending = true
  vim.schedule(function()
    pending = false
    if vim.g.colors_name == "wallpaper" then vim.cmd.colorscheme("wallpaper") end
  end)
end)
if not started then watcher:close() end
vim.api.nvim_create_autocmd("VimLeavePre", {
  callback = function() if not watcher:is_closing() then watcher:close() end end,
})
