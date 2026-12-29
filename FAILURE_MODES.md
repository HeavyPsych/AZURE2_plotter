# AZURE2 Plotter: failure modes

Each of these passed a casual check, so each is written down with its symptom, cause and fix.
Add new ones at the top, in the same form: symptom, cause, fix, and how the fix was checked.

- **Found by a search for bugs before the app became public** (2026-12-29): random clicks and typing in both browsers, odd input to every route, and an installation from nothing.
  Each fix was checked against the version before it.
  - *Started from the application menu, the app did not find its packages.* The README installs them into `.venv`, and `start.sh` looked only in a conda environment of one
    name and in the system's Python ("No module named uvicorn"). It looks in `.venv` first now (`test_the_environment_of_the_readme_is_found_from_the_menu`).
  - *Files to share named the home folder, and so the user.* Saved figures said `~`, but the layout in the zip, a downloaded layout and the settings of a spectrum had
    the full path. All say `~` now, and opening one gives the page the full path back (`test_no_file_that_leaves_the_app_names_the_home_folder`).
  - *Published levels: choosing from the list before the saved tables had come* threw an error, and nothing happened.
  - *LaTeX: a table was downloaded under the name of another one.* The name of the file followed the kind chosen last, not the one the text was made as.
  - *Silent failures.* **Copy** in LaTeX, and a name, labels or a removal in **Runs** that could not be saved, said nothing. They say it now.
  - *A second `_finite` in `server.py` took the place of the first*, and it did not look into tuples: `nan` there gave an error instead of an empty cell.
  - *A damaged `state/mcmc.json` was written over*, while the other lists are kept beside the new one. It is kept too now (`mcmc.json.damaged`).
  - *A website open in the same browser could add the example to the run list*: a request without a body needs no permission from the browser. Requests that
    change something are refused if they come from another website (`test_another_website_cannot_change_anything`).
- **Shading that fades turned from blue to lilac** (2026-12-29, found while it was built). In **Spectrum** a very wide level fades out now.
  - Symptom: the faint end of the shading was lilac, seen in the PNG.
  - Cause: it was drawn as twelve faint layers. Each one is rounded to whole steps of 255, and a blue channel that should lose half a step per layer loses none.
  - Fix: one image with its own opacity in every row. `test_the_shading_that_fades_keeps_its_colour` fails for the layers.
- **Background levels are not always above the data** (2026-12-29). "Above the last data point" finds those of ¹³N and p+¹¹B, and none in a ⁷Li+³He fit, where ten of them stand
  at 21.1 MeV with data up to 21.6. What gives them away is that they share one energy: three or more at the same one count as background now.
- **A test failed on Windows only, and not every time** (2026-12-29): it saved a deck right after a chain and expected the later date. The clock for files moves in steps of
  about 16 ms there, so both can have the same one. The test sets the date itself now. With that step imitated on Linux the tests pass.
- **The rays behind the About tab did not fit the two nuclei** (2026-12-28, seen by the user).
  - Symptom: when the nuclei met, the rays came out of the large one, about 60 px above the place where the two touched.
  - Cause: a moment, not a place. Rays and discs have the same centre to 0.5 px (measured in Chrome at four sizes of the window, in Firefox at two). But the rays came
    at the first touch, when there are still two nuclei side by side, and their common centre of mass then lies inside the large one.
  - Fix: the rays come 0.7 s later, when the two have become one ball about that centre. `test_the_rays_leave_one_round_nucleus_from_its_middle` fails for the old version.
    The old test asked for the wrong moment: "within a tenth of a second of the first touch".
  - Trap: measured over the whole window, the rays seemed to meet 11 to 16 px beside the centre. The window cuts them unevenly; in a circle about the centre the error is gone.
- **Resonance markers were switched on and nothing appeared** (2026-12-28), in the 3D views, the heat map and the slider: the panel editor offers them for
  every view, and only 2D panels drew them. Now all do (`tests/test_markers3d.py`). Three things went wrong on the way, none of them with a message:
  - *Lines over the surface that are in the figure and cannot be seen.* Plotly draws a half-transparent 3D line apart from the solid surface, and it loses against
    it. They are solid now, and 0.4% of the vertical axis above the surface. Dashes fall apart into dots there, so they are unbroken too.
  - *An energy axis from -40 to 80 MeV on the heat map.* The band of a level that is 45 MeV wide widens an automatic axis. With markers the axis is fixed first.
  - *Labels that vanish.* plotly.js hides a note in 3D that is not inside the axes, also when only rounding puts it outside, and wants the logarithm of
    its height on a log axis.
- **A click on a J^π in the legend hid nothing** (2026-12-28, found while it was built). Lines, bands and labels of the markers are shapes and notes for Plotly, and a legend
  entry switches curves only. The page and the saved HTML now carry the click over by name (`web/src/marks.js`, `MARKS_JS`), checked by a real click in Firefox
  and Chrome.
- **Two spins with one colour** (2026-12-28, found on a ¹⁶O deck that goes up to 8⁺, before anyone used it): seven colours a parity began again at J = 7, so 7⁻ looked like 0⁺.
  There are nine now, up to J = 8.
- **The report said "Nothing was found wrong" of a fit with χ²/N = 14 and levels far above the Wigner limit** (2026-12-28). "To check" compared only the deck with
  the output. It now also says levels above the limit, data sets where one point has most of χ², and those whose scale is off. In AZURE2's own ¹³N example
  a single point has nearly all of χ² of one data set, which no table had shown. The sum of Γ/Γ_W over the channels of a level, which the
  report used, can be above 1 with every channel below its limit: it is the largest single channel now.
- **A second review of the whole app found 15 faults that no test had seen** (2026-12-28). Each has a test in `tests/test_second_review.py`
  that fails for the old version, except where it says otherwise.
  - *Another level under the chosen name.* Level schemes and resonance lines kept their levels by number. A deck that gained or lost a level moved
    them to its neighbour. Now each choice also keeps J^π and energy, and a level that is gone is said.
  - *A saved figure was overwritten.* **New** kept the name of the old figure, and **Save** wrote over it without a question. Two tabs of the
    browser shared one figure, and the last one won. Now a new figure has a free name, Save asks, and each tab has its own (seen in both browsers).
  - *A data set with the points of another one.* A segment that selects no point writes nothing, and the next blocks slid up by one. Now the limits
    of the segment are held against the data file.
  - *Points missing from a fit, and nobody knew.* In a ¹⁶O deck 322 of 1485 points of one file lie up to 0.0003° outside limits that were rounded
    to three decimals. AZURE2 leaves them out in silence. Results and the report now say it.
  - *Files of two runs taken for one.* AZURE2 stopped in the middle leaves new files beside old ones. More than an hour apart is now said.
  - *A cut file read as whole:* `parameters.out` and `chiSquared.out` while AZURE2 writes them.
  - *E_x with the threshold of another channel,* when two entrance channels were in one panel.
  - *A label that says the wrong quantity:* a typed "σ (mb)" stayed when the panel changed to the S-factor.
  - *The run list lost.* A damaged `runs.json` was read as empty, and the next change wrote that. It is now kept beside the new one, and said.
  - *Results that stayed old.* Levels and Compare were read once, and a new fit did not change them (looked at in the browser, no test).
  - *An angle that nobody measured.* A file with one c.m. angle needs wide lab limits, and the data set was named after their middle.
  - Smaller ones: total capture was called R-1, an empty or a wide table of data sets gave the log of LaTeX or useless advice, a list did not show
    that it goes on, and long numbers beside a colour bar pushed its title out.
