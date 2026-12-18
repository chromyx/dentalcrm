/* Klinika → the visit (v2, 2026-12-12: work recorded now, priced later), made for quick use by a tired dentist:
   - a most-used treatment button (or a name typed from the price list) fills the row and opens the tooth chart; the
     price list's price shows only as a grey suggestion in the price box, never as a price (it is typed, or set later
     on "Calculate the total"); the quantity is the number of teeth unless typed;
   - the summary (and the save bar on a phone) shows patient, doctor, lines, the total of the priced rows so far and
     how many rows still have no price;
   - next-appointment buttons fill the date (10:00 unless a time is already there);
   - the doctor last picked on this computer is picked again. */
(function () {
  var form = document.getElementById("k-form");
  if (!form) { return; }
  var data = JSON.parse(document.getElementById("service-data").textContent);
  var rate = Number(form.dataset.rate) || 0;
  var byName = {};
  Object.keys(data).forEach(function (id) { byName[data[id].name.trim().toLowerCase()] = id; });
  var rows = document.getElementById("k-rows"), tpl = document.getElementById("k-row-tpl");
  var nextAt = form.querySelector("[name=next_at]");
  var $ = function (id) { return document.getElementById(id); };

  function currency() { var c = form.querySelector("[name=currency]:checked"); return c ? c.value : "ALL"; }
  function number(v) {  // "10.000" is ten thousand, like apps/core/money.plain_amount
    var t = String(v || "").replace(/\s/g, "");
    if (/^\d{1,3}(\.\d{3})+(,\d{1,2})?$/.test(t)) t = t.replace(/\./g, "");
    else if (/^\d{1,3}(,\d{3})+(\.\d{1,2})?$/.test(t)) t = t.replace(/,/g, "");
    return Number(t.replace(",", ".")) || 0;
  }
  function money(n) {
    var lek = currency() === "ALL";
    var text = n.toLocaleString("de-DE", {minimumFractionDigits: lek || n % 1 === 0 ? 0 : 2, maximumFractionDigits: lek ? 0 : 2});
    return lek ? text + " Lek" : "€ " + text;
  }
  function teethCount(row) { var t = row.querySelector(".teeth-input").value.match(/\b\d\d\b/g); return t ? t.length : 1; }
  function count(row) { return Math.floor(number(row.querySelector(".qty-input").value)) || teethCount(row); }  // typed wins
  function listPrice(id) {
    var eur = number(data[id].eur);
    if (currency() === "EUR") { return eur; }
    if (data[id].lek !== "") { return number(data[id].lek); }  // the local price list in lek
    return rate ? Math.round(eur * rate / 100) * 100 : null;  // lek prices end in 00
  }
  function pad(n) { return (n < 10 ? "0" : "") + n; }
  function isoDay(d) { return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()); }

  function line(name, detail, amount) {  // one line of the summary: name (and teeth) left, amount right
    var li = document.createElement("li"), what = document.createElement("span"), sum = document.createElement("span");
    what.className = "k-line-name"; what.textContent = name;
    if (detail) { var small = document.createElement("small"); small.textContent = detail; what.appendChild(small); }
    sum.className = "k-line-sum"; sum.textContent = amount;
    li.appendChild(what); li.appendChild(sum);
    $("k-sum-lines").appendChild(li);
  }

  function update() {
    var total = 0, unpriced = 0;
    $("k-sum-lines").textContent = "";
    rows.querySelectorAll(".k-row").forEach(function (row) {
      var box = row.querySelector(".price-input"), typed = box.value.trim() !== "";
      var price = number(box.value), qty = count(row), sum = row.querySelector(".k-sum");
      var name = row.querySelector("[name=row_name]").value.trim(), teeth = row.querySelector(".teeth-input").value.trim();
      var amount = price * qty;
      row.querySelector(".qty-input").placeholder = teethCount(row);
      sum.textContent = typed ? (qty > 1 ? qty + " × " + money(price) + " = " : "") + money(amount) : "";
      if (!name) { return; }
      if (typed) { total += amount; } else { unpriced += 1; }
      line((qty > 1 ? qty + " × " : "") + name, teeth, typed ? money(amount) : "—");
    });
    total = Math.round(total * 100) / 100;
    var grand = $("k-total"), display = money(total);
    if (grand.textContent !== display) {
      grand.textContent = display;
      if (grand.animate && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
        grand.animate([{transform:"translateY(3px)",color:"#85515b"},{transform:"translateY(0)",color:"#0f1d2e"}],
                      {duration:240,easing:"ease-out"});
      }
    }
    $("k-save-total").textContent = money(total);
    $("k-unpriced").textContent = unpriced;
    form.classList.toggle("k-owing", unpriced > 0);
    var doc = form.querySelector("[name=doctor]:checked");
    $("k-sum-doctor").textContent = doc ? doc.parentNode.textContent.trim() : "";
  }

  function pick(row) {  // the price list's price as a suggestion only
    var name = row.querySelector("[name=row_name]"), hidden = row.querySelector("[name=row_service]");
    var id = byName[name.value.trim().toLowerCase()] || "", p = id ? listPrice(id) : null;
    hidden.value = id;
    row.querySelector(".price-input").placeholder = p === null ? "" : p;
  }

  function setup(row) {
    window.ddcTeeth(row);
    row.querySelector("[name=row_name]").addEventListener("input", function () { pick(row); update(); });
    row.querySelector(".price-input").addEventListener("input", update);
    row.querySelector(".teeth-input").addEventListener("input", update);
    row.querySelector(".qty-input").addEventListener("input", update);
    row.querySelector(".teeth-grid").addEventListener("click", function () { setTimeout(update, 0); });
    row.querySelector(".k-remove").addEventListener("click", function () {
      if (rows.querySelectorAll(".k-row").length > 1) { row.remove(); } else {
        row.querySelectorAll("input").forEach(function (i) { i.value = ""; });
      }
      update();
    });
    pick(row);
  }

  function addRow() {
    rows.appendChild(tpl.content.cloneNode(true));
    var row = rows.lastElementChild; setup(row); return row;
  }

  rows.querySelectorAll(".k-row").forEach(setup);
  $("k-add-row").addEventListener("click", function () { addRow().querySelector("[name=row_name]").focus(); });

  document.querySelectorAll("[data-service]").forEach(function (chip) {  // one tap: the treatment, then the teeth
    chip.addEventListener("click", function () {
      var row = Array.prototype.find.call(rows.querySelectorAll(".k-row"), function (r) {
        return !r.querySelector("[name=row_name]").value.trim();
      }) || addRow();
      row.querySelector("[name=row_name]").value = data[chip.dataset.service].name;
      pick(row);
      var grid = row.querySelector(".teeth-grid");
      if (grid.hidden) { row.querySelector(".teeth-toggle").click(); }
      update();
      row.scrollIntoView({block: "nearest", behavior: "smooth"});
    });
  });

  document.querySelectorAll("[data-days]").forEach(function (chip) {
    chip.addEventListener("click", function () {
      var d = new Date(); d.setDate(d.getDate() + Number(chip.dataset.days));
      var time = nextAt.value.length >= 16 ? nextAt.value.slice(11, 16) : "10:00";
      nextAt.value = isoDay(d) + "T" + time;
      nextAt.focus();
    });
  });

  form.querySelectorAll("[name=currency]").forEach(function (radio) {
    radio.addEventListener("change", function () {
      // a price typed in the other currency is never reread as this one: clear it, the suggestion follows
      rows.querySelectorAll(".k-row").forEach(function (row) { row.querySelector(".price-input").value = ""; pick(row); });
      update();
    });
  });

  var doctors = form.querySelectorAll("[name=doctor]");
  try {
    var saved = localStorage.getItem("k-doctor");
    if (saved && !form.querySelector("[name=doctor]:checked")) {
      doctors.forEach(function (r) { if (r.value === saved) { r.checked = true; } });
    }
  } catch (e) { /* private mode: nothing remembered */ }
  doctors.forEach(function (r) {
    r.addEventListener("change", function () { try { localStorage.setItem("k-doctor", r.value); } catch (e) { /* ignore */ } update(); });
  });

  form.addEventListener("submit", function (e) {  // no double saves
    if (e.submitter && e.submitter.name) {  // a disabled button is not sent: keep which one was pressed
      var keep = document.createElement("input");
      keep.type = "hidden"; keep.name = e.submitter.name; keep.value = e.submitter.value;
      form.appendChild(keep);
    }
    form.querySelectorAll(".k-save-btn").forEach(function (b) { b.disabled = true; });
  });
  update();
})();
