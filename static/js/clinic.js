/* Klinika "new patient" page, made for quick use by a tired dentist:
   - a most-used treatment button (or the name typed from the price list) fills the row, its price (the lek price of the
     price list, else the euro price × the rate in Settings) and opens the tooth chart; the quantity is the number of
     teeth unless typed (8 fillings without tooth numbers); each row shows "2 × 15.000 Lek = 30.000 Lek";
   - the summary (and the save bar on a phone) shows patient, doctor, lines, total, paid and what is still owed;
   - "paid now" follows the total until someone types in it; All / Nothing set it in one tap; when they owe, the
     "pays the rest by" box appears, with a button for the next appointment's day;
   - next-appointment buttons fill the date (10:00 unless a time is already there);
   - the doctor last picked on this computer is picked again;
   - other costs (taxi, food, hotel…) are added to the total; a lower "final total" shows the difference as a discount. */
(function () {
  var form = document.getElementById("k-form");
  if (!form) { return; }
  var data = JSON.parse(document.getElementById("service-data").textContent);
  var rate = Number(form.dataset.rate) || 0;
  var byName = {};
  Object.keys(data).forEach(function (id) { byName[data[id].name.trim().toLowerCase()] = id; });
  var rows = document.getElementById("k-rows"), tpl = document.getElementById("k-row-tpl");
  var extras = document.getElementById("k-extras"), extraTpl = document.getElementById("k-extra-tpl");
  var finalTotal = form.querySelector("[name=final_total]");
  var paid = form.querySelector("[name=paid]"), payBy = form.querySelector("[name=pay_by]");
  var nextAt = form.querySelector("[name=next_at]");
  var paidTouched = paid.value !== "";
  var $ = function (id) { return document.getElementById(id); };

  function currency() { var c = form.querySelector("[name=currency]:checked"); return c ? c.value : "ALL"; }
  function number(v) { return Number(String(v || "").replace(/\s/g, "").replace(",", ".")) || 0; }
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

  function line(name, detail, amount) {  // one line of the receipt panel: name (and teeth) left, amount right
    var li = document.createElement("li"), what = document.createElement("span"), sum = document.createElement("span");
    what.className = "k-line-name"; what.textContent = name;
    if (detail) { var small = document.createElement("small"); small.textContent = detail; what.appendChild(small); }
    sum.className = "k-line-sum"; sum.textContent = amount;
    li.appendChild(what); li.appendChild(sum);
    $("k-sum-lines").appendChild(li);
  }

  function update() {
    var total = 0;
    $("k-sum-lines").textContent = "";
    rows.querySelectorAll(".k-row").forEach(function (row) {
      var price = number(row.querySelector(".price-input").value), qty = count(row), sum = row.querySelector(".k-sum");
      var name = row.querySelector("[name=row_name]").value.trim(), teeth = row.querySelector(".teeth-input").value.trim();
      var amount = price * qty; total += amount;
      row.querySelector(".qty-input").placeholder = teethCount(row);
      sum.textContent = price ? (qty > 1 ? qty + " × " + money(price) + " = " : "") + money(amount) : "";
      if (name) { line((qty > 1 ? qty + " × " : "") + name, teeth, price ? money(amount) : ""); }
    });
    extras.querySelectorAll(".k-extra").forEach(function (row) {
      var name = row.querySelector("[name=extra_name]").value.trim(), price = number(row.querySelector("[name=extra_price]").value);
      total += price;
      if (name || price) { line(name, "", money(price)); }
    });
    total = Math.round(total * 100) / 100;  // cents, so 0.10 + 0.20 is 0.30
    var sub = total, wanted = number(finalTotal.value), typed = finalTotal.value.trim() !== "" && wanted >= 0;
    var discount = typed ? Math.round((sub - wanted) * 100) / 100 : 0;
    if (typed && discount >= 0) { total = wanted; } else { discount = 0; }
    form.classList.toggle("k-discounted", discount > 0);
    $("k-sum-sub").textContent = money(sub);
    $("k-sum-disc").textContent = "−" + money(discount);
    $("k-discount").textContent = discount > 0 ? "−" + money(discount) : (typed && wanted > sub ? "> " + money(sub) : "");
    if (!paidTouched) { paid.value = total ? String(Math.round(total * 100) / 100) : ""; }
    var owes = Math.max(Math.round((total - number(paid.value)) * 100) / 100, 0);
    $("k-total").textContent = money(total);
    $("k-save-total").textContent = money(total);
    $("k-sum-paid").textContent = money(number(paid.value));
    $("k-sum-owes").textContent = money(owes);
    form.classList.toggle("k-owing", owes > 0);
    $("k-owes").hidden = !(owes > 0);
    $("k-owes-amount").textContent = money(owes);
    var first = form.querySelector("[name=first_name]"), last = form.querySelector("[name=last_name]");
    if (first) { $("k-sum-who").textContent = ((first.value + " " + (last ? last.value : "")).trim()) || "—"; }
    var doc = form.querySelector("[name=doctor]:checked");
    $("k-sum-doctor").textContent = doc ? doc.parentNode.textContent.trim() : "";
  }

  function pick(row, fromTyping) {
    var name = row.querySelector("[name=row_name]"), hidden = row.querySelector("[name=row_service]");
    var price = row.querySelector(".price-input");
    var id = byName[name.value.trim().toLowerCase()] || "";
    hidden.value = id;
    if (id && fromTyping) {
      var p = listPrice(id);
      if (p !== null && (price.value === "" || price.dataset.auto === "1")) { price.value = p; price.dataset.auto = "1"; }
    }
  }

  function setup(row) {
    window.ddcTeeth(row);
    row.querySelector("[name=row_name]").addEventListener("input", function () { pick(row, true); update(); });
    row.querySelector(".price-input").addEventListener("input", function () { this.dataset.auto = ""; update(); });
    row.querySelector(".teeth-input").addEventListener("input", update);
    row.querySelector(".qty-input").addEventListener("input", update);
    row.querySelector(".teeth-grid").addEventListener("click", function () { setTimeout(update, 0); });
    row.querySelector(".k-remove").addEventListener("click", function () {
      if (rows.querySelectorAll(".k-row").length > 1) { row.remove(); } else {
        row.querySelectorAll("input").forEach(function (i) { i.value = ""; });
      }
      update();
    });
    pick(row, false);
  }

  function addRow() {
    rows.appendChild(tpl.content.cloneNode(true));
    var row = rows.lastElementChild; setup(row); return row;
  }

  rows.querySelectorAll(".k-row").forEach(setup);

  function setupExtra(row) {
    row.querySelectorAll("input").forEach(function (i) { i.addEventListener("input", update); });
    row.querySelector(".k-remove").addEventListener("click", function () { row.remove(); update(); });
  }
  extras.querySelectorAll(".k-extra").forEach(setupExtra);
  document.querySelectorAll("[data-extra]").forEach(function (chip) {  // one tap: a "Taxi" line, the cursor on its price
    chip.addEventListener("click", function () {
      extras.appendChild(extraTpl.content.cloneNode(true));
      var row = extras.lastElementChild;
      row.querySelector("[name=extra_name]").value = chip.dataset.extra;
      setupExtra(row);
      row.querySelector("[name=extra_price]").focus();
      update();
    });
  });
  finalTotal.addEventListener("input", update);
  $("k-add-row").addEventListener("click", function () { addRow().querySelector("[name=row_name]").focus(); });

  document.querySelectorAll("[data-service]").forEach(function (chip) {  // one tap: the treatment, its price, the teeth
    chip.addEventListener("click", function () {
      var row = Array.prototype.find.call(rows.querySelectorAll(".k-row"), function (r) {
        return !r.querySelector("[name=row_name]").value.trim();
      }) || addRow();
      row.querySelector("[name=row_name]").value = data[chip.dataset.service].name;
      pick(row, true);
      var grid = row.querySelector(".teeth-grid");
      if (grid.hidden) { row.querySelector(".teeth-toggle").click(); }
      update();
      row.scrollIntoView({block: "nearest", behavior: "smooth"});
    });
  });

  paid.addEventListener("input", function () { paidTouched = paid.value !== ""; update(); });
  $("k-pay-all").addEventListener("click", function () { paidTouched = false; update(); });
  $("k-pay-none").addEventListener("click", function () { paidTouched = true; paid.value = "0"; update(); });
  $("k-pay-next").addEventListener("click", function () {
    if (nextAt.value) { payBy.value = nextAt.value.slice(0, 10); } else { nextAt.focus(); }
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
    radio.addEventListener("change", function () {  // prices filled from the price list follow the currency
      finalTotal.value = "";  // a final total typed in the other currency would be a wrong discount
      rows.querySelectorAll(".k-row").forEach(function (row) {
        var price = row.querySelector(".price-input"), id = row.querySelector("[name=row_service]").value;
        if (id && price.dataset.auto === "1") { var p = listPrice(id); price.value = p === null ? "" : p; }
      });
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
  ["first_name", "last_name"].forEach(function (n) { var i = form.querySelector("[name=" + n + "]"); if (i) { i.addEventListener("input", update); } });

  form.addEventListener("submit", function (e) {  // no double receipts
    if (e.submitter && e.submitter.name) {  // a disabled button is not sent: keep which one was pressed ("Ruaj dhe dil")
      var keep = document.createElement("input");
      keep.type = "hidden"; keep.name = e.submitter.name; keep.value = e.submitter.value;
      form.appendChild(keep);
    }
    form.querySelectorAll(".k-save-btn").forEach(function (b) { b.disabled = true; });
  });
  update();
})();
