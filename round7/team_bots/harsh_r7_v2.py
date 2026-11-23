"""harsh_r7_v2: Round 7 dealer (team 3089).

v2 = Bhavay_r7_v2 (round7/bhavay/) with one change: a RATIO signal gate (gate_mode="ratio", the default here).

Why. The signal gate compares what the customer signal predicted, 4 intervals ago, with how far the legs then moved FROM THE
PRICE THIS BOT SAW AT THE OPEN. So it measures the move this bot can still earn, not only whether the customers are informed.
Traced in a fixed-seat crowd (4 team bots, same signal): about 80 % of the predicted move is left in seat 1, only 10-30 %
behind three faster bots that already traded it. The old t-statistic gate (fully open at t 2.5) took ~50 intervals to open,
which is why Bhavay switched it off; switched off, the bot trades the full predicted move into prices the faster bots already
moved (seats 3-4: -24k / -34k a session, impact 219k).

The ratio gate is the posterior mean of b = (move that happened) / (move predicted), a weighted least-squares slope over all
scored intervals with a prior N(1, 0.5^2), clipped to [0, 1]; it scales the signal (and, as before, the flow budget). It starts
open (prior b = 1) and settles within ~20 intervals. Tests (round7/harsh/README.md, section v2):
    - fixed-seat test, 4 team bots, seats rotated, 8 x 400 int: seat average +54.7k vs +29.4k for Bhavay_r7_v2 (+25.3k, se
      2.2k, ahead in 8 of 8), better in every seat (seat 4: -2.8k vs -33.7k), impact 106k vs 219k
    - 23-team random-order arena, training generator, 12 x 400: -3.3k (se 3.2k) vs Bhavay_r7_v2, 1st in all three rankings
gate_mode="t" with gate_from=100000 restores Bhavay_r7_v2 exactly; gate_from=15 restores Bhavay_r7.

Bhavay_r7_v2 = Bhavay_r7 with the t-gate off. Bhavay_r7 = Harsh's fast build (harsh_r7_v1_fast.py) with claude_r7's four
settings (book_skew_bps 20, gap_w 1.5, book_lim 0.8, cap_frac 0.99) plus Sayeed's rebook="retry" (hedge() re-sends book lots
wanted at the open and not filled).

The original description of the base follows.

One idea: a customer's side is a noisy forecast of its product's fair move over the next `horizon` intervals. Every RFQ we
see (won or not) is evidence about the 50 independent legs that all 300 products settle on.

    1. FAIR      robust fit of the 50 leg prices to all 300 screens (our own impact removed, screens that disagree with
                 the rest down-weighted: they carry some dealer's impact).
    2. SIGNAL    each RFQ adds (2x - 1) x side x typical move to its product, shared among its legs; x is the customer's
                 accuracy (training-half roster prior, updated live). A t-statistic gate switches it off if live
                 customers turn out to carry no information.
    3. BOOK      at the start of each interval (on_market, the first callback) every product is traded by
                 liquidity x (expected gain from the SCREEN - fee) / gamma lots, limit-priced: the gain is measured
                 from the screen, so the bot never chases a price the crowd already pushed, and sells into overshoots.
    4. QUOTES    a fill is worth edge + the move we expect in our favour + inventory relief + a points bonus; the edge
                 maximises value x P(beat the rivals) x P(customer accepts). The bonus is scaled by a controller that
                 keeps the cost of flow inside a budget (a share of the profit made so far).
    5. SAFETY    every quote of an interval may fill at once and book orders may be in flight: both are counted
                 against the interval / session limits of products and groups before anything is sent. hedge() trades
                 back anything already beyond an interval limit (a late batch, a surprise fill).

Architecture from Sayeed's sayeed_r7.py (round7/sayeed/), which led the 23-team arena. Harsh's changes (tests in
round7/harsh/README.md):
    - book inventory skew (book_skew_bps 5): near a limit the book buys less that way and frees room sooner; limits bind
      for a third of the products, so stale positions were blocking new signals (+6k / +18k a session in crowded arenas)
    - rival-aware flow budget (flow_adapt): every customer result names its winner, so the bot keeps a table of each
      rival's fills, notional and flow value; the share of profit that flow may cost moves between 20 % and 60 % with our
      lead over the best rival that is plausibly eligible (points rank volume and orders among positive-PnL teams only)
    - interval-limit safety in hedge(), BLAS pinned to one thread, constants from the training half of the history Constants are written by round7/harsh/embed_harsh.py from the TRAINING half of the
R7 history only (intervals 1-150). Bots may not read files.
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


_GET_CPSQ = operator.itemgetter("customer_id", "product_id", "side", "quantity")
_GET_CPS = operator.itemgetter("customer_id", "product_id", "side")

# <<< CONSTANTS
RULES = {'K051': {'K033': 2.0}, 'K052': {'K014': 2.0}, 'K053': {'K027': 0.25, 'K001': 0.5, 'K051': 2.0, 'K028': 0.25}, 'K054': {'K049': 1.0, 'K030': 2.0}, 'K055': {'K012': 2.0, 'K024': 1.0, 'K045': 0.25, 'K051': 0.25}, 'K056': {'K052': 2.0, 'K027': 0.25, 'K036': 2.0, 'K032': 1.5}, 'K057': {'K028': 0.5, 'K041': 0.5, 'K051': 0.25}, 'K058': {'K050': 2.0, 'K048': 1.5, 'K024': 2.0, 'K002': 0.25, 'K054': 1.5}, 'K059': {'K021': 2.0}, 'K060': {'K033': 1.0, 'K049': 1.5}, 'K061': {'K007': 0.5}, 'K062': {'K011': 2.0, 'K048': 0.25, 'K056': 1.0, 'K034': 1.5, 'K029': 1.5}, 'K063': {'K031': 2.0, 'K037': 1.5, 'K045': 1.5}, 'K064': {'K037': 1.0, 'K005': 1.0, 'K054': 0.5, 'K043': 0.25}, 'K065': {'K063': 2.0}, 'K066': {'K049': 1.5, 'K040': 0.5, 'K020': 2.0, 'K035': 1.5, 'K032': 1.0}, 'K067': {'K057': 0.25, 'K014': 2.0, 'K027': 0.25, 'K011': 2.0, 'K018': 2.0}, 'K068': {'K017': 0.5, 'K028': 2.0, 'K061': 1.0}, 'K069': {'K057': 0.25, 'K037': 1.5}, 'K070': {'K031': 1.0, 'K032': 0.5, 'K043': 0.5, 'K020': 1.5, 'K069': 1.5}, 'K071': {'K018': 1.5, 'K027': 1.0, 'K047': 0.25, 'K049': 1.5, 'K002': 0.25}, 'K072': {'K006': 0.25, 'K025': 0.5, 'K039': 2.0, 'K062': 1.0, 'K005': 1.5}, 'K073': {'K012': 1.5}, 'K074': {'K028': 1.5, 'K039': 1.5}, 'K075': {'K049': 3.0}, 'K076': {'K030': 2.0, 'K023': 1.5, 'K016': 1.0, 'K050': 0.25, 'K008': 0.25}, 'K077': {'K023': 1.5}, 'K078': {'K028': 0.5, 'K017': 0.5, 'K001': 0.25, 'K016': 1.0}, 'K079': {'K035': 0.5, 'K033': 0.5, 'K031': 0.25, 'K029': 2.0}, 'K080': {'K003': 2.0, 'K034': 0.25, 'K020': 0.25, 'K014': 2.0, 'K012': 0.25}, 'K081': {'K052': 2.0, 'K044': 1.5, 'K012': 0.25, 'K026': 0.25, 'K040': 1.5}, 'K082': {'K043': 1.0, 'K024': 0.25}, 'K083': {'K081': 0.5, 'K073': 0.5}, 'K084': {'K027': 0.25, 'K011': 0.5}, 'K085': {'K040': 2.0, 'K027': 0.5, 'K051': 0.25, 'K066': 0.5, 'K033': 2.0}, 'K086': {'K047': 0.25, 'K013': 0.5, 'K050': 1.0, 'K042': 1.0, 'K038': 2.0}, 'K087': {'K038': 1.5, 'K023': 0.5, 'K076': 0.5, 'K007': 0.5, 'K020': 1.0}, 'K088': {'K010': 2.0, 'K031': 0.25, 'K019': 0.25}, 'K089': {'K042': 0.25, 'K051': 0.25}, 'K090': {'K026': 1.5}, 'K091': {'K088': 0.25, 'K083': 0.5}, 'K092': {'K013': 0.5}, 'K093': {'K041': 1.0, 'K057': 2.0}, 'K094': {'K078': 1.5, 'K039': 2.0, 'K062': 1.5, 'K028': 0.5}, 'K095': {'K033': 0.5, 'K006': 0.25, 'K007': 1.0, 'K005': 1.0}, 'K096': {'K047': 2.0, 'K005': 0.5, 'K024': 2.0, 'K037': 2.0, 'K043': 1.0}, 'K097': {'K008': 0.25, 'K036': 2.0, 'K012': 0.5, 'K024': 0.25}, 'K098': {'K021': 1.0, 'K031': 0.25, 'K020': 1.0}, 'K099': {'K043': 0.25, 'K007': 1.0, 'K050': 1.0, 'K026': 0.5, 'K039': 0.5}, 'K100': {'K018': 3.0}, 'K101': {'K029': 0.5, 'K027': 1.0, 'K019': 1.0}, 'K102': {'K041': 1.5, 'K087': 0.5, 'K048': 2.0, 'K012': 0.5, 'K039': 2.0}, 'K103': {'K050': 2.0, 'K010': 1.0, 'K001': 2.0, 'K078': 1.0, 'K026': 2.0}, 'K104': {'K096': 2.0, 'K012': 1.5, 'K054': 0.25, 'K018': 0.5}, 'K105': {'K069': 2.0}, 'K106': {'K044': 1.5}, 'K107': {'K013': 0.25, 'K005': 2.0}, 'K108': {'K019': 0.25, 'K061': 0.25}, 'K109': {'K002': 1.5, 'K026': 1.5, 'K090': 2.0, 'K012': 2.0, 'K062': 0.25}, 'K110': {'K032': 0.5, 'K050': 0.5, 'K048': 1.5}, 'K111': {'K004': 1.5}, 'K112': {'K083': 1.0, 'K021': 2.0, 'K024': 1.5}, 'K113': {'K015': 0.25, 'K006': 2.0, 'K037': 0.25, 'K104': 0.5, 'K036': 1.0}, 'K114': {'K038': 0.5, 'K002': 2.0, 'K027': 0.5}, 'K115': {'K012': 0.25, 'K017': 2.0, 'K032': 0.25}, 'K116': {'K051': 0.25, 'K025': 0.25}, 'K117': {'K015': 0.5, 'K025': 1.0, 'K006': 1.0}, 'K118': {'K022': 3.0}, 'K119': {'K103': 0.25, 'K037': 1.0}, 'K120': {'K018': 0.5, 'K113': 0.25, 'K010': 0.5, 'K012': 1.5, 'K088': 1.0}, 'K121': {'K032': 0.25, 'K039': 1.5, 'K001': 2.0}, 'K122': {'K008': 1.5}, 'K123': {'K023': 0.25, 'K019': 1.5, 'K022': 2.0}, 'K124': {'K041': 1.5, 'K053': 2.0, 'K033': 0.5, 'K018': 1.0}, 'K125': {'K003': 3.0}, 'K126': {'K110': 0.5, 'K047': 2.0}, 'K127': {'K045': 3.0}, 'K128': {'K011': 1.5, 'K049': 2.0, 'K045': 0.25, 'K047': 1.5}, 'K129': {'K001': 1.5, 'K006': 0.25, 'K017': 0.25, 'K038': 0.5}, 'K130': {'K023': 1.5, 'K019': 2.0}, 'K131': {'K037': 1.0, 'K032': 1.5, 'K017': 2.0}, 'K132': {'K011': 1.0, 'K015': 2.0}, 'K133': {'K047': 1.0, 'K016': 1.5}, 'K134': {'K032': 1.5, 'K020': 0.25, 'K074': 2.0, 'K042': 0.25, 'K004': 0.5}, 'K135': {'K025': 1.5, 'K005': 0.25, 'K094': 0.5}, 'K136': {'K094': 0.5}, 'K137': {'K052': 0.25, 'K046': 1.0}, 'K138': {'K025': 1.5, 'K015': 1.0, 'K102': 0.5, 'K129': 0.5}, 'K139': {'K048': 1.5, 'K019': 1.5, 'K002': 1.5, 'K055': 1.5, 'K122': 1.0}, 'K140': {'K119': 2.0, 'K030': 2.0, 'K011': 1.5, 'K103': 0.25, 'K080': 1.0}, 'K141': {'K010': 1.5, 'K111': 1.5, 'K108': 0.5, 'K033': 1.5}, 'K142': {'K007': 1.5, 'K046': 1.0, 'K047': 0.25, 'K013': 0.5}, 'K143': {'K034': 2.0}, 'K144': {'K050': 1.5, 'K027': 1.5, 'K002': 0.5, 'K010': 1.0, 'K036': 1.5}, 'K145': {'K039': 3.0}, 'K146': {'K079': 1.0, 'K046': 2.0, 'K033': 1.5, 'K065': 1.0}, 'K147': {'K030': 3.0}, 'K148': {'K005': 1.5}, 'K149': {'K011': 3.0}, 'K150': {'K040': 0.5, 'K005': 1.5}, 'K151': {'K007': 2.0, 'K002': 1.0}, 'K152': {'K033': 0.5, 'K124': 1.0, 'K015': 2.0}, 'K153': {'K019': 1.0, 'K004': 2.0, 'K039': 0.25, 'K021': 0.25}, 'K154': {'K014': 0.25, 'K024': 0.25}, 'K155': {'K035': 0.5, 'K118': 0.5, 'K029': 0.25, 'K039': 1.5, 'K016': 0.25}, 'K156': {'K093': 3.0}, 'K157': {'K047': 2.0}, 'K158': {'K147': 0.5}, 'K159': {'K021': 1.5, 'K005': 0.5, 'K023': 0.5, 'K111': 0.5}, 'K160': {'K009': 2.0, 'K029': 2.0, 'K043': 1.0, 'K027': 2.0}, 'K161': {'K004': 2.0, 'K027': 1.0, 'K011': 0.5, 'K035': 0.5}, 'K162': {'K017': 0.25, 'K042': 1.5, 'K013': 0.5, 'K005': 0.25, 'K009': 0.5}, 'K163': {'K061': 1.5, 'K021': 1.5}, 'K164': {'K101': 1.0, 'K027': 0.25, 'K002': 0.25, 'K018': 1.0, 'K025': 0.5}, 'K165': {'K013': 1.5, 'K019': 0.5}, 'K166': {'K064': 0.5, 'K018': 1.0}, 'K167': {'K012': 0.5, 'K037': 0.5, 'K003': 2.0, 'K038': 1.0, 'K009': 1.5}, 'K168': {'K120': 2.0, 'K024': 0.5, 'K109': 0.5}, 'K169': {'K050': 3.0}, 'K170': {'K026': 0.25, 'K030': 1.5, 'K027': 1.0, 'K041': 1.0}, 'K171': {'K025': 1.0, 'K030': 1.0, 'K047': 0.25}, 'K172': {'K037': 2.0}, 'K173': {'K156': 2.0, 'K020': 0.5, 'K041': 1.5, 'K142': 0.25, 'K002': 0.25}, 'K174': {'K035': 1.0, 'K032': 0.5, 'K001': 1.5, 'K118': 2.0, 'K027': 2.0}, 'K175': {'K017': 2.0, 'K022': 2.0, 'K163': 0.25}, 'K176': {'K049': 3.0}, 'K177': {'K030': 0.25, 'K003': 0.25, 'K046': 1.5, 'K047': 0.25}, 'K178': {'K048': 1.5}, 'K179': {'K022': 0.25, 'K044': 0.5, 'K001': 0.25}, 'K180': {'K031': 3.0}, 'K181': {'K017': 0.5, 'K030': 1.0}, 'K182': {'K023': 1.5, 'K037': 2.0}, 'K183': {'K001': 1.5, 'K032': 0.5, 'K049': 0.5}, 'K184': {'K129': 1.5, 'K026': 0.5, 'K003': 0.25, 'K045': 0.25}, 'K185': {'K045': 2.0}, 'K186': {'K007': 1.5, 'K014': 1.0}, 'K187': {'K024': 1.5}, 'K188': {'K156': 1.0, 'K039': 1.5, 'K051': 1.5, 'K023': 0.5}, 'K189': {'K021': 2.0, 'K151': 1.5}, 'K190': {'K048': 2.0, 'K070': 0.5, 'K156': 0.25, 'K012': 0.5}, 'K191': {'K077': 1.5, 'K020': 0.5, 'K102': 0.25}, 'K192': {'K085': 1.0, 'K043': 2.0}, 'K193': {'K110': 2.0, 'K040': 2.0, 'K035': 0.25, 'K001': 0.5}, 'K194': {'K044': 3.0}, 'K195': {'K016': 0.25, 'K018': 1.5}, 'K196': {'K015': 0.25, 'K066': 0.5, 'K043': 2.0, 'K042': 0.25, 'K003': 1.5}, 'K197': {'K005': 2.0, 'K015': 0.5, 'K021': 0.25, 'K017': 1.5}, 'K198': {'K076': 2.0, 'K012': 0.25, 'K015': 0.25, 'K037': 0.25, 'K048': 0.5}, 'K199': {'K036': 0.25, 'K045': 0.25}, 'K200': {'K072': 0.5}, 'K201': {'K046': 0.5}, 'K202': {'K049': 1.5, 'K004': 0.25, 'K035': 0.25, 'K136': 0.5}, 'K203': {'K050': 2.0, 'K011': 2.0, 'K035': 0.5, 'K051': 0.25}, 'K204': {'K009': 2.0, 'K102': 0.25, 'K020': 1.5, 'K043': 0.25, 'K039': 1.5}, 'K205': {'K005': 0.25, 'K007': 2.0, 'K118': 0.5, 'K013': 2.0, 'K046': 0.25}, 'K206': {'K049': 2.0, 'K202': 1.0, 'K015': 2.0}, 'K207': {'K028': 0.25, 'K045': 1.0, 'K174': 1.0, 'K027': 0.25, 'K020': 0.5}, 'K208': {'K161': 2.0}, 'K209': {'K019': 1.5, 'K006': 1.5, 'K190': 1.5}, 'K210': {'K003': 0.5}, 'K211': {'K145': 1.0, 'K037': 1.0, 'K022': 0.25}, 'K212': {'K017': 1.0, 'K019': 1.0, 'K038': 1.0, 'K010': 0.25}, 'K213': {'K047': 1.5, 'K028': 0.25, 'K022': 0.5, 'K039': 1.5}, 'K214': {'K020': 0.5, 'K013': 0.25, 'K129': 0.5, 'K014': 2.0, 'K048': 1.0}, 'K215': {'K032': 1.5}, 'K216': {'K012': 1.5, 'K003': 1.5}, 'K217': {'K063': 1.5}, 'K218': {'K007': 1.0, 'K009': 2.0}, 'K219': {'K044': 1.0, 'K101': 1.0}, 'K220': {'K049': 0.25, 'K047': 2.0}, 'K221': {'K052': 0.5}, 'K222': {'K040': 1.0, 'K036': 0.5, 'K016': 0.25, 'K007': 1.5}, 'K223': {'K046': 3.0}, 'K224': {'K221': 2.0, 'K022': 1.0, 'K025': 1.0, 'K039': 0.5, 'K013': 1.0}, 'K225': {'K017': 2.0, 'K042': 0.25, 'K033': 1.0, 'K024': 0.25}, 'K226': {'K021': 0.5, 'K026': 0.25}, 'K227': {'K011': 2.0, 'K035': 0.5}, 'K228': {'K021': 2.0, 'K175': 2.0}, 'K229': {'K033': 1.0, 'K018': 0.5, 'K030': 0.5, 'K046': 0.25, 'K138': 2.0}, 'K230': {'K038': 2.0, 'K071': 0.5}, 'K231': {'K014': 1.0, 'K044': 0.5, 'K028': 1.5, 'K055': 1.5}, 'K232': {'K005': 0.5, 'K019': 0.5, 'K227': 2.0, 'K012': 2.0, 'K027': 1.5}, 'K233': {'K012': 0.5, 'K037': 0.25, 'K017': 1.5, 'K095': 0.5, 'K129': 1.0}, 'K234': {'K015': 1.0, 'K030': 0.5}, 'K235': {'K007': 1.5, 'K200': 0.5, 'K049': 0.25, 'K162': 1.0, 'K024': 1.5}, 'K236': {'K014': 2.0, 'K008': 0.25, 'K047': 0.25}, 'K237': {'K114': 1.5, 'K035': 2.0, 'K045': 1.0}, 'K238': {'K007': 2.0}, 'K239': {'K026': 0.5, 'K031': 2.0, 'K008': 0.25, 'K045': 2.0, 'K037': 2.0}, 'K240': {'K175': 2.0, 'K084': 1.5, 'K094': 2.0}, 'K241': {'K001': 0.5, 'K008': 1.0, 'K016': 0.5, 'K044': 2.0}, 'K242': {'K034': 0.25, 'K119': 1.0, 'K038': 2.0}, 'K243': {'K206': 2.0, 'K044': 1.5}, 'K244': {'K038': 0.5, 'K039': 1.5}, 'K245': {'K041': 1.5}, 'K246': {'K029': 0.5, 'K045': 1.5, 'K007': 1.5, 'K005': 2.0, 'K071': 1.0}, 'K247': {'K040': 1.5, 'K003': 2.0}, 'K248': {'K036': 1.0, 'K009': 2.0, 'K084': 0.25}, 'K249': {'K034': 0.5, 'K030': 1.5, 'K040': 2.0, 'K133': 2.0}, 'K250': {'K048': 2.0}, 'K251': {'K029': 3.0}, 'K252': {'K036': 1.5, 'K024': 1.5, 'K039': 0.5}, 'K253': {'K136': 1.5}, 'K254': {'K038': 3.0}, 'K255': {'K049': 1.5}, 'K256': {'K033': 0.5}, 'K257': {'K039': 1.5, 'K011': 0.25, 'K012': 0.25}, 'K258': {'K008': 0.5, 'K032': 1.0, 'K042': 1.5}, 'K259': {'K006': 2.0, 'K005': 0.25, 'K099': 0.25, 'K105': 1.0, 'K023': 0.25}, 'K260': {'K109': 0.25, 'K039': 1.5}, 'K261': {'K023': 0.25, 'K005': 0.25, 'K013': 0.5, 'K046': 0.25, 'K079': 2.0}, 'K262': {'K050': 1.5, 'K016': 1.5, 'K030': 1.0, 'K004': 1.0, 'K005': 0.5}, 'K263': {'K047': 0.5}, 'K264': {'K017': 3.0}, 'K265': {'K001': 0.5}, 'K266': {'K072': 0.5, 'K151': 0.5, 'K219': 1.0}, 'K267': {'K030': 0.25, 'K013': 0.5, 'K229': 0.5, 'K035': 1.5, 'K191': 1.5}, 'K268': {'K046': 1.0, 'K266': 1.0, 'K228': 0.5}, 'K269': {'K175': 0.5}, 'K270': {'K020': 1.5, 'K032': 1.5}, 'K271': {'K076': 1.0, 'K013': 1.0, 'K040': 1.5, 'K021': 1.0, 'K042': 1.0}, 'K272': {'K025': 0.25, 'K005': 0.25, 'K019': 0.25, 'K004': 1.0}, 'K273': {'K006': 1.5}, 'K274': {'K036': 1.5, 'K032': 0.5}, 'K275': {'K049': 0.5, 'K023': 0.5, 'K027': 0.5, 'K042': 1.0}, 'K276': {'K006': 2.0}, 'K277': {'K024': 2.0, 'K041': 0.25, 'K003': 1.5, 'K005': 2.0}, 'K278': {'K010': 2.0}, 'K279': {'K033': 0.25, 'K032': 0.25, 'K010': 0.25, 'K023': 0.25}, 'K280': {'K028': 2.0, 'K014': 2.0}, 'K281': {'K022': 2.0}, 'K282': {'K006': 1.0, 'K108': 1.5, 'K014': 2.0}, 'K283': {'K022': 2.0, 'K146': 2.0, 'K040': 2.0}, 'K284': {'K034': 1.0, 'K173': 1.5, 'K030': 0.5, 'K027': 1.5}, 'K285': {'K039': 1.0, 'K281': 0.5, 'K007': 1.5, 'K085': 2.0}, 'K286': {'K015': 2.0, 'K034': 2.0}, 'K287': {'K049': 0.5, 'K048': 2.0, 'K038': 0.25}, 'K288': {'K001': 0.25, 'K002': 0.25, 'K022': 2.0, 'K047': 0.25}, 'K289': {'K035': 0.5, 'K036': 0.5, 'K014': 1.5}, 'K290': {'K017': 2.0, 'K207': 0.5, 'K009': 1.5}, 'K291': {'K033': 0.5, 'K022': 0.5, 'K006': 1.0}, 'K292': {'K034': 2.0}, 'K293': {'K012': 0.5, 'K015': 2.0, 'K044': 2.0, 'K009': 0.25}, 'K294': {'K027': 3.0}, 'K295': {'K007': 1.0, 'K032': 0.25, 'K020': 0.5}, 'K296': {'K289': 1.5, 'K037': 0.5, 'K019': 2.0, 'K030': 0.25}, 'K297': {'K151': 2.0}, 'K298': {'K015': 0.25, 'K268': 0.5, 'K033': 1.5, 'K002': 1.5, 'K001': 0.5}, 'K299': {'K012': 1.0, 'K017': 2.0, 'K039': 0.5}, 'K300': {'K043': 2.0}}
VOL_BPS = {'K001': 120.6, 'K002': 127.7, 'K003': 55.5, 'K004': 118.6, 'K005': 150.4, 'K006': 106.8, 'K007': 85.6, 'K008': 143.8, 'K009': 84.9, 'K010': 89.3, 'K011': 95.6, 'K012': 96.7, 'K013': 102.6, 'K014': 109.5, 'K015': 108.6, 'K016': 108.4, 'K017': 58.4, 'K018': 93.9, 'K019': 61.0, 'K020': 111.3, 'K021': 60.7, 'K022': 71.4, 'K023': 112.5, 'K024': 106.9, 'K025': 140.4, 'K026': 99.5, 'K027': 71.6, 'K028': 131.3, 'K029': 149.4, 'K030': 134.4, 'K031': 125.6, 'K032': 136.0, 'K033': 84.9, 'K034': 97.4, 'K035': 92.1, 'K036': 104.3, 'K037': 60.1, 'K038': 142.1, 'K039': 68.3, 'K040': 144.1, 'K041': 76.5, 'K042': 150.3, 'K043': 72.4, 'K044': 112.0, 'K045': 121.8, 'K046': 132.9, 'K047': 122.8, 'K048': 80.1, 'K049': 134.8, 'K050': 100.6}
ROSTER = {'VE4H': 0.568, 'XC0Y': 0.553, 'YW1W': 0.536, 'UA9J': 0.512, 'OY0D': 0.505, 'FO6W': 0.505, 'UK4Z': 0.496, 'LG9T': 0.494, 'TC6O': 0.493, 'GN9K': 0.457, 'VS9Y': 0.444, 'GW3U': 0.443}
# >>> CONSTANTS

GRID = np.arange(-40.0, 26.0)          # candidate edges in bps of fair; negative = through fair (we pay the customer)


class Dealer:
    def __init__(self, horizon=4, alpha_scale=1.0, prior_strength=600.0, new_prior_strength=40.0,
                 skew_bps=6.0, flow_bonus_bps=6.0, order_bonus=6.0, loss_frac=0.35, boost_max=20.0, bonus_budget=5.0,
                 cap_frac=0.99,
                 accept_lo=3.0, accept_hi=25.0, rival_prior=20.0, forget=0.995, end_intervals=4, default_vol_bps=105.0,
                 book=True, book_gamma=1.5, book_stop=2, fit_passes=3, fit_bps=2.5,
                 gate_from=100000, gate_t0=1.0, gate_w=1.5, gate_mode="ratio", gate_tau=0.5, gate_b0=1.0, gate_scale=1.0,
                 gap_k=0.0, gap_margin_bps=1.0, gap_min=2, book_lim=0.8, book_chunks=1, book_skew_bps=20.0, safety=True,
                 flow_adapt=True, lf_lo=0.2, lf_hi=0.6, lf_step=0.01, lead_margin=0.15, kappa=1.5, adapt_from=20,
                 tilt_max=2.0, gap_w=1.5, rebook="retry", rebook_gamma=1.5, rebook_min_bps=0.0, warm_book=1.0, gate_book=False):
        self.gate_book = gate_book             # v2: the book's gap and skew terms follow the signal gate
        self.gap_w = gap_w                     # weight of the fair-vs-screen gap in the book's edge (claude_r7)
        self.rebook = rebook                   # "retry": hedge() re-sends book lots wanted at the open and not filled
        self.rebook_gamma = rebook_gamma
        self.rebook_min = rebook_min_bps * 1e-4
        self.warm_book = warm_book             # book size multiplier until the signal gate has gate_from scored intervals
        self.flow_adapt = flow_adapt           # flow budget share follows our standing in the flow rankings
        self.lf_lo, self.lf_hi, self.lf_step = lf_lo, lf_hi, lf_step
        self.lead_margin = lead_margin         # wanted lead over the best plausibly eligible rival
        self.kappa = kappa                     # a rival may earn up to kappa x our non-flow profit elsewhere
        self.adapt_from = adapt_from
        self.tilt_max = tilt_max               # orders / volume emphasis bounds
        self.lf = None; self.tilt = 1.0; self.riv = {}; self.my_fills = 0.0; self.my_notional = 0.0
        self.lead = (None, None)
        self.safety = safety                   # mid-session: trade back anything beyond an interval limit
        self.book_skew = book_skew_bps * 1e-4  # book inventory skew: log-gain removed at the full limit
        self.book_chunks = int(book_chunks)    # book orders split into this many same-limit chunks
        self.gate_from, self.gate_t0, self.gate_w = gate_from, gate_t0, gate_w   # signal gate (see _new_interval)
        # gate_mode "ratio": the gate is the posterior mean of b = (move that happened) / (move predicted), measured
        # from the price we saw at each open, with a prior N(gate_b0, gate_tau^2); clipped to [0, 1]
        self.gate_mode, self.gate_tau, self.gate_b0, self.gate_scale = gate_mode, gate_tau, gate_b0, gate_scale
        self.gap_k = gap_k                     # intra-interval gap trades: lots = gap_k x liquidity x (gain - fee - margin)
        self.gap_margin = gap_margin_bps * 1e-4
        self.gap_min = gap_min                 # smallest gap trade (lots)
        self.book_lim = book_lim               # book limit price: this share of the net gain may be paid away in the walk
        self.fit_passes = fit_passes           # fair value: rounds of "fit, then distrust the screens that disagree"
        self.fit_bps = fit_bps                 # a screen further than this from the fit is treated as carrying impact
        self.book_on = book                    # stage 2: trade the signal on the exchange at the start of each interval
        self.book_gamma = book_gamma           # 1 = size as if we were alone; larger = leave room for rivals / error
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
        self.book_k = None
        self.infl_up = np.zeros(n); self.infl_dn = np.zeros(n)      # book orders sent and not yet confirmed
        self.tgt = None; self.done = None; self.wanted = np.zeros(n); self.t_open = None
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
        self.rival = {}                # customer -> [exact rival edges per bin, censored per bin]
        self.M = np.zeros(len(self.legs))
        self.L_open = {}               # interval -> leg fair prices when it opened
        self.gate = 1.0; self.gate_num = 0.0; self.gate_den = 0.0; self.gate_n = 0
        self.g_spp = 0.0; self.g_spr = 0.0
        # ---- speed (same outputs): constants computed once, padded group tables for vectorised group sums that add the
        # members in their original order (bit-identical to the Python sums), tick fractions for vectorised rounding
        self.eye_reg = 1e-9 * np.eye(len(self.legs))
        self.p_accept = np.clip((self.accept_hi - GRID) / (self.accept_hi - self.accept_lo), 0.0, 1.0)
        ng = len(self.g_members)
        mcol = max((len(mem) for mem in self.g_members), default=0)
        self.g_idx = np.zeros((ng, mcol), dtype=int); self.g_w = np.zeros((ng, mcol))
        for g, mem in enumerate(self.g_members):
            for c, (i, w) in enumerate(mem):
                self.g_idx[g, c] = i; self.g_w[g, c] = w
        self.g_wpos = self.g_w > 0
        tf = [tick_fraction(t) for t in self.tick.tolist()]
        self.tnum = np.array([a for a, _ in tf]); self.tden = np.array([b for _, b in tf])
        self.pw_cache = {}             # customer -> P(win) curve, dropped when its rival record changes
        self._gc_due = 0
        self.cix = {}; self.cnames = []                # customer id -> small int (RFQ bookkeeping)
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
        One numpy step per member slot, members in their original order: bit-identical to the Python sums it replaces
        (padding slots add +-0.0)."""
        ng = len(self.g_members)
        gu = np.zeros(ng); gd = np.zeros(ng)
        for c in range(self.g_idx.shape[1]):
            ii = self.g_idx[:, c]; w = self.g_w[:, c]; p = self.g_wpos[:, c]
            a = w * up[ii]; b = w * dn[ii]
            gu = gu + np.where(p, a, b)
            gd = gd + np.where(p, b, a)
        return gu, gd

    def _pos(self, portfolio):
        """Positions as an array in product order (live portfolios list every product in that order: one fromiter)."""
        P = portfolio.get("positions") or {}
        n = len(self.ids)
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

    def _fair(self, market):
        """Fair price of every product, without trusting any single screen price.

        A screen price = fair x (our impact) x (rivals' impact). Ours we know exactly. Rivals' we cannot see, but
        each leg is priced ~25 times over: by its own screen and by every formula product that contains it, and a
        rival's trade moves only the product it traded. So we fit the 50 leg prices to all 300 screens and give
        little weight to the screens that disagree with the rest (those carry somebody's impact)."""
        px = market["prices"]
        S = np.fromiter(map(px.__getitem__, self.ids), dtype=float, count=len(self.ids))
        self.screen = S
        self._decay(market)
        y = np.log(S) - self.I
        L = self.L if self.L is not None else np.exp(y[self.leg_idx])
        F = self.W @ L
        r = y - np.log(F)                             # how far each screen is from the last fit
        B = self.W * L[None, :] / F[:, None]          # how each screen responds to each leg
        w = np.ones(len(S))
        step = np.zeros(len(L))
        for _ in range(self.fit_passes):
            Bw = B * w[:, None]
            step = np.linalg.solve(B.T @ Bw + self.eye_reg, Bw.T @ r)
            miss = np.abs(r - B @ step)
            w = np.minimum(1.0, self.fit_bps * 1e-4 / np.maximum(miss, 1e-12))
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

    def on_ack(self, ack):
        """Our own exchange trades moved the price by quantity / k: that is impact, not a fair move."""
        try:
            for ex in (ack or {}).get("executions") or []:
                i = self.idx.get(ex.get("product_id"))
                if i is None:
                    continue
                q = float(ex.get("quantity", 0.0))
                s = 1.0 if ex.get("side") == "BUY" else -1.0
                before, after = ex.get("price_before"), ex.get("price_after")
                if before and after:                   # live fills say exactly where we left the price
                    self.I[i] += math.log(float(after) / float(before))
                else:
                    self.I[i] += s * q / self.liq[i]
                if self.done is not None:
                    self.done[i] += s * q
                if s > 0:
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
            return self._book(market, portfolio)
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
            return []
        q_up, q_dn = self.q_up.copy(), self.q_dn.copy()      # last interval's quotes: we do not know yet which filled
        fair = self._tick(market)                     # reads this interval's RFQs into the signal
        self.book_k = k
        self.infl_up[:] = 0.0; self.infl_dn[:] = 0.0  # whatever was not confirmed by now was rejected
        left = None if self.n_intervals is None else self.n_intervals - k
        if left is not None and left < self.book_stop:
            return []
        if int(portfolio.get("breach_count", portfolio.get("breaches", 0)) or 0) >= self.max_breaches - 2:
            return []
        pos = self._pos(portfolio)
        self.tgt = None
        closing = left is not None and left < self.end_intervals
        # this portfolio does not include the last match yet: assume every quote we had out filled (worst case)
        trades = self._orders(fair, self.M_now, pos, pos + q_up, pos - q_dn, closing, self.book_gamma, 0.0, None)
        if self.rebook:
            self.tgt = self.wanted.copy(); self.done = np.zeros(len(self.ids))
        return [{"type": "trades", "trades": trades}] if trades else []

    def _orders(self, fair, move, pos, up, dn, closing, gamma, min_net, cap_lots):
        S = self.screen
        # log gain we expect from one unit bought at the screen: the move still to come + any gap to fair
        sig = self.beta @ move
        edge = sig + self.gap_w * np.log(fair / S)
        if self.book_skew:
            # capacity is worth something: near the long limit a buy uses the last room and a sell frees it
            lim = np.where(pos > 0, self.ilong, self.ishort)
            edge = edge - self.book_skew * np.clip(pos / np.maximum(lim, 1.0), -1.0, 1.0)
        if self.gate_book and self.gate < 1.0:
            # v2: without customer information the gap and skew terms alone only pay impact and fees
            edge = sig + self.gate * (edge - sig)
        sgn = np.sign(edge)
        net = np.abs(edge) - self.fee                 # ... after the fee
        # lot i costs i/k more than the first: the n-th lot stops paying at n = k x net
        size = np.floor(self.liq * net / gamma)
        if self.warm_book != 1.0 and self.gate_n < self.gate_from:
            size = np.floor(size * self.warm_book)       # the gate cannot tell yet whether the customers are informed
        if cap_lots is None:
            self.wanted = sgn * np.maximum(size, 0.0)
        else:                                         # only in the direction, and up to the amount, still missing
            size = np.minimum(size, np.floor(np.maximum(sgn * cap_lots, 0.0)))
        want = np.nonzero((size >= 1) & (net >= min_net))[0]
        if not len(want):
            return []
        llong, lshort = (self.slong, self.sshort) if closing else (self.ilong, self.ishort)
        glim = self.g_slim if closing else self.g_ilim
        cap = self.cap_frac
        gup, gdn = self._gsum(up, dn)
        profit = size * net - size ** 2 / (2 * self.liq)
        # the sequential pass on Python floats (the same IEEE arithmetic as numpy scalars, several times cheaper)
        up = up.tolist(); dn = dn.tolist(); gup = gup.tolist(); gdn = gdn.tolist()
        capL = (cap * llong).tolist(); capS = (cap * lshort).tolist(); capG = (cap * glim).tolist()
        sgl = sgn.tolist(); netl = net.tolist(); sizel = size.tolist(); Sl = S.tolist()
        g_of = self.g_of; ids = self.ids; infl_up = self.infl_up; infl_dn = self.infl_dn
        blim = self.book_lim; bch = self.book_chunks
        trades = []
        for i in want[np.argsort(-(profit * S)[want])].tolist():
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
            # never pay, on average, more than half-way to break-even (someone else may have moved the price first)
            limit = float(Sl[i] * math.exp(s * blim * netl[i]))
            side = "BUY" if s > 0 else "SELL"
            # split into chunks with the same limit: alone they cost exactly what one order costs; if a faster dealer
            # moved the price first, the early chunks still fill while their average stays inside the limit
            nc = max(1, min(bch, nlot // 2))
            base, rem = divmod(nlot, nc)
            for c in range(nc):
                q = base + (1 if c < rem else 0)
                if q > 0:
                    trades.append({"product_id": ids[i], "side": side, "quantity": q, "limit_price": limit})
        return trades

    def _frac(self, market):
        """How far through the interval we are (0 at the open, 1 at the match)."""
        try:
            if market.get("closes_at") is not None and self.t_open is not None:
                return min(1.0, max(0.0, (time.time() - self.t_open) / float(market.get("interval_seconds") or 5.0)))
            return min(1.0, max(0.0, (int(market["price_version"]) - self.ver_open) * self.ticks_per_version / 10.0))
        except Exception:
            return 0.0

    def _rebook(self, market, portfolio):
        """Retry (Sayeed): lots the interval-start book wanted and did not get (a faster dealer moved the price past our
        limit) are re-sent at the current screen, never more than was missing. hedge() runs with nothing in flight."""
        if int(portfolio.get("breach_count", portfolio.get("breaches", 0)) or 0) >= self.max_breaches - 2:
            return []
        fair = self._fair(market)
        self.infl_up[:] = 0.0; self.infl_dn[:] = 0.0
        pos = self._pos(portfolio)
        rem = self.M_now - self._frac(market) * (self.M_now - self.M)      # the move still to come shrinks to M
        return self._orders(fair, rem, pos, pos + self.q_up, pos - self.q_dn, False, self.rebook_gamma, self.rebook_min,
                            self.tgt - self.done)

    def _gap(self, market, portfolio):
        """Between books: trade a screen that some dealer pushed past where the signal says the product is going.
        Gain from the screen = expected move still to come + log(fair / screen); only the part beyond fee + margin
        is traded, limit-priced, inside the same worst-case limits as the book."""
        if int(portfolio.get("breach_count", portfolio.get("breaches", 0)) or 0) >= self.max_breaches - 2:
            return []
        fair = self._fair(market)
        S = self.screen
        edge = self.beta @ self.M + np.log(fair / S)
        net = np.abs(edge) - self.fee - self.gap_margin
        size = np.floor(self.gap_k * self.liq * net)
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
        up = pos + self.q_up + self.infl_up
        dn = pos - self.q_dn - self.infl_dn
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
                up[i] += nlot; self.infl_up[i] += nlot
            else:
                dn[i] -= nlot; self.infl_dn[i] += nlot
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
        x0 = ROSTER.get(c)
        s = self.prior_strength if x0 is not None else self.new_prior_strength
        return ((0.5 if x0 is None else x0) * s + hits) / (s + n)

    def _new_interval(self, k, market, fair):
        try:                                           # versions per interval: 10 if only the clock moves prices
            ver = int(market.get("price_version"))
            if self.ver_open is not None and self.k is not None and k > self.k:
                per = (ver - self.ver_open) / (k - self.k)
                self.ticks_per_version = 10.0 / max(10.0, per)
            self.ver_open = ver
        except Exception:
            pass
        self.k = k
        self.t_open = time.time()
        self.fair_open[k] = fair
        # sensitivities: a 1% move of leg j moves product p by beta[p, j] %
        self.beta = self.W * fair[self.leg_idx][None, :] / fair[:, None]
        self.var_p = (self.beta ** 2) @ self.leg_var
        self._gc_due = 2 if k % 25 == 0 else 1        # collected in hedge(), after the book has gone out
        # score the customers of `horizon` intervals ago: was their side right? (customers as small ints: one bincount)
        old = self.seen.pop(k - self.h, None)
        f0 = self.fair_open.get(k - self.h)
        if old is not None and f0 is not None:
            ci, pi, sd = old
            right = sd * (fair[pi] - f0[pi]) > 0
            nc = len(self.cnames)
            hits = np.bincount(ci, weights=right, minlength=nc); cnt = np.bincount(ci, minlength=nc)
            for j in np.nonzero(cnt)[0].tolist():
                rec = self.cust.setdefault(self.cnames[j], [0.0, 0.0])
                rec[0] += float(hits[j]); rec[1] += float(cnt[j])
        # this interval's RFQs: each one says "product p moves `side` by (2x - 1) x the typical |move|"
        orders = market.get("active_orders") or []
        A = np.zeros(len(self.legs))
        if orders:
            m = len(orders)
            try:
                cs, ps, ss = zip(*map(_GET_CPS, orders))
            except Exception:
                cs = [o["customer_id"] for o in orders]; ps = [o["product_id"] for o in orders]
                ss = [o["side"] for o in orders]
            pi = np.fromiter(map(self.idx.__getitem__, ps), dtype=int, count=m)
            sd = np.fromiter((1.0 if s == "BUY" else -1.0 for s in ss), dtype=float, count=m)
            cix = self.cix
            for c in set(cs).difference(cix):
                cix[c] = len(self.cnames); self.cnames.append(c)
            ci = np.fromiter(map(cix.__getitem__, cs), dtype=int, count=m)
            x = np.array([self._accuracy(c) for c in self.cnames])[ci]      # accuracy once per customer
            typical = math.sqrt(2 / math.pi) * np.sqrt(self.h * self.var_p[pi])          # E|move of p over the horizon|
            amp = self.alpha_scale * (2 * x - 1) * sd * typical
            # share the product's expected move among its legs in proportion to how much each leg drives it
            A = ((amp / self.var_p[pi])[:, None] * self.beta[pi]).sum(0) * self.leg_var
            self.seen[k] = (ci, pi, sd)
        self.A[k] = A
        # expected move of each leg AFTER this interval's match: an RFQ from `a` intervals ago has (h-1-a)/h left
        M = np.zeros(len(self.legs))
        M_now = np.zeros(len(self.legs))               # ... and from right now (what an exchange trade now can earn)
        for a in range(self.h):
            if k - a in self.A:
                M += self.A[k - a] * (self.h - 1 - a) / self.h
                M_now += self.A[k - a] * (self.h - a) / self.h
        # signal gate: is the signal actually predicting the legs in THIS session? Compare what the RFQs of `horizon`
        # intervals ago predicted with what the legs then did. With no information t hovers around 0 and we stand down.
        self.L_open[k] = self.L.copy()
        A_old, L_old = self.A.get(k - self.h), self.L_open.get(k - self.h)
        if A_old is not None and L_old is not None:
            r = float(A_old @ np.log(self.L / L_old))
            dd = float((A_old ** 2) @ self.leg_var) * self.h
            self.gate_num += r
            self.gate_den += dd
            self.gate_n += 1
            if self.gate_mode == "ratio" and dd > 0:
                # R = b x P + noise, P = |A_old|^2 (the predicted projection), var(noise) = dd: weighted least squares
                pp = float(A_old @ A_old)
                self.g_spp += pp * pp / dd; self.g_spr += pp * r / dd
        if self.gate_mode == "ratio":
            w0 = 1.0 / (self.gate_tau * self.gate_tau)
            self.gate = float(min(1.0, max(0.0, self.gate_scale * (w0 * self.gate_b0 + self.g_spr) / (w0 + self.g_spp))))
        elif self.gate_n >= self.gate_from and self.gate_den > 0:
            t = self.gate_num / math.sqrt(self.gate_den)
            self.gate = float(np.clip((t - self.gate_t0) / self.gate_w, 0.0, 1.0))
        M *= self.gate; M_now *= self.gate
        self.M = M; self.M_now = M_now
        self.q_up[:] = 0.0; self.q_dn[:] = 0.0
        for d in (self.fair_open, self.A, self.seen, self.open, self.L_open):
            for kk in [kk for kk in d if kk < k - self.h - 1]:
                del d[kk]
        for rec in self.rival.values():
            rec[0] *= self.forget; rec[1] *= self.forget
        self.pw_cache = {}

    def _tick(self, market):
        if not self.ready:
            self._setup(market)
        fair = self._fair(market)
        k = int(market.get("interval_id", 0))
        if k != self.k:
            self._new_interval(k, market, fair)
        return fair

    # ----------------------------------------------------------------------------------------------------------
    # 4a. the rivals: P(the best rival quote is worse than edge e), learned per customer from every result
    # ----------------------------------------------------------------------------------------------------------
    def _rival(self, c):
        if c not in self.rival:
            prior = np.where((GRID >= -5) & (GRID <= 12), 1.0, 0.0)
            self.rival[c] = [prior * self.rival_prior / prior.sum(), np.zeros(len(GRID))]
        return self.rival[c]

    def _p_win(self, c):
        pw = self.pw_cache.get(c)                  # unchanged since the last call (no result for c, no forgetting)
        if pw is not None:
            return pw
        exact, censored = self._rival(c)
        at_risk = np.cumsum((exact + censored)[::-1])[::-1]        # rivals not yet known to be tighter than this bin
        pw = np.cumprod(1.0 - exact / np.maximum(at_risk, 1e-9))
        self.pw_cache[c] = pw
        return pw

    def on_customer_result(self, result):
        try:
            book = self.open.get(int(result.get("interval_id", -1))) if self.ready else None
            rec = book.pop(result.get("order_id"), None) if book else None
            if rec is None:
                return
            c, i, sd, fair, mine, alpha, notional = rec
            exact, censored = self._rival(c)
            self.pw_cache.pop(c, None)                     # its P(win) curve changes below
            px = result.get("price")
            if px is not None and result.get("status") == "filled":
                # live, every result names its winner: keep a running table of who wins how much flow, and what that
                # flow is worth (edge vs our fair + the move we expect against the dealer), as the scorer counts it
                q = float(result.get("quantity") or 0.0)
                if result.get("traded"):
                    self.my_fills += 1; self.my_notional += float(px) * q
                else:
                    w = result.get("winner")
                    if w is not None:
                        st = self.riv.get(w)
                        if st is None:
                            st = self.riv[w] = [0.0, 0.0, 0.0]
                        e = sd * (float(px) / fair - 1.0) * 1e4
                        st[0] += 1.0; st[1] += float(px) * q; st[2] += (e + alpha) * fair * q / 1e4
            if result.get("traded"):                       # we won: the best rival was somewhere beyond our edge
                if mine is not None:
                    self.flow_pnl += (mine + alpha) * notional / 1e4      # what this fill should earn (or cost) us
                    self.n_fills += 1
                    censored[int(np.clip(round(mine), GRID[0], GRID[-1]) - GRID[0])] += 1.0
            elif result.get("status") == "filled" and result.get("price"):
                e = sd * (float(result["price"]) / fair - 1.0) * 1e4       # the best rival's edge, seen exactly
                exact[int(np.clip(round(e), GRID[0], GRID[-1]) - GRID[0])] += 1.0
            else:                                          # expired: every quote was beyond the customer's limit (>= accept_lo)
                censored[int(self.accept_lo - GRID[0])] += 1.0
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
            return self._quote(orders, market, portfolio)
        except Exception:
            self.failed += 1; self.last_error = traceback.format_exc()
            return {o["order_id"]: None for o in orders or []}

    def _quote(self, orders, market, portfolio):
        first = (not self.ready) or int(market.get("interval_id", 0)) != self.quoted_k
        fair = self._tick(market)
        if not orders:
            return {}
        if int(portfolio.get("breach_count", portfolio.get("breaches", 0)) or 0) >= self.max_breaches - 2:
            return {o["order_id"]: None for o in orders}          # two max-risk breaches from a halt: stop taking risk
        if first:
            # The first call of an interval comes before last interval's fills are in `portfolio`. Only the last
            # quote before the match counts, so say nothing now and quote on the next price update (0.5 s later).
            self.quoted_k = int(market.get("interval_id", 0))
            return {}
        m = len(orders)
        pos = self._pos(portfolio)
        try:
            cs, ps, ss, qs = zip(*map(_GET_CPSQ, orders))
        except Exception:
            cs = [o["customer_id"] for o in orders]; ps = [o["product_id"] for o in orders]
            ss = [o["side"] for o in orders]; qs = [o["quantity"] for o in orders]
        pi = np.fromiter(map(self.idx.__getitem__, ps), dtype=int, count=m)
        sd = np.fromiter((1.0 if s == "BUY" else -1.0 for s in ss), dtype=float, count=m)   # the customer's side
        qty = np.fromiter(map(float, qs), dtype=float, count=m)
        d = -sd * qty                                                              # what the fill does to OUR position
        f = fair[pi]
        notional = qty * f
        # value of the fill beyond the edge, in bps of notional
        move = self.beta[pi] @ self.M                                # expected log move of the product after the match
        alpha = -sd * move * 1e4                                     # we are short after a customer BUY: a fall pays us
        room = np.where(d > 0, self.slong[pi], self.sshort[pi])
        inventory = -self.skew_bps * np.sign(d) * (pos[pi] + d / 2) / room      # freeing a limit is worth something
        # stage 3: a fill also earns ranking points. `lam` is how hard we may pay for them right now (budget below)
        k = int(market.get("interval_id", 0))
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
        bonus = self.lam * (self.flow_bonus_bps / self.tilt + self.tilt * self.order_bonus / notional * 1e4)
        value = alpha + inventory + bonus
        # edge that maximises (edge + value) x P(win) x P(accept)
        p_accept = self.p_accept
        uc = list(dict.fromkeys(cs))                                 # each customer's P(win) curve once
        cpos = {c: r for r, c in enumerate(uc)}
        PW = np.array([self._p_win(c) for c in uc])[[cpos[c] for c in cs]]
        score = (GRID[None, :] + value[:, None]) * PW * p_accept[None, :]
        best = score.argmax(1)
        edge = GRID[best]
        expected = score[np.arange(m), best] * notional / 1e4       # expected gain of the quote, in currency
        # limits: assume every accepted quote fills; take them best-first
        closing = self.n_intervals is not None and self.n_intervals - int(market.get("interval_id", 0)) < self.end_intervals
        llong, lshort = (self.slong, self.sshort) if closing else (self.ilong, self.ishort)
        glim = self.g_slim if closing else self.g_ilim
        up, dn = pos + self.infl_up, pos - self.infl_dn             # book orders still in flight may fill too
        gup, gdn = self._gsum(up, dn)
        cap = self.cap_frac
        n = len(self.ids)
        # the sequential pass on Python floats (the same IEEE arithmetic as numpy scalars, several times cheaper)
        up = up.tolist(); dn = dn.tolist(); gup = gup.tolist(); gdn = gdn.tolist()
        capL = (cap * llong).tolist(); capS = (cap * lshort).tolist(); capG = (cap * glim).tolist()
        q_up = [0.0] * n; q_dn = [0.0] * n
        pil = pi.tolist(); dl = d.tolist(); expl = expected.tolist(); sdl = sd.tolist(); fl = f.tolist()
        al = alpha.tolist(); nl = notional.tolist()
        g_of = self.g_of
        book = self.open.setdefault(self.k, {})
        out = {}
        acc = []                                                      # accepted RFQs, priced together below
        for j in np.argsort(-expected).tolist():
            o = orders[j]; i = pil[j]; dj = dl[j]
            ok = expl[j] > 0
            if ok:
                if dj > 0:
                    ok = up[i] + dj <= capL[i] or up[i] + dj <= 0
                else:
                    ok = dn[i] + dj >= -capS[i] or dn[i] + dj >= 0
            if ok:
                for g, w in g_of[i]:
                    x = w * dj
                    if x > 0 and gup[g] + x > capG[g] and gup[g] + x > 0:
                        ok = False
                    elif x < 0 and gdn[g] + x < -capG[g] and gdn[g] + x < 0:
                        ok = False
            if not ok:
                out[o["order_id"]] = None
                book[o["order_id"]] = [cs[j], i, sdl[j], fl[j], None, al[j], nl[j]]
                continue
            if dj > 0:
                up[i] += dj; q_up[i] += dj
            else:
                dn[i] += dj; q_dn[i] -= dj
            for g, w in g_of[i]:
                if w * dj > 0:
                    gup[g] += w * dj
                else:
                    gdn[g] += w * dj
            out[o["order_id"]] = None                                 # keeps the key order; the price is set below
            acc.append(j)
        if acc:
            aj = np.array(acc)
            ia = pi[aj]
            pxs = round_quotes(f[aj] * (1 + sd[aj] * edge[aj] / 1e4), self.tick[ia], self.tnum[ia], self.tden[ia],
                               sd[aj] > 0)
            for r, j in enumerate(acc):
                px = pxs[r]; oid = orders[j]["order_id"]
                out[oid] = px
                book[oid] = [cs[j], pil[j], sdl[j], fl[j], sdl[j] * (px / fl[j] - 1) * 1e4, al[j], nl[j]]
        self.q_up, self.q_dn = np.array(q_up), np.array(q_dn)    # the next on_market() runs before we learn which filled
        return out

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

    def _trim(self, pos, llong, lshort, glim, frac):
        """Positions brought inside frac x the given product and group limits, changing as little as possible."""
        want = np.trunc(np.clip(pos, -frac * lshort, frac * llong))
        for g, mem in enumerate(self.g_members):          # group still over its limit: shrink its biggest member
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
        return want

    def hedge(self, market, portfolio):
        try:
            if not self.ready or int(market.get("interval_id", 0)) != self.k:
                self._tick(market)
            if self._gc_due and self._gc is not None:     # the interval's collection, now that the book has gone out
                lvl, self._gc_due = self._gc_due, 0
                try:
                    self._gc.collect(lvl)
                except Exception:
                    pass
            left = None if self.n_intervals is None else self.n_intervals - int(market.get("interval_id", 0))
            closing = bool(market.get("closing"))
            pos = self._pos(portfolio)
            if not closing and (left is None or left >= self.end_intervals):
                # mid-session: only a position already beyond an INTERVAL limit is traded back (a late or rejected
                # batch, a surprise fill); otherwise the book and the quotes keep everything inside, and hedge() is idle
                if self.safety and self._over(pos, self.ilong, self.ishort, self.g_ilim):
                    want = self._trim(pos, self.ilong, self.ishort, self.g_ilim, 1.0)
                    step = pos - want
                    return [(self.ids[i], "SELL" if step[i] > 0 else "BUY", int(abs(step[i])))
                            for i in np.nonzero(step)[0]]
                if (self.rebook and self.book_on and self.tgt is not None and self.book_k == self.k
                        and bool((np.abs(self.tgt - self.done) >= 1).any())):
                    return self._rebook(market, portfolio)
                if self.gap_k > 0 and self.book_k == self.k:
                    return self._gap(market, portfolio)
                return []
            want = self._trim(pos, self.slong, self.sshort, self.g_slim, self.cap_frac)
            step = pos - want
            if not closing:
                step = np.sign(step) * np.ceil(np.abs(step) / 3)      # spread the cut over a few updates: less impact
            return [(self.ids[i], "SELL" if step[i] > 0 else "BUY", int(abs(step[i]))) for i in np.nonzero(step)[0]]
        except Exception:
            self.failed += 1; self.last_error = traceback.format_exc()
            return []
