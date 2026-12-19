// Refreshes the figures of a page by itself (docs/live.md). Served from
// NXray, no inline code. Without this file the page works as it always did.
(function () {
  "use strict";
  var form = document.querySelector("[data-live-picker]");
  if (!form) return;
  var select = form.querySelector("select");
  var pauseButton = form.querySelector("[data-live-pause]");
  var stamp = form.querySelector("[data-live-stamp]");
  var url = form.getAttribute("data-live-url");
  // A page with no figures of its own to refresh (Settings, Users, a result),
  // and a page that refreshes whole: its own address is fetched and <main> swapped.
  var none = form.hasAttribute("data-live-none");
  var whole = form.hasAttribute("data-live-whole");
  // When the figures were read. A page the server says read the switch a few seconds
  // before it was drawn (data-read-age) was read that long ago; any other page was just
  // read when it was opened. ``skew`` is how far this browser's clock is from the
  // server's, so a time the server stamps (data-live-at) is read on this clock.
  var readAge = parseFloat(form.getAttribute("data-read-age"));
  var knowsRead = !isNaN(readAge);
  var lastRead = new Date(Date.now() - (knowsRead ? readAge * 1000 : 0));
  var serverNow = parseInt(form.getAttribute("data-server-now"), 10);
  var skew = serverNow ? Date.now() - serverNow * 1000 : 0;
  var floor = parseInt(form.getAttribute("data-live-floor"), 10) || 2;
  var timer = null;
  var paused = false;
  var stopped = false;
  var failures = 0;
  // A whole page says how old it is once it came from the switch (the server said so)
  // or was refreshed; one that read nothing from the switch (Activity) says nothing.
  var wholeRead = knowsRead;

  form.classList.add("live-js");

  // A time of day in the zone and on the 12-hour or 24-hour clock chosen under Settings
  // (the same as the graphs), not the browser's own.
  var zone = form.getAttribute("data-time-zone") || "UTC";
  var hour12 = form.getAttribute("data-clock-format") === "12";
  function timeOfDay(date) {
    var options = { hour: "numeric", minute: "2-digit", second: "2-digit", hour12: hour12 };
    if (!hour12) options.hourCycle = "h23";
    try {
      return new Intl.DateTimeFormat("en-US", Object.assign({ timeZone: zone }, options)).format(date);
    } catch (e) {
      return date.toLocaleTimeString("en-US", options);
    }
  }

  function seconds() {
    var choice = select.value;
    if (choice === "off") return 0;
    if (choice === "live") return floor;
    return Math.max(parseInt(choice, 10) || 0, floor);
  }

  // The element that says when the figures were read and whether that failed.
  function stampSource() {
    return document.querySelector("[data-live-at]");
  }

  // The address to ask: for live, ports also want rates from the counters.
  function address() {
    if (select.value !== "live" || url.indexOf("/live/port") !== 0) return url;
    return url + (url.indexOf("?") === -1 ? "?" : "&") + "rates=live";
  }

  // A drop-down is changed when it is not on the option the page chose. A
  // single-choice one with no option marked selected starts on its first.
  function selectChanged(f) {
    var marked = false;
    for (var j = 0; j < f.options.length; j++) {
      if (f.options[j].defaultSelected) marked = true;
    }
    for (var k = 0; k < f.options.length; k++) {
      var expected = f.options[k].defaultSelected || (!marked && !f.multiple && k === 0);
      if (f.options[k].selected !== expected) return true;
    }
    return false;
  }

  // True while someone is typing, has changed a field or has text selected:
  // refreshing then leaves them reading figures that move or drops the selection.
  function userBusy() {
    // Text selected in the page (to copy it): swapping <main> would drop it.
    var picked = window.getSelection && window.getSelection();
    if (picked && !picked.isCollapsed && picked.toString() !== "") {
      var main = document.querySelector("main");
      if (main && (main.contains(picked.anchorNode) || main.contains(picked.focusNode))) return true;
    }
    var active = document.activeElement;
    if (active && !form.contains(active) && /^(INPUT|SELECT|TEXTAREA)$/.test(active.tagName)) {
      return true;
    }
    var fields = document.querySelectorAll("main input, main select, main textarea");
    for (var i = 0; i < fields.length; i++) {
      var f = fields[i];
      if (f.type === "hidden" || f.type === "submit" || f.type === "button") continue;
      if (f.type === "checkbox" || f.type === "radio") {
        if (f.checked !== f.defaultChecked) return true;
      } else if (f.tagName === "SELECT") {
        if (selectChanged(f)) return true;
      } else if (f.value !== f.defaultValue) {
        return true;
      }
    }
    return false;
  }

  function showStamp(text, warn, readAt) {
    stamp.textContent = text;
    stamp.classList.toggle("live-warn", !!warn);
    if (readAt) stamp.title = "Read from the switch at " + timeOfDay(readAt);
    else stamp.removeAttribute("title");
  }

  // "Read 7 seconds ago": how long ago the figures on the page were read.
  function readText(readAt, paused) {
    var s = Math.max(0, Math.round((Date.now() - readAt.getTime()) / 1000));
    var ago;
    if (s < 60) ago = s + (s === 1 ? " second" : " seconds");
    else if (s < 3600) ago = Math.floor(s / 60) + " min";
    else ago = Math.floor(s / 3600) + " h";
    return "Read " + ago + " ago" + (paused ? " (paused)" : "");
  }

  function describe() {
    var r = stampSource();
    if (stopped) return;
    // The page could not be refreshed: that note stays until a refresh works.
    if (failures) {
      showStamp("NXray did not answer. Trying again.", true);
      return;
    }
    if (none) {
      pauseButton.hidden = true;
      // A page with no refresh of its own still says how old what it shows is.
      if (knowsRead) showStamp(readText(lastRead, false), false, lastRead);
      else showStamp(seconds() ? "Nothing on this page refreshes" : "", false);
      return;
    }
    pauseButton.hidden = !seconds();
    pauseButton.textContent = paused ? "Resume" : "Pause";
    if (whole) {
      if (wholeRead) showStamp(readText(lastRead, paused && seconds()), false, lastRead);
      else showStamp("", false);
      return;
    }
    var stamped = r ? parseInt(r.getAttribute("data-live-at"), 10) : 0;
    if (stamped > 0) {
      var at = new Date(stamped * 1000 + skew);
      showStamp(readText(at, paused && seconds()), r.hasAttribute("data-live-problem"), at);
    } else if (seconds() || knowsRead) {
      showStamp(readText(lastRead, paused && seconds()), false, lastRead);
    } else {
      showStamp("", false);
    }
  }

  function schedule(extra) {
    clearTimeout(timer);
    describe();
    var s = seconds();
    if (none || !s || paused || stopped) return;
    var wait = s * 1000;
    if (extra) wait = Math.min(60000, wait * Math.pow(2, failures));
    timer = setTimeout(tick, wait);
  }

  // Which <details> inside ``old`` are open carries over to the same ones,
  // by place, inside ``fresh``.
  function keepOpen(old, fresh) {
    var open = [];
    old.querySelectorAll("details").forEach(function (d) { open.push(d.open); });
    fresh.querySelectorAll("details").forEach(function (d, i) { if (i < open.length) d.open = open[i]; });
  }

  // A whole page: the new <main> replaces the old one. Which <details> are
  // open, and how far each wide table is scrolled, are carried over.
  function applyWhole(html) {
    var parsed = new DOMParser().parseFromString(html, "text/html");
    var fresh = parsed.querySelector("main");
    var old = document.querySelector("main");
    if (!fresh || !old) return;
    var scrolls = [];
    old.querySelectorAll(".card-flush, .table-wrap").forEach(function (e) { scrolls.push(e.scrollLeft); });
    var imported = document.importNode(fresh, true);
    keepOpen(old, imported);
    old.replaceWith(imported);
    imported.querySelectorAll(".card-flush, .table-wrap").forEach(function (e, i) {
      if (i < scrolls.length) e.scrollLeft = scrolls[i];
    });
    lastRead = new Date();
    wholeRead = true;
  }

  function apply(html) {
    if (whole) return applyWhole(html);
    var parsed = new DOMParser().parseFromString(html, "text/html");
    var fresh = parsed.querySelectorAll("[data-live-region]");
    // Each region the answer carries replaces the one of that name, keeping
    // which of its <details> are open; a region the answer leaves out is left
    // as it is.
    for (var i = 0; i < fresh.length; i++) {
      var name = fresh[i].getAttribute("data-live-region");
      var old = document.querySelector('[data-live-region="' + name + '"]');
      if (!old) continue;
      var imported = document.importNode(fresh[i], true);
      keepOpen(old, imported);
      old.replaceWith(imported);
    }
  }

  function tick() {
    if (document.hidden || userBusy()) {
      schedule(false);
      return;
    }
    fetch(address(), {
      credentials: "same-origin",
      cache: "no-store",
      headers: { "X-Requested-With": "nxray-live" },
    })
      .then(function (response) {
        // Signed out: the server sent us to the sign-in page.
        if (response.redirected && (!whole || /\/login/.test(response.url))) {
          stopped = true;
          showStamp("Signed out. Reload the page to sign in again.", true);
          pauseButton.hidden = true;
          return null;
        }
        if (response.redirected) throw new Error("moved");
        if (response.status === 204) return null;
        if (!response.ok) throw new Error("status " + response.status);
        return response.text();
      })
      .then(function (html) {
        // Someone may have ticked a box while the answer was on its way; the
        // answer cannot know that, so drop it and wait for the next round.
        if (html && !userBusy()) apply(html);
        failures = 0;
        schedule(false);
      })
      .catch(function () {
        failures += 1;
        showStamp("NXray did not answer. Trying again.", true);
        if (!stopped) timer = setTimeout(tick, Math.min(60000, seconds() * 1000 * Math.pow(2, failures)));
      });
  }

  select.addEventListener("change", function () {
    failures = 0;
    paused = false;
    // Keep the choice in the cookie without leaving the page.
    fetch(form.action, {
      method: "POST",
      credentials: "same-origin",
      redirect: "manual",
      body: new URLSearchParams(new FormData(form)),
    }).catch(function () {});
    clearTimeout(timer);
    if (none) schedule(false);
    else if (seconds()) tick();
    else schedule(false);
  });

  pauseButton.addEventListener("click", function () {
    paused = !paused;
    if (paused) schedule(false);
    else tick();
  });

  document.addEventListener("visibilitychange", function () {
    if (!none && !document.hidden && seconds() && !paused && !stopped) {
      clearTimeout(timer);
      tick();
    }
  });

  schedule(false);
  // The words move: "Read 7 seconds ago" is drawn again every second.
  setInterval(function () {
    if (!document.hidden) describe();
  }, 1000);
})();
