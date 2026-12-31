# Nui in pure Nox — phases 1–5, completion (0.77.0-dev)

A port/reimplementation of the CUI immediate-mode UI design
(yappologistic/CUI, MIT) **purely in Nox**. This is not bindings:
no CUI C code is linked, copied, or shipped. Layout, components,
animation, text measurement/rendering, and the software renderer
are `.nx` sources under `std/nui/`. The only extern calls are the
operating-system seams (X11 window/events/presentation,
Windows/macOS seam declarations, libm `sqrt`), audited below.

Attribution: CUI design/behavior reference © The CUI authors,
MIT License. Embedded glyph alpha data was generated from
Inter-Medium (SIL Open Font License 1.1) at a 40 px master size;
icons are vector-drawn in Nox code (no icon font). Since 0.104,
Arabic/Persian presentation-form glyphs are generated from
Noto Naskh Arabic Regular and colour emoji glyphs from
Noto Color Emoji, both SIL Open Font License 1.1
(tools/gen_nui_glyphs.py regenerates std/nui/glyphs.nx; the
fonts are not needed to build). The Nox port itself is
MIT, like the rest of the
standard library.

Renamed in 0.65: the library was called CUI in 0.63/0.64
(`std/cui/`, `cui_` API); it is now **Nui** (`std/nui/`,
`nui_` API, `Nui` context). Attribution to yappologistic/CUI
above is unchanged. See MIGRATION.md.

## Modules

Phase 4 split the former 5,573-line `nui.nx` into layered
modules by responsibility (see STYLE.md): each layer is one
class extending the previous, `protected` is the layer
interface, imports form an acyclic chain, every module is under
1,200 lines (machine-checked in `tests/nui.py`), and the split
is behavior-identical (deterministic render hashes unchanged).
The public API is unchanged: import the facade, use `Nui`.

| Module | Lines | Contents |
|---|---:|---|
| `std/nui/nui.nx` | 34 | Facade: `class Nui extends NuiComplete3` |
| `std/nui/core.nx` | 555 | `NuiCore`: context, frame lifecycle, layout, input, hover/active/focus, springs, draw primitives |
| `std/nui/basics.nx` | 688 | `NuiBasics`: text, buttons, toggle/checkbox/radio/slider, card, badge/tag, progress |
| `std/nui/overlays.nx` | 523 | `NuiOverlays`: dialog, tooltip, menu, popover, sheet, toast, command palette (deferred draw) |
| `std/nui/inputs.nx` | 863 | `NuiInputs`: text area/fields, select/combobox/multi/tags, segmented, stepper, rating, OTP, date/time/color/emoji pickers |
| `std/nui/navigation.nx` | 216 | `NuiNavigation`: tabs, sidebar, breadcrumb, pagination, accordion, tree |
| `std/nui/data.nx` | 748 | `NuiData`: table, virtualized grid, tree table, file browser, list, timeline, stat card, avatar, carousel |
| `std/nui/charts.nx` | 549 | `NuiCharts`: line/area/bar/donut/pie/sparkline/gauge/candlestick/heatmap/scatter/radar/funnel |
| `std/nui/code.nx` | 539 | `NuiCode`: code block/editor, diff, markdown, JSON viewer, log console, terminal |
| `std/nui/planning.nx` | 394 | `NuiPlanning`: kanban, calendar month/week, gantt, node editor |
| `std/nui/chrome.nx` | 530 | `NuiChrome`: money field, shortcut recorder, dropzone, date range, split/toggle buttons, menu/tool/status bars, document tabs, docking, guided tour, canvas 2D API |
| `std/nui/conversation.nx` | 429 | `NuiConversation`: chat bubble/message, composer, comment, reasoning/tool-call cards, agent plan, sources/citations, voice recorder/note/session (drawn UI only, no audio capture) |
| `std/nui/devtools.nx` | 462 | `NuiDevtools`: trace viewer, network waterfall, flame graph, dependency/commit graphs, CI pipeline, test explorer, regex tester (std/nx `re`), query builder, hex viewer |
| `std/nui/creative.nx` | 736 | `NuiCreative`: knob, fader, gradient/range/step sliders, palette strip, aspect picker, seed field, dot-matrix chart/display, annotation, event track, readout, treemap, sankey, multi-series chart |
| `std/nui/util.nx` | 662 | Shared helpers: text splitting/parsing, icons, trig, formatting |
| `std/nui/complete.nx` | 854 | `NuiComplete`: file dialogs, editable grid, editor find/replace/minimap/multi-cursor, outline/problems |
| `std/nui/complete2.nx` | 987 | `NuiComplete2`: zoomable/crosshair charts, kanban/node editing, image/audio/video/map drawn subsets |
| `std/nui/complete3.nx` | 1041 | `NuiComplete3`: streaming chat, emoji full picker (real colour glyphs), clipboard/IME/a11y/HiDPI/RTL subsets, remaining chrome |
| `std/nui/glyphs.nx` | 841 | GENERATED (tools/gen_nui_glyphs.py): 502 Arabic/Persian/Latin alpha glyphs + 82 palette colour emoji + 13 clusters + shaping form tables (Noto, OFL 1.1) |
| `std/nui/textshape.nx` | 368 | Arabic/Persian contextual shaping, lam-alef, ZWNJ/ZWJ, marks, basic bidi visual order |
| `std/nui/platform_win.nx` | 60 | Windows Win32 seam declarations (cross-compile checked; native execution not claimed) |
| `std/nui/platform_mac.nx` | 38 | macOS host seam declarations (cross-compile checked; native execution not claimed) |
| `std/nui/render.nx` | 1110 | `NuiCanvas` ARGB framebuffer: clipping, alpha blending, rounded rects/borders/shadows, circles/rings/lines, scaled text, image blit, deterministic PNG (stored DEFLATE) / PPM output, framebuffer hash |
| `std/nui/font.nx` | 185 | Embedded Inter-Medium glyph atlas (ASCII 32–126, 4-bit alpha), UTF-8 decoding, glyph lookup |
| `std/nui/theme.nx` | 90 | ARGB color helpers, light/dark theme tokens, 8 accents (neutral, violet, blue, green, amber, orange, coral, rose) |
| `std/nui/osdepth.nx` | 326 | OS depth pure logic (0.105): a11y tree, IME composition, uri-list, target negotiation |
| `std/nui/gpu.nx` | 250 | GLX/OpenGL textured-quad present + readback pixel-diff, software fallback (0.106, opt-in, link -lGL) |
| `std/nui/platform_x11.nx` | 751 | X11 window/event/presentation + OS depth seam: clipboard/XDND/IME/a11y executed (0.105) |

