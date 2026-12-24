const queryParams = () => new URLSearchParams(location.hash.split("?")[1]);
const guide = () => [
  "Biryani",
  "Breakfast",
  "Curries",
  "Pizza",
  "Burgers",
  "Chinese",
  "Desserts",
  "Beverages",
  "Meals",
  "Starters",
  "North Indian",
  "Street food",
];
function categories() {
  const list = [...new Set(foods.map((f) => f.category))];
  return [
    ...new Set([...guide().filter((k) => list.includes(k)), ...list.sort()]),
  ];
}
function categoryRail(active) {
  const cats = categories();
  if (!cats.length) return "";
  return `<div class="tools section-heading">${title("What's on your mind?")}<div class="arrows">${control("prev", "Previous", "left")}${control("next", "Next", "arrow")}</div></div>
 <div class="categories">${cats
   .map((c) => {
     const items = foods.filter((f) => f.category === c),
       f = items.find((x) => x.availability && hasPhoto(x)) || items[0];
     return `<a href="#menu/?category=${encodeURIComponent(c)}" ${active === c ? 'aria-current="true"' : ""}><div class="image-well">${photo(f)}</div>${label(c)}</a>`;
   })
   .join("")}</div>`;
}
function highlight(value, q) {
  if (!q) return esc(value);
  const idx = value.toLowerCase().indexOf(q.toLowerCase());
  return idx < 0
    ? esc(value)
    : esc(value.slice(0, idx)) +
        "<mark>" +
        esc(value.slice(idx, idx + q.length)) +
        "</mark>" +
        esc(value.slice(idx + q.length));
}
function dietMark(f) {
  const s = f.is_vegetarian ? "Veg" : "Non-veg";
  return `<span class="diet ${f.is_vegetarian ? "veg" : "meat"}" role="img" ${attrs(s)}></span>`;
}
const stars = (f) =>
  Number(f.rating) > 0
    ? `<span class="stars" ${attrs("Rating")}>${icon("star", 14)} ${esc(f.rating)}</span>`
    : "";
const saveHeart = (f) =>
  `<button type="button" class="icon-button heart" data-action="favorite" data-id="${esc(f.food_id)}" aria-pressed="${favorites.includes(f.food_id)}" aria-label="${label("Favorites")} · ${esc(f.name)}" title="${label("Favorites")}">${icon("heart", 19)}</button>`;
