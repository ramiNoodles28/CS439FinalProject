from matplotlib.patches import Rectangle
from core import A_COLOR, B_COLOR, TARGET, TEXT, MUTED, GRID, money, pct
from ranking_list_bars import CATEGORY_STYLES


TITLE = "College Finder"
SUBTITLE = "Compare colleges you’re considering and rank them by your priorities."
GUIDE_TEXT = "Start here: set profile -> press Apply -> click two schools to compare."
ROW_KEYS = {"st", "major", "sat", "act", "use_sat", "use_act", "budget", "pref_size", "weights", "selected"}


def _best_value_score(r, budget=None):
    base = r.s["earn"] if r.tuition <= 0 else (r.s["earn"] / r.tuition)
    if budget is not None and budget > 0 and r.tuition > budget:
        return base * 0.5
    return base


def _best_value_subline(r, budget=None):
    residency = "in-state" if r.resident else "out-of-state"
    over_tag = " (over budget)" if (budget is not None and budget > 0 and r.tuition > budget) else ""
    if r.tuition <= 0:
        return f"Sticker tuition: $0 ({residency}) — check net cost{over_tag}"
    return f"Sticker tuition: {money(r.tuition)} ({residency}, before aid){over_tag}"


CARDS = [
    ("Best Value", A_COLOR, _best_value_score, _best_value_subline),
    ("Top Earnings", A_COLOR, lambda r, _b=None: r.s["earn"],
     lambda r, _b=None: f"10-yr median earnings: {money(r.s['earn'])}{'* (est.)' if r.s['imp'] else ''}"),
    ("Highest Graduation Rate", A_COLOR, lambda r, _b=None: r.s["gr"],
     lambda r, _b=None: f"4-yr grad rate (150% time): {pct(r.s['gr'])}"),
    ("Best Match", A_COLOR, lambda r, _b=None: -r.rank,
     lambda r, _b=None: f"Fit score: {r.fit} / 100"),
]


def pick_winners(rows, budget=None):
    return [
        max(rows, key=lambda r, fn=score: fn(r, budget)) if rows else None
        for _, _, score, _ in CARDS
    ]


class MetricCards:
    def __init__(self, store, schools):
        self.store = store
        self.schools = schools
        self._card_artists = []
        self._title_txt = None
        self._subtitle_txt = None
        self._guide_txt = None

    def build(self, fig, spec):
        subgrid = spec.subgridspec(2, 1, height_ratios=[.52, .95], hspace=.14)
        self.head = fig.add_subplot(subgrid[0, 0])
        self.head.axis("off")
        self.head.set_xlim(0, 1)
        self.head.set_ylim(0, 1)

        self._title_txt = self.head.text(
            0.0, 0.74, TITLE, fontsize=13, fontweight="bold", color=TEXT, ha="left", va="center"
        )
        self._subtitle_txt = self.head.text(
            0.0, 0.34, SUBTITLE, fontsize=8.5, color=MUTED, ha="left", va="center"
        )
        self._guide_txt = self.head.text(
            1.0, 0.34, GUIDE_TEXT, fontsize=7.8, color=MUTED, ha="right", va="center"
        )

        cards = subgrid[1, 0].subgridspec(1, len(CARDS), wspace=.08)
        self.axes = []
        self._card_artists = []

        for k, (label, color, _, _) in enumerate(CARDS):
            ax = fig.add_subplot(cards[0, k])
            ax.axis("off")
            ax.set_xlim(0, 1)
            ax.set_ylim(0, 1)
            ax.add_patch(Rectangle((.003, .01), .994, .98, facecolor="white", edgecolor=GRID, linewidth=1, clip_on=False))
            bar = Rectangle((.003, .95), .994, .04, facecolor=color, edgecolor="none", clip_on=False)
            ax.add_patch(bar)
            label_txt = ax.text(.06, .8, label, fontsize=8, fontweight="bold", color=color, ha="left", va="center")
            main_txt = ax.text(.06, .46, "—", fontsize=15, fontweight="bold", color=MUTED, ha="left", va="center")
            sub_txt = ax.text(.06, .16, "", fontsize=7.2, color=MUTED, ha="left", va="center")
            self.axes.append(ax)
            self._card_artists.append((main_txt, sub_txt, bar, label_txt))

    def render(self, rows, state, changed=None):
        if changed is not None and not (changed & ROW_KEYS):
            return

        budget = getattr(state, "budget", None)
        winners = pick_winners(rows, budget=budget)
        for (_, _, _, subline), row, (main_txt, sub_txt, bar, label_txt) in zip(CARDS, winners, self._card_artists):
            style = CATEGORY_STYLES.get(getattr(row, "chance", None), CATEGORY_STYLES["Target"])
            bar.set_facecolor(style["fg"])
            label_txt.set_color(style["fg"])
            if row is None:
                bar.set_facecolor(A_COLOR)
                label_txt.set_color(A_COLOR)
                main_txt.set_text("—")
                main_txt.set_fontsize(15)
                main_txt.set_color(MUTED)
                sub_txt.set_text("No schools selected")
                continue

            name = row.s["ab"]
            main_txt.set_text(name)
            main_txt.set_fontsize(15 if len(name) <= 18 else 11.5)
            main_txt.set_color(TEXT)
            sub_txt.set_text(subline(row, budget))
