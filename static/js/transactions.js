document.addEventListener("DOMContentLoaded", function () {
  var voiceForm = document.getElementById("voiceForm");
  if (voiceForm) {
    var text = document.getElementById("voiceText");
    var status = document.getElementById("voiceStatus");
    var review = document.getElementById("voiceReview");
    var speechButton = document.getElementById("speechButton");
    var Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (speechButton) {
      if (!Recognition) {
        speechButton.addEventListener("click", function () { status.textContent = "Speech recognition is not available in this browser. Type your transaction instead."; });
      } else {
        speechButton.addEventListener("click", function () {
          var recognition = new Recognition();
          recognition.lang = navigator.language || "en-US";
          recognition.onstart = function () { status.textContent = "Listening…"; };
          recognition.onresult = function (event) { text.value = event.results[0][0].transcript; status.textContent = "Speech captured. Select Interpret to review."; };
          recognition.onerror = function () { status.textContent = "Could not capture speech. You can type instead."; };
          recognition.start();
        });
      }
    }
    voiceForm.addEventListener("submit", function (event) {
      event.preventDefault();
      status.textContent = "Interpreting…";
      var payload = new URLSearchParams();
      payload.set("text", text.value);
      fetch("/assistant/interpret", { method: "POST", headers: {
        "Content-Type": "application/x-www-form-urlencoded",
        "X-CSRFToken": document.querySelector('meta[name="csrf-token"]').content
      }, body: payload.toString() }).then(function (response) {
        return response.json().then(function (data) { if (!response.ok) throw new Error(data.error || "Interpretation failed."); return data; });
      }).then(function (data) {
        var fields = review.elements;
        fields.description.value = data.transaction.description || "";
        fields.kind.value = data.transaction.kind;
        fields.amount.value = data.transaction.amount;
        fields.category.value = data.transaction.category || "Other";
        review.classList.remove("hidden");
        status.textContent = "Review every field, then confirm to save.";
      }).catch(function (error) { status.textContent = error.message; });
    });
  }
  if (window.dailyReviewRows) {
    var body = document.getElementById("reviewBody");
    var total = document.getElementById("reviewTotal");
    var hidden = document.getElementById("reviewRows");
    var rows = window.dailyReviewRows;
    var totalTimer;
    var totalRequest = 0;
    var csrf = document.querySelector('meta[name="csrf-token"]').content;
    function updateTotal() {
      hidden.value = JSON.stringify(rows);
      total.textContent = "Recalculating total…";
      window.clearTimeout(totalTimer);
      totalTimer = window.setTimeout(function () {
        var requestId = ++totalRequest;
        var payload = new URLSearchParams();
        payload.set("rows", hidden.value);
        fetch(window.dailyTotalUrl, { method: "POST", headers: {
          "Content-Type": "application/x-www-form-urlencoded",
          "X-CSRFToken": csrf
        }, body: payload.toString() }).then(function (response) {
          return response.json().then(function (data) {
            if (!response.ok) throw new Error(data.error || "Could not recalculate total.");
            return data;
          });
        }).then(function (data) {
          if (requestId === totalRequest) total.textContent = "Net total: " + window.currency + " " + data.net_total;
        }).catch(function (error) {
          if (requestId === totalRequest) total.textContent = error.message;
        });
      }, 180);
    }
    function render() {
      body.innerHTML = "";
      rows.forEach(function (row, index) {
        var tr = document.createElement("tr");
        tr.innerHTML = '<td><input type="date" data-field="date"></td><td><input data-field="description" maxlength="240"></td><td><select data-field="kind"><option value="income">Income</option><option value="expense">Expense</option></select></td><td><input data-field="category" maxlength="80"></td><td><input type="number" min=".01" step=".01" data-field="amount"></td><td><button type="button" aria-label="Remove row">×</button></td>';
        tr.querySelectorAll("[data-field]").forEach(function (field) {
          field.value = row[field.dataset.field] || "";
          function updateField() {
            row[field.dataset.field] = field.value;
            hidden.value = JSON.stringify(rows);
            if (field.dataset.field === "kind" || field.dataset.field === "amount") updateTotal();
          }
          field.addEventListener("input", updateField);
          field.addEventListener("change", updateField);
        });
        tr.querySelector("button").addEventListener("click", function () { rows.splice(index, 1); render(); updateTotal(); });
        body.appendChild(tr);
      });
      hidden.value = JSON.stringify(rows);
    }
    render();
  }
});
