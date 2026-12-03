# Built by make_kalp.py from raj_r9_v3.py; edit that script, not this file.
# R9 port of round8/strategies/raj_r8_v3.py by round9/port_r9.py: R9 rules, train-half (intervals 1-150) vol and roster, horizon 5.
# kalp_pnl_r9: kalp_r9_v1 + opt-in fade (default off) and roster_set (round9/strategies/make_pnl.py). Built file: edit the generator.
"""Round 8 dealer, team 3089 (v3).

A customer's side is a noisy forecast of its product's fair move over the next 6 intervals (customer accuracy
estimated live, starting from the training half of the R8 history). Every RFQ, won or not, is evidence about the 50
independent legs all 300 products settle on.

    1. FAIR      robust fit of the 50 leg prices to all 300 screens, with the impact that is not the fair removed first:
                 OUR impact (from our acks) and the RIVALS' impact, tracked: between two clock moves fair prices stay
                 put, so a price update that comes without a clock move (enough independent prices exactly unchanged,
                 or, live, still inside the first 0.5 s tick slot of the interval, every dealer's book trades land
                 there) is exchange impact; what our own acks do not explain is the rivals'. Both decay with each
                 product's impact half-life. Screens that still disagree with the rest are down-weighted.
    2. SIGNAL    each RFQ adds (2x - 1) x side x typical move to its product, shared among its legs. The part of an
                 RFQ's move still to come is conditioned on its product's fair move since the RFQ (customers call the
                 sign of the whole 6-interval move: large where nothing has moved yet, ~0 where the move happened).
    3. GATE      the signal is scaled by the share of the predicted move still earned from the price we saw (posterior
                 mean, prior 1). Floor 0.5, itself scaled by how well the signal predicts the legs from before the RFQs
                 arrived (0 if customers carry no information).
    4. BOOK      at the start of each interval every product is traded by liquidity x (expected gain from the SCREEN
                 minus an inventory skew of up to 20 bps at the limit, minus the fee) / 2 lots, limit-priced at 80 % of
                 the net gain. The gain counts the impact we know (ours and the tracked rivals') at weight 1 and the
                 remaining gap to the fit at weight 1.5.
    5. QUOTES    a fill is worth edge + the move we expect in our favour + inventory relief + a points bonus, scaled by a
                 controller that keeps the cost of flow within a share of the profit made so far, following the
                 rivals' flow (every customer result names its winner).
    6. SAFETY    every quote of an interval may fill at once and book orders may be in flight: both are counted against
                 99 % of the interval / session limits of products and groups. hedge() trades back anything beyond an
                 interval limit; the last 3 intervals move positions inside the session limits.
Constants (settlement rules, leg volatilities, customer roster) are embedded; the estimates come from the training half
of the R8 history only. Bots may not read files.
"""
import math
import operator
import os
import time
import traceback

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[_v] = "1"               # tiny matrices: a threaded BLAS only adds lag on a shared CPU (round7 E48)

import numpy as np

try:
    from rfq.sdk import round_quote as _sdk_round_quote
except Exception:  # pragma: no cover  (never fail at import if the live sdk differs)
    _sdk_round_quote = None


def round_quote(price, tick, side):
    """The sdk's rounding (asks up, bids down) when available; the same rule in plain floats otherwise."""
    if _sdk_round_quote is not None:
        try:
            return _sdk_round_quote(price, tick, side)
        except Exception:
            pass
    t = float(tick)
    n = math.ceil(price / t - 1e-9) if side == "BUY" else math.floor(price / t + 1e-9)
    return round(n * t, 10)


def tick_fraction(tick):
    """A tick as an exact decimal fraction (num, den), den = 10^d, as the sdk's Decimal(str(tick)); NaN if it has none."""
    try:
        from decimal import Decimal
        td = Decimal(str(tick))
        ex = td.as_tuple().exponent
        den = 10 ** (-ex) if ex < 0 else 1
        num = td * den
        if num != num.to_integral_value():
            return float("nan"), float("nan")
        return float(int(num)), float(den)
    except Exception:
        return float("nan"), float("nan")


def round_quotes(px, tick, tnum, tden, buy):
    """round_quote over arrays (Kalp's final, E48), the same values as the sdk's Decimal rounding; near-integer
    quotients (and anything non-finite) go through round_quote itself."""
    if _sdk_round_quote is not None:
        try:
            y = px / tick
            n = np.where(buy, np.ceil(y), np.floor(y))
            out = ((n * tnum) / tden).tolist()
            near = ~(np.abs(y - np.rint(y)) > 1e-6 + 1e-13 * np.abs(y))
            if near.any():
                pl = px.tolist(); tl = tick.tolist(); bl = buy.tolist()
                for j in np.nonzero(near)[0].tolist():
                    out[j] = round_quote(pl[j], tl[j], "BUY" if bl[j] else "SELL")
            return out
        except Exception:
            pass
    return [round_quote(p, t, "BUY" if b else "SELL") for p, t, b in zip(px.tolist(), tick.tolist(), buy.tolist())]


def _make_solve():
    """np.linalg.solve(a, b) for one float64 matrix and one vector, minus its Python argument checks: the same LAPACK
    gufunc (solve1) with the same error object (a singular matrix raises LinAlgError), so the same result bit for bit.
    numpy 1.x only; anything else, or a failed self-test, falls back to np.linalg.solve."""
    try:
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            from numpy.linalg import _umath_linalg
            from numpy.linalg import linalg as _la
            ext = _la.get_linalg_error_extobj(_la._raise_linalgerror_singular)
            g = _umath_linalg.solve1

        def solve(a, b, _g=g, _e=ext):
            return _g(a, b, signature="dd->d", extobj=_e)

        rng = np.random.default_rng(5)
        for n in (2, 7, 50):
            a = rng.standard_normal((n, n)); a = a @ a.T + np.eye(n); b = rng.standard_normal(n)
            if not np.array_equal(solve(a, b), np.linalg.solve(a, b)):
                return np.linalg.solve
        try:
            solve(np.zeros((2, 2)), np.ones(2))
            return np.linalg.solve                     # must raise on a singular matrix, as np.linalg.solve does
        except np.linalg.LinAlgError:
            pass
        return solve
    except Exception:
        return np.linalg.solve


_solve = _make_solve()


class _Sign(dict):
    """side -> +1.0 for "BUY", -1.0 for anything else (the rule `1.0 if s == "BUY" else -1.0`), at dict-lookup speed."""

    def __missing__(self, key):
        return -1.0


_SIGN = _Sign(BUY=1.0, SELL=-1.0)
_GET_CPSQO = operator.itemgetter("customer_id", "product_id", "side", "quantity", "order_id")
_GET_CPS = operator.itemgetter("customer_id", "product_id", "side")
_GET_OID = operator.itemgetter("order_id")
_GET_EXEC = operator.itemgetter("product_id", "quantity", "side", "price_before", "price_after")

