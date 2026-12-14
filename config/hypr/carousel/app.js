"use strict";

const { items, selected, accent, version } = window.wallpaperCatalog;
const stage = document.querySelector("#stage");
const name = document.querySelector("#name");
const collection = document.querySelector("#collection");
const position = document.querySelector("#position");
const backdrop = [...document.querySelectorAll(".backdrop > div")];
let backgroundLayer = null;
let backgroundRequest = 0;
let queuedBackground = null;
let fading = false;
const previous = document.querySelector("#previous");
const next = document.querySelector("#next");
const apply = document.querySelector("#apply");
const trash = document.querySelector("#delete");
const status = document.querySelector("#picker-status");
let index = Math.max(0, selected);
let applied = false;
let trashPending = false;
let activeIndex = selected;

if (accent) document.documentElement.style.setProperty("--accent", accent);

const cards = items.map((item, i) => {
  const button = document.createElement("button");
  const image = document.createElement("img");
  const soft = document.createElement("img");
  image.className = "sharp";
  soft.className = "soft";
  button.type = "button";
  button.className = "card";
  button.tabIndex = -1;
  button.setAttribute("aria-label", item.name);
  image.alt = "";
  soft.alt = "";
  button.append(soft, image);
  button.addEventListener("click", () => {
    if (i !== index) render(i);
  });
  button.addEventListener("dblclick", () => {
    if (i === index) applySelection();
  });
  stage.append(button);
  return { button, image, soft };
});

function send(action, item = null) {
  window.webkit.messageHandlers.picker.postMessage(JSON.stringify({ action, item }));
}

function render(selectedIndex) {
  if (!items.length || applied || trashPending) return;
  index = (selectedIndex + items.length) % items.length;

  cards.forEach(({ button, image, soft }, i) => {
    let offset = i - index;
    if (offset > items.length / 2) offset -= items.length;
    if (offset < -items.length / 2) offset += items.length;
    button.dataset.slot = offset < -2 ? "before" : offset > 2 ? "after" : String(offset);
    button.setAttribute("aria-current", i === index ? "true" : "false");
    button.setAttribute("aria-hidden", Math.abs(offset) > 2 ? "true" : "false");
    const distance = Math.abs(offset);
    if (distance <= 1 && !image.hasAttribute("src")) image.src = `thumb/${version}/${i}/sharp`;
    if (distance <= 2 && !soft.hasAttribute("src")) soft.src = `thumb/${version}/${i}/soft`;
    // Keep one card beyond each visible tier for the outgoing transition.
    if (distance > 2 && image.hasAttribute("src")) image.removeAttribute("src");
    if (distance > 3 && soft.hasAttribute("src")) soft.removeAttribute("src");
  });

  const item = items[index];
  trash.disabled = !item.removable || items.length < 2;
  crossfadeBackground(cards[index].image);
  name.textContent = item.name;
  collection.textContent = index === activeIndex ? "Currently applied" : item.collection;
  position.textContent = `${index + 1} / ${items.length}`;
}

function crossfadeBackground(image) {
  const request = ++backgroundRequest;
  queuedBackground = null;
  const url = image.src;
  image.decode().then(() => {
    if (request !== backgroundRequest) return;
    queuedBackground = url;
    showBackground();
  }).catch(() => {});
}

function showBackground() {
  if (fading || !queuedBackground) return;
  const url = queuedBackground;
  queuedBackground = null;
  if (backgroundLayer?.dataset.source === url) return;

  const outgoing = backgroundLayer;
  const incoming = outgoing === backdrop[0] ? backdrop[1] : backdrop[0];
  incoming.style.setProperty("--preview", `url("${url}")`);
  incoming.dataset.source = url;
  incoming.style.zIndex = "1";
  backgroundLayer = incoming;
  if (!outgoing || document.visibilityState === "hidden") {
    outgoing?.classList.remove("visible");
    incoming.classList.add("visible");
    return;
  }

  fading = true;
  outgoing.style.zIndex = "0";
  // Commit the transparent layer before starting its opacity transition.
  void getComputedStyle(incoming).opacity;
  incoming.classList.add("visible");
  window.setTimeout(() => {
    outgoing.classList.remove("visible");
    fading = false;
    showBackground();
  }, matchMedia("(prefers-reduced-motion: reduce)").matches ? 24 : 320);
}

function applySelection() {
  if (!items.length || applied || trashPending) return;
  applied = true;
  apply.disabled = true;
  send("apply", index);
}

function showStatus(message) {
  status.textContent = message || "";
  status.hidden = !message;
}

window.preparePicker = ({ selected: current, cursor = current, accent: color, message }) => {
  applied = false;
  activeIndex = current;
  apply.disabled = trashPending || !items.length;
  trash.disabled = trashPending || items.length < 2;
  document.documentElement.style.setProperty("--accent", color || "");
  showStatus(message);
  render(cursor);
};

window.trashFailed = (message) => {
  trashPending = false;
  apply.disabled = false;
  trash.disabled = !items[index]?.removable || items.length < 2;
  showStatus(message);
};

previous.addEventListener("click", () => render(index - 1));
next.addEventListener("click", () => render(index + 1));
apply.addEventListener("click", applySelection);
trash.disabled = items.length < 2;
trash.addEventListener("click", () => {
  if (trashPending || applied || !items[index]?.removable || items.length < 2) return;
  trashPending = true;
  apply.disabled = trash.disabled = true;
  showStatus("Moving wallpaper to Trash…");
  send("trash", index);
});
document.querySelector("#close").addEventListener("click", () => send("close"));
document.querySelector("#open-folder").addEventListener("click", () => send("open-folder"));
document.querySelector("#browse").addEventListener("click", () => send("browse"));

document.addEventListener("keydown", (event) => {
  switch (event.key) {
    case "ArrowLeft": render(index - 1); break;
    case "ArrowRight": render(index + 1); break;
    case "Home": render(0); break;
    case "End": render(items.length - 1); break;
    case "Escape": send("close"); break;
    case "Enter":
      if (event.target instanceof HTMLButtonElement && !event.target.classList.contains("card")) return;
      applySelection();
      break;
    default: return;
  }
  event.preventDefault();
});

if (items.length) {
  render(index);
  previous.disabled = next.disabled = items.length < 2;
} else {
  name.textContent = "No wallpapers found";
  collection.textContent = "Browse for an image";
  document.querySelector(".divider").hidden = true;
  previous.disabled = next.disabled = apply.disabled = true;
}
