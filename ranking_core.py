from core import load_schools, chance, DEFAULT_CSV

NAME = "ab"
STATE = "st"
TUITION_IN = "tin"
TUITION_OUT = "tout"
SAT = "sat"
ADM = "adm"      # admission rate, percent
GR = "gr"        # 4yr completion rate, percent
EARN = "earn"    # 10-yr median earnings

_schools = None
_schools_id = None
_max_cache = {}


def set_schools(df):
    """Bind a specific schools DataFrame (e.g., from a custom --csv) and reset max cache."""
    global _schools, _schools_id, _max_cache
    _schools = df
    _schools_id = id(df) if df is not None else None
    _max_cache = {}


def get_schools(df=None):
    """Return the bound DataFrame, or load DEFAULT_CSV once on first access."""
    global _schools, _schools_id, _max_cache
    if df is not None:
        if id(df) != _schools_id:
            set_schools(df)
        return df
    if _schools is None:
        _schools = load_schools(DEFAULT_CSV)
        _schools_id = id(_schools)
        _max_cache = {}
    return _schools


def _max(col: str, df=None) -> float:
    frame = get_schools(df)
    if id(frame) != _schools_id:
        set_schools(frame)
    if col not in _max_cache:
        val = float(frame[col].max()) if len(frame) > 0 else 0.0
        _max_cache[col] = val if val > 0 else 1.0
    return _max_cache[col]


def create_school_metrics(index: int, is_in_state: bool = False, df=None):
    frame = get_schools(df)
    s = frame.iloc[index]

    if is_in_state:
        tuition = s[TUITION_IN]
        tuition_pct = max(0.0, 1.0 - (float(tuition) / _max(TUITION_IN, frame)))
    else:
        tuition = s[TUITION_OUT]
        tuition_pct = max(0.0, 1.0 - (float(tuition) / _max(TUITION_OUT, frame)))
    tuition_label = tuition

    earning = s[EARN]
    earning_pct = float(earning) / _max(EARN, frame)
    earning_label = earning

    sat_pct = float(s[SAT]) / _max(SAT, frame)
    sat_label = s[SAT]

    grad_pct = float(s[GR]) / _max(GR, frame)
    grad_label = round(float(s[GR]), 2)

    admit_label = round(float(s[ADM]), 2)

    return {
        "tuition": (tuition_pct, tuition_label),
        "grad": (grad_pct, grad_label),
        "earning": (earning_pct, earning_label),
        "admit": (float(s[ADM]) / 100.0, admit_label),
        "sat": (sat_pct, sat_label),
    }


def create_school_profile(index: int, selector_stats: dict, state_of_residency: str, active: bool = False, df=None):
    """
    state_of_residency: valid 2 letter state abbreviation
    """
    frame = get_schools(df)
    s = frame.iloc[index]

    is_in_state = state_of_residency == s[STATE]
    residency = "In-state" if is_in_state else "Out-of-state"

    metrics = create_school_metrics(index, is_in_state, frame)

    _p, feasibility = chance(s, selector_stats["sat"])

    return {
        "name": s[NAME],
        "residency": residency,
        "metrics": metrics,
        "category": feasibility,
        "fit_score": 50,
        "active": active,
    }


def generate_ranking_list(indices: list[int], state_of_residency: str, active: bool = False, selector_stats: dict = None, df=None):
    """indices: list of row indices into the core schools frame"""
    if selector_stats is None:
        selector_stats = {"sat": 1420}  # core default SAT
    frame = get_schools(df)
    return [create_school_profile(index, selector_stats, state_of_residency, active, frame) for index in indices]
