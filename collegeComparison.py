from matplotlib.patches import Rectangle, FancyBboxPatch

# Colors and helper functions shared with the rest of the dashboard
from core import TEXT, MUTED, GRID, CHANCE_COLOR, SIZE_LABELS
from core import money, pct, tuition_for, chance, size_index, test_sat

# Same font sizes as Cost vs Earnings so the titles match
from cost_earnings import FONT

METRICS = [
    ("Sticker tuition", "tuition", "money", False, 0, 75000),
    ("Earnings (10 yr)", "earn", "money", True, 0, 130000),
    ("Graduation rate", "gr", "pct", True, 0, 100),
    ("Retention rate", "ret", "pct", True, 0, 100),
    ("Admit rate", "adm", "pct", True, 0, 100),
    ("Average SAT", "sat", "num", True, 400, 1600),
    ("Student to Faculty", "sfr", "ratio", False, 0, 30),
]

GAP = 0.03

# How far to move the section left, closer to Cost vs Earnings (fraction of the window width)
SHIFT_LEFT = 0.035


class CollegeComparison:
    def __init__(self, store, schools):
        self.store = store
        self.schools = schools

    def build(self, fig, spec):
        # Same top/bottom split as Cost vs Earnings so the two titles line up
        outer = spec.subgridspec(2, 1, height_ratios=[2.4, 9], hspace=.14)
        subgrid = outer[1].subgridspec(2, 1, hspace=0.06, height_ratios=[6, 2.3])

        # Title, with the click hint under it (the draw methods fill in the hint)
        self.top = fig.add_subplot(outer[0])
        self.top.axis("off")
        self.top.text(0, .96, "Head-to-Head", fontsize=FONT["title"], fontweight="bold", va="top",
                      transform=self.top.transAxes)
        self.hint = self.top.text(0, .64, "", fontsize=FONT["sub"], color=MUTED, va="top",
                                  transform=self.top.transAxes)

        # School name boxes go in the bottom of the title area, where Cost vs Earnings has its buttons
        pos = self.top.get_position()
        self.head = fig.add_axes([pos.x0, pos.y0 - .24 * pos.height, pos.width, .64 * pos.height])
        self.head.axis("off")

        self.ax = fig.add_subplot(subgrid[0, 0])
        self.ax.axis("off")

        self.banner = fig.add_subplot(subgrid[1, 0])
        self.banner.axis("off")

        # Stretch the bars to the same height as the Cost vs Earnings chart, then hang the bottom rows
        # below it so the line above "Your chance" (5% down the banner) is level with that chart's x axis
        chart = outer[1].get_position(fig)
        bottom_h = self.banner.get_position().height
        self.ax.set_position([chart.x0, chart.y0, chart.width, chart.height])
        self.banner.set_position([chart.x0, chart.y0 - .95 * bottom_h, chart.width, bottom_h])

        # Move the whole section left to leave room for the chart on the right
        for part in [self.top, self.head, self.ax, self.banner]:
            pos = part.get_position()
            part.set_position([pos.x0 - SHIFT_LEFT, pos.y0, pos.width, pos.height])

        fig.canvas.mpl_connect("button_press_event", self.on_click)

    def on_click(self, event):
        if event.inaxes is not self.head or event.button != 1:
            return
        if event.xdata is None or len(self.store.state.pair) < 2:
            return

        side = 0 if event.xdata < 0 else 1
        if side != self.store.state.pair_target:
            self.store.update(pair_target=side)

    def get_value(self, school, column, state):
        if column == "tuition":
            return tuition_for(school, state.st)
        if column in ("earn", "gr", "ret", "adm", "sat", "sfr"):
            return school[column]
        raise ValueError(f"Unknown col: {column}")

    def residency_text(self, school, state):
        return "In-state" if state.st == school["st"] else "Out-of-state"

    def size_text(self, school):
        sz = float(school.get("sz", 0) or 0)
        idx = size_index(sz)
        tier = SIZE_LABELS[idx] if 0 <= idx < len(SIZE_LABELS) else ""
        k_str = f"{sz / 1000:.0f}K" if sz > 0 else "—"
        return f"{tier} ({k_str})" if tier else k_str

    def render(self, rows, state):
        self.head.clear()
        self.ax.clear()
        self.banner.clear()
        self.head.axis("off")
        self.ax.axis("off")
        self.banner.axis("off")

        if len(state.pair) < 2 or None in state.pair:
            self.draw_skeleton()
            return

        school_a = self.schools.loc[state.pair[0]]
        school_b = self.schools.loc[state.pair[1]]

        # Each side is colored by that school's chance (Likely green, Target blue, Reach red)
        row_chance = {r.idx: r.chance for r in (rows or [])}
        sat_score = test_sat(state)
        color_a = CHANCE_COLOR[row_chance.get(state.pair[0]) or chance(school_a, sat_score)[1]]
        color_b = CHANCE_COLOR[row_chance.get(state.pair[1]) or chance(school_b, sat_score)[1]]

        self.draw_header(school_a, school_b, state.pair_target, color_a, color_b)
        wins = self.draw_bars(school_a, school_b, state, color_a, color_b)
        self.draw_bottom(school_a, school_b, wins, state, rows)

    def draw_skeleton(self):
        head = self.head
        ax = self.ax
        bottom = self.banner

        head.set_xlim(-1, 1)
        head.set_ylim(0, 1)
        width = 1 - GAP
        head.add_patch(Rectangle((-1, 0.1), width, 0.8, facecolor=GRID, edgecolor="none"))
        head.add_patch(Rectangle((GAP, 0.1), width, 0.8, facecolor=GRID, edgecolor="none"))
        head.text(-1 + 0.04, 0.5, "Select a school", ha="left", va="center", fontsize=9, color=TEXT, alpha=0.6)
        head.text(GAP + width - 0.04, 0.5, "Select a school", ha="right", va="center", fontsize=9, color=TEXT, alpha=0.6)

        ax.set_xlim(-1, 1)
        ax.set_ylim(len(METRICS) - 0.5, -0.5)
        span = 0.62
        bar_h = 0.4
        box = ax.get_window_extent()
        aspect = (len(METRICS) / max(box.height, 1e-9)) / (2 / max(box.width, 1e-9))
        radius = bar_h / 2 / max(aspect, 1e-9)

        for i in range(len(METRICS)):
            label = METRICS[i][0]
            ax.add_patch(FancyBboxPatch((-GAP - span, i + 0.12 - bar_h / 2), span, bar_h,
                                        boxstyle=f"round,pad=0,rounding_size={radius}", mutation_aspect=aspect,
                                        facecolor=GRID, edgecolor="none", alpha=0.6))
            ax.add_patch(FancyBboxPatch((GAP, i + 0.12 - bar_h / 2), span, bar_h,
                                        boxstyle=f"round,pad=0,rounding_size={radius}", mutation_aspect=aspect,
                                        facecolor=GRID, edgecolor="none", alpha=0.6))
            ax.text(0, i - 0.26, label, ha="center", va="center", fontsize=7, fontweight="bold", color=TEXT)
            ax.text(-GAP - span - 0.03, i + 0.12, "—", ha="right", va="center", fontsize=8, color=MUTED)
            ax.text(GAP + span + 0.03, i + 0.12, "—", ha="left", va="center", fontsize=8, color=MUTED)

        bottom.set_xlim(-1, 1)
        bottom.set_ylim(4, 0)
        bottom.axhline(0.2, xmin=0.05, xmax=0.95, color=GRID, linewidth=1)
        for y, label in [(0.8, "Your chance"), (1.7, "Residency"), (2.6, "Campus size")]:
            bottom.text(0, y, label, ha="center", va="center", fontsize=7.5, color=TEXT)
            bottom.text(-0.5, y, "—", ha="center", va="center", fontsize=8, color=MUTED)
            bottom.text(0.5, y, "—", ha="center", va="center", fontsize=8, color=MUTED)
        # Hint under the title for how to fill it in
        self.hint.set_text("Click schools in the ranking to compare them")

    def draw_header(self, school_a, school_b, target, color_a, color_b):
        head = self.head
        head.set_xlim(-1, 1)
        head.set_ylim(0, 1)

        self.draw_name_box(school_a, -1, color_a, "left", target == 0)
        self.draw_name_box(school_b, GAP, color_b, "right", target == 1)

    def draw_name_box(self, school, x, color, align, targeted):
        head = self.head
        width = 1 - GAP
        if targeted:
            head.add_patch(Rectangle((x, 0.1), width, 0.8, facecolor=color, edgecolor="#374151", linewidth=2,
                                     clip_on=False))
        else:
            head.add_patch(Rectangle((x, 0.1), width, 0.8, facecolor=color, edgecolor="none"))

        name = str(school["ab"])
        if len(name) > 20:
            name = name[:17] + "..."

        text_x = x + 0.04 if align == "left" else x + width - 0.04
        head.text(text_x, 0.62, name, ha=align, va="center", fontsize=10, fontweight="bold", color="white")
        head.text(text_x, 0.3, school["st"], ha=align, va="center", fontsize=8, color="white", alpha=0.85)

    def draw_bars(self, school_a, school_b, state, color_a, color_b):
        ax = self.ax
        ax.set_xlim(-1, 1)
        ax.set_ylim(len(METRICS) - 0.5, -0.5)

        span = 0.62
        wins = [0, 0]
        box = ax.get_window_extent()
        aspect = (len(METRICS) / max(box.height, 1e-9)) / (2 / max(box.width, 1e-9))

        for i, (label, col, fmt, higher_better, low, high) in enumerate(METRICS):
            val_a = self.get_value(school_a, col, state)
            val_b = self.get_value(school_b, col, state)

            a_wins = False
            b_wins = False
            if higher_better:
                if val_a > val_b:
                    a_wins = True
                elif val_b > val_a:
                    b_wins = True
            else:
                if val_a < val_b:
                    a_wins = True
                elif val_b < val_a:
                    b_wins = True

            if a_wins:
                wins[0] += 1
            elif b_wins:
                wins[1] += 1

            denom = max(float(high - low), 1e-9)
            frac_a = max(0.0, min(1.0, (float(val_a) - low) / denom))
            frac_b = max(0.0, min(1.0, (float(val_b) - low) / denom))
            len_a = span * frac_a
            len_b = span * frac_b

            bar_h = 0.4
            radius = bar_h / 2 / max(aspect, 1e-9)
            ax.add_patch(FancyBboxPatch((-GAP - span, i + 0.12 - bar_h / 2), span, bar_h,
                                        boxstyle=f"round,pad=0,rounding_size={radius}", mutation_aspect=aspect,
                                        facecolor=GRID, edgecolor="none", alpha=0.6))
            ax.add_patch(FancyBboxPatch((GAP, i + 0.12 - bar_h / 2), span, bar_h,
                                        boxstyle=f"round,pad=0,rounding_size={radius}", mutation_aspect=aspect,
                                        facecolor=GRID, edgecolor="none", alpha=0.6))

            radius_a = min(bar_h / 2 / max(aspect, 1e-9), len_a / 2)
            ax.add_patch(FancyBboxPatch((-GAP - len_a, i + 0.12 - bar_h / 2), len_a, bar_h,
                                        boxstyle=f"round,pad=0,rounding_size={radius_a}", mutation_aspect=aspect,
                                        facecolor=color_a, edgecolor="none", alpha=1 if a_wins else 0.3))
            radius_b = min(bar_h / 2 / max(aspect, 1e-9), len_b / 2)
            ax.add_patch(FancyBboxPatch((GAP, i + 0.12 - bar_h / 2), len_b, bar_h,
                                        boxstyle=f"round,pad=0,rounding_size={radius_b}", mutation_aspect=aspect,
                                        facecolor=color_b, edgecolor="none", alpha=1 if b_wins else 0.3))

            ax.text(0, i - 0.26, label, ha="center", va="center", fontsize=7, fontweight="bold", color=TEXT)

            if fmt == "money":
                text_a, text_b = money(val_a), money(val_b)
            elif fmt == "pct":
                text_a, text_b = pct(val_a), pct(val_b)
            elif fmt == "num":
                text_a, text_b = f"{val_a:.0f}", f"{val_b:.0f}"
            elif fmt == "ratio":
                text_a, text_b = f"{val_a:.0f} : 1", f"{val_b:.0f} : 1"
            else:
                text_a, text_b = f"{val_a}", f"{val_b}"

            ax.text(-GAP - span - 0.03, i + 0.12, text_a, ha="right", va="center", fontsize=8, color=TEXT)
            ax.text(GAP + span + 0.03, i + 0.12, text_b, ha="left", va="center", fontsize=8, color=TEXT)

        return wins

    def draw_bottom(self, school_a, school_b, wins, state, rows=None):
        bottom = self.banner
        bottom.set_xlim(-1, 1)
        bottom.set_ylim(4, 0)
        bottom.axhline(0.2, xmin=0.05, xmax=0.95, color=GRID, linewidth=1)

        row_chance = {r.idx: r.chance for r in (rows or [])}
        sat_score = test_sat(state)
        chance_a = row_chance.get(state.pair[0]) or chance(school_a, sat_score)[1]
        chance_b = row_chance.get(state.pair[1]) or chance(school_b, sat_score)[1]

        bottom.text(0, 0.8, "Your chance", ha="center", va="center", fontsize=7.5, color=TEXT)
        bottom.text(-0.5, 0.8, chance_a, ha="center", va="center", fontsize=8, fontweight="bold",
                    color=CHANCE_COLOR[chance_a])
        bottom.text(0.5, 0.8, chance_b, ha="center", va="center", fontsize=8, fontweight="bold",
                    color=CHANCE_COLOR[chance_b])

        other_rows = [
            (1.7, "Residency", self.residency_text(school_a, state), self.residency_text(school_b, state)),
            (2.6, "Campus size", self.size_text(school_a), self.size_text(school_b)),
        ]
        for y, label, a_text, b_text in other_rows:
            bottom.text(0, y, label, ha="center", va="center", fontsize=7.5, color=TEXT)
            bottom.text(-0.5, y, a_text, ha="center", va="center", fontsize=8, fontweight="bold", color=TEXT)
            bottom.text(0.5, y, b_text, ha="center", va="center", fontsize=8, fontweight="bold", color=TEXT)

        # Hint under the title, shortened so it fits
        replace_name = str(school_a["ab"] if state.pair_target == 0 else school_b["ab"])
        if len(replace_name) > 20:
            replace_name = replace_name[:17] + "..."
        self.hint.set_text(f"Click a ranking row to replace {replace_name} · click a name to switch side")

