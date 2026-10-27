// Enter in the prompt box presses Visualise; Shift+Enter keeps its normal job of inserting a new line.
// It clicks the real button, so the existing n_clicks callback and the timing listener in summary.js work unchanged.
(function () {
  "use strict";

  var lastSubmit = 0;

  document.addEventListener("keydown", function (event) {
    var target = event.target;
    if (!target || target.id !== "prompt-textarea") { return; }
    if (event.key !== "Enter") { return; }
    // Shift+Enter is a newline; Ctrl, Alt and Meta combinations belong to the browser or the system
    if (event.shiftKey || event.ctrlKey || event.altKey || event.metaKey) { return; }
    // Enter that confirms an IME candidate (Japanese, Chinese, Korean...) is not a send
    if (event.isComposing || event.keyCode === 229) { return; }

    var button = document.getElementById("submit-button");
    // No file, empty prompt or a run in flight: the button is disabled (or loading), so Enter does nothing special
    if (!button || button.disabled || button.hasAttribute("data-disabled") || button.hasAttribute("data-loading")) { return; }

    event.preventDefault();  // no stray newline in the prompt that is being sent
    var now = Date.now();
    if (now - lastSubmit < 1000) { return; }  // a held or double-tapped Enter starts one run only
    lastSubmit = now;
    button.click();
  });
})();