- **A calculated curve can have the energy resolution of another data set** (2026-12-28, found while checking the distributions; not a fault of the app).
  - Symptom: in ¹⁶O the curve at 180° does not follow from those at 173 and 177° near narrow resonances (19% at E_lab = 4.23 MeV). Elsewhere it does,
    to 0.02% in the middle case.
  - Cause: `<targetInt>` in the deck names segments by number. Without data AZURE2 gives the resolution of data segment 33 to test segment 33.
  - Fix: none in the app, which draws what AZURE2 wrote. In the deck, keep in mind that both kinds of segment share the numbers.

- **Parts of the 3D surface were cut away, and peaks in it were cut down** (2026-12-28, seen by the user).
  - Symptom: a white strip across the p₀ surface of p + ¹¹B at 20.0 to 20.1 MeV and a hole at 18.5 MeV; in ¹⁶O holes at the edges, peaks a third too
    low, and between two far angles values several times too high. The curves drawn on the surface were right. No warning.
  - Cause: (a) an angle was left out wherever two of its points were more than 4 times its usual step apart. One measures many points on a resonance and
    few beside it, so ordinary steps were taken for gaps, and at the edge the whole surface ended at the next angle, 50° away. (b) The other limit, 1%
    of the energy range, was that of the part shown, so zooming in cut more. (c) An angle without a point on a peak pulled the surface down to a straight
    line, and two data sets at nearly the same angle were averaged, also if one of them had no point there. (d) 300 energies, whatever the points were.
  - Fix: a gap is more than a tenth of the energy range of the channel (`GAP`); an angle is left out only where finer ones close by, on either side, show
    that it misses a peak (`_trusted`); of nearly equal angles the one with the closer points counts most; the energies follow the points.
  - Trap on the way: leaving out every angle with sparse points that lies between two others made it worse (¹⁶O: 40 times too high at 8.65 MeV),
    because the next angles were 140° apart.
  - Checked: 9 tests, 6 of which fail for the old version (3 are for mistakes made on the way), and all channels of nine runs, before and now. Points of the curves that are more than 3% of their
    peak away from the surface, ¹⁶O: 1050 -> 185 of 15059 for the fit, 820 -> 130 of 44268 with extrapolated curves. All together:
    1945 -> 379 of 222858.
  - Left: steps at the edge where a data set begins or ends, because nothing is known beyond. In ¹⁶O data sets with their own energy resolution
    have different curves at nearly the same angle, and one surface cannot follow both.
- **The reaction behind the About tab was not smooth** (2026-12-28, seen by the user).
  - Symptom: "quite clunky". The two nuclei almost stopped before they touched and then snapped together, the discs trembled, and the whole page
    stood still when the rays came. Every still picture of it was right.
  - Cause: four things. Forces that began at once (worst acceleration 464 radii of a disc per s²). 20 pictures in a second, started by a timer. The
    rays, a drawing 4600 px wide that grew and was painted again at every size: 250 ms without a new picture in Firefox and 483 ms in Chrome. And
    the page was asked for its sizes and colours for every picture.
  - Fix: every force takes some tenths of a second to begin, and the discs are shown at the mean of their places over 0.07 s (worst acceleration 36).
    60 pictures in a second, when the screen asks for them. The rays are painted once and uncovered from the middle.
  - Traps on the way: rays with `visibility: hidden` are made ready only when they are first seen, which stops Firefox. Reading one pixel to force
    the painting stops Chrome instead.
  - Checked: `test_the_motion_is_smooth` fails for the old version. The longest stop as the rays come is now 50 to 100 ms in Chrome and mostly 50 to
    85 ms in Firefox (once 242 ms, in the first start after a new build).
  - Price: about 75% of one core in Firefox and 70% in Chrome, beside 40 and 51% with 20 pictures in a second. Firefox had no window on the screen,
    and probably no graphics card. Only while the About tab is open and the window is in use.
- **The nucleons behind the About tab went through each other** (2026-12-28, seen by the user).
  - Symptom: discs slid into each other when two nuclei met or one broke up, and a disc behind another one was suddenly in front.
  - Cause: every disc went in a straight line from its place in one nucleus to its place in the next, and the places themselves were up to 10%
    closer than two radii.
  - Fix: the discs are solid balls in space that push each other away (`reaction.js`). A first fix, with the discs flat side by side, had no overlap
    at all but lost the look of a ball.
  - Checked: `test_no_ball_ever_enters_another` and `test_no_disc_jumps_from_behind_another_one_to_the_front`, which fail for the old version.
- **The rays behind the About tab almost doubled the processor time in Firefox** (2026-12-28, found by measuring, before it was finished).
  - Symptom: it looked right. A round of the reaction took 38 to 41% of one core, and 22 to 26% before the rays came and went.
  - Cause: not the rays, but their fading and growing. A CSS transition makes 60 pictures a second of a drawing 4600 px wide, the reaction only 20.
  - Fix: the transitions go in `steps()`, about 20 in a second: 30 and 31%, beside 23 and 25% for the old version at the same time. In Chrome
    24 and 25%, beside 19 and 20%. All without a graphics card, at 20 to 22 pictures a second. The final version, on a busier
    computer: 39 and 44% in Firefox, beside 35 and 37%. Chrome varied too much then to compare (30 to 47% for the old version alone).
- **The first picture of a round came half a second late** (2026-12-28, found by measuring, before it was finished).
  - Symptom: 554 ms for the first picture of each round of the reaction, and well under 1 ms for all others.
  - Cause: a round, in which 13 solid discs push each other, was calculated as a whole when its first picture was asked for.
  - Fix: it is calculated no further than it is looked at, with half as many steps: 0.1 to 0.2 ms for a picture, about 4 ms at most.
- **In the Plotly view the legend lay on the panel label** (2026-12-28, seen in a grid of angular distributions).
  - Symptom: "p0 Author (1975), E" and then the energy of the corner over the rest of the legend entry. matplotlib was right.
  - Cause: Plotly has no "best" place for a legend. The app put it at the top right, where the panel label stands too.
  - Fix: `_legend_for` takes the top left if the panel label is at the top right. A place that the user chose is kept.
  - Checked: `test_the_plotly_legend_does_not_lie_on_the_energy_in_the_corner`, and in Firefox and Chrome.
- **An angular distribution was named after the middle of its angles, and could not be read in any figure** (2026-12-27, bug hunt).
  - Symptom: "90°" for a data set from 16 to 167°. Its points stood above each other at one energy. In the 3D views and the slider it was
    a curve of one point, called lab although the angle was c.m. In one run these were 107 of 149 data sets.
  - Cause: the app took the mean of the lowest and highest angle of the deck line as the angle, and the bottom axis was always an energy.
  - Fix: `run.is_distribution` decides from the points. Such a set is named by E_lab, and a panel can have the angle at the bottom
    (`x_bottom: "angle"`, `render.x_values`, `render.fit_to_axis`). Channel views leave it out and say so.
  - `segment_key` still has the middle angle: saved figures find their data by it.
  - Checked: 107 of 149 sets of that run found, none in seven other runs. AZURE2's own curves over the angles (test segments, a run of
    their own) agree with the fits of all 107, to 0.08% at the worst angle. In Firefox and Chrome: + Add, Fill grid, change of axis, undo, and PDF, PNG, SVG and HTML files.
- **Beside a 2D panel, the axis titles of a 3D view were cut, and its caption lay under the legend** (2026-12-27, bug hunt).
  - Symptom: "(MeV)" and "θ_c.m" in place of the whole titles, on screen and in the export, in a figure of default size.
  - Cause: the 3D panel left the space empty that a 2D panel needs for the numbers and title of its y axis. Below 30% of its size the 3D box
    stops shrinking, and nothing said so. Caption and legend both started at the top of the panel.
  - Fix: the 3D panel takes that space, a panel that is still too small gives a note, and the caption goes beside the legend or to the foot.
  - Checked: free pixels around the drawing from 24 sides, in Firefox and Chrome. Left and right it was 3 and 0, now 11 and 26 or more.
  - Left as it is: seen exactly along one axis, plotly.js puts the title of that axis far away, and it can touch the top edge.
