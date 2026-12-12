/* App-wide behaviour, loaded on every page.
   - ddcAsk(): the clinic's own question pop-up, used instead of the browser's confirm() and prompt().
     A form or a submit button with data-confirm="question" asks before sending. Optional data attributes:
     data-confirm-text (smaller explanation), data-ok (button label), data-danger (red button),
     data-reason="field name" (asks for a short reason and puts it in that field of the form; data-reason-optional
     lets it stay empty, data-placeholder hints what to write).
   - ddcToast(): a short message in the corner, used instead of alert(). Saved/changed messages fade by themselves.
   - Ctrl+K or / opens the search from any page.
   - Presence and the 30-minute logout (apps/core/live.py).
   - Filter bars (form.filters) apply as soon as something changes; there is no Search button.
   - The developer card in the bottom right corner flips open on a click and closes by itself. */
(function () {
  var L = document.body.dataset;

  window.ddcAsk = function (o) {
    return new Promise(function (resolve) {
      var d = document.createElement("dialog");
      d.className = "ask" + (o.danger ? " danger" : "");
      d.innerHTML = '<form method="dialog"><h2></h2><p class="ask-text"></p><textarea rows="3" hidden></textarea>' +
        '<div class="ask-actions"><button class="btn" value="no" type="button"></button><button class="btn primary" value="yes"></button></div></form>';
      var form = d.querySelector("form"), area = d.querySelector("textarea"), btns = d.querySelectorAll("button");
      d.querySelector("h2").textContent = o.title || "";
      var text = d.querySelector(".ask-text");
      if (o.text) { text.textContent = o.text; } else { text.remove(); }
      if (o.reason) { area.hidden = false; area.required = !o.optional; area.placeholder = o.placeholder || ""; }
      btns[0].textContent = o.cancel || L.cancel || "Cancel";
      btns[1].textContent = o.ok || L.ok || "OK";
      var answer = false, finished = false;
      function finish() {
        if (finished) { return; }
        finished = true;
        if (d.open) { d.close(); }
        d.remove(); resolve(answer);  // false = cancelled; a reason may be an empty text when optional
      }
      btns[0].addEventListener("click", finish);
      form.addEventListener("submit", function (e) { e.preventDefault(); answer = o.reason ? area.value.trim() : true; finish(); });
      d.addEventListener("close", finish);  // Escape key
      d.addEventListener("click", function (e) { if (e.target === d) { finish(); } });  // click outside = cancel
      document.body.appendChild(d);
      d.showModal();
      (o.reason ? area : btns[1]).focus();
    });
  };

  document.addEventListener("submit", function (e) {
    var form = e.target, button = e.submitter;
    var el = button && button.dataset.confirm ? button : (form.dataset.confirm ? form : null);
    if (!el || form.dataset.asked) { return; }
    e.preventDefault();
    ddcAsk({title: el.dataset.confirm, text: el.dataset.confirmText, ok: el.dataset.ok,
            danger: "danger" in el.dataset, reason: !!el.dataset.reason, optional: "reasonOptional" in el.dataset,
            placeholder: el.dataset.placeholder}).then(function (answer) {
      if (answer === false) { return; }
      if (el.dataset.reason) { form.elements[el.dataset.reason].value = answer; }
      form.dataset.asked = "1";
      form.requestSubmit(button || undefined);
      delete form.dataset.asked;
    });
  }, true);

  window.ddcToast = function (message, kind) {
    var box = document.querySelector(".messages");
    if (!box) { box = document.createElement("ul"); box.className = "messages"; document.body.appendChild(box); }
    var li = document.createElement("li"); li.className = kind || "success"; li.textContent = message;
    box.appendChild(li); fade(li);
  };
  function fade(li) {
    if (li.classList.contains("error") || li.classList.contains("warning")) { return; }  // problems stay until closed
    setTimeout(function () { li.classList.add("gone"); setTimeout(function () { li.remove(); }, 400); }, 4500);
  }
  document.querySelectorAll(".messages li").forEach(function (li) {
    fade(li);
    li.addEventListener("click", function () { li.remove(); });
  });

  // Filter bars apply by themselves: a choice at once, typed text after a short pause (the cursor stays in the box).
  // On a touch screen typed text waits for the keyboard's Search key: reloading would close the keyboard mid-typing.
  var touch = window.matchMedia && window.matchMedia("(pointer: coarse)").matches;
  document.querySelectorAll("form.filters").forEach(function (form) {
    var wait = null;
    form.addEventListener("change", function (e) { if (e.target.type !== "search" && e.target.type !== "text") { form.requestSubmit(); } });
    if (touch) { return; }
    form.querySelectorAll("input[type=search], input[type=text]").forEach(function (input) {
      input.addEventListener("input", function () {
        clearTimeout(wait);
        wait = setTimeout(function () {
          try { sessionStorage.setItem("ddc-refocus", location.pathname + "|" + input.name); } catch (e) { /* private mode */ }
          form.requestSubmit();
        }, 450);
      });
    });
  });
  try {
    var refocus = (sessionStorage.getItem("ddc-refocus") || "").split("|");
    sessionStorage.removeItem("ddc-refocus");
    var box = refocus[0] === location.pathname && document.querySelector('form.filters [name="' + refocus[1] + '"]');
    if (box) { box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
  } catch (e) { /* private mode */ }

  // Ctrl+K (or /) anywhere: open the search, unless typing in a field.
  document.addEventListener("keydown", function (e) {
    var typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName) || document.activeElement.isContentEditable;
    if (((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") || (e.key === "/" && !typing)) {
      if (!L.search || location.pathname === L.search) { return; }
      e.preventDefault(); location.href = L.search;
    }
  });

  // Working together, and the 30-minute logout. While someone uses the page (clicks, typing, scrolling), it tells the
  // server every 20 seconds: that keeps the session alive and shows who else has the same patient, visit or
  // preventiv open. After 30 minutes with no use the page reloads, which shows the login screen (the session ended).
  if (L.alive) {
    var lastUse = Date.now(), idle = (Number(L.idle) || 1800) * 1000, banner = document.getElementById("live-banner");
    var csrf = (document.cookie.match(/(?:^|; )(?:ddc_csrf|csrftoken)=([^;]+)/) || [])[1] || (document.querySelector("[name=csrfmiddlewaretoken]") || {}).value;
    ["click", "keydown", "input", "scroll", "touchstart"].forEach(function (name) {
      document.addEventListener(name, function () { lastUse = Date.now(); }, {passive: true, capture: true});
    });
    var ping = function () {
      var quiet = Date.now() - lastUse;
      // pings only follow real use (last 2 minutes), so the server's 30 minutes run out first; then show the login
      if (quiet > idle + 150000) { location.reload(); return; }
      if (document.hidden || quiet > 120000) { return; }
      var body = new URLSearchParams({spot: L.spot || ""});
      fetch(L.alive, {method: "POST", body: body, credentials: "same-origin", headers: {"X-CSRFToken": csrf || ""}})
        .then(function (r) {
          if (r.redirected) { location.reload(); return null; }  // the session has ended: show the login screen
          return r.ok ? r.json() : null;
        })
        .then(function (data) {
          if (!data || !banner) { return; }
          banner.hidden = !data.others.length;
          banner.textContent = data.others.length ? (L.together || "Also open by: ") + data.others.join(", ") : "";
        })
        .catch(function () { /* offline for a moment: try again next time */ });
    };
    var start = function () { ping(); setInterval(ping, 20000); };
    if (document.prerendering) { document.addEventListener("prerenderingchange", start, {once: true}); } else { start(); }
  }

  // "Remove" on saved rows (treatments, texts, extra costs) is a button, not a tick box: the row greys out and
  // can be brought back until the page is saved.
  document.querySelectorAll('input[type=checkbox][name$="-DELETE"]').forEach(function (box) {
    var label = box.closest("label"), row = box.closest(".qb-row, .text-block, .extra-row, .visit-row") || label;
    if (!label) { return; }
    var btn = document.createElement("button");
    btn.type = "button"; btn.className = "btn small row-remove-saved";
    function paint() {
      row.classList.toggle("is-removed", box.checked);
      btn.textContent = box.checked ? (L.undo || "Undo") : "✕ " + (L.remove || "Remove");
    }
    btn.addEventListener("click", function () { box.checked = !box.checked; paint(); });
    label.hidden = true;
    label.parentNode.insertBefore(btn, label);
    paint();
  });

  // "/" jumps to search from anywhere (not while typing), like most web programs (KT12).
  document.addEventListener("keydown", function (e) {
    var t = e.target, typing = t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
    if (e.key !== "/" || typing || e.ctrlKey || e.metaKey || e.altKey) { return; }
    var box = document.querySelector("input[type=search], input[name=q]");
    e.preventDefault();
    if (box) { box.focus(); box.select(); } else if (document.body.dataset.search) { window.location = document.body.dataset.search; }
  });

  // The cursor in the first empty field of a page's one form (KT12). Computers only: on phones it would pop up the
  // keyboard over the page. Pages with several forms (the patient file) are left alone.
  var forms = document.querySelectorAll("main form[method=post]:not(.filters):not(.inline)");
  if (forms.length === 1 && !document.querySelector("[autofocus]") && window.matchMedia("(min-width: 900px) and (pointer: fine)").matches) {
    var first = Array.prototype.find.call(forms[0].querySelectorAll("input:not([type=hidden]):not([type=checkbox]):not([type=radio]):not([type=file]), textarea, select"),
      function (f) { return !f.disabled && !f.readOnly && f.offsetParent !== null; });
    if (first && !first.value) { first.focus(); }
  }

  var dev = document.getElementById("dev-card"), timer = null;
  if (dev) {
    var flip = function (open) {
      dev.classList.toggle("open", open);
      dev.querySelector(".dev-front").setAttribute("aria-expanded", open ? "true" : "false");
      clearTimeout(timer);
      if (open) { timer = setTimeout(function () { flip(false); }, 8000); }
    };
    dev.querySelector(".dev-front").addEventListener("click", function () { flip(true); });
    dev.querySelector(".dev-close").addEventListener("click", function () { flip(false); });
    document.addEventListener("click", function (e) { if (!dev.contains(e.target)) { flip(false); } });
  }
})();
