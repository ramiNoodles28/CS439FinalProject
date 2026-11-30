import math
from dataclasses import replace
from matplotlib.widgets import TextBox, RadioButtons, CheckButtons, Slider, Button
from matplotlib.patches import Rectangle
from core import MAJORS, SIZE_LABELS, A_COLOR, B_COLOR, TEXT, MUTED, GRID, REACH, money

# created dict of all 50 states + DC so any student can pick their home state (not just states in the data)
STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming"}

# created list of state codes sorted by full name, for the dropdown
STATE_ORDER = sorted(STATE_NAMES, key=lambda code: STATE_NAMES[code])

# created dict for the label of each priority weight
WEIGHT_LABELS = {"aff": "Cost", "earn": "Earnings", "grad": "Grad rate", "adm": "Admit odds", "size": "Size"}

# common search nicknames/aliases -> search terms matched against school names
SCHOOL_ALIASES = {
    "ucla": ["university of california-los angeles", "los angeles"],
    "uc berkeley": ["university of california-berkeley", "berkeley"],
    "cal": ["university of california-berkeley", "berkeley"],
    "ucsd": ["university of california-san diego", "san diego"],
    "ucsb": ["university of california-santa barbara", "santa barbara"],
    "uci": ["university of california-irvine", "irvine"],
    "uw": ["university of washington", "seattle"],
    "uw seattle": ["university of washington-seattle", "seattle"],
    "cal poly": ["california polytechnic state university", "san luis obispo"],
    "cal poly slo": ["california polytechnic state university-san luis obispo", "san luis obispo"],
    "asu": ["arizona state university", "tempe"],
    "nyu": ["new york university"],
    "ut austin": ["the university of texas at austin", "austin"],
    "texas": ["the university of texas at austin", "austin"],
    "osu": ["ohio state university", "columbus"],
    "ohio state": ["ohio state university-main campus", "columbus"],
    "penn state": ["pennsylvania state university"],
    "umich": ["university of michigan-ann arbor", "ann arbor"],
    "michigan": ["university of michigan-ann arbor", "ann arbor"],
    "purdue": ["purdue university-main campus", "west lafayette"],
}

# created variables for the budget slider range (typing allows going past the slider)
BUDGET_MIN = 1000
BUDGET_MAX = 100000
BUDGET_STEP = 1000

# created limit for how many schools can be on the list
MAX_SCHOOLS = 10

FONT = 8
PANEL_BG = "#f6f8fb"
ROW_HOVER = "#e6ebf3"


class FastTextBox(TextBox):
    # a TextBox that redraws only itself while typing
    # (matplotlib's TextBox calls canvas.draw() on every key press, click and hover, which redraws every chart)

    def _redraw_only_me(self, method, *args):
        canvas = self.ax.figure.canvas
        if not canvas.supports_blit:
            return method(*args)

        def draw_box(*_args, **_kwargs):
            # put the real draw back first, so anything after this (like a submit) draws normally
            del canvas.draw
            self.ax.figure.draw_artist(self.ax)
            canvas.blit(self.ax.bbox)

        # swapped canvas.draw for one call so the TextBox's own draw only redraws this box
        canvas.draw = draw_box
        try:
            return method(*args)
        finally:
            if "draw" in vars(canvas):
                del canvas.draw

    def _rendercursor(self):
        return self._redraw_only_me(super()._rendercursor)

    def stop_typing(self):
        return self._redraw_only_me(super().stop_typing)

    def _motion(self, event):
        return self._redraw_only_me(super()._motion, event)


