const $ = (s) => document.querySelector(s),
  main = $("main"),
  money = FoodExpress.formatCurrency;
const esc = (x) =>
  String(x ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
const t = (s) =>
  Object.hasOwn(dictionary, s)
    ? dictionary[s][document.documentElement.lang] || s
    : s;
const link = (path, title) => `<a href="#${esc(path)}">${esc(t(title))}</a>`;
const button = (action, title, id = "", primary = false) =>
  `<button type="button" data-action="${action}" data-id="${esc(id)}" class="${primary ? "primary" : ""}">${esc(t(title))}</button>`;
let user,
  foods = [],
  favorites = [],
  cart = { items: [] },
  busy = false,
  epoch = 0,
  orders = [],
  recent = [];
const stages = [
  "Pending",
  "Confirmed",
  "Preparing",
  "Out for Delivery",
  "Delivered",
];
const address = ["house_number", "street", "city", "state", "pincode"];
const options = (list, value) =>
  list
    .map(
      (k) =>
        `<option value="${esc(k)}" ${value === k ? "selected" : ""}>${esc(t(k))}</option>`,
    )
    .join("");
const hasPhoto = (f) =>
  !!f.image_url && !f.image_url.endsWith("food-placeholder.svg");
const source = (f) =>
  f.image_url?.startsWith("https://")
    ? f.image_url
    : "/static/" + (f.image_url || "assets/images/food-placeholder.svg");
document.addEventListener(
  "error",
  (e) => {
    if (
      e.target.tagName === "IMG" &&
      !e.target.src.endsWith("food-placeholder.svg")
    )
      e.target.src = "/static/assets/images/food-placeholder.svg";
  },
  true,
);
const isAdmin = () => user?.role === "admin";
async function catalogue() {
  foods = [];
  for (let page = 1; ; page++) {
    const part = await api("/foods?page=" + page);
    foods.push(...part);
    if (part.length < 100) break;
  }
}
async function sessionState() {
  user = await api("/auth/session");
  cart = { items: [] };
  favorites = [];
  if (user)
    [cart, favorites] = await Promise.all([api("/cart"), api("/favorites")]);
}
function go(path) {
  if (location.hash === "#" + path) return render();
  location.hash = path;
}
async function submit(form) {
  const d = Object.fromEntries(new FormData(form)),
    id = form.id;
  if (id === "search" || id === "filter") return searchMenu();
  if (id === "register" || id === "login") {
    await api("/auth/" + id, "POST", d);
    orders = [];
    adminRows = [];
    recent = [];
    if (id === "register") {
      FoodExpress.showToast(t("Saved"));
      return go("login");
    }
    await sessionState();
    return go(isAdmin() ? "admin" : "menu");
  }
  if (id === "profile" || id === "address") {
    await api("/users/profile", "PUT", id === "profile" ? d : { address: d });
    await sessionState();
  } else if (id === "password") {
    await api("/users/password", "PUT", d);
    await sessionState();
    return go("login");
  } else if (id === "checkout") {
    const consent = d.sms_consent === "yes";
    delete d.sms_consent;
    const o = await api(
      "/orders",
      "POST",
      {
        delivery_address: d,
        sms_consent: consent,
        payment_method: "COD",
        version: cart.version,
        total_amount: cart.total_amount,
      },
      { "Idempotency-Key": cart.version },
    );
    cart = { items: [] };
    return go("confirmed/" + o.order_id);
  } else if (id === "editor") {
    const fid = d.food_id;
    delete d.food_id;
    for (const k of ["availability", "is_vegetarian", "featured"])
      d[k] = !!d[k];
    await api("/foods" + (fid ? "/" + fid : ""), fid ? "PUT" : "POST", d);
    await catalogue();
    FoodExpress.showToast(t("Saved"));
    return go("admin/foods");
  }
  FoodExpress.showToast(t("Saved"));
  await render();
}
async function action(b) {
  const { action: a, id } = b.dataset;
  if (a === "refresh") {
    const panel = b.closest("[data-tracking]");
    if (panel) {
      const order = await api("/orders/" + panel.dataset.tracking);
      if (panel.isConnected) panel.outerHTML = tracking(order);
      return;
    }
    if (location.hash === "#orders") return render();
    await sessionState();
    await catalogue();
    return render();
  }
  if (!user) return go("login");
  if (a === "logout") {
    await api("/auth/logout", "POST");
    await sessionState();
    orders = [];
    adminRows = [];
    recent = [];
    return go("home");
  }
  if (a === "favorite") {
    favorites = await api(
      "/favorites/" + id,
      favorites.includes(id) ? "DELETE" : "PUT",
    );
    for (const heart of document.querySelectorAll('[data-action="favorite"]')) {
      if (heart.dataset.id !== id) continue;

      heart.setAttribute("aria-pressed", String(favorites.includes(id)));
    }
    const saved = favorites.includes(id);
    FoodExpress.showToast(
      t(saved ? "Saved to favorites" : "Removed from favorites"),
    );
    if (saved) celebrate(b, "favorite");
    if (location.hash === "#favorites") await render();
    return;
  }
  if (a === "add") {
    const quantity = Number(
      b.closest(".detail")?.querySelector(".qty b")?.textContent || 1,
    );
    cart = await api("/cart/items", "POST", { food_id: id, quantity });
    celebrate(b, "cart", quantity);
    if (b.closest(".detail")) closeSheet();
    updateControls();
    header();
    FoodExpress.showToast(t("Added to cart"));

    return;
  }
  if (a === "disable" && isAdmin()) {
    await api("/foods/" + id, "DELETE");
    await catalogue();
  }
  if (a === "clear") cart = await api("/cart", "DELETE");
  if (["plus", "minus", "remove"].includes(a)) {
    const quantity =
      Number(cart.items.find((i) => i.food_id === id).quantity) +
      (a === "plus" ? 1 : -1);
    cart = await api(
      "/cart/items/" + id,
      a === "remove" || !quantity ? "DELETE" : "PUT",
      { quantity },
    );
  }
  if (["clear", "plus", "minus", "remove"].includes(a)) {
    header();
    updateControls();
    if ($("#overlay").classList.contains("cart") && $("#overlay").open) {
      const top = $("#overlay").scrollTop;
      $("#overlay").innerHTML = drawer();
      $("#overlay").scrollTop = top;
      reveal();
      const target = [...$("#overlay").querySelectorAll("[data-action]")].find(
        (el) => el.dataset.action === a && el.dataset.id === id,
      );
      (target || $("#overlay button"))?.focus({ preventScroll: true });
    }
    return;
  }
  if (a === "stop-sms") {
    await api("/orders/" + id + "/sms", "DELETE");
    b.remove();
    FoodExpress.showToast(t("SMS updates stopped"));
    return;
  }
  if (a === "cancel") await api("/orders/" + id + "/cancel", "POST");
  if (a === "advance" && isAdmin()) {
    const o = await api("/orders/" + id);
    const status = stages[stages.indexOf(o.order_status) + 1];
    if (status && t(status) === b.textContent)
      await api("/orders/" + id + "/status", "PUT", { status });
  }
  if (["advance", "cancel"].includes(a)) return go("order/" + id);
  await render();
}
async function run(b, work) {
  if (busy) return;
  busy = true;
  b.disabled = true;
  b.setAttribute("aria-busy", "true");
  try {
    await work();
  } catch (e) {
    if (
      [
        "Cart changed. Review totals",
        "Check cart availability",
        "Data changed. Refresh and retry",
      ].includes(e.message)
    ) {
      if (location.hash === "#checkout") go("cart");
      else await render();
    }
    const error = b.form?.querySelector(".form-error");
    if (error) {
      error.textContent = t(e.message);
      error.scrollIntoView({ block: "center" });
    } else FoodExpress.showToast(t(e.message), "error");
  } finally {
    busy = false;
    b.disabled = false;
    b.removeAttribute("aria-busy");
  }
}

const $$ = (s) => [...document.querySelectorAll(s)];
const overlay = $("#overlay"),
  confirmation = $("#confirm-box");
let lastPage = "",
  savedY = 0,
  restoreFocus = null;
function updateControls() {
  $$(".item-control").forEach((el) => {
    const f = group(el.dataset.item);
    if (!f) return;
    const n = String(
      cart.items.find((i) => i.food_id === el.dataset.item)?.quantity || "",
    );
    if (n === (el.querySelector(".qty b")?.textContent || "")) return;
    const active = el.querySelector(":focus")?.dataset.action;
    el.innerHTML = itemControl(f);
    if (active)
      (
        el.querySelector(`[data-action="${active}"]`) ||
        el.querySelector("button:last-child")
      )?.focus({ preventScroll: true });
  });
}
function sheet(kind, html) {
  overlay.className = kind;
  overlay.innerHTML = html;
  if (!overlay.open) overlay.showModal();
  overlay.scrollTop = 0;
  overlay.querySelector("button")?.focus({ preventScroll: true });
  reveal();
}
function resetDialog() {
  if (
    overlay.classList.contains("filters") &&
    $("#filter-slot") &&
    overlay.querySelector("#filter")
  )
    $("#filter-slot").append($("#filter"));
  overlay.close();
  overlay.replaceChildren();
  overlay.className = "";
}
function closeSheet() {
  const filter = overlay.classList.contains("filters");
  resetDialog();
  if (!filter) {
    const back = lastPage || "#menu";
    history.replaceState(null, "", back);
    header();
    if (!main.childElementCount || main.querySelector(".skeleton"))
      return render();
    window.scrollTo({ top: savedY, behavior: "instant" });
    if (restoreFocus?.isConnected) restoreFocus.focus({ preventScroll: true });
    positionNav();
  }
}
function confirmAction(el) {
  const { id, key } = el.dataset;
  const s = {
    cancel: "Cancel order",
    disable: "Deactivate",
    clear: "Clear cart",
  }[id];
  confirmation.innerHTML = `<h2 id="confirm-title">${label(s)}?</h2><div class="row">${control("back", "Close", "close")}${button(id, s, key || "", true)}</div>`;
  confirmation.showModal();
}
async function screen(page, id, params) {
  if (page === "home" || page === "main-content") return home();
  if (page === "menu") return menu(params);
  if (
    ["login", "register"].includes(page) ||
    (!user &&
      [
        "profile",
        "account",
        "confirmed",
        "orders",
        "checkout",
        "cart",
        "favorites",
        "order",
        "admin",
      ].includes(page))
  )
    return authScreen(page === "register");
  if (page === "admin" && isAdmin()) return admin(id, params);
  if (user) {
    const html = await customer(page, id);
    if (html) return html;
  }
  return wrap(`<h1>404</h1>${link("home", "Home")}`);
}
function failure(e) {
  resetDialog();
  main.innerHTML = wrap(
    `<div class="empty">${title(e.message)}${button("refresh", "Refresh")}</div>`,
  );
}
async function render() {
  const seq = ++epoch;
  const [path, query] = location.hash.slice(1).split("?"),
    [page = "home", id] = path.split("/");
  const isDish = page === "dish" && group(id),
    isCart = page === "cart" && user;
  confirmation.close();
  hideSuggestions();
  closeNav();
  if (!isAdmin() || page !== "admin") adminRows = [];
  header();
  try {
    if (isDish || isCart) {
      if (!overlay.open) {
        savedY = scrollY;
        restoreFocus = document.activeElement;
        if (
          !lastPage ||
          ["#login", "#register", "#checkout"].includes(lastPage) ||
          main.querySelector(".skeleton")
        ) {
          main.innerHTML = menu(new URLSearchParams());
          lastPage = "#menu";
          savedY = 0;
        }
      }
      if (isDish) {
        recent = [id, ...recent.filter((x) => x !== id)].slice(0, 4);
        sheet("dish", detail(isDish));
      } else {
        sheet(
          "cart",
          `<div class="drawer-head tools"><h2 id="overlay-title">${label("Cart")}</h2>${closeControl()}</div><div class="skeleton"></div>`,
        );
        const data = await api("/cart");
        if (seq !== epoch || !overlay.open) return;
        cart = data;
        sheet("cart", drawer());
        header();
      }
      return;
    }
    resetDialog();
    lastPage = location.hash || "#home";
    $("#search input").value =
      page === "menu" ? queryParams().get("q") || "" : "";
    main.innerHTML = '<div class="container skeleton"></div>';
    const html = await screen(page || "home", id, new URLSearchParams(query));
    if (seq !== epoch) return;
    main.innerHTML = html;
    header();
    adminResults();
    reveal();
    const rail = $(".categories");
    if (rail) rail.onscroll = positionNav;
    positionNav();
    window.scrollTo({ top: 0, behavior: "instant" });
    if (page === "main-content") main.focus();
  } catch (e) {
    if (seq === epoch) failure(e);
  }
}
function focusSearch() {
  closeNav();
  const input = $("#search input");
  input.focus();
  input.select();
  suggest();
}
function uiAction(b) {
  const { ui, id } = b.dataset;
  switch (ui) {
    case "focus-search":
      return focusSearch();
    case "pick":
      $("#search input").value = id;
      return $("#search").requestSubmit();
    case "next":
    case "prev": {
      const rail = $(".categories");
      return rail.scrollBy({
        left: (ui === "prev" ? -1 : 1) * rail.clientWidth * 0.8,
        behavior: motionOK() ? "smooth" : "instant",
      });
    }
    case "dismiss":
      return closeSheet();
    case "back":
      return confirmation.close();
    case "confirm":
      return confirmAction(b);
    case "eye":
      return toggleSecrets(
        b.form,
        !b.form.querySelector(".show-password").checked,
      );
    case "filters": {
      const form = $("#filter");
      sheet(
        "filters",
        `<div class="tools"><h2 id="overlay-title">${label("Filters")}</h2>${closeControl()}</div>`,
      );
      overlay.append(form);
      return;
    }
    case "drop": {
      const p = queryParams();
      p.delete(id);
      return go("menu/?" + p);
    }
    case "less":
    case "more": {
      const picker = b.closest(".qty"),
        n =
          Number(picker.querySelector("b").textContent) +
          (ui === "less" ? -1 : 1);
      picker.querySelector("b").textContent = n;
      picker.firstElementChild.disabled = n <= 1;
      picker.lastElementChild.disabled = n >= 20;
      $(".detail-action .primary span").textContent = money(
        Number(group(id).price) * n,
      );
      return;
    }
    case "sidebar":
      collapsed = !collapsed;
      $(".layout").classList.toggle("collapsed", collapsed);
      return;
    case "next-page":
    case "previous-page":
      adminPage += ui === "next-page" ? 1 : -1;
      adminResults();
      $("#lookup").focus();
      return;
  }
}
document.addEventListener("submit", (e) => {
  e.preventDefault();
  const f = e.target;
  if (!validateForm(f)) return;
  if (f.querySelector(".form-error"))
    f.querySelector(".form-error").textContent = "";
  const b = e.submitter || f.querySelector('[type="submit"]');
  run(b, async () => {
    const buttons = $$(
      'button[form="checkout"], #checkout button[type=submit]',
    );
    buttons.forEach((x) => (x.disabled = true));
    try {
      await submit(f);
    } finally {
      buttons.forEach((x) => (x.disabled = false));
    }
  });
});
document.addEventListener("click", (e) => {
  const el = e.target;
  if (!el.closest("#search")) hideSuggestions();
  if (!el.closest(".menu-toggle,#profile-menu")) closeNav();
  if (el.closest("#profile-menu")) {
    const expanded = $("#primary-navigation").classList.toggle("is-open");
    $("#profile-menu").setAttribute("aria-expanded", String(expanded));
    if (expanded) $("#primary-navigation a").focus({ preventScroll: true });
  }
  if (el.closest("#top"))
    window.scrollTo({ top: 0, behavior: motionOK() ? "smooth" : "instant" });
  if (el.matches("dialog")) {
    const r = el.getBoundingClientRect();
    if (
      e.clientX < r.left ||
      e.clientX > r.right ||
      e.clientY < r.top ||
      e.clientY > r.bottom
    )
      el === overlay ? closeSheet() : confirmation.close();
  }
  if (el.closest("a")?.hash === location.hash && overlay.open) closeSheet();
  const u = el.closest("[data-ui]");
  if (u) return uiAction(u);
  const b = el.closest("[data-action]");
  if (!b) return;
  if (b.closest("#confirm-box")) confirmation.close();
  run(b, () => action(b));
});
document.addEventListener("input", (e) => {
  const el = e.target;
  if (el.closest(".field")) validateField(el);
  if (el.matches("#search input")) suggest();
  if (["lookup", "status", "admin-sort"].includes(el.id)) {
    adminPage = 0;
    adminResults();
  }
});
document.addEventListener("change", (e) => {
  if (e.target.matches(".show-password"))
    toggleSecrets(e.target.form, e.target.checked);
  if (e.target.id === "sort") $("#filter").requestSubmit();
});
document.addEventListener("focusout", (e) => {
  if (e.target.matches(".field input")) validateField(e.target, true);
});
// Long translated prompts have less room beside the desktop account controls.
const resizePrompt = () => {
  const input = $("#search input");
  input.placeholder = t(
    input.clientWidth < (document.documentElement.lang === "en" ? 166 : 230)
      ? "Search"
      : "Search for dishes",
  );
};
if (window.ResizeObserver)
  new ResizeObserver(resizePrompt).observe($("#search input"));
$("#search input").addEventListener("focus", suggest);
document.addEventListener("focusin", (e) => {
  if (!e.target.closest("#primary-navigation,.menu-toggle,#profile-menu"))
    closeNav();
});
$("#search input").addEventListener("keydown", searchKeys);
$("#search").onfocusout = (e) => {
  if (!e.currentTarget.contains(e.relatedTarget)) hideSuggestions();
};
document.addEventListener("keydown", (e) => {
  if (overlay.open || confirmation.open) return;
  if (e.key === "Escape") {
    if ($("#primary-navigation").classList.contains("is-open"))
      ($(".menu-toggle").offsetWidth
        ? $(".menu-toggle")
        : $("#profile-menu")
      )?.focus();
    closeNav();
    hideSuggestions();
  }
  if (
    (e.key === "/" || (e.key === "k" && (e.metaKey || e.ctrlKey))) &&
    !e.target.matches("input,select,textarea,[contenteditable]")
  ) {
    e.preventDefault();
    focusSearch();
  }
});
overlay.addEventListener("cancel", (e) => {
  e.preventDefault();
  closeSheet();
});
$(".skip-link").onclick = (e) => {
  e.preventDefault();
  main.focus();
};
window.addEventListener("hashchange", render);
window.addEventListener("scroll", positionNav, { passive: true });
window.addEventListener("resize", positionNav);
$("#language-selector").addEventListener("change", async () => {
  const saved = $$("form input[name],form select[name]").map((el) => [
    el.form?.id,
    el.name,
    el.value,
    el.checked,
  ]);
  await render();
  for (const [form, name, value, checked] of saved) {
    const input = document.getElementById(form)?.elements.namedItem(name);
    if (!input) continue;
    input.value = value;
    if (input.type === "checkbox") input.checked = checked;
    if (input.type === "password") validateField(input);
  }
});
header();
Promise.all([catalogue(), sessionState()]).then(render).catch(failure);