# <<< CONSTANTS
RULES = {'T051': {'T006': 2.0}, 'T052': {'T028': 3.0}, 'T053': {'T005': 0.5, 'T051': 1.5, 'T052': 2.0, 'T050': 1.5}, 'T054': {'T053': 2.0, 'T024': 2.0}, 'T055': {'T002': 1.5}, 'T056': {'T055': 1.5, 'T038': 1.0, 'T008': 1.0, 'T054': 1.5, 'T002': 1.0}, 'T057': {'T003': 0.5, 'T036': 0.5, 'T017': 1.5, 'T033': 0.5}, 'T058': {'T035': 2.0}, 'T059': {'T001': 2.0, 'T028': 1.0, 'T056': 0.25}, 'T060': {'T048': 0.5, 'T001': 2.0, 'T022': 0.25, 'T023': 2.0}, 'T061': {'T052': 0.5, 'T017': 1.5, 'T057': 1.5, 'T045': 0.25}, 'T062': {'T015': 0.25, 'T043': 2.0, 'T014': 2.0, 'T027': 2.0, 'T059': 0.25}, 'T063': {'T004': 1.5}, 'T064': {'T061': 2.0}, 'T065': {'T015': 0.25, 'T033': 1.0}, 'T066': {'T055': 1.5}, 'T067': {'T064': 2.0, 'T036': 2.0, 'T042': 1.5, 'T055': 2.0, 'T026': 0.25}, 'T068': {'T023': 1.5}, 'T069': {'T064': 0.5, 'T037': 1.0, 'T029': 1.5, 'T043': 0.25}, 'T070': {'T048': 2.0, 'T030': 0.5}, 'T071': {'T023': 2.0, 'T002': 0.25}, 'T072': {'T029': 0.25, 'T031': 0.5, 'T064': 2.0, 'T003': 0.25, 'T034': 1.5}, 'T073': {'T035': 0.5, 'T008': 0.5, 'T060': 2.0, 'T045': 0.25, 'T054': 0.25}, 'T074': {'T026': 0.5, 'T069': 1.0}, 'T075': {'T002': 0.25, 'T045': 0.25, 'T071': 1.5, 'T047': 1.0, 'T020': 0.25}, 'T076': {'T021': 3.0}, 'T077': {'T020': 1.5, 'T007': 2.0, 'T061': 2.0}, 'T078': {'T051': 1.0, 'T018': 0.5, 'T052': 2.0}, 'T079': {'T041': 1.5, 'T001': 1.5, 'T037': 1.5, 'T011': 1.0}, 'T080': {'T051': 1.0, 'T027': 1.5}, 'T081': {'T062': 2.0, 'T074': 0.5, 'T028': 1.0, 'T023': 0.25}, 'T082': {'T048': 2.0, 'T046': 0.25, 'T063': 2.0, 'T062': 1.5}, 'T083': {'T071': 0.5}, 'T084': {'T050': 1.5, 'T076': 1.0, 'T009': 2.0, 'T034': 2.0, 'T061': 1.0}, 'T085': {'T029': 1.0, 'T028': 0.25}, 'T086': {'T039': 1.0, 'T073': 1.5, 'T060': 1.0}, 'T087': {'T006': 1.0, 'T010': 2.0}, 'T088': {'T081': 2.0, 'T030': 0.5, 'T051': 1.0, 'T007': 0.5, 'T073': 2.0}, 'T089': {'T002': 0.25, 'T027': 1.0, 'T010': 0.25}, 'T090': {'T037': 2.0}, 'T091': {'T071': 1.5}, 'T092': {'T039': 2.0, 'T050': 1.0, 'T006': 1.0, 'T057': 1.0}, 'T093': {'T039': 1.5, 'T073': 2.0, 'T084': 2.0, 'T064': 0.25}, 'T094': {'T037': 0.5}, 'T095': {'T010': 1.0, 'T044': 1.5, 'T035': 2.0, 'T018': 2.0}, 'T096': {'T034': 2.0, 'T035': 1.5, 'T021': 0.25, 'T044': 0.5}, 'T097': {'T005': 1.0, 'T039': 0.5, 'T095': 2.0, 'T065': 1.0, 'T009': 1.0}, 'T098': {'T020': 1.0, 'T025': 1.0, 'T011': 1.0}, 'T099': {'T015': 0.5}, 'T100': {'T026': 0.25, 'T087': 1.0}, 'T101': {'T071': 0.5}, 'T102': {'T041': 0.25, 'T020': 1.0, 'T002': 1.5}, 'T103': {'T019': 1.5, 'T085': 1.5, 'T030': 0.5, 'T002': 2.0, 'T029': 1.0}, 'T104': {'T025': 0.25, 'T044': 1.5}, 'T105': {'T020': 0.5, 'T009': 0.5, 'T049': 1.5, 'T014': 1.5}, 'T106': {'T029': 1.0, 'T022': 1.5}, 'T107': {'T046': 0.5, 'T005': 1.0, 'T028': 0.25, 'T063': 2.0, 'T019': 2.0}, 'T108': {'T052': 2.0}, 'T109': {'T035': 1.5}, 'T110': {'T100': 3.0}, 'T111': {'T031': 0.5}, 'T112': {'T012': 1.0, 'T040': 2.0, 'T027': 0.5, 'T022': 1.0, 'T032': 2.0}, 'T113': {'T025': 2.0}, 'T114': {'T035': 0.25, 'T012': 2.0, 'T003': 0.5, 'T027': 2.0, 'T049': 1.5}, 'T115': {'T051': 2.0, 'T068': 0.5, 'T028': 1.0}, 'T116': {'T060': 3.0}, 'T117': {'T058': 0.5, 'T033': 1.0, 'T007': 1.0}, 'T118': {'T075': 0.5}, 'T119': {'T012': 1.5}, 'T120': {'T017': 0.5}, 'T121': {'T113': 0.5, 'T026': 1.5, 'T096': 0.25, 'T006': 0.25}, 'T122': {'T062': 0.25, 'T031': 1.5}, 'T123': {'T065': 1.5, 'T039': 0.5, 'T041': 1.0, 'T022': 0.5}, 'T124': {'T050': 1.0, 'T030': 2.0, 'T056': 1.5, 'T027': 2.0}, 'T125': {'T111': 1.5, 'T011': 2.0}, 'T126': {'T120': 0.25, 'T038': 1.0, 'T108': 0.25}, 'T127': {'T013': 1.5, 'T032': 0.25, 'T114': 0.5}, 'T128': {'T031': 0.25, 'T067': 1.0, 'T010': 0.25, 'T032': 0.25, 'T003': 0.5}, 'T129': {'T002': 2.0}, 'T130': {'T014': 1.5}, 'T131': {'T040': 1.0, 'T046': 2.0, 'T006': 1.0, 'T052': 1.5, 'T013': 0.5}, 'T132': {'T020': 2.0, 'T004': 0.25, 'T023': 1.0}, 'T133': {'T103': 0.5}, 'T134': {'T007': 1.0, 'T010': 0.25, 'T001': 1.0}, 'T135': {'T011': 2.0}, 'T136': {'T064': 0.5, 'T030': 2.0}, 'T137': {'T039': 1.0, 'T030': 0.25, 'T042': 0.5}, 'T138': {'T133': 1.5, 'T066': 1.5}, 'T139': {'T033': 0.25, 'T024': 1.5, 'T108': 1.5}, 'T140': {'T023': 2.0, 'T122': 1.0, 'T033': 1.5, 'T008': 2.0}, 'T141': {'T092': 3.0}, 'T142': {'T051': 2.0, 'T046': 0.25, 'T039': 1.0, 'T009': 0.5, 'T133': 2.0}, 'T143': {'T018': 2.0, 'T028': 0.5, 'T024': 1.5, 'T039': 1.0, 'T098': 0.25}, 'T144': {'T005': 2.0, 'T022': 2.0}, 'T145': {'T129': 0.5, 'T046': 1.5}, 'T146': {'T018': 0.25, 'T017': 0.5, 'T010': 2.0, 'T034': 0.25, 'T040': 0.5}, 'T147': {'T021': 1.5, 'T036': 1.0, 'T033': 0.5}, 'T148': {'T003': 1.0, 'T042': 0.5, 'T026': 0.25, 'T050': 1.0, 'T045': 0.5}, 'T149': {'T038': 3.0}, 'T150': {'T043': 2.0}, 'T151': {'T032': 1.5, 'T014': 1.5, 'T011': 1.5}, 'T152': {'T008': 1.5}, 'T153': {'T033': 1.0, 'T010': 1.0, 'T132': 1.5, 'T128': 0.25, 'T119': 2.0}, 'T154': {'T008': 1.5, 'T017': 0.5, 'T066': 0.5, 'T051': 2.0}, 'T155': {'T021': 1.5, 'T023': 1.0, 'T013': 0.5, 'T035': 2.0, 'T006': 0.5}, 'T156': {'T002': 2.0, 'T023': 0.25}, 'T157': {'T028': 1.0, 'T020': 0.5}, 'T158': {'T008': 1.5, 'T032': 1.0}, 'T159': {'T102': 1.0, 'T031': 2.0}, 'T160': {'T039': 0.5, 'T121': 0.25, 'T010': 0.5, 'T009': 1.5}, 'T161': {'T049': 1.5, 'T007': 0.25, 'T002': 0.25, 'T021': 1.5}, 'T162': {'T001': 2.0, 'T029': 2.0, 'T140': 2.0, 'T153': 1.5, 'T006': 0.5}, 'T163': {'T132': 2.0, 'T024': 1.5, 'T136': 1.5, 'T121': 2.0}, 'T164': {'T023': 3.0}, 'T165': {'T006': 2.0}, 'T166': {'T007': 1.0, 'T046': 1.5, 'T019': 1.0}, 'T167': {'T006': 2.0, 'T005': 1.0}, 'T168': {'T044': 3.0}, 'T169': {'T143': 3.0}, 'T170': {'T072': 0.5, 'T015': 0.5, 'T123': 1.5}, 'T171': {'T155': 1.5}, 'T172': {'T035': 2.0}, 'T173': {'T040': 2.0, 'T004': 1.5, 'T015': 0.25}, 'T174': {'T042': 2.0, 'T126': 0.5, 'T039': 1.0}, 'T175': {'T111': 0.5}, 'T176': {'T074': 0.25, 'T013': 0.5, 'T071': 2.0}, 'T177': {'T009': 0.5}, 'T178': {'T116': 2.0, 'T049': 2.0, 'T045': 0.25}, 'T179': {'T019': 0.25, 'T146': 0.25, 'T042': 1.5, 'T013': 1.5, 'T097': 0.5}, 'T180': {'T002': 0.25, 'T160': 1.5, 'T001': 1.0, 'T019': 1.0, 'T033': 0.25}, 'T181': {'T006': 1.5, 'T041': 0.5}, 'T182': {'T179': 0.5}, 'T183': {'T020': 1.0, 'T085': 0.25, 'T029': 0.25, 'T021': 1.0, 'T169': 0.25}, 'T184': {'T017': 1.5, 'T152': 0.5, 'T094': 0.5, 'T006': 1.5}, 'T185': {'T088': 1.5, 'T018': 0.25, 'T035': 1.5, 'T049': 1.5, 'T131': 2.0}, 'T186': {'T008': 0.5, 'T016': 0.5}, 'T187': {'T031': 3.0}, 'T188': {'T106': 1.5, 'T142': 2.0}, 'T189': {'T041': 1.5, 'T146': 1.0, 'T038': 0.5}, 'T190': {'T023': 0.5}, 'T191': {'T006': 1.0, 'T167': 2.0, 'T125': 0.5}, 'T192': {'T034': 0.5}, 'T193': {'T005': 2.0, 'T002': 1.5, 'T009': 1.5, 'T035': 0.5, 'T012': 2.0}, 'T194': {'T037': 2.0, 'T028': 2.0, 'T010': 1.0}, 'T195': {'T103': 0.25, 'T010': 0.5, 'T146': 0.25, 'T002': 0.5, 'T006': 0.25}, 'T196': {'T020': 0.5, 'T006': 2.0, 'T021': 1.5}, 'T197': {'T172': 2.0, 'T057': 0.5, 'T056': 1.5, 'T006': 1.5}, 'T198': {'T035': 3.0}, 'T199': {'T173': 0.25, 'T026': 1.5}, 'T200': {'T020': 0.5, 'T043': 1.5, 'T041': 1.5, 'T194': 1.0, 'T054': 2.0}, 'T201': {'T124': 1.5, 'T014': 1.5, 'T026': 1.0, 'T045': 1.5}, 'T202': {'T191': 0.25, 'T091': 0.25}, 'T203': {'T022': 1.0, 'T054': 1.5, 'T002': 1.5}, 'T204': {'T119': 3.0}, 'T205': {'T194': 0.25, 'T037': 1.0, 'T011': 0.25}, 'T206': {'T001': 0.5}, 'T207': {'T010': 0.5, 'T034': 1.0}, 'T208': {'T046': 2.0, 'T033': 1.5, 'T162': 2.0, 'T007': 1.0, 'T035': 1.5}, 'T209': {'T023': 3.0}, 'T210': {'T034': 3.0}, 'T211': {'T008': 0.5}, 'T212': {'T038': 0.25, 'T106': 2.0, 'T084': 0.25}, 'T213': {'T186': 1.5, 'T195': 1.0}, 'T214': {'T014': 3.0}, 'T215': {'T044': 0.5}, 'T216': {'T020': 0.25, 'T035': 0.5, 'T033': 0.25, 'T135': 0.5}, 'T217': {'T042': 1.5, 'T193': 2.0}, 'T218': {'T026': 0.25, 'T195': 0.25, 'T033': 1.5, 'T089': 2.0}, 'T219': {'T042': 1.5, 'T025': 1.5}, 'T220': {'T044': 1.5, 'T034': 1.5, 'T001': 0.5}, 'T221': {'T022': 0.5, 'T175': 0.25}, 'T222': {'T134': 1.5, 'T050': 1.0, 'T128': 2.0}, 'T223': {'T098': 2.0}, 'T224': {'T049': 0.5}, 'T225': {'T005': 0.5}, 'T226': {'T027': 0.5}, 'T227': {'T002': 0.25, 'T026': 1.5}, 'T228': {'T003': 0.25, 'T042': 0.5, 'T005': 0.25, 'T092': 0.5}, 'T229': {'T006': 0.5, 'T020': 0.25, 'T034': 0.25, 'T153': 0.25, 'T050': 2.0}, 'T230': {'T026': 0.5, 'T018': 0.25, 'T071': 0.5, 'T019': 0.25, 'T002': 0.5}, 'T231': {'T203': 2.0}, 'T232': {'T003': 0.5, 'T147': 0.5, 'T001': 0.5, 'T124': 1.5, 'T196': 1.0}, 'T233': {'T015': 0.5}, 'T234': {'T226': 2.0}, 'T235': {'T021': 1.0, 'T015': 2.0, 'T045': 0.25, 'T020': 2.0}, 'T236': {'T006': 0.5, 'T043': 0.25, 'T035': 2.0, 'T009': 2.0, 'T187': 1.0}, 'T237': {'T028': 0.5}, 'T238': {'T029': 2.0, 'T049': 0.25, 'T017': 1.0}, 'T239': {'T232': 0.25, 'T027': 1.5, 'T025': 1.0, 'T011': 0.5}, 'T240': {'T091': 2.0}, 'T241': {'T030': 2.0, 'T237': 1.5, 'T025': 0.5, 'T041': 1.5}, 'T242': {'T219': 1.0, 'T038': 1.5, 'T071': 2.0, 'T127': 1.0}, 'T243': {'T005': 1.5, 'T123': 1.5, 'T033': 0.5, 'T041': 1.0}, 'T244': {'T005': 2.0}, 'T245': {'T042': 0.5, 'T185': 1.5, 'T077': 1.0, 'T026': 2.0}, 'T246': {'T218': 2.0, 'T030': 0.5}, 'T247': {'T034': 0.5}, 'T248': {'T002': 3.0}, 'T249': {'T025': 0.25, 'T243': 0.5, 'T021': 0.25, 'T019': 0.5}, 'T250': {'T196': 0.5, 'T032': 1.5}, 'T251': {'T095': 0.25, 'T142': 1.5, 'T032': 0.25, 'T024': 2.0}, 'T252': {'T029': 2.0, 'T001': 1.0, 'T012': 2.0}, 'T253': {'T041': 0.25, 'T194': 1.5, 'T024': 0.5, 'T015': 2.0, 'T169': 1.5}, 'T254': {'T028': 3.0}, 'T255': {'T176': 2.0, 'T019': 1.5}, 'T256': {'T027': 0.25, 'T045': 0.5, 'T048': 0.25, 'T023': 0.5}, 'T257': {'T121': 1.5}, 'T258': {'T030': 1.0, 'T070': 0.5}, 'T259': {'T159': 1.5}, 'T260': {'T044': 1.0, 'T036': 1.5, 'T037': 2.0, 'T007': 0.25}, 'T261': {'T183': 1.0, 'T030': 0.5, 'T014': 1.5, 'T010': 1.5, 'T017': 2.0}, 'T262': {'T016': 3.0}, 'T263': {'T235': 1.0, 'T007': 1.0}, 'T264': {'T033': 2.0, 'T016': 1.5}, 'T265': {'T129': 1.0, 'T023': 1.0}, 'T266': {'T011': 1.5, 'T029': 0.25, 'T018': 1.0, 'T033': 2.0, 'T028': 0.25}, 'T267': {'T154': 3.0}, 'T268': {'T038': 1.5, 'T035': 2.0}, 'T269': {'T015': 0.5, 'T045': 0.25, 'T162': 2.0, 'T035': 1.0}, 'T270': {'T044': 0.5}, 'T271': {'T018': 3.0}, 'T272': {'T027': 2.0}, 'T273': {'T022': 2.0, 'T012': 2.0, 'T031': 2.0, 'T045': 1.0}, 'T274': {'T037': 3.0}, 'T275': {'T205': 1.0, 'T067': 1.5, 'T125': 2.0}, 'T276': {'T038': 2.0, 'T032': 1.0, 'T016': 1.0}, 'T277': {'T045': 2.0}, 'T278': {'T020': 2.0, 'T047': 2.0, 'T011': 0.25, 'T049': 0.25, 'T004': 1.0}, 'T279': {'T025': 1.0, 'T268': 1.0}, 'T280': {'T035': 1.5}, 'T281': {'T063': 1.5}, 'T282': {'T020': 2.0, 'T022': 2.0, 'T031': 0.5, 'T003': 1.5}, 'T283': {'T003': 1.5, 'T011': 1.5, 'T045': 0.25}, 'T284': {'T035': 2.0}, 'T285': {'T226': 2.0}, 'T286': {'T047': 2.0, 'T015': 1.5, 'T023': 0.5, 'T085': 0.5}, 'T287': {'T047': 2.0, 'T060': 0.5}, 'T288': {'T021': 0.25, 'T003': 2.0, 'T027': 2.0, 'T050': 1.0}, 'T289': {'T037': 1.0, 'T002': 1.5, 'T003': 1.0, 'T040': 1.0}, 'T290': {'T030': 0.5, 'T244': 1.5, 'T048': 1.0, 'T038': 2.0}, 'T291': {'T090': 1.0, 'T023': 0.5, 'T015': 0.5, 'T259': 1.0, 'T006': 0.25}, 'T292': {'T044': 2.0, 'T104': 2.0, 'T222': 1.0, 'T049': 0.5, 'T242': 1.5}, 'T293': {'T021': 1.0, 'T014': 1.5, 'T029': 2.0, 'T041': 0.25}, 'T294': {'T030': 1.0, 'T036': 2.0}, 'T295': {'T044': 2.0, 'T057': 1.0, 'T020': 2.0, 'T041': 0.5, 'T046': 1.0}, 'T296': {'T049': 0.5, 'T006': 0.5}, 'T297': {'T290': 1.5}, 'T298': {'T005': 0.5, 'T014': 1.0, 'T049': 2.0, 'T050': 2.0, 'T021': 1.5}, 'T299': {'T142': 0.25, 'T078': 0.25, 'T028': 1.0, 'T001': 0.25, 'T044': 2.0}, 'T300': {'T215': 0.25, 'T098': 0.25, 'T209': 1.0}}
VOL_BPS = {'T001': 91.3, 'T002': 77.0, 'T003': 80.7, 'T004': 152.3, 'T005': 83.7, 'T006': 121.8, 'T007': 63.0, 'T008': 95.5, 'T009': 130.0, 'T010': 67.8, 'T011': 114.4, 'T012': 74.9, 'T013': 81.1, 'T014': 134.9, 'T015': 86.2, 'T016': 91.5, 'T017': 107.0, 'T018': 75.4, 'T019': 71.0, 'T020': 98.8, 'T021': 76.4, 'T022': 60.1, 'T023': 97.6, 'T024': 90.0, 'T025': 107.5, 'T026': 104.9, 'T027': 81.3, 'T028': 71.6, 'T029': 118.2, 'T030': 65.4, 'T031': 96.5, 'T032': 131.0, 'T033': 139.2, 'T034': 90.4, 'T035': 107.1, 'T036': 82.1, 'T037': 91.1, 'T038': 105.5, 'T039': 82.7, 'T040': 125.6, 'T041': 117.3, 'T042': 62.1, 'T043': 130.5, 'T044': 114.4, 'T045': 99.2, 'T046': 117.8, 'T047': 122.2, 'T048': 68.0, 'T049': 83.1, 'T050': 85.7}
ROSTER = {'VR9J': 0.543, 'CC8V': 0.543, 'ZM0R': 0.538, 'PB8O': 0.518, 'DO1T': 0.515, 'LZ1V': 0.505, 'FF1G': 0.494, 'KW2X': 0.486, 'OA1C': 0.485, 'RF9R': 0.453, 'MP8M': 0.441, 'GB1O': 0.438}
# >>> CONSTANTS

