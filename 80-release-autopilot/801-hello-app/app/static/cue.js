// Sound cues for status changes. The app and the monitor share this file.
//
// labCue.play("up")    a rising pair: something turned on, or succeeded
// labCue.play("down")  the same two notes falling: something turned off, or failed
// labCue.bind(root)    wires the Volume slider and Mute box in root (the About tab)
//
// The notes match the flag cues in 99-use-cases/21-tenant-datacenters and 24-multitenant-datacenter:
// 659 Hz then 880 Hz, played backwards for "down". The volume and mute choice are kept in
// localStorage under "lab-sound".
//
// A browser keeps a page silent until the person has touched it. This file listens for the
// first click or key press, then allows sound. Before that, play() quietly does nothing.
(function () {
  const KEY = "lab-sound";
  const PEAK = 0.08; // full scale, as in the other examples. The slider scales it.
  const settings = { volume: 50, mute: false };
  let context = null;

  try {
    const saved = JSON.parse(localStorage.getItem(KEY) || "null");
    if (saved && saved.volume >= 0 && saved.volume <= 100) settings.volume = Math.round(saved.volume);
    if (saved) settings.mute = Boolean(saved.mute);
  } catch (error) { /* no saved choice, or private mode */ }

  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(settings)); } catch (error) { /* private mode */ }
  }

  function unlock() {
    const Audio = window.AudioContext || window.webkitAudioContext;
    if (!Audio) return;
    context = context || new Audio();
    if (context.state === "suspended") context.resume().catch(function () {});
  }
  document.addEventListener("pointerdown", unlock, { passive: true });
  document.addEventListener("keydown", unlock);

  function play(kind) {
    const peak = PEAK * (settings.mute ? 0 : settings.volume / 100);
    if (!(peak > 0.00012) || !context || context.state !== "running") return;
    const rising = [[659, 0.14], [880, 0.32]];
    const notes = kind === "down" ? rising.slice().reverse() : rising;
    let at = context.currentTime;
    notes.forEach(function (note) {
      const oscillator = context.createOscillator();
      const gain = context.createGain();
      oscillator.type = "sine";
      oscillator.frequency.setValueAtTime(note[0], at);
      gain.gain.setValueAtTime(0.0001, at);
      gain.gain.exponentialRampToValueAtTime(peak, at + 0.015);
      gain.gain.exponentialRampToValueAtTime(0.0001, at + note[1]);
      oscillator.connect(gain);
      gain.connect(context.destination);
      oscillator.start(at);
      oscillator.stop(at + note[1] + 0.02);
      at += note[1] + 0.04;
    });
  }

  // Mute keeps the slider where it is. Dragging the slider unmutes, like a system volume control.
  function bind(root) {
    const volume = root.querySelector("#sound-volume");
    const mute = root.querySelector("#sound-mute");
    const readout = root.querySelector("#sound-readout");
    if (!volume || !mute) return;

    function show() {
      volume.value = String(settings.volume);
      mute.checked = settings.mute;
      if (readout) readout.textContent = settings.volume + "%";
      volume.style.opacity = settings.mute ? "0.4" : "";
    }
    volume.addEventListener("input", function () {
      settings.volume = Number(volume.value);
      settings.mute = false;
      save();
      show();
    });
    volume.addEventListener("change", function () { play("up"); }); // a preview when you let go
    mute.addEventListener("change", function () {
      settings.mute = mute.checked;
      save();
      show();
    });
    show();
  }

  window.labCue = { play: play, bind: bind };
})();
