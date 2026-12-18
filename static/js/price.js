/* Klinika → Calculate the total (v2): a price per treatment or one agreed total, other costs (taxi, food, hotel…, only
   for preventiv patients), free; then "paid now" follows what is left until someone types in it, and "pays the rest
   by" appears when something is left. One button saves it all; with nothing paid now it says "payment later". The
   summary on the right repeats it all, like the receipt. The server checks everything again; this page only shows it. */
(function () {
  var form = document.getElementById("p-form");
  if (!form) { return; }
  var $ = function (id) { return document.getElementById(id); };
  var lek = form.dataset.currency === "ALL", already = Number(form.dataset.paid) || 0;
  var paid = form.querySelector("[name=paid]");
  var agreed = form.querySelector("[name=agreed_total]"), free = form.querySelector("[name=free]");
  var extras = $("k-extras"), extraTpl = $("k-extra-tpl");
  var paidTouched = paid.value !== "";

  function number(v) {  // "10.000" is ten thousand, like apps/core/money.plain_amount
    var t = String(v || "").replace(/\s/g, "");
    if (/^\d{1,3}(\.\d{3})+(,\d{1,2})?$/.test(t)) t = t.replace(/\./g, "");
    else if (/^\d{1,3}(,\d{3})+(\.\d{1,2})?$/.test(t)) t = t.replace(/,/g, "");
    return Number(t.replace(",", ".")) || 0;
  }
  function cents(n) { return Math.round(n * 100) / 100; }
  function money(n) {
    var text = n.toLocaleString("de-DE", {minimumFractionDigits: lek || n % 1 === 0 ? 0 : 2, maximumFractionDigits: lek ? 0 : 2});
    return lek ? text + " Lek" : "€ " + text;
  }
  function way() { var w = form.querySelector("[name=way]:checked"); return w ? w.value : "items"; }
  function line(name, detail, amount) {
    var li = document.createElement("li"), what = document.createElement("span"), sum = document.createElement("span");
    what.className = "k-line-name"; what.textContent = name;
    if (detail) { var small = document.createElement("small"); small.textContent = detail; what.appendChild(small); }
    sum.className = "k-line-sum"; sum.textContent = amount;
    li.appendChild(what); li.appendChild(sum);
    $("k-sum-lines").appendChild(li);
  }

  function update() {
    var total = 0, editing = !!agreed;
    $("k-sum-lines").textContent = "";
    if (editing) {
      $("p-items").hidden = way() !== "items";
      $("p-agreed").hidden = way() !== "agreed";
      if (way() === "items") {
        form.querySelectorAll("#p-items .price-input").forEach(function (box) {
          var typed = box.value.trim() !== "", amount = number(box.value) * Number(box.dataset.qty || 1);
          if (typed) { total += amount; }
          line(box.dataset.name, "", typed ? money(amount) : "—");
        });
      } else {
        total += number(agreed.value);
        line(document.querySelector("label[for=" + agreed.id + "]").textContent, "", money(number(agreed.value)));
      }
      if (extras) extras.querySelectorAll(".k-extra").forEach(function (row) {
        var name = row.querySelector("[name=extra_name]").value.trim(), price = number(row.querySelector("[name=extra_price]").value);
        total += price;
        if (name || price) { line(name, "", money(price)); }
      });
    }
    total = cents(total);
    if (free && free.checked) { total = 0; }
    if (!editing) { total = Number(form.dataset.total || 0); }
    var left = Math.max(cents(total - already), 0);
    if (!paidTouched) { paid.value = left ? String(left) : ""; }
    var owes = Math.max(cents(left - number(paid.value)), 0);
    var grand = $("k-total"), display = money(total);
    if (grand.textContent !== display) {
      grand.textContent = display;
      if (grand.animate && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
        grand.animate([{transform:"translateY(3px)",color:"#85515b"},{transform:"translateY(0)",color:"#0f1d2e"}],
                      {duration:240,easing:"ease-out"});
      }
    }
    var ready = !editing || (free && free.checked) || (way() === "agreed" ? agreed.value.trim() !== "" :
      Array.prototype.every.call(form.querySelectorAll("#p-items .price-input"), function (b) { return b.value.trim() !== ""; }));
    $("p-missing").hidden = ready;  // no price, no saving (owner, 2026-12-17); the server says the same
    form.querySelectorAll(".k-save-btn").forEach(function (b) { b.disabled = !ready; });
    form.querySelectorAll(".k-save-btn[data-later]").forEach(function (b) {  // one button: it says what it will do
      if (!b.dataset.now) { b.dataset.now = b.innerHTML; }
      var later = b.dataset.later && !(number(paid.value) > 0);
      if (later) { b.textContent = b.dataset.later; } else if (b.innerHTML !== b.dataset.now) { b.innerHTML = b.dataset.now; }
    });
    if ($("k-save-total")) { $("k-save-total").textContent = money(number(paid.value)); }
    $("k-sum-paid").textContent = money(cents(already + number(paid.value)));
    $("k-sum-owes").textContent = money(owes);
    form.classList.toggle("k-owing", owes > 0);
    $("k-owes").hidden = !(owes > 0);
    $("k-owes-amount").textContent = money(owes);
  }

  function setupExtra(row) {
    row.querySelectorAll("input").forEach(function (i) { i.addEventListener("input", update); });
    row.querySelector(".k-remove").addEventListener("click", function () { row.remove(); update(); });
  }
  if (extras) {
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
  }
  if ($("p-fill")) {
    $("p-fill").addEventListener("click", function () {  // the price list's prices, only where nothing is written
      form.querySelectorAll("#p-items .price-input").forEach(function (box) { if (!box.value && box.placeholder) { box.value = box.placeholder; } });
      update();
    });
  }
  form.querySelectorAll("input, select").forEach(function (i) { if (i !== paid) { i.addEventListener("input", update); i.addEventListener("change", update); } });
  paid.addEventListener("input", function () { paidTouched = paid.value !== ""; update(); });
  $("k-pay-all").addEventListener("click", function () { paidTouched = false; update(); });
  $("k-pay-none").addEventListener("click", function () { paidTouched = true; paid.value = "0"; update(); });
  form.addEventListener("submit", function (e) {  // no double payments
    if (e.submitter && e.submitter.name) {
      var keep = document.createElement("input");
      keep.type = "hidden"; keep.name = e.submitter.name; keep.value = e.submitter.value;
      form.appendChild(keep);
    }
    form.querySelectorAll(".k-save-btn").forEach(function (b) { b.disabled = true; });
  });
  update();
})();
