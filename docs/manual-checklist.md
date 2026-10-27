# Manual checklist (M5)

Run `python app.py`, open http://127.0.0.1:8050 and tick each item. Use any CSV with a category, a number and a date column.

**Upload**
- [ ] The prompt box and Visualise button are disabled before a file is attached.
- [ ] Choosing a non-CSV shows "Only CSV files are supported." and nothing else changes.
- [ ] Choosing a file over the limit shows the size message without uploading it.
- [ ] A valid CSV shows a thin progress bar along the bottom edge of the prompt card, with "Uploading n%" in the toolbar next to Visualise (never under the Choose file button), then "Reading your data…" with the bar turning terracotta, then "N rows · M columns".
- [ ] Wrong file type and too-large errors appear in the same toolbar slot, in the error colour with an icon.
- [ ] Once attached, Choose file becomes a pill with the file name and size; clicking the name opens the picker to replace the file, and the x removes the file and locks the prompt again.
- [ ] Before a file is attached the page shows the faint logo and "Attach a CSV to begin"; it disappears after attaching.
- [ ] The prompt box unlocks; "Explore Dataset" shows the first 500 rows, in the app's fonts and colours.

**Prompt and states**
- [ ] A simple chart request shows "Understanding your request" and then "Rendering" only (no "Preparing the data").
- [ ] A request needing a pivot or ratio shows "Preparing the data" before "Rendering".
- [ ] Visualise is locked while a run is in flight and unlocks afterwards.
- [ ] A question such as "What is the average of <column>?" shows a headline above the chart.
- [ ] A 40-category pie shows an "Adjusted for you" note and a donut with Other.
- [ ] A pie with thin slices (for example launches by mission status, where one status is under 1%) labels every slice outside the ring with a leader line that touches its slice; no label overlaps another or sits inside a slice, and there is no legend.
- [ ] The number in the donut hole equals the sum of the data (for a count, the number of rows; for 40 categories, the full total including Other) and its caption names what is counted ("Launches", "rows").
- [ ] A pie of an average (for example "average cost by status") shows labels but an empty hole.
- [ ] A pie with very long category names truncates them with an ellipsis, nothing is clipped at the left or right edge, and hovering a slice or its label shows the full name, value and percentage.
- [ ] A pie with a huge total (billions) or a tiny one (0.003) shows a short number that fits inside the hole.
- [ ] The text in the hole is centred on the ring, also after resizing the browser window.

**Enter to send** (verified by hand)
- [ ] With a file attached and a prompt typed, Enter starts the run and adds no new line to the box.
- [ ] Shift+Enter inserts a new line and does not send.
- [ ] Enter does nothing special while Visualise is disabled: no file attached (the box is locked), an empty prompt, or a run in progress. Holding Enter or pressing it twice quickly starts one run only.
- [ ] Ctrl+Enter, Alt+Enter and Cmd+Enter are not hijacked.
- [ ] With an IME (for example Japanese or Chinese input), Enter that confirms a candidate does not send.
- [ ] The hint "Enter to send · Shift+Enter for a new line" is visible under the toolbar.

**Running state**
- [ ] While a chart is generated: the toolbar shows a small loader and the stage text, Visualise shows its loading state and cannot be clicked, a skeleton holds the chart's place so the page does not jump, and the logo avatar pulses.
- [ ] With "prefers-reduced-motion" on, the avatar shows a static ring and nothing animates.
- [ ] A run error, or a missing upload, shows in the same toolbar slot with the error colour and icon, not as a stray line elsewhere.

**Declines**
- [ ] "What's the weather?" shows the off-topic message and up to three suggestions.
- [ ] Clicking a suggestion fills the prompt box and runs it, and it produces a chart.
- [ ] "Sales in <a value that does not exist>" explains that nothing was left to plot.
- [ ] Asking for two charts in one prompt is declined with the separate-prompts suggestion.

**Editor**
- [ ] "Edit chart" opens with the current chart type, title, colours and labels filled in.
- [ ] Changing a column picker and pressing Apply redraws instantly (no processing states).
- [ ] The pickers list only columns of the data after grouping (not the original columns).
- [ ] Changing the chart type to one that fits the data redraws; one that does not shows a red message and keeps the old chart.
- [ ] On a wide screen (1100 px and up) the edit panel sits beside the chart and stays in view while scrolling; on a narrow screen it is below the chart.
- [ ] Colours: each colour is a picker row with the Okabe-Ito swatches and an eye-dropper (where the browser has one). "Add colour" adds a row, the x removes a row, the other rows keep what was typed. With no rows the helper text says the colour-blind-friendly defaults are used.
- [ ] Asking for "orange bars" in the prompt, then opening the editor, shows `orange` in the picker (not rewritten to a hex code) until it is touched.
- [ ] Typing `notacolour` shows an inline error under the box; Apply refuses and the chart is unchanged.
- [ ] "Reset to defaults" puts the form (type, title, labels, columns, colours) back to the chart as drawn.
- [ ] "Colour scale" mode lists Plotly's continuous scales with search; choosing `Blues` and applying colours a numeric chart with it, and switching back to "Colours" works.
- [ ] Typing a colour such as `#D55E00` applies it; removing every row restores the defaults.
- [ ] `red` and `green` as two rows draw exactly CSS red and green (no remapping); `rgb(0, 114, 178)` is accepted as one colour.
- [ ] The Apply button shows a loading state while the chart rebuilds.
- [ ] At phone width the editor is usable: fields stack in one column and nothing is clipped.
- [ ] A coloured scatter of 15 categories shows different marker symbols as well as colours; a line chart shows dashes; a bar or pie shows a grey Other with a note.
- [ ] Browser DevTools, Rendering, "Emulate vision deficiencies" (protanopia, deuteranopia, tritanopia): categories stay distinguishable and no chart looks rainbow or red-green.
- [ ] The JSON tab shows the whole spec in a monospace font; typing invalid JSON shows "Invalid JSON: ..." under the box at once and disables Apply JSON.

**Reset**
- [ ] There are no "Download chart" or "Download spec" buttons anywhere; the chart toolbar's camera icon still saves a PNG.
- [ ] "New Chart" clears everything and the prompt locks again.
- [ ] Waiting more than an hour (or deleting the session folder) and pressing Visualise says the upload expired.

**Gallery and footer**
- [ ] The Gallery page shows cards in a grid (one column on a phone) with a hover lift; Tab reaches each card and shows a focus ring.
- [ ] The "How it works" icon in the header opens the drawer; it has no "Share or export" step.
- [ ] The browser tab shows the ChaRtBot icon and title; adding to a phone home screen uses the Apple touch icon.
- [ ] The logo appears in the header, as the avatar in the prompt box (with the ring while running), in the drawer title and on the Gallery page.
- [ ] Tab through the whole page: every control shows a visible focus ring, in a sensible order.
- [ ] The disclaimer says uploads are deleted automatically after one hour.
