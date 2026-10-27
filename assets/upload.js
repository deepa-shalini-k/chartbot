// Streams the chosen CSV to /upload as a raw body so the browser can report real transfer progress.
// State changes are pushed into Dash with set_props; the server callbacks take over once the session store is set.
// Looks are in assets/custom.css: this file only switches classes, so it never writes a colour.
(function () {
  "use strict";

  function el(id) { return document.getElementById(id); }
  function setProps(id, props) { window.dash_clientside.set_props(id, props); }

  var lastPaint = 0;

  function icon(name) {
    return { namespace: "dash_iconify", type: "DashIconify", props: { icon: name, width: 16, height: 16 } };
  }

  // percent === null hides the bar; kind is "busy", "reading" or "error"
  function status(text, percent, kind) {
    var line = "cb-status-line" + (text ? "" : " is-hidden") + (kind === "error" ? " is-error" : "");
    var children = text ? (kind === "error" ? [icon("tabler:alert-circle"), text] : text) : "";
    setProps("upload-status", { children: children, className: line });
    var visible = percent !== null && percent !== undefined;
    setProps("upload-progress", {
      value: visible ? percent : 0,
      animated: kind === "reading",
      striped: kind === "reading",
      className: "cb-progress" + (visible ? " is-visible" : "") + (kind === "reading" ? " is-reading" : ""),
    });
  }

  function busy(isBusy) {
    setProps("upload-button", { disabled: isBusy });
    setProps("upload-replace", { disabled: isBusy });
  }

  function upload(file, input) {
    var config = el("upload-config");
    var maxMb = config ? parseFloat(config.getAttribute("data-max-mb")) : 100;

    if (!/\.csv$/i.test(file.name)) {
      status("Only CSV files are supported.", null, "error");
      input.value = "";
      return;
    }
    if (file.size > maxMb * 1024 * 1024) {
      status("That file is larger than " + maxMb + " MB.", null, "error");
      input.value = "";
      return;
    }

    busy(true);
    status("Uploading 0%", 0, "busy");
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
      status("Uploading " + percent + "%", percent, "busy");
    };
    // Bytes are across; the server now converts to Parquet and profiles the data
    xhr.upload.onload = function () { status("Reading your data…", 100, "reading"); };

    xhr.onload = function () {
      busy(false);
      input.value = "";
      var body = {};
      try { body = JSON.parse(xhr.responseText); } catch (e) { /* non-JSON error page */ }
      if (xhr.status === 200 && body.session_id) {
        status("", null, "busy");
        setProps("session-store", { data: body });
      } else {
        status(body.error || "The file could not be uploaded. Please try again.", null, "error");
      }
    };
    xhr.onerror = function () {
      busy(false);
      input.value = "";
      status("The upload failed. Check your connection and try again.", null, "error");
    };
    xhr.send(file);
  }

  // dash.html has no file input, so the picker is created on demand. Both the first "Choose file" button and the
  // "replace" part of the attached-file pill open it.
  document.addEventListener("click", function (event) {
    var button = event.target.closest && event.target.closest("#upload-button, #upload-replace");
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
