const autoFill = {
  name: "name",
  phone: "tel",
  email: "email",
  current_password: "current-password",
  password: "new-password",
  confirm_password: "new-password",
  house_number: "address-line1",
  street: "address-line2",
  city: "address-level2",
  state: "address-level1",
  pincode: "postal-code",
};
function fields(keys, obj = {}, context = "") {
  return keys
    .map((k) => {
      const secret = k.includes("password"),
        login = context === "login",
        editor = context === "editor",
        type = secret
          ? "password"
          : k === "email"
            ? "email"
            : k === "phone"
              ? "tel"
              : k === "price"
                ? "number"
                : "text";
      const attrsText = {
        phone: 'inputmode="numeric" pattern="[6-9][0-9]{9}" maxlength="10"',
        pincode: 'inputmode="numeric" pattern="[1-9][0-9]{5}" maxlength="6"',
        name: 'minlength="2" maxlength="100"',
        price: 'min="0.01" step=".01" max="999999.99"',
        description: 'minlength="2" maxlength="500"',
        category: 'minlength="2" maxlength="60"',
        image_url: 'maxlength="500"',
      };
      const autocomplete = editor
        ? "off"
        : k === "email" && login
          ? "username"
          : secret && login
            ? "current-password"
            : autoFill[k] || "off";
      const id = (context || "field") + "-" + k;
      return `<div class="field-wrap"><label for="${id}">${label(k)}</label>
 <div class="field"><input id="${id}" name="${k}" type="${type}" autocomplete="${autocomplete}" aria-describedby="${id}-hint" required ${secret ? "" : `value="${esc(obj[k])}"`} ${secret && k !== "current_password" ? 'minlength="8" maxlength="128"' : attrsText[k] || 'maxlength="150"'}>
 ${secret ? `<button type="button" class="icon-button eye" data-ui="eye" aria-controls="${id}" aria-pressed="false" ${attrs("Show password")}>${icon("eye")}</button>` : ""}</div>
 <small id="${id}-hint" class="hint" aria-live="polite"></small>
 ${k === "password" && context === "register" ? `<div id="strength" hidden><meter aria-label="${label("password")}" min="0" max="4"></meter><small></small></div>` : ""}</div>`;
    })
    .join("");
}
function form(id, s, html) {
  const passwords = ["login", "register", "password"].includes(id);
  return `<form class="stack" id="${id}" novalidate>${id === "password" ? `<input type="text" autocomplete="username" hidden value="${esc(user.email)}">` : ""}${html}
 ${passwords ? `<label class="check"><input class="show-password" type="checkbox" autocomplete="off">${label("Show password")}</label>` : ""}
 <p class="form-error" role="alert"></p><button type="submit" class="primary">${label(s)}${icon("arrow", 18)}</button></form>`;
}
function authScreen(reg) {
  const mode = reg ? "register" : "login";
  return wrap(
    `<div class="auth-layout">
 <div class="auth-art"><img src="/static/assets/images/feast.webp" alt=""><div>${label("Good food.")}<br>${label("Delivered.")}</div></div>
 <div class="auth-form stack"><div>${$(".brand").outerHTML}</div><h1>${label(reg ? "Create account" : "Welcome back")}</h1>
 ${form(mode, reg ? "Register" : "Log in", fields(reg ? ["name", "email", "phone", "password", "confirm_password"] : ["email", "password"], {}, mode))}
 <p>${label(reg ? "Already registered?" : "New to FoodExpress?")} ${link(reg ? "login" : "register", reg ? "Log in" : "Register")}</p>
 </div></div>`,
    "auth-page",
  );
}
function toggleSecrets(container, show) {
  container.querySelector(".show-password").checked = show;
  container.querySelectorAll(".eye").forEach((btn) => {
    const field = btn.previousElementSibling,
      from = field.selectionStart,
      to = field.selectionEnd;
    field.type = show ? "text" : "password";
    if (from !== null) field.setSelectionRange(from, to);
    btn.setAttribute("aria-pressed", String(show));
    btn.title = btn.ariaLabel = t(show ? "Hide password" : "Show password");
    btn.innerHTML = icon(show ? "hide" : "eye");
  });
}
function validateField(el, submit = false) {
  const holder = el.closest(".field-wrap");
  if (!holder) return true;
  const k = el.name,
    value = el.value,
    same = k === "confirm_password",
    confirmation = el.form.elements.confirm_password;
  const hint = holder.querySelector(".hint");
  let error = "";
  if ((submit || value) && !value.trim()) error = "Required";
  else if (same && value && value !== el.form.elements.password.value)
    error = "Passwords do not match";
  else if (
    value &&
    k.includes("password") &&
    k !== "current_password" &&
    (value.length < 8 || value.length > 128)
  )
    error = "Password must contain 8 to 128 characters";
  else if (value && !el.validity.valid)
    error =
      {
        email: "Invalid email address",
        phone: "Enter a valid 10-digit Indian mobile number",
        pincode: "Invalid PIN code",
        name: "Name must contain 2 to 100 characters",
        price: "Invalid price",
      }[k] || "Invalid " + k;
  el.setAttribute("aria-invalid", String(!!error));
  hint.classList.toggle("match", !error && same);
  hint.textContent = error
    ? t(error)
    : same && value
      ? t("Passwords match")
      : "";
  if (k === "password") {
    const strength = el.form.querySelector("#strength");
    if (strength) {
      const strengthLevel =
        value.length < 8
          ? 1
          : value.length >= 16
            ? 4
            : value.length >= 12
              ? 3
              : 2;
      strength.hidden = !value;
      strength.querySelector("meter").value = strengthLevel;
      strength.querySelector("small").textContent = t(
        ["", "Too short", "Meets minimum", "Good length", "Long password"][
          strengthLevel
        ],
      );
    }
    if (confirmation?.value) validateField(confirmation);
  }
  return !error;
}
function validateForm(el) {
  const bad = [...el.querySelectorAll(".field input")].filter(
    (input) => !validateField(input, true),
  );
  if (bad.length) bad[0].focus();
  return !bad.length;
}
const badge = (s) =>
  `<span class="badge ${["Delivered", "Confirmed"].includes(s) ? "positive" : s === "Cancelled" ? "negative" : ""}">${label(s)}</span>`;