- **A ratio of two cross sections was drawn in mb/sr** (2026-12-27, bug hunt).
  - Symptom: a ratio of 1.5 stood at 1500 on an axis in mb/sr, or was changed into an S-factor.
  - Cause: the end of a segment line, which says that the data are a ratio, was not read.
  - Fix: `ratio` of a segment, from the deck, and `render.segment_observable`. Not checked on real data: no deck at hand has a ratio. The tests are
    made up from AZURE2's `SegLine.h` and `ExtrapLine.h`.
- **The same excited state had another name in another deck, and two entrance channels had one name** (2026-12-27, bug hunt).
  - Symptom: the 9.64 MeV state of ¹²C was g2 in one run and g3 in another. A deck with only α₁ called it a0. In a deck with p and α as entrance,
    (p,p) and (α,p) stood in one line with one χ². Compare put different states side by side.
  - Cause: the number in the name was the place of the state among the pairs of that deck, and names were used as if they said everything.
  - Fix: `Run.pair_info` names an excited state by its energy, a(3.03), and `Run.channel_name` adds the entrance if there is more than one, p>p0.
    Compare joins the channels by nuclei and the nearest energy, up to 0.1 MeV apart (`chain_stats.same_pairs`).
  - Saved figures keep their texts. The legend still knows the old ones (`old_label`), or it would no longer put equal sources together.
- **The figure on screen did not follow a new fit, and its export did** (2026-12-27, bug hunt).
  - Symptom: AZURE2 wrote a new fit into the folder, and the preview kept the old curve until the page was loaded again. The χ² beside it was new.
  - Cause: the previews asked for a new picture only when the figure itself changed. New output changes nothing in the layout.
  - Fix: `outputStamp` in `web/src/layout.js`: the previews also ask when a run of the figure wrote output, every 10 s at most during a fit.
  - Such a redraw would have undone a zoom, the entries hidden in the legend and the step of an angle slider. They are put back.
  - Checked: in Firefox and Chrome, with matplotlib, Plotly and a slider. Plotly remembers a hidden entry only after a real click, so a test
    that hides it with `Plotly.restyle` shows a fault that is not there.
- **MCMC: the scores of two chains with the same data were not compared** (2026-12-27, bug hunt).
  - Cause: `same_data` compared the numbers of the pairs, and each deck numbers its own. Fix: the nuclei decide, as in `same_pairs`.
- **LaTeX tables ended below or beside the paper, without a word** (2026-12-27, bug hunt).
  - Symptom: of 149 data sets the PDF showed 82, without the totals and the caption. Level tables with all levels stood up to 49 cm out of the page.
  - Cause: a `table` never goes on over a page, and a warning of LaTeX that a float is too large was not passed on.
  - Fix: more than 40 data sets make a `longtable`. For the other tables the preview says what stands out, and by how much. In landscape too many
    lines make the box too wide and not too high, and fewer levels do not help against that, so the two have different messages.
- **`start.sh` did not see its own server on a computer with a proxy, or without curl** (2026-12-27, bug hunt).
  - Symptom: "The server did not answer within 20 s", while it ran. `status` said "not running" and `stop` stopped nothing.
  - Cause: curl sent the question for 127.0.0.1 to the proxy of `http_proxy`. Without curl nothing was asked, and nothing said so.
  - Fix: `curl --noproxy '*'`, and Python where there is no curl.
  - Checked: start, status and stop in both cases (`tests/test_start_sh.py`).
- **A click on the name of a setting changed it** (2026-12-27, bug hunt).
  - Symptom: a click on the word "Quantity" switched the panel to the first quantity, one on "Line colour" changed the colour.
  - Cause: each row is a `<label>`, and a browser hands a click on a label to the first control in it.
  - Fix: `web/src/rowClick.js`: with several controls in the row, a click on its name does nothing.
- **The LaTeX tab kept the table and the channels of the run before** (2026-12-27, bug hunt).
  - Symptom: after a change of run the old table stayed, with a PDF button. Channels ticked for one run emptied the table of the next one, and
    one tick could mean "all" while a box was still empty.
  - Cause: only the names of the channels were kept, without their run, and "all" was decided by counting names.
  - Fix: `web/src/latexChoice.js` keeps the run beside the names, and the table on screen goes with its run.
- **One run that could not be read took the whole figure with it, and a half-written output file lost a data set** (2026-12-27, bug hunt).
  - Symptom: a figure of two runs failed completely when the deck of one was gone. An `AZUREOut_*.out` that ended in the middle of a line, as
    after a killed fit or a full disk, gave no data set and no message at 115 of 160 places, and an error for the whole run at 18.
  - Cause: every number was read as it stood, the last one too, and a block became as narrow as its shortest line. Any error ended the drawing.
  - Fix: AZURE2 ends every block with an empty line (seen in all 106 files at hand). A file that ends otherwise is reported, and a last line without
    its end is left out. A run that cannot be read costs only its own panels, and the warning says why.
  - Checked: a file cut at each of its last 329 places: complete points only, all of them right, and a message each time.
- **Phase shifts and A_y were multiplied by the S-factor conversion** (2026-12-27, bug hunt).
  - Symptom: in a panel that shows S-factors a phase shift of 21 was drawn as 71 670, with the right label "Phase shift".
  - Cause: AZURE2 fills its S columns for every observable, and the app took them for all.
  - Fix: `series_values` knows the observable. Checked for data, fit and extrapolation in both previews.
