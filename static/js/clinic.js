/* Klinika "new patient" page: picking a treatment from the price list fills its price (lek with the rate in Settings),
   the tooth picker fills the teeth, each row shows "2 × 15.000 Lek = 30.000 Lek", the total adds up, and "paid now"
   follows the total until someone types in it. */
(function () {
  var form = document.getElementById("k-form");
  if (!form) { return; }
  var data = JSON.parse(document.getElementById("service-data").textContent);
  var rate = Number(form.dataset.rate) || 0;
  var byName = {};
  Object.keys(data).forEach(function (id) { byName[data[id].name.trim().toLowerCase()] = id; });
  var rows = document.getElementById("k-rows"), tpl = document.getElementById("k-row-tpl");
  var currency = form.querySelector("[name=currency]"), paid = form.querySelector("[name=paid]");
  var totalOut = document.getElementById("k-total");
  var paidTouched = paid.value !== "";

  function number(v) { return Number(String(v || "").replace(/\s/g, "").replace(",", ".")) || 0; }
  function money(n) {
    var lek = currency.value === "ALL";
    var text = n.toLocaleString("de-DE", {minimumFractionDigits: lek || n % 1 === 0 ? 0 : 2, maximumFractionDigits: lek ? 0 : 2});
    return lek ? text + " Lek" : "€ " + text;
  }
  function count(row) { var t = row.querySelector(".teeth-input").value.match(/\b\d\d\b/g); return t ? t.length : 1; }
  function listPrice(id) {
    var eur = number(data[id].eur);
    if (currency.value === "EUR") { return eur; }
    return rate ? Math.round(eur * rate) : null;
  }

  function update() {
    var total = 0;
    rows.querySelectorAll(".k-row").forEach(function (row) {
      var price = number(row.querySelector(".price-input").value), qty = count(row), sum = row.querySelector(".k-sum");
      var line = price * qty; total += line;
      sum.textContent = price ? (qty > 1 ? qty + " × " + money(price) + " = " : "") + money(line) : "";
    });
    totalOut.textContent = money(total);
    if (!paidTouched) { paid.value = total ? String(Math.round(total * 100) / 100) : ""; }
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
    row.querySelector(".teeth-grid").addEventListener("click", function () { setTimeout(update, 0); });
    row.querySelector(".k-remove").addEventListener("click", function () {
      if (rows.querySelectorAll(".k-row").length > 1) { row.remove(); } else {
        row.querySelectorAll("input").forEach(function (i) { i.value = ""; });
      }
      update();
    });
    pick(row, false);
  }

  rows.querySelectorAll(".k-row").forEach(setup);
  document.getElementById("k-add-row").addEventListener("click", function () {
    rows.appendChild(tpl.content.cloneNode(true));
    var row = rows.lastElementChild; setup(row); row.querySelector("[name=row_name]").focus();
  });
  paid.addEventListener("input", function () { paidTouched = paid.value !== ""; });
  currency.addEventListener("change", function () {  // prices filled from the price list follow the currency
    rows.querySelectorAll(".k-row").forEach(function (row) {
      var price = row.querySelector(".price-input"), id = row.querySelector("[name=row_service]").value;
      if (id && price.dataset.auto === "1") { var p = listPrice(id); price.value = p === null ? "" : p; }
    });
    update();
  });
  form.addEventListener("submit", function () { form.querySelector(".k-save-btn").disabled = true; });  // no double receipts
  update();
})();
