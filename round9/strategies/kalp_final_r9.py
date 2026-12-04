# kalp_final_r9: built by round9/strategies/make_finals.py from kalp_obh_r9.py (own_base + harsh_r9 options). Edit the generator.
"""Round 9 dealer, team 3089.

1. FAIR    50 leg prices fitted robustly to all 300 screens (settlement formulas). What a screen shows beyond its fair is
           dealers' impact X, tracked per product with its half-life. Between two price ticks the fair cannot move.
2. SIGNAL  a customer is right with probability x about the sign of its product's fair move over H intervals. For an RFQ whose
           product has already moved by X0, with Y ~ N(0, sY^2) still to come: P(s | X0) = 1/2 + s d (Phi(X0 / sY) - 1/2), d = 2x - 1,
           E[Y | s, X0] = s d sY phi(X0 / sY) / P(s | X0). Spread over the legs, summed over the RFQs of the last H intervals.
3. EXCHANGE  one rule at every moment: gain of one unit = expected move - impact on the screen - charge for using the limit.
           Trade what beats fee + margin, in small slices: some at the open, the rest through the interval.
4. QUOTES  the best rival edge is modelled online as a smooth function of order size, customer class and our signal, with an
           empirical residual distribution; the quote maximises (edge + move + relief + points) x P(win) x P(accepted).
5. LIMITS  everything in flight counts at its worst case against the interval limits of products and groups.
"""
import math
import os
from itertools import repeat
import time
import traceback

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_v] = "1"

import numpy as np  # noqa: E402

try:
    from rfq.sdk import risk_groups, round_quote
except Exception:  # pragma: no cover
    risk_groups = None

    def round_quote(price, tick, side):
        n = math.ceil(price / tick - 1e-9) if side == "BUY" else math.floor(price / tick + 1e-9)
        return round(n * tick, 10)

