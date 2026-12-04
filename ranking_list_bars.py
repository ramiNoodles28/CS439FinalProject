import matplotlib.pyplot as plt
from matplotlib.transforms import Bbox
from matplotlib.patches import FancyBboxPatch, Rectangle
from matplotlib.text import Text
import numpy as np


# Ordered metric keys and display labels for the 5-part horizontal stacked bar
METRIC_KEYS = ["tuition", "grad", "earning", "admit", "sat"]
METRIC_LABELS = {
    "tuition": "Tuition",
    "grad": "Grad Rate",
    "earning": "Earnings",
    "admit": "Admit Rate",
    "sat": "SAT",
}

# Cohesive UI palette harmonized with the row design's pear (#A4C639) & royal blue (#356AE6),
# matching the Blue -> Orange -> Pear -> Red/Coral -> Purple progression
METRIC_COLORS = {
    "tuition": "#244296",
    "admit":   "#BD357A",
    "sat":     "#189E91",
    "earning": "#A4C639",
    "grad":    "#FFB536",
}


# Feasibility category colors shared with the College Finder cards
CATEGORY_STYLES = {
    "Target": {"bg": "#E5ECFA", "fg": "#356AE6"},
    "Likely": {"bg": "#F1F7DC", "fg": "#A4C639"},
    "Safety": {"bg": "#F1F7DC", "fg": "#A4C639"},
    "Reach":  {"bg": "#FDECEB", "fg": "#D9383A"},
}


def _unpack_metric_entry(entry):
    """
    Unpacks a metric entry from `metrics` dict.
    Supports:
    - Tuple/list: (normalized_score, raw_display_value)
    - Single float/int: (normalized_score, None)
    """
    if isinstance(entry, (tuple, list, np.ndarray)) and len(entry) >= 2:
        return float(entry[0]), entry[1]
    elif entry is not None:
        return float(entry), None
    return 0.0, None


def _format_metric_label(key, norm_val, raw_val):
    """
    Formats the raw metric value into a human-readable string for the bar segment.
    Falls back to 3-decimal normalized score if `raw_val` is not provided.
    """
    if raw_val is None:
        return f"{norm_val:.3f}"
    if isinstance(raw_val, str):
        return raw_val

    val = float(raw_val)
    if key in ("tuition", "earning"):
        return f"${val:,.0f}"
    elif key in ("grad", "admit"):
        return f"{round(val, 2):g}%"
    elif key == "sat":
        return f"{val:.0f}"
    return f"{val:g}"


# ---- Resolution-agnostic text metrics ------------------------------------
# All text measurement is done at a FIXED reference DPI in POINTS, then
# converted to data units using a physical (inch-based) ratio. Neither step
# depends on the figure's `dpi`, so the layout is identical at any resolution.
_REF_DPI = 144.0
_ref_renderer = None


def _get_ref_renderer():
    global _ref_renderer
    if _ref_renderer is None:
        from matplotlib.backends.backend_agg import RendererAgg
        _ref_renderer = RendererAgg(1, 1, _REF_DPI)
    return _ref_renderer


def _text_width_points(text, fontsize, bold=True):
    """Width of `text` in POINTS, measured at a fixed reference DPI.

    Points are physical (1/72 in) and the reference DPI is a constant, so this
    is independent of the figure's resolution.
    """
    if not text:
        return 0.0
    from matplotlib.font_manager import FontProperties
    prop = FontProperties(size=fontsize, weight=("bold" if bold else "normal"))
    px = _get_ref_renderer().get_text_width_height_descent(text, prop, False)[0]
    return px / _REF_DPI * 72.0


def _text_height_points(text, fontsize, bold=True):
    """Height of `text` in POINTS, measured at a fixed reference DPI (see _text_width_points)."""
    if not text:
        return 0.0
    from matplotlib.font_manager import FontProperties
    prop = FontProperties(size=fontsize, weight=("bold" if bold else "normal"))
    px = _get_ref_renderer().get_text_width_height_descent(text, prop, False)[1]
    return px / _REF_DPI * 72.0