Import as `import "std:nui/nui";` in packages (the `nx` launcher
stages `std/` recursively since 0.63) or
`import "std/nui/nui.nx";` from the tree root.

## Example

```Nox
import "std:nui/nui";

let ui = Nui(420, 300, 2.0);
let notifications = true;
let clicks = 0;
ui.begin_frame(nui_input_idle());
ui.column_begin(32.0, 16.0);
ui.heading("Hello, Nui", 2);
ui.secondary("A native window, a few components and no dependencies.");
notifications = ui.toggle("Notifications", notifications);
ui.row_begin(8.0);
if ui.button_primary("Click me") { clicks = clicks + 1; }
ui.text("Clicked 0 times");
ui.row_end();
ui.column_end();
ui.end_frame();
ui.save_png("nui-hello.png");
```

State lives in your variables (immediate mode): `toggle`,
`checkbox`, and `slider` return the new value; `button*` returns
true on the click frame (press inside, release inside);
`text_field` returns the possibly edited text as an owned
`String`. Keyboard: Tab cycles focus, Enter/Space activates,
arrows adjust a focused slider, text fields support cursor,
selection (Shift+arrows, select-all), Backspace/Delete/Home/End.

Phase 2 APIs: option lists are newline-separated strings
(`"Apple\nBanana"`) because resource parameters transfer
ownership in Nox, so an encoded list can be passed every frame
without consuming the app's collections. `multi_select` state is
one `'1'`/`'0'` character per option; `tags_input` state is the
newline-separated tag text; both return the updated `String`.
Dropdowns/menus/palette/popover are deferred overlays drawn in
`end_frame` above later content; a choice is delivered to the
owning widget on the next frame. One popup is open at a time.
`NuiInput` gained `mouse_right_pressed` (context menus); the X11
seam translates button 3. `dialog_begin` now also closes on
Escape, scrim click, or its x button.

Windowed (X11, Linux): see `projects/nui-hello/window.nx`.
Build from the tree root and link libX11:

