const pictograms = {
  search: "M21 21l-5-5 M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0",
  arrow: "M4 12h16m-7-7 7 7-7 7",
  left: "M20 12H4m7-7-7 7 7 7",
  up: "M12 20V4m-7 7 7-7 7 7",
  next: "m9 6 6 6-6 6",
  down: "m6 9 6 6 6-6",
  external: "M5 19 19 5M6 5h13v13",
  heart:
    "M20.5 4.8a5.7 5.7 0 0 0-8.5.7 5.7 5.7 0 0 0-8.5-.7C-2 10.5 7 17.5 12 21c5-3.5 14-10.5 8.5-16.2Z",
  globe:
    "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2c-6 5-6 15 0 20 6-5 6-15 0-20Z",
  moon: "M21 13A9 9 0 1 1 11 3a7 7 0 0 0 10 10Z",
  sun: "M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 1v2m0 18v2M1 12h2m18 0h2M4 4l1.5 1.5M20 20l-1.5-1.5M4 20l1.5-1.5M20 4l-1.5 1.5",
  user: "M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4.5 21v-2a5 5 0 0 1 5-5h5a5 5 0 0 1 5 5v2",
  pin: "M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0ZM15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  bag: "M5 7h14l1.5 14h-17zM9 9V5a3 3 0 0 1 6 0v4",
  cart: "M2 3h3l3 13h11l3-9H6M10 20a1 1 0 1 1-2 0 1 1 0 1 1 2 0M19 20a1 1 0 1 1-2 0 1 1 0 1 1 2 0",
  home: "M3 10 12 3l9 7v11h-6v-7H9v7H3Z",
  list: "M6 3h12a2 2 0 0 1 2 2v17l-4-2-4 2-4-2-4 2V5a2 2 0 0 1 2-2ZM8 8h8M8 12h6m-6 4h4",
  menu: "M3 6h18M3 12h18M3 18h18",
  plus: "M5 12h14M12 5v14",
  minus: "M5 12h14",
  close: "M6 6l12 12M6 18 18 6",
  check: "m4 12 5 5L20 6",
  star: "m12 2 3 6.3 7 1-5 5 1.2 7-6.2-3.4-6.2 3.4 1.2-7-5-5 7-1z",
  filter: "M3 6h4m4 0h10M3 18h10m4 0h4M3 12h10m4 0h4M7 4v4m6 2v4m0 2v4",
  eye: "M2 12Q12-3 22 12 12 27 2 12ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  hide: "M3 3l18 18M6 6Q3 9 2 12q6 8 14 6m-6-13q7-1 12 7l-3 3m-9-5a3 3 0 0 0 4 4",
  clock: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 6v6l4 2",
  trash: "M3 6h18m-16 0 1 15h12l1-15M9 6V3h6v3m-5 4v7m4-7v7",
  grid: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  dish: "M2 18h20M3 15a9 9 0 0 1 18 0ZM12 6V3M10 3h4",
  exit: "M10 4H4v16h6M8 12h13l-4-4m4 4-4 4",
  edit: "M3 21l5-1L21 7l-4-4L4 16zM14 6l4 4",
};
const icon = (name, size = 20) =>
  `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="${name === "star" ? "currentColor" : "none"}" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><path d="${pictograms[name]}"/></svg>`;
const wrap = (html, cls = "") =>
  `<div class="container page ${cls}">${html}</div>`;
const label = (s) => esc(t(s));
const attrs = (s) => `title="${label(s)}" aria-label="${label(s)}"`;
const control = (act, s, p, id = "") =>
  `<button type="button" class="icon-button" data-ui="${act}" data-id="${esc(id)}" ${attrs(s)}>${icon(p)}</button>`;
const initials = () =>
  `<span class="avatar">${esc(
    user.name
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((n) => n[0])
      .join("")
      .toUpperCase(),
  )}</span>`;
const title = (s) => `<h2>${label(s)}</h2>`;
const empty = (s = "Nothing here yet", symbol = "bag") =>
  `<section class="empty"><span>${icon(symbol, 36)}</span>${title(s)}<a href="#menu" class="primary">${label("Explore menu")} ${icon("arrow")}</a></section>`;
const closeControl = () => control("dismiss", "Close", "close");
const safeStore = (key, value) => {
  try {
    if (value !== undefined)
      localStorage.setItem("foodexpress-" + key, JSON.stringify(value));
    return JSON.parse(localStorage.getItem("foodexpress-" + key) || "[]");
  } catch {
    return [];
  }
};
const group = (id) => foods.find((x) => x.food_id === id);
const cartSize = () => cart.items.reduce((n, i) => n + Number(i.quantity), 0);
const photo = (f, cls = "") =>
  `<img referrerpolicy="no-referrer" class="food-img ${cls}" loading="lazy" decoding="async" src="${esc(source(f || {}))}" alt="${esc(f?.name || "")}">`;
const navLink = (path, s, shape) =>
  `<a href="#${esc(path)}" ${location.hash.split(/[/?]/)[0] === "#" + path || (!location.hash && path === "home") ? 'aria-current="page"' : ""}>${icon(shape)}<span>${label(s)}</span></a>`;
const motionOK = () => !matchMedia("(prefers-reduced-motion: reduce)").matches;
let observer;
function reveal() {
  document.querySelectorAll(".food-img").forEach((img) => {
    if (img.complete) img.classList.add("ready");
  });
  if (!motionOK() || !window.IntersectionObserver) return;
  observer?.disconnect();
  observer = new IntersectionObserver((entries) =>
    entries.forEach(({ target, isIntersecting }) => {
      if (isIntersecting) {
        target.classList.add("arrive");
        observer.unobserve(target);
      }
    }),
  );
  document
    .querySelectorAll(".shelf:not(.arrive)")
    .forEach((s) => observer.observe(s));
}
document.addEventListener(
  "load",
  (e) => {
    if (e.target.tagName === "IMG") e.target.classList.add("ready");
  },
  true,
);