# <<< CONSTANTS
RULES = {'T051': {'T006': 2.0}, 'T052': {'T028': 3.0}, 'T053': {'T005': 0.5, 'T051': 1.5, 'T052': 2.0, 'T050': 1.5}, 'T054': {'T053': 2.0, 'T024': 2.0}, 'T055': {'T002': 1.5}, 'T056': {'T055': 1.5, 'T038': 1.0, 'T008': 1.0, 'T054': 1.5, 'T002': 1.0}, 'T057': {'T003': 0.5, 'T036': 0.5, 'T017': 1.5, 'T033': 0.5}, 'T058': {'T035': 2.0}, 'T059': {'T001': 2.0, 'T028': 1.0, 'T056': 0.25}, 'T060': {'T048': 0.5, 'T001': 2.0, 'T022': 0.25, 'T023': 2.0}, 'T061': {'T052': 0.5, 'T017': 1.5, 'T057': 1.5, 'T045': 0.25}, 'T062': {'T015': 0.25, 'T043': 2.0, 'T014': 2.0, 'T027': 2.0, 'T059': 0.25}, 'T063': {'T004': 1.5}, 'T064': {'T061': 2.0}, 'T065': {'T015': 0.25, 'T033': 1.0}, 'T066': {'T055': 1.5}, 'T067': {'T064': 2.0, 'T036': 2.0, 'T042': 1.5, 'T055': 2.0, 'T026': 0.25}, 'T068': {'T023': 1.5}, 'T069': {'T064': 0.5, 'T037': 1.0, 'T029': 1.5, 'T043': 0.25}, 'T070': {'T048': 2.0, 'T030': 0.5}, 'T071': {'T023': 2.0, 'T002': 0.25}, 'T072': {'T029': 0.25, 'T031': 0.5, 'T064': 2.0, 'T003': 0.25, 'T034': 1.5}, 'T073': {'T035': 0.5, 'T008': 0.5, 'T060': 2.0, 'T045': 0.25, 'T054': 0.25}, 'T074': {'T026': 0.5, 'T069': 1.0}, 'T075': {'T002': 0.25, 'T045': 0.25, 'T071': 1.5, 'T047': 1.0, 'T020': 0.25}, 'T076': {'T021': 3.0}, 'T077': {'T020': 1.5, 'T007': 2.0, 'T061': 2.0}, 'T078': {'T051': 1.0, 'T018': 0.5, 'T052': 2.0}, 'T079': {'T041': 1.5, 'T001': 1.5, 'T037': 1.5, 'T011': 1.0}, 'T080': {'T051': 1.0, 'T027': 1.5}, 'T081': {'T062': 2.0, 'T074': 0.5, 'T028': 1.0, 'T023': 0.25}, 'T082': {'T048': 2.0, 'T046': 0.25, 'T063': 2.0, 'T062': 1.5}, 'T083': {'T071': 0.5}, 'T084': {'T050': 1.5, 'T076': 1.0, 'T009': 2.0, 'T034': 2.0, 'T061': 1.0}, 'T085': {'T029': 1.0, 'T028': 0.25}, 'T086': {'T039': 1.0, 'T073': 1.5, 'T060': 1.0}, 'T087': {'T006': 1.0, 'T010': 2.0}, 'T088': {'T081': 2.0, 'T030': 0.5, 'T051': 1.0, 'T007': 0.5, 'T073': 2.0}, 'T089': {'T002': 0.25, 'T027': 1.0, 'T010': 0.25}, 'T090': {'T037': 2.0}, 'T091': {'T071': 1.5}, 'T092': {'T039': 2.0, 'T050': 1.0, 'T006': 1.0, 'T057': 1.0}, 'T093': {'T039': 1.5, 'T073': 2.0, 'T084': 2.0, 'T064': 0.25}, 'T094': {'T037': 0.5}, 'T095': {'T010': 1.0, 'T044': 1.5, 'T035': 2.0, 'T018': 2.0}, 'T096': {'T034': 2.0, 'T035': 1.5, 'T021': 0.25, 'T044': 0.5}, 'T097': {'T005': 1.0, 'T039': 0.5, 'T095': 2.0, 'T065': 1.0, 'T009': 1.0}, 'T098': {'T020': 1.0, 'T025': 1.0, 'T011': 1.0}, 'T099': {'T015': 0.5}, 'T100': {'T026': 0.25, 'T087': 1.0}, 'T101': {'T071': 0.5}, 'T102': {'T041': 0.25, 'T020': 1.0, 'T002': 1.5}, 'T103': {'T019': 1.5, 'T085': 1.5, 'T030': 0.5, 'T002': 2.0, 'T029': 1.0}, 'T104': {'T025': 0.25, 'T044': 1.5}, 'T105': {'T020': 0.5, 'T009': 0.5, 'T049': 1.5, 'T014': 1.5}, 'T106': {'T029': 1.0, 'T022': 1.5}, 'T107': {'T046': 0.5, 'T005': 1.0, 'T028': 0.25, 'T063': 2.0, 'T019': 2.0}, 'T108': {'T052': 2.0}, 'T109': {'T035': 1.5}, 'T110': {'T100': 3.0}, 'T111': {'T031': 0.5}, 'T112': {'T012': 1.0, 'T040': 2.0, 'T027': 0.5, 'T022': 1.0, 'T032': 2.0}, 'T113': {'T025': 2.0}, 'T114': {'T035': 0.25, 'T012': 2.0, 'T003': 0.5, 'T027': 2.0, 'T049': 1.5}, 'T115': {'T051': 2.0, 'T068': 0.5, 'T028': 1.0}, 'T116': {'T060': 3.0}, 'T117': {'T058': 0.5, 'T033': 1.0, 'T007': 1.0}, 'T118': {'T075': 0.5}, 'T119': {'T012': 1.5}, 'T120': {'T017': 0.5}, 'T121': {'T113': 0.5, 'T026': 1.5, 'T096': 0.25, 'T006': 0.25}, 'T122': {'T062': 0.25, 'T031': 1.5}, 'T123': {'T065': 1.5, 'T039': 0.5, 'T041': 1.0, 'T022': 0.5}, 'T124': {'T050': 1.0, 'T030': 2.0, 'T056': 1.5, 'T027': 2.0}, 'T125': {'T111': 1.5, 'T011': 2.0}, 'T126': {'T120': 0.25, 'T038': 1.0, 'T108': 0.25}, 'T127': {'T013': 1.5, 'T032': 0.25, 'T114': 0.5}, 'T128': {'T031': 0.25, 'T067': 1.0, 'T010': 0.25, 'T032': 0.25, 'T003': 0.5}, 'T129': {'T002': 2.0}, 'T130': {'T014': 1.5}, 'T131': {'T040': 1.0, 'T046': 2.0, 'T006': 1.0, 'T052': 1.5, 'T013': 0.5}, 'T132': {'T020': 2.0, 'T004': 0.25, 'T023': 1.0}, 'T133': {'T103': 0.5}, 'T134': {'T007': 1.0, 'T010': 0.25, 'T001': 1.0}, 'T135': {'T011': 2.0}, 'T136': {'T064': 0.5, 'T030': 2.0}, 'T137': {'T039': 1.0, 'T030': 0.25, 'T042': 0.5}, 'T138': {'T133': 1.5, 'T066': 1.5}, 'T139': {'T033': 0.25, 'T024': 1.5, 'T108': 1.5}, 'T140': {'T023': 2.0, 'T122': 1.0, 'T033': 1.5, 'T008': 2.0}, 'T141': {'T092': 3.0}, 'T142': {'T051': 2.0, 'T046': 0.25, 'T039': 1.0, 'T009': 0.5, 'T133': 2.0}, 'T143': {'T018': 2.0, 'T028': 0.5, 'T024': 1.5, 'T039': 1.0, 'T098': 0.25}, 'T144': {'T005': 2.0, 'T022': 2.0}, 'T145': {'T129': 0.5, 'T046': 1.5}, 'T146': {'T018': 0.25, 'T017': 0.5, 'T010': 2.0, 'T034': 0.25, 'T040': 0.5}, 'T147': {'T021': 1.5, 'T036': 1.0, 'T033': 0.5}, 'T148': {'T003': 1.0, 'T042': 0.5, 'T026': 0.25, 'T050': 1.0, 'T045': 0.5}, 'T149': {'T038': 3.0}, 'T150': {'T043': 2.0}, 'T151': {'T032': 1.5, 'T014': 1.5, 'T011': 1.5}, 'T152': {'T008': 1.5}, 'T153': {'T033': 1.0, 'T010': 1.0, 'T132': 1.5, 'T128': 0.25, 'T119': 2.0}, 'T154': {'T008': 1.5, 'T017': 0.5, 'T066': 0.5, 'T051': 2.0}, 'T155': {'T021': 1.5, 'T023': 1.0, 'T013': 0.5, 'T035': 2.0, 'T006': 0.5}, 'T156': {'T002': 2.0, 'T023': 0.25}, 'T157': {'T028': 1.0, 'T020': 0.5}, 'T158': {'T008': 1.5, 'T032': 1.0}, 'T159': {'T102': 1.0, 'T031': 2.0}, 'T160': {'T039': 0.5, 'T121': 0.25, 'T010': 0.5, 'T009': 1.5}, 'T161': {'T049': 1.5, 'T007': 0.25, 'T002': 0.25, 'T021': 1.5}, 'T162': {'T001': 2.0, 'T029': 2.0, 'T140': 2.0, 'T153': 1.5, 'T006': 0.5}, 'T163': {'T132': 2.0, 'T024': 1.5, 'T136': 1.5, 'T121': 2.0}, 'T164': {'T023': 3.0}, 'T165': {'T006': 2.0}, 'T166': {'T007': 1.0, 'T046': 1.5, 'T019': 1.0}, 'T167': {'T006': 2.0, 'T005': 1.0}, 'T168': {'T044': 3.0}, 'T169': {'T143': 3.0}, 'T170': {'T072': 0.5, 'T015': 0.5, 'T123': 1.5}, 'T171': {'T155': 1.5}, 'T172': {'T035': 2.0}, 'T173': {'T040': 2.0, 'T004': 1.5, 'T015': 0.25}, 'T174': {'T042': 2.0, 'T126': 0.5, 'T039': 1.0}, 'T175': {'T111': 0.5}, 'T176': {'T074': 0.25, 'T013': 0.5, 'T071': 2.0}, 'T177': {'T009': 0.5}, 'T178': {'T116': 2.0, 'T049': 2.0, 'T045': 0.25}, 'T179': {'T019': 0.25, 'T146': 0.25, 'T042': 1.5, 'T013': 1.5, 'T097': 0.5}, 'T180': {'T002': 0.25, 'T160': 1.5, 'T001': 1.0, 'T019': 1.0, 'T033': 0.25}, 'T181': {'T006': 1.5, 'T041': 0.5}, 'T182': {'T179': 0.5}, 'T183': {'T020': 1.0, 'T085': 0.25, 'T029': 0.25, 'T021': 1.0, 'T169': 0.25}, 'T184': {'T017': 1.5, 'T152': 0.5, 'T094': 0.5, 'T006': 1.5}, 'T185': {'T088': 1.5, 'T018': 0.25, 'T035': 1.5, 'T049': 1.5, 'T131': 2.0}, 'T186': {'T008': 0.5, 'T016': 0.5}, 'T187': {'T031': 3.0}, 'T188': {'T106': 1.5, 'T142': 2.0}, 'T189': {'T041': 1.5, 'T146': 1.0, 'T038': 0.5}, 'T190': {'T023': 0.5}, 'T191': {'T006': 1.0, 'T167': 2.0, 'T125': 0.5}, 'T192': {'T034': 0.5}, 'T193': {'T005': 2.0, 'T002': 1.5, 'T009': 1.5, 'T035': 0.5, 'T012': 2.0}, 'T194': {'T037': 2.0, 'T028': 2.0, 'T010': 1.0}, 'T195': {'T103': 0.25, 'T010': 0.5, 'T146': 0.25, 'T002': 0.5, 'T006': 0.25}, 'T196': {'T020': 0.5, 'T006': 2.0, 'T021': 1.5}, 'T197': {'T172': 2.0, 'T057': 0.5, 'T056': 1.5, 'T006': 1.5}, 'T198': {'T035': 3.0}, 'T199': {'T173': 0.25, 'T026': 1.5}, 'T200': {'T020': 0.5, 'T043': 1.5, 'T041': 1.5, 'T194': 1.0, 'T054': 2.0}, 'T201': {'T124': 1.5, 'T014': 1.5, 'T026': 1.0, 'T045': 1.5}, 'T202': {'T191': 0.25, 'T091': 0.25}, 'T203': {'T022': 1.0, 'T054': 1.5, 'T002': 1.5}, 'T204': {'T119': 3.0}, 'T205': {'T194': 0.25, 'T037': 1.0, 'T011': 0.25}, 'T206': {'T001': 0.5}, 'T207': {'T010': 0.5, 'T034': 1.0}, 'T208': {'T046': 2.0, 'T033': 1.5, 'T162': 2.0, 'T007': 1.0, 'T035': 1.5}, 'T209': {'T023': 3.0}, 'T210': {'T034': 3.0}, 'T211': {'T008': 0.5}, 'T212': {'T038': 0.25, 'T106': 2.0, 'T084': 0.25}, 'T213': {'T186': 1.5, 'T195': 1.0}, 'T214': {'T014': 3.0}, 'T215': {'T044': 0.5}, 'T216': {'T020': 0.25, 'T035': 0.5, 'T033': 0.25, 'T135': 0.5}, 'T217': {'T042': 1.5, 'T193': 2.0}, 'T218': {'T026': 0.25, 'T195': 0.25, 'T033': 1.5, 'T089': 2.0}, 'T219': {'T042': 1.5, 'T025': 1.5}, 'T220': {'T044': 1.5, 'T034': 1.5, 'T001': 0.5}, 'T221': {'T022': 0.5, 'T175': 0.25}, 'T222': {'T134': 1.5, 'T050': 1.0, 'T128': 2.0}, 'T223': {'T098': 2.0}, 'T224': {'T049': 0.5}, 'T225': {'T005': 0.5}, 'T226': {'T027': 0.5}, 'T227': {'T002': 0.25, 'T026': 1.5}, 'T228': {'T003': 0.25, 'T042': 0.5, 'T005': 0.25, 'T092': 0.5}, 'T229': {'T006': 0.5, 'T020': 0.25, 'T034': 0.25, 'T153': 0.25, 'T050': 2.0}, 'T230': {'T026': 0.5, 'T018': 0.25, 'T071': 0.5, 'T019': 0.25, 'T002': 0.5}, 'T231': {'T203': 2.0}, 'T232': {'T003': 0.5, 'T147': 0.5, 'T001': 0.5, 'T124': 1.5, 'T196': 1.0}, 'T233': {'T015': 0.5}, 'T234': {'T226': 2.0}, 'T235': {'T021': 1.0, 'T015': 2.0, 'T045': 0.25, 'T020': 2.0}, 'T236': {'T006': 0.5, 'T043': 0.25, 'T035': 2.0, 'T009': 2.0, 'T187': 1.0}, 'T237': {'T028': 0.5}, 'T238': {'T029': 2.0, 'T049': 0.25, 'T017': 1.0}, 'T239': {'T232': 0.25, 'T027': 1.5, 'T025': 1.0, 'T011': 0.5}, 'T240': {'T091': 2.0}, 'T241': {'T030': 2.0, 'T237': 1.5, 'T025': 0.5, 'T041': 1.5}, 'T242': {'T219': 1.0, 'T038': 1.5, 'T071': 2.0, 'T127': 1.0}, 'T243': {'T005': 1.5, 'T123': 1.5, 'T033': 0.5, 'T041': 1.0}, 'T244': {'T005': 2.0}, 'T245': {'T042': 0.5, 'T185': 1.5, 'T077': 1.0, 'T026': 2.0}, 'T246': {'T218': 2.0, 'T030': 0.5}, 'T247': {'T034': 0.5}, 'T248': {'T002': 3.0}, 'T249': {'T025': 0.25, 'T243': 0.5, 'T021': 0.25, 'T019': 0.5}, 'T250': {'T196': 0.5, 'T032': 1.5}, 'T251': {'T095': 0.25, 'T142': 1.5, 'T032': 0.25, 'T024': 2.0}, 'T252': {'T029': 2.0, 'T001': 1.0, 'T012': 2.0}, 'T253': {'T041': 0.25, 'T194': 1.5, 'T024': 0.5, 'T015': 2.0, 'T169': 1.5}, 'T254': {'T028': 3.0}, 'T255': {'T176': 2.0, 'T019': 1.5}, 'T256': {'T027': 0.25, 'T045': 0.5, 'T048': 0.25, 'T023': 0.5}, 'T257': {'T121': 1.5}, 'T258': {'T030': 1.0, 'T070': 0.5}, 'T259': {'T159': 1.5}, 'T260': {'T044': 1.0, 'T036': 1.5, 'T037': 2.0, 'T007': 0.25}, 'T261': {'T183': 1.0, 'T030': 0.5, 'T014': 1.5, 'T010': 1.5, 'T017': 2.0}, 'T262': {'T016': 3.0}, 'T263': {'T235': 1.0, 'T007': 1.0}, 'T264': {'T033': 2.0, 'T016': 1.5}, 'T265': {'T129': 1.0, 'T023': 1.0}, 'T266': {'T011': 1.5, 'T029': 0.25, 'T018': 1.0, 'T033': 2.0, 'T028': 0.25}, 'T267': {'T154': 3.0}, 'T268': {'T038': 1.5, 'T035': 2.0}, 'T269': {'T015': 0.5, 'T045': 0.25, 'T162': 2.0, 'T035': 1.0}, 'T270': {'T044': 0.5}, 'T271': {'T018': 3.0}, 'T272': {'T027': 2.0}, 'T273': {'T022': 2.0, 'T012': 2.0, 'T031': 2.0, 'T045': 1.0}, 'T274': {'T037': 3.0}, 'T275': {'T205': 1.0, 'T067': 1.5, 'T125': 2.0}, 'T276': {'T038': 2.0, 'T032': 1.0, 'T016': 1.0}, 'T277': {'T045': 2.0}, 'T278': {'T020': 2.0, 'T047': 2.0, 'T011': 0.25, 'T049': 0.25, 'T004': 1.0}, 'T279': {'T025': 1.0, 'T268': 1.0}, 'T280': {'T035': 1.5}, 'T281': {'T063': 1.5}, 'T282': {'T020': 2.0, 'T022': 2.0, 'T031': 0.5, 'T003': 1.5}, 'T283': {'T003': 1.5, 'T011': 1.5, 'T045': 0.25}, 'T284': {'T035': 2.0}, 'T285': {'T226': 2.0}, 'T286': {'T047': 2.0, 'T015': 1.5, 'T023': 0.5, 'T085': 0.5}, 'T287': {'T047': 2.0, 'T060': 0.5}, 'T288': {'T021': 0.25, 'T003': 2.0, 'T027': 2.0, 'T050': 1.0}, 'T289': {'T037': 1.0, 'T002': 1.5, 'T003': 1.0, 'T040': 1.0}, 'T290': {'T030': 0.5, 'T244': 1.5, 'T048': 1.0, 'T038': 2.0}, 'T291': {'T090': 1.0, 'T023': 0.5, 'T015': 0.5, 'T259': 1.0, 'T006': 0.25}, 'T292': {'T044': 2.0, 'T104': 2.0, 'T222': 1.0, 'T049': 0.5, 'T242': 1.5}, 'T293': {'T021': 1.0, 'T014': 1.5, 'T029': 2.0, 'T041': 0.25}, 'T294': {'T030': 1.0, 'T036': 2.0}, 'T295': {'T044': 2.0, 'T057': 1.0, 'T020': 2.0, 'T041': 0.5, 'T046': 1.0}, 'T296': {'T049': 0.5, 'T006': 0.5}, 'T297': {'T290': 1.5}, 'T298': {'T005': 0.5, 'T014': 1.0, 'T049': 2.0, 'T050': 2.0, 'T021': 1.5}, 'T299': {'T142': 0.25, 'T078': 0.25, 'T028': 1.0, 'T001': 0.25, 'T044': 2.0}, 'T300': {'T215': 0.25, 'T098': 0.25, 'T209': 1.0}}
LEG_VOL = {'T001': 92.3, 'T002': 79.5, 'T003': 87.2, 'T004': 147.4, 'T005': 80.5, 'T006': 131.8, 'T007': 65.3, 'T008': 95.5, 'T009': 132.1, 'T010': 63.3, 'T011': 112.9, 'T012': 72.4, 'T013': 85.7, 'T014': 123.9, 'T015': 85.3, 'T016': 81.6, 'T017': 106.5, 'T018': 72.8, 'T019': 73.9, 'T020': 90.8, 'T021': 83.2, 'T022': 62.7, 'T023': 97.2, 'T024': 85.6, 'T025': 108.1, 'T026': 103.5, 'T027': 89.5, 'T028': 74.2, 'T029': 110.4, 'T030': 64.5, 'T031': 98.4, 'T032': 133.0, 'T033': 143.8, 'T034': 88.1, 'T035': 120.1, 'T036': 85.2, 'T037': 90.3, 'T038': 111.3, 'T039': 82.1, 'T040': 124.1, 'T041': 112.4, 'T042': 63.1, 'T043': 132.6, 'T044': 126.5, 'T045': 98.6, 'T046': 113.3, 'T047': 121.3, 'T048': 70.0, 'T049': 84.3, 'T050': 84.8}
ROSTER = {'CC8V': 0.548, 'DO1T': 0.5, 'FF1G': 0.5, 'GB1O': 0.4417, 'KW2X': 0.5, 'LZ1V': 0.5, 'MP8M': 0.4479, 'OA1C': 0.5, 'PB8O': 0.5, 'RF9R': 0.446, 'VR9J': 0.547, 'ZM0R': 0.5546}
# >>> CONSTANTS

