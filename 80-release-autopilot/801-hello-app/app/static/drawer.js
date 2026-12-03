// The drawer: three underline tabs (About, Steps, Code). The markup lives in drawer.html,
// so this file only wires the tabs and draws the Code tab.
//
// The Code tab asks /code/deltas for what changed in server.py since the baseline commit,
// one commit at a time. It starts empty, then shows the Settings page once that change is
// merged and pulled, then the flag gate LaunchDarkly adds. It reads the list each time the
// tab opens, so a pull shows up without restarting the app. No keys are involved.
(function () {
  const drawer = document.getElementById("drawer");
  if (!drawer) return;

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

  fetch("/static/drawer.html")
    .then(function (response) { return response.text(); })
    .then(function (html) {
      drawer.innerHTML = html;
      drawer.querySelectorAll("[data-tab]").forEach(function (tab) {
        tab.addEventListener("click", function () { show(tab.dataset.tab); });
      });
      show("about");
    });
})();