class ProfileMenu:
    def __init__(self, store, schools):
        self.store = store
        self.schools = schools

        # created variable for whether the state dropdown is open
        self.popup_open = False

        # created list of school indices currently shown in the list rows (one per row)
        self.row_idx = []

        # created variable for what the list rows are showing: "list" (my schools) or "suggest" (search matches)
        self.mode = "list"

        # created dict of changes made in the menu that haven't been applied yet (field name -> new value)
        self.draft = {}

    # ================================================================ build
    def build(self, fig, spec):
        self.fig = fig

        # created variables for the slot's position in figure coordinates
        box = spec.get_position(fig)
        self.x0 = box.x0
        self.w = box.width
        self.y = box.y1
        self.bottom = box.y0

        # created column where widgets start, leaving room for labels on the left
        self.wx = self.x0 + self.w * 0.40
        self.ww = self.w * 0.56

        # created list of every widget so I can turn them off while the state dropdown is open
        # (I set widget.active instead of set_active(), since radio/check buttons use set_active() to pick an option)
        self.widgets = []

        # created list of every axes and text in the menu, in drawing order, so I can redraw just the menu
        self.menu_artists = []

        # drew light panel behind the whole menu
        bg = self._axes([box.x0, box.y0, box.width, box.height])
        self.bg = bg
        bg.set_facecolor(PANEL_BG)
        bg.set_xticks([])
        bg.set_yticks([])
        for sp in bg.spines.values():
            sp.set_color(GRID)
        bg.set_zorder(-1)

        state = self.store.state
        self._header("My Profile", 0.032, big=True)
        self._build_home_state(state)
        self._build_tests(state)
        self._build_budget(state)
        self._build_radios(state)
        self._build_priorities(state)
        self._build_schools(state)

        # created status line at the bottom for confirmations and input errors
        self.status = self._text(self.x0 + self.w * 0.04, self.bottom + 0.008, "", fontsize=7,
                               color=MUTED, va="bottom")

        self._build_apply_row()

        # built the dropdown last so it draws on top of everything else
        self._build_state_popup(state)
        fig.canvas.mpl_connect("button_press_event", self._on_press)

    # ---------------------------------------------------------------- layout helpers
    def _axes(self, rect, **kwargs):
        # added an axes to the figure and remembered it as part of the menu
        ax = self.fig.add_axes(rect, **kwargs)
        self.menu_artists.append(ax)
        return ax

    def _text(self, x, y, text, **kwargs):
        # added a figure text and remembered it as part of the menu
        t = self.fig.text(x, y, text, **kwargs)
        self.menu_artists.append(t)
        return t

    def _take(self, h, gap=0.006):
        # moved down the panel and returned the bottom y of the next row
        self.y = self.y - h - gap
        return self.y

    def _header(self, text, h, big=False):
        y = self._take(h)
        size = 12 if big else 9
        self._text(self.x0 + self.w * 0.04, y + h * 0.3, text, fontsize=size,
                      fontweight="bold", color=TEXT)
        return y

    def _label(self, text, y, h):
        # drew left-side label for a widget row
        return self._text(self.x0 + self.w * 0.04, y + h / 2, text, fontsize=FONT,
                             color=MUTED, va="center")

    def _inline_err(self, x, y, h):
        return self._text(x, y + h / 2, "", fontsize=6.5, color=REACH, va="center")

    def _text_box(self, rect, initial):
        box = FastTextBox(self._axes(rect), "", initial=initial)
        box.text_disp.set_fontsize(FONT)
        self.widgets.append(box)
        return box

    # ---------------------------------------------------------------- home state
    def _build_home_state(self, state):
        h = 0.028
        y = self._take(h)
        self.state_row_y = y
        self._label("Home state", y, h)

        ax = self._axes([self.wx, y, self.ww, h])
        self.state_button = Button(ax, self._state_text(state.st), color="white", hovercolor=ROW_HOVER)
        self.state_button.label.set_fontsize(FONT)
        for sp in ax.spines.values():
            sp.set_color(MUTED)
        self.state_button.on_clicked(self._toggle_popup)
        self.widgets.append(self.state_button)

    def _state_text(self, code):
        return f"{STATE_NAMES[code]} ({code}) ▾"

    def _build_state_popup(self, state):
        # created dropdown as one axes with a 2-column grid of state names, hidden until clicked
        self.popup_cols = 2
        self.popup_rows = (len(STATE_ORDER) + 1) // 2
        row_h = 0.0145
        height = self.popup_rows * row_h
        top = self.state_row_y - 0.002

        self.popup_ax = self._axes([self.x0 + self.w * 0.03, top - height, self.w * 0.94, height])
        self.popup_ax.set_zorder(50)
        self.popup_ax.set_xlim(0, self.popup_cols)
        self.popup_ax.set_ylim(self.popup_rows, 0)
        self.popup_ax.set_xticks([])
        self.popup_ax.set_yticks([])
        self.popup_ax.set_facecolor("white")
        for sp in self.popup_ax.spines.values():
            sp.set_color(MUTED)

        # created dict of the highlight box behind each state so I can mark the current one
        self.popup_cells = {}
        for k, code in enumerate(STATE_ORDER):
            col = k // self.popup_rows
            row = k % self.popup_rows
            cell = Rectangle((col, row), 1, 1, color=A_COLOR, alpha=0.15, visible=False)
            self.popup_ax.add_patch(cell)
            self.popup_cells[code] = cell
            self.popup_ax.text(col + 0.05, row + 0.5, f"{STATE_NAMES[code]} ({code})",
                               fontsize=6.5, color=TEXT, va="center")

        self.popup_ax.set_visible(False)

    def _toggle_popup(self, _event):
        if self.popup_open:
            self._close_popup()
        else:
            self._open_popup()

    def _open_popup(self):
        # highlighted the current state and turned off the widgets under the dropdown
        for code, cell in self.popup_cells.items():
            cell.set_visible(code == self._view().st)
        for widget in self.widgets:
            widget.active = False
        self.popup_open = True
        self.popup_ax.set_visible(True)
        self._redraw_menu()

    def _close_popup(self):
        self.popup_open = False
        self.popup_ax.set_visible(False)
        for widget in self.widgets:
            widget.active = True

        # re-synced everything, which re-hides empty school rows, re-locks Size and sets the apply buttons
        self._sync(self._view())
        self._redraw_menu()

    def _on_press(self, event):
        # picked a state if the click is inside the open dropdown, otherwise just closed it
        if not self.popup_open:
            return

        inside = self.popup_ax.contains(event)[0]
        if inside and event.xdata is not None and event.ydata is not None:
            col = int(event.xdata)
            row = int(event.ydata)
            k = col * self.popup_rows + row
            if 0 <= k < len(STATE_ORDER):
                code = STATE_ORDER[k]
                self._close_popup()
                self._ok(f"home state set to {STATE_NAMES[code]}")
                self._stage(st=code)
                return
        self._close_popup()

    # ---------------------------------------------------------------- SAT / ACT
    def _build_tests(self, state):
        self._header("Test scores", 0.02)
        h = 0.026

        # created one checkbox + one text box per test, so the user can use SAT, ACT, both, or neither
        y = self._take(h)
        self.sat_check = self._test_check("SAT", state.use_sat, y, h)
        self.sat_box = self._text_box([self.wx, y, self.ww * 0.42, h], str(state.sat))
        self.sat_err = self._inline_err(self.wx + self.ww * 0.45, y, h)
        self.sat_err.set_color(MUTED)
        self.sat_err.set_text("400-1600")
        self.sat_check.on_clicked(self._on_test_check)
        self.sat_box.on_submit(self._on_sat)

        y = self._take(h)
        self.act_check = self._test_check("ACT", state.use_act, y, h)
        self.act_box = self._text_box([self.wx, y, self.ww * 0.42, h], str(state.act))
        self.act_err = self._inline_err(self.wx + self.ww * 0.45, y, h)
        self.act_err.set_color(MUTED)
        self.act_err.set_text("1-36")
        self.act_check.on_clicked(self._on_test_check)
        self.act_box.on_submit(self._on_act)

    def _test_check(self, name, on, y, h):
        ax = self._axes([self.x0 + self.w * 0.02, y, self.w * 0.34, h], frameon=False)
        check = CheckButtons(ax, [name], [on], check_props={"facecolor": A_COLOR}, useblit=False)
        check.drawon = False
        check.labels[0].set_fontsize(FONT)
        self.widgets.append(check)
        return check

    # ---------------------------------------------------------------- budget
    def _build_budget(self, state):
        h = 0.026
        y = self._take(h, gap=0.012)
        self._label("Budget / yr", y, h)
        self.budget_box = self._text_box([self.wx, y, self.ww * 0.56, h], money(state.budget))
        self.budget_err = self._inline_err(self.wx + self.ww * 0.59, y, h)
        self.budget_box.on_submit(self._on_budget_box)
        self.budget_box.on_text_change(self._keep_dollar_sign)

        # created slider under the text box, both set the same budget
        h = 0.018
        y = self._take(h, gap=0.004)
        ax = self._axes([self.wx, y, self.ww, h])
        self.budget_slider = Slider(ax, "", BUDGET_MIN, BUDGET_MAX,
                                    valinit=min(max(state.budget, BUDGET_MIN), BUDGET_MAX),
                                    valstep=BUDGET_STEP, color=A_COLOR, track_color=GRID)
        self.budget_slider.valtext.set_visible(False)
        self.budget_slider.vline.set_visible(False)
        self.budget_slider.drawon = False
        self.budget_slider.on_changed(self._on_budget_slider)
        self.widgets.append(self.budget_slider)

    # ---------------------------------------------------------------- major / size
    def _build_radios(self, state):
        # created list of major keys so a radio index maps back to 'any' / 'c11' / 'c14' / 'c52'
        self.major_keys = ["any"] + list(MAJORS)
        major_labels = ["Any"] + list(MAJORS.values())

        self._header("Intended major", 0.02)
        h = 0.064
        y = self._take(h, gap=0)
        ax = self._axes([self.x0 + self.w * 0.04, y, self.w * 0.9, h], frameon=False)
        self.major_radio = RadioButtons(ax, major_labels,
                                        active=self.major_keys.index(state.major),
                                        radio_props={"facecolor": A_COLOR}, useblit=False)
        self.major_radio.on_clicked(self._on_major)

        # created size options with "Any" first, so radio index 0 = None and index k = size k - 1
        self._header("Campus size", 0.02)
        h = 0.076
        y = self._take(h, gap=0)
        ax = self._axes([self.x0 + self.w * 0.04, y, self.w * 0.9, h], frameon=False)
        self.size_radio = RadioButtons(ax, ["Any"] + SIZE_LABELS, active=size_to_radio(state.pref_size),
                                       radio_props={"facecolor": A_COLOR}, useblit=False)
        self.size_radio.on_clicked(self._on_size)

        for radio in (self.major_radio, self.size_radio):
            radio.drawon = False
            self.widgets.append(radio)
            for t in radio.labels:
                t.set_fontsize(FONT)

    # ---------------------------------------------------------------- priorities
    def _build_priorities(self, state):
        y = self._header("Priorities", 0.02)

        # created total next to the header, defaults to 20 each (total 100 across active priorities)
        self.total_text = self._text(self.x0 + self.w * 0.96, y + 0.006, "", fontsize=7,
                                     color=MUTED, ha="right")
        self.weight_err = self._text(self.x0 + self.w * 0.45, y + 0.006, "", fontsize=6.5,
                                     color=REACH, ha="left")

        # created dicts of sliders and text boxes by weight key, each priority moves on its own
        self.sliders = {}
        self.weight_boxes = {}
        self.weight_labels = {}
        h = 0.02
        for key, label in WEIGHT_LABELS.items():
            y = self._take(h, gap=0.005)
            self.weight_labels[key] = self._label(label, y, h)

            ax = self._axes([self.wx, y, self.ww * 0.64, h])
            s = Slider(ax, "", 0, 100, valinit=state.weights[key], valstep=1, color=A_COLOR, track_color=GRID)
            s.valtext.set_visible(False)
            s.vline.set_visible(False)
            s.drawon = False
            s.on_changed(lambda val, k=key: self._on_weight_slider(k, val))
            self.sliders[key] = s
            self.widgets.append(s)

            box = self._text_box([self.wx + self.ww * 0.70, y, self.ww * 0.30, h], str(state.weights[key]))
            box.on_submit(lambda text, k=key: self._on_weight_box(k, text))
            self.weight_boxes[key] = box

    # ---------------------------------------------------------------- schools
    def _build_schools(self, state):
        y = self._header("My schools", 0.02)
        self.count_text = self._text(self.x0 + self.w * 0.96, y + 0.006, "", fontsize=7,
                                     color=MUTED, ha="right")

        # created search box, typing in it shows matching schools in the rows below
        h = 0.026
        y = self._take(h)
        self._label("Search", y, h)
        self.search_box = self._text_box([self.wx, y, self.ww, h], "")
        self.search_box.on_text_change(self._on_search_change)
        self.search_box.on_submit(self._on_search_submit)

        # created as many rows as fit above the status line (up to MAX_SCHOOLS)
        list_bottom = self.bottom + 0.062
        n_rows = MAX_SCHOOLS
        row_h = min(0.019, (self.y - 0.004 - list_bottom) / n_rows)

        # created hint shown when the list is empty
        self.hint = self._text(self.x0 + self.w * 0.5, self.y - 0.04, "", fontsize=7.5,
                               color=MUTED, ha="center", va="center")

        # created one name button and one remove (x) button per row
        self.name_buttons = []
        self.remove_buttons = []
        for k in range(n_rows):
            y = self._take(row_h, gap=0)
            name_ax = self._axes([self.x0 + self.w * 0.03, y, self.w * 0.80, row_h * 0.92])
            name_btn = Button(name_ax, "", color=PANEL_BG, hovercolor=ROW_HOVER)
            name_btn.label.set_fontsize(FONT)
            name_btn.label.set_horizontalalignment("left")
            name_btn.label.set_x(0.03)
            name_btn.on_clicked(lambda _e, row=k: self._on_row_click(row))

            x_ax = self._axes([self.x0 + self.w * 0.84, y, self.w * 0.12, row_h * 0.92])
            x_btn = Button(x_ax, "×", color=PANEL_BG, hovercolor="#f7dede")
            x_btn.label.set_fontsize(9)
            x_btn.label.set_color(MUTED)
            x_btn.on_clicked(lambda _e, row=k: self._on_remove_click(row))

            # hid the black borders so the rows look like a list instead of a stack of buttons
            for ax in (name_ax, x_ax):
                for sp in ax.spines.values():
                    sp.set_visible(False)

            self.name_buttons.append(name_btn)
            self.remove_buttons.append(x_btn)
            self.widgets.append(name_btn)
            self.widgets.append(x_btn)

    def _refresh_rows(self):
        # showed search matches while the user is typing, otherwise showed their schools
        query = self.search_box.text.strip()
        if query != "":
            self._show_suggestions(query)
        else:
            self._show_list()

    def _show_list(self):
        self.mode = "list"
        state = self._view()
        self.row_idx = list(state.selected)

        if len(self.row_idx) == 0:
            self.hint.set_text("Search above to add schools")
        else:
            self.hint.set_text("")

        # created list of the two compared schools so I can color them like the head-to-head chart
        pair = list(state.pair)

        for k in range(len(self.name_buttons)):
            if k < len(self.row_idx):
                idx = self.row_idx[k]
                s = self.schools.iloc[idx]
                color = TEXT
                weight = "normal"
                if len(pair) > 0 and idx == pair[0]:
                    color = A_COLOR
                    weight = "bold"
                elif len(pair) > 1 and idx == pair[1]:
                    color = B_COLOR
                    weight = "bold"
                self._show_row(k, f"{s['ab']} ({s['st']})", color, weight, show_x=True)
            else:
                self._hide_row(k)

    def _show_suggestions(self, query):
        self.mode = "suggest"
        selected = self._view().selected
        self.row_idx = search_schools(self.schools, query, len(self.name_buttons))

        if len(self.row_idx) == 0:
            self.hint.set_text(f"No schools match 