- **Points with a negative error were left out of χ², and their figure failed** (2026-12-27, bug hunt, on AZURE2's own example 13N).
  - Symptom: a total χ² of 120 414 where AZURE2 has 336 522, with all points counted in N; and "'yerr' must not contain negative values".
  - Cause: `err > 0`, where AZURE2 has `error != 0`. Its A_y data give the error the sign of the value.
  - Fix: the same rule as AZURE2, and the size of the error for bars and pulls. Checked against its `chiSquared.out`.
- **The first reaction behind the About tab took a whole processor core** (2026-12-27, found by measuring, before it was finished).
  - Symptom: it looked right and moved smoothly. Firefox without a graphics card used about 130% of one core, Chrome up to 108%.
  - Cause: 13 elements, moved with `transform` 30 times a second. That spares the browser drawing the page, but not putting 13 layers together.
  - Fix: one canvas over the free part of the sky, 20 pictures a second. Medians of four, measured twice: 30 and 45% in Firefox, where the still
    page takes 20% and the sky of Runs 105%; 20 and 22% in Chrome, where the still page takes 9 to 14% and Runs 18 to 39%. Not measured with a
    graphics card in Firefox. Single values in Chrome vary by more than these differences.
  - The first test of the canvas showed almost no use, and was wrong: the canvas was hardly ever drawn. Count the pictures while you measure.
- **Discs of the reaction flew in front of the slabs, over the table** (2026-12-27, seen in pictures of all five exits).
  - Symptom: only for a moment, in two of the five exits. In the first round everything was right.
  - Cause: the order of the discs was a `z-index` up to 13, and the slabs have 1 to 5. Without a stacking context of its own both count together.
  - Fix: one canvas has one place in the order, behind the page.
  - Checked: at 60 moments of all five exits, in Chrome (dark) and Firefox (light), no pixel of the slabs or the headline changes.
- **The waiting text of the MCMC tab stood in a column one word wide** (2026-12-27, seen by chance in a picture of the tab).
  - Symptom: while a long chain is checked for the first time, "Checking the chain…" was a thin column of single words. It is gone after about ten
    seconds, so pictures of the finished tab never showed it.
  - Cause: a rule of `styles.css` gives the text on a slab no width of its own, because the table beside it sets the width. Here there was no table yet.
  - Fix: the rule holds only for slabs with something else than text on them.
  - Checked: in Chrome, with the answer of the server held back: 0 pixels wide before, 715 after. The other tabs look the same with and without it.
- **The PDF of a Plotly figure lost its subscripts** (2026-12-27, found while the PDF export was built).
  - Symptom: a valid PDF, with E (MeV) in place of E_c.m. (MeV) and no degree signs. The pause sign of the angle slider was missing too.
  - Cause: svg2pdf.js 2.10 does not draw the raised and lowered text of Plotly. A sign that the font lacks is left out without a word.
  - Fix: `web/src/plotlyFiles.js` turns each piece of text into a text of its own, where the browser puts it. Signs that STIX lacks come from
    DejaVu Sans, and the page names those that neither font has.
  - Checked: PDF against PNG of the same figure, as pictures, for eight figures in Chrome and Firefox: at most 0.1% of the pixels differ clearly.
    Before the fix it was up to 1.5%. What is left is the pause sign, which Firefox takes from another font, and "fi", which the browser draws
    as one joined letter and the PDF as two.
- **New packages of the page were not installed** (2026-12-27, found before it reached anyone).
  - Symptom: it would have been "Building the page failed" at the first start after an update that adds a package.
  - Cause: the start scripts ran `npm install` only when `web/node_modules` did not exist.
  - Fix: they compare `web/package.json` with the time of the last installation (`node_modules/.package-lock.json`).
  - Checked: tests for both scripts, and with the real npm.
- **Two decks read the same file at different angles** (2026-12-26, found while comparing runs).
  - Symptom: the fits of two runs in one panel look like fits to the same points. One was made to points at 67.5° in the lab, the other to the
    same points at 63.045° in the lab, up to 20% lower or higher.
  - Cause: 17 files have angles and values in the centre of mass. The first decks read them as lab values; later decks have them converted. The file
    names stayed.
  - Fix: `render.same_set` compares angle and points, not only the file. A run with other points brings its own, hollow, and the page
    says which panels and by how much.
  - Checked: 64 of 64 data sets of two real runs are matched, 16 with a mark; every drawn point and curve of six panels agrees with the
    `.out` files of its run (27 of 27 series, to 1 part in 10⁶).
- **3D numbers were drawn a third too large** (2026-12-26).
  - Symptom: tick numbers of 12 pt in a 3D view measured 16 pt, and those of 6 pt measured 4 pt.
  - Cause: plotly.js 3.1.1 scales the size of 3D tick numbers twice, so the drawn size goes with the square of the one asked for.
  - Fix: the figure asks for √(12 × size). Numbers of 12 pt are now smaller than before, and right.
  - Checked: by measuring the drawn numbers at several sizes in Chrome.
- **The title of a 3D axis jumped to the back while the plot turned** (2026-12-26).
  - Symptom: four times per turn, the title of the vertical axis stood at the far corner, over the plot, for a moment.
  - Cause: plotly.js chooses the edge for the title again for every view. Near a quarter turn two edges are equally good.
  - Fix: `web/src/spin.js` asks plotly.js after each step where the titles are and steps over those few degrees.
  - Checked: in the page and in the exported HTML, no picture of a turn has the title at the back.
- **Room kept for labels that are not there** (2026-12-26).
  - Symptom: the rectangle of a 3D plot covered 45% of the figure. Now it is about 75%, or 87% without the colour bar.
  - Cause: the panel kept the margins of a 2D panel, for axis numbers and titles that a 3D view draws inside its own box.
  - Fix: sides of the figure with only 3D views keep no such margins, and the 3D box is as large as its corners and titles allow over a turn.
  - Checked: by measuring what was drawn at angles all around, in panels of several shapes.
- **A second value typed quickly undid the first** (2026-12-26).
  - Symptom: size 80%, then height 35°: the size was 100% again.
  - Cause: the new view was worked out from the picture on screen, which the server had not yet redrawn.
  - Fix: the picture moves at once, and the server's figure follows.
  - Checked: in Firefox and Chrome, both values stay.

- **A chain whose widths AZURE2 cannot convert** (2026-12-24, found by a second independent review).
  - Symptom: AZURE2 prints "Denominator less than zero while transforming" and goes on. The sampled width of that level looks normal, but the
    calculated cross sections belong to another width. The app refused the right deck for such a chain.
  - Cause: `CNuc::TransformIn` divides by D = 1 − Σ t dS/dE and takes |D| when D is below zero. The amplitudes then give back Γ/(2|D| + 1),
    not Γ. The app compared the widths that follow from the amplitudes, so nothing agreed.
  - Fix: `chain_names._from_widths` goes the other way, from the sampled widths to the amplitudes, as AZURE2 does. **Overview** names the level.
  - Checked: on the output of the p+¹¹B gradient fit it names the 2⁺ level at 16.106 MeV and no other, which is the only one that AZURE2's
    log warns about.
- **The sign of an ANC was turned as if it did not count** (2026-12-24, same review).
  - Symptom: with **Aligned** signs, the ANC of the ground state in a capture reaction could be shown with the wrong sign.
  - Cause: turning every width of a level is harmless, except in the level in which external capture ends: there the sign of the ANC is that
    of the direct capture.
  - Fix: such a level is never turned. The deck says which one it is (last number of the line of the gamma channel).
  - Checked: with AZURE2 on a ¹²C(p,γ)¹³N deck: χ² 3.74 and 2.07 for the two signs of that ANC, and no change for a resonance.
- **AZURE2 samples norms of data sets that it does not use** (2026-12-24, found by an independent review).
  - Symptom: in a chain of widths in eV, the posterior of every norm looks like its prior, whatever the data say.
  - Cause: the norms are free parameters, but `CalculateLogLikelihoodPhysical` never puts the sampled ones into the data, so χ² is that of
    the nominal norms. `param.mcmc` holds the nominal ones too. With "use reduced widths" on, the sampled norms are used.
  - Fix: none in the app, which now says so in **Overview**. To let norms vary in an MCMC run, sample amplitudes.
  - Checked: by reading AZURE2's source, not by a run.
- **Channels got the names of others after the deck was edited** (2026-12-24, same review).
  - Symptom: a width was shown as that of another channel, with that channel's Wigner limit. Also amplitudes in MeV^½ shown as widths in
    eV. No warning.
  - Cause: a deck was taken as that of the chain when it had as many levels and channels. Two channels in another order have that too.
    `param.mcmc` was read later than the samples, while the sampler was still writing both.
  - Fix: `chain_names.py` turns the amplitudes of `param.mcmc` into widths with the pairs and ℓ of the deck and compares them with the last
    samples, to 2 % (now the other way round, see above). `param.mcmc` is read together with the samples and kept with them. The deck is kept too.
  - Checked: the formula against AZURE2's printed widths and ANCs (7 digits for a level with an open and a closed channel, 0.2 % for one
    105 keV below threshold, where AZURE2 differentiates numerically). In a chain of amplitudes the channels cannot be checked, and the
    page says so.
