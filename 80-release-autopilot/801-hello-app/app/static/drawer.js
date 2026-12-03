// The drawer: three underline tabs (About, Steps, Code), plus a splitter on its left edge.
// The markup lives in drawer.html, so this file wires the tabs, draws the Code tab, and
// handles the resize.
//
// The Code tab asks /code/deltas for what changed in server.py since the baseline commit,
// one commit at a time. It starts empty, then shows the Settings page once that change is
// merged and pulled, then the flag gate LaunchDarkly adds. It reads the list each time the
// tab opens, so a pull shows up without restarting the app. No keys are involved.
(function () {
  const drawer = document.getElementById("drawer");
  if (!drawer) return;
  const layout = drawer.parentElement;

  const MESSAGES = {
    "no-git": "git is not available here, so there is nothing to show.",
    "no-baseline": "Nothing to show yet. This tab compares server.py with the baseline commit that the baseline step makes in your repo. Run the app from that repo.",
    empty: "Nothing yet. After you merge the Settings change and pull, it appears here.",
  };

  // Build nodes with textContent, never innerHTML: commit subjects and author names
  // come from git and are not ours to trust.
  function node(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
  }

  function renderDelta(delta) {
    const box = node("div", "delta");
    box.appendChild(node("h3", "", delta.subject));
    const meta = node("p", "meta", delta.author + " · " + delta.date);
    if (/launchdarkly/i.test(delta.author)) meta.appendChild(node("span", "badge", "LaunchDarkly commit"));
    box.appendChild(meta);

    const diff = node("pre", "diff");
    delta.diff.split("\n").forEach(function (line) {
      const kind = line.startsWith("@@") ? "hunk" : line.startsWith("+") ? "add" : line.startsWith("-") ? "del" : "";
      diff.appendChild(node("span", "line " + kind, line));
    });
    box.appendChild(diff);
    return box;
  }

  function loadDeltas() {
    const target = drawer.querySelector("#deltas");
    fetch("/code/deltas")
      .then(function (response) { return response.json(); })
      .then(function (data) {
        target.replaceChildren();
        if (data.status !== "ok") {
          target.appendChild(node("p", "", MESSAGES[data.status] || "No code to show."));
        } else if (data.deltas.length === 0) {
          target.appendChild(node("p", "", MESSAGES.empty));
        } else {
          data.deltas.forEach(function (delta) { target.appendChild(renderDelta(delta)); });
        }
      })
      .catch(function () { target.textContent = "Could not load the code changes."; });
  }

  function show(name) {
    drawer.querySelectorAll("[data-tab]").forEach(function (tab) {
      tab.setAttribute("aria-selected", String(tab.dataset.tab === name));
    });
    drawer.querySelectorAll("[data-panel]").forEach(function (panel) {
      panel.hidden = panel.dataset.panel !== name;
    });
    if (name === "code") loadDeltas();
  }

  // --- Resize -----------------------------------------------------------------------
  // The width is a CSS variable on the layout, so the grid does the work. It is saved in
  // localStorage under "lab-drawer-width". Drag the left edge, use the arrow keys when
  // the splitter has focus, or double-click it to go back to the default.
  const WIDTH_KEY = "lab-drawer-width";
  const MIN_WIDTH = 256;  // 16rem, the smallest the CSS allows
  const STEP = 16;        // pixels per arrow-key press

  function clampWidth(px) {
    const widest = Math.min(720, Math.round(window.innerWidth * 0.6));
    return Math.min(Math.max(widest, MIN_WIDTH), Math.max(MIN_WIDTH, Math.round(px)));
  }

  function setWidth(px) {
    layout.style.setProperty("--drawer-width", clampWidth(px) + "px");
  }

  function currentWidth() {
    return drawer.getBoundingClientRect().width;
  }

  function saveWidth() {
    try { localStorage.setItem(WIDTH_KEY, String(Math.round(currentWidth()))); } catch (error) { /* private mode */ }
  }

  function resetWidth() {
    layout.style.removeProperty("--drawer-width");
    try { localStorage.removeItem(WIDTH_KEY); } catch (error) { /* private mode */ }
  }

  function addSplitter() {
    const grip = node("div", "grip");
    grip.setAttribute("role", "separator");
    grip.setAttribute("aria-orientation", "vertical");
    grip.setAttribute("aria-label", "Resize the guide. Arrow keys or drag. Double-click to reset.");
    grip.tabIndex = 0;
    drawer.appendChild(grip);

    let dragging = false;
    grip.addEventListener("pointerdown", function (event) {
      dragging = true;
      grip.setPointerCapture(event.pointerId);
      document.body.classList.add("resizing");
    });
    grip.addEventListener("pointermove", function (event) {
      if (!dragging) return;
      // The pointer sets the drawer's right-hand distance from the layout's inner edge.
      const inner = layout.getBoundingClientRect().right - parseFloat(getComputedStyle(layout).paddingRight);
      setWidth(inner - event.clientX);
    });
    function stopDragging() {
      if (!dragging) return;
      dragging = false;
      document.body.classList.remove("resizing");
      saveWidth();
    }
    grip.addEventListener("pointerup", stopDragging);
    grip.addEventListener("pointercancel", stopDragging);
    grip.addEventListener("dblclick", resetWidth);
    grip.addEventListener("keydown", function (event) {
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      event.preventDefault();
      setWidth(currentWidth() + (event.key === "ArrowLeft" ? STEP : -STEP));
      saveWidth();
    });

    let saved = 0;
    try { saved = Number(localStorage.getItem(WIDTH_KEY)); } catch (error) { /* private mode */ }
    if (saved) setWidth(saved);
  }

  fetch("/static/drawer.html")
    .then(function (response) { return response.text(); })
    .then(function (html) {
      drawer.innerHTML = html;
      drawer.querySelectorAll("[data-tab]").forEach(function (tab) {
        tab.addEventListener("click", function () { show(tab.dataset.tab); });
      });
      addSplitter();
      if (window.labCue) window.labCue.bind(drawer); // the Volume and Mute controls on About
      show("about");
    });
})();
