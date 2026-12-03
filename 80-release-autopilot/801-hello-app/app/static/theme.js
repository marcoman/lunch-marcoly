// Color theme: follow the OS by default, or let the reader pick Light or Dark.
// The choice is saved in localStorage under "lab-theme". No saved value means "Auto",
// which lets the prefers-color-scheme media query in app.css decide.
//
// This script runs in <head>, before the page paints, so a saved choice never flashes
// the wrong theme. The toggle itself is added once the header exists.
//
// The monitor (80-release-autopilot/monitor) shares this file and frames the app. A frame
// on another port cannot read this page's localStorage, so when the app is framed it hides
// its own toggle and takes the choice from the monitor by postMessage. When the toggle
// changes, this script fires a "lab-theme" event on the document for the monitor to pass on.
(function () {
  const KEY = "lab-theme";
  const root = document.documentElement;
  const framed = window.parent !== window;

  function saved() {
    try { return localStorage.getItem(KEY); } catch (error) { return null; }
  }

  function apply(choice) {
    if (choice === "light" || choice === "dark") root.setAttribute("data-theme", choice);
    else root.removeAttribute("data-theme");
  }

  apply(saved());

  if (framed) {
    window.addEventListener("message", function (event) {
      const data = event.data || {};
      if (event.source !== window.parent || data.type !== "lab-theme") return;
      if (["system", "light", "dark"].indexOf(data.choice) === -1) return;
      apply(data.choice === "system" ? null : data.choice);
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    const header = document.querySelector(".top");
    if (!header || framed) return;

    const group = document.createElement("div");
    group.className = "theme";
    group.setAttribute("role", "group");
    group.setAttribute("aria-label", "Color theme");

    function mark() {
      const current = saved() || "system";
      group.querySelectorAll("button").forEach(function (button) {
        button.setAttribute("aria-pressed", String(button.dataset.choice === current));
      });
    }

    function choose(choice) {
      try {
        if (choice === "system") localStorage.removeItem(KEY);
        else localStorage.setItem(KEY, choice);
      } catch (error) { /* private mode: the choice lasts only for this page */ }
      apply(choice === "system" ? null : choice);
      mark();
      document.dispatchEvent(new CustomEvent("lab-theme", { detail: choice }));
    }

    [["system", "Auto"], ["light", "Light"], ["dark", "Dark"]].forEach(function (pair) {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.choice = pair[0];
      button.textContent = pair[1];
      button.addEventListener("click", function () { choose(pair[0]); });
      group.appendChild(button);
    });

    header.appendChild(group);
    mark();
  });
})();
