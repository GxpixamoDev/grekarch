"use strict";

const previews = {
  aegean: {
    title: "Aegean", caption: "The Fastfetch terminal",
    alt: "A Greek temple above the Aegean Sea with Fastfetch open in a wallpaper-themed Kitty terminal"
  },
  "blue-hour": {
    title: "Blue Hour", caption: "Searchable terminal settings",
    alt: "The GreakArch Settings interface over a twilight mountain lake with blue window accents"
  },
  ember: {
    title: "Ember", caption: "The crowned Start menu",
    alt: "The Start menu over the Ember dunes with a peach mountain and green laurel above its search field"
  }
};
const installer = "curl -fsSL https://grekarch.playhelium.click/install | sh";
const modes = {
  preview: {
    heading: "Try the installer first.",
    description: "Run the terminal wizard on Linux as your regular user. Explore the account, region and storage screens with a sample disk.",
    command: installer + " -s -- --preview"
  },
  arch: {
    heading: "Start from the Arch ISO.",
    description: "Boot the official x86_64 Arch Linux live ISO, connect to the internet and run this as root. The wizard reuses the ISO network settings and lets you review storage changes before installation.",
    command: installer
  },
  dotfiles: {
    heading: "Bring GreakArch to Hyprland.",
    description: "Install the desktop dependencies from the guide, then run this as your regular user. You’ll need Hyprland 0.57+, systemd, working Wayland graphics and Python 3.11+. The installer backs up the configuration files it replaces.",
    command: installer + " -s -- --apply"
  }
};

const byId = id => document.getElementById(id);
const desktopImage = byId("desktop-image");
const fullPreview = byId("full-preview");
const command = byId("command");
let resetCopy;

function showPreview(name) {
  const {title, caption, alt} = previews[name];
  desktopImage.src = "assets/desktop-" + name + ".webp";
  desktopImage.alt = alt;
  byId("shot-title").textContent = title;
  byId("shot-caption").textContent = caption;
  fullPreview.href = desktopImage.src;
  fullPreview.dataset.title = title + " desktop preview";
  fullPreview.dataset.alt = alt;
  fullPreview.setAttribute("aria-label", "Open the full " + title + " desktop preview");
}

function showMode(name) {
  const {heading, description, command: text} = modes[name];
  byId("install-heading").textContent = heading;
  byId("install-description").textContent = description;
  command.textContent = text;
  window.clearTimeout(resetCopy);
  byId("copy-label").textContent = "Copy";
}

function bindPicker(name, update) {
  const controls = document.querySelectorAll('input[name="' + name + '"]');
  for (const input of controls) {
    input.addEventListener("change", () => update(input.value));
  }
  const sync = () => update(Array.from(controls).find(input => input.checked).value);
  sync();
  window.addEventListener("pageshow", sync);
}

bindPicker("wallpaper", showPreview);
bindPicker("mode", showMode);

const viewer = byId("viewer");
for (const link of document.querySelectorAll("[data-preview]")) {
  link.addEventListener("click", event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || !viewer.showModal) return;
    event.preventDefault();
    byId("large-image").src = link.href;
    byId("large-image").alt = link.dataset.alt;
    byId("viewer-title").textContent = link.dataset.title;
    viewer.showModal();
  });
}
byId("close-viewer").addEventListener("click", () => viewer.close());
viewer.addEventListener("click", event => {
  if (event.target !== viewer) return;
  const box = viewer.getBoundingClientRect();
  if (event.clientX < box.left || event.clientX > box.right ||
      event.clientY < box.top || event.clientY > box.bottom) viewer.close();
});

byId("copy").addEventListener("click", async () => {
  const text = command.textContent;
  let result;
  try {
    await navigator.clipboard.writeText(text);
    result = "Copied";
  } catch {
    const selection = window.getSelection();
    const range = document.createRange();
    range.selectNodeContents(command);
    selection.removeAllRanges();
    selection.addRange(range);
    result = "Selected";
  }
  if (command.textContent !== text) return;
  byId("copy-label").textContent = result;
  window.clearTimeout(resetCopy);
  resetCopy = window.setTimeout(() => { byId("copy-label").textContent = "Copy"; }, 2400);
});
document.documentElement.classList.add("enhanced");
