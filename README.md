# GreakArch

<img src="config/grekarch/emblem.svg" alt="GreakArch laurel and peak" width="128">

GreakArch is a Greek-themed Arch Linux desktop built around Hyprland. Its Aegean wallpaper sets the colors for window borders, Waybar, Rofi, Kitty and the lock screen. Blue Hour and Ember are also bundled. [Explore the desktop gallery](https://grekarch.playhelium.click/#desktop).

## Install

### Install a new Arch system

Boot the [official x86_64 Arch Linux ISO](https://archlinux.org/download/), connect it to the internet and run this on the local console as the live ISO's root user.

```sh
curl -fsSL https://grekarch.playhelium.click/install | sh
```

The ArchHelix-style terminal installer asks for your account, region and storage layout. Choose an empty disk, unallocated space alongside another OS, a specific partition, or Arch's manual editor. The review shows what will be erased. For a guided installation, enter the displayed device path to confirm. Manual mode opens the archinstall editor, which also offers encryption and graphics driver choices.

<img src="artwork/installer-preview.png" alt="The GreakArch terminal installer with the wallpaper gold, brown and ivory palette" width="720">

Its centered menus use arrow keys, Enter and Esc. The installer palette is warm brown, gold and ivory, taken from the original desktop wallpaper.

The installer uses the current ISO connection, installs the [desktop packages](packages/desktop-arch.txt) and applies the release's dotfiles to the new account before reboot. It carries iwd, networkd and NetworkManager profiles directly to the new system. An enterprise network that refers to separate certificate or key files also needs those files at their configured paths. The target uses greetd with a wallpaper-themed hyprlogin. The first session includes Waybar, the wallpaper picker, the recorder and OBS, LazyVim, Fastfetch, cliamp, Instagram CLI and Codex CLI. Chromium opens web links by default. The installer builds the themed Cutefish Files and Tide Island and installs Ark for archives. A GRUB installation also gets the GreakArch boot theme.

Try the same terminal wizard using an example disk and network. This preview works without root or a graphical session.

```sh
curl -fsSL https://grekarch.playhelium.click/install | sh -s -- --preview
```

On the live ISO, use `--arch-dry-run` to pass the selected configuration to archinstall's simulator. It requires internet access to Arch mirrors, GitHub and npm. Use a current ISO with archinstall 4.5. Package caches, installed applications and updates need additional space beyond the storage screen's minimum.

### Install on an existing desktop

Use a normal desktop account with **Hyprland 0.57 or newer**, a working Wayland graphics driver, systemd and Python 3.11 or newer. Arch Linux with Hyprland 0.57.2 is the tested environment. Other Linux distributions can use the same configuration when they provide compatible packages. Choose your distribution's installation instructions for Hyprland. [Hyprland installation guide](https://wiki.hypr.land/0.57.0/getting-started/installation/)

On x86_64 Arch, run this from a terminal as your desktop user. Pacman updates the system and installs the desktop packages with sudo. The installer then builds the custom applications as your user, applies the dotfiles and sets the browser and file-manager defaults. Allow several minutes for the first build. On other Linux distributions this command applies the dotfiles and uses the dependencies you installed.

```sh
curl -fsSL https://grekarch.playhelium.click/install | sh
```

The script downloads a versioned release, checks its SHA-256 digest, and applies the same installer used by a clone. To preview the file changes or restore the latest installation, use one of these commands.

```sh
curl -fsSL https://grekarch.playhelium.click/install | sh -s -- --dry-run
curl -fsSL https://grekarch.playhelium.click/install | sh -s -- --restore
```

Use `--apply` explicitly for a configuration-only installation on any supported desktop.

### Install from a clone or archive

1. Clone the repository, or extract the release archive and open its directory.

   ```sh
   git clone https://github.com/GxpixamoDev/grekarch.git
   cd grekarch
   ```
2. For the complete desktop on x86_64 Arch, run the following in your terminal.

   ```sh
   ./installer/desktop-install
   ```

   On other distributions, install Hyprland, Wayland-capable Rofi, Kitty, Waybar, Dunst, libnotify, swaybg, GdkPixbuf, GLib, util-linux, procps, xdg-utils and a graphical file manager. A Nerd Font and Font Awesome supply icons. Without them, the menu and bar use text labels.
3. For a configuration-only installation, check dependencies, preview the file changes, then apply.

   ```sh
   ./install.sh --check
   ./install.sh --dry-run
   ./install.sh --apply
   ```

4. Select **Hyprland** in your existing login manager. If you already use Hyprland, sign out and back in after saving your work.

The full Arch install identifies itself as **GreakArch**. On an existing Arch installation, run `sudo ./installer/brand-system` from the checkout to apply the system name and icon.

The installer copies editable files under `$XDG_CONFIG_HOME` (normally `~/.config`). You can remove the extracted folder afterward. It backs up each collision under `$XDG_STATE_HOME/hypr-desktop` (normally `~/.local/state/hypr-desktop`). If a component directory is itself a symlink, the installer saves the link as a unit and builds a private directory. Unrelated files in ordinary directories stay in place.

Run `./install.sh --restore` from any copy of the release to undo the most recent installation for this config directory. It restores original files and symlinks, and retains displaced files in the backup's `after` directory. Package installations and preferences written by applications during a session are managed separately.

### Update your dotfiles

Open **Settings → System and packages → Update GreakArch dotfiles**, or search Settings for **dotfiles**. The updater downloads the latest stable release, verifies the archive and installs new or updated stock files. It lists customizations it keeps and backs up the files it replaces.

From a terminal, run `~/.config/grekarch/updatedots.sh`. Add `--dry-run` to preview the changes. If your installation predates this setting, run the following once as your desktop user.

```sh
curl -fsSL https://grekarch.playhelium.click/install | sh -s -- --update
```

## First session

Open **Start → Instagram**, select **Sign in** and enter your Instagram details in the app. The launcher opens the unofficial client in a themed Kitty window. To use the same client from a shell, run `~/.local/bin/instagram-cli chat` or `~/.local/bin/instagram-cli feed`. The full Arch desktop installation sets it up automatically. For a dotfiles-only installation, select Instagram in Start to install it, or run `~/.config/grekarch/instagram --install` with Node.js 22+ and npm available.

| Shortcut | Action |
| --- | --- |
| Super + Tab | Open Start. Optimize is second and Power is third. |
| Alt + Tab | Find an open window by title or app, then press Enter to focus it. |
| Super + Space | Open Spotlight Search |
| Super + Return / E | Open Kitty or the file manager |
| Super + Ctrl + W | Choose or import a wallpaper |
| Super + Left / Right | Switch workspaces |
| Super + Ctrl + arrow or number | Move the current window and follow it. Add Shift to stay. |
| Super + Print / Super + Shift + Print | Capture all displays or select a region |
| Super + R / Super + Ctrl + R | Open the recorder or start and stop recording |
| Super + Alt + R | Save a clip while the replay buffer is running |
| Super + L / Super + Slash | Lock the session or list all shortcuts |

Press **Super + Space** to open Spotlight in Rofi. Type an app name, use the arrow keys to select it and press Enter to launch it. Esc closes the menu. Spotlight lists installed apps only and leaves your files out of search.

Type `search: arch linux` to search Google or `search: github.com` to open a website directly. Spotlight sends the query to your default browser when you press Enter.

Type `(48 + 12) / 4` or `5 km to mi` to calculate, then press Enter to copy the result. Type `note Pick up the adapter` and press Enter to append a timestamped line to **GreakArch Notes.md** in your Documents folder.

Open **Start → Optimize → Task Manager** for live CPU and memory use. Press **c** or **m** to sort, **/** to find a process and **e** to request that one of your processes exit. Confirm with **y**. The task manager runs only while its window is open.

The volume, microphone mute and display brightness keys show a brief meter in the wallpaper accent color. Laptop brightness works with brightnessctl or the active systemd-logind session. The wallpaper carousel keeps nearby cards ready while you browse, stays warm for 90 seconds after closing, then releases its WebKit processes. Thumbnail previews stay cached on disk for the next launch.

**Ultimate Game Mode** selects the system's performance power profile where available and turns off Hyprland animations, blur and shadows. Turn it off from Optimize to restore your configured effects and previous power profile. You can also choose it under **Settings → Power and session → Power profile**. The ISO installs `power-profiles-daemon`. On hardware without a performance profile the menu reports that only the desktop settings were applied. Higher sustained power use can shorten battery life.

**Reclaim cached memory** asks the kernel to reclaim up to half of your user session's inactive file cache, capped at 256 MiB per request. The menu shows the observed change. This is most useful under memory pressure because applications can otherwise reuse the cache. **Trim SSD free space** runs the system's trim service on supported filesystems and may prompt for authentication.

Open **Start → Setup / Settings**, or click the three dots in Waybar, for Settings. Use the arrow keys to browse categories, Tab to switch panes, or type to search every setting. Narrow terminals show one pane at a time. Every monitor starts with its preferred mode and automatic scaling. **Display → Display scale** lists the actual connectors and saves the chosen scale per display. Use `hypr/local.lua` in your config directory for keyboard layout, monitor positioning or other personal overrides. Hyprland loads it last.

Click the crowned GreakArch logo at the far left of Waybar to open Start. The same emblem sits above the menu’s search field. Both peaks and both laurels use the current wallpaper’s two accent colors. Right-click it for shortcuts or middle-click it to open the file manager.

Waybar detects system batteries and follows the active network interface. A Bluetooth adapter can appear after login. With Tide Island installed, the island supplies the clock; otherwise Waybar displays it. For network controls, the desktop uses NetworkManager's `nmtui` when NetworkManager is running, iwd tools on iwd Wi-Fi, and network status tools on wired-only machines.

## Optional features

| Feature | Install or enable |
| --- | --- |
| Blur-backed wallpaper cards | GTK 4.10+, PyGObject and the WebKitGTK 6.0 typelib. The basic Rofi picker also supports importing by path. Install `awww` for animated transitions. |
| Audio and Bluetooth | PipeWire, pipewire-pulse, WirePlumber, `pactl`, pavucontrol and BlueZ. Enable Bluetooth using your distribution's service settings. `bluetui` and `impala` are optional terminal interfaces. |
| Screenshots and recording | Grim, Slurp and wl-clipboard for screenshots. For recording, install GPU Screen Recorder with `gsr-cli`, PipeWire and xdg-desktop-portal-hyprland. Hardware H.264 is preferred, with software fallback where supported. OBS Studio adds scenes, filters and streaming. |
| Lock, idle and media keys | hyprlock and hypridle, plus brightnessctl for supported backlights and playerctl for media controls |
| Theme-aware applications | Fastfetch, cliamp, Chromium with its GTK appearance option, or Neovim with the included LazyVim starter. LazyVim downloads plugins on first use. The GTK integration selects a wallpaper-derived theme through GSettings when available. |
| File manager and island | The full install opens Cutefish Files with Super + E and starts Tide Island. Waybar supplies the clock when Tide Island is unavailable. |

In Cutefish Files, right-click empty space to create a folder or text file. Delete moves the selection to Trash, where Restore returns it to its original location. Shift + Delete asks for confirmation before permanent removal. Ctrl + Shift + N creates a folder and Ctrl + F searches from the current folder.

Right-click selected files or folders and choose **Create archive…**. Pick a format in Rofi, then accept or edit the suggested name. Press Enter twice to use the default ZIP and name. The archive appears beside the selected items with the extension added automatically. Choose **More options in Ark…** for advanced settings. Right-click an archive to extract it here or choose a destination.

GTK menus, Cutefish menus and Qt applications using the installed Kvantum style use the wallpaper palette. Reopen an application to refresh cached menu colors.

Screenshots go to **Pictures/Screenshots**. Recordings and replay clips go to **Videos/Recordings**. Both respect the configured XDG user directories when the corresponding lookup tool or config is available.

To import an image directly, run the following command inside Hyprland.

```sh
"${XDG_CONFIG_HOME:-$HOME/.config}/hypr/wallpaper" "$HOME/Pictures/my-wallpaper.jpg"
```

Imported pictures and generated palettes stay in the user's config directory. The carousel can move imported pictures to Trash. Both starter backgrounds remain available.

## Verification and credits

Run `python3 -m unittest discover -s tests -v` as a regular user. The tests use temporary homes, check installation and rollback, and exercise laptop and desktop hardware layouts. When available, Hyprland verifies the installed profile and Lua checks the monitor rules.

The Omarchy-derived settings retain their upstream MIT notice. The Neovim starter retains its Apache 2.0 license. Component-specific notices and source versions are listed in [CREDITS.md](CREDITS.md).
