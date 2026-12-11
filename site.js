"use strict";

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
const command = byId("command");
let resetCopy;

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

bindPicker("mode", showMode);

const viewer = byId("viewer");
const largeImage = byId("large-image");
const thumbnails = new Map(Array.from(document.querySelectorAll(".preview-card"), card => [card.href, card.querySelector("img").src]));
largeImage.addEventListener("load", () => largeImage.classList.add("loaded"));
for (const link of document.querySelectorAll("[data-preview]")) {
  link.addEventListener("click", event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || !viewer.showModal) return;
    event.preventDefault();
    byId("viewer-original").href = link.href;
    byId("viewer-thumbnail").src = thumbnails.get(link.href) || link.href;
    largeImage.alt = link.dataset.alt;
    largeImage.classList.remove("loaded");
    largeImage.src = link.href;
    if (largeImage.complete && largeImage.naturalWidth > 0) largeImage.classList.add("loaded");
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

const mast = document.querySelector(".mast");
const menu = byId("mobile-menu");
const navigation = byId("main-nav");
const smallScreen = matchMedia("(max-width: 780px)");
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");

function setMenu(open) {
  navigation.classList.toggle("open", open);
  menu.setAttribute("aria-expanded", String(open));
  menu.setAttribute("aria-label", open ? "Close navigation" : "Open navigation");
}
menu.addEventListener("click", () => setMenu(menu.getAttribute("aria-expanded") === "false"));
navigation.addEventListener("click", () => setMenu(false));
smallScreen.addEventListener("change", () => setMenu(false));
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && menu.getAttribute("aria-expanded") === "true") {
    setMenu(false);
    menu.focus();
  }
});

function dockHeader() {
  if (scrollY > 64) mast.classList.add("docked");
  else if (scrollY < 20) mast.classList.remove("docked");
}
window.addEventListener("scroll", dockHeader, {passive: true});
dockHeader();

const reel = byId("gallery-reel");
const previous = document.querySelector('[data-dir="-1"]');
const next = document.querySelector('[data-dir="1"]');

function updateGalleryControls() {
  previous.disabled = reel.scrollLeft < 2;
  next.disabled = reel.scrollLeft + reel.clientWidth >= reel.scrollWidth - 2;
}
function advanceGallery(direction) {
  const step = reel.children[1].offsetLeft - reel.children[0].offsetLeft;
  reel.scrollBy({left: direction * step, behavior: reducedMotion.matches ? "instant" : "smooth"});
}
previous.addEventListener("click", () => advanceGallery(-1));
next.addEventListener("click", () => advanceGallery(1));
reel.addEventListener("keydown", event => {
  if (event.target === reel && ["ArrowLeft", "ArrowRight"].includes(event.key)) {
    event.preventDefault();
    advanceGallery(event.key === "ArrowLeft" ? -1 : 1);
  }
});
reel.addEventListener("scroll", updateGalleryControls, {passive: true});
window.addEventListener("resize", updateGalleryControls);
updateGalleryControls();

if ("IntersectionObserver" in window) {
  const observer = new IntersectionObserver(entries => {
    for (const {target, isIntersecting, intersectionRatio} of entries) {
      if (!isIntersecting) target.classList.remove("in-view");
      else if (intersectionRatio >= 0.1) target.classList.add("in-view");
    }
  }, {threshold:[0, 0.1]});
  document.querySelectorAll(".section-head, .preview-card, .workflow-grid > div, .section-intro, .install-grid")
    .forEach(node => observer.observe(node));
}
document.documentElement.classList.add("enhanced");