- **Closed channels were missing from the widths of the normal fit** (2026-12-24, same review).
  - Symptom: beside a posterior, the fit had no error, or no value, for levels with an important closed channel. A wrong value was possible
    when the amplitudes that the sampler left in `parameters.out` are much smaller there than those of the fit.
  - Cause: Γ = 2P_l γ² / (1 + Σ γ² dS/dE) was summed over the open channels. AZURE2 sums over the closed ones as well. For one level of the
    p+¹¹B gradient fit the difference is a factor of 868.
  - Fix: `physics.level_factor` and `physics.observed` treat both, and give ANCs too.
  - Checked: for that fit the formula now agrees with all printed widths and ANCs to 0.12 %, and for a 65-channel run to 0.05 %.
- **Results of an old chain were given to a new one** (2026-12-24, same review).
  - Symptom: a new run in the same folder was called converged with the R-hat of the run before it.
  - Cause: stored results were filed under the path of `samples.mcmc`, and one open copy still held the old samples.
  - Fix: `chain.saved` takes the chain itself and files under the size and time that the file had when it was read.
- **AZURE2 left out three data sets, and the app counted them** (2026-12-24).
  - Symptom: a chain fitted to 707 points was listed with 889. The output of three exit channels was seven weeks older than the rest.
  - Cause: the deck named `Li(3He,a0)6Li.dat` for a file called `7Li(3He,a0)6Li.dat`. AZURE2 looks for an energy shift in front of the file
    name (`SegLine.h`). In an old deck line without one, it reads the 7 of `7Li` as the shift, and the deck is saved like that. AZURE2 then
    only warns ("Could Not Fill Segment") and goes on without the data. The old `.out` files stay in the folder.
  - Fix, in the MCMC tab only: an output file more than an hour older than the newest one does not count, and **Overview** names the
    channels and the missing files. The deck has to be corrected by hand: put 0 in place of the 7, and the 7 back in the file name. A path in
    front of the name (`./7Li...`) avoids it.
  - Checked: the count is 707 on that run. With the names corrected in a copy, AZURE2 fills all 889 points. Not fixed: **Results** still
    shows the old output of such channels.
- **AZURE2's sampler writes over `parameters.out`** (2026-12-24).
  - Symptom: after an MCMC run in the folder of a fit, **Results** and **LaTeX** show widths that are not those of the fit. No warning.
  - Cause: at its end the sampler writes `parameters.out` for one of its samples. In the run that was checked, all 65 free amplitudes
    differ from `param.sav`, which only a fit writes. **Results** and **LaTeX** read `parameters.out`.
  - Fix, in the MCMC tab only: the fit is read from `param.sav`. For the other tabs, give the MCMC run an output folder of its own.
  - Checked: on made-up runs, and the values against `param.sav` by hand on the real one.
- **A folder can hold a chain and a later fit of another model** (2026-12-24).
  - Symptom: a chain with 8 levels was put beside a fit with 13, and most widths of the fit came out as 0.
  - Cause: both were made in the same output folder, six days apart. Nothing in the files says that they do not belong together.
  - Fix: the fit is compared only if its levels and channels are those of the chain. Otherwise the page says how many levels each has.
- **Two requests at once made the server compute for minutes, at full load** (2026-12-24).
  - Symptom: a view that asks for two tables with Wigner limits never came. The processor stayed busy after the page was closed.
  - Cause: mpmath has one working precision for the whole process, and its functions raise it and put it back. Two threads put back each
    other's value, so it went from 53 to 289 bits and stayed there.
  - Fix: `physics.coulomb_PS` runs in one thread at a time and remembers its results.
  - Checked: `test_two_requests_at_once_do_not_disturb_each_other` failed before the fix. The view then came in 5 s.
- **A new installation got other library versions than the app was made with** (2026-12-24).
  - Symptom: four tests fail in a fresh environment and pass in the old one. In the Spectrum tab, channel labels with **stacked**
    energies touch each other. The Plotly view gets plotly.js 4.4 in place of 3.1.
  - Cause: the README installed the newest plotly (7.3) and matplotlib (3.11). The 3D view uses internal parts of plotly.js 3.1.1, and
    matplotlib 3.11 measures text differently.
  - Fix: `requirements.txt` fixes both versions, and `start.py` names a package that is missing or has another version.
  - Checked: the whole suite in a fresh environment, with the real runs. The page was not opened with plotly.js 4.4, so what else changes
    there is not known.
- **LaTeX stops with "Undefined control sequence" in `\adl@hline`, or hangs, on a table with dashed lines** (2026-12-23).
  - Symptom: the level tables do not compile, although every package they need is loaded.
  - Cause: `arydshln` was loaded before `makecell`. `makecell` loads `array`, which undoes the changes `arydshln` made to it.
  - Fix: load `arydshln` after `makecell`: `\usepackage{amsmath, multirow, hhline, makecell, booktabs, arydshln, graphicx}`. The `.tex` says
    so in its first lines. `booktabs` is there for `\addlinespace`.
  - Checked: five package orders with both tables. `test_made_up_levels_compile` compiles the tables with the order above.
