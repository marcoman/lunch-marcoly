// The monitor page: it asks /api/state every few seconds and draws what comes back.
//
// Layout: the 801 app in a frame on the left, and a drawer on the right with four tabs.
// Timeline is the working tab. It shows what to do next, where the monitor reads from, the
// state of the pull request, checks, plan, and flag, and the rail of events. Changes shows the
// pull request's commits as diffs. About and Steps explain the page.
//
// Changes: a status pill that changes after the first render grows, goes bold, and fades back
// (the pulse classes in app.css). A rising pair plays when the change is good (on, success,
// merged) and a falling pair when it is bad (off, failed, closed). See cue.js.
//
// Everything that comes from GitHub or LaunchDarkly (titles, comments, author names) is
// untrusted text. It is written with textContent, never innerHTML, and a link is used only
// when it points at github.com.
(function () {
  const drawer = document.getElementById("drawer");
  const frame = document.getElementById("app-frame");
  const appDown = document.getElementById("app-down");
  let pollMs = 10000;
  let appOrigin = "";

  function node(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
  }

  function link(text, url) {
    if (!/^https:\/\/github\.com\//.test(url || "")) return node("span", "", text);
    const anchor = node("a", "", text);
    anchor.href = url;
    anchor.target = "_blank";
    anchor.rel = "noopener noreferrer";
    return anchor;
  }

  function clock(seconds) {
    return new Date(seconds * 1000).toLocaleTimeString([], { hour12: false });
  }


  // --- Change cues ----------------------------------------------------------------------------
  // Each render registers its status pills with track(). announce() compares them with the last
  // render, pulses the ones that changed, and plays one sound for the whole poll. Nothing pulses
  // on the first render, because nothing has changed yet.
  const seen = new Map(); // id -> value at the last render
  let pending = [];
  let rendered = false;

  // tone is "up", "down", or "flat" (a change that is neither good nor bad). It may be a
  // function of the previous value, for a pill whose meaning depends on where it came from.
  function track(element, id, value, tone) {
    pending.push({ element: element, id: id, value: value, tone: tone });
    return element;
  }

  function announce() {
    let up = false;
    let down = false;
    pending.forEach(function (item) {
      const before = seen.get(item.id);
      if (rendered && before !== item.value) {
        const tone = typeof item.tone === "function" ? item.tone(before) : item.tone;
        item.element.classList.add("pulse-" + tone);
        setTimeout(function () { item.element.classList.remove("pulse-" + tone); }, 2500);
        if (tone === "up") up = true;
        if (tone === "down") down = true;
      }
      seen.set(item.id, item.value);
    });
    pending = [];
    rendered = true;
    if (window.labCue) {
      if (down) window.labCue.play("down"); // bad news wins when both happen in one poll
      else if (up) window.labCue.play("up");
    }
  }

  // --- Theme: the app in the frame follows this page's Auto / Light / Dark choice ------------
  // localStorage is per origin, and the app is on another port, so the choice is sent to it.
  // theme.js fires "lab-theme" on this page whenever the toggle changes.
  function sendTheme() {
    if (!frame.contentWindow || !appOrigin) return;
    let choice = "system";
    try { choice = localStorage.getItem("lab-theme") || "system"; } catch (error) { /* private mode */ }
    frame.contentWindow.postMessage({ type: "lab-theme", choice: choice }, appOrigin);
  }
  frame.addEventListener("load", sendTheme);
  document.addEventListener("lab-theme", sendTheme);

  // --- Timeline tab ---------------------------------------------------------------------------
  function chip(label, source) {
    const element = node("span", "chip" + (source.ok ? "" : " bad"), label);
    if (source.message) element.title = source.message;
    return track(element, "chip:" + label, source.ok ? "ok" : "down", source.ok ? "up" : "down");
  }

  function card(title) {
    const box = node("div", "card");
    box.appendChild(node("h3", "", title));
    return box;
  }

  // kind colors the pill. id and tone make it pulse when its text changes (see track).
  function stateBadge(text, kind, id, tone) {
    const badge = node("span", "state " + kind, text);
    return id ? track(badge, id, text, tone) : badge;
  }

  function toneOf(kind) {
    return kind === "good" ? "up" : kind === "bad" ? "down" : "flat";
  }

  function resultKind(check) {
    if (check.status !== "completed") return "wait";
    return check.conclusion === "success" ? "good" : "bad";
  }

  function renderCards(state) {
    const cards = document.getElementById("cards");
    cards.replaceChildren();

    const pr = card("Pull request");
    if (!state.pr) {
      pr.appendChild(track(node("p", "big", "None yet for branch " + state.config.branch), "pr", "none", "flat"));
    } else {
      const line = node("p", "big");
      line.appendChild(link("#" + state.pr.number + " " + state.pr.title, state.pr.url));
      const kind = state.pr.state === "merged" ? "good" : state.pr.state === "closed" ? "bad" : "wait";
      line.appendChild(stateBadge(state.pr.state, kind, "pr", toneOf(kind)));
      track(line.firstChild, "pr-number", state.pr.number, "flat");
      pr.appendChild(line);
      pr.appendChild(node("p", "small", (state.pr.draft ? "Draft. " : "Ready for review. ") + "Latest commit " + state.pr.head));
    }
    cards.appendChild(pr);

    const checks = card("LaunchDarkly checks");
    if (state.checks.length === 0) checks.appendChild(node("p", "big", "None yet"));
    state.checks.forEach(function (check) {
      const line = node("p", "big", check.name.replace(/^LaunchDarkly \/ /, ""));
      line.appendChild(stateBadge(check.status === "completed" ? check.conclusion : check.status.replace("_", " "), resultKind(check), "check:" + check.name, toneOf(resultKind(check))));
      checks.appendChild(line);
      if (check.title) checks.appendChild(node("p", "small", check.title));
    });
    cards.appendChild(checks);

    const plan = card("Plan");
    const proposal = state.proposal;
    const labels = {
      none: "Waiting for a plan",
      recommended: "Flag recommended: " + proposal.flagKey,
      created: "Flag created: " + proposal.flagKey,
      "no-flag": "No flag recommended",
      other: "LaunchDarkly commented",
    };
    const planTone = proposal.state === "recommended" || proposal.state === "created" ? "up" : "flat";
    plan.appendChild(track(node("p", "big", labels[proposal.state] || "Waiting for a plan"), "plan", proposal.state + ":" + proposal.flagKey, planTone));
    if (proposal.summary && proposal.state === "other") plan.appendChild(node("p", "small", proposal.summary));
    cards.appendChild(plan);

    const flag = card("Flag");
    if (!state.flag.key) {
      flag.appendChild(node("p", "big", "No flag key yet"));
      flag.appendChild(node("p", "small", "It appears once the plan or the gate in server.py names one."));
    } else {
      const line = node("p", "big", state.flag.key);
      // On is up. Off after on is down. A flag that appears (off) or is first seen is up or
      // flat, and a flag that vanishes is down.
      if (!state.flag.known) line.appendChild(stateBadge("unknown", "wait", "flag", "flat"));
      else if (!state.flag.exists) line.appendChild(stateBadge("not created", "wait", "flag", function (before) { return before === "on" || before === "off" ? "down" : "flat"; }));
      else if (state.flag.on) line.appendChild(stateBadge("on", "good", "flag", "up"));
      else line.appendChild(stateBadge("off", "wait", "flag", function (before) { return before === "on" ? "down" : "up"; }));
      flag.appendChild(line);
      flag.appendChild(node("p", "small", "Environment: " + state.flag.environment));
    }
    cards.appendChild(flag);
  }

  function renderRail(events) {
    const rail = document.getElementById("rail");
    rail.replaceChildren();
    if (events.length === 0) {
      rail.appendChild(node("li", "", "No events yet. They appear once the pull request exists."));
      return;
    }
    const names = { github: "GitHub", launchdarkly: "LaunchDarkly", you: "You" };
    events.forEach(function (event) {
      const item = node("li", "event source-" + event.source);
      const head = node("span", "when", clock(event.at));
      head.appendChild(node("span", "who", names[event.source] || event.source));
      item.appendChild(head);
      const title = node("span", "title");
      title.appendChild(link(event.title, event.url));
      item.appendChild(title);
      if (event.detail) item.appendChild(node("span", "detail", event.detail));
      rail.appendChild(item);
    });
  }

  function renderTimeline(state) {
    const next = document.getElementById("next");
    next.replaceChildren(node("strong", "", "Next: "), document.createTextNode(state.next));

    const chips = document.getElementById("chips");
    chips.replaceChildren(
      chip("GitHub", state.sources.github),
      chip("LaunchDarkly", state.sources.launchdarkly),
      chip("App", state.sources.app)
    );
    const problems = ["github", "launchdarkly", "app"]
      .filter(function (name) { return !state.sources[name].ok; })
      .map(function (name) { return state.sources[name].message; });
    const warnings = document.getElementById("warnings");
    warnings.hidden = problems.length === 0;
    warnings.textContent = problems.join(" · ");

    renderCards(state);
    renderRail(state.events);
    announce();
    document.getElementById("updated").textContent =
      "Updated " + clock(state.updated) + ". Asks GitHub and LaunchDarkly every " + state.config.pollSeconds + " seconds.";
  }

  // --- Changes tab ----------------------------------------------------------------------------
  function renderChanges(changes) {
    const target = document.getElementById("changes");
    target.replaceChildren();
    if (changes.length === 0) {
      target.appendChild(node("p", "", "Nothing yet. This fills in once the pull request exists."));
      return;
    }
    changes.forEach(function (change) {
      const box = node("div", "delta");
      box.appendChild(node("h3", "", change.subject));
      const meta = node("p", "meta", change.sha.slice(0, 7) + " · " + change.author + " · " + change.date);
      if (change.launchdarkly) meta.appendChild(node("span", "badge", "LaunchDarkly commit"));
      box.appendChild(meta);
      if (!change.diff) {
        box.appendChild(node("p", "", "No change to server.py in this commit."));
      } else {
        const diff = node("pre", "diff");
        change.diff.split("\n").forEach(function (line) {
          const kind = line.startsWith("@@") ? "hunk" : line.startsWith("+") ? "add" : line.startsWith("-") ? "del" : "";
          diff.appendChild(node("span", "line " + kind, line));
        });
        box.appendChild(diff);
      }
      target.appendChild(box);
    });
  }

  // --- The framed app ---------------------------------------------------------------------------
  function renderApp(state) {
    appOrigin = new URL(state.config.appUrl).origin;
    const up = state.sources.app.ok;
    appDown.hidden = up;
    appDown.textContent = state.sources.app.message;
    if (up && !frame.getAttribute("src") && !/[?&]app=off\b/.test(location.search)) {
      frame.src = state.config.appUrl;
      frame.hidden = false;
    }
    if (!up) frame.hidden = true;
    else if (frame.getAttribute("src")) frame.hidden = false;
  }

  function render(state) {
    if (state.error) {
      document.getElementById("next").textContent = state.error;
      return;
    }
    pollMs = state.config.pollSeconds * 1000;
    renderApp(state);
    renderTimeline(state);
    renderChanges(state.changes);
  }

  function poll() {
    fetch("/api/state")
      .then(function (response) { return response.json(); })
      .then(render)
      .catch(function () {
        const next = document.getElementById("next");
        if (next) next.textContent = "The monitor server is not answering. Is it still running?";
      })
      .then(function () { setTimeout(poll, pollMs); });
  }

  // --- Tabs ------------------------------------------------------------------------------------
  function show(name) {
    drawer.querySelectorAll("[data-tab]").forEach(function (tab) {
      tab.setAttribute("aria-selected", String(tab.dataset.tab === name));
    });
    drawer.querySelectorAll("[data-panel]").forEach(function (panel) {
      panel.hidden = panel.dataset.panel !== name;
    });
  }

  fetch("/static/drawer.html")
    .then(function (response) { return response.text(); })
    .then(function (html) {
      drawer.innerHTML = html;
      drawer.querySelectorAll("[data-tab]").forEach(function (tab) {
        tab.addEventListener("click", function () { show(tab.dataset.tab); });
      });
      if (window.labCue) window.labCue.bind(drawer); // the Volume and Mute controls on About
      show("timeline");
      poll();
    });
})();
