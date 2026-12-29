// The menu marks the section you are reading. On small screens, a button opens it.
const menu = document.getElementById("menu");
const button = document.getElementById("menu-button");
const links = [...document.querySelectorAll("#sections a")];
const headings = links.map(link => document.getElementById(decodeURIComponent(link.hash.slice(1))));
let marked = null;

function showInMenu(link) {
  const item = link.getBoundingClientRect(), box = menu.getBoundingClientRect();
  if (item.top < box.top + 40 || item.bottom > box.bottom - 40) {
    menu.scrollTop += item.top - box.top - box.height / 2;
  }
}

function markSection() {
  const line = document.querySelector("header").offsetHeight + 40;
  let current = null;
  headings.forEach((heading, index) => {
    if (heading.getBoundingClientRect().top <= line) current = links[index];
  });
  const end = document.documentElement.scrollHeight - innerHeight;
  if (end > 0 && scrollY >= end - 2) current = links.at(-1) ?? null;
  if (current === marked) return;
  marked?.removeAttribute("aria-current");
  current?.setAttribute("aria-current", "location");
  marked = current;
  if (current) showInMenu(current);
}

function openMenu(open) {
  menu.classList.toggle("open", open);
  button.setAttribute("aria-expanded", open);
  if (open) showInMenu(marked ?? menu.querySelector("[aria-current]") ?? menu);
}

let waiting = false;
addEventListener("scroll", () => {
  if (waiting) return;
  waiting = true;
  requestAnimationFrame(() => { waiting = false; markSection(); });
}, { passive: true });
addEventListener("resize", markSection);
button.addEventListener("click", () => openMenu(!menu.classList.contains("open")));
menu.addEventListener("click", event => { if (event.target.closest("a")) openMenu(false); });
addEventListener("keydown", event => {
  if (event.key === "Escape" && menu.classList.contains("open")) { openMenu(false); button.focus(); }
});

const page = menu.querySelector("[aria-current=page]");
if (page) showInMenu(page);
markSection();