function quantity(id, n, draft = false) {
  const key = draft ? "data-ui" : "data-action";
  return `<div class="qty"><button type="button" ${key}="${draft ? "less" : "minus"}" data-id="${esc(id)}" ${attrs("Decrease quantity")} ${draft && n === 1 ? "disabled" : ""}>${icon("minus", 17)}</button><b aria-live="polite">${n}</b><button type="button" ${key}="${draft ? "more" : "plus"}" data-id="${esc(id)}" ${attrs("Increase quantity")} ${n >= 20 ? "disabled" : ""}>${icon("plus", 17)}</button></div>`;
}
function itemControl(f) {
  const n = Number(
    cart.items.find((i) => i.food_id === f.food_id)?.quantity || 0,
  );
  if (!f.availability) return `<small>${label("Unavailable")}</small>`;
  return n
    ? quantity(f.food_id, n)
    : `<button type="button" data-action="add" data-id="${esc(f.food_id)}" class="add" aria-label="${label("Add")} · ${esc(f.name)}" title="${label("Available")}">${label("Add")} ${icon("plus", 17)}</button>`;
}
function grid(list, q = "") {
  return list.length
    ? `<div class="grid">${list
        .map(
          (f) => `<article class="tile ${f.availability ? "" : "unavailable"}">
 <a href="#dish/${esc(f.food_id)}"><div class="image-well">${photo(f)}</div>
 <div class="tile-copy"><div class="tools meta"><span>${dietMark(f)} ${label(f.category)}</span>${stars(f)}</div>
 <h3>${highlight(f.name, q)}</h3><p>${esc(f.description)}</p></div></a>${saveHeart(f)}
 <div class="tools buy"><strong>${money(f.price)}</strong><div class="item-control" data-item="${esc(f.food_id)}">${itemControl(f)}</div></div></article>`,
        )
        .join("")}</div>`
    : empty();
}
function home() {
  const items = foods.filter((x) => x.availability),
    hero = items.find((x) => x.food_id === "FOOD001") || items.find(hasPhoto);
  const featured = items.filter((x) => x.featured);
  const shelf = (s, list, hash = "menu") =>
    list.length
      ? `<section class="shelf"><div class="tools section-heading">${title(s)}<a class="text-btn" href="#${hash}">${label("View all")} ${icon("arrow", 18)}</a></div>${grid(list.slice(0, 4))}</section>`
      : "";
  return `<section class="hero">
 <img class="feast" alt="" fetchpriority="high" src="/static/assets/images/feast.webp" srcset="/static/assets/images/feast-small.webp 1152w, /static/assets/images/feast.webp 2172w" sizes="(max-width:680px) 185vw, 100vw">
 <div class="container hero-inner"><div class="hero-copy"><h1>${label("Good food.")}<br><em>${label("Delivered.")}<svg viewBox="0 0 290 20" preserveAspectRatio="none" aria-hidden="true"><path d="M3 15Q100 -4 270 7Q202 6 150 18" fill="none" stroke="currentColor" stroke-width="4" stroke-linecap="round"/></svg></em></h1>
 <p>${label("From fragrant biryanis to crispy dosas, get your favourites delivered to your door.")}</p>
 <a class="primary" href="#menu">${label("Explore menu")}${icon("arrow", 21)}</a></div>
 ${hero ? `<a class="hero-tag" href="#dish/${esc(hero.food_id)}">${stars(hero)}<span>${esc(hero.name)}</span>${icon("external", 17)}</a>` : ""}</div></section>
 <div class="container home-feed"><section class="rail">${categoryRail()}</section>
 ${shelf("Featured dishes", featured.length ? featured : items)}
 ${shelf("Recently viewed", recent.map(group).filter(Boolean))}
 ${shelf(
   "Top rated",
   [...items].filter((x) => +x.rating).sort((a, b) => b.rating - a.rating),
   "menu/?sort=Rating",
 )}
 ${["Breakfast", "Andhra"]
   .map((c) =>
     shelf(
       c,
       items.filter((x) => x.category === c),
       "menu/?category=" + c,
     ),
   )
   .join("")}
 ${shelf(
   "Veg",
   items.filter((x) => x.is_vegetarian),
   "menu/?diet=Veg",
 )}
 ${shelf(
   "Recommended",
   items.filter((x) => x.price <= 150),
   "menu/?high=150",
 )}</div>`;
}
function filterForm(p) {
  const select = (key, s, list) =>
    `<label>${label(s)}<select name="${key}">${options(["All", ...list], p.get(key))}</select></label>`;
  return `<form id="filter">
 ${select("category", "category", categories())}
 ${select("diet", "Diet", ["Veg", "Non-veg"])}
 ${select("availability", "availability", ["Available", "Unavailable"])}
 <label>${label("Rating")}<select name="rating">${options(["All", "3.5+", "4+", "4.5+"], p.get("rating"))}</select></label>
 ${["low", "high"].map((k) => `<label>${label(k)} (₹)<input type="number" min="0" step=".01" inputmode="decimal" name="${k}" value="${esc(p.get(k))}"></label>`).join("")}
 <div class="row"><button type="submit" class="primary">${label("Apply")}</button><a href="#menu">${label("Reset")}</a></div></form>`;
}
function menu(p) {
  const q = (p.get("q") || "").trim(),
    c = p.get("category"),
    diet = p.get("diet"),
    rating = parseFloat(p.get("rating")),
    available = p.get("availability"),
    sort = p.get("sort");
  const valid = (k) => k && k !== "All";
  const list = foods.filter(
    (f) =>
      (!q || matches(f, q)) &&
      (!valid(c) || f.category === c) &&
      (!valid(diet) || f.is_vegetarian === (diet === "Veg")) &&
      (!valid(available) || f.availability === (available === "Available")) &&
      (!rating || Number(f.rating) >= rating) &&
      (!p.get("low") || +f.price >= +p.get("low")) &&
      (!p.get("high") || +f.price <= +p.get("high")),
  );
  if (sort === "Rating") list.sort((a, b) => b.rating - a.rating);
  else if (["Lowest", "Highest"].includes(sort))
    list.sort((a, b) => (a.price - b.price) * (sort === "Lowest" ? 1 : -1));
  else list.sort((a, b) => Number(!!b.featured) - Number(!!a.featured));
  const chips = [...p.entries()].filter(
    ([k, v]) =>
      valid(v) &&
      [
        "category",
        "q",
        "low",
        "high",
        "diet",
        "availability",
        "rating",
      ].includes(k),
  );
  return wrap(
    `<div class="tools menu-head"><h1>${label("Explore menu")}</h1><span class="muted">${list.length} ${label("dishes")}</span></div>
 <div class="tools menu-actions"><button type="button" data-ui="filters">${icon("filter")}${label("Filters")}${chips.length ? ` (${chips.length})` : ""}</button>
 <label class="sort">${label("Sort")} <select name="sort" id="sort" form="filter">${options(["Featured", "Rating", "Lowest", "Highest"], sort)}</select></label></div>
 <div id="filter-slot">${filterForm(p)}</div>
 ${chips.length ? `<div class="chips">${chips.map(([k, v]) => `<button data-ui="drop" data-id="${esc(k)}">${k === "high" || k === "low" ? label(k) + " " + money(v) : label(v)} ${icon("close", 15)}</button>`).join("")}<a class="text-btn" href="#menu">${label("Clear all")}</a></div>` : ""}
 ${list.length ? grid(list, q) : `<div class="empty"><span>${icon("search", 35)}</span>${title("No matching dishes")}<a class="primary" href="#menu">${label("Clear all")}</a></div>`}`,
    "menu-page",
  );
}
function detail(f) {
  const items = foods.filter((x) => x.food_id !== f.food_id && x.availability);
  const related = items.filter((x) => x.category === f.category);
  const picks = [
    ...new Set([
      ...related,
      ...items.filter((x) => x.is_vegetarian === f.is_vegetarian),
    ]),
  ].slice(0, 3);
  return `<article class="detail narrow tile"><div class="image-well">${photo(f)}${closeControl()}${saveHeart(f)}</div>
 <div class="detail-copy stack"><div class="row">${dietMark(f)} ${label(f.is_vegetarian ? "Veg" : "Non-veg")} · ${label(f.category)} ${stars(f)}</div>
 <h2 id="overlay-title">${esc(f.name)}</h2><p class="muted">${esc(f.description)}</p><strong>${money(f.price)}</strong>
 ${picks.length ? `<h3>${label("You may also like")}</h3><div class="picks">${picks.map((x) => `<a href="#dish/${esc(x.food_id)}">${photo(x)}${esc(x.name)}</a>`).join("")}</div>` : ""}</div>
 <div class="tools detail-action">${f.availability ? quantity(f.food_id, 1, true) + `<button type="button" class="primary" data-action="add" data-id="${esc(f.food_id)}">${label("Add to cart")} · <span>${money(f.price)}</span></button>` : label("Unavailable")}</div></article>`;
}
function matches(f, q) {
  return [f.name, f.category, t(f.category)].some((s) =>
    s.toLowerCase().includes(q.toLowerCase()),
  );
}
let suggestionIndex = -1;
function hideSuggestions() {
  $("#suggest").hidden = true;
  const input = $("#search input");
  input.setAttribute("aria-expanded", "false");
  input.removeAttribute("aria-activedescendant");
  suggestionIndex = -1;
}
function suggest() {
  const input = $("#search input"),
    q = input.value.trim(),
    panel = $("#suggest");
  const list = q ? foods.filter((f) => matches(f, q)).slice(0, 6) : [];
  const terms = safeStore("searches");
  const prev = Array.isArray(terms)
    ? terms.filter((s) => typeof s === "string").slice(0, 5)
    : [];
  const values = prev.length ? prev : categories().slice(0, 5);
  const entries = q
    ? list.map((f) => [f.name, photo(f), money(f.price)])
    : values.map((s) => [s, icon(prev.length ? "clock" : "search", 18), ""]);
  panel.innerHTML =
    `<small>${label(q ? "Search" : prev.length ? "Recent searches" : "category")}</small>` +
    entries
      .map(
        ([v, art, price], i) =>
          `<button type="button" role="option" id="suggest-${i}" aria-selected="false" data-ui="pick" data-id="${esc(v)}">${art}<span>${highlight(v, q)}</span>${price}</button>`,
      )
      .join("");
  if (!entries.length)
    panel.innerHTML += `<p>${label("No matching dishes")}</p>`;
  suggestionIndex = -1;
  input.removeAttribute("aria-activedescendant");
  input.setAttribute("aria-expanded", "true");
  panel.hidden = false;
}
function searchKeys(e) {
  const list = [...$("#suggest").querySelectorAll("[role=option]")];
  if (e.key === "Escape") {
    hideSuggestions();
    e.target.blur();
    return;
  }
  if ($("#suggest").hidden) return;
  if (e.key === "Enter" && list[suggestionIndex]) {
    e.preventDefault();
    list[suggestionIndex].click();
  }
  if (["ArrowDown", "ArrowUp"].includes(e.key) && list.length) {
    e.preventDefault();
    suggestionIndex =
      (suggestionIndex +
        (e.key === "ArrowDown" ? 1 : suggestionIndex < 0 ? 0 : -1) +
        list.length) %
      list.length;
    list.forEach((b, i) =>
      b.setAttribute("aria-selected", String(i === suggestionIndex)),
    );
    const b = list[suggestionIndex];
    e.target.setAttribute("aria-activedescendant", b.id);
    b.scrollIntoView({ block: "nearest" });
  }
}
function searchMenu() {
  const p = new URLSearchParams(new FormData($("#search")));
  const q = p.get("q").trim();
  if (q) {
    p.set("q", q);
    const old = safeStore("searches");
    safeStore(
      "searches",
      [q, ...(Array.isArray(old) ? old : []).filter((s) => s !== q)].slice(
        0,
        5,
      ),
    );
  } else p.delete("q");
  if ($("#filter")) {
    const filter = new FormData($("#filter")),
      low = filter.get("low"),
      high = filter.get("high");
    if (low && high && +low > +high) throw Error("Invalid range or page");
    filter.forEach((v, k) => {
      if (v && v !== "All" && v !== "Featured") p.set(k, v);
    });
  }
  hideSuggestions();
  if ($("#overlay").open) closeSheet();
  go(p.size ? "menu/?" + p : "menu");
}
function header() {
  $("#sample-label").textContent = t("Sample ratings");
  $("#credits").textContent = t("Photo credits");
  $(".skip-link").textContent = t("Skip to content");
  const display = (el, text, symbol) => {
    el.title = el.ariaLabel = t(text);
    el.innerHTML = icon(symbol, 21);
  };
  display($(".menu-toggle"), "Open navigation", "menu");
  display($(".saves"), "Favorites", "heart");
  display(
    $("#theme"),
    document.documentElement.dataset.theme === "dark"
      ? "Light mode"
      : "Dark mode",
    document.documentElement.dataset.theme === "dark" ? "sun" : "moon",
  );
  display($("#top"), "Back to top", "up");
  const locationLink = $("#location");
  locationLink.innerHTML =
    icon("pin", 20) +
    `<span>${esc(user?.address?.city || t("Delivery address"))}</span>` +
    icon("down", 15);
  $("#menu-link").textContent = t("Menu");
  $("#menu-link").setAttribute(
    "aria-current",
    location.hash.startsWith("#menu") ? "page" : "false",
  );
  locationLink.href = user ? "#profile" : "#login";
  locationLink.title = t("Delivery address");
  $("#lens").innerHTML = icon("search");
  const input = $("#search input");
  $("#suggest").ariaLabel = t("Search");
  input.title = t("Search for dishes");
  resizePrompt();
  input.ariaLabel = $("#search button").ariaLabel = t("Search");
  $("#language-selector").ariaLabel = t("Language");
  $(".language span").innerHTML =
    icon("globe", 19) +
    ` ${document.documentElement.lang.toUpperCase()} ` +
    icon("down", 14);
  const entries =
    navLink("home", "Home", "home") +
    navLink("menu", "Explore menu", "dish") +
    navLink("orders", "Orders", "list") +
    navLink("favorites", "Favorites", "heart") +
    (isAdmin() ? navLink("admin", "Dashboard", "grid") : "");
  const auth = user
    ? navLink("account", "Account", "user") +
      navLink("profile", "Profile", "pin") +
      button("logout", "Log out")
    : navLink("login", "Log in", "user") +
      navLink("register", "Register", "edit");
  $("#identity").innerHTML = user
    ? `<button id="profile-menu" aria-expanded="false" aria-controls="primary-navigation" ${attrs("Account")}>${initials()}${icon("down", 16)}</button>`
    : `<a class="sign" href="#login">${icon("user", 19)}${label("Log in")}</a><a class="join" href="#register">${label("Register")}</a>`;
  $("#primary-navigation").innerHTML = entries + auth;
  $(".bottom-nav").innerHTML =
    navLink("home", "Home", "home") +
    `<button data-ui="focus-search">${icon("search")}${label("Search")}</button>` +
    navLink("cart", "Cart", "cart") +
    navLink("orders", "Orders", "list") +
    navLink("account", "Profile", "user");
  $("#foot-brand").innerHTML = $(".brand").outerHTML;
  $("#foot-links").innerHTML =
    link("home", "Home") +
    link("menu", "Explore menu") +
    link("orders", "Orders") +
    link("favorites", "Favorites") +
    link(user ? "account" : "register", user ? "Account" : "Register");
  $(".cart-link span").innerHTML =
    icon("cart", 20) + `<span class="cart-text">${label("Cart")}</span>`;
  const n = cartSize(),
    count = $("#count");
  $(".cart-link").ariaLabel = t("Cart") + " " + n;
  if (+count.textContent !== n && motionOK())
    count.animate(
      [
        { transform: "scale(.65)" },
        { transform: "scale(1.26)" },
        { transform: "scale(1)" },
      ],
      300,
    );
  count.textContent = n;
  const show =
    n > 0 &&
    !/^#(checkout|cart|admin|confirmed|order|profile|account|dish)/.test(
      location.hash,
    );
  $("#mobile-cart").innerHTML = show
    ? `<a class="primary" href="#cart">${icon("bag")} ${n} · ${money(cart.subtotal)} <span>${label("View cart")} ${icon("arrow")}</span></a>`
    : "";
  document.body.classList.toggle("with-cart", show);
}
function closeNav() {
  $("#primary-navigation").classList.remove("is-open");
  $(".menu-toggle").ariaLabel = t("Open navigation");
  $$(".menu-toggle, #profile-menu").forEach((b) =>
    b.setAttribute("aria-expanded", "false"),
  );
}
function positionNav() {
  const y = window.scrollY;
  $(".site-header").classList.toggle("scrolled", y > 6);
  $("#top").hidden = y < 550 || location.hash === "#checkout";
  const rail = $(".categories");
  if (rail) {
    const prev = $('[data-ui="prev"]'),
      next = $('[data-ui="next"]');
    prev.disabled = rail.scrollLeft <= 1;
    next.disabled = rail.scrollLeft >= rail.scrollWidth - rail.clientWidth - 2;
  }
}
