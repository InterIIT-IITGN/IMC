"""kalp_sayeed_r7: Sayeed's R7 dealer (round7/sayeed/sayeed_r7.py) plus selected parts of Kalp's R7 final, each behind a
switch so it can be tested on its own. With every switch off the bot is Sayeed's.

Sayeed's core (unchanged):
    1. FAIR      every product is valued through its settlement formula on the 50 independent products.
    2. SIGNAL    every RFQ we SEE (won or not) adds a small expected move to those 50 legs.
    3. VALUE     a fill is worth  (our edge) + (the move we expect in our favour after the fill).
    4. PRICE     choose the edge that maximises  value x P(we beat the rivals) x P(the customer accepts).
    5. SAFETY    all quotes of an interval can fill together: accept them best-first against the limits.

From Kalp's final:
    fade         (switch) on every price update, trade against the part of a screen's distance from fair that OTHER
                 dealers caused, beyond fee + fade_margin_bps, half way back (fade_k), limit-priced
    bk_from      (switch) book controller: every row-0 book execution is marked against fair `horizon` intervals later;
                 from bk_from intervals on the book is scaled by clip((t - bk_t0) / bk_w, bk_floor, 1)
    always on    numpy BLAS on one thread (E48); GC pauses moved to the interval start; caps 5 % tighter per max-risk
                 breach from the 3rd (no effect without breaches)

Constants below are written by round7/sayeed/embed.py from the kit (bots may not read files).
"""
import math
import operator
import os
import time
import traceback

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[_v] = "1"           # numpy's BLAS on one thread (set before numpy is imported): round7 E48

import numpy as np

try:
    from rfq.sdk import round_quote as _sdk_round_quote