```
./nxc-self obj projects/nui-hello/window.nx -O2 -o /tmp/hello.o
cc /tmp/hello.o std/host.c -lX11 -lm -lcrypto -o /tmp/hello
/tmp/hello :0
```

Headless examples (deterministic PNG): `projects/nui-hello`
and `projects/nui-todo`, run with `../../nx run` in each folder.

## Components done (phases 1–5, about 210 kinds)

Phase 1 — text: `heading` (3 levels), `text`, `secondary`
(wrapping), `label`, `paragraph` (word wrap). Actions: `button`,
`button_primary`, `button_ghost`, `button_danger`,
`button_variant`, `icon_button` (now 20 vector-drawn icons).
Selection: `toggle` (Nui's switch; `switch` is a Nox keyword),
`checkbox`, `radio`, `slider`. Feedback/data: `progress`,
`badge`, `tag`, `separator`, `card` (begin/end), `tooltip`
(hover-delayed), `dialog` (begin/end, scrim + panel), `scroll`
region (begin/end, wheel, scrollbar). Input: `text_field` /
`text_field_w`. Core: column/row layout, `spacer`,
`flex_spacer`, spring animation (`animate`), light/dark themes
+ 8 accents, deterministic headless rendering.

Phase 2 inputs: `text_area` (multiline editing, line cursor
movement, scroll-follow), `number_field` (step buttons, arrows,
wheel), `search_field` (icon + clear), `select`, `combobox`
(query filtering), `multi_select` (checklist dropdown),
`tags_input` (chips, Enter/comma add, x remove), `segmented`,
`stepper`, `rating`, `otp_field`.
Phase 2 pickers: `date_picker` (calendar grid, month navigation,
other-month days; `nui_weekday`/`nui_days_in_month` helpers),
`time_picker` (hour/minute steppers, wrap), `color_picker`
(swatches + RGB sliders), `emoji_picker` (12 faces; real colour
emoji glyphs since 0.104).
Phase 2 navigation/overlays: `tabs`, `sidebar`, `breadcrumb`,
`pagination`, `accordion`, `tree_node`, `menu`, `context_menu`
(right-press), `command_palette` (fuzzy subsequence scoring,
`nui_fuzzy_score`), `popover`, `sheet_begin`/`sheet_end`
(drawer + scrim), `toast`, `alert`, dialog close affordances.

Phase 3 data: `table` (header-click sort, row select, wheel
scroll), `data_grid` (virtualized — only visible rows drawn,
filter substring, header sort with cached sorted order, column
resize drag, scrollbar), `tree_table` (depth/label/value rows,
expand state string), `list_view`, `file_browser` (entries the
app lists via std/nx `os_listdir`; double-click reported by
`file_browser_opened()`), `description_list`, `timeline`,
`stat_card`, `avatar`/`avatar_group`, `empty_state`, `skeleton`,
`spinner`, `divider`/`divider_vertical`, `carousel`.
Rows are newline-separated with tab-separated cells; chart
values are comma-separated doubles.
Phase 3 charts (pure Nox drawing, hover tooltips, axes/labels/
legend): `line_chart`, `area_chart`, `bar_chart`,
`donut_chart`, `pie_chart`, `sparkline`, `gauge`,
`candlestick` (OHLC lines), `heatmap`, `scatter`, `radar`,
`funnel`. Trig is pure Nox (Taylor + range reduction) so no
libm sin/cos extern was added.
Phase 3 code/text: `code_block` (line numbers, syntax
highlight subset), `code_editor` (cursor, shift-selection,
typing, click-to-place, scroll-follow), `diff_viewer` (LCS
line diff), `markdown_view` (headings/lists/quote/fence/rule,
bold markers stripped), `json_viewer` (pretty-print + colors;
validate with std/nx `json_loads` in the app), `log_console`
(level colors), `terminal` (scrollback + prompt, Enter submits).
Phase 3 planning: `kanban` (drag cards between columns),
`calendar_month` (events per day), `calendar_week` (hour grid
8:00–20:00), `gantt` (progress bars, today line),
`node_editor` (draggable nodes, bezier edges; subset).

Examples: `projects/nui-hello`, `projects/nui-todo`,
`projects/nui-gallery` (light + dark showcase),
`projects/nui-settings` (form), `projects/nui-dashboard`
(KPIs + charts + table), `projects/nui-data` (2,000-row grid,
tree, file browser, kanban, gantt, node editor),
`projects/nui-code` (editor, diff, JSON, markdown, log,
terminal).

Phase 4 chrome/basics: `money_field` (steppers, currency),
`shortcut_recorder` (key capture state machine), `dropzone`
(click target; no OS drag-and-drop), `date_range_picker`,
`split_button`, `toggle_button`, `menu_bar`, `toolbar`,
`status_bar`, `document_tabs` (+ `document_tab_closed`),
`docking_panels` (tabbed dock basics), `guided_tour`, canvas
2D API (`canvas_begin/end/fill/rounded/circle/ring/line/text`).
Phase 4 conversation/AI: `chat_bubble`, `chat_message`,
`composer` (Enter/Send submit), `comment`, `reasoning_card`,
`tool_call_card`, `agent_plan`, `source_list`,
`citation_chip`, `voice_recorder`, `voice_note`,
`voice_session` — voice components draw UI only; there is no
audio capture or playback.
Phase 4 devtools: `trace_viewer`, `network_waterfall`,
`flame_graph`, `dependency_graph`, `commit_graph`,
`ci_pipeline`, `test_explorer`, `regex_tester` (evaluated with
std/nx `re` each frame, match highlighted), `query_builder`,
`hex_viewer`.
Phase 4 creative/instruments: `knob`, `fader`,
`gradient_slider` (+ `nui_gradient_color`), `range_slider`,
`step_slider`, `palette_strip`, `aspect_picker`, `seed_field`,
`dot_matrix_chart`, `dot_matrix_display` (3x5 dot glyphs),
`annotation`, `event_track`, `readout`, plus charts
`treemap`, `sankey`, `multi_series_chart`.

Examples add: `projects/nui-chat` (assistant app),
`projects/nui-devtools`, `projects/nui-gallery2` (chrome +
creative showcase).


Phase 5 completion (+72 kinds, about 210 total):
`file_dialog_open`/`file_dialog_save`/`folder_picker`/
`recent_files`, `grid_editor` (multi-select checkboxes,
pinned/frozen columns, typing edits), `column_chooser`,
`filter_bar`, `bulk_action_bar`, `export_menu`, `row_detail`;
`find_bar`, `replace_bar`, `editor_minimap`,
`multi_cursor_editor`, `outline_view`, `problems_panel`,
`snippet_picker`; `zoomable_chart` (wheel zoom, drag pan,
crosshair tooltip), `candlestick_interactive`, `box_plot`,
`bullet_chart`, `waterfall_chart`, `chart_legend`,
`slope_chart`, `contribution_heatmap`, `time_range_picker`,
`image_viewer`, `audio_waveform`, `video_player`, `map_view`
(drawn subsets — media/tile seams are remainder);
`kanban_card_detail`, `kanban_add_card`, `node_editor_ports`
(connect-by-drag, zoom/pan), `node_minimap`, `milestone_list`,
`capacity_bar`, `tab_overflow`, `split_view`,
`breadcrumb_overflow`; `streaming_text`, `attachment_list`,
`reaction_bar`, `typing_indicator`, `mention_picker`,
`slash_menu`, `message_actions`, `thread_view`;
`emoji_picker_full` (categories/search/recent, real colour emoji glyphs),
`sticker_picker`, `icon_picker`, `font_picker`,
`language_picker`; `clipboard_field` (in-app buffer),
`ime_composition` (preedit display), `a11y_label`,
`hidpi_picker`, `renderer_status`, `rtl_text` (Arabic/Persian
shaping `nui_arabic_shape` + basic bidi `nui_bidi_visual`,
real presentation-form glyphs since 0.104),
`font_weight_picker`, `drag_drop_target` (in-app);
`window_controls`, `resize_handle`, `notification_center`,
`command_bar`, `ribbon`, `property_grid`, `wizard_steps`,
`shortcuts_dialog`, `about_dialog`, `theme_editor`,
`onboarding_checklist`, `settings_search`.
Examples add: `projects/nui-complete`, `projects/nui-editor2`,
`projects/nui-files`.

## Coverage vs Nui (~210 components)

About 210 component kinds done (138 through phase 4, +72 in
phase 5 completion). The component count is complete; what
remains is platform/media depth, honestly labelled:

- Text: real Arabic/Persian + emoji glyphs landed in 0.104
  (502 alpha glyphs, 82 colour emoji + 13 ZWJ/flag/skin-tone
  clusters — labelled subsets; other sequences render as base glyphs,
  bidi is one RTL level, no explicit embeddings), font
  weights/styles, full Unicode shaping (Indic etc.) remain.
- Platform: native Windows/macOS presentation loops (seam
  declarations cross-compile checked only), WM_DELETE protocol,
  OS clipboard/IME/drag-and-drop, accessibility tree export,
  HiDPI auto-detection, GPU renderer.
- Media: audio capture/playback, video decoding, map tiles,
  image decoding beyond PNG/PPM output.
- Depth: grid column pinning is first-N frozen columns;
  editor multi-cursor is caret-set editing, not full
  selection-per-cursor.

## Pure-Nox audit (extern list)

All `std/nui/*.nx` layer/helper modules: **no externs**
(machine-checked: `nui-extern-audit` in `tests/nui.py`). One
transitive exception since 0.66: `devtools.nx` imports std/nx
`re` for `regex_tester`, and std/nx's host seam declares
`nx_byte` (implemented in `std/host.c`, the same hosted-services
boundary as the rest of std/nx). Windowed programs therefore
link `std/host.c` alongside `-lX11 -lm -lcrypto`; headless programs get
it from the driver automatically.
`std/nui/render.nx`: `sqrt` (libm) only.
`std/nui/platform_win.nx`: Win32 seam declarations only
(GetModuleHandleA, CreateWindowExA, message loop, GDI
presentation, clipboard) — COFF object cross-compile checked
in tests; no native Windows execution claimed.
`std/nui/platform_mac.nx`: `nui_mac_*` host seam declarations
plus clock_gettime/usleep — Mach-O object cross-compile
checked (x86_64 + arm64); no native macOS execution claimed.
`std/nui/platform_x11.nx` (OS seam, no UI logic): `clock`,
`sched_yield`, `XOpenDisplay`, `XDefaultRootWindow`,
`XCreateSimpleWindow`, `XSelectInput`, `XMapWindow`,
`XStoreName`, `XCreateGC`, `XCreatePixmap`, `XFreePixmap`,
`XSetForeground`, `XFillRectangle`, `XCopyArea`, `XFlush`,
`XPending`, `XNextEvent`, `XLookupString`, `XCloseDisplay`.
Presentation is run-length `XFillRectangle` into an off-screen
pixmap plus `XCopyArea`, because the Nox FFI boundary passes
scalars/strings only (SEMANTICS S7.1a), so an XImage data
pointer cannot cross it. Display name is explicit
(`nui_window_open_display`) because `getenv` string results are
rejected at the same boundary; `nui_window_open` tries `:0`/`:1`.

## Performance (measured, this machine)

Gallery scene (heading, card, toggle, slider, progress,
buttons) at 460×420 logical, scale 2: phase 1 measured about
34 ms/frame build+paint; phase 2 about 7 ms/frame; phase 3
measures **5.50 ms/frame** in `tests/nui.py` (shared 1.5-CPU
cell; CUI's C renderer reports 0.09–0.75 ms/frame). Dashboard
scene (1120×780 @1x: stat cards, gauge, area + donut charts,
table) measures **12.67 ms/frame** over 60 frames. Optimizations, all pure Nox:
span fills for rounded-rect/circle interiors (only the ~2 px
antialiased edge band evaluates the distance field, same cover
math — identical pixels), border/ring band culling, clipped
span blending with exact division-free /255, shadow drawn as
cumulative-alpha bands + one interior fill instead of six
full-area blends, and a scaled-glyph alpha cache keyed by
(code, size, exact sub-pixel origin) storing the exact bilinear
doubles. Pixel-hash changes vs phase 1: only shadow band
antialiasing/alpha rounding (gallery-scene hash changed;
shape/text pixels are identical, verified by hash before the
shadow change). Headless screenshots are byte-deterministic
across runs (framebuffer hash checked in tests).

## Limits

Trusted-input language limits apply (guard budgets, 256-module /
4 MiB combined-source caps since 0.107 — the Nui modules plus an app are
well inside both). Frontend-only: the C seed subset (SEMANTICS
S9) does not include generic classes, so Nui does not build
with the seed. Card/dialog heights settle one frame after first
use (content-driven height in immediate mode).
