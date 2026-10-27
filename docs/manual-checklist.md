# Manual checklist (M5)

Run `python app.py`, open http://127.0.0.1:8050 and tick each item. Use any CSV with a category, a number and a date column.

**Upload**
- [ ] The prompt box and Visualise button are disabled before a file is attached.
- [ ] Choosing a non-CSV shows "Only CSV files are supported." and nothing else changes.
- [ ] Choosing a file over the limit shows the size message without uploading it.
- [ ] A valid CSV shows a progress bar and "Uploading n%", then "Reading your data", then the file name with row and column counts.
- [ ] The prompt box unlocks; "Explore Dataset" shows the first 500 rows.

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
- [ ] Typing a colour such as `#D55E00` in Colours applies it; clearing it restores the defaults.
- [ ] `red, green` in Colours draws exactly CSS red and green (no remapping); `rgb(0, 114, 178), orange` is read as two colours.
- [ ] A coloured scatter of 15 categories shows different marker symbols as well as colours; a line chart shows dashes; a bar or pie shows a grey Other with a note.
- [ ] Browser DevTools, Rendering, "Emulate vision deficiencies" (protanopia, deuteranopia, tritanopia): categories stay distinguishable and no chart looks rainbow or red-green.
- [ ] The JSON tab shows the whole spec; invalid JSON shows "The JSON is not valid".

**Export and reset**
- [ ] "Download chart (HTML)" opens as an interactive chart offline.
- [ ] "Download spec (JSON)" contains the current (edited) spec.
- [ ] "New Chart" clears everything and the prompt locks again.
- [ ] Waiting more than an hour (or deleting the session folder) and pressing Visualise says the upload expired.

**Gallery and footer**
- [ ] The Gallery tab is unchanged.
- [ ] The disclaimer says uploads are deleted automatically after one hour.