def _axes_drawn_width_in(ax):
    """Width (inches) of the region the axes actually draws into, accounting for
    equal-aspect letterboxing. Keyed to the axes -- not the whole figure -- so
    it is correct both standalone and when embedded in a slot of a larger figure."""
    fig = ax.figure
    pos = ax.get_position(fig)
    Wp = pos.width * fig.get_figwidth()
    Hp = pos.height * fig.get_figheight()
    if ax.get_aspect() == "equal":
        try:
            A = (ax.get_xlim()[1] - ax.get_xlim()[0]) / max((ax.get_ylim()[1] - ax.get_ylim()[0]), 1e-9)
            return min(Wp, Hp * A)
        except (TypeError, ValueError, ZeroDivisionError):
            return Wp
    return Wp


def _data_units_per_point(ax):
    """Data units per point along the x-axis, computed from the actual drawn
    axes width in inches (dpi-independent), so text measurement is correct both
    standalone and when embedded in a slot of a larger figure."""
    total = ax.get_xlim()[1] - ax.get_xlim()[0]
    ax_w_in = _axes_drawn_width_in(ax)
    return total / (ax_w_in * 72.0)


def _text_fits_in_bar(ax, label_str, bar_width, fontsize=8.5, padding=0.55):
    """
    Determines whether `label_str` rendered in bold at `fontsize` points fits
    inside a bar segment of width `bar_width` (data units), leaving `padding`
    data units of margin on each side. Resolution-agnostic (see module notes).
    """
    if not label_str or bar_width <= 0:
        return False
    width = _text_width_points(label_str, fontsize, bold=True) * _data_units_per_point(ax)
    return width + 2.0 * padding <= bar_width


def _text_width_data_units(ax, text, fontsize=11.0):
    """
    Returns the rendered width of `text` (bold) in axes data units.
    Resolution-agnostic (see module notes). Used to size the Institution
    column to the widest school name so it never overlaps the Residency column.
    """
    if not text:
        return 0.0
    return max(0.0, _text_width_points(text, fontsize, bold=True) * _data_units_per_point(ax))


def _setup_bar_tooltips(fig, ax, bounds_ref, fpt=None):
    """
    Wires up a hover tooltip for the bar segments whose labels are too small
    to display. `bounds_ref` is a dict holding the *current* list of segment
    bounds under the key 'bounds'; each entry is a tuple
    `(x, y, width, height, tooltip_text)` in data coordinates.
    """
    if "bounds" not in bounds_ref:
        bounds_ref["bounds"] = []
    if "tip" not in bounds_ref:
        bounds_ref["tip"] = None
    if "key" not in bounds_ref:
        bounds_ref["key"] = None
    bounds_ref["bg"] = None
    if fpt is None:
        fpt = lambda v: v

    canvas = fig.canvas
    PAD_PX = 60

    def _region():
        a, f = ax.bbox, fig.bbox
        return Bbox.from_extents(
            max(f.x0, a.x0 - PAD_PX), max(f.y0, a.y0 - PAD_PX),
            min(f.x1, a.x1 + PAD_PX), min(f.y1, a.y1 + PAD_PX),
        )

    def on_draw(event):
        try:
            bounds_ref["bg"] = canvas.copy_from_bbox(_region())
            tip = bounds_ref["tip"]
            if tip is not None:
                ax.draw_artist(tip)
        except Exception:
            bounds_ref["bg"] = None

    def on_motion(event):
        idx = -1
        if event.inaxes is ax and event.xdata is not None and event.x is not None:
            for i, (bx, by, bw, bh, _tip) in enumerate(bounds_ref["bounds"]):
                if bx <= event.xdata <= bx + bw and by <= event.ydata <= by + bh:
                    idx = i
                    break

        if idx == bounds_ref["key"]:
            return

        if bounds_ref["tip"] is not None:
            try:
                bounds_ref["tip"].remove()
            except Exception:
                pass
            bounds_ref["tip"] = None

        if idx != -1:
            bounds_ref["tip"] = ax.annotate(
                bounds_ref["bounds"][idx][4],
                xy=(event.xdata, event.ydata),
                xytext=(fpt(12), fpt(14)),
                textcoords="offset points",
                fontsize=fpt(8.5),
                fontweight="bold",
                color="#FFFFFF",
                bbox=dict(
                    boxstyle=f"round,pad={fpt(0.4):.3f}",
                    facecolor="#2B343B",
                    edgecolor="none",
                    alpha=0.95,
                ),
                zorder=10,
                animated=True,
            )

        bounds_ref["key"] = idx

        bg = bounds_ref["bg"]
        if bg is None:
            canvas.draw_idle()
            return
        region = _region()
        canvas.restore_region(bg)
        if bounds_ref["tip"] is not None:
            ax.draw_artist(bounds_ref["tip"])
        canvas.blit(region)

    return {
        "motion": canvas.mpl_connect("motion_notify_event", on_motion),
        "draw": canvas.mpl_connect("draw_event", on_draw),
    }