LN2 = math.log(2.0)
PHI0 = 1.0 / math.sqrt(2.0 * math.pi)
Z = np.linspace(-3.0, 3.0, 49)            # candidate edges, in units of the rival spread around its centre
HB = np.linspace(-5.0, 5.0, 81)           # residual histogram bins


def phi(z):
    return PHI0 * np.exp(-0.5 * z * z)


def cdf(z):
    return 0.5 * (1.0 + np.tanh(0.851 * z))


class OwnDealer:
    def __init__(self, horizon=5, alpha_scale=1.0, known_n=500.0, neutral_n=4000.0, unknown_n=300.0,
                 # exchange
                 open_on=True, open_margin=4.0, open_eta=0.33, open_lots=60,
                 flow_on=True, slice_margin=5.0, slice_eta=0.25, slice_lots=6, slice_every=0.4, slice_from=0.3,
                 slice_until=4.7, x_fade=0.9, inv_bps=12.0, lim_frac=0.5, cap=0.985,
                 # customers
                 quote_on=True, q_alpha=1.3, relief_bps=8.0, v_order=5.0, v_flow=18.0, share=0.30, per_interval=40.0,
                 lam0=1.2, lam_max=2.0, lam_min=0.15, max_pay_bps=600.0, accept_lo=3.0, accept_hi=25.0, quote_every=0.2,
                 # fair
                 fit_s0=3.0, fit_x=0.10, fit_c=3.0, fit_iter=4,
                 # close
                 end_intervals=3, last_trade=1,
                 # options (off by default = own_base)
                 toxic_bps=25.0, ack_fix=True, chase_max_bps=80.0):
        # toxic_bps  no points bonus for an RFQ whose expected move against us is worse than this (bps): only its edge, move
        #            and inventory relief can make it worth quoting (live R8: 28 % of our notional was in RFQs worse than
        #            -30 bps, which cost -56 bps)
        # ack_fix    exchange orders in flight are released per batch (acks come back in the order batches were sent), not
        #            all at once by whichever ack arrives first; anything older than 1.5 s still lapses
        for k, v in list(locals().items()):
            if k != "self":
                setattr(self, k, v)
        self.pend = []                    # ack_fix: [time sent, [(product, signed lots), ...]] per batch, oldest first
        self.H = int(horizon)
        self.ready = False
        self.errors = 0
        self.last_error = None
        self.lam = float(lam0)
        self.cost = 0.0                   # what our customer fills are expected to have cost so far
        self.n_quotes = self.n_wins = self.n_slices = 0

    # ------------------------------------------------------------------ setup
    def _setup(self, market):
        sp = market["products"]
        self.ids = list(sp)
        self.n = n = len(self.ids)
        self.ix = {p: i for i, p in enumerate(self.ids)}
        rules = {p: r for p, r in RULES.items() if p in self.ix and all(q in self.ix for q in r)}
        legs = [p for p in self.ids if p not in rules]
        lc = {p: j for j, p in enumerate(legs)}
        self.nl = len(legs)
        memo = {}

        def expand(p):
            if p not in memo:
                row = np.zeros(len(legs))
                if p in rules:
                    for q, w in rules[p].items():
                        row = row + w * expand(q)
                else:
                    row[lc[p]] = 1.0
                memo[p] = row
            return memo[p]
        self.W = np.array([expand(p) for p in self.ids])
        self.li = np.array([self.ix[p] for p in legs])
        self.var = np.array([(LEG_VOL.get(p, 91.0) * 1e-4) ** 2 for p in legs])      # per interval

        def col(k, default):
            return np.array([float(default if sp[p].get(k) is None else sp[p][k]) for p in self.ids])
        big = 1e9
        self.tick = col("tick_size", 0.01)
        self.k = np.maximum(col("liquidity", 6000.0), 1.0)
        self.hl = np.maximum(col("impact_half_life", 12.0), 0.5)
        self.fee = col("fee_rate", 0.0002)
        self.iL, self.iS = col("interval_max_long", big), col("interval_max_short", big)
        self.sL, self.sS = np.minimum(col("max_long", big), self.iL), np.minimum(col("max_short", big), self.iS)
        self.lim = np.maximum(1.0, 0.5 * (self.iL + self.iS))
        groups = []
        try:
            groups = (risk_groups(market) if risk_groups else market.get("groups")) or []
        except Exception:
            groups = market.get("groups") or []
        self.gi, self.gs, self.g_of = [], [], [[] for _ in range(n)]
        G = []
        for g in groups:
            row = np.zeros(n)
            for p, w in g["weights"].items():
                if p in self.ix and w:
                    row[self.ix[p]] = float(w)
                    self.g_of[self.ix[p]].append((len(G), float(w)))
            G.append(row)
            il = g.get("interval_limit")
            sl = g.get("limit")
            self.gi.append(big if il is None else float(il))
            self.gs.append(min(self.gi[-1], big if sl is None else float(sl)))
        self.G = np.array(G) if G else np.zeros((0, n))
        self.Gp, self.Gn = np.maximum(self.G, 0.0), np.minimum(self.G, 0.0)
        self.gi, self.gs = np.array(self.gi), np.array(self.gs)
        rd = market.get("round") or {}
        self.n_int = rd.get("NUM_INTERVALS")
        self.settle = float(rd.get("SETTLE_DELAY_INTERVALS", 1) or 1)
        self.max_b = int(rd.get("MAX_BREACHES", 10) or 10)
        self.L = None
        self.X = np.zeros(n)
        self.y = None
        self.S = None
        self.ver = None
        self.t = None
        self.slot = None
        self.kint = None
        self.hist = {}                    # interval -> RFQs: (product index, side, customer index) and log fair at its open
        self.open_lf = {}
        self.open_L = {}
        self.pred = {}
        self.cust = {}
        self.gain_num = self.gain_den = 0.0
        self.gain = 1.0
        self.up_q, self.dn_q = np.zeros(n), np.zeros(n)          # our quotes, if all of them fill
        self.up_p, self.dn_p = np.zeros(n), np.zeros(n)          # exchange orders in flight
        self.t_p = 0.0
        self.t_slice = self.t_quote = 0.0
        self.quoted = None
        self.book_k = None
        self.live = {}
        self.live_k = None
        self.rec = {}
        self.rq = None
        self.batch = []
        # rival model: ridge regression with forgetting, centre ~ a size curve plus class, signal and tightness
        self.nf = 8
        self.th0 = np.array([1.0, 0.0, 0.0, 8.0, -8.0, -6.0, 0.0, 0.0])
        self.Pr = np.diag([60.0, 60.0, 0.3, 0.3, 0.3, 0.6, 0.3, 0.3])
        self.A = np.zeros((self.nf, self.nf))
        self.b = np.zeros(self.nf)
        self.th = self.th0.copy()
        self.spread = 1.0
        hz = phi(HB)
        self.hist_z = 60.0 * hz / hz.sum()
        self._surv()
        self.ready = True
        try:
            import gc
            gc.collect()
            gc.freeze()
        except Exception:
            pass

    def _surv(self):
        c = np.cumsum(self.hist_z)
        self.S_z = np.interp(Z, HB, 1.0 - (c - 0.5 * self.hist_z) / c[-1])

    # ------------------------------------------------------------------ 1. fair and impact
    def _prices(self, market):
        px = market["prices"]
        return np.fromiter(map(px.__getitem__, self.ids), dtype=float, count=self.n)

    def _update(self, market, new_interval=False):
        """Take a price version in: split what moved into fair (ticks) and impact."""
        ver = market.get("price_version")
        k = int(market.get("interval_id", 0))
        if self.y is not None and ver == self.ver and k == self.kver and not new_interval:
            return
        S = self._prices(market)
        if not np.all(S > 0):
            return
        y = np.log(S)
        now = time.time()
        isec = float(market.get("interval_seconds") or 5.0)
        ca = market.get("closes_at")
        self.frac = 0.0 if ca is None else min(1.0, max(0.0, 1.0 - (float(ca) - now) / isec))
        dt = 0.0 if self.t is None else max(0.0, min(30.0, now - self.t))
        if self.L is None:
            self.L = S[self.li].copy()
            self._fit(y, np.zeros(self.n), 1.0, 0)
        else:
            same = int(np.count_nonzero(S[self.li] == self.S[self.li]))
            first = ca is not None and self.frac < 0.09 and k == self.kver      # the first tick comes at 0.1 of the interval
            tick = new_interval or (same < 0.25 * self.nl and not first)
            if not tick:
                self.X += y - self.y              # the fair did not move: all of it is impact
            else:
                self._fit(y, self.X * np.exp(-LN2 * dt / self.hl), max(1.0, dt / 0.5), 1)
                self.t = now
        if self.t is None:
            self.t = now
        self.y, self.S, self.ver, self.kver = y, S, ver, k
        self.F = self.W @ self.L
        self.lF = np.log(self.F)

    def _fit(self, y, X, ticks, warm):
        """Legs from all screens: z = y - X - log(W L) = B dL + noise. Cauchy weights; screens that carry a lot of tracked
        impact start with less weight; a weak prior keeps each leg's move in line with its own volatility."""
        L = self.L
        for it in range(self.fit_iter if warm else 8):
            F = self.W @ L
            r = y - X - np.log(F)
            B = self.W * (L[None, :] / F[:, None])
            w = 1.0 / ((self.fit_s0 * 1e-4) ** 2 + (self.fit_x * X) ** 2)
            if it > 0:
                w = w / (1.0 + (r / (self.fit_c * 1e-4)) ** 2)
            M = (B * w[:, None]).T @ B
            M[np.diag_indices_from(M)] += (1.0 / (self.var * 0.1 * ticks * 9.0) if it == 0 and warm else 1e-6 * np.trace(M) / self.nl)
            step = np.linalg.solve(M, B.T @ (w * r))
            L = L * np.exp(np.clip(step, -0.2, 0.2))
        self.L = L
        self.X = y - np.log(self.W @ L)

    # ------------------------------------------------------------------ 2. signal
    def _acc(self, c):
        h, n = self.cust.get(c, (0.0, 0.0))
        x = ROSTER.get(c)
        if x is None:
            x, s = 0.5, self.unknown_n
        else:
            s = self.neutral_n if abs(x - 0.5) < 0.02 else self.known_n
        return (x * s + h) / (s + n)

    def _new_interval(self, market):
        k = int(market.get("interval_id", 0))
        self.kint = k
        F, L = self.F, self.L
        self.beta = self.W * (L[None, :] / F[:, None])
        self.vp = (self.beta ** 2) @ self.var
        self.open_lf[k] = self.lF.copy()
        self.open_L[k] = np.log(L)
        H = self.H
        old = self.hist.get(k - H)
        if old is not None and (k - H) in self.open_lf:
            pi, sd, cs = old
            hit = sd * (self.lF[pi] - self.open_lf[k - H][pi]) > 0
            for c, h in zip(cs, hit.tolist()):
                rec = self.cust.setdefault(c, [0.0, 0.0])
                rec[0] += h
                rec[1] += 1.0
            D = self.pred.get(k - H)
            if D is not None:                          # does the signal earn what it predicts this session?
                mv = np.log(L) - self.open_L[k - H]
                self.gain_num += float((D * mv / self.var).sum()) / H
                self.gain_den += float((D * D / self.var).sum()) / H
                w0 = 1.0 / 0.3 ** 2
                self.gain = min(1.2, max(0.2, (w0 + self.gain_num) / (w0 + self.gain_den)))
        orders = market.get("active_orders") or []
        if orders:
            pi = np.array([self.ix[o["product_id"]] for o in orders])
            sd = np.array([1.0 if o["side"] == "BUY" else -1.0 for o in orders])
            self.hist[k] = (pi, sd, [o["customer_id"] for o in orders])
        for d in (self.hist, self.open_lf, self.open_L, self.pred):
            for j in [j for j in d if j < k - H - 1]:
                del d[j]
        self.xs = {j: np.array([self._acc(c) for c in v[2]]) for j, v in self.hist.items() if j > k - H}
        self.pred[k] = self._legs(0.0, only=k)
        for j in [j for j in self.rec if j < k - 2]:
            del self.rec[j]
        self._learn()

    def _legs(self, elapsed, only=None):
        """Expected log move of every leg from now on (elapsed = share of the current interval gone, 1 = at the match)."""
        out = np.zeros(self.nl)
        k, H = self.kint, self.H
        left = 1e9 if self.n_int is None else max(0.0, self.n_int - k + 1 - elapsed + self.settle)
        for j, (pi, sd, _) in self.hist.items():
            if only is not None and j != only:
                continue
            rem = H - (k - j) - elapsed
            if rem <= 0.01 or j not in self.open_lf or j not in self.xs:
                continue
            d = self.alpha_scale * (2.0 * self.xs[j] - 1.0)
            vp = self.vp[pi]
            sY = np.sqrt(vp * rem)
            z = (self.lF[pi] - self.open_lf[j][pi]) / sY
            P = np.clip(0.5 + sd * d * (cdf(z) - 0.5), 0.2, 0.8)
            m = sd * d * sY * phi(z) / P
            if left < rem:
                m = m * (left / rem)
            out += self.beta[pi].T @ (m / vp)
        return out * self.var

    def _alpha(self, elapsed):
        return self.gain * (self.beta @ self._legs(elapsed))

    # ------------------------------------------------------------------ 5. limits
    def _pos(self, portfolio):
        P = portfolio.get("positions") or {}
        return np.fromiter(map(P.get, self.ids, repeat(0.0)), dtype=float, count=self.n)

    def _ending(self, market):
        return bool(market.get("closing")) or (self.n_int is not None and self.n_int - int(market.get("interval_id", 0)) < self.end_intervals)

    def _room(self, pos, ending, quotes=True):
        if self.ack_fix:
            now = time.time()
            del self.pend[:-50]                       # an ack that never came must not leave the queue growing
            self.up_p[:] = 0.0
            self.dn_p[:] = 0.0
            for t, items in self.pend:
                if now - t <= 1.5:
                    for i, q in items:
                        if q > 0:
                            self.up_p[i] += q
                        else:
                            self.dn_p[i] -= q
        elif time.time() - self.t_p > 1.5:
            self.up_p[:] = 0.0
            self.dn_p[:] = 0.0
        up, dn = pos + self.up_p, pos - self.dn_p
        if quotes:
            up, dn = up + self.up_q, dn - self.dn_q
        cL, cS, cG = (self.sL, self.sS, self.gs) if ending else (self.iL, self.iS, self.gi)
        gu = self.Gp @ up + self.Gn @ dn
        gd = self.Gp @ dn + self.Gn @ up
        return up.tolist(), dn.tolist(), gu.tolist(), gd.tolist(), (self.cap * cL).tolist(), (self.cap * cS).tolist(), (self.cap * cG).tolist()

    def _take(self, i, s, q, R, whole):
        """Units of side s (+1 buy) of product i that fit: at most q (all or nothing if `whole`); books them."""
        up, dn, gu, gd, cL, cS, cG = R
        room = cL[i] - up[i] if s > 0 else cS[i] + dn[i]
        for g, w in self.g_of[i]:
            a = abs(w)
            room = min(room, ((cG[g] - gu[g]) if w * s > 0 else (cG[g] + gd[g])) / a)
        if whole:
            # a fill that only reduces exposure is always fine
            if room < q and not (s * (dn[i] if s > 0 else up[i]) <= -q and all(
                    (gu[g] + abs(w) * q <= max(cG[g], 0.0)) if w * s > 0 else (gd[g] - abs(w) * q >= -max(cG[g], 0.0)) for g, w in self.g_of[i])):
                return 0
            n = q
        else:
            n = int(min(q, math.floor(room + 1e-9)))
            if n < 1:
                return 0
        if s > 0:
            up[i] += n
        else:
            dn[i] -= n
        for g, w in self.g_of[i]:
            if w * s > 0:
                gu[g] += abs(w) * n
            else:
                gd[g] -= abs(w) * n
        return n

    # ------------------------------------------------------------------ 3. exchange
    def _trades(self, market, portfolio, alpha, margin, eta, lots):
        pos = self._pos(portfolio)
        ending = self._ending(market)
        # impact against us counts in full; impact in our favour (fading the crowd) at x_fade: live R8 a push is mostly followed by
        # the fair, so a screen that looks mispriced against the crowd is only partly so
        ag = np.where(alpha * self.X >= 0, np.where(np.abs(alpha) >= np.abs(self.X), self.X, np.sign(self.X) * (np.abs(alpha) + self.x_fade * (np.abs(self.X) - np.abs(alpha)))), self.x_fade * self.X)
        edge = alpha - ag - self.inv_bps * 1e-4 * np.clip(pos / self.lim, -1.0, 1.0)
        net = np.abs(edge) - self.fee - margin * 1e-4
        if self.chase_max_bps is not None:     # do not follow a push already this large on the screen
            net = np.where(np.sign(edge) * self.X * 1e4 > self.chase_max_bps, -1.0, net)
        size = np.minimum(np.floor(eta * self.k * net), lots)
        want = np.nonzero(size >= 1)[0]
        if not len(want):
            return []
        R = self._room(pos, ending)
        sg = np.sign(edge)
        order = want[np.argsort(-(size * net * self.S)[want])]
        out = []
        for i in order.tolist():
            s = sg[i]
            n = self._take(i, s, int(size[i]), R, False)
            if n < 1:
                continue
            if s > 0:
                self.up_p[i] += n
            else:
                self.dn_p[i] += n
            out.append({"product_id": self.ids[i], "side": "BUY" if s > 0 else "SELL", "quantity": n,
                        "limit_price": float(self.S[i] * math.exp(s * self.lim_frac * net[i]))})
        if out:
            self.t_p = time.time()
            if self.ack_fix:
                self.pend.append([self.t_p, [(self.ix[o["product_id"]], o["quantity"] if o["side"] == "BUY" else -o["quantity"])
                                             for o in out]])
        return out

    def _stop(self, portfolio):
        return int(portfolio.get("breach_count", portfolio.get("breaches", 0)) or 0) >= self.max_b - 2

    def on_market(self, market, portfolio, exchange=None):
        try:
            if not self.ready:
                self._setup(market)
            k = int(market.get("interval_id", 0))
            new = k != self.kint
            self._update(market, new_interval=new)
            if not new or market.get("closing"):
                return []
            self._new_interval(market)
            self.up_p[:] = 0.0
            self.dn_p[:] = 0.0
            if not self.open_on or self._stop(portfolio) or (self.n_int is not None and self.n_int - k < self.last_trade):
                return []
            out = self._trades(market, portfolio, self._alpha(0.0), self.open_margin, self.open_eta, self.open_lots)
            self.up_q[:] = 0.0                       # last interval's quotes are settled by the time hedge() runs
            self.dn_q[:] = 0.0
            return [{"type": "trades", "trades": out}] if out else []
        except Exception:
            self._oops()
            return []

    def hedge(self, market, portfolio):
        try:
            if not self.ready:
                self._setup(market)
            k = int(market.get("interval_id", 0))
            self._update(market, new_interval=k != self.kint and not market.get("closing"))
            if k != self.kint and not market.get("closing"):
                self._new_interval(market)
            pos = self._pos(portfolio)
            ending = self._ending(market)
            fix = self._repair(pos, ending, bool(market.get("closing")))
            if fix:
                if self.ack_fix:
                    self.pend.append([time.time(), []])   # its ack must not release another batch
                return fix
            if not self.flow_on or market.get("closing") or self._stop(portfolio) or self.n_int is not None and self.n_int - k < self.last_trade:
                return []
            now = time.time()
            el = self.frac * float(market.get("interval_seconds") or 5.0)
            if now - self.t_slice < self.slice_every or not self.slice_from <= el <= self.slice_until:
                return []
            self.t_slice = now
            out = self._trades(market, portfolio, self._alpha(self.frac), self.slice_margin, self.slice_eta, self.slice_lots)
            self.n_slices += len(out)
            return out
        except Exception:
            self._oops()
            return []

    def _repair(self, pos, ending, closing):
        """Back inside the limits that count next: the interval limits, or the session limits at the end."""
        cL, cS, cG = (self.sL, self.sS, self.gs) if ending else (self.iL, self.iS, self.gi)
        want = np.clip(pos, -cS, cL)
        gp = self.G @ want
        for g in np.nonzero(np.abs(gp) > cG)[0].tolist():
            for _ in range(10):
                v = float(self.G[g] @ want)
                over = abs(v) - cG[g]
                if over <= 1e-9:
                    break
                part = self.G[g] * want * np.sign(v)
                i = int(part.argmax())
                if part[i] <= 0:
                    break
                want[i] -= np.sign(want[i]) * min(abs(want[i]), math.ceil(over / abs(self.G[g, i])))
        want = np.trunc(want)
        step = pos - want
        if not np.any(step):
            return []
        if ending and not closing:
            step = np.sign(step) * np.ceil(np.abs(step) / 3.0)        # spread the cut over a few updates
        return [(self.ids[i], "SELL" if step[i] > 0 else "BUY", int(abs(step[i]))) for i in np.nonzero(np.abs(step) >= 1)[0].tolist()]

    def on_ack(self, ack):
        try:
            a = ack or {}
            for x in a.get("executions") or ():            # our own impact is known exactly
                i = self.ix.get(x.get("product_id")) if self.ready else None
                b4, af = x.get("price_before"), x.get("price_after")
                if i is not None and b4 and af and self.y is not None:
                    v = math.log(float(af) / float(b4))
                    self.X[i] += v
                    self.y[i] += v
            if "executions" in a or (a.get("status") == "rejected" and a.get("code") not in ("STALE_QUOTE", "UNKNOWN_ORDER")):
                if self.ack_fix:
                    if self.pend:
                        self.pend.pop(0)
                else:
                    self.up_p[:] = 0.0
                    self.dn_p[:] = 0.0
        except Exception:
            self._oops()

    # ------------------------------------------------------------------ 4. customers
    def _features(self, notional, cls, a, tight):
        u = np.log(np.maximum(notional, 20.0))
        m0 = -np.exp(5.52 - 0.46 * (u - 4.6))                  # live R8: about -250 bps at 100, -80 at 1,200, -22 at 20,000
        v = (u - 7.3) / 2.0
        sm, du = (cls > 0).astype(float), (cls < 0).astype(float)
        return np.stack([m0, m0 * v, np.ones_like(u), sm, du, np.clip(a / 20.0, -4.0, 4.0), tight, v * 10.0], axis=1), 0.45 * np.abs(m0) + 8.0

    def _learn(self):
        """Last interval's results: winners' edges (exact) and, where we won, the rival's expected edge given it was worse."""
        if not self.batch:
            return
        rows = self.batch
        self.batch = []
        X = np.array([r[0] for r in rows])
        s0 = np.array([r[1] for r in rows])
        e = np.array([r[2] for r in rows])
        cens = np.array([r[3] for r in rows])
        sg = s0 * self.spread
        mu = X @ self.th
        z = (e - mu) / sg
        tail = np.maximum(1.0 - cdf(z), 0.02)
        e = np.where(cens, mu + sg * np.minimum(phi(z) / tail, 4.0), e)
        z = np.clip((e - mu) / sg, -4.0, 4.0)
        y = mu + z * sg
        w = np.where(cens, 0.4, 1.0) * (20.0 / s0) ** 2
        f = 0.985
        self.A = f * self.A + (X * w[:, None]).T @ X
        self.b = f * self.b + X.T @ (w * y)
        self.th = np.linalg.solve(self.A + self.Pr * 40.0, self.b + self.Pr @ self.th0 * 40.0)
        self.spread = float(np.clip(0.97 * self.spread + 0.03 * self.spread * np.mean(np.abs(z)) / 0.8, 0.4, 3.0))
        j = np.clip(np.rint((z - HB[0]) / (HB[1] - HB[0])).astype(int), 0, len(HB) - 1)
        self.hist_z = 0.99 * self.hist_z + np.bincount(j, weights=np.where(cens, 0.4, 1.0), minlength=len(HB))
        self._surv()

    def quote(self, orders, market, portfolio):
        try:
            return self._quote(orders, market, portfolio)
        except Exception:
            self._oops()
            return {}

    def _quote(self, orders, market, portfolio):
        if not self.ready:
            self._setup(market)
        k = int(market.get("interval_id", 0))
        self._update(market, new_interval=k != self.kint)
        if k != self.kint:
            self._new_interval(market)
        if not orders or not self.quote_on:
            return {}
        if self.live_k != k:
            self.live, self.live_k = {}, k
        if self._stop(portfolio):
            out = {o: None for o in self.live}
            self.live = {}
            return out
        if self.quoted != k:                              # this call comes before the last match's fills are known
            self.quoted = k
            self._ctrl(portfolio)
            return {}
        now = time.time()
        if now - self.t_quote < self.quote_every and self.frac < 0.85:
            return {}
        self.t_quote = now
        rq = self.rq
        if rq is None or rq[0] != k or rq[1] != len(orders):
            pi = np.array([self.ix[o["product_id"]] for o in orders])
            sd = np.array([1.0 if o["side"] == "BUY" else -1.0 for o in orders])
            qty = np.array([float(o["quantity"]) for o in orders])
            x = np.array([ROSTER.get(o["customer_id"], 0.5) for o in orders])
            cls = np.where(x > 0.52, 1, np.where(x < 0.48, -1, 0))
            rq = self.rq = (k, len(orders), pi, sd, qty, cls, [o["order_id"] for o in orders])
        _, m, pi, sd, qty, cls, oid = rq
        pos = self._pos(portfolio)
        f = self.F[pi]
        nt = qty * f
        d = -sd * qty
        alpha = -sd * self._alpha(1.0)[pi] * 1e4
        relief = -self.relief_bps * np.sign(d) * (pos[pi] + 0.5 * d) / self.lim[pi]
        bonus = self.lam * (self.v_flow + self.v_order / nt * 1e4)
        if self.toxic_bps is not None:
            bonus = np.where(alpha < -float(self.toxic_bps), 0.0, bonus)
        value = self.q_alpha * alpha + relief + bonus
        X, s0 = self._features(nt, cls, alpha, np.minimum(qty / self.lim[pi], 1.0))
        mu = X @ self.th
        sg = s0 * self.spread
        E = np.clip(mu[:, None] + sg[:, None] * Z[None, :], -self.max_pay_bps, self.accept_hi)
        zz = (E - mu[:, None]) / sg[:, None]
        pw = np.interp(zz.ravel(), Z, self.S_z).reshape(E.shape)
        pa = np.clip((self.accept_hi - E) / (self.accept_hi - self.accept_lo), 0.0, 1.0)
        sc = (E + value[:, None]) * pw * pa
        j = sc.argmax(1)
        ar = np.arange(m)
        best, e = sc[ar, j] * nt / 1e4, E[ar, j]
        order = np.argsort(-best)
        self.up_q[:] = 0.0
        self.dn_q[:] = 0.0
        R = self._room(pos, self._ending(market), quotes=False)
        new, rec = {}, {}
        for a in order.tolist():
            if best[a] <= 0.0:
                break
            i = int(pi[a])
            s = 1 if d[a] > 0 else -1
            if not self._take(i, s, float(qty[a]), R, True):
                continue
            if s > 0:
                self.up_q[i] += qty[a]
            else:
                self.dn_q[i] += qty[a]
            px = round_quote(float(f[a] * math.exp(sd[a] * e[a] * 1e-4)), float(self.tick[i]), "BUY" if sd[a] > 0 else "SELL")
            if px > 0:
                new[oid[a]] = px
                rec[oid[a]] = sd[a] * math.log(px / f[a]) * 1e4
        out = {o: p for o, p in new.items() if self.live.get(o) != p}
        for o in self.live:
            if o not in new:
                out[o] = None
        self.live = new
        self.rec[k] = {oid[a]: (float(sd[a]), float(f[a]), X[a], float(s0[a]), float(alpha[a]), float(nt[a]), rec.get(oid[a])) for a in range(m)}
        self.n_quotes += len(out)
        return out

    def _ctrl(self, portfolio):
        pnl = float(portfolio.get("pnl") or 0.0)
        profit = max(0.0, pnl + self.cost)
        if self.cost < self.share * profit + self.per_interval * self.kint:
            self.lam = min(self.lam_max, self.lam * 1.06)
        else:
            self.lam = max(self.lam_min, self.lam * 0.92)

    def on_customer_result(self, result):
        try:
            r = self.rec.get(int(result.get("interval_id", -1)))
            r = r.get(result.get("order_id")) if r else None
            if r is None:
                return
            sd, f, x, s0, alpha, nt, mine = r
            px = result.get("price")
            if result.get("traded") and mine is not None:
                self.n_wins += 1
                self.cost -= (mine + alpha) * nt / 1e4
                self.batch.append((x, s0, mine, True))
            elif result.get("status") == "filled" and px:
                self.batch.append((x, s0, max(-900.0, min(60.0, sd * math.log(float(px) / f) * 1e4)), False))
            else:
                self.batch.append((x, s0, self.accept_lo, True))
        except Exception:
            self._oops()

    def _oops(self):
        self.errors += 1
        self.last_error = traceback.format_exc()