except Exception:  # pragma: no cover  (Kalp's final: never fail at import if the live sdk differs)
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
    """round_quote over arrays (Kalp's final, E48), the same values as the sdk's Decimal rounding: the float quotient
    px / tick is within ~1e-8 of the exact decimal one, so unless it lies within 1e-6 of an integer its ceiling / floor is
    the sdk's tick count, and count x num / den is the correctly rounded float of count x Decimal(tick). Near-integer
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
VOL_BPS = {'K001': 115.3, 'K002': 122.4, 'K003': 55.6, 'K004': 116.9, 'K005': 141.5, 'K006': 109.5, 'K007': 88.0, 'K008': 142.7, 'K009': 87.2, 'K010': 88.2, 'K011': 95.2, 'K012': 95.2, 'K013': 107.9, 'K014': 106.1, 'K015': 103.6, 'K016': 113.4, 'K017': 60.2, 'K018': 91.5, 'K019': 61.9, 'K020': 106.3, 'K021': 63.5, 'K022': 71.9, 'K023': 108.5, 'K024': 107.7, 'K025': 142.0, 'K026': 101.8, 'K027': 71.5, 'K028': 128.7, 'K029': 151.1, 'K030': 136.5, 'K031': 117.7, 'K032': 131.4, 'K033': 81.9, 'K034': 97.5, 'K035': 93.6, 'K036': 100.1, 'K037': 58.7, 'K038': 142.8, 'K039': 64.8, 'K040': 159.7, 'K041': 71.3, 'K042': 145.3, 'K043': 74.7, 'K044': 115.2, 'K045': 133.9, 'K046': 126.0, 'K047': 123.2, 'K048': 84.9, 'K049': 146.9, 'K050': 98.9}
ROSTER = {'VE4H': 0.561, 'XC0Y': 0.541, 'YW1W': 0.536, 'UA9J': 0.519, 'FO6W': 0.504, 'OY0D': 0.501, 'TC6O': 0.494, 'UK4Z': 0.494, 'LG9T': 0.492, 'GN9K': 0.457, 'VS9Y': 0.446, 'GW3U': 0.435}
# >>> CONSTANTS

GRID = np.arange(-40.0, 26.0)          # candidate edges in bps of fair; negative = through fair (we pay the customer)


class Dealer:
    def __init__(self, horizon=4, alpha_scale=1.0, prior_strength=600.0, new_prior_strength=40.0,
                 skew_bps=6.0, flow_bonus_bps=6.0, order_bonus=6.0, loss_frac=0.35, boost_max=20.0, bonus_budget=5.0,
                 cap_frac=0.95,
                 accept_lo=3.0, accept_hi=25.0, rival_prior=20.0, forget=0.995, end_intervals=4, default_vol_bps=105.0,
                 book=True, book_gamma=1.5, book_stop=2, fit_passes=3, fit_bps=2.5,
                 gate_from=15, gate_t0=1.0, gate_w=1.5,
                 fade=False, fade_margin_bps=5.0, fade_k=0.5, fade_min=2, fade_until=2,
                 bk_from=None, bk_t0=0.0, bk_w=1.0, bk_floor=0.4,
                 limit_mode="worst", exp_mult=1.0, mr_frac=0.9):
        # limits: "worst" = every quote out may fill (Sayeed's original). "expected" = against the INTERVAL limit each
        # quote counts its estimated fill probability x exp_mult (an unlucky interval may overflow, pays ~100 bps per unit
        # once and is repaired); against max_risk the worst case (every quote fills) must stay inside mr_frac x max_risk,
        # so a halt is never at risk. The last end_intervals stay worst-case against the session limits.
        self.limit_mode, self.exp_mult, self.mr_frac = limit_mode, exp_mult, mr_frac
        self.fade_on = fade                    # Kalp: fade other dealers' impact on every price update (hedge())
        self.fade_margin = fade_margin_bps * 1e-4
        self.fade_k, self.fade_min, self.fade_until = fade_k, fade_min, fade_until
        self.bk_from, self.bk_t0, self.bk_w, self.bk_floor = bk_from, bk_t0, bk_w, bk_floor   # Kalp: book controller
        self.bk_pending = []; self.bk_sum = 0.0; self.bk_var = 0.0; self.book_scale = 1.0; self.k0 = None
        self.batch_src = []                    # source of each trade batch not yet acknowledged (acks come in order)
        self.t_open = None
        self._gc = None
        try:                                   # no collector pauses between a market and our book: collect per interval
            import gc
            gc.disable()
            self._gc = gc
        except Exception:
            self._gc = None
        self.gate_from, self.gate_t0, self.gate_w = gate_from, gate_t0, gate_w   # signal gate (see _new_interval)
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
        self.quoted_k = None; self.max_breaches = 10
        self.ready = False
        self.failed = 0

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
        self.q_up = np.zeros(n); self.q_dn = np.zeros(n)            # quotes that may have filled at the last match
        self.M_now = np.zeros(len(self.legs))
        big = 1e12
        self.ilong = col("interval_max_long", big); self.ishort = col("interval_max_short", big)
        self.slong = np.minimum(col("max_long", big), self.ilong); self.sshort = np.minimum(col("max_short", big), self.ishort)
        self.mr = col("max_risk", big)
        self.q_upw = np.zeros(n); self.q_dnw = np.zeros(n)          # worst case of the quotes out (expected mode)
        groups = market.get("groups") or market.get("risk_groups") or []
        self.g_of = [[] for _ in range(n)]         # product -> [(group number, weight)]
        self.g_members = []
        g_il, g_sl, g_mr = [], [], []
        for g, grp in enumerate(groups):
            members = [(self.idx[p], float(w)) for p, w in grp["weights"].items() if p in self.idx]
            self.g_members.append(members)
            for i, w in members:
                self.g_of[i].append((g, w))
            g_il.append(float(grp.get("interval_limit", big))); g_sl.append(float(grp.get("limit", big)))
            g_mr.append(float(grp.get("max_risk", big) or big))
        self.g_mr = np.array(g_mr)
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

    def _cap(self, portfolio):
        """cap_frac, 5 % tighter per max-risk breach from the 3rd (Kalp's final; identical without breaches)."""
        try:
            nb = int(portfolio.get("breach_count", portfolio.get("breaches", 0)) or 0)
        except Exception:
            nb = 0
        return self.cap_frac * max(0.6, 1.0 - 0.05 * max(nb - 2, 0))

    # ----------------------------------------------------------------------------------------------------------
    # 1. fair value
    # ----------------------------------------------------------------------------------------------------------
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
            src = self.batch_src.pop(0) if self.batch_src else None
            for ex in (ack or {}).get("executions") or []:
                i = self.idx.get(ex.get("product_id"))
                if i is None:
                    continue
                q = float(ex.get("quantity", 0.0))
                s = 1.0 if ex.get("side") == "BUY" else -1.0
                if src == "book" and self.bk_from is not None and self.k is not None:
                    pr = ex.get("price") or ex.get("avg_price") or ex.get("price_after")
                    pr = float(pr) if pr else float(self.screen[i])
                    self.bk_pending.append((self.k + self.h, i, s * q, pr, self.fee[i] * pr * q))
                before, after = ex.get("price_before"), ex.get("price_after")
                if before and after:                   # live fills say exactly where we left the price
                    self.I[i] += math.log(float(after) / float(before))
                else:
                    self.I[i] += s * q / self.liq[i]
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
        q_upw, q_dnw = self.q_upw.copy(), self.q_dnw.copy()  # ... their worst case (= the above unless limit_mode expected)
        fair = self._tick(market)                     # reads this interval's RFQs into the signal
        self.book_k = k
        self.infl_up[:] = 0.0; self.infl_dn[:] = 0.0  # whatever was not confirmed by now was rejected
        self.batch_src = []
        left = None if self.n_intervals is None else self.n_intervals - k
        if left is not None and left < self.book_stop:
            return []
        if int(portfolio.get("breach_count", portfolio.get("breaches", 0)) or 0) >= self.max_breaches - 2:
            return []
        S = self.screen
        # log gain we expect from one unit bought at the screen: the move still to come + any gap to fair
        edge = self.beta @ self.M_now + np.log(fair / S)
        sgn = np.sign(edge)
        net = np.abs(edge) - self.fee                 # ... after the fee
        # lot i costs i/k more than the first: the n-th lot stops paying at n = k x net
        size = np.floor(self.liq * net / self.book_gamma * self.book_scale)
        want = np.nonzero(size >= 1)[0]
        if not len(want):
            return []
        pos = self._pos(portfolio)
        closing = left is not None and left < self.end_intervals
        llong, lshort = (self.slong, self.sshort) if closing else (self.ilong, self.ishort)
        glim = self.g_slim if closing else self.g_ilim
        cap = self._cap(portfolio)
        # this portfolio does not include the last match yet: assume every quote we had out filled (worst case)
        up, dn = pos + q_up, pos - q_dn
        gup, gdn = self._gsum(up, dn)
        exp_mode = self.limit_mode == "expected" and not closing
        if exp_mode:                                  # max_risk tier: every quote of last interval filled
            uw, dw = pos + q_upw, pos - q_dnw
            guw, gdw = self._gsum(uw, dw)
            mrc = self.mr_frac
            uw = uw.tolist(); dw = dw.tolist(); guw = guw.tolist(); gdw = gdw.tolist()
            mrl = self.mr.tolist(); gmrl = self.g_mr.tolist()
        profit = size * net - size ** 2 / (2 * self.liq)
        # the sequential pass on Python floats (the same IEEE arithmetic as numpy scalars, several times cheaper)
        up = up.tolist(); dn = dn.tolist(); gup = gup.tolist(); gdn = gdn.tolist()
        capL = (cap * llong).tolist(); capS = (cap * lshort).tolist(); capG = (cap * glim).tolist()
        sgl = sgn.tolist(); netl = net.tolist(); sizel = size.tolist(); Sl = S.tolist()
        g_of = self.g_of; ids = self.ids; infl_up = self.infl_up; infl_dn = self.infl_dn
        trades = []
        for i in want[np.argsort(-(profit * S)[want])].tolist():
            s = sgl[i]
            room = capL[i] - up[i] if s > 0 else capS[i] + dn[i]
            for g, w in g_of[i]:
                if w * s > 0:
                    room = min(room, (capG[g] - gup[g]) / abs(w))
                else:
                    room = min(room, (capG[g] + gdn[g]) / abs(w))
            if exp_mode:
                room = min(room, mrc * mrl[i] - uw[i] if s > 0 else mrc * mrl[i] + dw[i])
                for g, w in g_of[i]:
                    if w * s > 0:
                        room = min(room, (mrc * gmrl[g] - guw[g]) / abs(w))
                    else:
                        room = min(room, (mrc * gmrl[g] + gdw[g]) / abs(w))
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
            if exp_mode:
                if s > 0:
                    uw[i] += nlot
                else:
                    dw[i] -= nlot
                for g, w in g_of[i]:
                    if w * s > 0:
                        guw[g] += abs(w) * nlot
                    else:
                        gdw[g] -= abs(w) * nlot
            # never pay, on average, more than half-way to break-even (someone else may have moved the price first)
            limit = Sl[i] * math.exp(s * 0.5 * netl[i])
            trades.append({"product_id": ids[i], "side": "BUY" if s > 0 else "SELL", "quantity": nlot,
                           "limit_price": limit})
        if trades:
            self.batch_src.append("book")
        return [{"type": "trades", "trades": trades}] if trades else []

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
        self.fair_open[k] = fair
        # sensitivities: a 1% move of leg j moves product p by beta[p, j] %
        self.beta = self.W * fair[self.leg_idx][None, :] / fair[:, None]
        self.var_p = (self.beta ** 2) @ self.leg_var
        self.t_open = time.time()
        if self.k0 is None:
            self.k0 = k
        # book controller (Kalp): mark the book executions of `horizon` intervals ago against today's fair, net of fee
        if self.bk_pending:
            keep = []
            for item in self.bk_pending:
                if item[0] <= k:
                    _, i, sq, pr, fee = item
                    self.bk_sum += sq * (fair[i] - pr) - fee
                    self.bk_var += (sq * pr) ** 2 * float(self.var_p[i]) * self.h
                else:
                    keep.append(item)
            self.bk_pending = keep
        if self.bk_from is not None and k - self.k0 >= int(self.bk_from) and self.bk_var > 0:
            t = self.bk_sum / math.sqrt(self.bk_var)
            self.book_scale = min(1.0, max(float(self.bk_floor), (t - self.bk_t0) / max(self.bk_w, 1e-9)))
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
            self.gate_num += float(A_old @ np.log(self.L / L_old))
            self.gate_den += float((A_old ** 2) @ self.leg_var) * self.h
            self.gate_n += 1
        if self.gate_n >= self.gate_from and self.gate_den > 0:
            t = self.gate_num / math.sqrt(self.gate_den)
            self.gate = float(np.clip((t - self.gate_t0) / self.gate_w, 0.0, 1.0))
        M *= self.gate; M_now *= self.gate
        self.M = M; self.M_now = M_now
        self.q_up = np.zeros(len(self.ids)); self.q_dn = np.zeros(len(self.ids))
        self.q_upw, self.q_dnw = self.q_up, self.q_dn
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
            allowed = self.gate * (self.bonus_budget * k + self.loss_frac * max(0.0, float(pnl)))
            if -self.flow_pnl < allowed:
                self.lam = min(self.boost_max, max(self.lam, 0.05) * 1.15)
            else:
                self.lam *= 0.7
        bonus = self.lam * (self.flow_bonus_bps + self.order_bonus / notional * 1e4)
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
        cap = self._cap(portfolio)
        n = len(self.ids)
        exp_mode = self.limit_mode == "expected" and not closing
        if exp_mode:
            # fill probability of each quote at its chosen edge (the same model that priced it), x exp_mult (<= 1)
            pw = PW[np.arange(m), best]
            pf = np.minimum(1.0, pw * p_accept[best] * self.exp_mult).tolist()
            uw, dw = up.tolist(), dn.tolist()                         # worst case: every quote fills
            guw, gdw = gup.tolist(), gdn.tolist()
            mrc = self.mr_frac; mrl = self.mr.tolist(); gmrl = self.g_mr.tolist()
            q_upw = [0.0] * n; q_dnw = [0.0] * n
        # the sequential pass on Python floats (the same IEEE arithmetic as numpy scalars, several times cheaper)
        up = up.tolist(); dn = dn.tolist(); gup = gup.tolist(); gdn = gdn.tolist()
        capL = (cap * llong).tolist(); capS = (cap * lshort).tolist(); capG = (cap * glim).tolist()
        q_up = [0.0] * n; q_dn = [0.0] * n
        pil = pi.tolist(); dl = d.tolist(); expl = expected.tolist(); sdl = sd.tolist(); fl = f.tolist()
        g_of = self.g_of
        book = self.open.setdefault(self.k, {})
        out = {}
        acc = []                                                      # accepted RFQs, priced together below
        for j in np.argsort(-expected).tolist():
            o = orders[j]; i = pil[j]; dj = dl[j]
            ej = pf[j] * dj if exp_mode else dj                       # what the interval-limit check counts
            ok = expl[j] > 0
            if ok:
                if dj > 0:
                    ok = up[i] + ej <= capL[i] or up[i] + ej <= 0
                else:
                    ok = dn[i] + ej >= -capS[i] or dn[i] + ej >= 0
            if ok:
                for g, w in g_of[i]:
                    x = w * ej
                    if x > 0 and gup[g] + x > capG[g] and gup[g] + x > 0:
                        ok = False
                    elif x < 0 and gdn[g] + x < -capG[g] and gdn[g] + x < 0:
                        ok = False
            if ok and exp_mode:                                       # worst case against max_risk: never a breach
                if dj > 0:
                    ok = uw[i] + dj <= mrc * mrl[i] or uw[i] + dj <= 0
                else:
                    ok = dw[i] + dj >= -mrc * mrl[i] or dw[i] + dj >= 0
                if ok:
                    for g, w in g_of[i]:
                        x = w * dj
                        if x > 0 and guw[g] + x > mrc * gmrl[g] and guw[g] + x > 0:
                            ok = False
                        elif x < 0 and gdw[g] + x < -mrc * gmrl[g] and gdw[g] + x < 0:
                            ok = False
            if not ok:
                out[o["order_id"]] = None
                book[o["order_id"]] = [cs[j], i, sdl[j], fl[j], None, 0.0, 0.0]
                continue
            if dj > 0:
                up[i] += ej; q_up[i] += ej
            else:
                dn[i] += ej; q_dn[i] -= ej
            for g, w in g_of[i]:
                if w * ej > 0:
                    gup[g] += w * ej
                else:
                    gdn[g] += w * ej
            if exp_mode:
                if dj > 0:
                    uw[i] += dj; q_upw[i] += dj
                else:
                    dw[i] += dj; q_dnw[i] -= dj
                for g, w in g_of[i]:
                    if w * dj > 0:
                        guw[g] += w * dj
                    else:
                        gdw[g] += w * dj
            out[o["order_id"]] = None                                 # keeps the key order; the price is set below
            acc.append(j)
        if acc:
            aj = np.array(acc)
            ia = pi[aj]
            pxs = round_quotes(f[aj] * (1 + sd[aj] * edge[aj] / 1e4), self.tick[ia], self.tnum[ia], self.tden[ia],
                               sd[aj] > 0)
            al = alpha.tolist(); nl = notional.tolist()
            for r, j in enumerate(acc):
                px = pxs[r]; oid = orders[j]["order_id"]
                out[oid] = px
                book[oid] = [cs[j], pil[j], sdl[j], fl[j], sdl[j] * (px / fl[j] - 1) * 1e4, al[j], nl[j]]
        self.q_up, self.q_dn = np.array(q_up), np.array(q_dn)    # the next on_market() runs before we learn which filled
        if exp_mode:
            self.q_upw, self.q_dnw = np.array(q_upw), np.array(q_dnw)
        else:
            self.q_upw, self.q_dnw = self.q_up, self.q_dn
        return out

    # ----------------------------------------------------------------------------------------------------------
    # exchange: stage 1 only trades to get inside the END-of-session limits (they are half the interval limits)
    # ----------------------------------------------------------------------------------------------------------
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
            if not closing and (left is None or left >= self.end_intervals):
                rep = self._repair(portfolio)          # Kalp: back inside the interval limits at once, not at the end
                if rep:
                    self.batch_src.append("hedge")
                    return rep
                if self.fade_on and (left is None or left > self.fade_until):
                    out = self._fade(market, portfolio)
                    if out:
                        self.batch_src.append("fade")
                    return out
                return []
            pos = self._pos(portfolio)
            want = np.clip(pos, -self.cap_frac * self.sshort, self.cap_frac * self.slong)
            want = np.trunc(want)
            for g, mem in enumerate(self.g_members):          # group still over its limit: shrink its biggest member
                for _ in range(8):
                    gp = sum(w * want[i] for i, w in mem)
                    over = abs(gp) - self.cap_frac * self.g_slim[g]
                    if over <= 0:
                        break
                    i, w = max(mem, key=lambda iw: iw[1] * want[iw[0]] * np.sign(gp))
                    if w * want[i] * np.sign(gp) <= 0:
                        break
                    cut = min(abs(want[i]), math.ceil(over / abs(w)))
                    want[i] -= np.sign(want[i]) * cut
            step = pos - want
            if not closing:
                step = np.sign(step) * np.ceil(np.abs(step) / 3)      # spread the cut over a few updates: less impact
            out = [(self.ids[i], "SELL" if step[i] > 0 else "BUY", int(abs(step[i]))) for i in np.nonzero(step)[0]]
            if out:
                self.batch_src.append("hedge")
            return out
        except Exception:
            self.failed += 1; self.last_error = traceback.format_exc()
            return []

    def _repair(self, portfolio, frac=0.99):
        """Kalp's final: a position (or group) beyond frac x its INTERVAL limit is traded back at once. Normal trading
        never gets there (quotes and book assume the worst case inside cap_frac), so this only fires after something
        unexpected (a fill we did not expect, a lost ack, a reconnect); otherwise the excess would pay the penalty at
        every checkpoint until the end-of-session cut."""
        pos = self._pos(portfolio)
        hi = frac * self.ilong; lo = -frac * self.ishort
        if not ((pos > hi) | (pos < lo)).any():          # fast path (every normal call): nothing beyond a limit
            if not len(self.g_members):
                return []
            gp, _ = self._gsum(pos, pos)                 # sum of w x pos over each group, members in order
            if not (np.abs(gp) - frac * self.g_ilim > 0).any():
                return []
        want = np.clip(pos, lo, hi)
        want = np.where(want != pos, np.trunc(want), pos)
        for g, mem in enumerate(self.g_members):
            for _ in range(8):
                gp = sum(w * want[i] for i, w in mem)
                over = abs(gp) - frac * self.g_ilim[g]
                if over <= 0:
                    break
                i, w = max(mem, key=lambda iw: iw[1] * want[iw[0]] * np.sign(gp))
                if w * want[i] * np.sign(gp) <= 0:
                    break
                cut = min(abs(want[i]), math.ceil(over / abs(w)))
                want[i] -= np.sign(want[i]) * cut
        step = pos - want
        return [(self.ids[i], "SELL" if step[i] > 0 else "BUY", int(abs(step[i]))) for i in np.nonzero(np.abs(step) >= 1)[0]]

    # ----------------------------------------------------------------------------------------------------------
    # Kalp's fade: other dealers' impact pushes a screen away from fair and then decays; trade against it
    # ----------------------------------------------------------------------------------------------------------
    def _row(self, market):
        """Row (0..9) inside the interval: wall clock live, price versions in the simulator."""
        if market.get("closes_at") is not None and self.t_open is not None:
            try:
                secs = float(market.get("interval_seconds") or 5.0)
            except Exception:
                secs = 5.0
            return min(max((time.time() - self.t_open) / secs * 10.0, 0.0), 9.0)
        try:
            return min(max((int(market.get("price_version")) - int(self.ver_open)) * self.ticks_per_version, 0.0), 9.0)
        except Exception:
            return 5.0

    def _fade(self, market, portfolio):
        if int(portfolio.get("breach_count", portfolio.get("breaches", 0)) or 0) >= self.max_breaches - 2:
            return []
        fair = self._fair(market)                       # refit on this price update
        S = self.screen
        gap = np.log(S / fair)                          # our impact + everyone else's
        oth = gap - self.I                              # the part other dealers caused (never fade our own)
        r = self._row(market) / 10.0
        mpf = self.beta @ (self.M_now + r * (self.M - self.M_now))      # expected move still to come from now
        thr = self.fee + self.fade_margin
        sell = np.maximum(0.0, np.minimum(gap - mpf - thr, oth))
        buy = np.maximum(0.0, np.minimum(mpf - gap - thr, -oth))
        amt = sell - buy
        q = np.floor(self.fade_k * self.liq * np.abs(amt))
        cand = np.nonzero(q >= self.fade_min)[0]
        if not len(cand):
            return []
        pos = np.zeros(len(self.ids))
        for p, v in (portfolio.get("positions") or {}).items():
            if p in self.idx:
                pos[self.idx[p]] = float(v)
        cap = self._cap(portfolio)
        # worst case: every quote we have out fills at the match, every trade in flight fills
        up = pos + self.q_up + self.infl_up; dn = pos - self.q_dn - self.infl_dn
        gup = np.array([sum(w * up[i] if w > 0 else w * dn[i] for i, w in mem) for mem in self.g_members])
        gdn = np.array([sum(w * dn[i] if w > 0 else w * up[i] for i, w in mem) for mem in self.g_members])
        trades = []
        for i in cand[np.argsort(-(q * S)[cand])]:
            s = -1.0 if amt[i] > 0 else 1.0
            room = cap * self.ilong[i] - up[i] if s > 0 else cap * self.ishort[i] + dn[i]
            for g, w in self.g_of[i]:
                if w * s > 0:
                    room = min(room, (cap * self.g_ilim[g] - gup[g]) / abs(w))
                else:
                    room = min(room, (cap * self.g_ilim[g] + gdn[g]) / abs(w))
            nlot = int(min(q[i], math.floor(room)))
            if nlot < self.fade_min:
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
            limit = float(fair[i] * math.exp(mpf[i] - s * thr[i]))   # buy below / sell above fair x e^(move -+ threshold)
            trades.append((self.ids[i], "BUY" if s > 0 else "SELL", nlot, limit))   # hedge() format of Kalp's final
        return trades