def _draw_capsule(ax, x, y, width, height, color, zorder=3):
    """Draws a horizontal or vertical pill-shaped capsule with rounded ends."""
    if width <= 0 or height <= 0:
        return None
    radius = min(width, height) / 2.0
    patch = FancyBboxPatch(
        (x + radius, y + radius),
        max(1e-4, width - 2 * radius),
        max(1e-4, height - 2 * radius),
        boxstyle=f"round,pad={radius}",
        facecolor=color,
        edgecolor="none",
        mutation_aspect=1.0,
        zorder=zorder,
    )
    ax.add_patch(patch)
    return patch


def _draw_rounded_rect(ax, x, y, width, height, radius, color, edgecolor="none", lw=0.0, zorder=3):
    """Draws a rounded rectangle with a specified corner radius."""
    if width <= 0 or height <= 0:
        return None
    radius = min(radius, width / 2.0, height / 2.0)
    patch = FancyBboxPatch(
        (x + radius, y + radius),
        max(1e-4, width - 2 * radius),
        max(1e-4, height - 2 * radius),
        boxstyle=f"round,pad={radius}",
        facecolor=color,
        edgecolor=edgecolor,
        linewidth=lw,
        mutation_aspect=1.0,
        zorder=zorder,
    )
    ax.add_patch(patch)
    return patch


def _draw_stacked_metrics_bar(
    ax,
    x_start,
    yc,
    slot_width,
    bar_height,
    metrics_dict,
    max_sum,
    row_bg_color,
    scale_mode="relative",
    show_grid=True,
    label_fontsize=8.5,
):
    """
    Draws the 5-segment horizontal stacked bar inside a rounded UI container.
    Segment widths are proportional to `norm_val` (tuple index 0), while segment
    text labels display the formatted `raw_val` (tuple index 1).
    """
    y0 = yc - bar_height / 2.0
    corner_r = 0.42

    unpacked = [
        (k, *_unpack_metric_entry(metrics_dict.get(k)))
        for k in METRIC_KEYS
    ]
    norm_vals = [u[1] for u in unpacked]
    row_sum = sum(norm_vals)

    _draw_rounded_rect(
        ax,
        x_start,
        y0,
        slot_width,
        bar_height,
        radius=corner_r,
        color="#FFFFFF",
        zorder=2.5,
    )

    if row_sum <= 0:
        return []

    if scale_mode == "normalized" or max_sum <= 0:
        active_total_w = slot_width
        scale_factor = slot_width / row_sum
    else:
        active_total_w = slot_width * min(1.0, row_sum / max_sum)
        scale_factor = slot_width / max_sum

    clip_patch = FancyBboxPatch(
        (x_start + corner_r, y0 + corner_r),
        max(1e-4, active_total_w - 2 * corner_r),
        max(1e-4, bar_height - 2 * corner_r),
        boxstyle=f"round,pad={corner_r}",
        facecolor="none",
        edgecolor="none",
        mutation_aspect=1.0,
        zorder=3,
    )
    ax.add_patch(clip_patch)

    curr_x = x_start
    tooltip_entries = []
    for idx, (key, norm_val, raw_val) in enumerate(unpacked):
        seg_w = norm_val * scale_factor
        if seg_w <= 0:
            continue

        seg_rect = Rectangle(
            (curr_x, y0),
            seg_w,
            bar_height,
            facecolor=METRIC_COLORS[key],
            edgecolor="none",
            zorder=3.2,
        )
        seg_rect.set_clip_path(clip_patch)
        ax.add_patch(seg_rect)

        if idx > 0:
            ax.plot(
                [curr_x, curr_x],
                [y0, y0 + bar_height],
                color=row_bg_color,
                linewidth=1.1,
                zorder=3.6,
            )

        label_str = _format_metric_label(key, norm_val, raw_val)

        if _text_fits_in_bar(ax, label_str, seg_w, fontsize=label_fontsize):
            ax.text(
                curr_x + seg_w / 2.0,
                yc,
                label_str,
                color="#FFFFFF",
                fontsize=label_fontsize,
                fontweight="bold",
                ha="center",
                va="center",
                zorder=4.2,
            )
        else:
            tooltip_entries.append((seg_rect, f"{METRIC_LABELS[key]}: {label_str}"))

        curr_x += seg_w

    return tooltip_entries


