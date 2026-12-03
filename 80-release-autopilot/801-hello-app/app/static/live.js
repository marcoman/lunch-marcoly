// Live header links: the page notices when a flag changes what the header offers.
//
// The Settings link is gated by a LaunchDarkly flag on the server. The server decides when it
// draws a page, so without this file you would reload to see a change. This file asks the
// server for the same page every few seconds and compares the header links. It does not know
// which flag, or how the gate is written: it only reads what the server sends. That keeps it
// working with whatever gate Release Autopilot adds.
//
// When a link appears, it pulses green, and a rising pair plays. When one disappears, a red
// ghost of it pulses and a falling pair plays. The page body is never replaced, so a form you
// are filling in stays as it is. If the page you are on is no longer available (the flag went
// off, or the app restarted and forgot your login), the server redirects, and this reloads.
//
// The sound plays only when this app is on its own. Inside the monitor, the monitor plays it.
//
// LaunchDarkly: nothing here talks to LaunchDarkly. The SDK streams the flag change to the
// server in the background. Docs: https://launchdarkly.com/docs/sdk/features/flag-changes
(function () {
  const POLL_MS = 3000;
  const PULSE_MS = 2500;

  // Pure, so it can be tested without a browser: which links are new, which are gone.
  // A link is a { href, text } pair.
  function diffLinks(before, after) {
    const had = new Set(before.map(function (link) { return link.href; }));
    const has = new Set(after.map(function (link) { return link.href; }));
    return {
      added: after.filter(function (link) { return !had.has(link.href); }),
      removed: before.filter(function (link) { return !has.has(link.href); }),
    };
  }

  if (typeof document === "undefined") {
    module.exports = { diffLinks: diffLinks };
    return;
  }

  const nav = document.querySelector("header.top nav");
  if (!nav) return; // logged out: there is nothing to keep fresh
  const framed = window.parent !== window;

  function linksIn(root) {
    return Array.from(root.querySelectorAll("a")).map(function (anchor) {
      return { href: anchor.getAttribute("href"), text: anchor.textContent };
    });
  }

  function pulse(element, kind) {
    element.classList.add(kind);
    setTimeout(function () { element.classList.remove(kind); }, PULSE_MS);
  }

  function apply(html) {
    const fresh = new DOMParser().parseFromString(html, "text/html").querySelector("header.top nav");
    if (!fresh) return;
    const change = diffLinks(linksIn(nav), linksIn(fresh));
    if (change.added.length === 0 && change.removed.length === 0) return;

    nav.replaceChildren.apply(nav, Array.from(fresh.childNodes).map(function (child) {
      return document.importNode(child, true);
    }));
    const added = new Set(change.added.map(function (link) { return link.href; }));
    nav.querySelectorAll("a").forEach(function (anchor) {
      if (added.has(anchor.getAttribute("href"))) pulse(anchor, "pulse-up");
    });
    change.removed.forEach(function (link) {
      const ghost = document.createElement("a");
      ghost.textContent = link.text;
      ghost.className = "ghost";
      ghost.setAttribute("aria-hidden", "true");
      nav.appendChild(ghost);
      pulse(ghost, "pulse-down");
      setTimeout(function () { ghost.remove(); }, PULSE_MS);
    });
    if (!framed && window.labCue) window.labCue.play(change.added.length > 0 ? "up" : "down");
  }

  function poll() {
    if (document.hidden) return;
    // X-Lab-Poll tells the server not to print an access-log line for this request.
    fetch(location.pathname, { credentials: "same-origin", cache: "no-store", headers: { "X-Lab-Poll": "1" } })
      .then(function (response) {
        if (response.redirected && new URL(response.url).pathname !== location.pathname) {
          location.reload();
          return null;
        }
        return response.text();
      })
      .then(function (html) { if (html) apply(html); })
      .catch(function () { /* the app is stopped or restarting: try again next time */ });
  }

  setInterval(poll, POLL_MS);
})();