- **A deck edited after the run put another data set under a label** (2026-12-23, found by an independent review).
  - Symptom: with a segment switched on or off in the deck after the run, the curves and points of other data sets were drawn under the
    labels, with their χ². At most a line in the run's list of problems said so.
  - Cause: AZURE2 writes one block for each active segment, in deck order and without a name. The app counted blocks.
  - Fix: `azplot/blocks.py` checks each block against its segment by angle (AZURE2's own lab to c.m. formula) and energy range. When the
    numbers differ, it uses only the blocks that can belong to one segment, draws nothing for the others, and says why.
  - Checked: 60 random edits of the deck for each of five runs. None of the curves drawn was wrong; the code before had 1269 of 3727
    wrong for the p+¹¹B gradient fit. The five runs as they are have no mismatch, so figures made from them were right.
- **A panel with resonance markers or a one-sided limit cut the data of the panels that share its axis** (2026-12-23, same review).
  - Symptom: points missing at the edges of a panel in a grid with shared axes. No warning.
  - Cause: the limits of the shared axis were fixed while only the first panels had been drawn.
  - Fix: `build_figure` in `azplot/render.py` draws every panel first, then sets scales and limits, then the markers.
  - Checked: a test that fails on the code before.
- **One logarithmic panel in a shared group broke the Plotly axis** (2026-12-23, same review).
  - Symptom: with "log" ticked in only one of the panels that share an axis, Plotly and matplotlib showed different ranges.
  - Cause: matplotlib makes the whole group logarithmic. Plotly was told panel by panel.
  - Fix: `share_log` in `azplot/render.py` decides once for the group, for both.
  - Checked: 240 random layouts drawn by both, with 333 uncertainty bands: same points, curves, colours and limits.
- **`nan` in the output was shown as χ²/N = 0** (2026-12-23, same review).
  - Symptom: a run whose `.out` files contain `nan` looked like a perfect fit in Runs and Results.
  - Cause: the server sends `nan` as an empty value, and JavaScript divides an empty value as zero.
  - Fix: `over` and `times` in `web/src/ui.jsx` give "–". The run says which data sets have the `nan`.
  - Checked: a copy of the output with one `nan`, in Chrome and Firefox.
- **A level with a `nan` energy gave its channels to the level before it** (2026-12-23, same review).
  - Symptom: a level with twice its channels and a wrong Γ_tot. The level with the `nan` was not listed.
  - Cause: the pattern that reads a level line of `parameters.out` accepted digits only, so the line was skipped.
  - Fix: `azplot/outputs.py` reads `nan` and `inf` too. The level is left out and named as unreadable: in Results, above the LaTeX
    table and as a `% Check:` line in the `.tex`. A total width with a `nan` in it is unknown, not the sum of the rest.
  - Checked: tests that fail on the code before, and the page in Chrome and Firefox.
- **Compare paired the wrong levels** (2026-12-23, same review).
  - Symptom: two levels of the same Jπ that are close together were compared crosswise, and levels only in run B were not listed.
  - Cause: each level of run A took the nearest one left in run B, in the order of the file.
  - Fix: `pair_levels` in `server.py` pairs the closest first, up to 0.5 MeV apart, and lists the rest of both runs.
  - Checked: a test that fails on the code before.
- **An extrapolated curve added by hand drew a sawtooth** (2026-12-23).
  - Symptom: a test segment over several angles (step above 0), added as a series, was one line that jumped between the
    angles at every energy. No warning. The curves found by **Extrapolation (.extrap)** were right.
  - Cause: AZURE2 writes all angles of a test segment in one block, one after the other. The block was sorted by energy as
    a whole.
  - Fix: `split_angles` in `azplot/render.py` makes one series for each angle, for curves and bands, in both views.
  - Checked: a test that compares each line with its part of the block, which fails on the code before.
- **The vertical axis of the 3D views and the limits set by the user** (2026-12-23, found by an independent review).
  - Symptoms: (a) one angle with every data set off stopped the whole figure with "need at least one array to
    concatenate"; (b) limits on the energy axis left the height at the full range, so the (p,p₀) S-factor from 1 to 2 MeV
    was a flat sheet; (c) with one vertical limit filled in, it was ignored and the numbers bunched up at the bottom;
    (d) limits did not change the colours, so the surface was one dark colour; (e) seen from above in a low panel the
    numbers had lost their power of ten together with the title.
  - Cause: the range, the numbers, the title, the error bars and the colours were each worked out on their own, from
    different values.
  - Fix: `_z_axis` in `azplot/plotly_fig.py` works out the range shown once, and the rest follows it.
  - Checked: a test for each, which fails on the code before; the S-factor from 1 to 2 MeV also in Chrome and Firefox.
- **An export right after an edit saved another 3D view** (2026-12-23, found by the same review).
  - Symptom: a click on "Interactive HTML" within about a second of swapping two panels gave the turned view to the
    wrong panel; after choosing a camera preset, the file had the old view.
  - Cause: the angles were read from the figure on screen, by cell, before the preview had drawn the new layout.
  - Fix: exports wait until the preview shows the current layout (`ready` in `web/src/view3d.js`).
- **A 3D log axis ran down to 10⁻⁶⁴** (2026-12-23).
  - Symptom: with "log scale" and error bars, the α₀ surface was a flat sheet at the top of an empty box. No warning.
  - Cause: one point (E_cm 0.870 MeV, 147.5°) has an error larger than its value. The lower end of its bar is below zero,
    plotly.js draws it at 10⁻⁶⁴ on a log axis, and the axis follows the bar.
  - Fix: `_z_axis` in `azplot/plotly_fig.py` ends such bars at the bottom of the axis (the user's limit, or a third of
    the lowest value drawn). The hover text still gives the full error.
  - Checked: the picture of the same panel before and after, in cross section and S-factor, and a test on that point.
- **The "Interactive HTML" button never downloaded anything** (2026-12-23).
  - Symptom: a click shows "The server is running older code than this page", also right after a restart. The same for
    the HTML tick of "Download". The command line and "Save to folder" work, and pytest passed: the server's answer was right.
  - Cause: `web/src/api.js` takes any HTML answer from `/api/` for the page itself, which an old server sends for a route
    it does not have. The exported figure is HTML too.
  - Fix: an answer marked as a file (`Content-Disposition: attachment`) is accepted.
  - Checked: the button in Chrome and Firefox, up to the saved file, opened on its own.
- **3D views: axis titles and numbers cut at the sides of a narrow panel** (2026-12-23).
  - Symptom: with two or three 3D panels side by side, the θ title, the E_x title or some numbers were cut at the panel's
    edge. One wide panel looked right, which is the case that had been checked.
  - Cause: Plotly sizes the 3D box by the height of its scene only, so a scene narrower than about 1.2 times its height
    cuts it. A second cause in the page only: plotly.js keeps the numbers 18 px and the titles 30 px more from the box at
    any size, so in a preview shown at 40% the titles were pushed out although the full-size figure was right.
  - Fix: `_box_scale` in `azplot/plotly_fig.py` draws the box smaller (`aspectratio`), with fewer numbers, when the scene
    is too narrow or too low for it and its text. The camera is not touched, so a view turned by hand is kept.
    `PlotlyPreview.jsx` scales the two gaps with the preview (`axesOptions.tickPad` and `labelPad`, internal to plotly.js:
    check them again after an update of plotly). `uprightTitles` in `plotlyLib.js` and `UPRIGHT_JS` in `plotly_fig.py`
    depend on `labelAlign` of the same object: without it the vertical title reads downwards.
  - Checked: 24 panels (6 grids, 3 cameras, with and without colour bar) drawn in Chrome, looking for dark pixels at the
    edges of each scene: 12 were cut before, none after. At 40%: 11 before the second fix; 1 or 2 still lose a few pixels (the most crowded grids).
- **A filled grid came out with narrow panels and a wide gap between columns** (2026-12-22).
  - Symptom: 26 α₀ data sets in a 7 × 4 grid, 17 × 22.5 in: the matplotlib panels are half as wide as they should be,
    and one gap is twice the others. No warning, and the same figure without legends is fine.
  - Cause: the layout engine keeps room for each panel's legend. An entry with a long source name is wider than the panel,
    so the columns are pushed apart.
  - Fix: a note under the grid map when an entry is wider than its panel, with links to switch the legends off or to use
    one for the figure. The width is estimated from the number of characters, so a borderline case can be missed.
  - Checked: the same grid drawn with and without legends; the note and both links in Chrome and Firefox.
- **An extrapolated curve can miss a narrow resonance, or belong to another fit, and nothing says so** (2026-12-22).
  - Symptom: in `runs_2026-12-22/output_run3`, γ₀ at 90°, the `.extrap` curve is 22 times below the fit at
    E_c.m. = 0.149 MeV, and equal to it (4 figures) at the other measured energy.
  - Cause: AZURE2 calculates `.extrap` only on the grid of the test segment, here steps of 0.01 MeV in the lab, which
    is wider than the peak near 0.16 MeV. A `.extrap` file is also written by its own run, so it can be older than the fit
    beside it, and neither file records the parameters.
  - Fix: the figure compares each curve with the fit at the measured energies, and warns about a step that is too wide
    (one energy differs by more than 25%) or about other parameters (typically more than 5%). To resolve the peak, use a
    smaller energy step in the test segment and run AZURE2 without data again.
  - Checked: `tests/test_extrap.py`, one test for each warning; it fails with either limit switched off.
- **Headless browser checks: a typed number was never applied** (2026-12-22; the test setup, not the app).
  - Symptom: a check types a number in a box and leaves it. The box shows the number, the figure does not change.
  - Cause: a headless page has `document.hasFocus()` false, so the browser sends no focusout, and `Num` in
    `web/src/ui.jsx` applies its value on blur. Firefox does this even with real mouse and key events (BiDi).
  - Fix, in the check: Chrome, `Emulation.setFocusEmulationEnabled`; Firefox, dispatch a bubbling `focusout`.
  - Checked: Spectrum tab, width box, 12 checks in each browser: 2 failed before and all pass now.
- **Plotly view: a turned 3D view jumped to another panel** (2026-12-18, found by an independent review).
  - Symptoms (headless Firefox, real drags), each after turning one 3D panel:
    - another panel earlier in the grid became 3D: the new panel showed the turned view, the turned one went
      back to its preset, and "Keep this camera" wrote the view into the wrong panel;
    - the turned panel became 2D or was deleted: the other 3D panel took its view;
    - the turned panel was swapped to another cell: the view stayed in the cell, on the other panel.
  - Cause: plotly.js numbers scenes in grid order (`scene`, `scene2`, ...), so a scene id passes to another panel
    when a 3D panel comes or goes earlier in the grid. The page remembered the shown and asked-for cameras by
    scene id. The 20 camera checks of 2026-12-17 never changed which panels were 3D, so they passed.
  - Fix (`web/src/PlotlyPreview.jsx`): cameras are remembered by cell. A panel whose content (everything but its
    row and column) now sits in another cell, while its old cell changed, is followed there.
  - Checked: `ff_fixes.mjs` (scratchpad), 16 checks, before and after: the 4 scenarios above failed and pass now.
    With the move-following off, the 3 swap checks fail.
- **Plotly view: the "top" camera was drawn turned 90° and offered "Keep this camera" untouched** (2026-12-18,
  same review).
  - Symptom: with the "top" preset E_x ran up the panel with unreadable θ labels, and the Keep button showed on
    every draw. pytest passed: the figure asked for what was meant.
  - Cause: the scenes turn as a turntable (entry below), and plotly.js 3.1.1 then sets the up vector to +z
    whatever the camera asks (`lookAt(.., [0,0,1])` when the mode is set). "top" asked for up = +y.
  - Fix: "top" looks from a hair off the z axis (eye y = -0.01) with +z up, which puts +y up the screen. A kept
    view's up vector is always +z (a warning says so if it asked for another). Kept views must be plain finite
    numbers within 1000, with the eye off the centre (`True`, `"1.5"` and the eye on the centre were accepted).
  - Checked: `test_camera_presets_suit_the_turntable_drag`, `test_a_kept_camera_with_another_up_vector_...` and
    the bad-camera cases fail with each fix undone. In Firefox the live camera equals the asked one and the
    button stays hidden; with the old preset the button shows. Screenshot inspected: E_x across, θ up.
- **Loading a layout whose run is renamed broke its 3D and heat-map panels** (2026-12-18, same review).
  - Symptom: uploading (or opening with `?layout=`) a layout whose run id is not registered, but whose folder and
    deck are, drew 2D panels and warned "the 3D stacked curves view needs a run" for channel panels.
  - Cause: `remapRuns` (`web/src/FigureTab.jsx`) renamed `series.run` and `resonances.run`, not `channel.run`.
  - Fix: `channel.run` is renamed too. Checked by an upload in Firefox (`ff_fixes.mjs`): failed before, passes now.

- **SVG bytes change between the first and a later render of the same figure** (2026-12-17).
  - Symptom: a byte-for-byte check of matplotlib output (15 figures, before and after a change) found 1 SVG
    different. Rerunning gave the old bytes again, with the same code.
  - Cause: only the clip-path ids differ; the drawing and every written coordinate are identical. matplotlib names
    a clip path by hashing the full float values of its rectangle. Those differ below the written precision
    between the first render in a process and later ones (seen for the S-factor render of a 2×2 figure with
    resonance shading: first render one id, second render another, in one process).
  - Not fixed (the figure is the same). When comparing SVGs, compare after normalising the `p<hex>` ids, or compare
    renders made the same way (each first in a fresh process). PDF and PNG were not affected.
- **Plotly view: the turned 3D view was not the one plotly.js stored** (2026-12-17).
  - Symptoms: after turning a 3D panel, "Keep this camera" would have stored the old view; after an editor change
    the view jumped back; the camera reset button went to the oblique view the scene was created with, not the
    panel's chosen camera.
  - Causes, all in plotly.js 3.1.1:
    - it stores a turned camera in the layout, and fires `plotly_relayout`, only on a mouseup on the 3D canvas.
      A drag released outside the scene (the canvas was 162 px wide in a 2×3 grid) is never stored, and
      `uirevision` keeps only stored views;
    - after a wheel zoom it stores the camera from before the zoom;
    - the reset buttons go back to `scene.viewInitial`, set only when the scene is created.
  - Fix (`web/src/PlotlyPreview.jsx`): the page reads the live camera (`_scene.getCamera()`), notices a turn from
    `plotly_relayouting`, puts the shown view back after a redraw unless the figure asks for a new camera, and
    sets `viewInitial` to the figure's camera after each draw. These are private parts of the pinned plotly.js:
    recheck in Firefox after a plotly upgrade.
  - Checked: `ff_camera.mjs` (a driver in the session scratchpad, not in the repo) in headless Firefox, 20 checks. Without the put-back, 2 fail (the view after an edit,
    with and without an angle-slider panel). Without the `viewInitial` update, "Reset views" returns to the
    oblique view instead of "top".
- **Plotly view: dragging a 3D panel zoomed instead of turning it** (2026-12-17).
  - Symptom: in a figure with only 3D panels (one 3D surface, say), a drag drew a zoom box. The 22-step Firefox
    check passed: it never dragged a 3D panel.
  - Cause: the layout's `dragmode` is "zoom", for 2D box zoom. plotly.js 3.1.1 gives the layout's dragmode to every
    scene without its own, but only when the figure has nothing but 3D panels
    (`_basePlotModules.length > 1` in the gl3d defaults). A grid mixing 2D and 3D panels was not affected.
  - Fix: every scene gets `dragmode: "turntable"` (z stays upright) and `scrollZoom: "gl3d"` lets the wheel zoom it.
  - Checked: `test_3d_scenes_turn_with_the_mouse_and_keep_their_view`; in Firefox a real drag on a 1×1 surface
    turns the view. With the scene dragmode removed the scene reports "zoom" and the drag leaves the view unchanged.

- **Plotly view: a 3D view stops redrawing after a figure change** (2026-12-17).
  - Symptom: after the panel's view changed from 3D surface to 3D stacked curves, the console showed
    "TypeError: can't access property 0, t is undefined" from plotly.js. The unit tests all passed; only the
    Firefox check (22 steps, with a real pointer click on the panel first) saw it.
  - Cause: an attempted fix for the double-click range (below) drew every figure with `Plotly.newPlot`
    instead of `Plotly.react`. A pick on the new WebGL canvas then returned an object without coordinates,
    and the error is thrown inside gl-plot3d's render loop. That loop asks for its next frame only after
    drawing, so after one error the 3D scene never redraws again (no rotation, no camera change).
    A smaller probe that only moved the pointer over the scene did not trigger it.
  - Fix: back to `Plotly.react` (newPlot only for figures with angle-slider frames, as before).
  - Checked: the Firefox check fails with newPlot on every draw (1 console error) and passes 22 of 22 with react.
- **Plotly view: double-click and "Reset axes" go back to the previous figure's ranges** (2026-12-17).
  - Symptom: after a change that redraws the figure (for example log y), double-click restored the old linear
    range on the new log axis.
  - Cause: plotly.js 3.1.1 records the ranges that double-click and "Reset axes" return to only when it draws
    into an empty graph (`_doPlot`: `saveRangeInitial`). `Plotly.react` keeps the old ones.
  - Fix: after every draw the page records the figure's ranges as plotly.js's own `saveRangeInitial(gd, true)`
    does (`web/src/PlotlyPreview.jsx`). This writes private fields of plotly.js 3.1.1, which comes with the
    pinned Python plotly, so recheck it in Firefox if plotly is upgraded.
  - Checked: in Firefox, double-click after switching to log y returns to the new log range (it returned to the
    linear one before).
- **Every preview and export waits for ever after one bad figure setting** (2026-12-17).
  - Symptom: a test run of the Plotly view hung for 5 minutes with no error; in the app, every later preview,
    Plotly build and export would hang the same way, until the server was restarted.
  - Cause: `render._Style.__enter__` takes `RENDER_LOCK` and then applies the figure's matplotlib settings. When
    a setting is invalid (a hand-edited `"font_size": null` did it), `__enter__` raises, `__exit__` never runs,
    and the lock stays held.
  - Fix: `__enter__` restores the settings and releases the lock before it re-raises.
  - Checked: `test_a_failing_style_does_not_keep_the_render_lock` (it hung the whole suite before the fix).

- **"Method Not Allowed" in the Plotly view: the server was older than its code** (2026-12-17).
  - Symptom: the page showed the new Plotly switch, but clicking it showed only "Method Not Allowed".
  - Cause: the server process had been started on Dec 14, before `POST /api/plotly` was added to `server.py`.
    The server reads the page (`web/dist`) from disk on every request but its Python code only at startup, so the
    new page talked to the old process. Its catch-all GET route for the page matched `/api/plotly`, hence 405 for
    the POST (a GET to a missing route gets the page itself, as HTML). `start.sh` checked the page build but not
    the server's code, and `/api/health` gave no way to tell.
  - Fix: `/api/health` reports `code`, a hash of `server.py`, `codehash.py` and `azplot/*.py` taken when the server
    starts, and `code_files`, the same hash of the files now. Every launch of `start.sh` (so also the menu entry)
    restarts a server whose `code` differs from the files or is missing, but only a process `is_ours` accepts;
    `./start.sh status` and `./start.sh check-server` say so. The page shows "server running older code: restart
    it" in the top bar, and an API call answered with 405, FastAPI's bare 404 or HTML now says the server is older
    than the page and how to restart it.
  - Checked: 8 tests in `test_start_sh.py` (start.sh against a fake health server) and 1 in `test_server.py`, each
    guard's test failing with that guard off. Live, with uvicorn on a spare port: the code of git HEAD answered
    `POST /api/plotly` with 405, `api.js` (run in Node) turned that into the restart message, and `./start.sh`
    replaced the process with one reporting the files' hash; an edit to `azplot/style.py` after startup was then
    reported and restarted the same way. Not checked: the top-bar message in a browser.
  - If it happens again: `./start.sh check-server`, then `./start.sh restart` (or "Restart server" in the menu),
    then reload the tab.
- **Plotly view: shared y axes drawn from −1 to 4, peaks cut off** (2026-12-17).
  - Symptom: in the Plotly view of a grid of panels (shared y, resonance markers in one panel) every panel ran
    from −1 to 4 while the data reach 9. All 36 unit tests passed: they compared the traces, not the axis ranges.
  - Cause: plotly.js 3.1.1 cannot autorange a group of matched (shared) axes when one x axis next to them has a
    fixed range (here the range pinned so the resonance lines do not widen it). It falls back to its range for an
    empty axis, [−1, 4]. Seen only in a browser; the figure JSON is valid. Bisected in headless Firefox with a fresh
    copy of the figure for every variant: `Plotly.newPlot` changes the objects it is given, so reusing them made
    unrelated changes look like fixes.
  - Fix: every 2D axis gets an explicit range, matplotlib's own limits (`plotly_fig.mpl_limits` builds the
    matplotlib figure without drawing it). Double-click resets to them and the autoscale button is removed, so
    Plotly's autorange is never used for 2D panels.
  - Checked: `test_2d_ranges_equal_matplotlib_limits` (fails with the limits disconnected); in Firefox, every data
    point lies inside its axis range in 8 sharing variants (3 failed before, 90 points outside each).
