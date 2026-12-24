/* Shared navigation behaviour and language selection. */
(() => {
  const system = matchMedia("(prefers-color-scheme: dark)");
  const applyTheme = () => {
    let theme;
    try {
      theme = localStorage.getItem("foodexpress-theme");
    } catch {}
    document.documentElement.dataset.theme =
      theme || (system.matches ? "dark" : "light");
    document.querySelector('[name="theme-color"]').content =
      document.documentElement.dataset.theme === "dark" ? "#191817" : "#fff";
  };
  applyTheme();
  system.addEventListener("change", () => {
    applyTheme();
    window.header?.();
  });
  document.querySelector("#theme").onclick = () => {
    const next =
      document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    try {
      localStorage.setItem("foodexpress-theme", next);
    } catch {}
    applyTheme();
    document.documentElement.dataset.theme = next;
    window.header?.();
  };
  const menuButton = document.querySelector(".menu-toggle");
  const navigation = document.querySelector("#primary-navigation");

  if (menuButton && navigation) {
    menuButton.addEventListener("click", () => {
      const isOpen = navigation.classList.toggle("is-open");
      menuButton.setAttribute("aria-expanded", String(isOpen));
      menuButton.setAttribute(
        "aria-label",
        t(isOpen ? "Close navigation" : "Open navigation"),
      );
    });
  }

  const selector = document.querySelector("#language-selector");
  const translations = window.FoodExpressTranslations || {};
  const supportedLanguages = ["en", "te", "hi", "ta"];

  function applyLanguage(language) {
    const selected = supportedLanguages.includes(language) ? language : "en";
    const dictionary = translations[selected] || translations.en || {};
    document.documentElement.lang = selected;

    document.querySelectorAll("[data-i18n]").forEach((element) => {
      const key = element.dataset.i18n;
      const translatedText =
        dictionary[key] || (translations.en && translations.en[key]);
      if (translatedText) element.textContent = translatedText;
    });

    if (selector) selector.value = selected;
    try {
      localStorage.setItem("foodexpress-language", selected);
    } catch (error) {
      console.warn(
        "Language preference could not be saved in this browser.",
        error,
      );
    }
  }

  let savedLanguage = "en";
  try {
    savedLanguage = localStorage.getItem("foodexpress-language") || "en";
  } catch (error) {
    console.warn(
      "Language preference could not be read in this browser.",
      error,
    );
  }

  applyLanguage(savedLanguage);
  if (selector)
    selector.addEventListener("change", (event) =>
      applyLanguage(event.target.value),
    );
  window.FoodExpress = window.FoodExpress || {};
  window.FoodExpress.applyLanguage = applyLanguage;
})();
