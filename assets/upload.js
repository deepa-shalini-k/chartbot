// Streams the chosen CSV to /upload as a raw body so the browser can report real transfer progress.
// State changes are pushed into Dash with set_props; the server callbacks take over once the session store is set.
(function () {
  "use strict";

  function el(id) { return document.getElementById(id); }
  function setProps(id, props) { window.dash_clientside.set_props(id, props); }

  var lastPaint = 0;

  function status(text, percent, isError) {
    setProps("upload-status", {
      children: text || "",
      style: { fontSize: "12px", marginTop: "8px", color: isError ? "#B42318" : "#475467", display: text ? "block" : "none" },
    });
    setProps("upload-progress-bar", { style: { width: (percent || 0) + "%", height: "100%", background: "#2563EB", borderRadius: "999px", transition: "width .12s linear" } });
    setProps("upload-progress", { style: { display: percent === null || percent === undefined ? "none" : "block", height: "6px", background: "#E4E7EC", borderRadius: "999px", marginTop: "8px", maxWidth: "320px", overflow: "hidden" } });
  }

  function busy(isBusy) {
    setProps("upload-button", { disabled: isBusy });
  }

  function upload(file, input) {
    var config = el("upload-config");
    var maxMb = config ? parseFloat(config.getAttribute("data-max-mb")) : 100;

    if (!/\.csv$/i.test(file.name)) {
      status("Only CSV files are supported.", null, true);
      input.value = "";
      return;
    }
    if (file.size > maxMb * 1024 * 1024) {
      status("That file is larger than " + maxMb + " MB.", null, true);
      input.value = "";
      return;
    }

    busy(true);
    status("Uploading 0%", 0, false);
    var xhr = new XMLHttpRequest();
    xhr.open("POST", "/upload");
    xhr.setRequestHeader("X-Filename", encodeURIComponent(file.name));
    xhr.setRequestHeader("Content-Type", "text/csv");

    xhr.upload.onprogress = function (event) {
      if (!event.lengthComputable) { return; }
      var now = Date.now();
      if (now - lastPaint < 100) { return; }
      lastPaint = now;
      var percent = Math.round((event.loaded / event.total) * 100);
      status("Uploading " + percent + "%", percent, false);
    };
    // Bytes are across; the server now converts to Parquet and profiles the data
    xhr.upload.onload = function () { status("Reading your data", 100, false); };

    xhr.onload = function () {
      busy(false);
      input.value = "";
      var body = {};
      try { body = JSON.parse(xhr.responseText); } catch (e) { /* non-JSON error page */ }
      if (xhr.status === 200 && body.session_id) {
        status("", null, false);
        setProps("session-store", { data: body });
      } else {
        status(body.error || "The file could not be uploaded. Please try again.", null, true);
      }
    };
    xhr.onerror = function () {
      busy(false);
      input.value = "";
      status("The upload failed. Check your connection and try again.", null, true);
    };
    xhr.send(file);
  }

  // dash.html has no file input, so the picker is created on demand
  document.addEventListener("click", function (event) {
    var button = event.target.closest && event.target.closest("#upload-button");
    if (!button || button.disabled) { return; }
    var input = document.createElement("input");
    input.type = "file";
    input.accept = ".csv,text/csv";
    input.style.display = "none";
    input.addEventListener("change", function () {
      if (input.files && input.files.length) { upload(input.files[0], input); }
    });
    document.body.appendChild(input);
    input.click();
  });
})();
