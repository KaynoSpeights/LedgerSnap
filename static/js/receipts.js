document.addEventListener("DOMContentLoaded", function () {
  var input = document.getElementById("receiptFile");
  var name = document.getElementById("fileName");
  var form = document.getElementById("receiptUpload");
  var button = document.getElementById("uploadButton");
  if (!input || !name || !form) return;
  input.addEventListener("change", function () {
    if (input.files && input.files[0]) name.textContent = input.files[0].name;
  });
  form.addEventListener("submit", function () {
    if (!input.files || !input.files[0]) return;
    button.disabled = true;
    button.textContent = "Uploading securely…";
  });
  var dropzone = document.querySelector(".dropzone");
  if (dropzone) {
    ["dragenter", "dragover"].forEach(function (eventName) {
      dropzone.addEventListener(eventName, function (event) { event.preventDefault(); dropzone.classList.add("dragging"); });
    });
    ["dragleave", "drop"].forEach(function (eventName) {
      dropzone.addEventListener(eventName, function (event) {
        event.preventDefault(); dropzone.classList.remove("dragging");
        if (event.dataTransfer && event.dataTransfer.files.length) {
          input.files = event.dataTransfer.files;
          input.dispatchEvent(new Event("change"));
        }
      });
    });
  }
});
