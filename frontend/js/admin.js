let adminRows = [],
  adminPage = 0,
  adminType = "",
  collapsed = false;
function adminResults() {
  if (!isAdmin() || !$("#results")) return;
  const query = $("#lookup").value.trim().toLowerCase(),
    status = $("#status")?.value || "All",
    sort = $("#admin-sort").value;
  const entries = adminRows.filter(
    (r) =>
      [r.name, r.email, r.order_id, r.category, r.user_id].some((v) =>
        v?.toLowerCase().includes(query),
      ) &&
      (status === "All" ||
        status === r.order_status ||
        (adminType === "foods" && r.availability === (status === "Available"))),
  );
  if (sort === "Featured")
    entries.sort((a, b) => Number(!!b.featured) - Number(!!a.featured));
  if (sort === "Z–A") entries.sort((a, b) => b.name.localeCompare(a.name));
  if (sort === "Name" || sort === "A–Z")
    entries.sort((a, b) => a.name.localeCompare(b.name));
  if (sort === "Newest" || sort === "Oldest")
    entries.sort(
      (a, b) =>
        a.created_at.localeCompare(b.created_at) * (sort === "Newest" ? -1 : 1),
    );
  if (sort === "Lowest" || sort === "Highest")
    entries.sort(
      (a, b) =>
        (+(a.total_amount ?? a.price) - +(b.total_amount ?? b.price)) *
        (sort === "Lowest" ? 1 : -1),
    );
  const pages = Math.ceil(entries.length / 10);
  adminPage = Math.max(0, Math.min(adminPage, pages - 1));
  const rows = entries.slice(adminPage * 10, adminPage * 10 + 10);
  const contents = managementTable(rows);
  $("#results").innerHTML =
    contents +
    (pages > 1
      ? `<div class="row pager">${control("previous-page", "Previous", "left")} ${adminPage + 1} / ${pages} ${control("next-page", "Next", "arrow")}</div>`
      : "");
  if (pages > 1) {
    $('[data-ui="previous-page"]').disabled = adminPage === 0;
    $('[data-ui="next-page"]').disabled = adminPage + 1 === pages;
  }
  reveal();
}
function managementTable(rows) {
  if (!rows.length)
    return `<p class="muted">${label(adminType === "orders" ? "No matching orders" : "No results")}</p>`;
  const headers = {
    foods: ["Menu", "price", "availability"],
    customers: ["name", "email"],
    orders: ["Order", "Order status", "total_amount"],
  }[adminType];
  const body = rows
    .map((r) => {
      if (adminType === "orders")
        return `<tr><td><a class="line" href="#order/${esc(r.order_id)}"><strong>#${esc(r.order_id.slice(0, 8))}</strong><small>${dateTime(r.created_at)}</small></a></td><td>${badge(r.order_status)}</td><td><b>${money(r.total_amount)}</b></td></tr>`;
      if (adminType === "customers")
        return `<tr class="line"><td><a class="text-btn" href="#admin/orders?customer=${esc(r.user_id)}">${esc(r.name)}</a></td><td>${esc(r.email)}</td></tr>`;
      const path = "#admin/foods?id=" + esc(r.food_id);
      return `<tr class="line"><td><a class="row" href="${path}">${photo(r)}<span><strong>${esc(r.name)}</strong><small>${label(r.category)}</small></span></a></td>
 <td><b>${money(r.price)}</b></td><td><div class="row"><a href="${path}" class="icon-button" ${attrs("Edit")}>${icon("edit")}</a>${r.availability ? `<button type="button" data-ui="confirm" data-id="disable" data-key="${esc(r.food_id)}">${label("Deactivate")}</button>` : badge("Unavailable")}</div></td></tr>`;
    })
    .join("");
  return `<table><thead><tr>${headers.map((h) => `<th scope="col">${label(h)}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table>`;
}
function adminTable(id) {
  return `<div class="row admin-filters"><input type="search" id="lookup" placeholder="${label("Search")}" ${attrs("Search")}>
 ${id !== "customers" ? `<select id="status" ${attrs(id === "orders" ? "Order status" : "availability")}>${options(id === "orders" ? ["All", ...stages, "Cancelled"] : ["All", "Available", "Unavailable"])}</select>` : ""}
 <select id="admin-sort" ${attrs("Sort")}>${options(id === "orders" ? ["Newest", "Oldest", "Lowest", "Highest"] : id === "foods" ? ["Featured", "Name", "Lowest", "Highest"] : ["A–Z", "Z–A"])}</select></div>
 <section id="results" aria-live="polite"></section>`;
}
function adminEditor(f) {
  return (
    `<details class="panel" id="food-editor" ${f.food_id ? "open" : ""}><summary>${icon("edit")} ${label(f.food_id ? "Edit" : "New dish")}</summary>` +
    form(
      "editor",
      "Save",
      `<input type="hidden" name="food_id" value="${esc(f.food_id)}"><div class="fields">${fields(["name", "category", "price", "description", "image_url"], f, "editor")}</div>
 <div class="row">${["availability", "featured", "is_vegetarian"].map((k) => `<label class="check"><input type="checkbox" name="${k}" ${f[k] ? "checked" : ""}>${label(k)}</label>`).join("")}</div>`,
    ) +
    `</details>`
  );
}
async function admin(id, params) {
  if (!isAdmin()) return "";
  let html = "",
    rows = [];
  const heading =
      { foods: "Menu", orders: "Orders", customers: "Customers" }[id] ||
      "Dashboard",
    stamp = epoch;
  if (id === "foods") {
    rows = foods;
    const f = group(params.get("id"));
    html =
      (f ? link("admin/foods", "New dish") : "") +
      adminEditor(
        f || {
          availability: true,
          image_url: "assets/images/food-placeholder.svg",
        },
      ) +
      adminTable(id);
  } else if (id === "customers") {
    rows = await api("/admin/customers");
    html = adminTable(id);
  } else if (id === "orders") {
    rows = await api("/admin/orders");
    if (params.get("customer")) {
      rows = rows.filter((o) => o.user_id === params.get("customer"));
      html = link("admin/orders", "Clear all");
    }
    html += adminTable(id);
  } else {
    const d = await api("/admin/dashboard");
    const metrics = {
      Orders: d.orders,
      Customers: d.customers,
      Menu: d.foods,
      Revenue: money(d.revenue),
    };
    html = `<div class="stats">${Object.entries(metrics)
      .map(([s, v]) => `<div class="panel">${label(s)}<h2>${esc(v)}</h2></div>`)
      .join("")}</div>
 <div class="row">${Object.entries({
   Pending: 0,
   Delivered: 0,
   Cancelled: 0,
   ...d.statuses,
 })
   .map(([k, n]) => `<span>${badge(k)} <b>${esc(n)}</b></span>`)
   .join("")}</div>
 <section class="panel stack">${title("Revenue")}${
   Object.entries(d.sales)
     .sort()
     .map(
       ([day, n]) =>
         `<div class="row">${esc(day)}<meter aria-label="${label("Revenue")} ${esc(day)}" value="${Number(n)}" max="${Math.max(1, ...Object.values(d.sales))}"></meter>${money(n)}</div>`,
     )
     .join("") || money(0)
 }</section>
 <section>${title("Recent orders")}${orderList(d.recent, false)}</section>
 ${title("category")}<div class="row">${Object.entries(d.categories)
   .map(([c, n]) => `<span>${label(c)} · ${esc(n)}</span>`)
   .join("")}</div>`;
  }
  if (!isAdmin() || stamp !== epoch) return "";
  adminRows = rows;
  adminPage = 0;
  adminType = id || "";
  return wrap(
    `<aside>${control("sidebar", "Toggle sidebar", "menu")}${[
      ["admin", "Dashboard", "grid"],
      ["admin/foods", "Menu", "dish"],
      ["admin/orders", "Orders", "list"],
      ["admin/customers", "Customers", "user"],
    ]
      .map(
        ([path, s, p]) =>
          `<a href="#${path}" ${attrs(s)} ${heading === s ? 'aria-current="page"' : ""}>${icon(p)}<span>${label(s)}</span></a>`,
      )
      .join(
        "",
      )}</aside><div class="stack"><h1>${label(heading)}</h1>${html}</div>`,
    "layout" + (collapsed ? " collapsed" : ""),
  );
}
