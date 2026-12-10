vim.env.PATH = vim.fn.expand("~/.local/bin") .. ":" .. vim.env.PATH
-- bootstrap lazy.nvim, LazyVim and your plugins
require("config.lazy")
