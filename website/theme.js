// The website is dark until somebody chooses light. Loaded before the page is drawn, or it would flash
(() => {
  const root = document.documentElement;
  try { if (localStorage.getItem("theme") === "light") root.dataset.theme = "light"; } catch { /* Stays dark */ }

  // The bar of the browser on a phone, in the color of the page
  const bar = document.head.appendChild(Object.assign(document.createElement("meta"), { name: "theme-color" }));
  const paint = () => bar.content = root.dataset.theme === "light" ? "#fafafb" : "#222226";
  paint();

  document.addEventListener("DOMContentLoaded", () => {
    const button = document.querySelector(".theme");
    if (!button) return;

    const update = () => button.setAttribute("aria-pressed", root.dataset.theme !== "light");
    button.hidden = false;
    button.addEventListener("click", () => {
      if (root.dataset.theme === "light") delete root.dataset.theme;
      else root.dataset.theme = "light";
      try { localStorage.setItem("theme", root.dataset.theme || "dark"); } catch { /* Only for this page then */ }
      update();
      paint();
    });
    update();
  });
})();
