(function () {
  "use strict";

  function currentTheme() {
    return document.documentElement.classList.contains("dark") ? "dark" : "light";
  }

  function syncThemeButtons() {
    var dark = currentTheme() === "dark";
    var label = dark ? "Ativar tema claro" : "Ativar tema escuro";
    document.querySelectorAll("[data-theme-toggle]").forEach(function (button) {
      button.setAttribute("aria-label", label);
      button.setAttribute("title", label);
    });
  }

  window.getTheme = currentTheme;

  window.setTheme = function (theme) {
    var next = theme === "dark" ? "dark" : "light";
    var dark = next === "dark";
    document.documentElement.classList.toggle("dark", dark);
    document.documentElement.dataset.theme = next;
    document.documentElement.style.colorScheme = next;
    try {
      localStorage.setItem("profitbi-theme", next);
    } catch (error) {
      // localStorage indisponível: mantém o tema apenas nesta sessão.
    }
    document.dispatchEvent(new CustomEvent("profitbi:themechange", { detail: { theme: next } }));
  };

  window.toggleTheme = function () {
    window.setTheme(currentTheme() === "dark" ? "light" : "dark");
  };

  window.syncThemeButtons = syncThemeButtons;
  syncThemeButtons();
  document.addEventListener("profitbi:themechange", syncThemeButtons);
  document.addEventListener("DOMContentLoaded", syncThemeButtons);

  window.getSidebarCollapsed = function () {
    try {
      return window.localStorage.getItem("profitbi-sidebar-collapsed") === "true";
    } catch {
      return false;
    }
  };

  window.setSidebarCollapsed = function (value) {
    try {
      window.localStorage.setItem(
        "profitbi-sidebar-collapsed",
        value ? "true" : "false"
      );
    } catch {
      // localStorage indisponível: mantém o estado apenas na sessão.
    }
  };

  function initIcons() {
    if (window.lucide && typeof window.lucide.createIcons === "function") {
      window.lucide.createIcons();
    }
  }

  document.addEventListener("DOMContentLoaded", initIcons);
  document.addEventListener("htmx:afterSwap", initIcons);
  document.addEventListener("htmx:afterSettle", initIcons);

  document.body.addEventListener("htmx:configRequest", function (event) {
    const meta = document.querySelector('meta[name="csrf-token"]');
    if (meta && meta.content) {
      event.detail.headers["X-CSRF-Token"] = meta.content;
    }
  });

  window.copyShareUrl = function (id, button) {
    const input = document.getElementById(id || "share-url");
    if (!input) return;
    const value = input.value;
    const done = function () {
      if (!button) return;
      const original = button.textContent;
      button.textContent = "Copiado!";
      window.setTimeout(function () {
        button.textContent = original;
      }, 1800);
    };

    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(value).then(done).catch(function () {
        input.select();
        document.execCommand("copy");
        done();
      });
    } else {
      input.select();
      document.execCommand("copy");
      done();
    }
  };

  window.setTimeout(function () {
    document.querySelectorAll("[data-flash]").forEach(function (element) {
      element.style.transition = "opacity .3s ease, transform .3s ease";
      element.style.opacity = "0";
      element.style.transform = "translateY(-4px)";
      window.setTimeout(function () {
        element.remove();
      }, 350);
    });
  }, 6000);
})();
