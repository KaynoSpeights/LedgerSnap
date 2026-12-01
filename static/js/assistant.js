document.addEventListener("DOMContentLoaded", function () {
  var form = document.getElementById("chatForm");
  var messages = document.getElementById("chatMessages");
  if (messages) messages.scrollTop = messages.scrollHeight;
  document.querySelectorAll(".prompt-chips button").forEach(function (button) {
    button.addEventListener("click", function () {
      var field = form && form.querySelector("textarea");
      if (field) { field.value = button.textContent; field.focus(); }
    });
  });
  if (form) form.addEventListener("submit", function () {
    var button = form.querySelector("button");
    if (button) { button.disabled = true; button.textContent = "…"; }
  });
});
