import textwrap
from matplotlib.patches import FancyBboxPatch
from matplotlib.lines import Line2D
from core import LIKELY, TARGET, REACH, A_COLOR, B_COLOR, TEXT, MUTED, GRID
from core import act_to_sat, test_sat

# Same font sizes as Cost vs Earnings and Head-to-Head so the titles match
from cost_earnings import FONT

# Status shown on the right of each school, (label, color)
ABOVE = ("Above range", LIKELY)
INSIDE = ("In range", TARGET)
BELOW = ("Below range", REACH)

NAME_WIDTH = 16   # max characters per line for school names (2 lines max, then "...")


def wrap_name(name, width=NAME_WIDTH):
    # Split a long school name over 2 lines, anything past 2 lines becomes "..."
    lines = textwrap.wrap(name, width=width, max_lines=2, placeholder="...", break_long_words=False)
    # a single very long word can still be wider than a line, so cut it with "..." too
    lines = [l if len(l) <= width + 2 else l[:width - 1] + "..." for l in lines]
    return "\n".join(lines) if lines else name


# How far to move the left edge over (fraction of the window width)
SHIFT_LEFT = 0.03


class ScorePercentile:
    # store holds the current state (SAT/ACT, selected schools), schools is the dataframe from load_schools
    def __init__(self, store, schools):
        self.store = store
        self.schools = schools

    # Called once by main.py, spec is the slot for this section
    # One axis draws the 25th-75th percentile bars, a legend below explains the bar colors
    def build(self, fig, spec):
        # Same top/bottom split as Cost vs Earnings and Head-to-Head so the three titles line up
        outer = spec.subgridspec(2, 1, height_ratios=[2.4, 9], hspace=.14)

        # Title and subtitle, same positions and sizes as the other two charts
        self.top = fig.add_subplot(outer[0])
        self.top.axis("off")
        self.top.text(0, .96, "Where You Land", fontsize=FONT["title"], fontweight="bold", va="top",
                      transform=self.top.transAxes)
        self.sub = self.top.text(0, .64, "", fontsize=FONT["sub"], color=MUTED, va="top",
                                 transform=self.top.transAxes)

        self.ax = fig.add_subplot(outer[1])

        # Pull the left edge over toward Head-to-Head (right edge stays lined up with the cards above)
        for part in [self.top, self.ax]:
            pos = part.get_position()
            part.set_position([pos.x0 - SHIFT_LEFT, pos.y0, pos.width + SHIFT_LEFT, pos.height])

    # Decide which scale to draw on and what score to draw the line at
    # ACT scale only when ACT is the only test checked, otherwise SAT
    # Both checked -> better of the two (same rule the chance calculation uses)
    def score_setup(self, state):
        if state.use_act and not state.use_sat:
            return "ACT", state.act
        score = test_sat(state)
        return "SAT", score

    # The 25th-75th range for a school in the chosen scale
    # The scorecard data only has ACT percentiles, so for SAT they are converted with the table in core
    def school_range(self, school, scale):
        lo, hi = school['a25'], school['a75']
        if scale == "SAT":
            return act_to_sat(lo), act_to_sat(hi)
        return lo, hi

    # Compare the score to a school's range
    def status(self, score, lo, hi):
        if score < lo:
            return BELOW, score - lo
        if score > hi:
            return ABOVE, score - hi
        return INSIDE, 0

    # Called by main.py every time the state changes
    def render(self, rows, state):
        ax = self.ax
        ax.clear()

        scale, score = self.score_setup(state)
        if scale == "SAT":
            self.sub.set_text("Middle 50% of admitted students (SAT composite)")
        else:
            self.sub.set_text("Middle 50% of admitted students (ACT composite)")

        # Nothing to draw if no schools or no score
        if not rows or score is None:
            ax.axis("off")
            msg = "No schools selected" if not rows else "Check SAT or ACT to see where you land"
            ax.text(.5, .5, msg, ha="center", va="center", color=MUTED, fontsize=8, transform=ax.transAxes)
            return
        ax.axis("on")

        ranges = [self.school_range(r.s, scale) for r in rows]
        n = len(rows)
        fs = 7 if n <= 12 else 6   # smaller text when a lot of schools are selected

        # x axis is always the full score range of the test
        if scale == "SAT":
            xmin, xmax, ticks = 400, 1600, range(400, 1601, 200)
        else:
            xmin, xmax, ticks = 1, 36, range(5, 36, 5)
        ax.set_xlim(xmin, xmax)
        ax.set_xticks(list(ticks))
        ax.set_ylim(n - .5, -.5)   # flipped so rank 1 is on top

        bar_h = .5   # bar thickness in y units (same value barh used as height=.5)
        bbox = ax.get_window_extent()
        px_x = bbox.width / max(xmax - xmin, 1)
        px_y = bbox.height / max(n, 1)
        aspect = px_x / max(px_y, 1e-9)
        radius_x = (bar_h / 2) / max(aspect, 1e-9)

        a_id, b_id = (list(state.pair) + [None, None])[:2]
        for i, (r, (lo, hi)) in enumerate(zip(rows, ranges)):
            (label, color), _ = self.status(score, lo, hi)
            fmt = "{:.0f}"

            # Dotted guide line from the school's label (left edge) to the start of its bar
            ax.hlines(i, xmin, lo, color=MUTED, lw=.7, ls=(0, (1, 2)), alpha=.6, zorder=1)

            # 25th-75th percentile bar, colored by where the student lands
            w = max(0.0, hi - lo)
            rad = min(radius_x, w / 2)
            ax.add_patch(FancyBboxPatch((lo, i - bar_h / 2), w, bar_h,
                                        boxstyle=f"round,pad=0,rounding_size={rad}",
                                        mutation_aspect=aspect,
                                        facecolor=color, edgecolor="none", alpha=.85, zorder=2))
            ax.text(lo - (xmax - xmin) * .01, i, fmt.format(lo), ha="right", va="center", fontsize=5, color=MUTED,
                    zorder=3, bbox=dict(fc="white", ec="none", pad=.6))
            ax.text(hi + (xmax - xmin) * .01, i, fmt.format(hi), ha="left", va="center", fontsize=5, color=MUTED)

        # Vertical line for the student's score
        ax.axvline(score, color=TEXT, lw=1.5, ls="--", zorder=4)
        ax.text(score, -.5 - .02 * n, f"You: {score:.0f}", ha="center", va="bottom", fontsize=7,
                fontweight="bold", color=TEXT, clip_on=False)

        # School names on the left, compared schools get their A / B color
        ax.set_yticks(range(n))
        ax.set_yticklabels([wrap_name(r.s['ab']) for r in rows], fontsize=fs, linespacing=.95)
        for lbl, r in zip(ax.get_yticklabels(), rows):
            if r.idx == a_id:
                lbl.set_color(A_COLOR)
                lbl.set_fontweight("bold")
            elif r.idx == b_id:
                lbl.set_color(B_COLOR)
                lbl.set_fontweight("bold")
            else:
                lbl.set_color(TEXT)

        # Legend at the bottom explaining the bar colors
        handles = [Line2D([], [], marker="o", ls="", color=c, markersize=7, label=l) for l, c in (
            ("Above range", LIKELY), ("In range", TARGET), ("Below range", REACH))]
        ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(.5, -.20), ncol=3,
                frameon=False, fontsize=7, handletextpad=.3, columnspacing=1.4)

        for sp in ("top", "right", "left"):
            ax.spines[sp].set_visible(False)
        ax.tick_params(axis="y", length=0)
        ax.tick_params(axis="x", labelsize=7, colors=MUTED, length=0)
        ax.set_axisbelow(True)
        ax.grid(axis="x", color=GRID, lw=.6)
        if scale == "SAT":
            ax.set_xlabel("SAT composite (25th–75th pct)", fontsize=7.2, color=MUTED)
        else:
            ax.set_xlabel("ACT composite (25th–75th pct)", fontsize=7.2, color=MUTED)