- **Plotly view: labels, colour bars and sliders on top of their neighbours** (2026-12-17).
  - Symptoms: the common y label was not visible; the colour bar of a 3D surface or heat map covered the next
    panel; the angle slider covered the row below; the play buttons covered the slider at small scales.
  - Causes:
    - the margins were too small for what sits in them, and Plotly grows a margin that is too small. Panel
      positions are fractions of the plot area, so every gap then shrinks (by 7 to 28%, measured);
    - the common y label was placed 63.6 px left of the plot with a 53.2 px margin, off the canvas;
    - the colour bar was anchored at its cell's right edge instead of inside the cell;
    - Plotly draws sliders and buttons at a fixed size plus their fonts, but the room for them was scaled with the figure.
  - Fix: the margins hold the outer tick labels and titles, and the figure legend (its size estimated from its
    entries, in a second build pass). The slider and button sizes come from measurements in Firefox at four scales.
    When a figure is too small for all of it, the preview says so.
  - Checked: tests for each rule, each failing with its guard off; in Firefox the plot area is 99.7% or more of
    the designed size in 7 layouts (72 to 93% before), and the slider is clear of every panel, label and legend at
    scales 0.5 to 1.5.

- **Blank page after a crash or forced power-off** (2026-12-12).
  - Symptom: after restarting the PC the page was white. The server was up and the API answered.
  - Cause: the page had been rebuilt seconds before the machine stopped without a clean shutdown. The files
    `web/dist/index.html`, the script and the style sheet existed but were 0 bytes (created, contents never written
    to disk). `/api/health` showed build `da39a3ee5e6b`, the sha1 of an empty file. `start.sh` did not rebuild,
    because it only checked that `index.html` existed and was newer than the sources.
  - Fix: `start.sh` treats an empty or incomplete build as missing (`./start.sh check-build` shows why), checks
    even when the server is already running, and flushes a new build to disk; the server explains an empty build.
  - If it happens again: `./start.sh check-build`, then `./start.sh` (or `cd web && npm run build`), then reload the tab.