# ---------------------------------------------------------------- options taken from harsh_r9
NB = np.array([300.0, 600.0, 1200.0, 2500.0, 5000.0, 10000.0, 20000.0])   # notional bucket edges
NK = len(NB) + 1
NBC = np.array([200.0, 425.0, 850.0, 1730.0, 3540.0, 7070.0, 14140.0, 30000.0])   # bucket centres
NF = NK + 3                               # features: bucket one-hot, alpha, smart, dumb
ZB = np.linspace(-3.5, 3.0, 53)


class Dealer(OwnDealer):
    def __init__(self, rank=False, buckets=False, room_share=False, book_cap=None, n_teams=23, round_points=2500.0,
                 pts_per_k=30.0, rank_on=True, rank_rel=0.05, rank_rel_k=0.5, rank_abs_o=20.0, rank_abs_v=2.0e5, warm=30,
                 v_order0=4.0, v_vol0=15.0, v_order_min=0.5, v_order_max=12.0, v_vol_min=2.0, v_vol_max=40.0, **kw):
        mine = {k: v for k, v in locals().items() if k not in ("self", "kw", "__class__")}
        super().__init__(**kw)
        for k, v in mine.items():
            setattr(self, k, v)
        self.brake, self.v_order, self.v_vol = 1.0, float(v_order0), float(v_vol0)
        self.me, self.t_cnt, self.t_ntl = None, {}, {}
        self.hist_z = None

    def _setup(self, market):
        super()._setup(market)
        if self.buckets:
            mu0 = -173.0 * (NBC / 220.0) ** -0.47
            self.s_b = 0.45 * np.abs(mu0) + 8.0                       # prior spread per bucket (bps)
            self.th0 = np.concatenate([mu0, [-6.0, 8.0, -8.0]])
            self.Pr = np.diag(np.concatenate([np.full(NK, 0.5), [0.6, 0.3, 0.3]])) * 40.0
            self.A, self.b = np.zeros((NF, NF)), np.zeros(NF)
            self.th = self.th0.copy()
            self.spread = np.ones(NK)
            hz = self.hist_z
            self.hist_z = np.tile(hz, (NK, 1))
            self._surv()

    def _surv(self):
        if not self.buckets or np.ndim(self.hist_z) == 1:
            return super()._surv()
        c = np.cumsum(self.hist_z, axis=1)
        tail = 1.0 - (c - 0.5 * self.hist_z) / c[:, -1:]
        self.S_z = np.array([np.interp(ZB, HB, tail[b]) for b in range(NK)])

    def _learn(self):
        return self._learn_b() if self.buckets else super()._learn()

    def _learn_b(self):
        """Last interval's results: winners' edges (exact) and, where we won or nobody did, the rival's expected edge given
        that it was worse (censored)."""
        if not self.batch:
            return
        rows = self.batch
        self.batch = []
        X = np.array([r[0] for r in rows])
        bk = np.array([r[1] for r in rows], dtype=int)
        e = np.array([r[2] for r in rows])
        cens = np.array([r[3] for r in rows])
        sg = self.s_b[bk] * self.spread[bk]
        mu = X @ self.th
        z = (e - mu) / sg
        tail = np.maximum(1.0 - cdf(z), 0.02)
        e = np.where(cens, mu + sg * np.minimum(phi(z) / tail, 4.0), e)
        z = np.clip((e - mu) / sg, -4.0, 4.0)
        y = mu + z * sg
        w = np.where(cens, 0.4, 1.0) * (20.0 / self.s_b[bk]) ** 2
        f = 0.985
        self.A = f * self.A + (X * w[:, None]).T @ X
        self.b = f * self.b + X.T @ (w * y)
        self.th = np.linalg.solve(self.A + self.Pr, self.b + self.Pr @ self.th0)
        wz = np.where(cens, 0.4, 1.0)
        for b in np.unique(bk).tolist():
            m = bk == b
            mz = float(np.average(np.abs(z[m]), weights=wz[m]))
            nb = float(wz[m].sum())
            a = min(0.3, 0.003 * nb)
            self.spread[b] = float(np.clip((1.0 - a) * self.spread[b] + a * self.spread[b] * mz / 0.8, 0.4, 3.0))
        j = np.clip(np.rint((z - HB[0]) / (HB[1] - HB[0])).astype(int), 0, len(HB) - 1)
        self.hist_z *= 0.99
        np.add.at(self.hist_z, (bk, j), wz)
        self._surv()

    def _marginal(self, c, others, rel, ab):
        """d(PS points share)/d(our total): smoothed expected rank among `others` (their projected totals)."""
        if not len(others):
            return 0.0
        o = np.asarray(others, dtype=float)
        sg = rel * np.maximum(o, c) + ab
        z = (o - c) / sg
        er = float(cdf(z).sum())
        dens = float((phi(z) / sg).sum())
        N = max(float(self.n_teams), len(o) + 1.0)
        return 2.0 * max(0.0, N - er) / (N * N) * dens

    def _rank_ctrl(self, portfolio):
        """Once per interval: the points value of one more fill and of one more unit of notional, and the spend brake."""
        k = int(self.kint or 0)
        vo, vv = self.v_order0, self.v_vol0
        if self.rank_on and self.me is not None and k > 0:
            T = float(self.n_int or 400)
            sc = T / max(1.0, float(k))
            rel = self.rank_rel + self.rank_rel_k / math.sqrt(k + 1.0)
            W = 0.5 * self.round_points
            x = self.pts_per_k / 1000.0                    # points per unit of PnL
            oc = [v * sc for d, v in self.t_cnt.items() if d != self.me]
            ov = [v * sc for d, v in self.t_ntl.items() if d != self.me]
            mo = W * self._marginal(self.t_cnt.get(self.me, 0.0) * sc, oc, rel, self.rank_abs_o) / x
            mv = W * self._marginal(self.t_ntl.get(self.me, 0.0) * sc, ov, rel, self.rank_abs_v) / x * 1e4
            w = min(1.0, k / float(max(1, self.warm)))
            vo = (1.0 - w) * vo + w * mo
            vv = (1.0 - w) * vv + w * mv
        pnl = float(portfolio.get("pnl") or 0.0)
        budget = self.share * max(0.0, pnl + self.cost) + self.per_interval * k
        if self.cost > budget:
            self.brake = max(0.1, self.brake * 0.85)
        else:
            self.brake = min(1.0, self.brake * 1.1)
        self.v_order = float(np.clip(vo, self.v_order_min, self.v_order_max)) * self.brake
        self.v_vol = float(np.clip(vv, self.v_vol_min, self.v_vol_max)) * self.brake

    def _ctrl(self, portfolio):
        return self._rank_ctrl(portfolio) if self.rank else super()._ctrl(portfolio)

    def _trades(self, *a, **kw):
        if self.book_cap is None:
            return super()._trades(*a, **kw)
        full, self.cap = self.cap, self.book_cap
        try:
            return super()._trades(*a, **kw)
        finally:
            self.cap = full

    def on_customer_result(self, result):
        try:
            w = result.get("winner")
            px = result.get("price")
            if w is not None and px:
                q = float(result.get("quantity") or 0.0)
                self.t_cnt[w] = self.t_cnt.get(w, 0.0) + 1.0
                self.t_ntl[w] = self.t_ntl.get(w, 0.0) + q * float(px)
                if result.get("traded"):
                    self.me = w
        except Exception:
            self._oops()
        super().on_customer_result(result)

    def _oops(self):
        super()._oops()
        if self.errors <= 3:
            print("[obh] error", self.errors, self.last_error, flush=True)

    def _quote(self, orders, market, portfolio):
        if not self.ready:
            self._setup(market)
        k = int(market.get("interval_id", 0))
        self._update(market, new_interval=k != self.kint)
        if k != self.kint:
            self._new_interval(market)
        if not orders or not self.quote_on:
            return {}
        if self.live_k != k:
            self.live, self.live_k = {}, k
        if self._stop(portfolio):
            out = {o: None for o in self.live}
            self.live = {}
            return out
        if self.quoted != k:                              # this call comes before the last match's fills are known
            self.quoted = k
            self._ctrl(portfolio)
            return {}
        now = time.time()
        if now - self.t_quote < self.quote_every and self.frac < 0.85:
            return {}
        self.t_quote = now
        rq = self.rq
        if rq is None or rq[0] != k or rq[1] != len(orders):
            pi = np.array([self.ix[o["product_id"]] for o in orders])
            sd = np.array([1.0 if o["side"] == "BUY" else -1.0 for o in orders])
            qty = np.array([float(o["quantity"]) for o in orders])
            x = np.array([ROSTER.get(o["customer_id"], 0.5) for o in orders])
            cls = np.where(x > 0.52, 1, np.where(x < 0.48, -1, 0))
            rq = self.rq = (k, len(orders), pi, sd, qty, cls, [o["order_id"] for o in orders])
        _, m, pi, sd, qty, cls, oid = rq
        pos = self._pos(portfolio)
        f = self.F[pi]
        nt = qty * f
        d = -sd * qty
        alpha = -sd * self._alpha(1.0)[pi] * 1e4
        relief = -self.relief_bps * np.sign(d) * (pos[pi] + 0.5 * d) / self.lim[pi]
        if self.rank:
            bonus = self.v_vol + self.v_order / nt * 1e4
        else:
            bonus = self.lam * (self.v_flow + self.v_order / nt * 1e4)
        if self.toxic_bps is not None:
            bonus = np.where(alpha < -float(self.toxic_bps), 0.0, bonus)
        value = self.q_alpha * alpha + relief + bonus
        if self.buckets:
            bk = np.searchsorted(NB, nt)
            X = np.zeros((m, NF))
            X[np.arange(m), bk] = 1.0
            X[:, NK] = np.clip(alpha / 20.0, -4.0, 4.0)
            X[:, NK + 1], X[:, NK + 2] = (cls > 0), (cls < 0)
            s0 = bk                                     # the record's slot for the spread carries the bucket
            mu = X @ self.th
            sg = self.s_b[bk] * self.spread[bk]
            E = np.clip(mu[:, None] + sg[:, None] * ZB[None, :], -self.max_pay_bps, self.accept_hi)
            zz = (E - mu[:, None]) / sg[:, None]
            pw = np.empty_like(E)
            for h in np.unique(bk).tolist():
                r = bk == h
                pw[r] = np.interp(zz[r].ravel(), ZB, self.S_z[h]).reshape(-1, len(ZB))
        else:
            X, s0 = self._features(nt, cls, alpha, np.minimum(qty / self.lim[pi], 1.0))
            mu = X @ self.th
            sg = s0 * self.spread
            E = np.clip(mu[:, None] + sg[:, None] * Z[None, :], -self.max_pay_bps, self.accept_hi)
            zz = (E - mu[:, None]) / sg[:, None]
            pw = np.interp(zz.ravel(), Z, self.S_z).reshape(E.shape)
        pa = np.clip((self.accept_hi - E) / (self.accept_hi - self.accept_lo), 0.0, 1.0)
        sc = (E + value[:, None]) * pw * pa
        j = sc.argmax(1)
        ar = np.arange(m)
        best, e = sc[ar, j] * nt / 1e4, E[ar, j]
        order = np.argsort(-best / (qty / self.lim[pi]) if self.room_share else -best)
        self.up_q[:] = 0.0
        self.dn_q[:] = 0.0
        R = self._room(pos, self._ending(market), quotes=False)
        new, rec = {}, {}
        for a in order.tolist():
            if best[a] <= 0.0:
                if self.room_share:
                    continue
                break
            i = int(pi[a])
            s = 1 if d[a] > 0 else -1
            if not self._take(i, s, float(qty[a]), R, True):
                continue
            if s > 0:
                self.up_q[i] += qty[a]
            else:
                self.dn_q[i] += qty[a]
            px = round_quote(float(f[a] * math.exp(sd[a] * e[a] * 1e-4)), float(self.tick[i]), "BUY" if sd[a] > 0 else "SELL")
            if px > 0:
                new[oid[a]] = px
                rec[oid[a]] = sd[a] * math.log(px / f[a]) * 1e4
        out = {o: p for o, p in new.items() if self.live.get(o) != p}
        for o in self.live:
            if o not in new:
                out[o] = None
        self.live = new
        self.rec[k] = {oid[a]: (float(sd[a]), float(f[a]), X[a], (int(s0[a]) if self.buckets else float(s0[a])), float(alpha[a]), float(nt[a]), rec.get(oid[a])) for a in range(m)}
        self.n_quotes += len(out)
        return out
