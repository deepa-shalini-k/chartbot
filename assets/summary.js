// The "Done in 9.4 s · ..." line under the chart. Time runs from the click on Send (or a suggestion) until the new
// chart has been drawn; the server only supplies the token totals, through the usage store.
(function () {
  "use strict";

  var started = null;      // performance.now() at the click
  var dataAtClick = null;  // the chart's data array then, to tell the new chart from the old one

  function graph() { return document.querySelector("#chart-graph .js-plotly-plot"); }

  document.addEventListener("click", function (event) {
    var target = event.target && event.target.closest ? event.target.closest("#submit-button, [id*='suggestion']") : null;
    if (!target || target.disabled) { return; }
    started = performance.now();
    var gd = graph();
    dataAtClick = gd ? gd.data : null;
    window.dash_clientside.set_props("result-summary", { children: "" });
  }, true);

  function seconds(ms) {
    var tenths = Math.round(ms / 100);
    if (tenths < 600) { return (tenths / 10).toFixed(1) + " s"; }
    var total = Math.round(ms / 1000);
    var rest = total % 60;
    return Math.floor(total / 60) + ":" + (rest < 10 ? "0" : "") + rest;
  }

  function count(n, word) { return Number(n).toLocaleString("en-US") + " " + word + " tokens"; }

  // Resolves once the chart that came with this result is on screen (two animation frames after Plotly has drawn it)
  function drawn() {
    return new Promise(function (resolve) {
      var give_up = performance.now() + 15000;
      (function check() {
        var gd = graph();
        if ((gd && gd._fullLayout && gd.data && gd.data.length && gd.data !== dataAtClick) || performance.now() > give_up) {
          requestAnimationFrame(function () { requestAnimationFrame(resolve); });
        } else {
          requestAnimationFrame(check);
        }
      })();
    });
  }

  window.dash_clientside = window.dash_clientside || {};
  window.dash_clientside.chartbot = Object.assign(window.dash_clientside.chartbot || {}, {
    summary: function (usage) {
      if (!usage || started === null) { return window.dash_clientside.no_update; }
      var t0 = started;
      return drawn().then(function () {
        var parts = ["Done in " + seconds(performance.now() - t0)];
        if (usage.input_tokens !== undefined && usage.input_tokens !== null) {
          parts.push(count(usage.input_tokens, "input"), count(usage.output_tokens, "output"));
        }
        return parts.join(" · ");
      });
    },
  });
})();
