/* Treatment rows on the preventiv and visit pages: picking a treatment fills the row, the tooth picker fills the teeth
   and the quantity, and "+ Add a row" copies the empty row template. Prices come from a JSON block on the page. */
(function () {
  var UPPER = [18,17,16,15,14,13,12,11,21,22,23,24,25,26,27,28], LOWER = [48,47,46,45,44,43,42,41,31,32,33,34,35,36,37,38];
  var ORDER = UPPER.concat(LOWER);
  function parse(v) { return v.split(/[\s,;]+/).filter(function (x) { return /^\d\d$/.test(x); }).map(Number); }

  function teeth(row) {
    var input = row.querySelector(".teeth-input"), qty = row.querySelector(".qty-input");
    var toggle = row.querySelector(".teeth-toggle"), grid = row.querySelector(".teeth-grid");
    if (!input || !toggle || !grid) { return; }
    [UPPER, LOWER].forEach(function (list) {
      var r = document.createElement("div"); r.className = "teeth-row";
      list.forEach(function (n) {
        var b = document.createElement("button"); b.type = "button"; b.textContent = n; b.dataset.n = n;
        b.addEventListener("click", function () {
          if (/-/.test(input.value)) { input.value = ""; }
          var set = parse(input.value), i = set.indexOf(n);
          if (i >= 0) { set.splice(i, 1); } else { set.push(n); }
          set.sort(function (a, b) { return ORDER.indexOf(a) - ORDER.indexOf(b); });
          input.value = set.join(", "); if (set.length && qty) { qty.value = set.length; }
          paint();
        });
        r.appendChild(b);
      });
      grid.appendChild(r);
    });
    function paint() { var set = parse(input.value); grid.querySelectorAll("button").forEach(function (b) { b.classList.toggle("on", set.indexOf(Number(b.dataset.n)) >= 0); }); }
    toggle.addEventListener("click", function () { grid.hidden = !grid.hidden; paint(); });
  }

  function money(n) { return "€" + n.toLocaleString(undefined, {minimumFractionDigits: n % 1 ? 2 : 0, maximumFractionDigits: 2}); }

  window.ddcRows = function (opts) {
    var prices = JSON.parse(document.getElementById("price-data").textContent);
    var rows = document.getElementById("rows"), total = document.getElementById(opts.totalId);
    var ownLabel = rows.dataset.own;
    // opts.autosave (the preventiv): a treatment picked from the price list, or written by hand with its price, is
    // saved at once; the page comes back where it was, with the totals updated.
    var form = rows.closest("form"), KEY = "ddc-autosave-scroll:" + location.pathname;
    function autosave() {
      if (!opts.autosave || !form) { return; }
      var save = form.querySelector('button[name="action"][value="save"]');
      try { sessionStorage.setItem(KEY, String(window.scrollY)); } catch (e) { /* private mode */ }
      if (save) { form.requestSubmit(save); } else { form.requestSubmit(); }
    }
    if (opts.autosave) {
      try {
        var y = sessionStorage.getItem(KEY);
        if (y !== null) { sessionStorage.removeItem(KEY); window.scrollTo(0, Number(y)); }
      } catch (e) { /* private mode */ }
    }
    function summary(row) {  // "3 × €300 = €900 · −50% (standard €1.800)" under each row, as typed
      var out = row.querySelector(".r-sum"); if (!out) { return; }
      var qty = Number((row.querySelector(".qty-input") || {}).value) || 0, price = Number((row.querySelector(".price-input") || {}).value);
      var std = Number((row.querySelector(".std-input") || {}).value), included = (row.querySelector("input[name$=-is_included]") || {}).checked;
      if (!qty || (!price && !included)) { out.textContent = ""; return; }
      var line = included ? 0 : qty * price, text = qty + " × " + money(included ? 0 : price) + " = " + money(line);
      if (std > (included ? 0 : price)) {
        text += "  ·  −" + Math.round((1 - (included ? 0 : price) / std) * 1000) / 10 + "%  (" + (row.dataset.stdWord || "") + " " + money(qty * std) + ")";
      }
      out.textContent = text;
    }
    function setup(row) {
      var service = row.querySelector("select[name$=-service]"), own = row.querySelector(".r-own"), name = row.querySelector("input[name$=-name]");
      if (service && ownLabel && !service.querySelector('option[value="own"]')) {
        var o = document.createElement("option"); o.value = "own"; o.textContent = ownLabel; service.appendChild(o);
        if (!service.value && name && name.value) { service.value = "own"; }  // a row written by hand
      }
      row.dataset.stdWord = rows.dataset.stdWord || "";
      service.addEventListener("change", function () {
        if (own) { own.hidden = service.value !== "own"; }
        if (service.value === "own") { if (name) { name.value = ""; name.focus(); } return; }
        var p = prices[service.value]; if (!p) { return; }
        var name = row.querySelector("input[name$=-name]"); if (name) { name.value = p.name; }
        if (p.price !== null) { row.querySelector(".price-input").value = p.price; }
        var std = row.querySelector(".std-input"); if (std) { std.value = p.standard ? p.standard : ""; }
        row.querySelector("input[name$=-is_included]").checked = p.included;
        var qty = row.querySelector(".qty-input"); if (!qty.value) { qty.value = 1; }
        summary(row);
        autosave();
      });
      // a treatment written by hand is saved once it has a name and a price
      [name, row.querySelector(".price-input")].forEach(function (input) {
        if (!input) { return; }
        input.addEventListener("change", function () {
          var price = row.querySelector(".price-input");
          if (service.value === "own" && name && name.value.trim() && price && price.value !== "") { autosave(); }
        });
      });
      row.addEventListener("input", function () { summary(row); });
      row.addEventListener("change", function () { summary(row); });
      summary(row);
      teeth(row);
      var remove = row.querySelector(".row-remove");  // a row not saved yet simply disappears
      if (remove) { remove.addEventListener("click", function () { row.remove(); number(); }); }
    }
    // opts.refreshPrices: back on this tab after adding a treatment to the price list (opened in another tab), the
    // new treatments appear in every row's list without reloading the page, so nothing typed here is lost.
    if (opts.refreshPrices) {
      document.addEventListener("visibilitychange", function () {
        if (document.visibilityState !== "visible") { return; }
        fetch(location.href, {credentials: "same-origin"}).then(function (r) { return r.ok ? r.text() : ""; }).then(function (html) {
          if (!html) { return; }
          var doc = new DOMParser().parseFromString(html, "text/html");
          var fresh = doc.getElementById("price-data"), tpl = doc.getElementById("row-template");
          if (!fresh || !tpl) { return; }
          var data = JSON.parse(fresh.textContent);
          Object.keys(data).forEach(function (k) { prices[k] = data[k]; });
          document.getElementById("row-template").innerHTML = tpl.innerHTML;
          var freshSelect = tpl.content.querySelector("select[name$=-service]");
          if (!freshSelect) { return; }
          rows.querySelectorAll("select[name$=-service]").forEach(function (select) {
            var own = select.querySelector('option[value="own"]');
            Array.prototype.forEach.call(freshSelect.options, function (o) {
              if (o.value && !select.querySelector('option[value="' + o.value + '"]')) {
                select.insertBefore(o.cloneNode(true), own);
              }
            });
          });
        }).catch(function () { /* offline: the list stays as it was */ });
      });
    }
    function number() { rows.querySelectorAll(".row-no").forEach(function (el, i) { el.textContent = (opts.rowLabel || "") + " " + (i + 1); }); }
    function add(focus) {
      var html = document.getElementById("row-template").innerHTML.replace(/__prefix__/g, total.value);
      rows.insertAdjacentHTML("beforeend", html);
      total.value = Number(total.value) + 1;
      var row = rows.lastElementChild; setup(row); number();
      if (focus) { row.querySelector("select").focus(); }
    }
    rows.querySelectorAll(".qb-row").forEach(setup);
    number();
    if (opts.startWithOne && !rows.querySelector(".qb-row")) { add(false); }
    document.getElementById("add-row").addEventListener("click", function () { add(true); });
  };
})();
