/* Small shared utilities. Page-specific features will be added in later parts. */
(() => {
  const yearElement = document.querySelector("#current-year");
  if (yearElement) yearElement.textContent = new Date().getFullYear();

  window.FoodExpress = window.FoodExpress || {};
  window.FoodExpress.formatCurrency = (amount) => {
    const numericAmount = Number(amount);
    if (!Number.isFinite(numericAmount)) return "₹0.00";
    return new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: "INR",
      minimumFractionDigits: Number.isInteger(numericAmount) ? 0 : 2,
    }).format(numericAmount);
  };

  window.FoodExpress.showToast = (message, type = "success") => {
    const region = document.querySelector("#toast-region");
    if (!region) return;
    const toast = document.createElement("div");
    toast.className = `toast${type === "success" ? " toast-success" : ""}`;
    toast.textContent = message;
    (document.querySelector("dialog[open]") || region).appendChild(toast);
    toast.setAttribute("role", "status");
    window.setTimeout(() => toast.remove(), 2800);
  };
})();