def create_ranking_list_figure(
    items,
    row_pitch=4.2,
    row_height=3.6,
    scale_mode="relative",
    show_headers=True,
    dpi=200,
    save_path=None,
    layout="compact",
    ax=None,
    on_row_click=None,
    footnote=None,
    slot_ratio=None,
):
    n = len(items)
    if n == 0:
        raise ValueError("The `items` list must contain at least one element.")

    fit_order = sorted(range(len(items)), key=lambda i: -float(items[i].get("fit_score", 0)))
    fit_rank = {orig: rank for rank, orig in enumerate(fit_order, start=1)}

    state = {
        "order": list(fit_order),
        "sort_key": "fit_score",
        "sort_dir": "desc",
        "clickable": {},
        "row_clicks": {},
    }
    tip_holder = {"bounds": []}

    header_extra = 4.0 if show_headers else 0.0
    base_total_width = 100.0
    base_fig_width = 14.8
    FIG_RATIO = 16.0 / 4.0
    if slot_ratio:
        FIG_RATIO = float(slot_ratio)
    total_width = base_total_width
    total_height = (n - 1) * row_pitch + row_height + header_extra

    fig_width = base_fig_width
    fig_height = fig_width / FIG_RATIO

    owns_figure = ax is None
    if owns_figure:
        fig, ax = plt.subplots(figsize=(fig_width, fig_height), dpi=dpi)
        fig.patch.set_facecolor("#FFFFFF")
        ax.set_facecolor("#FFFFFF")
    else:
        fig = ax.figure
        for _cid in getattr(ax, "_rlb_cids", {}).values():
            fig.canvas.mpl_disconnect(_cid)

    ax.set_xlim(0, total_width)
    ax.set_ylim(-0.5, total_height + 0.5)
    ax.set_aspect("equal")
    ax.axis("off")

    TEAL = "#A4C639"
    BG_ACTIVE = "#F1F7F6"
    BG_INACTIVE = "#F8FAFC"
    TEXT_PRIMARY = "#2B343B"
    TEXT_MUTED = "#6B7280"
    HEADER_COLOR = "#4B5563"
    TRACK_BG = "#FFFFFF"

    X_LEFT_BAR = 0.8
    W_ACCENT = 0.55

    X_RANK_CENTER = 6.0
    X_NAME = 10.7
    COL_GAP = 3.2
    X_RESIDENCY_MIN = 23.0
    X_STACK_MIN = 29.7

    NAME_FONT = 11.0
    RESIDENCY_FONT = 9.2
    max_name_width = max(
        (_text_width_data_units(ax, str(item.get("name", "")), NAME_FONT) for item in items),
        default=0.0,
    )
    max_residency_width = max(
        (_text_width_data_units(ax, str(item.get("residency", "")), RESIDENCY_FONT) for item in items),
        default=0.0,
    )
    X_RESIDENCY = max(X_RESIDENCY_MIN, X_NAME + max_name_width + COL_GAP)
    X_STACK_START = max(X_STACK_MIN, X_RESIDENCY + max_residency_width + COL_GAP)
    col_delta = max(0.0, X_STACK_START - X_STACK_MIN)

    total_width = base_total_width + col_delta

    # Embedded in a wider slot: add the extra data width to the bar stack (and shift
    # the right-hand columns) so the table fills the slot instead of leaving white space.
    extra_w = 0.0
    if slot_ratio:
        extra_w = max(0.0, float(slot_ratio) * (total_width / 4.0) - total_width)
        total_width += extra_w

    W_STACK_SLOT = 44.2 + extra_w
    H_STACK_BAR = 2.15

    X_BADGE_CENTER = 76.6 + col_delta + extra_w
    X_GAUGE_TEXT = 84.4 + col_delta + extra_w
    X_TRACK_START = 85.6 + col_delta + extra_w
    W_TRACK = 12.2
    W_BAR = total_width - 2.0 * X_LEFT_BAR

    ymargin = 0.5
    natural_total_height = (n - 1) * row_pitch + row_height + header_extra
    h_scale = 1.0
    v_scale = 1.0
    draw_frame = False

    if layout == "widen":
        target_total_width = (natural_total_height + 2.0 * ymargin) * FIG_RATIO
        h_scale = max(1.0, target_total_width / total_width)
        X_LEFT_BAR *= h_scale
        W_ACCENT *= h_scale
        X_RANK_CENTER *= h_scale
        X_NAME *= h_scale
        X_RESIDENCY *= h_scale
        X_STACK_START *= h_scale
        X_BADGE_CENTER *= h_scale
        X_GAUGE_TEXT *= h_scale
        X_TRACK_START *= h_scale
        W_STACK_SLOT *= h_scale
        W_TRACK *= h_scale
        total_width = total_width * h_scale
        W_BAR = total_width - 2.0 * X_LEFT_BAR
        total_height = natural_total_height
    elif layout == "compact":
        target_total_height = total_width / FIG_RATIO - 2.0 * ymargin
        v_scale = target_total_height / natural_total_height
        row_pitch *= v_scale
        row_height *= v_scale
        header_extra *= v_scale
        H_STACK_BAR *= v_scale
        total_height = (n - 1) * row_pitch + row_height + header_extra
        # No side padding: the row edges sit flush with the slot edges so they
        # align with the Best Value card box (which itself has only a ~1px inset).
        X_LEFT_BAR = 0.0
        W_BAR = total_width
    elif layout == "frame":
        total_height = natural_total_height
        data_W = (natural_total_height + 2.0 * ymargin) * FIG_RATIO
        total_width = data_W
        side_margin = total_width * 0.045
        hdr_half = _text_width_data_units(ax, "Ranking", 8.5) / 2.0
        base_leftmost = X_RANK_CENTER - hdr_half
        shift = max(0.0, side_margin - base_leftmost)
        X_RANK_CENTER += shift
        X_NAME += shift
        X_RESIDENCY += shift
        X_STACK_START += shift
        frame_right = total_width - side_margin
        X_TRACK_START = frame_right - W_TRACK
        X_GAUGE_TEXT = X_TRACK_START - 2.4
        X_BADGE_CENTER = X_GAUGE_TEXT - 8.5
        bar_right = X_BADGE_CENTER - 3.5
        W_STACK_SLOT = max(10.0, bar_right - X_STACK_START)
        X_LEFT_BAR = side_margin
        W_BAR = total_width - 2.0 * side_margin
        draw_frame = True
    else:
        total_height = natural_total_height

    fig_width = base_fig_width * (total_width / base_total_width)
    if layout in ("widen", "compact", "frame"):
        fig_height = fig_width / FIG_RATIO
    else:
        fig_height = fig_width * (total_height + 2.0 * ymargin) / total_width
    if owns_figure:
        fig.set_size_inches(fig_width, fig_height)
    ax.set_xlim(0, total_width)
    ax.set_ylim(-ymargin, total_height + ymargin)

    row_sums = []
    for item in items:
        m = item.get("metrics", {})
        row_sums.append(sum(_unpack_metric_entry(m.get(k))[0] for k in METRIC_KEYS))
    raw_max = max(row_sums) if row_sums else 1.0
    max_sum = max(raw_max * 1.04, np.ceil(raw_max * 4.0) / 4.0) if raw_max > 0 else 1.0

    def _sort_value(idx, key):
        if key == "fit_score":
            return float(items[idx].get("fit_score", 0))
        return _unpack_metric_entry(items[idx].get("metrics", {}).get(key))[0]

    DESIGN_W = max(fig_width, 1e-6)

    def fpt(base):
        ax_w_in = _axes_drawn_width_in(ax)
        return base * (ax_w_in / DESIGN_W)

    def draw_scene():
        ax.clear()
        ax.set_facecolor("#FFFFFF")
        ax.set_xlim(0, total_width)
        ax.set_ylim(-0.5, total_height + 0.5)
        ax.set_aspect("equal")
        ax.axis("off")

        tip_holder["bounds"] = []
        tip_holder["tip"] = None
        tip_holder["key"] = None
        clickable = {}
        state["row_clicks"] = {}

        if show_headers:
            FONT_SIZE = 18
            divider_y = (n - 1) * row_pitch + row_height + 0.35 * v_scale
            # Position the header so its bottom edge keeps a padding gap above the
            # divider, regardless of the header font size.
            hdr_half = (_text_height_points("Institution", fpt(FONT_SIZE), True)
                        * _data_units_per_point(ax)) / 2.0 * 1.05
            header_y = divider_y + 0.7 * v_scale + hdr_half

            ax.plot(
                [X_LEFT_BAR, X_LEFT_BAR + W_BAR],
                [divider_y, divider_y],
                color="#E5E7EB",
                linewidth=0.9,
                zorder=2,
            )

            ax.text(X_RANK_CENTER, header_y, "Ranking", color=HEADER_COLOR, fontsize=fpt(FONT_SIZE),
                    fontweight="bold", ha="center", va="center", zorder=3)
            ax.text(X_NAME, header_y, "Institution", color=HEADER_COLOR, fontsize=fpt(FONT_SIZE),
                    fontweight="bold", ha="left", va="center", zorder=3)
            ax.text(X_RESIDENCY, header_y, "Residency", color=HEADER_COLOR, fontsize=fpt(FONT_SIZE),
                    fontweight="bold", ha="left", va="center", zorder=3)

            SORT_ACTIVE = "#0D9488"
            SORT_HINT = "#B4BCC8"

            def _sort_marker(key):
                if state["sort_key"] == key:
                    return ("\u2193" if state["sort_dir"] == "desc" else "\u2191"), True
                return "\u2195", False

            cell_w = W_STACK_SLOT / len(METRIC_KEYS)
            dot_w, dot_h = 1.15 * h_scale, 0.75 * v_scale
            dot_gap = 0.4 * h_scale
            mk_gap = 0.55 * h_scale
            for i, key in enumerate(METRIC_KEYS):
                cell_center = X_STACK_START + cell_w * (i + 0.5)
                marker, active = _sort_marker(key)
                label_w = _text_width_points(METRIC_LABELS[key], fpt(FONT_SIZE), True) * _data_units_per_point(ax)
                marker_w = _text_width_points(marker, fpt(FONT_SIZE), True) * _data_units_per_point(ax)
                item_w = dot_w + dot_gap + label_w + mk_gap + marker_w
                start_x = cell_center - item_w / 2.0
                _draw_rounded_rect(
                    ax, start_x, header_y - dot_h / 2.0, dot_w, dot_h,
                    radius=0.25, color=METRIC_COLORS[key], zorder=3,
                )
                label_color = SORT_ACTIVE if active else HEADER_COLOR
                marker_color = SORT_ACTIVE if active else SORT_HINT
                label_x = start_x + dot_w + dot_gap
                lbl = ax.text(label_x, header_y, METRIC_LABELS[key], color=label_color,
                              fontsize=fpt(FONT_SIZE), fontweight="bold", ha="left", va="center", zorder=3)
                lbl.set_picker(True)
                clickable[id(lbl)] = key
                mk = ax.text(label_x + label_w + mk_gap, header_y, marker, color=marker_color,
                             fontsize=fpt(FONT_SIZE), ha="left", va="center", zorder=3)
                mk.set_picker(True)
                clickable[id(mk)] = key

            ax.text(X_BADGE_CENTER, header_y, "Feasibility",
                    color=HEADER_COLOR, fontsize=fpt(FONT_SIZE), fontweight="bold",
                    ha="center", va="center", zorder=3)
            fit_marker, fit_active = _sort_marker("fit_score")
            fit_center_x = (X_GAUGE_TEXT - 1.2 * h_scale + X_TRACK_START + W_TRACK) / 2.0
            fit_label_w = _text_width_points("Fit Score", fpt(FONT_SIZE), True) * _data_units_per_point(ax)
            fit_marker_w = _text_width_points(fit_marker, fpt(FONT_SIZE), True) * _data_units_per_point(ax)
            fit_group_w = fit_label_w + mk_gap + fit_marker_w
            fit_x0 = fit_center_x - fit_group_w / 2.0
            fit_color = SORT_ACTIVE if fit_active else HEADER_COLOR
            fit_marker_color = SORT_ACTIVE if fit_active else SORT_HINT
            fit_label = ax.text(fit_x0, header_y, "Fit Score", color=fit_color,
                                fontsize=fpt(FONT_SIZE), fontweight="bold", ha="left", va="center", zorder=3)
            fit_label.set_picker(True)
            clickable[id(fit_label)] = "fit_score"
            fit_mk = ax.text(fit_x0 + fit_label_w + mk_gap, header_y, fit_marker,
                             color=fit_marker_color, fontsize=fpt(FONT_SIZE), ha="left", va="center", zorder=3)
            fit_mk.set_picker(True)
            clickable[id(fit_mk)] = "fit_score"

        state["clickable"] = clickable

        for display_idx, orig_idx in enumerate(state["order"]):
            item = items[orig_idx]
            y0 = (n - 1 - display_idx) * row_pitch
            yc = y0 + row_height / 2.0

            is_active = item.get("active", True)
            cat = str(item.get("category", "Target"))
            style = CATEGORY_STYLES.get(cat, CATEGORY_STYLES["Target"])
            active_color = style["fg"]
            row_bg = style["bg"] if is_active else BG_INACTIVE

            row_patch = ax.add_patch(
                Rectangle((X_LEFT_BAR, y0), W_BAR, row_height,
                          facecolor=row_bg, edgecolor="none", zorder=1)
            )
            if on_row_click is not None and "idx" in item:
                row_patch.set_picker(True)
                state["row_clicks"][id(row_patch)] = item["idx"]

            if is_active:
                ax.add_patch(
                    Rectangle((X_LEFT_BAR, y0), W_ACCENT, row_height,
                              facecolor=active_color, edgecolor="none", zorder=2)
                )

            rank_w, rank_h = 1.65 * h_scale, 2.25 * v_scale
            _draw_capsule(ax, X_RANK_CENTER - rank_w / 2.0, yc - rank_h / 2.0,
                          rank_w, rank_h, color=active_color, zorder=3)
            ax.text(X_RANK_CENTER, yc, str(fit_rank[orig_idx]), color="#FFFFFF",
                    fontsize=fpt(9.5), fontweight="bold", ha="center", va="center", zorder=4)

            ax.text(X_NAME, yc, str(item.get("name", "")), color=TEXT_PRIMARY,
                    fontsize=fpt(11.0), fontweight="bold", ha="left", va="center", zorder=3)
            residency = item.get("residency", "")
            if residency:
                ax.text(X_RESIDENCY, yc, str(residency), color=TEXT_MUTED,
                        fontsize=fpt(9.2), ha="left", va="center", zorder=3)

            metrics_dict = item.get("metrics", {})
            entries = _draw_stacked_metrics_bar(
                ax=ax, x_start=X_STACK_START, yc=yc, slot_width=W_STACK_SLOT,
                bar_height=H_STACK_BAR, metrics_dict=metrics_dict, max_sum=max_sum,
                row_bg_color=row_bg, scale_mode=scale_mode, show_grid=True,
                label_fontsize=fpt(8.5),
            ) or []
            for patch, tip_text in entries:
                tip_holder["bounds"].append(
                    (patch.get_x(), patch.get_y(),
                     patch.get_width(), patch.get_height(), tip_text)
                )

            pill_w, pill_h = 4.6 * h_scale, 1.95 * v_scale
            _draw_rounded_rect(
                ax, X_BADGE_CENTER - pill_w / 2.0, yc - pill_h / 2.0, pill_w, pill_h,
                radius=0.45, color=style["bg"], zorder=3,
            )
            ax.text(X_BADGE_CENTER, yc, cat, color=style["fg"], fontsize=fpt(9.0),
                    fontweight="bold", ha="center", va="center", zorder=4)

            fit_score_val = float(item.get("fit_score", 0))
            fit_score_clamped = max(0.0, min(100.0, fit_score_val))
            ax.text(X_GAUGE_TEXT, yc, f"{int(round(fit_score_val))}", color=TEXT_PRIMARY,
                    fontsize=fpt(10.5), fontweight="bold", ha="right", va="center", zorder=3)
            track_h = 0.72 * v_scale
            _draw_capsule(ax, X_TRACK_START, yc - track_h / 2.0, W_TRACK, track_h,
                          color=TRACK_BG, zorder=3)
            fill_w = W_TRACK * (fit_score_clamped / 100.0)
            if fill_w > 0:
                _draw_capsule(ax, X_TRACK_START, yc - track_h / 2.0, max(track_h, fill_w),
                              track_h, color=TEAL, zorder=4)

        if draw_frame:
            ax.add_patch(
                Rectangle(
                    (X_LEFT_BAR, 0.0), W_BAR, total_height,
                    facecolor="none", edgecolor="#C2CCD4", linewidth=1.6, zorder=6,
                )
            )

        if footnote:
            ax.text(0.0, -0.015, footnote, transform=ax.transAxes, ha="left", va="top",
                    fontsize=fpt(8.2), fontweight="bold", color="#9A3412", zorder=7)

        fig.canvas.draw_idle()

    def on_click(event):
        artist = event.artist
        mouse = getattr(event, "mouseevent", None)
        if mouse is not None and getattr(mouse, "button", 1) not in (1, None):
            return

        school_idx = state["row_clicks"].get(id(artist))
        if school_idx is not None:
            on_row_click(school_idx)
            return

        if artist is None or not isinstance(artist, Text):
            return
        key = state["clickable"].get(id(artist))
        if key is None:
            return

        if state["sort_key"] == key:
            state["sort_dir"] = "asc" if state["sort_dir"] == "desc" else "desc"
        else:
            state["sort_key"] = key
            state["sort_dir"] = "desc"

        sign = -1.0 if state["sort_dir"] == "desc" else 1.0
        state["order"] = sorted(range(n), key=lambda i: sign * _sort_value(i, key))
        draw_scene()

    if owns_figure:
        plt.subplots_adjust(left=0.0, right=1.0, top=1.0, bottom=0.0)
    tip_cids = _setup_bar_tooltips(fig, ax, tip_holder, fpt)
    pick_cid = fig.canvas.mpl_connect("pick_event", on_click)

    # Standalone figures re-draw the scene on resize themselves. Embedded
    # figures must NOT register a resize handler here: the owner (e.g.
    # RankingBars) re-renders the whole scene with a fresh slot ratio, and a
    # second, stale-closure handler would overwrite that fresh render
    # (matplotlib's CallbackRegistry iterates a snapshot, so a handler
    # disconnected mid-dispatch still fires for that event).
    _cids = {**tip_cids, "pick": pick_cid}
    if owns_figure:
        def _on_resize(event):
            draw_scene()

        _cids["resize"] = fig.canvas.mpl_connect("resize_event", _on_resize)

    ax._rlb_cids = _cids

    draw_scene()

    if save_path:
        fig.savefig(save_path, dpi=dpi)

    return fig, ax