# Run this file by itself to see just this chart, using the default shortlist from core.py
#   python scorePercentile.py                  -> default SAT (1420)
#   python scorePercentile.py --sat 1300
#   python scorePercentile.py --act 28         -> ACT scale (turns SAT off)
#   python scorePercentile.py --sat 1350 --act 30   -> both checked, uses the better one
if __name__ == "__main__":
    import argparse
    import matplotlib.pyplot as plt
    from matplotlib.gridspec import GridSpec
    from core import State, Store, load_schools, default_selection, compute, fix_pair, DEFAULT_CSV

    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=DEFAULT_CSV)
    ap.add_argument("--sat", type=int)
    ap.add_argument("--act", type=int)
    ap.add_argument("--state", dest="st", default="IN")
    a = ap.parse_args()

    schools = load_schools(a.csv)
    sel = default_selection(schools)   # the same default shortlist main.py's --check uses

    # --act alone means ACT only, --sat alone means SAT only, both means both, neither means default SAT
    use_act = a.act is not None
    use_sat = a.sat is not None or not use_act
    state = State(st=a.st, selected=sel, pair=[sel[0], sel[3]], use_sat=use_sat, use_act=use_act)
    if a.sat is not None:
        state.sat = a.sat
    if a.act is not None:
        state.act = a.act

    fig = plt.figure(figsize=(6.5, 5))
    spec = GridSpec(1, 1, figure=fig, left=.2, right=.97, top=.9, bottom=.2)[0]
    chart = ScorePercentile(Store(state), schools)
    chart.build(fig, spec)

    rows = compute(schools, state)
    state.pair = fix_pair(rows, state.pair)
    chart.render(rows, state)
    plt.show()