const dateTime = (v) =>
  esc(
    new Date(v).toLocaleString(document.documentElement.lang + "-IN", {
      dateStyle: "medium",
      timeStyle: "short",
    }),
  );
function bill(order, edit = false) {
  return `<div class="basket">${order.items
    .map((i) => {
      const f = group(i.food_id);
      return `<div class="basket-item">${photo(f)}<div class="stack"><strong>${esc(i.name)}</strong><span class="muted small">${money(i.price)} ${edit ? "" : " × " + i.quantity} ${i.availability === false ? label("Unavailable") : ""}</span>
 ${edit ? `<div class="row">${quantity(i.food_id, i.quantity)}<button class="icon-button" type="button" data-action="remove" data-id="${esc(i.food_id)}" ${attrs("Remove")}>${icon("trash", 18)}</button></div>` : ""}</div><b>${money(i.subtotal)}</b></div>`;
    })
    .join("")}
 <div class="totals">${["subtotal", "delivery_fee", "total_amount"].map((k) => `<p class="tools">${label(k)}<strong>${money(order[k])}</strong></p>`).join("")}</div></div>`;
}
function drawer() {
  const blocked = cart.items.some((i) => !i.availability);
  return `<div class="drawer-head tools"><h2 id="overlay-title">${label("Cart")} (${cartSize()})</h2>${closeControl()}</div>
 ${
   cart.items.length
     ? `<div class="drawer-body">${bill(cart, true)}<button data-ui="confirm" data-id="clear" class="text-btn">${label("Clear cart")}</button></div>
 <div class="drawer-end stack">${blocked ? `<p role="alert">${label("Check cart availability")}</p>` : `<a href="#checkout" class="primary">${label("Checkout")} · ${money(cart.total_amount)} ${icon("arrow")}</a>`}
 <a href="#menu">${label("Continue shopping")}</a></div>`
     : empty("Your cart is empty", "cart")
 }`;
}
function smsChoice() {
  const available = cart.sms_available === true;
  return `<div class="sms-choice">
 <label class="check"><input type="checkbox" name="sms_consent" value="yes" autocomplete="off" aria-describedby="sms-hint" ${available ? "" : "disabled"}>${label("Send me order updates via SMS")}</label>
 <small id="sms-hint" class="muted">${label(available ? "Only for this order. Stop anytime in order tracking." : "SMS updates are currently unavailable.")}</small>
 </div>`;
}
function checkout() {
  return wrap(
    `<div class="stack"><div class="row steps"><a href="#cart" class="text-btn">${icon("left")}${label("Cart")}</a>${icon("next", 16)}<b>${label("Checkout")}</b>${icon("next", 16)}<span class="muted">${label("Confirmation")}</span></div><h1>${label("Checkout")}</h1>
 ${
   !cart.items.length
     ? empty("Your cart is empty", "cart")
     : cart.items.some((i) => !i.availability)
       ? `<a href="#cart">${label("Check cart availability")}</a>`
       : `<div class="columns"><section class="stack"><div class="panel row">${initials()}<div><b>${esc(user.name)}</b><p class="muted">${esc(user.phone)} · ${esc(user.email)}</p></div></div>
 <div class="panel stack">${form("checkout", "Place COD order", title("Delivery address") + `<div class="fields">${fields(address, user.address || {}, "checkout")}</div><div class="payment row">${icon("check")} ${label("Cash on delivery")}</div>${smsChoice()}`)}</div></section>
 <section class="panel summary">${title("Order summary")}${bill(cart)}</section></div>
 <div class="paybar"><strong>${money(cart.total_amount)}</strong><button type="submit" form="checkout" class="primary">${label("Place COD order")}</button></div>`
 }</div>`,
    "checkout-page",
  );
}
function orderList(list, showMenu = true) {
  return list.length
    ? list
        .map(
          (o) =>
            `<a class="tools line" href="#order/${esc(o.order_id)}"><span><strong>#${esc(o.order_id.slice(0, 8))}</strong><small>${dateTime(o.created_at)}</small></span>${badge(o.order_status)}${badge(o.payment_status)}<b>${money(o.total_amount)}</b>${icon("next", 17)}</a>`,
        )
        .join("")
    : showMenu
      ? empty("No matching orders", "list")
      : `<p class="muted">${label("No matching orders")}</p>`;
}
function tracking(o) {
  const s = o.order_status,
    id = o.order_id,
    next = stages[stages.indexOf(s) + 1];
  return `<section class="stack" data-tracking="${esc(id)}" data-stage="${esc(s)}" aria-live="polite">
 <div class="tools"><div class="row">${title("Order")} #${esc(id.slice(0, 8))}${badge(s)}</div>${button("refresh", "Refresh")}</div>
 <div class="columns"><div class="stack"><div class="panel stack">${title("Order status")}
 <ol class="timeline">${o.status_history.map((h) => `<li>${icon("check", 15)}<div><b>${label(h.status)}</b><small>${dateTime(h.at)}</small></div></li>`).join("")}</ol>
 <div class="actions">${s === "Pending" || (isAdmin() && s === "Confirmed") ? `<button data-ui="confirm" data-id="cancel" data-key="${esc(id)}">${label("Cancel order")}</button>` : ""}
 ${isAdmin() && next && s !== "Cancelled" ? button("advance", next, id, true) : ""}</div>
 ${!isAdmin() && o.sms_updates && !["Delivered", "Cancelled"].includes(s) ? `<button type="button" class="text-btn" data-action="stop-sms" data-id="${esc(id)}">${label("Stop SMS updates")}</button>` : ""}</div>
 <div class="panel stack">${title("Delivery address")}<p>${esc(address.map((k) => o.delivery_address[k]).join(", "))}</p><b>${label("Cash on delivery")} · ${label(o.payment_status)}</b></div></div>
 <div class="panel">${title("Order summary")}${bill(o)}</div></div></section>`;
}
async function customer(page, id) {
  if (page === "favorites")
    return wrap(
      title("Favorites") +
        grid(foods.filter((f) => favorites.includes(f.food_id))),
      "stack",
    );
  if (page === "checkout") {
    cart = await api("/cart");
    return checkout();
  }
  if (page === "orders")
    return wrap(
      `<div class="tools"><h1>${label("Orders")}</h1>${button("refresh", "Refresh")}</div><div>${orderList(await api("/orders"))}</div>`,
      "stack",
    );
  if (["order", "confirmed"].includes(page) && /^[a-f0-9]{64}$/.test(id)) {
    const order = await api("/orders/" + id);
    return wrap(
      (page === "confirmed"
        ? `<div class="success row">${icon("check", 30)}<h1>${label("Order placed")}</h1></div>`
        : "") +
        `<a class="text-btn" href="#${isAdmin() ? "admin/" : ""}orders">${icon("left")}${label("Orders")}</a>` +
        tracking(order),
      "stack order-page",
    );
  }
  if (page === "account" || page === "profile") {
    const head = `<div class="tools customer-head"><div class="row">${initials()}<div><h1>${esc(user.name)}</h1><p class="muted">${esc(user.email)}</p></div></div>${button("logout", "Log out")}</div>`;
    if (page === "profile")
      return wrap(
        head +
          `<nav class="row">${link("account", "Account")}${link("orders", "Orders")}${link("favorites", "Favorites")}</nav><div class="columns"><div class="stack"><section class="panel stack">${title("Profile")}${form("profile", "Save", fields(["name", "phone"], user, "profile"))}</section>
 <section class="panel stack">${title("Delivery address")}${form("address", "Save", `<div class="fields">${fields(address, user.address || {}, "address")}</div>`)}</section></div>
 <section class="panel stack">${title("Change password")}${form("password", "Change password", fields(["current_password", "password", "confirm_password"], {}, "change"))}</section></div>`,
        "stack",
      );
    const history = await api("/orders"),
      active = history.filter(
        (o) => !["Cancelled", "Delivered"].includes(o.order_status),
      );
    return wrap(
      head +
        `<div class="tools panel">${link("profile", "Profile")}${link("profile", user.address?.city || "Delivery address")}</div><div class="stats">${[
          ["orders", "Orders", history.length],
          ["favorites", "Favorites", favorites.length],
          ["cart", "Cart", cartSize()],
        ]
          .map(
            ([path, s, n]) =>
              `<a href="#${path}" class="panel">${label(s)}<div class="tools">${title(String(n))}${icon("arrow")}</div></a>`,
          )
          .join(
            "",
          )}</div>${title("Active orders")}<section>${orderList(active, false)}</section>${title("Recent orders")}<section>${orderList(history.slice(0, 5))}</section>`,
      "stack",
    );
  }
}
// Keep the visible order current without rebuilding unrelated views or moving focus.
let checkingOrder = false;
setInterval(async () => {
  const panel = $("[data-tracking]");
  if (
    !panel ||
    busy ||
    checkingOrder ||
    document.hidden ||
    ["Delivered", "Cancelled"].includes(panel.dataset.stage)
  )
    return;
  checkingOrder = true;
  try {
    const order = await api("/orders/" + panel.dataset.tracking);
    if (
      panel.isConnected &&
      !busy &&
      panel.dataset.stage !== order.order_status
    ) {
      panel.outerHTML = tracking(order);
      FoodExpress.showToast(t(order.order_status));
    }
  } catch (e) {
    if (panel.isConnected) FoodExpress.showToast(t(e.message), "error");
  } finally {
    checkingOrder = false;
  }
}, 10000);