- **Menu launch, page not rebuilt.**
  - Symptom: changes to `web/src` worked from a terminal but not from the menu entry.
  - Cause: the menu does not read `~/.bashrc`, so `/usr/bin/npm` ran with node 18, which Vite 8 refuses.
  - Fix: `start.sh` now requires node 20.19 or 22.12 and later, and loads nvm when needed.
- **Clicks and zooms landed on the wrong panel.**
  - Symptom: this happened only when a panel outside the grid was listed before the clicked one.
  - Cause: the preview numbered only the drawn panels, while the editor counts all of them.
  - Fix: the panel is now found by (row, col).
- **"Both" export drew the S-factor with the cross section's y limits.**
  - Symptom: the S-factor version was empty or clipped.
  - Cause: the cross section's limits were reused for the other quantity. They are now dropped for it.
- **SVG and PDF differed on every export** of the same layout.
  - Cause: timestamps and matplotlib's random SVG ids. Both are now fixed.
- **A widths table with zero-width channels did not compile.** The cause was a bare `0` in a math column.
- **Scroll bars invisible in Firefox, and an old tab still not scrolling after the fix.**
  - Symptom: after the height fix below, the Figure tab still "did not scroll" in Firefox.
  - Causes:
    - the open tab had never been reloaded, so it was still running the old code;
    - GNOME's overlay scrolling (which Firefox follows) hides native scroll bars until you scroll, so CSS such as
      `overflow-y: scroll` shows nothing. The earlier fix had been checked only in Chrome.
  - Fix:
    - `ScrollPane.jsx` draws its own always-visible bars (drag the thumb, click the track; the wheel works as before);
    - the page announces a new build.
  - Checked in headless Firefox 161 (WebDriver BiDi) as well as Chrome.
- **The Figure tab did not scroll.**
  - Symptom: the side panes and the preview could not be scrolled, and their lower parts were cut off.
  - Cause: the tab stays mounted inside a hidden wrapper (to keep its undo history), and that wrapper had no height.
    The grid grew to its content and `main` clipped it.
  - Fix: `.tab-host { height: 100% }`. The scroll check measures each pane's scroll height against the window and moves it with the mouse wheel.
