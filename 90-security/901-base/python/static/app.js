(() => {
  "use strict";

  const state = {
    serviceFilter: "ALL",
    elevatedOnly: false,
    paused: false,
    ratePerMin: 60,
    svcView: "both",
    feedSize: "short",
    topoScale: "m",
    reaction: { active: false, step: 0, total: 3 },
    ramp: { active: false, status: "idle", percent: 0, services: [], steps: [] },
    emergencyStop: false,
    modes: {},
    rollouts: {},
    accountCount: 0,
    prevStatus: {},
    flashTicks: {},
    served: {},
    pulseUntil: {},
    flowStep: "",
  };

  // Diagram heights in CSS pixels. M is 1.5x S.
  const TOPO_HEIGHTS = { s: 230, m: 345, l: 460 };

  async function api(path, method = "GET", body = null) {
    const opts = { method, headers: {} };
    if (body !== null) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(path, opts);
    return res.json();
  }

  function formatTime(ts) {
    const d = new Date(ts * 1000);
    return d.toLocaleTimeString([], { hour12: false });
  }

  const VARIATIONS = ["normal", "degraded", "emergency"];
  const MODE_RANK = { normal: 0, degraded: 1, emergency: 2 };

  // Name, icon, and account count come from 90-security/bank.json.
  function renderBrand(data) {
    state.accountCount = data.accountCount;
    const accounts = Number(data.accountCount).toLocaleString();
    document.title = `${data.bankName} — ${data.pageNote}`;
    document.getElementById("app-name").textContent = data.app;
    document.getElementById("flag-source").textContent = data.flagSource;
    document.getElementById("brand-name").textContent = data.bankName;
    document.getElementById("intro-bank").textContent = data.bankName;
    document.getElementById("brand-accounts").textContent = `${accounts} accounts`;
    document.getElementById("feed-sample").textContent =
      `Sampled: ${data.sampleSize} of ${accounts} accounts`;
    const icon = document.getElementById("brand-icon");
    icon.classList.toggle("hidden", !data.hasIcon);
    if (data.hasIcon && !icon.getAttribute("src")) icon.src = "/brand/icon";
  }

  // Flag rows are built once and then updated. Rebuilding them on every poll
  // would swallow a click that lands between mouse-down and mouse-up.
  function buildFlagRows(flags) {
    const box = document.getElementById("flag-rows");
    flags.forEach((flag) => {
      const row = document.createElement("div");
      row.className = "flag-row";
      row.dataset.service = flag.service;

      const head = document.createElement("div");
      head.className = "flag-head";
      const pill = document.createElement("span");
      pill.className = `svc-pill svc-${flag.service}`;
      pill.textContent = flag.service;
      const key = document.createElement("code");
      key.textContent = flag.key;
      const note = document.createElement("span");
      note.className = "flag-note muted";
      head.append(pill, key, note);

      const group = document.createElement("div");
      group.className = "seg-group";
      group.setAttribute("role", "group");
      group.setAttribute("aria-label", flag.key);
      VARIATIONS.forEach((variation) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `flag-btn flag-${variation}`;
        btn.dataset.variation = variation;
        btn.textContent = variation;
        btn.addEventListener("click", async () => {
          await api("/api/flags", "POST", { service: flag.service, variation });
          refresh();
        });
        group.appendChild(btn);
      });
      row.append(head, group);
      box.appendChild(row);
    });

    const audit = document.createElement("div");
    audit.className = "flag-row flag-row-audit";
    const pill = document.createElement("span");
    pill.className = "svc-pill svc-AUDIT";
    pill.textContent = "AUDIT";
    const text = document.createElement("span");
    text.className = "muted";
    text.textContent = "No flag, on purpose. The audit trail cannot be turned off.";
    audit.append(pill, text);
    box.appendChild(audit);
  }

  function renderFlags(flags, emergencyStop) {
    if (!document.querySelector(".flag-row")) buildFlagRows(flags);
    flags.forEach((flag) => {
      const row = document.querySelector(`.flag-row[data-service="${flag.service}"]`);
      row.querySelectorAll(".flag-btn").forEach((btn) => {
        const active = btn.dataset.variation === flag.value;
        btn.classList.toggle("active", active);
        btn.setAttribute("aria-pressed", String(active));
      });
      let note = "";
      if (flag.serving !== flag.value) note = `serving ${flag.serving}`;
      else if (flag.rolloutPercent !== null) note = `normal for ${flag.rolloutPercent}%`;
      row.querySelector(".flag-note").textContent = note;

      // Pulse the row when its value, or what it actually serves, changes.
      const signature = `${flag.value}/${flag.serving}`;
      if (row.dataset.signature && row.dataset.signature !== signature) {
        row.classList.remove("is-pulsing");
        void row.offsetWidth; // Restart the animation if it is still running.
        row.classList.add("is-pulsing");
      }
      row.dataset.signature = signature;
    });
    document.getElementById("estop-row").classList.toggle("is-engaged", emergencyStop);
    const btn = document.getElementById("btn-estop");
    btn.textContent = emergencyStop ? "Release" : "Engage";
    btn.setAttribute("aria-pressed", String(emergencyStop));
  }

  // 902 only: say what is wrong with the LaunchDarkly connection, if anything.
  function renderConnection(connection) {
    const box = document.getElementById("ld-connection");
    if (!box || !connection) return;
    const notes = [];
    if (connection.stream === "NO_SDK_KEY") notes.push("LD_SDK_KEY is not set, so every service uses its fallback, degraded.");
    else if (!connection.ready) notes.push("Not connected yet, so every service uses its fallback, degraded.");
    else if (connection.stream !== "VALID") notes.push("Connection lost. The last flag values stay in force.");
    if (!connection.canWrite) notes.push("These buttons need LD_API_ACCESS_TOKEN, LD_PROJECT_KEY, and LD_ENVIRONMENT_KEY.");
    if (connection.missingFlags.length) notes.push(`Run rest/create-all.sh. Missing: ${connection.missingFlags.join(", ")}.`);
    if (connection.heldLocally.length) notes.push(`Held by the local safety floor: ${connection.heldLocally.join(", ")}.`);
    if (connection.lastProblem) notes.push(connection.lastProblem);
    box.classList.toggle("hidden", !notes.length);
    box.textContent = notes.join(" ");
  }

  function renderRamp(ramp) {
    const chips = document.getElementById("ramp-chips");
    if (chips.dataset.steps !== ramp.steps.join()) {
      chips.dataset.steps = ramp.steps.join();
      chips.innerHTML = "";
      ramp.steps.forEach((pct) => {
        const chip = document.createElement("span");
        chip.className = "ramp-chip";
        chip.dataset.percent = pct;
        chip.textContent = `${pct}%`;
        chips.appendChild(chip);
      });
    }
    chips.querySelectorAll(".ramp-chip").forEach((chip) => {
      const pct = Number(chip.dataset.percent);
      chip.classList.toggle("is-done", pct <= ramp.percent);
      chip.classList.toggle("is-current", ramp.active && pct === ramp.percent);
    });
    const names = ramp.services.join(", ");
    const check = ramp.guardrail;
    const checkText = check.ready
      ? `error check passing (${check.errorRate}% of ${check.transfers} transfers)`
      : `collecting data (${check.transfers} of ${check.needed} transfers)`;
    const notes = {
      idle: "idle",
      running: `${names} · normal for ${ramp.percent}% · ${checkText}`,
      complete: names ? `${names} · restored for everyone` : "nothing left to restore",
      rolled_back: `${names} · rolled back: ${ramp.note}`,
    };
    document.getElementById("ramp-note").textContent = notes[ramp.status];
    document.getElementById("ramp-box").className = `ramp-box ramp-${ramp.status}`;
  }

  function renderState(data) {
    const pol = data.policy;
    const inc = data.incident;
    state.reaction = data.reaction;
    state.ramp = data.ramp;
    state.emergencyStop = pol.emergencyStop;
    state.modes = pol.serviceModes;
    state.rollouts = Object.fromEntries(data.flags.map((flag) => [flag.service, flag.rolloutPercent]));
    renderBrand(data);
    renderFlags(data.flags, pol.emergencyStop);
    renderConnection(data.launchDarkly);
    renderRamp(data.ramp);
    // Point the room at SEC while the automated reaction plays out.
    document
      .querySelector('.filter-pill[data-service="SEC"]')
      .classList.toggle("pulse-attn", state.reaction.active);

    // Panel 1: Hero Operating Status
    const hero = document.getElementById("status-hero");
    hero.className = `panel hero mode-${pol.effectiveMode}`;
    document.getElementById("hero-mode").textContent = pol.effectiveMode.toUpperCase();
    document.getElementById("hero-reason").textContent = pol.reason;
    document.getElementById("estop-val").textContent = pol.emergencyStop ? "ENGAGED" : "released";
    const limit = `$${Number(pol.transferLimit).toLocaleString()}`;
    const largeLimit = data.transferLimitLarge;
    document.getElementById("limit-val").textContent =
      largeLimit != null && largeLimit !== pol.transferLimit
        ? `${limit} · large $${Number(largeLimit).toLocaleString()}`
        : limit;
    document.getElementById("timeout-val").textContent = `${pol.sessionTimeoutMin}m`;

    const threat = document.getElementById("threat-badge");
    threat.textContent = inc.threatLevel;
    const threatClass = {
      SCAN: "pill-green",
      VULNERABILITY: "pill-red",
      TRIAGE: "pill-amber",
      MITIGATING: "pill-amber",
      RECOVERING: "pill-amber",
    };
    threat.className = "pill " + (threatClass[inc.threatLevel] || "pill-green");
    renderPipeline(inc);
    renderNarration(inc, pol, state.reaction, data.launchDarklyWired);

    // Fixed-height Security Posture card (replaces popping banners; zero layout jump)
    renderPosture(inc, pol, data.lastScanNotice, data.scanner);
    renderFlagTree(data.flagTree);
    renderProof(data.changes);
    renderFlow(inc, pol, data.launchDarklyWired);

    // Sync traffic buttons
    state.paused = Boolean(data.traffic.paused);
    state.ratePerMin = Number(data.traffic.ratePerMin);
    document.querySelectorAll(".rate-btn").forEach((btn) => {
      btn.classList.toggle("active", !state.paused && Number(btn.dataset.rate) === state.ratePerMin);
    });
    const pauseBtn = document.getElementById("btn-pause");
    pauseBtn.textContent = state.paused ? "Resume" : "Pause";
    pauseBtn.classList.toggle("active", state.paused);

    detectCues(inc, pol, state.ramp);

    renderServicesSummary(data.services);

    // Panel 4: Service Architecture SVG + Status Strip
    renderTopology(data.services, pol.effectiveMode, data.launchDarklyWired, inc.loggerPatched);
    const strip = document.getElementById("service-strip");
    strip.innerHTML = "";
    data.services.forEach((svc) => {
      const card = document.createElement("div");
      card.className =
        "svc-card" +
        (state.serviceFilter === svc.service ? " selected" : "") +
        (svc.recoveryFocus ? " recovery-focus" : "");
      card.addEventListener("click", () => {
        setServiceFilter(state.serviceFilter === svc.service ? "ALL" : svc.service);
      });

      const top = document.createElement("div");
      top.className = "svc-card-top";
      const badge = document.createElement("span");
      badge.className = `svc-pill svc-${svc.service}`;
      badge.textContent = svc.service;
      const cnt = document.createElement("span");
      cnt.className = "svc-count";
      cnt.textContent = `${svc.windowCount}/m`;
      top.append(badge, cnt);

      const st = document.createElement("div");
      st.className = "svc-state";
      st.textContent = svc.state;

      const note = document.createElement("div");
      note.className = "svc-note";
      note.textContent = svc.lastNote;

      card.append(top, st, note);
      strip.appendChild(card);
    });

    // Drawer: Policy & Context
    document.getElementById("seam-flags").textContent = data.flags
      .map((flag) => `${flag.key.padEnd(18)} ${flag.serving.padEnd(10)} ${flag.reason}`)
      .join("\n");
    document.getElementById("seam-limit").textContent = `$${Number(pol.transferLimit).toLocaleString()}`;
    document.getElementById("ai-config-box").textContent = JSON.stringify(data.aiConfig, null, 2);
    document.getElementById("context-box").textContent = JSON.stringify(data.sampleCustomerContext, null, 2);

    const capBox = document.getElementById("cap-matrix");
    capBox.innerHTML = "";
    Object.entries(pol.capabilities).forEach(([svc, desc]) => {
      const row = document.createElement("div");
      row.className = "cap-row";
      const left = document.createElement("span");
      left.className = `svc-pill svc-${svc}`;
      left.textContent = svc;
      const right = document.createElement("span");
      right.textContent = desc;
      row.append(left, right);
      capBox.appendChild(row);
    });
  }

  // Mark the events a flag has restricted. AUDIT has no flag, and SEC and LD rows
  // describe the incident, so none of those get a mark.
  function modeTag(ev) {
    const flagged = ["AUTH", "XFER", "ACCT", "RPT", "AI", "LOG"].includes(ev.service);
    return flagged && ["degraded", "emergency"].includes(ev.mode) ? ev.mode.toUpperCase() : "";
  }

  // One line for the minimized panel: which services are not normal.
  function renderServicesSummary(services) {
    const flagged = services.filter((svc) => svc.service !== "AUDIT");
    const parts = ["emergency", "degraded"].map((mode) => {
      const names = flagged
        .filter((svc) => svc.mode === mode)
        .map((svc) => (svc.rolloutPercent == null ? svc.service : `${svc.service} (${svc.rolloutPercent}% restored)`));
      return names.length ? `${mode[0].toUpperCase()}${mode.slice(1)}: ${names.join(", ")}` : "";
    });
    if (flagged.some((svc) => svc.status === "vuln")) parts.unshift("LOG is vulnerable");
    document.getElementById("sum-services").textContent =
      parts.filter(Boolean).join(" · ") || `All ${flagged.length} services normal`;
  }

  function renderMetrics(data) {
    const m = data.metrics;
    const setMetric = (id, text, cls) => {
      const el = document.getElementById(id);
      el.textContent = text;
      el.className = "metric-v" + (cls ? ` ${cls}` : "");
    };

    setMetric("m-success", `${m.txSuccessRate.toFixed(1)}%`, m.txSuccessRate < 90 ? "bad" : "good");
    setMetric("m-p95", `${m.p95LatencyMs} ms`, m.p95LatencyMs > 250 ? "bad" : (m.p95LatencyMs > 150 ? "warn" : "good"));
    setMetric("m-error", `${m.errorRate.toFixed(1)}%`, m.errorRate >= 10 ? "bad" : (m.errorRate > 2 ? "warn" : "good"));
    setMetric("m-ai", `${m.aiSuccessRate.toFixed(1)}%`, m.aiSuccessRate < 90 ? "bad" : "good");
    setMetric("m-restricted", `${m.restrictedPct.toFixed(1)}%`, m.restrictedPct > 0 ? "warn" : "");
    setMetric("m-mfa", `${m.mfaChallengePct.toFixed(1)}%`, m.mfaChallengePct > 0 ? "warn" : "");

    // Name the cause, only on metrics that really respond to that service's mode.
    const setCause = (id, service, modes) => {
      const mode = state.modes[service];
      const el = document.getElementById(id);
      const pct = state.rollouts[service];
      const applies = modes.includes(mode);
      const status = pct == null ? mode.toUpperCase() : `${pct}% RESTORED`;
      el.textContent = applies ? `${service} ${status}` : "";
      el.className = "metric-tag" + (applies ? ` tag-${mode}` : "");
    };
    setCause("t-success", "XFER", ["emergency"]);
    setCause("t-restricted", "XFER", ["degraded"]);
    setCause("t-mfa", "AUTH", ["degraded", "emergency"]);
    setMetric("m-audit", String(m.auditTotal), "");

    document.getElementById("sum-health").textContent =
      `Success ${m.txSuccessRate.toFixed(0)}% · Errors ${m.errorRate.toFixed(1)}% · Restricted ${m.restrictedPct.toFixed(0)}%`;
    const latest = data.events[0];
    document.getElementById("sum-feed").textContent = latest
      ? [formatTime(latest.ts), latest.service, modeTag(latest) && `[${modeTag(latest)}]`, ["SEC", "LD"].includes(latest.service) && latest.detail.bold, latest.summary]
        .filter(Boolean).join(" ")
      : "No activity yet";

    // Live feed with color, bold trigger values, and italic policy reasons
    const feed = document.getElementById("event-feed");
    feed.innerHTML = "";
    data.events.forEach((ev) => {
      const row = document.createElement("div");
      row.className = `ev-row sev-${ev.severity}`;

      const ts = document.createElement("span");
      ts.className = "ev-ts";
      ts.textContent = formatTime(ev.ts);

      const svc = document.createElement("span");
      svc.className = `svc-pill svc-${ev.service}`;
      svc.textContent = ev.service;

      const body = document.createElement("div");
      body.className = "ev-body";

      const tag = modeTag(ev);
      if (tag) {
        const mark = document.createElement("span");
        mark.className = `ev-mode mode-${ev.mode}`;
        mark.textContent = `[${tag}]`;
        body.appendChild(mark);
      }

      if (ev.tier === "vip" || ev.tier === "large") {
        const tierBadge = document.createElement("span");
        tierBadge.className = `tier-badge tier-${ev.tier}`;
        tierBadge.textContent = ev.tier;
        body.appendChild(tierBadge);
      }

      if (ev.detail && ev.detail.bold) {
        const b = document.createElement("span");
        b.className = "ev-bold";
        b.textContent = ev.detail.bold;
        body.appendChild(b);
      }

      const mainText = document.createElement("span");
      mainText.textContent = `${ev.summary} (${ev.customer_key})`;
      body.appendChild(mainText);

      if (ev.detail && ev.detail.italic) {
        const it = document.createElement("span");
        it.className = "ev-reason";
        it.textContent = `— ${ev.detail.italic}`;
        body.appendChild(it);
      }

      row.append(ts, svc, body);
      feed.appendChild(row);
    });

    // Recent transactions mini-list in Context tab
    const txBox = document.getElementById("tx-mini");
    txBox.innerHTML = "";
    data.transactions.slice(0, 10).forEach((tx) => {
      const row = document.createElement("div");
      row.className = "tx-mini-row";
      const left = document.createElement("span");
      left.textContent = `${tx.customer_key} [${tx.tier}] $${Number(tx.amount).toLocaleString()}`;
      const right = document.createElement("span");
      right.className = "muted";
      right.textContent = `${tx.outcome} · ${tx.duration_ms}ms`;
      row.append(left, right);
      txBox.appendChild(row);
    });
  }

  // One word for the software's exposure, shown as large as the operating mode.
  // PROTECTED requires LOG to be contained. Degrading other services is not enough.
  function postureStatus(inc, pol) {
    if (inc.loggerVulnActive) {
      const contained = pol.loggingImplementation !== "existing";
      const stage = inc.pipeline.current;
      if (!contained) return ["mitigating", "recovering"].includes(stage) ? "EXPOSED" : "CRITICAL";
      return stage === "recovering" ? "RECOVERING" : "PROTECTED";
    }
    return inc.pipeline.current === "recovering" ? "PATCHED" : "CLEAR";
  }

  const POSTURE_STYLE = {
    CLEAR: ["posture-ok", "pill-green"],
    CRITICAL: ["posture-vuln", "pill-red"],
    EXPOSED: ["posture-vuln", "pill-red"],
    PROTECTED: ["posture-mitigating", "pill-amber"],
    RECOVERING: ["posture-recovering", "pill-amber"],
    PATCHED: ["posture-ok", "pill-green"],
  };

  function renderPosture(inc, pol, scanNotice, scanner) {
    document.getElementById("posture-tool").textContent =
      `${scanner.name} (fictional) · ${scanner.methods.join(" · ")}`;
    const pill = document.getElementById("posture-pill");
    const title = document.getElementById("posture-title");
    const detail = document.getElementById("posture-detail");
    const sub = document.getElementById("posture-sub");
    const status = postureStatus(inc, pol);
    const [cardClass, pillClass] = POSTURE_STYLE[status];
    document.getElementById("posture-card").className = `panel posture ${cardClass}`;
    document.getElementById("posture-status").textContent = status;
    pill.className = `pill ${pillClass}`;

    if (inc.pipeline.current === "recovering") {
      pill.textContent = `STAGE ${inc.recoveryStageIndex + 1}/${inc.recoveryStageTotal}`;
      title.textContent = inc.recoveryCurrentStage;
      detail.textContent = inc.advisory
        ? `${inc.advisory.cve} (${inc.advisory.package}) · logging=${pol.loggingImplementation}`
        : `${inc.patchedPackage} in ${inc.patchedImage} · finding closed`;
      if (!sub.dataset.hasSummary) {
        sub.textContent = "Rolling services back to normal one stage at a time.";
      }
      return;
    }
    delete sub.dataset.hasSummary;

    if (inc.advisory) {
      pill.textContent = `CVSS ${inc.advisory.cvss} ${inc.advisory.severity}`;
      title.textContent = `${inc.advisory.cve} — ${inc.advisory.package}`;
      detail.textContent = `SCA match in ${inc.advisory.image} · ${inc.advisory.region} · ${inc.advisory.cluster}`;
      sub.textContent = {
        CRITICAL: "Detected in our software. Not under active exploitation.",
        EXPOSED: "Other services are degraded, but LOG still runs the vulnerable version.",
        PROTECTED: "LOG no longer uses the vulnerable version. Not under active exploitation.",
      }[status];
      return;
    }

    // Healthy SCAN: show simulated external findings that do not apply to us.
    pill.textContent = "SCANNING";
    title.textContent = "No applicable vulnerabilities in our SBOM";
    detail.textContent = scanNotice
      ? `Notice: ${scanNotice.cve} (${scanNotice.package}) — ${scanNotice.reason}`
      : "Monitoring external advisories";
    sub.textContent = "External threats scanned continuously; none match this software.";
  }

  // The longer explanation of each step, opened with the "i" button.
  const STEP_NOTES = {
    scan:
      "Every service flag serves normal. The scanner keeps finding vulnerabilities elsewhere, and none of them are in our software. AUDIT has no flag, so nothing here can turn it off.",
    detected:
      "The scanner matched demo_logger in our own SBOM. No flag has changed: finding a vulnerability is not the same as being attacked. Next, someone decides how to respond.",
    triage:
      "Two ways to respond. Authorize degraded mode is a person's decision. It changes five services at once and leaves LOG alone. Automated reaction changes all six in three steps, and starts by cutting off the vulnerable logger.",
    mitigating:
      "The bank stays open. AUTH asks for step-up MFA, XFER sends large transfers for approval, ACCT and AI are read-only, and RPT serves summaries. No pod restarted, because these are flag changes and not a deployment.",
    recovering0:
      "Nothing changes in this step. It confirms that balances and the audit trail stayed available. Traffic speeds up from here, so the error check has enough transfers to judge.",
    recovering1:
      "AUTH returns to 5, 10, 20, 50, then 100% of customers in about 20 seconds. A restored customer stays restored. If more than 10% of transfers fail, everyone goes back to degraded.",
    recovering2:
      "XFER moves the money, so watch Restricted Tx fall as customers return to normal. If more than 10% of transfers fail, everyone goes back to degraded.",
    xferNative:
      "XFER moves the money, so LaunchDarkly runs this one as a progressive rollout: 25, 50, then 100%, about a minute each. LaunchDarkly keeps the schedule. This app watches failed transfers and rolls back above 10%.",
    recovering3:
      "LOG returns only after the patched image is deployed. That is the one step that restarts pods. ACCT, RPT, and AI return with it, and then scanning resumes.",
    stop:
      "One flag, bank-operations-enabled, is off. It is the prerequisite of every service flag, so each one serves emergency while its own setting stays the same. Release it, and each service returns to that setting.",
  };

  function renderNarration(inc, pol, reaction, wired) {
    const box = document.getElementById("narration-box");
    const text = document.getElementById("narration-text");
    if (!box || !text) return;

    const pipe = inc.pipeline || { current: "scan", decision: null };
    const stage = pipe.current;
    const ramp = state.ramp;
    let tone = "tone-ok";
    let msg =
      "All systems are normal. External threats are scanned continuously, but none apply to our software.";

    if (pol.emergencyStop) {
      tone = "tone-vuln";
      msg =
        "Emergency stop is engaged. Every service flag serves emergency. Transfers and reports are off, balances stay readable, and AUDIT keeps recording.";
    } else if (stage === "detected") {
      tone = "tone-vuln";
      msg =
        "We found a CVE (DEMO-CVE-2026-0042) in our own software. Operations are still normal — detection is not active exploitation.";
    } else if (stage === "triage") {
      tone = "tone-warn";
      msg =
        "Triage: an operations manager can authorize degraded mode, or an automated reaction can contain it.";
    } else if (stage === "mitigating") {
      tone = "tone-warn";
      if (reaction && reaction.active) {
        const stepMsgs = {
          1: "Automated reaction (1/3): LOG cut to safe-fallback to contain the CVE. AUTH is next, in about 5 seconds.",
          2: "Automated reaction (2/3): AUTH tightened to step-up MFA and a 5m timeout. XFER, ACCT, RPT, and AI are next.",
                  };
        msg = stepMsgs[reaction.step] || stepMsgs[1];
      } else if (pipe.decision === "automated") {
        msg =
          "Automated containment complete. LOG is cut to safe-fallback, degraded mode is active, and AUDIT is shielded.";
      } else {
        msg =
          "Degraded mode is on (human authorization). Essential services hold while transfers gate and AUDIT stays shielded.";
      }
    } else if (stage === "recovering") {
      tone = "tone-recover";
      const names = ramp.services.join(", ");
      const nextUp = ["AUTH", "XFER", "ACCT, RPT, AI, and LOG"][inc.recoveryStageIndex];
      const part = `Recovery, step ${inc.recoveryStageIndex + 1} of ${inc.recoveryStageTotal}`;
      if (ramp.status === "running") {
        const patched = inc.loggerPatched ? `The logger is patched (${inc.patchedPackage}). ` : "";
        msg = `${part}: ${patched}${names} back to normal for ${ramp.percent}% of customers. ${ramp.native ? "LaunchDarkly runs this rollout, one minute per stage." : "Failed transfers are checked before each increase."}`;
      } else if (ramp.status === "rolled_back") {
        tone = "tone-vuln";
        msg = `${part}: ${names} rolled back for every customer (${ramp.note}). Retry when it is safe.`;
      } else if (inc.recoveryStageIndex === 0) {
        msg = `${part}: Balances and audit logging stayed available throughout the incident. Click Advance recovery to start restoring ${nextUp}.`;
      } else {
        msg = `${part}: ${names || "This stage"} is back to normal for everyone. Click Advance recovery to restore ${nextUp}.`;
      }
    } else if (pol.effectiveMode !== "normal") {
      tone = pol.effectiveMode === "emergency" ? "tone-vuln" : "tone-warn";
      msg = `One-off flag change: ${pol.reason}. No incident is open. AUDIT stays independent.`;
    }

    box.className = `narration-box ${tone}`;
    text.textContent = msg;

    const step = pol.emergencyStop ? "stop" : currentStep(inc);
    document.getElementById("narration-more").textContent = stepNote(step, wired);
  }

  function currentStep(inc) {
    const stage = inc.pipeline.current;
    return stage === "recovering" ? `recovering${inc.recoveryStageIndex}` : stage;
  }

  function stepNote(step, wired) {
    return step === "recovering2" && wired ? STEP_NOTES.xferNative : STEP_NOTES[step];
  }

  // The proof strip: what a flag just changed, and that nothing was redeployed.
  function renderProof(changes) {
    const last = changes.last;
    document.getElementById("proof-last").textContent = last
      ? `${last.text} · ${last.source} · ${formatTime(last.ts)}`
      : "none yet";
    const scope = changes.duringIncident ? " this incident" : "";
    document.getElementById("proof-flags").textContent = `${changes.flagChanges}${scope}`;
    const redeploys = document.getElementById("proof-redeploys");
    redeploys.textContent = changes.redeploys ? `${changes.redeploys} · LOG patch (simulated)` : "0";
    redeploys.classList.toggle("is-redeployed", changes.redeploys > 0);
    document.getElementById("proof-since").textContent = formatTime(changes.startedAt);
  }

  // The Flow tab. Each step names the flags it moves. "path" marks the two ways
  // out of triage, and "sub" marks the four parts of recovery.
  const FLOW = [
    { id: "scan", label: "Scan", moves: "No flags change" },
    { id: "detected", label: "Vulnerability detected", moves: "No flags change" },
    { id: "triage", label: "Triage", moves: "No flags change. Choose one:" },
    { path: "human", label: "Authorize degraded", moves: "5 flags → degraded. LOG is unchanged." },
    { path: "automated", label: "Automated reaction", moves: "6 flags → degraded, in 3 steps. LOG is first." },
    { id: "mitigating", label: "Mitigating", moves: "The bank stays open on fewer features" },
    { id: "recovering0", sub: true, label: "Recover 1 · Confirm essentials", moves: "No flags change" },
    { id: "recovering1", sub: true, label: "Recover 2 · AUTH", moves: "1 flag → normal, from 5% to 100% of customers" },
    { id: "recovering2", sub: true, label: "Recover 3 · XFER", moves: "1 flag → normal, from 5% to 100% of customers" },
    { id: "recovering3", sub: true, label: "Recover 4 · Patch LOG, restore the rest", moves: "1 redeploy (simulated), then 4 flags → normal" },
  ];

  function renderFlow(inc, pol, wired) {
    const list = document.getElementById("flow");
    const current = currentStep(inc);
    const at = FLOW.findIndex((step) => step.id === current);
    const { decision, stepTimes } = inc.pipeline;
    const el = (tag, cls, text) => {
      const node = document.createElement(tag);
      node.className = cls;
      if (text !== undefined) node.textContent = text;
      return node;
    };
    document.getElementById("flow-stop").classList.toggle("hidden", !pol.emergencyStop);

    list.replaceChildren();
    let fork = null;
    FLOW.forEach((step, i) => {
      const isPath = Boolean(step.path);
      let status = i < at ? "done" : i === at ? "current" : "upcoming";
      if (isPath) status = !decision ? "upcoming" : decision === step.path ? "done" : "skipped";
      const item = el(isPath ? "div" : "li", `flow-step is-${status}${step.sub ? " is-sub" : ""}`);
      if (status === "current") item.setAttribute("aria-current", "step");

      const head = el("div", "flow-head");
      let when = "";
      if (status === "current" && state.ramp.active) when = `${state.ramp.percent}%`;
      else if (status === "current" && state.reaction.active) when = `${state.reaction.step} of ${state.reaction.total}`;
      else if (!isPath && status !== "upcoming" && stepTimes[step.id]) when = formatTime(stepTimes[step.id]);
      head.append(el("strong", "", `${status === "done" ? "✓ " : ""}${step.label}`), el("span", "flow-when", when));
      const moves = step.id === "recovering2" && wired
        ? "1 flag → normal, from 25% to 100%. LaunchDarkly runs the schedule."
        : step.moves;
      item.append(head, el("div", "flow-moves", moves));
      if (status === "current") item.append(el("p", "flow-note", stepNote(step.id, wired)));

      if (!isPath) {
        list.append(item);
        return;
      }
      if (!fork) {
        fork = el("li", "flow-fork");
        list.append(fork);
      }
      fork.append(item);
    });

    // Follow the incident down the page, but only when the step changes.
    if (state.flowStep !== current) {
      state.flowStep = current;
      showCurrentFlowStep();
    }
  }

  function showCurrentFlowStep() {
    const item = document.querySelector("#flow .is-current");
    if (item) item.scrollIntoView({ block: "center" });
  }

  function renderPipeline(inc) {
    const pipe = inc.pipeline;
    if (!pipe) return;
    const list = document.getElementById("pipeline");
    list.innerHTML = "";
    pipe.stages.forEach((stage, idx) => {
      const item = document.createElement("li");
      item.className = `pipeline-step is-${stage.state} step-${stage.id}`;
      const dot = document.createElement("span");
      dot.className = "pipeline-dot";
      const label = document.createElement("span");
      label.textContent = stage.label;
      item.append(dot, label);
      list.appendChild(item);

      if (idx < pipe.stages.length - 1) {
        const arrow = document.createElement("li");
        arrow.className = "pipeline-arrow" + (stage.state === "done" ? " is-done" : "");
        arrow.setAttribute("aria-hidden", "true");
        arrow.textContent = "→";
        list.appendChild(arrow);
      }
    });

    renderNextStep(pipe.actions || {});
  }

  // One button walks the whole incident. Triage is the only step with a choice,
  // so a second button appears beside it there.
  const STEP_LOCK_MS = 800;
  let stepLockedUntil = 0;

  function nextSteps(actions) {
    const go = (label, path, tone) => ({ label, path, tone });
    const wait = (label) => ({ label, path: "", tone: "" });
    if (actions.detect) return [go("Simulate detection", "/api/pipeline/detect", "btn-warn")];
    if (actions.startTriage) return [go("Start triage", "/api/pipeline/triage", "btn-warn")];
    if (actions.authorize) {
      return [
        go("Authorize degraded mode", "/api/pipeline/authorize", "btn-warn"),
        go("Automated reaction", "/api/pipeline/automate", "btn-ok"),
      ];
    }
    if (state.reaction.active) return [wait(`Containing, step ${state.reaction.step} of ${state.reaction.total}`)];
    if (state.ramp.active) return [wait(`Rolling out ${state.ramp.percent}%`)];
    const label =
      state.ramp.status === "rolled_back" ? "Retry rollout" : actions.beginRecovery ? "Begin recovery" : "Advance recovery";
    return [go(label, "/api/pipeline/recover", "btn-ok")];
  }

  // A new step stays locked briefly, so a double-click cannot run two of them.
  function lockSteps() {
    stepLockedUntil = Date.now() + STEP_LOCK_MS;
    document.querySelectorAll(".btn-next").forEach((btn) => { btn.disabled = true; });
    setTimeout(unlockSteps, STEP_LOCK_MS + 20);
  }

  function unlockSteps() {
    const locked = Date.now() < stepLockedUntil;
    document.querySelectorAll(".btn-next").forEach((btn) => { btn.disabled = locked || !btn.dataset.path; });
  }

  function renderNextStep(actions) {
    const steps = nextSteps(actions);
    const buttons = document.querySelectorAll("[data-next]");
    if ((buttons[0].dataset.path || "") !== steps[0].path) lockSteps();
    buttons.forEach((btn) => {
      const step = steps[Number(btn.dataset.next)];
      btn.classList.toggle("hidden", !step);
      btn.dataset.path = step ? step.path : "";
      btn.textContent = step ? step.label : "";
      ["btn-warn", "btn-ok"].forEach((tone) => btn.classList.toggle(tone, Boolean(step) && step.tone === tone));
      if (btn.dataset.next === "0") btn.classList.toggle("is-wide", steps.length === 1);
    });
    document.getElementById("btn-clear").disabled = !actions.clear;
    unlockSteps();
  }

  // 902 only: each flag's own setting beside what it really serves.
  function renderFlagTree(tree) {
    const box = document.getElementById("flag-tree");
    if (!box || !tree) return;
    const el = (tag, cls, text) => {
      const node = document.createElement(tag);
      node.className = cls;
      if (text !== undefined) node.textContent = text;
      return node;
    };
    const why = {
      PREREQUISITE_FAILED: "its prerequisite is off",
      LOCAL_SAFETY_FLOOR: "held by this app's safety floor",
      LOCAL_EMERGENCY_STOP: "stopped by this app",
      CLIENT_NOT_READY: "not connected, using the fallback",
      RULE_MATCH: "a targeting rule decides",
    };
    const root = el("div", `tree-root ${tree.on ? "is-on" : "is-off"}`);
    root.append(el("code", "", tree.key), el("strong", "", tree.on ? "ON" : "OFF"));
    const list = el("ul", "tree-list");
    tree.children.forEach((flag) => {
      const item = el("li", `tree-item serves-${flag.serving}`);
      const values = el("div", "tree-values");
      const setTo = el("span", "", "set to ");
      setTo.append(el("strong", "", flag.setTo || "unknown"));
      const serving = el("span", "", "serving ");
      const share = flag.percent == null ? flag.serving : `normal for ${flag.percent}%`;
      serving.append(el("strong", `tree-serving mode-${flag.serving}`, share));
      values.append(setTo, el("span", "muted", "→"), serving);
      item.append(el("code", "", flag.key), values);
      if (why[flag.reason]) item.append(el("div", "tree-why", why[flag.reason]));
      if (!flag.linked) item.append(el("div", "tree-why", `Not linked to ${tree.key}. Run rest/create-all.sh.`));
      list.append(item);
    });
    box.replaceChildren(root, list);
  }

  const SVG_NS = "http://www.w3.org/2000/svg";
  const STATUS_COLOR = {
    ok: "#43a047",
    independent: "#43a047",
    shield: "#43a047",
    warn: "#d9822b",
    diode: "#80deea",
    cut: "#ef9a9a",
    vuln: "#e53935",
  };
  const STATUS_BG = {
    ok: "#1d3024",
    warn: "#332619",
    diode: "#193038",
    cut: "#2d1f26",
    vuln: "#3e1b20",
  };

  function svgEl(tag, attrs = {}) {
    const el = document.createElementNS(SVG_NS, tag);
    Object.entries(attrs).forEach(([k, v]) => el.setAttribute(k, String(v)));
    return el;
  }

  // flow applies to services that both receive and send data:
  //   "out": a diode lets data leave the service (ACCT: balances can be read).
  //   "in":  a diode lets data enter it (AI: transactions in, no actions out).
  // Without a diode, both kinds get a two-way arrow.
  function drawEdge(svg, x1, y1, x2, y2, status, label, flow = "") {
    const color = STATUS_COLOR[status] || STATUS_COLOR.ok;
    const g = svgEl("g", { class: status === "vuln" ? "topo-edge-vuln" : "" });
    const lineAttrs = {
      x1,
      y1,
      x2,
      y2,
      stroke: color,
      "stroke-width": status === "cut" ? 2 : 2.5,
      "stroke-linecap": "round",
    };
    if (status === "cut") {
      lineAttrs["stroke-dasharray"] = "6 5";
    }
    g.appendChild(svgEl("line", lineAttrs));

    const mx = (x1 + x2) / 2;
    const my = (y1 + y2) / 2;
    const angle = (Math.atan2(y2 - y1, x2 - x1) * 180) / Math.PI;

    if (status === "independent" || status === "shield") {
      const ig = svgEl("g", { transform: `translate(${mx},${my})` });
      if (status === "shield") {
        // Shield with checkmark — shown when actively protecting software in degraded or emergency mode
        ig.appendChild(
          svgEl("path", {
            d: "M 0,-11 L 9,-7 L 9,1 C 9,6.5 4.5,10 0,12 C -4.5,10 -9,6.5 -9,1 L -9,-7 Z",
            fill: "#181825",
            stroke: color,
            "stroke-width": 1.8,
          })
        );
        ig.appendChild(
          svgEl("polyline", {
            points: "-4,0 -1,3 4.5,-3",
            fill: "none",
            stroke: color,
            "stroke-width": 2,
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
          })
        );
      } else {
        // Circle with checkmark — shown in normal operations
        ig.appendChild(svgEl("circle", { r: 9.5, fill: "#181825", stroke: color, "stroke-width": 1.8 }));
        ig.appendChild(
          svgEl("polyline", {
            points: "-4.2,0.2 -1.2,3.2 4.5,-3",
            fill: "none",
            stroke: color,
            "stroke-width": 2,
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
          })
        );
      }
      g.appendChild(ig);
    } else if (status === "diode") {
      // Classic one-way data diode symbol: triangle + barrier bar (▷|)
      const turn = flow === "out" ? 180 : 0;
      const dg = svgEl("g", { transform: `translate(${mx},${my}) rotate(${angle + turn})` });
      dg.appendChild(svgEl("rect", { x: -12, y: -9, width: 24, height: 18, rx: 4, fill: "#181825", stroke: color, "stroke-width": 1.2 }));
      dg.appendChild(svgEl("polygon", { points: "-7,-5 3,0 -7,5", fill: color }));
      dg.appendChild(svgEl("line", { x1: 5, y1: -5, x2: 5, y2: 5, stroke: color, "stroke-width": 2.2 }));
      g.appendChild(dg);
    } else if (status === "cut") {
      const cg = svgEl("g", { transform: `translate(${mx},${my})` });
      cg.appendChild(svgEl("circle", { r: 8, fill: "#181825", stroke: color, "stroke-width": 1.5 }));
      cg.appendChild(svgEl("line", { x1: -3.5, y1: -3.5, x2: 3.5, y2: 3.5, stroke: color, "stroke-width": 1.8 }));
      cg.appendChild(svgEl("line", { x1: 3.5, y1: -3.5, x2: -3.5, y2: 3.5, stroke: color, "stroke-width": 1.8 }));
      g.appendChild(cg);
    } else {
      // Directional arrowhead near midpoint
      const ag = svgEl("g", { transform: `translate(${mx},${my}) rotate(${angle})` });
      if (flow) {
        ag.appendChild(svgEl("polygon", { points: "3,-4.5 12,0 3,4.5", fill: color }));
        ag.appendChild(svgEl("polygon", { points: "-3,-4.5 -12,0 -3,4.5", fill: color }));
      } else {
        ag.appendChild(svgEl("polygon", { points: "-5,-4.5 5,0 -5,4.5", fill: color }));
      }
      g.appendChild(ag);
    }

    if (label) {
      // The audit line slopes down to the right, so its label goes below left.
      const besideIcon = status === "independent" || status === "shield";
      const t = svgEl("text", {
        x: besideIcon ? mx - 16 : mx,
        y: besideIcon ? my + 25 : my - 11,
        "text-anchor": "middle",
        fill: color,
        "font-size": 11.5,
        "font-family": "ui-monospace, monospace",
        "font-weight": 700,
      });
      t.textContent = label;
      g.appendChild(t);
    }
    svg.appendChild(g);
  }

  // A dashed frame around everything the bank runs, with a small helm wheel.
  function drawCluster(svg) {
    const color = "#7f9fd0";
    svg.appendChild(
      svgEl("rect", {
        x: 146, y: -6, width: 690, height: 188, rx: 10,
        fill: "none", stroke: color, "stroke-width": 1, "stroke-dasharray": "3 4", opacity: 0.6,
      })
    );
    const wheel = svgEl("g", { transform: "translate(156,193)", stroke: color, "stroke-width": 1.2, fill: "none" });
    wheel.appendChild(svgEl("circle", { r: 5 }));
    for (let i = 0; i < 7; i += 1) {
      const angle = (i * 2 * Math.PI) / 7 - Math.PI / 2;
      wheel.appendChild(svgEl("line", { x1: 0, y1: 0, x2: 7 * Math.cos(angle), y2: 7 * Math.sin(angle) }));
    }
    const label = svgEl("text", {
      x: 169, y: 196.5, fill: color, "font-size": 10, "font-weight": 700, "font-family": "ui-monospace, monospace",
    });
    label.textContent = "us-east-1 · bank-prod · ⬢ pods ready (simulated)";
    svg.append(wheel, label);
  }

  // LaunchDarkly sits above the services as their control plane. When a flag
  // changes what a service does, a line runs from the bar to that service.
  const CONTROL_COLOR = "#b39ddb";
  const CONTROL_LINES = {
    AUTH: "M 200 -20 V 71",
    ACCT: "M 540 -20 V 20 H 526",
    XFER: "M 540 -20 V 60 H 526",
    RPT: "M 540 -20 V 114 H 526",
    AI: "M 540 -20 V 158 H 526",
    LOG: "M 690 -20 V 28",
  };

  function drawControlPlane(svg, services, wired, patched) {
    const now = Date.now();
    services.forEach((svc) => {
      const served = `${svc.mode}/${svc.rolloutPercent}`;
      const before = state.served[svc.service];
      if (before !== undefined && before !== served) state.pulseUntil[svc.service] = now + 2600;
      state.served[svc.service] = served;
    });
    const moving = services.map((s) => s.service).filter((name) => CONTROL_LINES[name] && state.pulseUntil[name] > now);

    const bar = svgEl("g", { class: moving.length ? "control-bar is-sending" : "control-bar" });
    bar.appendChild(svgEl("rect", {
      x: 146, y: -44, width: 690, height: 24, rx: 6, fill: "#2b2540", stroke: CONTROL_COLOR, "stroke-width": 1.5,
    }));
    const text = (x, anchor, weight, content) => {
      const node = svgEl("text", {
        x, y: -28, "text-anchor": anchor, fill: "#d9ccf5", "font-size": 13, "font-weight": weight, "font-family": "system-ui, sans-serif",
      });
      node.textContent = content;
      bar.appendChild(node);
    };
    // LOG comes back with a patched image. That is the one real redeploy.
    const deploy = patched && moving.includes("LOG") ? "LOG was also redeployed" : "no redeploy";
    text(158, "start", 800, wired ? "LaunchDarkly · control plane" : "Simulated flags · control plane");
    text(824, "end", 600, moving.length ? `changing ${moving.join(", ")} · ${deploy}` : "changes running services · no redeploy");
    svg.appendChild(bar);
    moving.forEach((name) => {
      svg.appendChild(svgEl("path", {
        d: CONTROL_LINES[name], class: "control-line", fill: "none", stroke: CONTROL_COLOR, "stroke-width": 3,
      }));
    });
  }

  function renderTopology(services, effectiveMode, wired, patched) {
    const svg = document.getElementById("service-topology");
    if (!svg) return;
    const byName = {};
    services.forEach((s) => { byName[s.service] = s; });
    const protectedMode = effectiveMode && effectiveMode !== "normal";

    svg.innerHTML = "";

    const nodes = {
      CLIENT: { x: 6, y: 71, w: 122, h: 42, title: "CUSTOMERS", sub: `${Number(state.accountCount).toLocaleString()} accounts`, clickable: false, status: "ok" },
      AUTH: { x: 156, y: 71, w: 158, h: 42, title: "AUTH", clickable: true },
      ACCT: { x: 376, y: 8, w: 150, h: 36, title: "ACCT", clickable: true },
      XFER: { x: 376, y: 52, w: 150, h: 36, title: "XFER", clickable: true },
      RPT: { x: 376, y: 96, w: 150, h: 36, title: "RPT", clickable: true },
      AI: { x: 376, y: 140, w: 150, h: 36, title: "AI", clickable: true },
      LOG: { x: 646, y: 28, w: 176, h: 44, title: "LOG", clickable: true },
      AUDIT: { x: 646, y: 114, w: 176, h: 44, title: "AUDIT", clickable: true },
    };

    const statusOf = (name) => (byName[name] ? byName[name].status : "ok");
    const labelOf = (name) => (byName[name] ? byName[name].edgeLabel : "");

    drawCluster(svg);

    // Edges: Customer -> AUTH -> {ACCT, XFER, RPT, AI}
    drawEdge(svg, 128, 92, 156, 92, statusOf("AUTH"), "");
    drawEdge(svg, 314, 82, 376, 26, statusOf("ACCT"), "", "out");
    drawEdge(svg, 314, 88, 376, 70, statusOf("XFER"), "");
    drawEdge(svg, 314, 96, 376, 114, statusOf("RPT"), "");
    drawEdge(svg, 314, 102, 376, 158, statusOf("AI"), "", "in");

    // Optional diagnostic logger (XFER -> LOG)
    drawEdge(svg, 526, 66, 646, 50, statusOf("LOG"), statusOf("LOG") === "cut" ? "noop" : "diag");

    // Independent audit trail: circle-check in normal, shield-check when protecting software
    drawEdge(
      svg,
      526,
      78,
      646,
      134,
      protectedMode ? "shield" : "independent",
      protectedMode ? "shielded" : "independent"
    );

    drawControlPlane(svg, services, wired, patched);

    // Nodes
    Object.entries(nodes).forEach(([key, n]) => {
      const svc = byName[key];
      const st = svc ? svc.status : n.status;
      const stroke = STATUS_COLOR[st] || "#555570";
      const fill = key === "CLIENT" ? "#25253a" : (STATUS_BG[st] || "#242436");

      // A status change gets a short flash (about two polls) so the eye lands on it.
      if (state.prevStatus[key] !== undefined && state.prevStatus[key] !== st) {
        state.flashTicks[key] = 2;
      }
      state.prevStatus[key] = st;
      const flashing = (state.flashTicks[key] || 0) > 0;
      if (flashing) state.flashTicks[key] -= 1;

      const g = svgEl("g", {
        class:
          (n.clickable ? "topo-node" : "") +
          (state.serviceFilter === key ? " is-selected" : "") +
          (svc && svc.recoveryFocus ? " is-focus" : "") +
          (flashing ? " is-changed" : ""),
      });

      g.appendChild(
        svgEl("rect", {
          x: n.x,
          y: n.y,
          width: n.w,
          height: n.h,
          rx: 7,
          fill,
          stroke,
          "stroke-width": 1.7,
        })
      );

      const title = svgEl("text", {
        x: n.x + 9,
        y: n.y + 15,
        fill: "#e8e8f0",
        "font-size": 13.5,
        "font-weight": 800,
        "font-family": "ui-monospace, monospace",
      });
      title.textContent = n.title;
      g.appendChild(title);

      if (svc) {
        const cnt = svgEl("text", {
          x: n.x + n.w - 9,
          y: n.y + 15,
          "text-anchor": "end",
          fill: "#9a9ab0",
          "font-size": 10.5,
          "font-family": "ui-monospace, monospace",
        });
        cnt.textContent = `${svc.windowCount}/m`;
        g.appendChild(cnt);
      }

      if (svc) {
        const pods = svgEl("text", {
          x: n.x + n.w - 9,
          y: n.y + n.h - 8,
          "text-anchor": "end",
          fill: svc.pods.ready < svc.pods.total ? "#ffd180" : "#9a9ab0",
          "font-size": 10.5,
          "font-weight": 700,
          "font-family": "ui-monospace, monospace",
        });
        pods.textContent = `⬢ ${svc.pods.ready}/${svc.pods.total}`;
        g.appendChild(pods);
      }

      const sub = svgEl("text", {
        x: n.x + 9,
        y: n.y + n.h - 8,
        fill: stroke,
        "font-size": svc ? 12 : 10.5,
        "font-family": "system-ui, sans-serif",
        "font-weight": 600,
      });
      sub.textContent = svc ? labelOf(key) : n.sub;
      g.appendChild(sub);

      if (svc && svc.rolloutPercent !== null) {
        // Rollout progress along the bottom edge of the node.
        const track = { x: n.x + 6, y: n.y + n.h - 4, height: 2.5, rx: 1.2 };
        g.appendChild(svgEl("rect", { ...track, class: "ramp-bar", width: n.w - 12, fill: "#3e3e54" }));
        g.appendChild(
          svgEl("rect", {
            ...track,
            class: "ramp-bar",
            width: ((n.w - 12) * svc.rolloutPercent) / 100,
            fill: STATUS_COLOR.ok,
          })
        );
      }

      if (svc && svc.recoveryFocus) {
        // Badge straddles the top edge so it never collides with the sub-label.
        const bw = 68;
        const bh = 14;
        const bx = n.x + n.w / 2 - bw / 2;
        const by = n.y - bh + 3;
        g.appendChild(
          svgEl("rect", {
            x: bx,
            y: by,
            width: bw,
            height: bh,
            rx: 7,
            fill: "#181825",
            stroke: "#80deea",
            "stroke-width": 1.2,
          })
        );
        const tag = svgEl("text", {
          x: n.x + n.w / 2,
          y: by + 10,
          "text-anchor": "middle",
          fill: "#80deea",
          "font-size": 9,
          "font-weight": 800,
          "font-family": "ui-monospace, monospace",
        });
        tag.textContent = "RECOVERY";
        g.appendChild(tag);
      }

      if (n.clickable) {
        g.addEventListener("click", () => {
          setServiceFilter(state.serviceFilter === key ? "ALL" : key);
        });
      }
      svg.appendChild(g);
    });
  }

  function setServiceFilter(svc) {
    state.serviceFilter = svc;
    document.querySelectorAll(".filter-pill").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.service === svc);
    });
    refresh();
  }

  async function refresh() {
    try {
      const cohort = state.elevatedOnly ? "elevated" : "all";
      const [st, met] = await Promise.all([
        api("/api/state"),
        api(`/api/metrics?service=${encodeURIComponent(state.serviceFilter)}&cohort=${cohort}&limit=70`),
      ]);
      renderState(st);
      renderMetrics(met);

      if (st.incident.recoveryStageIndex >= 0) {
        const sum = await api("/api/recovery/summary");
        if (sum.available) {
          const sub = document.getElementById("posture-sub");
          sub.dataset.hasSummary = "1";
          sub.textContent =
            `Duration ${sum.incidentDurationSec}s · ${sum.transactionsPreserved}/${sum.transactionsTotal} tx preserved · ` +
            `${sum.transactionsRestricted} restricted · ${sum.auditEntriesDuringIncident} audit entries`;
        }
      }
    } catch (err) {
      console.error("Poll error:", err);
    }
  }

  // The opening screen. It shows once per browser tab, and again after Reset,
  // so refreshing the page in the middle of a demo does not bring it back.
  const INTRO_SEEN = "soc-intro-seen";

  function showIntro() {
    const intro = document.getElementById("intro");
    if (!intro.open) intro.showModal();
    document.getElementById("workspace").scrollTop = 0;
  }

  document.getElementById("btn-start").addEventListener("click", () => document.getElementById("intro").close());
  document.getElementById("intro").addEventListener("close", () => sessionStorage.setItem(INTRO_SEEN, "1"));
  if (!sessionStorage.getItem(INTRO_SEEN)) showIntro();

  // Wire controls
  async function postPipeline(path) {
    await api(path, "POST", {});
    refresh();
  }
  document.querySelectorAll(".btn-next").forEach((btn) => {
    btn.addEventListener("click", () => {
      const path = btn.dataset.path;
      if (!path) return;
      lockSteps();
      postPipeline(path);
    });
  });
  document.getElementById("btn-more").addEventListener("click", (e) => {
    const hidden = document.getElementById("narration-more").classList.toggle("hidden");
    e.currentTarget.setAttribute("aria-expanded", String(!hidden));
  });
  document.getElementById("btn-clear").addEventListener("click", () => postPipeline("/api/incident/clear"));
  document.getElementById("btn-reset").addEventListener("click", async () => {
    showIntro();
    const start = document.getElementById("btn-start");
    start.disabled = true;
    start.textContent = "Resetting…";
    try {
      await api("/api/reset", "POST", {});
    } catch (err) {
      console.error("Reset error:", err);
    } finally {
      start.disabled = false;
      start.textContent = "Start the demo";
      start.focus();
    }
    refresh();
  });

  document.getElementById("btn-estop").addEventListener("click", async () => {
    await api("/api/flags/emergency-stop", "POST", { engaged: !state.emergencyStop });
    refresh();
  });

  // Panel collapse chevrons
  document.querySelectorAll(".collapse-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const panel = btn.closest(".collapsible");
      if (!panel) return;
      const collapsed = panel.classList.toggle("is-collapsed");
      btn.setAttribute("aria-expanded", String(!collapsed));
    });
  });

  // Services view toggle: Diagram | Cards | Both
  document.querySelectorAll(".view-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.svcView = btn.dataset.svcView;
      document.querySelectorAll(".view-btn").forEach((b) => {
        b.classList.toggle("active", b.dataset.svcView === state.svcView);
      });
      document.getElementById("topology-wrap").classList.toggle("hidden", state.svcView === "cards");
      document.getElementById("service-strip").classList.toggle("hidden", state.svcView === "diagram");
    });
  });

  // Sound cues, same tone shape as 99-use-cases/21-tenant-datacenters.
  // "up" = positive or re-enabled (rising pair). "down" = negative or turned off
  // (the same pair reversed). A click unlocks audio; at most one tone per poll.
  let audioContext = null;

  function unlockAudio() {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return null;
    audioContext = audioContext || new AudioCtx();
    if (audioContext.state === "suspended") audioContext.resume().catch(() => {});
    return audioContext;
  }

  function playCue(kind) {
    const context = unlockAudio();
    if (!context) return;
    const rising = [[659, 0.14], [880, 0.32]];
    const notes = kind === "down" ? [...rising].reverse() : rising;
    let at = context.currentTime;
    for (const [frequency, duration] of notes) {
      const oscillator = context.createOscillator();
      const gain = context.createGain();
      oscillator.type = "sine";
      oscillator.frequency.setValueAtTime(frequency, at);
      gain.gain.setValueAtTime(0.0001, at);
      gain.gain.exponentialRampToValueAtTime(0.08, at + 0.015);
      gain.gain.exponentialRampToValueAtTime(0.0001, at + duration);
      oscillator.connect(gain);
      gain.connect(context.destination);
      oscillator.start(at);
      oscillator.stop(at + duration + 0.02);
      at += duration + 0.04;
    }
  }

  document.addEventListener("pointerdown", unlockAudio);

  let cueBaseline = null;

  // Compare this poll with the last one and decide which tone (if any) to play.
  // A stricter service mode plays "down". A looser one plays "up".
  function detectCues(inc, pol, ramp) {
    const now = {
      stage: inc.pipeline.current,
      recoveryIndex: inc.recoveryStageIndex,
      rampStatus: ramp.status,
      modes: pol.serviceModes,
    };
    const prev = cueBaseline;
    cueBaseline = now;
    if (!prev) return; // First poll on page load: record the baseline, play nothing.

    const cues = [];
    if (now.stage !== prev.stage) {
      if (now.stage === "scan" || now.stage === "recovering") cues.push("up");
      if (now.stage === "detected") cues.push("down");
    }
    if (now.recoveryIndex > prev.recoveryIndex) cues.push("up");
    if (now.rampStatus === "rolled_back" && prev.rampStatus !== "rolled_back") cues.push("down");
    for (const [svc, mode] of Object.entries(now.modes)) {
      const change = MODE_RANK[mode] - MODE_RANK[prev.modes[svc]];
      if (change > 0) cues.push("down");
      if (change < 0) cues.push("up");
    }

    if (cues.includes("down")) playCue("down");
    else if (cues.includes("up")) playCue("up");
  }

  // Diagram scale: S | M | L (sets the SVG height)
  function applyTopoScale(scale) {
    state.topoScale = scale;
    const wrap = document.getElementById("topology-wrap");
    if (wrap) wrap.style.setProperty("--topo-h", `${TOPO_HEIGHTS[scale]}px`);
    document.querySelectorAll(".scale-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.topoScale === scale);
    });
  }
  document.querySelectorAll(".scale-btn").forEach((btn) => {
    btn.addEventListener("click", () => applyTopoScale(btn.dataset.topoScale));
  });
  applyTopoScale(state.topoScale);

  // Live feed height toggle: Short | Med | Tall
  document.querySelectorAll(".height-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.feedSize = btn.dataset.feedSize;
      document.querySelectorAll(".height-btn").forEach((b) => {
        b.classList.toggle("active", b.dataset.feedSize === state.feedSize);
      });
      const feed = document.getElementById("event-feed");
      feed.classList.remove("size-short", "size-med", "size-tall");
      feed.classList.add(`size-${state.feedSize}`);
    });
  });

  document.querySelectorAll(".rate-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await api("/api/rate", "POST", { ratePerMin: Number(btn.dataset.rate), paused: false });
      refresh();
    });
  });

  document.getElementById("btn-pause").addEventListener("click", async () => {
    await api("/api/rate", "POST", { ratePerMin: state.ratePerMin, paused: !state.paused });
    refresh();
  });

  document.querySelectorAll(".filter-pill").forEach((btn) => {
    btn.addEventListener("click", () => setServiceFilter(btn.dataset.service));
  });

  document.getElementById("chk-elevated").addEventListener("change", (e) => {
    state.elevatedOnly = e.target.checked;
    refresh();
  });

  // Drawer tabs
  document.querySelectorAll(".ld-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      const target = tab.dataset.tab;
      document.querySelectorAll(".ld-tab").forEach((t) => {
        const active = t.dataset.tab === target;
        t.classList.toggle("active", active);
        t.setAttribute("aria-selected", String(active));
      });
      document.querySelectorAll(".ld-section").forEach((sec) => {
        sec.classList.toggle("active", sec.id === `tab-${target}`);
      });
      if (target === "flow") showCurrentFlowStep();
    });
  });

  // Drawer left-edge resize handle
  const handle = document.querySelector(".ld-rail-resize");
  const shell = document.getElementById("shell");
  if (handle && shell) {
    let dragging = false;
    handle.addEventListener("pointerdown", (e) => {
      dragging = true;
      handle.classList.add("dragging");
      document.body.classList.add("ld-rail-dragging");
      handle.setPointerCapture(e.pointerId);
    });
    handle.addEventListener("pointermove", (e) => {
      if (!dragging) return;
      const width = Math.max(280, Math.min(window.innerWidth * 0.6, window.innerWidth - e.clientX));
      shell.style.setProperty("--rail-width", `${Math.round(width)}px`);
    });
    const stopDrag = () => {
      if (!dragging) return;
      dragging = false;
      handle.classList.remove("dragging");
      document.body.classList.remove("ld-rail-dragging");
    };
    handle.addEventListener("pointerup", stopDrag);
    handle.addEventListener("pointercancel", stopDrag);
  }

  refresh();
  setInterval(refresh, 1000);
})();
