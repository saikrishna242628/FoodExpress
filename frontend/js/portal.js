// Independent staff interface. All authorization and mutations stay on the server.
(() => {
  "use strict";
  Object.assign(pictograms, {
    refresh: "M20 11a8 8 0 1 0-2 6M20 4v7h-7",
    chart: "M3 3v18h18M7 16v-5m5 5V5m5 11V9",
    rupee: "M6 4h13M6 9h13M8 4h2a5 5 0 1 1 0 10H7l8 7",
    people:
      "M15 21v-2a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v2M12 7a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0M16 4a3.5 3.5 0 0 1 0 7m1 4a5 5 0 0 1 5 5v1",
  });
  const $ = (s) => document.querySelector(s);
  const esc = (x) =>
    String(x ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
  const inr = new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  });
  const money = (x) => inr.format(Number(x));
  const date = (x) =>
    x
      ? new Date(x).toLocaleString("en-IN", {
          timeZone: "Asia/Kolkata",
          day: "numeric",
          month: "short",
          year: "numeric",
          hour: "numeric",
          minute: "2-digit",
        })
      : "Unavailable";
  const stages = [
    "Pending",
    "Confirmed",
    "Preparing",
    "Out for Delivery",
    "Delivered",
    "Cancelled",
  ];
  const badge = (s) =>
    `<span class="badge ${["Delivered", "Available", "Payment Completed"].includes(s) ? "good" : ["Cancelled", "Archived"].includes(s) ? "bad" : ""}">${esc(s)}</span>`;
  const pic = (src, name = "") =>
    `<img class="thumb" referrerpolicy="no-referrer" alt="${esc(name)}" src="${esc(String(src).startsWith("https://") ? src : "/static/" + src)}">`;
  const blank = (text) =>
    `<div class="empty">${icon("dish", 30)}${esc(text)}</div>`;
  const button = (act, title, key = "", cls = "quiet") =>
    `<button type="button" data-do="${act}" data-key="${esc(key)}" class="${cls}">${esc(title)}</button>`;
  const options = (list, chosen) =>
    list
      .map(
        (v) =>
          `<option ${v === chosen ? "selected" : ""} value="${esc(v)}">${esc(v)}</option>`,
      )
      .join("");
  const loading =
    '<div class="skeleton" role="status" aria-label="Loading"></div>';
  let token = "",
    toastTimer,
    serial = 0,
    busy = false;
  function toast(message) {
    const node = $("#toast");
    clearTimeout(toastTimer);
    node.textContent = message;
    node.hidden = false;
    toastTimer = setTimeout(() => (node.hidden = true), 3400);
  }
  async function api(path, method = "GET", body, extra = {}) {
    const headers = { "Content-Type": "application/json", ...extra };
    if (method !== "GET") {
      if (!token) token = (await api("/auth/csrf")).csrf_token;
      headers["X-CSRF-Token"] = token;
    }
    const res = await fetch("/api" + path, {
      method,
      headers,
      credentials: "same-origin",
      cache: "no-store",
      body: body ? JSON.stringify(body) : undefined,
    });
    const payload = await res
      .json()
      .catch(() => ({ message: "Service unavailable. Try again." }));
    if (!res.ok) {
      if (res.status === 401 && !$("#sign-in"))
        location.replace("/admin/login");
      if (res.status === 403) token = "";
      throw Error(payload.message || "Request failed");
    }
    if (payload.data?.csrf_token) token = payload.data.csrf_token;
    return payload.data;
  }
  function theme(dark) {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    document
      .querySelectorAll('[data-do="theme"]')
      .forEach((el) => (el.innerHTML = icon(dark ? "sun" : "moon")));
  }
  let dark = matchMedia("(prefers-color-scheme: dark)").matches;
  try {
    dark =
      (localStorage.getItem("fx-admin-theme") || (dark ? "dark" : "light")) ===
      "dark";
  } catch {}
  theme(dark);
  document
    .querySelectorAll("[data-icon]")
    .forEach((el) => (el.innerHTML = icon(el.dataset.icon)));
  document.querySelector('[data-do="theme"]').onclick = () => {
    theme(document.documentElement.dataset.theme !== "dark");
    try {
      localStorage.setItem(
        "fx-admin-theme",
        document.documentElement.dataset.theme,
      );
    } catch {}
  };
  window.addEventListener("pageshow", (e) => {
    if (e.persisted) location.reload();
  });
  async function work(el, job) {
    if (busy) return;
    busy = true;
    el.disabled = true;
    el.setAttribute("aria-busy", "true");
    const error =
      el.closest("form")?.querySelector("[role=alert]") ||
      $("#sheet[open] [role=alert]");
    if (error) error.textContent = "";
    try {
      await job();
    } catch (e) {
      if (error?.isConnected) error.textContent = e.message;
      else toast(e.message);
    } finally {
      busy = false;
      el.disabled = false;
      el.removeAttribute("aria-busy");
    }
  }
  const login = $("#sign-in");
  if (login) {
    $("#show").onchange = (e) =>
      (login.elements.password.type = e.target.checked ? "text" : "password");
    login.onsubmit = (e) => {
      e.preventDefault();
      work(login.querySelector("button"), async () => {
        await api(
          "/auth/admin-login",
          "POST",
          Object.fromEntries(new FormData(login)),
        );
        login.reset();
        location.replace("/admin");
      });
    };
    return;
  }
  const sections = {
    dashboard: ["Dashboard", "grid", "A live overview of your store."],
    orders: ["Orders", "list", "Review orders and manage delivery progress."],
    foods: [
      "Food menu",
      "dish",
      "Manage your dishes, prices and availability.",
    ],
    customers: [
      "Customers",
      "people",
      "Find a customer and review their order history.",
    ],
    analytics: [
      "Analytics",
      "chart",
      "Explore orders and collected revenue in Indian Standard Time.",
    ],
    profile: [
      "Admin profile",
      "user",
      "Your administrator account and security settings.",
    ],
  };
  $("nav").innerHTML = Object.entries(sections)
    .map(
      ([key, [label, shape]]) =>
        `<a href="#${key}" class="nav" aria-label="${label}" title="${label}">${icon(shape)}<span>${label}</span></a>`,
    )
    .join("");
  const view = $("#view"),
    sheet = $("#sheet"),
    confirmBox = $("#confirm");
  let section = "dashboard",
    page = 1,
    records = [],
    customer = "",
    searchTimer,
    report,
    period = "sales",
    chartEnd = 0,
    querySeq = 0;
  function confirmAction(title, body) {
    $("#confirm-title").textContent = title;
    $("#confirm p").textContent = body;
    confirmBox.returnValue = "no";
    confirmBox.showModal();
    return new Promise((resolve) =>
      confirmBox.addEventListener(
        "close",
        () => resolve(confirmBox.returnValue === "yes"),
        { once: true },
      ),
    );
  }
  function show(title, body) {
    sheet.innerHTML = `<div class="between"><h2 id="sheet-title">${esc(title)}</h2><button class="square" data-do="dismiss" aria-label="Close">${icon("close")}</button></div>${body}`;
    if (!sheet.open) sheet.showModal();
    sheet.scrollTop = 0;
  }
  function table(headers, rows) {
    return `<table><thead><tr>${headers.map((k) => `<th scope="col">${k}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((v, i) => `<td data-label="${headers[i]}">${v}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
  }
  function orderTable(rows) {
    if (!rows.length) return blank("No orders match this view.");
    return table(
      ["Order", "Placed · IST", "Order status", "Payment status", "Total", "Details"],
      rows.map((o) => [
        `<div>${button("order", "#" + o.order_id.slice(0, 8), o.order_id)}<small>${esc(o.customer_name)}</small><small>${esc(o.description)}</small></div>`,
        date(o.created_at),
        badge(o.order_status),
        badge(o.payment_status),
        `<strong>${money(o.total_amount)}</strong>`,
        button("order", "View order", o.order_id),
      ]),
    );
  }
  function metric(title, value, detail, shape) {
    return `<article class="metric"><div class="between">${title}<i class="emblem">${icon(shape)}</i></div><div><h2>${esc(value)}</h2><small>${esc(detail)}</small></div></article>`;
  }
  function popular(rows) {
    return `<section class="panel"><h2>Most ordered</h2><small>Units ordered · excludes cancellations</small>${
      rows.length
        ? `<ol class="ranking">${rows
            .slice(0, 5)
            .map(
              (r) =>
                `<li>${pic(r.image_url)}<strong>${esc(r.name)}</strong><span>${r.quantity}</span></li>`,
            )
            .join("")}</ol>`
        : blank("Popular dishes will appear after the first order.")
    }</section>`;
  }
  function lineItems(data, currency) {
    const pairs = Object.entries(data).sort(
      (a, b) => Number(b[1]) - Number(a[1]),
    );
    const max = Math.max(1, ...pairs.map(([, n]) => Number(n)));
    return pairs.length
      ? `<div class="stack">${pairs.map(([label, v]) => `<div><div class="between"><strong class="break">${esc(label)}</strong><b>${currency ? money(v) : Number(v)}</b></div><meter aria-label="${esc(label)}" min="0" max="${max}" value="${Number(v)}"></meter></div>`).join("")}</div>`
      : blank("No matching records in this period.");
  }
  function chart() {
    const values = report[period],
      daily = period === "sales";
    const dates = Object.keys(values).sort();
    const bars = $("#bars"),
      foot = $("#chart-foot");
    if (!dates.length) {
      bars.innerHTML = blank("Collected revenue will appear after a payment confirmation.");
      foot.innerHTML = "";
      return;
    }
    // Use a continuous calendar, including days and months without sales.
    const index = (k) =>
      daily
        ? Date.parse(k + "T00:00:00Z") / 86400000
        : Number(k.slice(0, 4)) * 12 + Number(k.slice(5, 7)) - 1;
    const key = (n) =>
      daily
        ? new Date(n * 86400000).toISOString().slice(0, 10)
        : Math.floor(n / 12) + "-" + String((n % 12) + 1).padStart(2, "0");
    const limit = daily ? 14 : 12;
    const first = index(dates[0]),
      last = index(dates.at(-1));
    const end = chartEnd || last,
      start = Math.max(first, end - limit + 1);
    const points = Array.from({ length: end - start + 1 }, (_, i) =>
      key(start + i),
    );
    const max = Math.max(1, ...points.map((k) => Number(values[k] || 0)));
    const label = (k) =>
      new Date(k + (daily ? "" : "-01") + "T00:00:00Z").toLocaleDateString(
        "en-IN",
        {
          timeZone: "UTC",
          month: "short",
          ...(daily ? { day: "numeric" } : { year: "2-digit" }),
        },
      );
    bars.innerHTML = `<div class="chart-read" aria-live="polite"></div><div class="chart">${points.map((k) => `<button type="button" aria-label="${label(k)} · ${money(values[k] || 0)}" title="${label(k)} · ${money(values[k] || 0)}"><b></b><span>${daily ? k.slice(-2) : label(k).split(" ")[0]}</span></button>`).join("")}</div>`;
    const buttons = [...bars.querySelectorAll("button")];
    buttons.forEach((b, i) => {
      const k = points[i];
      b.firstChild.style.setProperty(
        "--height",
        (Number(values[k] || 0) * 84) / max + "%",
      );
      b.onclick =
        b.onfocus =
        b.onpointerenter =
          () => {
            buttons.forEach((x) =>
              x.setAttribute("aria-pressed", String(x === b)),
            );
            $(".chart-read").textContent = b.title;
          };
    });
    buttons.at(-1).onclick();
    foot.innerHTML = `<button class="square" aria-label="Earlier sales" ${start === first ? "disabled" : ""}>${icon("left")}</button><small>${points[0]} — ${points.at(-1)}</small><button class="square" aria-label="Later sales" ${end === last ? "disabled" : ""}>${icon("arrow")}</button>`;
    foot.firstChild.onclick = () => {
      chartEnd = start - 1;
      chart();
    };
    foot.lastChild.onclick = () => {
      chartEnd = Math.min(last, end + limit);
      chart();
    };
  }
  async function summary(seq) {
    const filters = $("#range");
    const args = filters
      ? new URLSearchParams(new FormData(filters)).toString()
      : "";
    const slot = $("#summary");
    slot.innerHTML = loading;
    const data = await api("/admin/dashboard?" + args);
    if (seq !== serial || !slot.isConnected) return;
    report = data;
    chartEnd = 0;
    const d = data,
      analytics = section === "analytics";
    const m = `<div class="metrics">
 ${metric("Delivered revenue", money(d.delivered_revenue), "Delivered orders · INR", "rupee")}
 ${metric("Collected revenue", money(d.revenue), (d.payments["Payment Completed"] || 0) + " completed payments", "rupee")}
 ${metric("Outstanding amount", money(d.outstanding), (d.payments["Payment Pending"] || 0) + " pending payments", "rupee")}
 ${metric("Total orders", d.orders, (d.statuses.Pending || 0) + " pending", "bag")}
 ${metric("Delivered", d.statuses.Delivered || 0, (d.statuses.Cancelled || 0) + " cancelled", "check")}
 ${metric("Total customers", d.customers, "Registered accounts · all time", "people")}</div>`;
    const links = `<div class="pills">${stages.map((k) => `<button data-do="filter" data-key="${k}">${k} <b>${d.statuses[k] || 0}</b></button>`).join("")}</div>`;
    slot.innerHTML =
      m +
      (analytics ? "" : links) +
      `<div class="split"><section class="panel"><div class="between"><h2>Revenue trend</h2><div class="segment"><button data-chart="sales">Daily</button><button data-chart="monthly">Monthly</button></div></div><div id="bars"></div><div class="between chart-foot" id="chart-foot"></div></section>${popular(d.popular)}</div>` +
      (analytics
        ? `<div class="pair"><section class="panel stack"><h2>Category sales</h2><small>Item sales by current category, excluding delivery charges</small>${lineItems(d.category_sales, true)}</section><section class="panel stack"><h2>Order status</h2>${lineItems(d.statuses, false)}</section></div><small>Orders use the placement date. Revenue uses the collection date and includes delivery charges.</small>`
        : `<section class="panel"><div class="between"><h2>Recent orders</h2><a href="#orders" class="quiet">All orders ${icon("arrow", 16)}</a></div>${orderTable(d.recent)}</section>`);
    const controls = [...slot.querySelectorAll("[data-chart]")];
    controls.forEach(
      (b) =>
        (b.onclick = () => {
          period = b.dataset.chart;
          chartEnd = 0;
          controls.forEach((x) =>
            x.setAttribute("aria-pressed", String(x === b)),
          );
          chart();
        }),
    );
    controls.find((x) => x.dataset.chart === period).click();
  }

  function menuTable(rows) {
    if (!rows.length)
      return blank("No dishes found. Change the filters or add a dish.");
    return table(
      ["Dish", "Price", "Availability", "Featured", "Actions"],
      rows.map((f) => [
        `<div class="row">${pic(f.image_url)}<div><strong>${esc(f.name)}</strong><small>${esc(f.category)} · ${f.is_vegetarian ? "Vegetarian" : "Non-veg"}</small></div></div>`,
        money(f.price),
        f.archived
          ? badge("Archived")
          : `<button data-do="stock" data-key="${esc(f.food_id)}" title="Toggle availability">${badge(f.availability ? "Available" : "Sold out")}</button>`,
        f.archived
          ? "—"
          : button(
              "feature",
              f.featured ? "Featured" : "Feature",
              f.food_id,
              f.featured ? "badge" : "secondary",
            ),
        `<div class="actions">${button("edit", "Edit", f.food_id)}${button("archive", f.archived ? "Restore" : "Archive", f.food_id, "secondary")}</div>`,
      ]),
    );
  }
  function customerTable(rows) {
    if (!rows.length) return blank("No matching customers.");
    return table(
      ["Customer", "Email", "Joined · IST", "History"],
      rows.map((c) => [
        `<div class="row"><span class="avatar">${esc(c.name[0])}</span><strong>${esc(c.name)}</strong></div>`,
        `<span class="break">${esc(c.email)}</span>`,
        date(c.created_at),
        button("history", "View orders", c.user_id),
      ]),
    );
  }
  let categories = [];
  async function list() {
    const seq = ++querySeq,
      slot = $("#results"),
      form = $("#filters");
    const args = new URLSearchParams(new FormData(form));
    args.set("page", page);
    if (customer) args.set("customer", customer);
    slot.innerHTML = loading;
    try {
      const d = await api("/admin/browse/" + section + "?" + args);
      if (!slot.isConnected || seq !== querySeq) return;
      records = d.rows;
      page = d.page;
      if (d.categories) {
        categories = d.categories;
        form.elements.category.innerHTML =
          '<option value="">All categories</option>' +
          options(categories, args.get("category"));
      }
      const content =
        section === "foods"
          ? menuTable(records)
          : section === "customers"
            ? customerTable(records)
            : orderTable(records);
      slot.innerHTML =
        content +
        `<div class="between pager"><small>${d.total} results · Page ${page} of ${d.pages}</small><div class="row"><button data-do="prev" class="square" aria-label="Previous page" ${page <= 1 ? "disabled" : ""}>${icon("left")}</button><button data-do="next" class="square" aria-label="Next page" ${page >= d.pages ? "disabled" : ""}>${icon("arrow")}</button></div></div>`;
    } catch (e) {
      if (slot.isConnected && seq === querySeq)
        slot.innerHTML = blank(e.message) + button("retry", "Retry");
    }
  }
  function lists(params) {
    customer = section === "orders" ? params.get("customer") || "" : "";
    const state =
      section === "orders"
        ? `<select name="status" aria-label="Filter status"><option value="">All statuses</option>${options(stages, params.get("status"))}</select><select name="payment" aria-label="Payment status"><option value="">All payments</option><option>Payment Pending</option><option>Payment Completed</option></select>`
        : section === "foods"
          ? `<select aria-label="Filter availability" name="status"><option value="">All dishes</option><option value="available">Available</option><option value="sold">Sold out</option><option value="featured">Featured</option><option value="archived">Archived</option></select><select name="category" aria-label="Filter category"></select>`
          : "";
    view.innerHTML = `<section class="panel">${customer ? '<div class="between"><h2>Customer order history</h2><a class="quiet" href="#customers">Back to customers</a></div><hr>' : ""}<form class="filters" id="filters"><input type="search" placeholder="${section === "orders" ? "Order ID, customer or dish" : section === "foods" ? "Dish name or category" : "Name or email"}" aria-label="Search" name="q" maxlength="150">${state}${button("reset", "Reset")}</form><div id="results"></div></section>`;
    const form = $("#filters");
    form.onsubmit = (e) => {
      e.preventDefault();
      clearTimeout(searchTimer);
      page = 1;
      list();
    };
    form.oninput = (e) => {
      clearTimeout(searchTimer);
      page = 1;
      searchTimer = setTimeout(list, e.target.type === "search" ? 260 : 0);
    };
    return list();
  }
  async function order(id) {
    const o = await api("/orders/" + encodeURIComponent(id));
    const next = stages[stages.indexOf(o.order_status) + 1],
      a = o.delivery_address;
    const allow = stages.slice(0, 4).includes(o.order_status);
    const line = (name, value) =>
      `<div class="between"><p>${esc(name)}</p><strong>${esc(value)}</strong></div>`;
    show(
      "Order #" + id.slice(0, 8),
      `<div class="stack">
 <div class="between">${badge(o.order_status)}<small>${date(o.created_at)} IST</small></div>
 <small class="break">${esc(id)}</small><hr>
 ${line("Customer", o.customer_name)}<h3>Delivery address</h3><p>${esc([a.house_number, a.street, a.city, a.state, a.pincode].join(", "))}</p>
 <hr><h3>Items</h3>${o.items.map((i) => line(i.quantity + " × " + i.name, money(i.subtotal))).join("")}
 <hr>${line("Subtotal", money(o.subtotal))}${line("Delivery", money(o.delivery_fee))}${line("Total", money(o.total_amount))}${line(o.payment_method, o.payment_status)}
 <hr><h3>Order history</h3>${o.status_history.map((h) => line(h.status, date(h.at))).join("")}
 <p role="alert"></p><div class="actions">
 ${o.payment_status === "Payment Pending" && o.order_status !== "Cancelled" ? button("pay","Mark Payment Completed","","primary") : ""}
 ${allow ? button("advance", { Confirmed: "Confirm order", Preparing: "Start preparing", "Out for Delivery": "Mark out for delivery", Delivered: "Mark delivered" }[next], next, "primary") : ""}
 ${["Pending", "Confirmed"].includes(o.order_status) ? button("cancel", "Cancel order", "", "secondary danger") : ""}</div></div>`,
    );
    sheet.dataset.oid = id;
  }
  async function editor(f = {}) {
    const images = await api("/admin/library");
    const current = f.image_url || images[0];
    if (!images.includes(current)) images.unshift(current);
    const checkbox = (key, label, on) =>
      `<label class="check"><input name="${key}" type="checkbox" ${on ? "checked" : ""}> ${label}</label>`;
    show(
      f.food_id ? "Edit dish" : "Add a dish",
      `<form id="dish">
 <label>Dish name<input name="name" value="${esc(f.name)}" minlength="2" maxlength="100" required></label>
 <div class="pair"><label>Category<input list="types" name="category" value="${esc(f.category)}" placeholder="Choose or create" minlength="2" maxlength="60" required></label>
 <datalist id="types">${options(categories)}</datalist>
 <label>Price in INR<input type="number" name="price" value="${esc(f.price)}" step=".01" min=".01" max="999999.99" required></label></div>
 <label>Description<textarea name="description" rows="3" minlength="2" maxlength="500" required>${esc(f.description)}</textarea></label>
 <div class="row"><img id="preview" referrerpolicy="no-referrer" alt="Photo preview"><label>Menu photo<select name="image_url">${images.map((src) => `<option value="${esc(src)}" ${src === current ? "selected" : ""}>${esc(src === images[0] && !src.endsWith("svg") ? "Current photo" : src.split("/").at(-1))}</option>`).join("")}</select></label></div>
 <small>Choose a bundled photo. No remote uploads.</small>
 <div class="actions">${f.archived ? "" : checkbox("availability", "Available", f.availability ?? true) + checkbox("featured", "Featured", f.featured)}
 ${checkbox("is_vegetarian", "Vegetarian", f.is_vegetarian)}</div>
 <p role="alert"></p><button class="primary">Save dish</button></form>`,
    );
    const form = $("#dish"),
      select = form.elements.image_url;
    select.onchange = () =>
      ($("#preview").src = select.value.startsWith("https://")
        ? select.value
        : "/static/" + select.value);
    select.onchange();
    form.onsubmit = (e) => {
      e.preventDefault();
      const data = Object.fromEntries(new FormData(form));
      for (const field of ["availability", "is_vegetarian", "featured"])
        if (form.elements[field]) data[field] = form.elements[field].checked;
      if (f.food_id && data.image_url === current) delete data.image_url;
      for (const field of ["name", "category", "description"])
        data[field] = data[field].trim();
      work(form.querySelector("button"), () => save(f, data));
    };
  }
  async function save(f, data) {
    const editing = !!f.food_id;
    const result = await api(
      "/foods" + (editing ? "/" + encodeURIComponent(f.food_id) : ""),
      editing ? "PUT" : "POST",
      data,
      editing ? { "If-Match": f.updated_at || f.created_at } : {},
    );
    if (sheet.open) sheet.close();
    if (!editing) {
      $("#filters").reset();
      $("#filters").elements.q.value = result.name;
      page = 1;
    }
    toast("Dish saved");
    await list();
  }
  async function profile(seq) {
    const person = await api("/admin/me");
    if (seq !== serial) return;
    view.innerHTML = `<div class="pair"><section class="panel"><div class="row"><b class="avatar">${esc(person.name[0])}</b><div><h2>${esc(person.name)}</h2><p>${esc(person.email)}</p></div></div><br>${badge("Administrator")}<small>Joined ${date(person.created_at)}</small><br>${button("logout", "Log out", "", "secondary")}</section>
 <form class="panel" id="security"><h2>Change password</h2>
 ${[
   ["Current password", "current_password"],
   ["New password", "password"],
   ["Confirm new password", "confirm_password"],
 ]
   .map(
     ([label, k]) =>
       `<label>${label}<input type="password" name="${k}" autocomplete="${k === "current_password" ? "current-password" : "new-password"}" minlength="8" maxlength="128" required></label>`,
   )
   .join("")}
 <small>Use 8–128 characters. Changing your password signs you out.</small><p role="alert"></p><button class="primary">Update password</button></form></div>`;
    $("#security").onsubmit = (e) => {
      e.preventDefault();
      const data = Object.fromEntries(new FormData(e.target));
      work(e.target.querySelector("button"), async () => {
        if (data.password !== data.confirm_password)
          throw Error("Passwords do not match");
        if (data.current_password === data.password)
          throw Error("Choose a different password");
        await api("/users/password", "PUT", data);
        location.replace("/admin/login");
      });
    };
  }
  async function render() {
    const seq = ++serial;
    clearTimeout(searchTimer);
    page = 1;
    records = [];
    customer = "";
    document.body.classList.remove("open");
    if (sheet.open) sheet.close();
    const [name, raw] = location.hash.slice(1).split("?");
    section = Object.hasOwn(sections, name) ? name : "dashboard";
    const [heading, , subtitle] = sections[section];
    $("nav")
      .querySelectorAll("a")
      .forEach((el) =>
        el.hash === "#" + section
          ? el.setAttribute("aria-current", "page")
          : el.removeAttribute("aria-current"),
      );
    document.title = heading + " · FoodExpress";
    $("#crumb").textContent = heading;
    $("#intro").innerHTML =
      `<div><h1>${heading}</h1><p>${subtitle}</p></div>` +
      (section === "foods" ? button("add", "+ Add dish", "", "primary") : "");
    view.innerHTML = loading;
    try {
      if (section === "profile") return await profile(seq);
      if (["orders", "foods", "customers"].includes(section))
        return await lists(new URLSearchParams(raw));
      view.innerHTML =
        (section === "analytics"
          ? `<form class="panel filters" id="range"><label>From · IST<input type="date" name="from"></label><label>Through · IST<input type="date" name="to"></label><button class="primary">Apply dates</button>${button("reset", "Reset")}<p role="alert"></p></form>`
          : "") + '<div id="summary" class="stack"></div>';
      if ($("#range"))
        $("#range").onsubmit = (e) => {
          e.preventDefault();
          const form = e.target;
          work(form.querySelector("button"), async () => {
            const { from, to } = form.elements;
            if (from.value && to.value && from.value > to.value)
              throw Error("Choose a valid date range");
            await summary(seq);
          });
        };
      await summary(seq);
    } catch (e) {
      if (seq === serial)
        view.innerHTML = blank(e.message) + button("reload", "Retry");
    }
  }
  async function action(b) {
    const { do: op, key } = b.dataset;
    if (op === "collapse") {
      const mobile = matchMedia("(max-width:900px)").matches;
      document.body.classList.toggle(mobile ? "open" : "mini");
      if (mobile)
        (document.body.classList.contains("open")
          ? $("aside button")
          : $("#mobile")
        ).focus();
      return;
    }
    if (op === "logout") {
      await api("/auth/logout", "POST");
      location.replace("/admin/login");
      return;
    }
    if (op === "reset" && location.hash.startsWith("#orders?status=")) {
      location.hash = "orders";
      return;
    }
    if (op === "reload" || op === "reset") return render();
    if (op === "dismiss") {
      sheet.close();
      return;
    }
    if (op === "filter") {
      location.hash = "orders?status=" + encodeURIComponent(key);
      return;
    }
    if (op === "history") {
      location.hash = "orders?customer=" + encodeURIComponent(key);
      return;
    }
    if (op === "order") return order(key);
    if (op === "pay") {
      if (!(await confirmAction("Confirm cash received?", "Confirm that you received the full order amount."))) return;
      await api("/orders/" + encodeURIComponent(sheet.dataset.oid) + "/payment", "POST", {received:true});
      sheet.close();
      toast("Payment completed");
      if (section === "orders") await list(); else await render();
      return;
    }
    if (op === "advance" || op === "cancel") {
      const id = sheet.dataset.oid;
      const cancel = op === "cancel";
      if (
        (cancel || key === "Delivered") &&
        !(await confirmAction(
          cancel ? "Cancel this order?" : "Confirm delivery?",
          cancel
            ? "The order cannot be reopened."
            : "Confirm the order was delivered.",
        ))
      )
        return;
      await api(
        "/orders/" + encodeURIComponent(id) + (cancel ? "/cancel" : "/status"),
        cancel ? "POST" : "PUT",
        cancel ? {} : { status: key },
      );
      sheet.close();
      toast("Order updated");
      if (section === "orders") await list();
      else await render();
      return;
    }
    if (op === "prev" || op === "next" || op === "retry") {
      page += op === "prev" ? -1 : op === "next" ? 1 : 0;
      await list();
      $("#filters").scrollIntoView({ block: "center" });
      return;
    }
    if (op === "add") return editor();
    const f = records.find((row) => row.food_id === key);
    if (op === "edit") return editor(f);
    if (op === "stock") return save(f, { availability: !f.availability });
    if (op === "feature") return save(f, { featured: !f.featured });
    if (op === "archive") {
      if (
        !f.archived &&
        !(await confirmAction(
          "Archive dish?",
          "This hides " +
            f.name +
            " from the storefront. You can restore it later.",
        ))
      )
        return;
      return save(f, { archived: !f.archived, availability: !!f.archived });
    }
  }
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-do]");
    if (!b || b.dataset.do === "theme") return;
    work(b, () => action(b));
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") document.body.classList.remove("open");
  });
  window.addEventListener("hashchange", render);
  $("nav").addEventListener("click", (e) => {
    const a = e.target.closest("a");
    if (a && a.hash === location.hash) {
      document.body.classList.remove("open");
      render();
    }
  });
  render();
})();