_CHANCE_TO_CATEGORY = {"Likely": "Likely", "Target": "Target", "Reach": "Reach"}


def build_ranking_items(rows):
    """Turn core.compute() rows into items for the ranking list.

    Fit scores and feasibility come straight from core; the 5 metric
    (normalized, raw) pairs come from ranking_core.
    """
    from ranking_core import create_school_metrics

    items = []
    for r in rows:
        items.append({
            "name": r.s["ab"] + (" *" if getattr(r, "missing_major", False) else ""),
            "residency": "In-state" if r.resident else "Out-of-state",
            "metrics": create_school_metrics(r.idx, r.resident),
            "category": _CHANCE_TO_CATEGORY.get(r.chance, "Target"),
            "fit_score": r.fit,
            "active": True,
            "idx": r.idx,
        })
    return items


class RankingBars:
    """Dashboard section for the 'ranking' slot."""

    def __init__(self, store, schools):
        self.store = store
        self.schools = schools

    def build(self, fig, spec):
        self._fig = fig
        self._spec = spec
        self._update_slot_ratio()
        pos = spec.get_position(fig)
        self.ax = fig.add_axes([pos.x0, pos.y0, pos.width, pos.height])
        self.ax.axis("off")
        # When the window is resized/maximized the figure is stretched to the new
        # window aspect, which changes the slot's pixel aspect. Re-derive the slot
        # ratio and rebuild so the equal-aspect data keeps filling the slot
        # (otherwise it letterboxes, leaving left/right padding).
        self._resize_cid = fig.canvas.mpl_connect("resize_event", self._on_resize)

    def _update_slot_ratio(self):
        pos = self._spec.get_position(self._fig)
        slot_w = pos.width * self._fig.get_figwidth()
        slot_h = pos.height * self._fig.get_figheight()
        self.slot_ratio = slot_w / slot_h

    def _on_resize(self, event):
        self._update_slot_ratio()
        rows = getattr(self.store, "latest_rows", None)
        if rows:
            self.render(rows, self.store.state)

    def render(self, rows, state):
        items = build_ranking_items(rows)
        if not items:
            self.ax.clear()
            self.ax.axis("off")
            self.ax.text(0.5, 0.5, "No schools selected", ha="center", va="center",
                         color="#6b7487", transform=self.ax.transAxes)
            return
        note = None
        if any(getattr(r, "missing_major", False) for r in rows):
            note = "* No program in your chosen major; fit score reduced 8%"
        create_ranking_list_figure(
            items, ax=self.ax, scale_mode="relative", show_headers=True,
            layout="compact", on_row_click=self.store.pick_school,
            footnote=note, slot_ratio=self.slot_ratio,
        )