ROSTER_FULL = {'CC8V': 0.548, 'DO1T': 0.5, 'FF1G': 0.5, 'GB1O': 0.4417, 'KW2X': 0.5, 'LZ1V': 0.5, 'MP8M': 0.4479, 'OA1C': 0.5, 'PB8O': 0.5, 'RF9R': 0.446, 'VR9J': 0.547, 'ZM0R': 0.5546}   # whole-history roster (kalp_own_r9 / make_own.py)

GRID = np.arange(-40.0, 26.0)          # candidate edges in bps of fair; negative = through fair (we pay the customer)
_G0 = int(GRID[0]); _G1 = int(GRID[-1])
_SQ2PI = math.sqrt(2 / math.pi)
_NBUCKETS = np.array([200.0, 400.0, 800.0, 1600.0, 4000.0, 10000.0])   # RFQ notional buckets of the clearing curves


class Dealer:
    def __init__(self, horizon=5, alpha_scale=1.0, prior_strength=600.0, new_prior_strength=40.0,
                 skew_bps=20.0, flow_bonus_bps=6.0, order_bonus=6.0, loss_frac=0.35, boost_max=20.0, bonus_budget=5.0,
                 cap_frac=0.99,
                 accept_lo=3.0, accept_hi=25.0, rival_prior=20.0, forget=0.995, end_intervals=3, default_vol_bps=105.0,
                 book=True, book_gamma=2.0, book_stop=1, fit_passes=3, fit_bps=2.5,
                 gate_from=15, gate_t0=1.0, gate_w=1.5,
                 gap_k=0.0, gap_margin_bps=1.0, gap_min=2, book_lim=0.8, book_chunks=1, book_skew_bps=20.0, safety=True,
                 flow_adapt=True, lf_lo=0.2, lf_hi=0.6, lf_step=0.01, lead_margin=0.15, kappa=1.5, adapt_from=20,
                 tilt_max=2.0, limit_sig=None, gap_w=1.5,
                 gate_mode="ratio", gate_tau=0.5, gate_b0=1.0, gate_scale=1.0, gate_floor=0.5, roster_band=0.0,
                 floor_info=True, floor_z=0.0,
                 rival_track=True, rival_w=1.0, rival_same=10, rival_margin=0.15, gap_split=True,
                 grid_lo=-40.0, rival_key="cust", edge_beta=False, beta_max=1.5, q_alpha=1.0, order_val_max=None, flow_val_max=None, l2_cut=None, book_margin_bps=0.0, gap_every=0.0, gap_skew=False, gap_alpha_w=1.0, gap_max_lots=0,
                 cust_mix=False, mix_pi=0.9, mix_tau1=None, mix_mu2=0.0, mix_tau2=1.0, theta_lag=0, theta_dil=0.753,
                 bridge=True, cust_lag=0, mix_clip=False, mix_min_prec=0.0, mix_mode="center", trace=False,
                 fade_k=0.0, fade_min_bps=40.0, fade_margin_bps=6.0, fade_every=0.3, fade_max_lots=40,
                 fade_lot_min=1, fade_ttl=2.0, roster_set="half"):
        # cust_lag 1 (signal agent, R8): score each customer against the fair one interval BEFORE its RFQs arrived and
        # undo the dilution (theta_dil): faster dealers' book trades on those RFQs are in the fair of the RFQ interval's
        # own open, which makes every customer look ~0.4x as informed as it is from a late seat (probe_inf_s23.txt).
        # bridge (signal agent, R8): an RFQ says where its product's fair goes over `horizon` intervals (pure sign model:
        # side = sign(X + Y) with the customer's accuracy, X = move since the RFQ, Y = move still to come). Given the
        # move X already seen, E[Y | side, X] ~= (2x - 1) side 2 sd_Y phi(X / sd_Y) = amp sqrt((h-a)/h) exp(-X^2 / (2 (h-a) vp)):
        # on average over X the linear decay amp (h-a)/h used otherwise, but large where the product has not moved yet
        # and ~0 where the move has already happened. Applied per RFQ to M_now (book) and M (quotes).
        # cust_mix (signal agent, R8): is the roster still right THIS session? Every customer's accuracy is modelled as
        # x_c = 0.5 + theta x (roster_c - 0.5); theta = 1 is the kit (prior weight mix_pi, spread mix_tau1, by default the
        # spread the per-customer prior already implies), the alternative is theta ~ N(mix_mu2, mix_tau2^2) (customers
        # uninformed, weaker, or reversed). theta is estimated from every scored RFQ of every customer at once (sign of
        # the product's fair move over `horizon` intervals), which pins it down ~10x faster than the gate's leg
        # regression. The per-customer prior is centred on 0.5 + theta_eff x (roster - 0.5), theta_eff = posterior mean
        # of theta under the two-component prior: ~1 while the data agree with the kit, the data's own theta otherwise.
        # theta_lag 1 scores against the fair one interval before the RFQs arrived (no dealer can have traded on them),
        # which dilutes the hit rate by theta_dil (sign agreement of a 6- vs 7-interval Gaussian move).
        self.cust_mix = bool(cust_mix); self.mix_pi = float(mix_pi); self.mix_tau1 = mix_tau1
        self.mix_mu2 = float(mix_mu2); self.mix_tau2 = float(mix_tau2)
        self.theta_lag = int(theta_lag); self.theta_dil = float(theta_dil)
        # conservative form (arena probes: theta_hat from our own fair is pushed around by the crowd's book trades,
        # most early in a session): theta_eff kept in [0, 1] (never reverses or amplifies the signal) and left at 1
        # until theta_hat has precision mix_min_prec (8 = sd 0.35, ~12 scored intervals at lag 1)
        self.mix_clip = bool(mix_clip); self.mix_min_prec = float(mix_min_prec)
        # mix_mode "center": theta_eff moves the per-customer prior centre (live hits still pull each customer to its own
        # rate); "scale": x = 0.5 + theta_eff (x_baseline - 0.5), i.e. theta_eff scales the whole signal (0 = off)
        self.mix_mode = mix_mode
        self.th = [0.0, 0.0, 0.0, 0.0]          # sum d (hit - 1/2) and sum d^2, at lag 0 and at lag 1
        self.theta_eff = 1.0; self.w_alt = None; self.theta_hat = None; self.cd = []
        self.trace = bool(trace); self.trace_log = []
        self.bridge = bool(bridge); self.Brec = {}; self._M_br = None
        self.cust_lag = int(cust_lag)
        # --- quote engine options (make_kalp.py)
        self.nc = max(0, int(round((GRID[0] - grid_lo) / 4.0)))      # coarse bins below GRID[0], 4 bps apart
        self.glo = float(GRID[0]) - 4.0 * self.nc
        self.grid = np.concatenate([self.glo + 4.0 * np.arange(self.nc), GRID])
        self.rival_key = rival_key; self._ks = None
        self.edge_beta = bool(edge_beta); self.beta_max = float(beta_max)
        self.q_alpha = float(q_alpha)          # weight of the expected move in a quote's value
        self.order_val_max = order_val_max     # caps on what one filled order (currency) / one unit of notional (bps) is worth
        self.flow_val_max = flow_val_max
        self.book_margin = float(book_margin_bps) * 1e-4   # the book trades only what earns this beyond the fee
        self.gap_every = float(gap_every); self._gap_t = 0.0; self._gap_pend = []   # seconds between gap evaluations (0 = every update)
        self.gap_skew = bool(gap_skew); self.gap_alpha_w = float(gap_alpha_w); self.gap_max_lots = int(gap_max_lots)
        self.l2_cut = l2_cut                   # refuse RFQs whose expected move against us exceeds this (bps)
        self.eb = [0.0] * 5                    # weights, sums of alpha, edge, alpha^2, alpha x edge (winning rivals)
        self.b_edge = 0.0
        self.gap_w = gap_w                     # weight of the fair-vs-screen gap in the book's edge
        # gate_mode "ratio" (harsh_r7_v2): the gate is the posterior mean of b = (leg move that happened from the price
        # we saw) / (move the signal predicted), prior N(gate_b0, gate_tau^2), clipped to [gate_floor, 1]: open from the
        # start, it shrinks the signal when faster dealers have already taken the move. "t": the R7 t-statistic gate.
        self.gate_mode, self.gate_tau, self.gate_b0, self.gate_scale = gate_mode, gate_tau, gate_b0, gate_scale
        self.gate_floor = gate_floor
        self.g_spp = 0.0; self.g_spr = 0.0
        # floor_info: the floor is scaled by how much the signal predicts the legs at all, measured from the fair one
        # interval BEFORE the RFQs arrived (no dealer could have traded on them yet): crowding leaves this near 1,
        # uninformed customers take it to 0 (and the floor with it)
        self.floor_info = floor_info; self.gi_spp = 0.0; self.gi_spr = 0.0; self.b_info = 1.0
        self.floor_z = floor_z                 # floor_info uses (posterior mean - floor_z x posterior sd), 0 = the mean
        # rival_track (off = the baseline exactly): between two clock moves (ticks, interval boundaries) fair prices stay
        # put and impacts do not decay, so a screen that moves without a clock move moved by exchange impact only: ours
        # (known from the acks) or the rivals'. The rivals' part is tracked per product, decays with the product's
        # half-life and is removed from the screens before the fair fit, as our own impact is (see _observe)
        self.rival_track = bool(rival_track)
        self.rival_w = float(rival_w)          # share of the tracked rival impact removed from the screens
        self.rival_same = int(rival_same)      # independents exactly unchanged that prove the clock did not move
        self.rival_margin = float(rival_margin)   # live: seconds of clock skew allowed in the tick-slot test
        self.rv_n = [0, 0, 0, 0]               # observations: impact-only, clock moves, skipped (ours in flight), errors
        # gap_split: the book's gap = -(the impact we know: ours + tracked rivals') + gap_w x (what the fit leaves
        # unexplained, log(fair / screen) + known impact). Known impact is a certain cost (weight 1); the residual is
        # an estimate of unknown impact the fit partly absorbed into the fair (weight gap_w). False: gap_w x log(fair /
        # screen), the baseline (every part at gap_w).
        self.gap_split = bool(gap_split)
        # roster_band: embedded accuracies within this distance of 0.5 are treated as 0.5 (uninformed)
        self.roster = {c: (0.5 if abs(x - 0.5) < roster_band else x) for c, x in (ROSTER_FULL if roster_set == "full" else ROSTER).items()}
        self.flow_adapt = flow_adapt           # flow budget share follows our standing in the flow rankings
        self.lf_lo, self.lf_hi, self.lf_step = lf_lo, lf_hi, lf_step
        self.lead_margin = lead_margin         # wanted lead over the best plausibly eligible rival
        self.kappa = kappa                     # a rival may earn up to kappa x our non-flow profit elsewhere
        self.adapt_from = adapt_from
        self.tilt_max = tilt_max               # orders / volume emphasis bounds
        # OPT-IN, changes outputs: book limit prices rounded to this many significant digits, buys down and sells up
        # (never a worse limit). Short numbers JSON-encode faster: with 6 digits (at most 1e-5 = 0.1 bp of the limit) the
        # worker's check and the runner's send of ~200 book orders take ~80 us less per interval. None = exact.
        self.limit_sig = None if limit_sig is None else int(limit_sig)
        self.lf = None; self.tilt = 1.0; self.riv = {}; self.my_fills = 0.0; self.my_notional = 0.0
        self.lead = (None, None)
        self.safety = safety                   # mid-session: trade back anything beyond an interval limit
        self.book_skew = book_skew_bps * 1e-4  # book inventory skew: log-gain removed at the full limit
        self.book_chunks = int(book_chunks)    # book orders split into this many same-limit chunks
        self.gate_from, self.gate_t0, self.gate_w = gate_from, gate_t0, gate_w   # signal gate (see _new_interval)
        self.gap_k = gap_k                     # intra-interval gap trades: lots = gap_k x liquidity x (gain - fee - margin)
        self.gap_margin = gap_margin_bps * 1e-4
        self.gap_min = gap_min                 # smallest gap trade (lots)
        self.book_lim = book_lim               # book limit price: this share of the net gain may be paid away in the walk
        self.fit_passes = fit_passes           # fair value: rounds of "fit, then distrust the screens that disagree"
        self.fit_bps = fit_bps                 # a screen further than this from the fit is treated as carrying impact
        self.book_on = book                    # stage 2: trade the signal on the exchange at the start of each interval
        self.book_gamma = book_gamma           # 1 = size as if we were alone; larger = leave room for rivals / error
        # post-batch overshoot fade (make_fade.py): trade against a screen the crowd pushed past fair + alpha
        self.fade_k = float(fade_k); self.fade_min = fade_min_bps / 1e4; self.fade_margin = fade_margin_bps / 1e4
        self.fade_every = float(fade_every); self.fade_max_lots = int(fade_max_lots); self.fade_lot_min = int(fade_lot_min)
        self._fade_t = 0.0; self.fade_n = [0, 0, 0]      # calls, orders, lots
        self.fade_ttl = float(fade_ttl); self._fade_pend = []    # (time sent, product, signed lots): own reservation
        self.book_stop = book_stop             # no new book trades in the last few intervals
        self.h = int(horizon)                  # intervals over which a customer's information plays out
        self.alpha_scale = alpha_scale         # 1 = trust the measured accuracies fully
        self.prior_strength = prior_strength   # the roster counts as this many observed RFQs per customer
        self.new_prior_strength = new_prior_strength   # an unknown customer starts at 0.5 with this weight
        self.skew_bps = skew_bps               # value of using up / freeing a product's whole limit
        self.flow_bonus_bps = flow_bonus_bps   # what one unit of customer notional is worth in points (stage 3)
        self.order_bonus = order_bonus         # what one filled order is worth in points, in currency (stage 3)
        self.cap_frac = cap_frac               # share of each limit the worst case may use
        self.accept_lo, self.accept_hi = accept_lo, accept_hi   # customers' hidden limit: uniform between these bps
        self.rival_prior = rival_prior
        self.forget = forget
        self.end_intervals = end_intervals
        self.default_vol = default_vol_bps
        self.loss_frac = loss_frac             # flow may cost at most this share of the profit made so far ...
        self.bonus_budget = bonus_budget       # ... plus this much per interval
        self.boost_max = boost_max             # ceiling on how far the bonuses are scaled up while under budget
        self.lam = 1.0; self.flow_pnl = 0.0; self.n_fills = 0; self.ctrl_k = None
        self.lf = loss_frac
        self.quoted_k = None; self.max_breaches = 10
        self.ready = False
        self.failed = 0
        # ---- speed bookkeeping (no effect on decisions)
        self._post_due = False                 # the deferred half of _new_interval() is waiting (see _post)
        self._qrec = None                      # the last quote()'s per-RFQ arrays; turned into self.open records lazily
        self._live = {}; self._live_k = None   # quotes of ours live at the exchange this interval (what we last sent)
        self._q_full = False                   # next quote() sends every RFQ (prices and None), as the original did
        self._rq = None                        # this interval's parsed RFQs (quote)
        self._sigv = 0                         # bumped whenever beta or M change
        self._pwv = 0                          # bumped whenever a P(win) curve is recomputed
        self._gc = None
        try:                                   # no collector pauses between a market and our book: collect per interval
            import gc
            gc.disable()
            self._gc = gc
        except Exception:
            self._gc = None

    # ----------------------------------------------------------------------------------------------------------
    # setup: products, formulas expanded to the independent legs, limits
    # ----------------------------------------------------------------------------------------------------------
    def _setup(self, market):
        specs = market["products"]
        self.ids = list(specs)
        self.idx = {p: i for i, p in enumerate(self.ids)}
        n = len(self.ids)
        rules = {p: r for p, r in RULES.items() if p in self.idx and all(q in self.idx for q in r)}
        self.legs = [p for p in self.ids if p not in rules]
        lcol = {p: j for j, p in enumerate(self.legs)}
        self.leg_idx = np.array([self.idx[p] for p in self.legs])
        # W[p, j] = units of leg j that one unit of product p settles on (formulas of formulas are expanded)
        W = np.zeros((n, len(self.legs)))
        memo = {}

        def expand(p):
            if p not in memo:
                row = np.zeros(len(self.legs))
                if p in rules:
                    for q, w in rules[p].items():
                        row = row + w * expand(q)
                else:
                    row[lcol[p]] = 1.0
                memo[p] = row
            return memo[p]

        for p in self.ids:
            W[self.idx[p]] = expand(p)
        self.W = W
        self.leg_var = np.array([(VOL_BPS.get(p, self.default_vol) / 1e4) ** 2 for p in self.legs])

        def col(key, default):
            return np.array([float(specs[p].get(key, default) or default) for p in self.ids])

        self.tick = col("tick_size", 0.01)
        self.liq = col("liquidity", 5000.0)        # k: lot i of an exchange order fills at price x e^(i/k)
        self.fee = col("fee_rate", 0.0002)
        self.hl = col("impact_half_life", 10.0)    # seconds for an impact to halve (on average)
        self.I = np.zeros(n)                       # OUR OWN outstanding impact in each screen price (log); known exactly
        self.L = None                              # fair price of each leg
        self.t_last = None; self.ver_last = None; self.ver_open = None
        self.ticks_per_version = 1.0
        self.screen = None
        self.Rv = np.zeros(n)                      # RIVALS' outstanding impact in each screen price (log), tracked
        self._rv_own = np.zeros(n); self._rv_owned = False   # our own impact added since the last observation (acks)
        self._rv_S = None; self._rv_lS = None; self._rv_ver = None; self._rv_k = None; self._rv_t = None
        self._rv_inflight = 0; self._rv_first = False; self._rv_T = self.rival_same
        self._rv_off = float("inf"); self._rv_slot_ok = False   # live: clock offset to the exchange (see _observe)
        self.book_k = None
        self.infl_up = np.zeros(n); self.infl_dn = np.zeros(n)      # book orders sent and not yet confirmed
        self.q_up = np.zeros(n); self.q_dn = np.zeros(n)            # quotes that may have filled at the last match
        self.M_now = np.zeros(len(self.legs))
        big = 1e12
        self.ilong = col("interval_max_long", big); self.ishort = col("interval_max_short", big)
        self.slong = np.minimum(col("max_long", big), self.ilong); self.sshort = np.minimum(col("max_short", big), self.ishort)
        groups = market.get("groups") or market.get("risk_groups") or []
        self.g_of = [[] for _ in range(n)]         # product -> [(group number, weight)]
        self.g_members = []
        g_il, g_sl = [], []
        for g, grp in enumerate(groups):
            members = [(self.idx[p], float(w)) for p, w in grp["weights"].items() if p in self.idx]
            self.g_members.append(members)
            for i, w in members:
                self.g_of[i].append((g, w))
            g_il.append(float(grp.get("interval_limit", big))); g_sl.append(float(grp.get("limit", big)))
        self.g_ilim = np.array(g_il); self.g_slim = np.minimum(np.array(g_sl), self.g_ilim) if g_il else np.array(g_sl)
        self.n_intervals = (market.get("round") or {}).get("NUM_INTERVALS")
        self.max_breaches = int((market.get("round") or {}).get("MAX_BREACHES", 10) or 10)
        # state
        self.k = None                  # current interval
        self.fair_open = {}            # interval -> fair of every product when the interval opened
        self.A = {}                    # interval -> expected log move of each leg implied by that interval's RFQs
        self.seen = {}                 # interval -> (customers, product numbers, sides) for scoring customers later
        self.open = {}                 # interval -> {order_id: [customer, product number, side, fair, our edge]}
        self.cust = {}                 # customer -> [hits, n] measured live
        self.rival = {}                # customer -> [exact rival edges per bin, censored per bin] (views into _R)
        self.M = np.zeros(len(self.legs))
        self.L_open = {}               # interval -> leg fair prices when it opened
        self.gate = 1.0; self.gate_num = 0.0; self.gate_den = 0.0; self.gate_n = 0
        # ---- speed (same outputs): constants computed once, padded group tables for vectorised group sums that add the
        # members in their original order (bit-identical to the Python sums), tick fractions for vectorised rounding
        nl = len(self.legs)
        self.n = n
        self.eye_reg = 1e-9 * np.eye(nl)
        self.p_accept = np.clip((self.accept_hi - self.grid) / (self.accept_hi - self.accept_lo), 0.0, 1.0)
        ng = len(self.g_members)
        self.ng = ng
        mcol = max((len(mem) for mem in self.g_members), default=0)
        self.g_idx = np.zeros((ng, mcol), dtype=int); self.g_w = np.zeros((ng, mcol))
        for g, mem in enumerate(self.g_members):
            for c, (i, w) in enumerate(mem):
                self.g_idx[g, c] = i; self.g_w[g, c] = w
        self.g_wpos = self.g_w > 0
        # member slot x group (C order): a sum over axis 0 adds the slots in member order, one row at a time
        self.g_idxT = np.ascontiguousarray(self.g_idx.T); self.g_wT = np.ascontiguousarray(self.g_w.T)
        self.g_wposT = np.ascontiguousarray(self.g_wpos.T)
        tf = [tick_fraction(t) for t in self.tick.tolist()]
        self.tnum = np.array([a for a, _ in tf]); self.tden = np.array([b for _, b in tf])
        self._gc_due = 0
        self.cix = {}; self.cnames = []                # customer id -> small int (RFQ bookkeeping)
        # W is 8.6 % non-zero: the fit's design matrix and the sensitivities are written only at its non-zeros, into
        # arrays whose zeros never change (elementwise the same products and quotients as the dense expressions)
        nzi, nzj = np.nonzero(W)
        self.nzi, self.nzj = nzi, nzj
        self.nzf = nzi * nl + nzj
        self.Wnz = W[nzi, nzj]
        self.Bm = np.zeros((n, nl)); self.Bm_f = self.Bm.reshape(-1)
        self.Bwm = np.zeros((n, nl)); self.Bwm_f = self.Bwm.reshape(-1)       # a separate buffer: B.T @ B is syrk
        self.beta = np.zeros((n, nl)); self.beta_f = self.beta.reshape(-1)
        self.thr = self.fit_bps * 1e-4
        cap = self.cap_frac
        self.capL_i = cap * self.ilong; self.capS_i = cap * self.ishort; self.capG_i = cap * self.g_ilim
        self.capL_s = cap * self.slong; self.capS_s = cap * self.sshort; self.capG_s = cap * self.g_slim
        self.cap_l = {False: (self.capL_i.tolist(), self.capS_i.tolist(), self.capG_i.tolist()),
                      True: (self.capL_s.tolist(), self.capS_s.tolist(), self.capG_s.tolist())}
        self.ncap_l = {False: (-self.capS_i).tolist(), True: (-self.capS_s).tolist()}
        self.ilong1 = np.maximum(self.ilong, 1.0); self.ishort1 = np.maximum(self.ishort, 1.0)
        self.liq2 = 2 * self.liq
        self.liq_l = self.liq.tolist()
        self.ilong_e = self.ilong + 1e-9; self.ishort_e = -self.ishort - 1e-9; self.g_ilim_e = self.g_ilim + 1e-9
        self.ids_arr = np.array(self.ids, dtype=object)
        self.has_g = np.array([bool(x) for x in self.g_of], dtype=bool)
        # per product and book side: [(group, |w|, counts against the group's long side)]; w x s > 0 for s = +-1
        self.g_buy = [[(g, abs(w), w > 0) for g, w in self.g_of[i]] for i in range(n)]
        self.g_sell = [[(g, abs(w), w < 0) for g, w in self.g_of[i]] for i in range(n)]
        # rival records of all customers in one array (row = customer): one multiply forgets them all, one 2-D step
        # computes every stale P(win) curve
        self._R = np.zeros((16, 2, len(self.grid))); self._nR = 0; self._rrow = {}
        self._PW = np.zeros((16, len(self.grid))); self._pw_dirty = np.ones(16, dtype=bool)
        self.ready = True
        if self._gc is not None:
            try:                               # everything alive now is permanent: later collections skip it
                self._gc.collect(); self._gc.freeze()
            except Exception:
                pass

    # ----------------------------------------------------------------------------------------------------------
    # 1. fair value
    # ----------------------------------------------------------------------------------------------------------
    def _gsum(self, up, dn):
        """Per group: sum over its members of (w x up[i] if w > 0 else w x dn[i]), and the same with up / dn swapped.
        Member slots are the rows of a 2-D array; a numpy sum over axis 0 adds them one row at a time in member order,
        so the result is the Python sum's (only the sign of an all-zero sum may differ, which no comparison sees)."""
        if not self.ng:
            return np.zeros(0), np.zeros(0)
        w = self.g_wT; ii = self.g_idxT; p = self.g_wposT
        a = w * up[ii]; b = w * dn[ii]
        return np.where(p, a, b).sum(0), np.where(p, b, a).sum(0)

    def _pos(self, portfolio):
        """Positions as an array in product order (live portfolios list every product in that order: one fromiter)."""
        P = portfolio.get("positions") or {}
        n = self.n
        if len(P) == n:
            try:
                if list(P) == self.ids:
                    return np.fromiter(P.values(), dtype=float, count=n)
            except Exception:
                pass
        pos = np.zeros(n)
        for p, v in P.items():
            j = self.idx.get(p)
            if j is not None:
                pos[j] = float(v)
        return pos

    def _prices(self, px):
        """Screen prices in product order: the exchange lists them in that order, so after one key check the values are
        read in a single pass (the same numbers as looking up every product)."""
        n = self.n
        if len(px) == n:
            try:
                if list(px) == self.ids:
                    return np.fromiter(px.values(), dtype=float, count=n)
            except Exception:
                pass
        return np.fromiter(map(px.__getitem__, self.ids), dtype=float, count=n)

    def _fair(self, market):
        """Fair price of every product, without trusting any single screen price.

        A screen price = fair x (our impact) x (rivals' impact). Ours we know exactly. Rivals' we cannot see, but
        each leg is priced ~25 times over: by its own screen and by every formula product that contains it, and a
        rival's trade moves only the product it traded. So we fit the 50 leg prices to all 300 screens and give
        little weight to the screens that disagree with the rest (those carry somebody's impact)."""
        S = self._prices(market["prices"])
        self.screen = S
        self._decay(market)
        y = np.log(S) - self.I
        if self.rival_track:
            y = y - self.rival_w * self.Rv
        L = self.L if self.L is not None else np.exp(y[self.leg_idx])
        F = self.W @ L
        r = y - np.log(F)                             # how far each screen is from the last fit
        nzi = self.nzi; nzf = self.nzf
        Bv = (self.Wnz * L[self.nzj]) / F[nzi]        # B = W x L / F (how each screen responds to each leg), non-zeros
        B = self.Bm
        self.Bm_f[nzf] = Bv
        Bw = self.Bwm; Bw_f = self.Bwm_f
        step = np.zeros(len(L))
        passes = self.fit_passes
        for it in range(passes):
            # B x w: the first pass has w = 1 (x 1.0 is exact), later ones the screens' weights
            Bw_f[nzf] = Bv if it == 0 else Bv * w[nzi]
            G = B.T @ Bw
            G += self.eye_reg
            step = _solve(G, Bw.T @ r)
            if it < passes - 1:                       # the last pass's weights were never used
                miss = np.abs(r - B @ step)
                w = np.minimum(1.0, self.thr / np.maximum(miss, 1e-12))
        self.L = L * np.exp(step)
        return self.W @ self.L                        # an independent product's row of W is just itself

    def _decay(self, market):
        """Our own impact fades with a half-life in seconds. Live we read the clock; the simulator has none, so
        there we count price versions (10 clock moves per interval, however many versions the trades add)."""
        ver = market.get("price_version")
        if market.get("closes_at") is not None:
            now = time.time()
            dt = 0.0 if self.t_last is None else max(0.0, now - self.t_last)
            self.t_last = now
        else:
            try:
                dt = 0.5 * self.ticks_per_version * max(0, int(ver) - int(self.ver_last))
            except Exception:
                dt = 0.0
        self.ver_last = ver
        if dt > 0:
            self.I *= 0.5 ** (dt / self.hl)

    # ----------------------------------------------------------------------------------------------------------
    # rival impact (rival_track)
    # ----------------------------------------------------------------------------------------------------------
    def _observe(self, market, om=False):
        """Attribute screen moves that came without a clock move to the rivals' impact.

        Between two price versions with no clock move (tick or interval boundary) the fair prices stay put and no impact
        decays: every screen change is exchange impact, ours (the acks) or the rivals'. The clock did not move if
          - at least T independent products are exactly unchanged (a clock move moves every fair price by ~30 bps a
            tick, so a rounded price stays put ~1 % of the time; T is raised when the ticks are coarse), or
          - live (`closes_at` known): every update since the interval's market is still in its first tick slot (all
            the dealers' book trades land there). The slot is read from our clock against the exchange's `closes_at`;
            a market is always processed after it was published, so the session's smallest (now - interval start) at
            a market bounds how far our clock may be behind the exchange's, and it is added back; `rival_margin`
            seconds more are allowed. A market whose offset is beyond one interval (e.g. the provisional deadline
            before the start) switches the rule off until the next market, or
          - simulator (no clock): it is the first update after the interval's market (the engine runs every dealer's
            book between the market and that update, on the same price row).
        Anything else is a clock move: the tracked impact decays by the elapsed time (live) or one tick (simulator), and
        that update's own change is not attributed. While our own trades are unacknowledged nothing is attributed (the
        update may carry our impact before we know it). Our impact is subtracted as the acks report it, so between two
        clock moves (our impact + the rivals') absorbs the whole screen change and the fit's input does not move."""
        try:
            px = market.get("prices")
            if not px:
                return
            k = int(market.get("interval_id", 0))
            if om:
                self._rv_inflight = 0
            elif self._rv_inflight > 0:
                self.rv_n[2] += 1
                return
            ver = market.get("price_version")
            if not om and k == self._rv_k and ver == self._rv_ver and not self._rv_owned:
                return
            S = self._prices(px)
            if not (S > 0).all():
                return
            lS = np.log(S)
            ca = market.get("closes_at")
            live = ca is not None
            now = time.time() if live else 0.0
            isec = float(market.get("interval_seconds") or 5.0)
            clock = True
            if self._rv_S is not None and not om and k == self._rv_k:
                li = self.leg_idx
                same = S[li] == self._rv_S[li]
                if self._rv_owned:
                    same &= self._rv_own[li] == 0.0
                if int(np.count_nonzero(same)) >= self._rv_T:
                    clock = False
                elif self._rv_first:
                    if not live:
                        clock = False
                    elif self._rv_slot_ok:
                        el = now - (float(ca) - isec) + max(0.0, -self._rv_off)
                        clock = math.floor((el + self.rival_margin) / (isec / 10.0)) != 0
            if clock:
                if live:
                    dt = 0.0 if self._rv_t is None else max(0.0, now - self._rv_t)
                    self._rv_t = now
                else:
                    dt = isec / 10.0
                if dt > 0:
                    self.Rv *= 0.5 ** (dt / self.hl)
                self._rv_first = om
                self.rv_n[1] += 1
                if om and live:
                    off = now - (float(ca) - isec)
                    self._rv_slot_ok = -isec <= off <= isec
                    if self._rv_slot_ok and off < self._rv_off:
                        self._rv_off = off
                if om:
                    # tick test threshold: expected number of independents a clock move leaves unchanged (rounding)
                    li = self.leg_idx
                    rel = self.tick[li] / S[li]
                    p = np.minimum(1.0, 0.4 * rel / np.sqrt(self.leg_var / 10.0))
                    e = float(p.sum())
                    t = max(self.rival_same, int(math.ceil(e + 5.0 * math.sqrt(e) + 3.0)))
                    self._rv_T = t if t <= 0.8 * len(li) else 10 ** 9
            else:
                d = lS - self._rv_lS
                if self._rv_owned:
                    d -= self._rv_own
                self.Rv += d
                if not live:
                    self._rv_first = False
                self.rv_n[0] += 1
            self._rv_S = S; self._rv_lS = lS; self._rv_ver = ver; self._rv_k = k
            if self._rv_owned:
                self._rv_own[:] = 0.0; self._rv_owned = False
        except Exception:
            self.rv_n[3] += 1
            self.failed += 1; self.last_error = traceback.format_exc()

    def on_ack(self, ack):
        """Our own exchange trades moved the price by quantity / k: that is impact, not a fair move."""
        try:
            if self._post_due:
                self._post()
            if self.rival_track and self.ready and self._rv_inflight > 0:
                # only the ack of a TRADE batch ends an in-flight book / hedge batch (review fix): quote acks (no
                # executions; a rejected quote is STALE_QUOTE) must not, or our own impact would be read as the rivals'
                a_ = ack or {}
                if ("executions" in a_ or "execution" in a_
                        or (a_.get("status") == "rejected" and a_.get("code") != "STALE_QUOTE")):
                    self._rv_inflight -= 1
            exs = (ack or {}).get("executions") or []
            if not exs:
                return
            idx = self.idx; liq = self.liq_l
            try:
                # live executions carry every field: read them in one pass (missing keys fall back to the loop)
                pids, qs, sides, befores, afters = zip(*map(_GET_EXEC, exs))
                ii = list(map(idx.__getitem__, pids))
                qq = list(map(float, qs))
                bb = [s == "BUY" for s in sides]
                if all(befores) and all(afters):
                    dv = [math.log(float(a) / float(b)) for a, b in zip(afters, befores)]
                else:
                    dv = [math.log(float(a) / float(b)) if b and a else (1.0 if s else -1.0) * q / liq[i]
                          for a, b, s, q, i in zip(afters, befores, bb, qq, ii)]
                exs = ()
            except Exception:
                ii = []; dv = []; qq = []; bb = []
            for ex in exs:
                i = idx.get(ex.get("product_id"))
                if i is None:
                    continue
                q = float(ex.get("quantity", 0.0))
                s = 1.0 if ex.get("side") == "BUY" else -1.0
                before, after = ex.get("price_before"), ex.get("price_after")
                if before and after:                   # live fills say exactly where we left the price
                    v = math.log(float(after) / float(before))
                else:
                    v = s * q / liq[i]
                ii.append(i); dv.append(v); qq.append(q); bb.append(s > 0)
            if not ii:
                return
            if len(set(ii)) == len(ii):
                # every product once (one book order per product): one add / clamp per product, as the loop did
                ia = np.array(ii, dtype=np.intp)
                self.I[ia] += np.array(dv)
                if self.rival_track:
                    self._rv_own[ia] += np.array(dv); self._rv_owned = True
                b = np.array(bb, dtype=bool); qa = np.array(qq)
                if b.any():
                    j = ia[b]
                    self.infl_up[j] = np.maximum(0.0, self.infl_up[j] - qa[b])
                if not b.all():
                    j = ia[~b]
                    self.infl_dn[j] = np.maximum(0.0, self.infl_dn[j] - qa[~b])
            else:
                for i, v, q, b in zip(ii, dv, qq, bb):
                    self.I[i] += v
                    if self.rival_track:
                        self._rv_own[i] += v; self._rv_owned = True
                    if b:
                        self.infl_up[i] = max(0.0, self.infl_up[i] - q)
                    else:
                        self.infl_dn[i] = max(0.0, self.infl_dn[i] - q)
        except Exception:
            self.failed += 1; self.last_error = traceback.format_exc()

    # ----------------------------------------------------------------------------------------------------------
    # exchange book (stage 2): buy each product up to the price where the last lot only breaks even
    # ----------------------------------------------------------------------------------------------------------
    def on_market(self, market, portfolio, exchange=None):
        try:
            if self._post_due:
                self._post()
            if self.rival_track and self.ready:
                self._observe(market, om=True)
            out = self._book(market, portfolio)
            if self.rival_track and out:
                self._rv_inflight += 1
            return out
        except Exception:
            self.failed += 1; self.last_error = traceback.format_exc()
            return []

    def _book(self, market, portfolio):
        if not self.book_on or market.get("closing"):
            return []
        if not self.ready:
            self._setup(market)
        k = int(market.get("interval_id", 0))
        if k == self.book_k:
            self._q_full = True                       # the same interval's market again (start, reconnect): resend all
            return []
        # last interval's quotes: we do not know yet which filled. _new_interval() leaves their reset to _post(), so
        # these are the values the original copied before _tick()
        q_up, q_dn = self.q_up, self.q_dn
        fair = self._tick(market, defer=True)         # reads this interval's RFQs into the signal
        self.book_k = k
        infl_up = self.infl_up; infl_dn = self.infl_dn
        infl_up.fill(0.0); infl_dn.fill(0.0)          # whatever was not confirmed by now was rejected
        left = None if self.n_intervals is None else self.n_intervals - k
        if left is not None and left < self.book_stop:
            return []
        if int(portfolio.get("breach_count", portfolio.get("breaches", 0)) or 0) >= self.max_breaches - 2:
            return []
        S = self.screen
        # log gain we expect from one unit bought at the screen: the move still to come + any gap to fair
        if self.gap_split:
            known = self.I + self.rival_w * self.Rv if self.rival_track else self.I
            edge = self.beta @ self.M_now - known + self.gap_w * (np.log(fair / S) + known)
        else:
            edge = self.beta @ self.M_now + self.gap_w * np.log(fair / S)
        pos = self._pos(portfolio)
        if self.book_skew:
            # capacity is worth something: near the long limit a buy uses the last room and a sell frees it
            # (max(limit, 1) precomputed per side; clip(x, -1, 1) = min(max(x, -1), 1))
            lim = np.where(pos > 0, self.ilong1, self.ishort1)
            edge = edge - self.book_skew * np.minimum(np.maximum(pos / lim, -1.0), 1.0)
        sgn = np.sign(edge)
        net = np.abs(edge) - self.fee - self.book_margin      # ... after the fee (and the margin)
        # lot i costs i/k more than the first: the n-th lot stops paying at n = k x net
        size = np.floor(self.liq * net / self.book_gamma)
        want = np.nonzero(size >= 1)[0]
        if not len(want):
            return []
        closing = left is not None and left < self.end_intervals
        # this portfolio does not include the last match yet: assume every quote we had out filled (worst case)
        up, dn = pos + q_up, pos - q_dn
        gup, gdn = self._gsum(up, dn)
        profit = size * net - size ** 2 / self.liq2
        order = want[np.argsort(-(profit * S)[want])]
        if self.book_chunks != 1:
            return self._book_seq(order, sgn, net, size, S, up, dn, gup, gdn, closing)
        if closing:
            capL, capS = self.capL_s, self.capS_s
        else:
            capL, capS = self.capL_i, self.capS_i
        # Each product is booked once, so only the group sums carry state from one product to the next: products in
        # no group are sized in one vectorised step; the grouped ones go through the sequential pass in book order.
        s = sgn[order]
        buy = s > 0
        room = np.where(buy, capL[order] - up[order], capS[order] + dn[order])
        so = size[order]
        nlot = np.minimum(so, np.floor(room))         # = int(min(size, floor(room))) for every product without groups
        hg = np.nonzero(self.has_g[order])[0]
        if len(hg):
            gb, gs = self.g_buy, self.g_sell
            gupl = gup.tolist(); gdnl = gdn.tolist(); capG = self.cap_l[closing][2]
            fl = math.floor
            res = []
            for i, b, rm, sz in zip(order[hg].tolist(), buy[hg].tolist(), room[hg].tolist(), so[hg].tolist()):
                if rm < 1.0:                          # floor(min(rm, ...)) < 1 whatever the groups say: nothing booked
                    res.append(0)
                    continue
                glist = gb[i] if b else gs[i]
                for g, aw, us in glist:
                    x = (capG[g] - gupl[g]) / aw if us else (capG[g] + gdnl[g]) / aw
                    if x < rm:                        # rm = min(rm, x)
                        rm = x
                nl = int(min(sz, fl(rm)))
                if nl < 1:
                    res.append(0)
                    continue
                res.append(nl)
                for g, aw, us in glist:
                    if us:
                        gupl[g] += aw * nl
                    else:
                        gdnl[g] -= aw * nl
            nlot[hg] = res
        sel = np.nonzero(nlot >= 1)[0]
        if not len(sel):
            return []
        oi = order[sel]
        q = nlot[sel].astype(np.int64)
        bs = buy[sel]
        # never pay, on average, more than half-way to break-even (someone else may have moved the price first)
        limit = S[oi] * np.exp(s[sel] * self.book_lim * net[oi])
        if self.limit_sig is not None:
            limit = self._round_limits(limit, bs)
        if bs.any():
            infl_up[oi[bs]] = q[bs]
        if not bs.all():
            infl_dn[oi[~bs]] = q[~bs]
        trades = [{"product_id": p, "side": "BUY" if b else "SELL", "quantity": qq, "limit_price": lp}
                  for p, b, qq, lp in zip(self.ids_arr[oi].tolist(), bs.tolist(), q.tolist(), limit.tolist())]
        return [{"type": "trades", "trades": trades}]

    def _round_limits(self, limit, buy):
        """limit_sig significant digits, buys rounded down and sells up (decimal scale 10^k: the result prints short)."""
        try:
            e = np.floor(np.log10(limit)) - (self.limit_sig - 1)
            up = e < 0
            k = np.abs(e)
            sc = 10.0 ** k
            x = np.where(up, limit * sc, limit / sc)
            x = np.where(buy, np.floor(x), np.ceil(x))
            out = np.where(up, x / sc, x * sc)
            if np.all(np.isfinite(out)) and np.all(out > 0):
                return out
        except Exception:
            pass
        return limit

    def _book_seq(self, order, sgn, net, size, S, up, dn, gup, gdn, closing):
        """The book's original sequential pass (needed only when orders are split into chunks, book_chunks > 1)."""
        llong, lshort = (self.slong, self.sshort) if closing else (self.ilong, self.ishort)
        glim = self.g_slim if closing else self.g_ilim
        cap = self.cap_frac
        up = up.tolist(); dn = dn.tolist(); gup = gup.tolist(); gdn = gdn.tolist()
        capL = (cap * llong).tolist(); capS = (cap * lshort).tolist(); capG = (cap * glim).tolist()
        sgl = sgn.tolist(); netl = net.tolist(); sizel = size.tolist(); Sl = S.tolist()
        g_of = self.g_of; ids = self.ids; infl_up = self.infl_up; infl_dn = self.infl_dn
        blim = self.book_lim; bch = self.book_chunks
        trades = []
        for i in order.tolist():
            s = sgl[i]
            room = capL[i] - up[i] if s > 0 else capS[i] + dn[i]
            for g, w in g_of[i]:
                if w * s > 0:
                    room = min(room, (capG[g] - gup[g]) / abs(w))
                else:
                    room = min(room, (capG[g] + gdn[g]) / abs(w))
            nlot = int(min(sizel[i], math.floor(room)))
            if nlot < 1:
                continue
            if s > 0:
                up[i] += nlot; infl_up[i] += nlot
            else:
                dn[i] -= nlot; infl_dn[i] += nlot
            for g, w in g_of[i]:
                if w * s > 0:
                    gup[g] += abs(w) * nlot
                else:
                    gdn[g] -= abs(w) * nlot
            limit = float(Sl[i] * math.exp(s * blim * netl[i]))
            side = "BUY" if s > 0 else "SELL"
            nc = max(1, min(bch, nlot // 2))
            base, rem = divmod(nlot, nc)
            for c in range(nc):
                q = base + (1 if c < rem else 0)
                if q > 0:
                    trades.append({"product_id": ids[i], "side": side, "quantity": q, "limit_price": limit})
        return [{"type": "trades", "trades": trades}] if trades else []

    def _fade(self, market, portfolio):
        """Post-batch overshoot fade: sell into a screen the crowd pushed up past fair + the move still to come (buy into
        one pushed down), only where the push is at least fade_min. Sized like the book (lot i costs i/k more), inside the
        same worst-case limits; throttled to one evaluation every fade_every seconds (the fit is the costly part)."""
        now = time.time()
        if now - self._fade_t < self.fade_every:
            return []
        self._fade_t = now
        if int(portfolio.get("breach_count", portfolio.get("breaches", 0)) or 0) >= self.max_breaches - 2:
            return []
        self.fade_n[0] += 1
        fair = self._fair(market)
        S = self.screen
        X = np.log(S / fair)                       # everyone's outstanding impact on each screen (ours included)
        alpha = self.beta @ self.M                 # expected log move still to come (signed)
        edge = alpha - X                           # log gain of one unit bought at the screen
        sgn = np.sign(edge)
        ok = (np.abs(X) >= self.fade_min) & (sgn == -np.sign(X))
        net = np.abs(edge) - self.fee - self.fade_margin
        size = np.minimum(np.floor(self.fade_k * self.liq * net), self.fade_max_lots)
        want = np.nonzero(ok & (size >= self.fade_lot_min))[0]
        if not len(want):
            return []
        pos = np.zeros(len(self.ids))
        for p, v in (portfolio.get("positions") or {}).items():
            if p in self.idx:
                pos[self.idx[p]] = float(v)
        cap = self.cap_frac
        # worst case: every live quote, every book order in flight and every fade sent in the last fade_ttl seconds fills.
        # Fades keep their OWN short-lived reservation (not infl_up / infl_dn, which the quotes read and only the next
        # book resets): a rejected fade must not hold room the quotes need for the rest of the interval.
        self._fade_pend = [e for e in self._fade_pend if now - e[0] < self.fade_ttl]
        pu = np.zeros(len(self.ids)); pd_ = np.zeros(len(self.ids))
        for _, i, q in self._fade_pend:
            if q > 0:
                pu[i] += q
            else:
                pd_[i] -= q
        up = pos + self.q_up + self.infl_up + pu
        dn = pos - self.q_dn - self.infl_dn - pd_
        gup = np.array([sum(w * up[i] if w > 0 else w * dn[i] for i, w in mem) for mem in self.g_members])
        gdn = np.array([sum(w * dn[i] if w > 0 else w * up[i] for i, w in mem) for mem in self.g_members])
        trades = []
        for i in want[np.argsort(-(size * net * S)[want])]:
            s = sgn[i]
            room = cap * self.ilong[i] - up[i] if s > 0 else cap * self.ishort[i] + dn[i]
            for g, w in self.g_of[i]:
                if w * s > 0:
                    room = min(room, (cap * self.g_ilim[g] - gup[g]) / abs(w))
                else:
                    room = min(room, (cap * self.g_ilim[g] + gdn[g]) / abs(w))
            nlot = int(min(size[i], math.floor(room)))
            if nlot < self.fade_lot_min:
                continue
            if s > 0:
                up[i] += nlot
            else:
                dn[i] -= nlot
            self._fade_pend.append((now, int(i), nlot if s > 0 else -nlot))
            for g, w in self.g_of[i]:
                if w * s > 0:
                    gup[g] += abs(w) * nlot
                else:
                    gdn[g] -= abs(w) * nlot
            trades.append({"product_id": self.ids[i], "side": "BUY" if s > 0 else "SELL", "quantity": nlot,
                           "limit_price": float(S[i] * math.exp(s * self.book_lim * net[i]))})
        if trades:
            self.fade_n[1] += len(trades); self.fade_n[2] += sum(t["quantity"] for t in trades)
        return trades

    def _gap(self, market, portfolio):
        """Between books: trade a screen that some dealer pushed past where the signal says the product is going.
        Gain from the screen = expected move still to come + log(fair / screen); only the part beyond fee + margin
        is traded, limit-priced, inside the same worst-case limits as the book."""
        if int(portfolio.get("breach_count", portfolio.get("breaches", 0)) or 0) >= self.max_breaches - 2:
            return []
        if self.gap_every > 0:
            now = time.time()
            if now - self._gap_t < self.gap_every:
                return []
            self._gap_t = now
        fair = self._fair(market)
        S = self.screen
        edge = self.gap_alpha_w * (self.beta @ self.M) + np.log(fair / S)
        if self.gap_skew:
            ps = self._pos(portfolio)
            lim = np.where(ps > 0, self.ilong1, self.ishort1)
            edge = edge - self.book_skew * np.minimum(np.maximum(ps / lim, -1.0), 1.0)
        net = np.abs(edge) - self.fee - self.gap_margin
        size = np.floor(self.gap_k * self.liq * net)
        if self.gap_max_lots > 0:
            size = np.minimum(size, self.gap_max_lots)
        want = np.nonzero(size >= self.gap_min)[0]
        if not len(want):
            return []
        sgn = np.sign(edge)
        pos = np.zeros(len(self.ids))
        for p, v in (portfolio.get("positions") or {}).items():
            if p in self.idx:
                pos[self.idx[p]] = float(v)
        cap = self.cap_frac
        # worst case: every live quote of this interval fills, every order in flight fills
        tn = time.time()
        self._gap_pend = [x for x in self._gap_pend if tn - x[0] < 2.0]
        up = pos + self.q_up + self.infl_up
        dn = pos - self.q_dn - self.infl_dn
        for _, j, q in self._gap_pend:
            if q > 0:
                up[j] += q
            else:
                dn[j] += q
        gup = np.array([sum(w * up[i] if w > 0 else w * dn[i] for i, w in mem) for mem in self.g_members])
        gdn = np.array([sum(w * dn[i] if w > 0 else w * up[i] for i, w in mem) for mem in self.g_members])
        trades = []
        for i in want[np.argsort(-(size * net * S)[want])]:
            s = sgn[i]
            room = cap * self.ilong[i] - up[i] if s > 0 else cap * self.ishort[i] + dn[i]
            for g, w in self.g_of[i]:
                if w * s > 0:
                    room = min(room, (cap * self.g_ilim[g] - gup[g]) / abs(w))
                else:
                    room = min(room, (cap * self.g_ilim[g] + gdn[g]) / abs(w))
            nlot = int(min(size[i], math.floor(room)))
            if nlot < self.gap_min:
                continue
            if s > 0:
                up[i] += nlot; self._gap_pend.append((tn, int(i), nlot))
            else:
                dn[i] -= nlot; self._gap_pend.append((tn, int(i), -nlot))
            for g, w in self.g_of[i]:
                if w * s > 0:
                    gup[g] += abs(w) * nlot
                else:
                    gdn[g] -= abs(w) * nlot
            trades.append({"product_id": self.ids[i], "side": "BUY" if s > 0 else "SELL", "quantity": nlot,
                           "limit_price": float(S[i] * math.exp(s * self.book_lim * net[i]))})
        return trades                          # hedge() returns the trades themselves (rfq.sdk.trades_action)

    # ----------------------------------------------------------------------------------------------------------
    # 2. signal: what the customers are telling us
    # ----------------------------------------------------------------------------------------------------------
    def _accuracy(self, c):
        hits, n = self.cust.get(c, (0.0, 0.0))
        x0 = self.roster.get(c)
        s = self.prior_strength if x0 is not None else self.new_prior_strength
        if self.cust_mix and x0 is not None:
            if self.mix_mode == "scale":
                return 0.5 + self.theta_eff * ((x0 * s + hits) / (s + n) - 0.5)
            x0 = 0.5 + self.theta_eff * (x0 - 0.5)
        return ((0.5 if x0 is None else x0) * s + hits) / (s + n)

    def _bridge_sums(self, k, fair):
        """(M_now, M before the gate) with every RFQ of the last `horizon` intervals conditioned on its product's fair
        move since the RFQ's interval opened (see __init__, bridge)."""
        h = self.h; nl = len(self.legs)
        mn = np.zeros(nl); mp = np.zeros(nl)
        for a in range(h):
            rec = self.Brec.get(k - a)
            if rec is None:
                continue
            pi, rows, vp = rec
            f0 = self.fair_open.get(k - a)
            if a == 0 or f0 is None:
                s = rows.sum(0) * ((h - a) / h)
            else:
                X = np.log(fair[pi] / f0[pi])
                s = (math.sqrt((h - a) / h) * np.exp(-X * X / (2.0 * (h - a) * vp))) @ rows
            mn += s
            mp += s * ((h - 1 - a) / (h - a))
        return mn * self.leg_var, mp * self.leg_var

    def _theta_update(self):
        """theta_eff = posterior mean of the accuracy multiplier under the two-component prior (see __init__)."""
        if self.theta_lag == 1:
            num, den, dil = self.th[2], self.th[3], self.theta_dil
        else:
            num, den, dil = self.th[0], self.th[1], 1.0
        prec = 4.0 * den * dil * dil                  # 1 / var(theta_hat) = sum d^2 n / 0.25, diluted
        if prec <= 0:
            return
        th = num / (den * dil)
        self.theta_hat = th
        t1 = self.mix_tau1
        if t1 is None:
            dd = sum(((x - 0.5) ** 2 for x in self.roster.values()))
            t1 = self.mix_tau1 = math.sqrt(0.25 / max(1e-12, self.prior_strength * dd))
        v1 = t1 * t1 + 1.0 / prec; v2 = self.mix_tau2 * self.mix_tau2 + 1.0 / prec
        lm1 = -0.5 * math.log(v1) - (th - 1.0) ** 2 / (2 * v1)
        lm2 = -0.5 * math.log(v2) - (th - self.mix_mu2) ** 2 / (2 * v2)
        z = math.log(max(1e-12, 1.0 - self.mix_pi) / max(1e-12, self.mix_pi)) + lm2 - lm1
        w2 = 1.0 / (1.0 + math.exp(-z)) if z > -700 else 0.0
        p2 = 1.0 / (self.mix_tau2 * self.mix_tau2)
        m2 = (self.mix_mu2 * p2 + prec * th) / (p2 + prec)
        self.w_alt = w2
        if self.cust_mix and prec >= self.mix_min_prec:
            te = (1.0 - w2) + w2 * m2
            if self.mix_clip:
                te = min(1.0, max(0.0, te))
            self.theta_eff = te

    def _new_interval(self, k, market, fair):
        """What the book needs from a new interval: sensitivities, the customers scored, this interval's signal, the
        gate. The rest (M for quote(), quote reset, forgetting, clean-up) is _post(), run before anything reads it."""
        try:                                           # versions per interval: 10 if only the clock moves prices
            ver = int(market.get("price_version"))
            if self.ver_open is not None and self.k is not None and k > self.k:
                per = (ver - self.ver_open) / (k - self.k)
                self.ticks_per_version = 10.0 / max(10.0, per)
            self.ver_open = ver
        except Exception:
            pass
        self.k = k
        self.fair_open[k] = fair
        # sensitivities: a 1% move of leg j moves product p by beta[p, j] %  (W x fair_leg / fair at W's non-zeros)
        nzi = self.nzi; nzf = self.nzf
        bv = (self.Wnz * fair[self.leg_idx][self.nzj]) / fair[nzi]
        beta = self.beta
        self.beta_f[nzf] = bv
        self._sigv += 1
        # beta^2 goes into the fit's scratch matrix (same zero pattern, still in cache; the next fit rewrites it)
        self.Bm_f[nzf] = bv ** 2
        self.var_p = var_p = self.Bm @ self.leg_var
        self._gc_due = 2 if k % 25 == 0 else 1        # collected in hedge(), after the book has gone out
        h = self.h
        # score the customers of `horizon` intervals ago: was their side right? (customers as small ints: one bincount)
        old = self.seen.pop(k - h, None)
        f0 = self.fair_open.get(k - h)
        if old is not None and f0 is not None:
            ci, pi, sd = old
            right = sd * (fair[pi] - f0[pi]) > 0
            nc = len(self.cnames)
            hits = np.bincount(ci, weights=right, minlength=nc); cnt = np.bincount(ci, minlength=nc)
            if self.cust_lag == 1:
                f1_ = self.fair_open.get(k - h - 1)
                if f1_ is not None:
                    h1 = np.bincount(ci, weights=sd * (fair[pi] - f1_[pi]) > 0, minlength=nc)
                    hits = 0.5 * cnt + (h1 - 0.5 * cnt) / self.theta_dil
            cust = self.cust; names = self.cnames
            for j in np.nonzero(cnt)[0].tolist():
                rec = cust.get(names[j])
                if rec is None:
                    rec = cust[names[j]] = [0.0, 0.0]
                rec[0] += float(hits[j]); rec[1] += float(cnt[j])
            if self.cust_mix or self.trace:            # pooled accuracy multiplier theta (see __init__)
                try:
                    dci = np.array(self.cd)[ci]
                    th = self.th
                    th[0] += float(dci @ (right - 0.5)); th[1] += float(dci @ dci)
                    f1 = self.fair_open.get(k - h - 1)
                    if f1 is not None:
                        r1 = sd * (fair[pi] - f1[pi]) > 0
                        th[2] += float(dci @ (r1 - 0.5)); th[3] += float(dci @ dci)
                    self._theta_update()
                except Exception:
                    self.failed += 1; self.last_error = traceback.format_exc()
        # this interval's RFQs: each one says "product p moves `side` by (2x - 1) x the typical |move|"
        orders = market.get("active_orders") or []
        A = None
        if orders:
            m = len(orders)
            try:
                cs, ps, ss = zip(*map(_GET_CPS, orders))
            except Exception:
                cs = [o["customer_id"] for o in orders]; ps = [o["product_id"] for o in orders]
                ss = [o["side"] for o in orders]
            pi = np.fromiter(map(self.idx.__getitem__, ps), dtype=int, count=m)
            try:
                sd = np.fromiter(map(_SIGN.__getitem__, ss), dtype=float, count=m)
            except Exception:
                sd = np.fromiter((1.0 if s == "BUY" else -1.0 for s in ss), dtype=float, count=m)
            cix = self.cix
            for c in set(cs).difference(cix):
                cix[c] = len(self.cnames); self.cnames.append(c)
                self.cd.append((self.roster.get(c) or 0.5) - 0.5)
            ci = np.fromiter(map(cix.__getitem__, cs), dtype=int, count=m)
            x = np.array([self._accuracy(c) for c in self.cnames])[ci]      # accuracy once per customer
            vp = var_p[pi]
            typical = _SQ2PI * np.sqrt(h * vp)                             # E|move of p over the horizon|
            amp = self.alpha_scale * (2 * x - 1) * sd * typical
            # share the product's expected move among its legs in proportion to how much each leg drives it
            rows = np.take(beta, pi, axis=0)
            rows *= (amp / vp)[:, None]
            A = rows.sum(0) * self.leg_var
            self.seen[k] = (ci, pi, sd)
            if self.bridge:
                self.Brec[k] = (pi, rows, vp)
        if A is None:
            A = np.zeros(len(self.legs))
        self.A[k] = A
        # expected move of each leg from right now (what an exchange trade now can earn): an RFQ from `a` intervals ago
        # has (h-a)/h left (M, after this interval's match, is built in _post)
        M_now = np.zeros(len(self.legs))
        for a in range(h):
            Aa = self.A.get(k - a)
            if Aa is not None:
                M_now += Aa * (h - a) / h
        if self.bridge:
            try:
                M_now, self._M_br = self._bridge_sums(k, fair)
            except Exception:
                self.failed += 1; self.last_error = traceback.format_exc(); self._M_br = None
        # signal gate: is the signal actually predicting the legs in THIS session? Compare what the RFQs of `horizon`
        # intervals ago predicted with what the legs then did. With no information t hovers around 0 and we stand down.
        self.L_open[k] = self.L                        # never changed in place (each fit makes a new array): no copy
        A_old, L_old = self.A.get(k - h), self.L_open.get(k - h)
        if A_old is not None and L_old is not None:
            r = float(A_old @ np.log(self.L / L_old))
            dd = float((A_old ** 2) @ self.leg_var) * h
            self.gate_num += r
            self.gate_den += dd
            self.gate_n += 1
            if self.gate_mode == "ratio" and dd > 0:
                # R = b x P + noise, P = |A_old|^2 (the predicted projection), var(noise) = dd: weighted least squares
                pp = float(A_old @ A_old)
                self.g_spp += pp * pp / dd; self.g_spr += pp * r / dd
            L_old1 = self.L_open.get(k - h - 1)
            if self.floor_info and L_old1 is not None and dd > 0:
                pp = float(A_old @ A_old); dd1 = dd * (h + 1) / h
                self.gi_spp += pp * pp / dd1; self.gi_spr += pp * float(A_old @ np.log(self.L / L_old1)) / dd1
        if self.gate_mode == "ratio":
            w0 = 1.0 / (self.gate_tau * self.gate_tau)
            floor = self.gate_floor
            if self.floor_info:
                wi = w0 + self.gi_spp
                bm = (w0 * self.gate_b0 + self.gi_spr) / wi
                self.b_info = min(1.0, max(0.0, bm))
                floor = floor * (self.b_info if not self.floor_z else min(1.0, max(0.0, bm - self.floor_z / math.sqrt(wi))))
            self.gate = float(min(1.0, max(floor, self.gate_scale * (w0 * self.gate_b0 + self.g_spr) / (w0 + self.g_spp))))
        elif self.gate_n >= self.gate_from and self.gate_den > 0:
            t = self.gate_num / math.sqrt(self.gate_den)
            x = (t - self.gate_t0) / self.gate_w            # np.clip(x, 0, 1) on a float: NaN passes through
            if not (x != x or x > 0.0):
                x = 0.0
            if not (x != x or x < 1.0):
                x = 1.0
            if x < self.gate_floor:
                x = self.gate_floor
            self.gate = float(x)
        M_now *= self.gate
        self.M_now = M_now
        self._post_due = True
        if self.trace:
            th = self.th
            self.trace_log.append((k, th[0] / th[1] if th[1] else None,
                                   th[2] / (th[3] * self.theta_dil) if th[3] else None,
                                   self.w_alt, self.theta_eff, self.gate, self.b_info))

    def _post(self):
        """The rest of _new_interval(): nothing reads it before on_market() has returned its trades, and every callback
        runs it first. Same values as the original, which computed it before the book."""
        self._post_due = False
        k = self.k; h = self.h
        M = np.zeros(len(self.legs))
        for a in range(h):
            Aa = self.A.get(k - a)
            if Aa is not None:
                M += Aa * (h - 1 - a) / h
        if self.bridge and self._M_br is not None:
            M = self._M_br.copy()
            for kk in [kk for kk in self.Brec if kk <= k - h]:
                del self.Brec[kk]
        M *= self.gate
        self.M = M
        self._sigv += 1
        self.q_up[:] = 0.0; self.q_dn[:] = 0.0
        lim = k - h - 1
        for d in (self.fair_open, self.A, self.seen, self.open, self.L_open):
            for kk in [kk for kk in d if kk < lim]:
                del d[kk]
        if self._qrec is not None and self._qrec[0] < lim:
            self._qrec = None
        if self._nR:
            self._R[:self._nR] *= self.forget
        self._pw_dirty[:] = True

    def _tick(self, market, defer=False):
        if not self.ready:
            self._setup(market)
        fair = self._fair(market)
        k = int(market.get("interval_id", 0))
        if k != self.k:
            self._new_interval(k, market, fair)
            if not defer:
                self._post()
        return fair

    # ----------------------------------------------------------------------------------------------------------
    # 4a. the rivals: P(the best rival quote is worse than edge e), learned per customer from every result
    # ----------------------------------------------------------------------------------------------------------
    def _bin(self, e):
        """Grid bin of an edge (bps): 1 bp bins from GRID[0] up, 4 bp bins below."""
        if e >= _G0:
            r = round(e)
            return self.nc + (r if r < _G1 else _G1) - _G0
        return max(0, round((e - self.glo) / 4.0)) if self.nc else 0

    def _bins(self, e):
        r = np.minimum(np.rint(e), _G1) - _G0 + self.nc
        lo = np.maximum(0.0, np.rint((e - self.glo) / 4.0)) if self.nc else np.zeros_like(e)
        return np.where(e >= _G0, r, lo).astype(np.intp)

    def _keys(self, cs, notional):
        """Clearing-curve key of each RFQ."""
        if self.rival_key != "class":
            return cs
        b = np.searchsorted(_NBUCKETS, notional).tolist()
        ro = self.roster
        out = []
        for c, j in zip(cs, b):
            x = ro.get(c, 0.5)
            out.append((1 if x > 0.53 else (-1 if x < 0.47 else 0), j))
        return out

    def _learn_slope(self, alpha, e):
        """Regress the winning rival edge on our alpha (exponential memory, ~2,000 results); b_edge = -slope in [0, max]."""
        if not -100.0 < alpha < 100.0 or not -150.0 < e < 60.0:
            return
        s = self.eb; f = 0.9995
        s[0] = f * s[0] + 1.0; s[1] = f * s[1] + alpha; s[2] = f * s[2] + e
        s[3] = f * s[3] + alpha * alpha; s[4] = f * s[4] + alpha * e
        if s[0] > 200:
            v = s[3] - s[1] * s[1] / s[0]
            c = s[4] - s[1] * s[2] / s[0]
            if v > 0:
                self.b_edge = min(self.beta_max, max(0.0, -c / v)) * s[0] / (s[0] + 400.0)

    def _rival(self, c):
        rec = self.rival.get(c)
        if rec is None:
            j = self._nR
            if j == len(self._R):                      # grow; every customer's views move to the new array
                R = np.zeros((2 * j, 2, len(self.grid))); R[:j] = self._R; self._R = R
                PW = np.zeros((2 * j, len(self.grid))); PW[:j] = self._PW; self._PW = PW
                dirty = np.ones(2 * j, dtype=bool); dirty[:j] = self._pw_dirty; self._pw_dirty = dirty
                for c2, j2 in self._rrow.items():
                    self.rival[c2] = [R[j2, 0], R[j2, 1]]
            prior = np.where((self.grid >= -5) & (self.grid <= 12), 1.0, 0.0)
            self._R[j, 0] = prior * self.rival_prior / prior.sum()
            self._rrow[c] = j; self._nR = j + 1
            self._pw_dirty[j] = True
            rec = self.rival[c] = [self._R[j, 0], self._R[j, 1]]
        return rec

    def _p_win_rows(self, cs, m, rq=None):
        """P(win) curve of each RFQ's customer (m x grid). Stale curves (a result for that customer, or the interval's
        forgetting) are recomputed together; each row is the same cumsum / cumprod as the per-customer version. The
        rows for this interval's RFQs are kept (rq[10]) until a curve changes."""
        dirty = self._pw_dirty
        if rq is not None and rq[10] is not None and rq[10][0] == self._pwv and not dirty[:self._nR].any():
            return rq[10][1]
        rrow = self._rrow
        for c in set(cs).difference(rrow):
            self._rival(c)
        rows = np.fromiter(map(rrow.__getitem__, cs), dtype=np.intp, count=m)
        dirty = self._pw_dirty
        if dirty[:self._nR].any():
            self._pwv += 1
            J = np.nonzero(dirty[:self._nR])[0]
            E = self._R[J, 0]; C = self._R[J, 1]
            at_risk = np.cumsum((E + C)[:, ::-1], axis=1)[:, ::-1]   # rivals not yet known to be tighter than this bin
            self._PW[J] = np.cumprod(1.0 - E / np.maximum(at_risk, 1e-9), axis=1)
            dirty[J] = False
        out = np.take(self._PW, rows, axis=0)
        if rq is not None:
            rq[10] = (self._pwv, out)
        return out

    def _flush_records(self):
        """The last quote()'s RFQs as the records the rival learner reads ([customer, product, side, fair, our edge or
        None, alpha, notional] per order), built once instead of on every quote() call."""
        k, oids, cs, pi, sd, f, al, nl, aj, mine = self._qrec
        self._qrec = None
        book = self.open.setdefault(k, {})
        ml = [None] * len(oids)
        for j, v in zip(aj.tolist(), mine.tolist()):
            ml[j] = v
        book.update(zip(oids, map(list, zip(cs, pi.tolist(), sd.tolist(), f.tolist(), ml, al.tolist(), nl.tolist()))))

    def on_customer_result(self, result):
        try:
            if self._post_due:
                self._post()
            if not self.ready:
                return
            iid = int(result.get("interval_id", -1))
            if self._qrec is not None and self._qrec[0] == iid:
                self._flush_records()
            book = self.open.get(iid)
            rec = book.pop(result.get("order_id"), None) if book else None
            if rec is None:
                return
            c, i, sd, fair, mine, alpha, notional = rec
            exact, censored = self._rival(c)
            self._pw_dirty[self._rrow[c]] = True           # its P(win) curve changes below
            sh = self.b_edge * alpha if self.edge_beta else 0.0
            px = result.get("price")
            status = result.get("status")
            traded = result.get("traded")
            if px is not None and status == "filled":
                # live, every result names its winner: keep a running table of who wins how much flow, and what that
                # flow is worth (edge vs our fair + the move we expect against the dealer), as the scorer counts it
                q = float(result.get("quantity") or 0.0)
                if traded:
                    self.my_fills += 1; self.my_notional += float(px) * q
                else:
                    w = result.get("winner")
                    if w is not None:
                        st = self.riv.get(w)
                        if st is None:
                            st = self.riv[w] = [0.0, 0.0, 0.0]
                        e = sd * (float(px) / fair - 1.0) * 1e4
                        st[0] += 1.0; st[1] += float(px) * q; st[2] += (e + alpha) * fair * q / 1e4
            if traded:                                     # we won: the best rival was somewhere beyond our edge
                if mine is not None:
                    self.flow_pnl += (mine + alpha) * notional / 1e4      # what this fill should earn (or cost) us
                    self.n_fills += 1
                    censored[self._bin(mine + sh)] += 1.0
            elif status == "filled" and px:
                e = sd * (float(px) / fair - 1.0) * 1e4       # the best rival's edge, seen exactly
                exact[self._bin(e + sh)] += 1.0
                if self.edge_beta:
                    self._learn_slope(alpha, e)
            else:                                          # expired: every quote was beyond the customer's limit (>= accept_lo)
                censored[self._bin(self.accept_lo + sh)] += 1.0
        except Exception:
            self.failed += 1; self.last_error = traceback.format_exc()

    # ----------------------------------------------------------------------------------------------------------
    # 3 + 4 + 5. value each RFQ, pick the edge, keep the worst case inside the limits
    # ----------------------------------------------------------------------------------------------------------
    def _adapt(self, k, pnl):
        """Points: customer volume and orders are ranked among teams with a positive average PnL. A rival counts as
        plausibly eligible unless its flow loses more than kappa x what we make outside flow. If such a rival is
        ahead of us (or within lead_margin) in fills or notional, the share of our profit that flow may cost rises
        towards lf_hi; with a comfortable lead it falls towards lf_lo. The orders / volume tilt moves the bonus to
        whichever ranking is weaker."""
        if k < self.adapt_from or not self.riv:
            return
        other = max(0.0, pnl - self.flow_pnl)            # our profit outside customer flow
        lf_, ln_ = 0.0, 0.0
        for nf, nn, fv in self.riv.values():
            if fv + self.kappa * other > 0:
                lf_ = max(lf_, nf); ln_ = max(ln_, nn)
        self.lead = (lf_, ln_)
        if lf_ <= 0 and ln_ <= 0:
            self.lf = max(self.lf_lo, self.lf - self.lf_step)
            return
        rf = self.my_fills / max(lf_, 1.0)
        rn = self.my_notional / max(ln_, 1.0)
        r = min(rf, rn)
        if r < 1.0 + self.lead_margin:
            self.lf = min(self.lf_hi, self.lf + self.lf_step)
        elif r > 1.0 + 2.0 * self.lead_margin:
            self.lf = max(self.lf_lo, self.lf - self.lf_step)
        if rf < 0.95 * rn:
            self.tilt = min(self.tilt_max, self.tilt * 1.03)
        elif rn < 0.95 * rf:
            self.tilt = max(1.0 / self.tilt_max, self.tilt / 1.03)

    def quote(self, orders, market, portfolio):
        try:
            if self._post_due:
                self._post()
            if self.rival_track and self.ready:
                self._observe(market)
            return self._quote(orders, market, portfolio)
        except Exception:
            self.failed += 1; self.last_error = traceback.format_exc()
            try:
                self._withdraw_all(orders, int(market.get("interval_id", 0)))
            except Exception:
                self._live = {}
            return {o["order_id"]: None for o in orders or []}

    def _quote(self, orders, market, portfolio):
        kq = int(market.get("interval_id", 0))
        first = (not self.ready) or kq != self.quoted_k
        fair = self._tick(market)
        if not orders:
            return {}
        if int(portfolio.get("breach_count", portfolio.get("breaches", 0)) or 0) >= self.max_breaches - 2:
            self._withdraw_all(orders, kq)
            return {o["order_id"]: None for o in orders}          # two max-risk breaches from a halt: stop taking risk
        if first:
            # The first call of an interval comes before last interval's fills are in `portfolio`. Only the last
            # quote before the match counts, so say nothing now and quote on the next price update (0.5 s later).
            self.quoted_k = kq
            return {}
        m = len(orders)
        pos = self._pos(portfolio)
        # The interval's RFQs are the same on every call (an order id names one RFQ): parsed once, reused while the
        # order ids match
        rq = self._rq
        if rq is not None and rq[0] == kq and rq[2] == m:
            try:
                if tuple(map(_GET_OID, orders)) != rq[1]:
                    rq = None
            except Exception:
                rq = None
        else:
            rq = None
        if rq is None:
            try:
                cs, ps, ss, qs, oids = zip(*map(_GET_CPSQO, orders))
            except Exception:
                cs = [o["customer_id"] for o in orders]; ps = [o["product_id"] for o in orders]
                ss = [o["side"] for o in orders]; qs = [o["quantity"] for o in orders]
                oids = tuple(o["order_id"] for o in orders)
            pi = np.fromiter(map(self.idx.__getitem__, ps), dtype=int, count=m)
            try:                                                                   # the customer's side
                sd = np.fromiter(map(_SIGN.__getitem__, ss), dtype=float, count=m)
            except Exception:
                sd = np.fromiter((1.0 if s == "BUY" else -1.0 for s in ss), dtype=float, count=m)
            qty = np.fromiter(map(float, qs), dtype=float, count=m)
            d = -sd * qty                                                          # what the fill does to OUR position
            room = np.where(d > 0, self.slong[pi], self.sshort[pi])
            rq = self._rq = [kq, oids, m, cs, pi, sd, qty, d, room, None, None, np.array(oids, dtype=object),
                             frozenset(oids)]
        _, oids, _, cs, pi, sd, qty, d, room, sig, _, oid_arr, cur = rq
        f = fair[pi]
        notional = qty * f
        # value of the fill beyond the edge, in bps of notional; beta and M change only with the interval's signal
        if sig is None or sig[0] != self._sigv:
            move = np.take(self.beta, pi, axis=0) @ self.M           # expected log move of the product after the match
            alpha = -sd * move * 1e4                                 # we are short after a customer BUY: a fall pays us
            rq[9] = sig = (self._sigv, alpha)
        alpha = sig[1]
        inventory = -self.skew_bps * np.sign(d) * (pos[pi] + d / 2) / room      # freeing a limit is worth something
        # stage 3: a fill also earns ranking points. `lam` is how hard we may pay for them right now (budget below)
        k = kq
        if k != self.ctrl_k:
            self.ctrl_k = k
            pnl = portfolio.get("pnl")
            if pnl is None:
                pnl = float(portfolio.get("cash", 0.0)) + float(pos @ fair)
            if self.flow_adapt:
                self._adapt(k, float(pnl))
            allowed = self.gate * (self.bonus_budget * k + self.lf * max(0.0, float(pnl)))
            if -self.flow_pnl < allowed:
                self.lam = min(self.boost_max, max(self.lam, 0.05) * 1.15)
            else:
                self.lam *= 0.7
        fb = self.lam * self.flow_bonus_bps / self.tilt
        ob = self.lam * self.tilt * self.order_bonus
        if self.flow_val_max is not None:
            fb = min(fb, self.flow_val_max)
        if self.order_val_max is not None:
            ob = min(ob, self.order_val_max)
        bonus = fb + ob / notional * 1e4
        value = self.q_alpha * alpha + inventory + bonus
        if self.l2_cut is not None:
            value = np.where(alpha < -self.l2_cut, -1e6, value)
        # edge that maximises (edge + value) x P(win) x P(accept)
        kr = self._ks
        if kr is None or kr[0] is not rq:              # keys of this interval's RFQs, computed once per parse
            kr = self._ks = (rq, self._keys(cs, notional))
        ks = kr[1]
        grid = self.grid
        score = grid[None, :] + value[:, None]
        pw = self._p_win_rows(ks, m, rq)
        if self.edge_beta and self.b_edge > 0.0:
            sh = np.clip(self.b_edge * alpha, -40.0, 40.0)
            pw = np.take_along_axis(pw, self._bins(grid[None, :] + sh[:, None]), axis=1)
        score *= pw
        score *= self.p_accept
        best = score.argmax(1)
        edge = grid[best]
        expected = score[np.arange(m), best] * notional / 1e4       # expected gain of the quote, in currency
        # limits: assume every accepted quote fills; take them best-first
        closing = self.n_intervals is not None and self.n_intervals - kq < self.end_intervals
        up0, dn0 = pos + self.infl_up, pos - self.infl_dn          # book orders still in flight may fill too
        order = np.argsort(-expected)
        npos = int(np.count_nonzero(expected > 0))                  # those come first in `order`; the rest are refused
        cand = order[:npos]
        if npos:
            # the sequential pass of the original, on Python floats, over the candidates only (best-first); at ~200
            # candidates one tight loop beats any vectorised form (each numpy call costs about a microsecond)
            cl = self.cap_l[closing]
            pcl = pi[cand].tolist(); dcl = d[cand].tolist()
            if self.has_g[pi[cand]].any():
                gup, gdn = self._gsum(up0, dn0)
                gup = gup.tolist(); gdn = gdn.tolist()
            else:
                gup = gdn = None
            acc = self._accept(pcl, dcl, up0.tolist(), dn0.tolist(), gup, gdn, cl[0], self.ncap_l[closing], cl[2])
            aj = cand[np.array(acc, dtype=bool)]
        else:
            aj = cand
        n = self.n
        if len(aj):
            ia = pi[aj]; da = d[aj]; b = da > 0
            # quotes that may fill at the next match, per product and side, summed in accept order
            self.q_up = np.bincount(ia[b], weights=da[b], minlength=n) if b.any() else np.zeros(n)
            self.q_dn = np.bincount(ia[~b], weights=-da[~b], minlength=n) if not b.all() else np.zeros(n)
            sa = sd[aj]; fa = f[aj]
            pxs = round_quotes(fa * (1 + sa * edge[aj] / 1e4), self.tick[ia], self.tnum[ia], self.tden[ia], sa > 0)
            mine = sa * (np.array(pxs) / fa - 1) * 1e4
        else:
            self.q_up = np.zeros(n); self.q_dn = np.zeros(n)
            pxs = []; mine = np.zeros(0)
        # records for the rival learner (built from the last quote of the interval, see _flush_records)
        prev = self._qrec
        if prev is not None and (prev[0] != self.k or prev[1] != oids):
            self._flush_records()
        self._qrec = (self.k, oids, ks, pi, sd, f, alpha, notional, aj, mine)
        # output: what changed at the exchange since our last output this interval (the original's full dict leaves
        # the same quotes live: a price sets ours, None removes it, the runner sends only changes)
        if self._live_k != kq:
            self._live = {}; self._live_k = kq
        live = self._live
        new = dict(zip(oid_arr[aj].tolist(), pxs))
        if self._q_full:
            out = dict.fromkeys(oids)
            out.update(new)
            self._q_full = False
        else:
            out = dict(new.items() - live.items())                  # new or moved quotes (entries are independent)
        keep = None
        for oid in live.keys() - new.keys():
            if oid in cur:
                out[oid] = None                                    # withdraw what we no longer quote
            else:                                                  # an RFQ this call did not list: left as it was
                if keep is None:
                    keep = {}
                keep[oid] = live[oid]
        self._live = new if keep is None else {**keep, **new}
        return out

    def _withdraw_all(self, orders, k):
        """Our live quotes after returning None for every listed RFQ: the unlisted ones stay."""
        try:
            if self._live_k != k:
                self._live = {}; self._live_k = k
            if self._live:
                cur = {o["order_id"] for o in orders or []}
                self._live = {oid: px for oid, px in self._live.items() if oid not in cur}
        except Exception:
            self._live = {}

    def _accept(self, pcl, dcl, up, dn, gup, gdn, capL, ncapS, capG):
        """Accept / refuse candidate RFQs best-first, assuming every accepted quote fills: the original sequential pass
        (product limit, then each of the product's groups), same comparisons on the same floats."""
        g_of = self.g_of
        res = []
        app = res.append
        for i, dj in zip(pcl, dcl):
            if dj > 0:
                v = up[i] + dj
                if not (v <= capL[i] or v <= 0):
                    app(False)
                    continue
            else:
                v = dn[i] + dj
                if not (v >= ncapS[i] or v >= 0):
                    app(False)
                    continue
            gl = g_of[i]
            if gl:
                ok = True
                for g, w in gl:
                    x = w * dj
                    if x > 0:
                        if gup[g] + x > capG[g] and gup[g] + x > 0:
                            ok = False
                            break
                    elif x < 0:
                        if gdn[g] + x < -capG[g] and gdn[g] + x < 0:
                            ok = False
                            break
                if not ok:
                    app(False)
                    continue
                for g, w in gl:
                    x = w * dj
                    if x > 0:
                        gup[g] += x
                    else:
                        gdn[g] += x
            if dj > 0:
                up[i] = v
            else:
                dn[i] = v
            app(True)
        return res

    # ----------------------------------------------------------------------------------------------------------
    # exchange: stage 1 only trades to get inside the END-of-session limits (they are half the interval limits)
    # ----------------------------------------------------------------------------------------------------------
    def _over(self, pos, llong, lshort, glim):
        if (pos > llong + 1e-9).any() or (pos < -lshort - 1e-9).any():
            return True
        if not len(self.g_members):
            return False
        gp, _ = self._gsum(pos, pos)                     # sum of w x pos over each group, members in order
        return bool((np.abs(gp) > glim + 1e-9).any())

    def _over_interval(self, pos):
        """_over() against the interval limits, thresholds precomputed (the same comparisons)."""
        if (pos > self.ilong_e).any() or (pos < self.ishort_e).any():
            return True
        if not self.ng:
            return False
        gp = (self.g_wT * pos[self.g_idxT]).sum(0)
        return bool((np.abs(gp) > self.g_ilim_e).any())

    def _trim(self, pos, llong, lshort, glim, frac):
        """Positions brought inside frac x the given product and group limits, changing as little as possible."""
        want = np.trunc(np.clip(pos, -frac * lshort, frac * llong))
        if not self.ng:
            return want
        # every group's excess at once (|sum| is the loop's first |gp|); a group neither over nor sharing a product cut
        # for an earlier group would leave the loop at once, so it is skipped
        over0 = (np.abs((self.g_wT * want[self.g_idxT]).sum(0)) - frac * glim).tolist()
        cut_set = set()
        for g, mem in enumerate(self.g_members):          # group still over its limit: shrink its biggest member
            if over0[g] <= 0 and (not cut_set or cut_set.isdisjoint([i for i, _ in mem])):
                continue
            for _ in range(8):
                gp = sum(w * want[i] for i, w in mem)
                over = abs(gp) - frac * glim[g]
                if over <= 0:
                    break
                i, w = max(mem, key=lambda iw: iw[1] * want[iw[0]] * np.sign(gp))
                if w * want[i] * np.sign(gp) <= 0:
                    break
                cut = min(abs(want[i]), math.ceil(over / abs(w)))
                want[i] -= np.sign(want[i]) * cut
                cut_set.add(i)
        return want

    def hedge(self, market, portfolio):
        try:
            if self._post_due:
                self._post()
            if self.rival_track and self.ready:
                self._observe(market)
                out = self._hedge(market, portfolio)
                if out:
                    self._rv_inflight += 1
                return out
            return self._hedge(market, portfolio)
        except Exception:
            self.failed += 1; self.last_error = traceback.format_exc()
            return []

    def _hedge(self, market, portfolio):
        k = int(market.get("interval_id", 0))
        if not self.ready or k != self.k:
            self._tick(market)
        if self._gc_due and self._gc is not None:     # the interval's collection, now that the book has gone out
            lvl, self._gc_due = self._gc_due, 0
            try:
                self._gc.collect(lvl)
            except Exception:
                pass
        left = None if self.n_intervals is None else self.n_intervals - k
        closing = bool(market.get("closing"))
        pos = self._pos(portfolio)
        if not closing and (left is None or left >= self.end_intervals):
            # mid-session: only a position already beyond an INTERVAL limit is traded back (a late or rejected
            # batch, a surprise fill); otherwise the book and the quotes keep everything inside, and hedge() is idle
            if self.safety and self._over_interval(pos):
                want = self._trim(pos, self.ilong, self.ishort, self.g_ilim, 1.0)
                step = pos - want
                return [(self.ids[i], "SELL" if step[i] > 0 else "BUY", int(abs(step[i])))
                        for i in np.nonzero(step)[0]]
            if self.fade_k > 0 and self.book_k == self.k:
                out = self._fade(market, portfolio)
                if out:
                    return out
            if self.gap_k > 0 and self.book_k == self.k:
                return self._gap(market, portfolio)
            return []
        want = self._trim(pos, self.slong, self.sshort, self.g_slim, self.cap_frac)
        step = pos - want
        if not closing:
            step = np.sign(step) * np.ceil(np.abs(step) / 3)      # spread the cut over a few updates: less impact
        return [(self.ids[i], "SELL" if step[i] > 0 else "BUY", int(abs(step[i]))) for i in np.nonzero(step)[0]]
