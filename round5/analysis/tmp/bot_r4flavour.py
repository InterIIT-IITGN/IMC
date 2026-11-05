"""iit_3089 Round 5 dealer (bhavay_r5_v1).

Three parts, all numpy/stdlib only, no file access:
 1. Formula-gap book. Fair value of every formula product = its settlement formula resolved down to the
    base (LAST_PRICE) products, rand() at its mean. Hold the full during-session limit in the direction
    of the gap once it exceeds a threshold (hysteresis: keep the side until the opposite threshold is
    crossed). In the closing window go to the end-of-session limit on the sign of the gap.
 2. Base-product flow book. Smart-minus-dumb signed customer flow, mapped through the resolved formulas
    onto the base products and decayed, sets a +-limit position on each base product. Customer types
    are learned online from 30-tick markouts (prior from the training history).
 3. Selective customer-flow buying under a budget. Winning prices are public after each RFQ, so the cost of
    winning is learned online (recursive least squares on log cost per order). RFQs are ranked by
    (1/O + notional/V) / cost and only the efficient ones are bid, at a self-tuned multiple of the
    predicted winning cost, while total giveaway stays below a fraction of the profit made so far.
"""
import math
import re
import numpy as np
from rfq.sdk import round_quote, round_lot

CONST = {"gsd":[0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.1542,0.3195,0.1141,0.4374,0.0898,0.106,0.4228,0.0986,1.3838,0.1888,0.0776,0.2677,0.3928,0.3305,0.8342,0.117,0.2338,0.126,1.0804,1.2512,0.4974,0.657,0.2859,0.0656,0.065,0.5261,1.3633,2.2552,2.1546,0.4447,1.5566,0.1921,1.397,0.0761,0.0644,0.09,0.2863,0.8103,4.7782,0.0823,0.3338,2.5899,0.9528,2.5311,0.2282,1.5614,0.1265,0.4611,6.386,8.2156,0.0586,0.3056,0.0634,0.4874,0.3488,0.7761,0.2562,1.0989,0.0436,9.0082,0.423,1.6625,0.1557,1.6871,1.0293,1.96,0.1076,0.8968,0.1056,2.9764,1.3168,0.3772,0.0721,0.1156,0.1376,0.6182,0.2253,2.3095,0.448,0.4615,0.3024,0.2294,0.2377,0.1178,0.8339,0.4415,0.4592,9.5563,4.0249,1.7113,0.1713,1.1153,0.9285,1.8176,0.3324,0.0488,0.1888,0.0736,1.8703,0.0899,0.4238,12.76,0.371,0.3799,0.2753,0.0565,1.0002,0.1802,0.1942,5.2559,0.2805,0.4986,0.355,1.364,0.1967,0.1,7.0741,0.3149,1.0907,2.0606,5.7212,0.7315,0.9826,0.5828,0.1712,0.1118,2.6678,1.1033,0.3567,7.1109,0.3496,1.3028,4.1433,0.0764,0.0907,0.3351,0.0454,1.2256,1.1878,2.8067,7.5145,0.4754,4.7476,0.6917,0.2375,10.4365,0.0542,0.0987,0.0793,0.1212,0.1863,21.8982,0.169,0.275,6.0025,0.1513,0.1749,0.5834,4.3079,1.0353,17.0202,0.2541,16.8924,0.4098,0.088,0.0478,0.5655,3.8945,0.6116,0.4076],"psd":[0.93668,0.29714,0.2984,0.36451,0.3669,0.3484,0.29623,0.21525,0.4982,0.56476,0.67455,0.32273,0.26959,0.15771,0.60452,0.24041,0.34991,0.36518,0.35513,0.28429,0.34326,0.17508,0.48753,0.16026,0.13433,0.38208,0.32339,0.36352,0.44848,0.14264,0.6116,0.76663,0.44692,1.2286,0.47429,0.93917,1.62462,0.24926,3.55452,1.05634,0.22446,0.74555,1.04873,0.48186,1.6905,0.21966,0.61754,0.50209,1.93194,0.73466,0.63292,1.23782,1.50567,0.5451,0.23917,0.67283,2.18068,3.49676,3.48807,0.95616,1.59189,0.436,0.94836,0.30716,0.27005,0.51269,0.32949,2.0215,2.52115,0.54788,0.99174,3.50832,1.24683,3.36963,0.78388,2.26236,0.406,1.53257,7.18426,10.25018,0.20104,0.46091,0.32205,1.23268,0.89016,2.13679,0.6073,1.70888,0.08936,10.3475,0.84331,0.87124,0.37999,2.5354,1.4701,4.21167,0.3667,0.86035,0.97053,3.50135,1.48201,0.93101,0.31737,0.75101,0.49063,1.14761,0.42142,1.37553,1.52244,1.53703,0.64425,0.60327,0.95624,0.34739,1.53994,0.79792,1.59673,10.27824,4.68295,1.35295,0.37339,1.7169,1.05678,1.93122,1.34003,0.10139,0.7353,0.16425,2.24035,0.73253,0.62839,4.72399,0.50287,1.09009,1.06979,0.1196,1.65549,0.84371,0.71071,2.78163,1.10085,0.92436,0.98799,3.45174,0.86066,0.47411,6.26115,1.58576,1.21652,3.61362,3.95305,1.30217,0.54064,1.3045,0.7117,0.35495,1.4461,1.02953,0.67718,4.36418,0.70902,1.85179,5.52149,0.59251,0.50394,1.28427,0.17697,2.04185,1.11553,1.52985,3.53698,0.95572,5.12771,1.5519,0.60982,10.41982,0.20262,0.29712,0.46991,0.32435,0.75521,21.16794,0.49712,0.70635,7.52651,0.68916,0.73525,1.69972,4.4398,2.06914,15.81005,1.03089,14.8921,1.1073,0.30921,0.12244,0.44697,4.63777,1.34354,1.59341],"cust_t":{"AU3P":4.0,"WX2F":4.0,"ZE1K":4.0,"CJ4N":-4.0,"DQ2W":-4.0,"RT3B":-4.0},"rules":"P031=2*P025 + 1.5*P017 + 0.25*P026 + rand(-5, 5);P032=0.5*P029 + 2*P013 + 0.25*P031 + 1.5*P012 + 0.25*P002 + 47.09 + rand(0, 60);P033=1.5*P002;P034=2*P031;P035=3*P014;P036=P001 - 0.25*P024 + 27.96 + rand(0, 10);P037=P013 + 0.25*P009 + 1.5*P036 + 2*P028 + 2*P025;P038=P022 - 0.5*P017 + 203.15;P039=0.5*P006 + 1.5*P025 + 0.5*P011 + 2*P037 + 2*P015 + 5.38;P040=2*P009 + 0.5*P005 + 0.5*P010 + 31.39;P041=0.5*P033;P042=1.5*P021 + 0.5*P029 + 2*P041 + rand(0, 50);P043=1.5*P018 + 2*P006 + P019 + 0.25*P037 + 28.03;P044=P016 - 0.25*P037 + 706.93;P045=2*P042 + P024 + 2*P017 + 24.89;P046=P030 - P024 + 248.32;P047=P031 - 0.5*P030 + 49.5;P048=0.25*P041 + 1.5*P002;P049=1.5*P042 + 0.5*P045;P050=P031 - P034 + 2538.77;P051=0.25*P040 + 0.25*P036 + 0.25*P048 + 1.5*P003 + 0.25*P050;P052=P017 + 1.5*P035 + P008 + 0.25*P039;P053=P010 + 1.5*P036 + rand(-10, 10);P054=1.5*P028 + rand(-6, 6);P055=0.5*P035 + rand(-10, 10);P056=3*P046 + rand(0, 20);P057=P049 - P001 + 404.57;P058=2*P045 + 0.5*P027 + P007 + 1.5*P016 + 0.5*P023 + 34.11;P059=0.25*P054 + 2*P045 + 2*P006;P060=0.5*P029 + 1.5*P054 + 2*P046;P061=P040 - 0.5*P057 + 3292.54;P062=P012 - P020 + 367.8;P063=P035 - P051 + 3510.42;P064=0.25*P011 + 0.5*P004 + 0.5*P017 + rand(-7, 8);P065=2*P025 + rand(-10, 10);P066=P009 - 0.25*P023 + 117.17;P067=P046 - 0.5*P033 + 367.28 + rand(0, 20);P068=0.5*P017 + 1.5*P034 + 0.5*P035;P069=3*P050;P070=1.5*P004;P071=P002 - P001 + 745.71;P072=P059 - 0.25*P043 + 120.76;P073=2*P044 + 2*P003 + 0.25*P022 + 1.5*P012 + 14.9;P074=1.5*P057 + 2*P007 + P016;P075=P038 + 2*P028 + 0.5*P014 + 25.67;P076=0.25*P011 + 2*P046 + 1.5*P027 + 2*P060 + 0.5*P009 + rand(0, 20);P077=1.5*P065;P078=0.25*P056 + 1.5*P021 + 1.5*P036 + 0.25*P011 + rand(0, 76);P079=2*P018 + 1.5*P005 + 2*P024 + 2*P072 + rand(0, 20);P080=3*P074;P081=0.5*P012 + 0.25*P023 + 21.85;P082=P046 + 1.5*P024 + 0.5*P023 + 0.5*P010 + 0.5*P018 + 10.12;P083=2*P024;P084=0.25*P024 + P010 + P028 + 0.25*P030 + 0.25*P039;P085=P021 + 2*P012 + 2*P041 + 49.24;P086=P084 + 2*P054 + 2*P016 + 3.93;P087=3*P081;P088=P045 - 0.25*P010 + 15.25;P089=0.5*P022;P090=1.5*P070 + P080 + 8.49;P091=2*P020 + 0.5*P030 + P087 + 47.24;P092=0.5*P002 + P050;P093=P027 - 0.5*P019 + 290.26;P094=0.5*P008 + P038 + 0.5*P010 + 1.5*P045 + 0.5*P006;P095=0.5*P094 + 0.25*P009 + 0.25*P015 + P017;P096=0.25*P065 + 0.5*P002 + 1.5*P027 + 2*P013 + 2*P068;P097=P019 - 0.5*P030 + 90.16;P098=0.5*P050 + 0.25*P002 + 2*P028;P099=3*P027 + rand(-5, 5);P100=P074 + 2*P083 + 0.5*P008;P101=3*P044 + rand(-10, 10);P102=P021 + 0.5*P028 + 0.5*P042 + P015;P103=0.25*P070 + 0.25*P004 + 0.5*P029;P104=0.5*P003 + 2*P028 + 20.05;P105=P029 - 0.5*P005 + 127.18;P106=P084 - 0.5*P028 + 16.31;P107=P027 - 0.5*P105 + 473.71;P108=2*P064 + 0.5*P103 + 0.5*P026 + P063 + 45.3 + rand(-5, 5);P109=0.25*P091 + P019 + 2*P015 + 1.5*P010;P110=2*P029 + 2*P066 + 2*P023;P111=0.25*P091 + 0.5*P093 + 1.5*P004 + 0.5*P021;P112=P029 + 1.5*P016 + 0.5*P019 + 0.5*P014 + 0.25*P008;P113=1.5*P023 + 0.5*P009 + 1.5*P004 + 0.5*P030 + 35.82;P114=P003 - 0.5*P006 + 206.79;P115=2*P032;P116=0.5*P008 + 0.25*P051 + P046 + 1.5*P035 + rand(0, 82);P117=1.5*P010 + P001 + 2*P008 + 1.5*P017 + 0.5*P040 + rand(0, 86);P118=P090 - 0.25*P096 + 517.49;P119=2*P021 + P012 + 0.25*P014 + 2*P076 + 0.25*P006 + 2.98;P120=1.5*P098 + 0.25*P009;P121=P083 - 0.5*P021 + 276.69;P122=2*P075 + 0.25*P004 + 0.5*P026 + 1.5*P107;P123=2*P044 + 0.25*P115 + P025;P124=1.5*P073;P125=0.5*P011 + P020 + 2*P013 + 2*P010;P126=0.25*P024 + 0.25*P004;P127=2*P003 + P018 + 0.5*P005;P128=P025 - 0.25*P004 + 118.64;P129=1.5*P095;P130=1.5*P023;P131=0.5*P052;P132=P021 + 1.5*P068 + 2*P010 + 2*P069 + 0.5*P018 + rand(-776, 777);P133=P019 + 1.5*P093;P134=P015 + 2*P021 + 1.5*P003 + 0.5*P011 + rand(0, 71);P135=0.25*P010 + 2*P013 + 0.25*P029 + 2*P007 + 2*P027 + 15.88 + rand(0, 10);P136=0.25*P019 + 0.25*P064;P137=P025 + 0.5*P038 + 0.5*P062 + 1.5*P043;P138=P009 + 0.25*P007 + 2*P017 + 24.45;P139=0.5*P126 + 2*P014 + 2*P030 + 1.5*P005;P140=P109 - 0.5*P069 + 13051.7;P141=3*P018;P142=P102 - 0.25*P028 + 8.18;P143=2*P105;P144=2*P078 + 0.5*P139 + 0.25*P053 + P017;P145=0.25*P017 + 0.25*P081 + 1.5*P023 + 0.25*P053;P146=3*P014;P147=0.25*P132 + 0.5*P105 + 1.5*P074 + 0.5*P017 + 1.5*P086;P148=0.5*P028 + 1.5*P099 + P010 + 5.24;P149=0.5*P120 + P008 + 2*P018 + 2*P020;P150=P039 - P082 + 1841.05;P151=P013 - 0.5*P079 + 12664.5;P152=2*P111;P153=0.5*P063 + rand(0, 10);P154=P018 + 0.25*P110 + 1.5*P026 + P145;P155=0.25*P001 + P006 + 0.5*P012 + 1.5*P005;P156=P002 + 0.25*P008 + 0.5*P021 + 11.37;P157=P001 - P153 + 5660.02;P158=3*P067;P159=P005 + 0.25*P015 + P016 + 1.5*P007 + 0.5*P082 + 21.26;P160=P151 - 0.5*P014 + 12.4 + rand(0, 20);P161=P016 + 1.5*P097 + P021 + 10.72;P162=0.5*P150 + 1.5*P089 + 48.29;P163=P111 + 1.5*P058 + P018 + 1.5*P025 + 0.5*P026 + 12.17 + rand(-10, 10);P164=2*P007;P165=P009 - 0.5*P030 + 103.56;P166=2*P015 + P033;P167=0.25*P003 + P024 + rand(0, 10);P168=P115 + 1.5*P012 + 0.25*P005 + 0.25*P003 + 2*P004 + 24.75;P169=P106 - 0.5*P043 + 1517.21;P170=0.25*P160 + 1.5*P142 + 1.5*P027 + 43.01;P171=0.25*P009 + P025 + P127 + 0.25*P023 + P140;P172=0.25*P009 + 1.5*P112 + 1.5*P024;P173=P119 + P131 + P112 + 0.5*P023 + rand(-5, 5);P174=P006 + 0.25*P014 + P013 + 1.5*P016 + 1.5*P113 + 4.61;P175=1.5*P077;P176=P118 + P006 + 0.5*P051;P177=0.25*P018 + 0.5*P004;P178=P020 - 0.25*P002 + 130.42;P179=0.5*P036;P180=P003 - 0.25*P146 + 209.75 + rand(-12, 13);P181=1.5*P013 + 2*P012;P182=1.5*P006 + P076 + 1.5*P003 + 2*P090;P183=P023 - 0.25*P180 + 232.93 + rand(-5, 5);P184=P008 - P011 + 681.55;P185=0.25*P016 + 0.25*P072 + P030 + 2*P074 + 1.5*P023 + 25.95;P186=2*P021;P187=0.5*P009 + 0.5*P005 + 0.25*P002 + 2*P027 + 0.25*P046;P188=P001 + P125 + 0.25*P011 + P025;P189=0.5*P005 + 0.5*P003 + 2*P098 + P021 + 0.5*P185;P190=P068 + P027;P191=0.25*P026 + 1.5*P176;P192=3*P021;P193=1.5*P018 + 0.5*P097 + 1.5*P184 + 1.5*P118 + 2*P162;P194=P006 + 2*P030 + P026 + P015 + 1.5*P029;P195=P003 - 0.5*P030 + 109.11;P196=0.5*P016 + rand(-5, 5);P197=0.5*P098;P198=0.5*P001 + 0.5*P004 + 2*P076;P199=P009 + 0.25*P017 + 1.5*P005 + 1.5*P006 + 1.5*P047;P200=0.5*P177 + 2*P011 + 0.25*P084 + 0.5*P001 + P021"}


def _parse(rules_text):
    rules = {}
    for item in rules_text.split(";"):
        if "=" not in item:
            continue
        prod, s = item.split("=", 1)
        s = s.strip()
        rnd = 0.0
        m = re.search(r'rand\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)', s)
        if m:
            rnd = (float(m.group(1)) + float(m.group(2))) / 2.0
            s = s.replace(m.group(0), '0')
        terms = {}
        const = 0.0
        for sign, num, p in re.findall(r'([+-]?)\s*([\d.]+)\s*\*\s*(P\d{3})', s):
            terms[p] = terms.get(p, 0.0) + (-1.0 if sign == '-' else 1.0) * float(num)
        s2 = re.sub(r'[+-]?\s*[\d.]+\s*\*\s*P\d{3}', ' ', s)
        for sign, p in re.findall(r'([+-]?)\s*(P\d{3})', s2):
            terms[p] = terms.get(p, 0.0) + (-1.0 if sign == '-' else 1.0)
        s3 = re.sub(r'[+-]?\s*P\d{3}', ' ', s2)
        for tok in re.findall(r'[+-]?\s*[\d.]+', s3):
            const += float(tok.replace(' ', ''))
        rules[prod] = (terms, const + rnd)
    return rules


class Dealer:
    def __init__(self, th=0.6, kfee=1.0, close_kfee=1.2, base_book=True, base_frac=1.0, flow_hl=8.0,
                 spend_frac=0.45, seed_budget=200.0, target_wr=0.3, order_ref=900.0, vol_ref=1.0e7,
                 sel_start=0.35, type_hl=1.0, max_trades=600, gcoef=0.873, fcoef=0.0004, flow_mult=0.7):
        self.ids = ["P%03d" % i for i in range(1, len(CONST["gsd"]) + 1)]
        self.n = len(self.ids)
        self.idx = {k: i for i, k in enumerate(self.ids)}
        rules = _parse(CONST["rules"])
        self.is_form = np.array([k in rules for k in self.ids])
        self.base_idx = np.where(~self.is_form)[0]
        self.nb = len(self.base_idx)
        bpos = {int(j): c for c, j in enumerate(self.base_idx)}
        cache = {}

        def go(k):
            if k in cache:
                return cache[k]
            if k not in rules:
                cache[k] = ({bpos[self.idx[k]]: 1.0}, 0.0)
                return cache[k]
            terms, c = rules[k]
            legs = {}
            for q, w in terms.items():
                lq, cq = go(q)
                for a, x in lq.items():
                    legs[a] = legs.get(a, 0.0) + w * x
                c += w * cq
            cache[k] = (legs, c)
            return cache[k]

        self.W = np.zeros((self.n, self.nb))
        self.C = np.zeros(self.n)
        for k in self.ids:
            legs, c = go(k)
            i = self.idx[k]
            for a, x in legs.items():
                self.W[i, a] = x
            self.C[i] = c
        self.gsd = np.array(CONST["gsd"], dtype=float)
        self.psd = np.array(CONST["psd"], dtype=float)
        self.gcoef, self.fcoef, self.flow_mult = gcoef, fcoef, flow_mult
        self.n_ref = None
        self.th, self.kfee, self.close_kfee = th, kfee, close_kfee
        self.base_book, self.base_frac, self.flow_hl = base_book, base_frac, flow_hl
        self.spend_frac, self.seed_budget, self.target_wr = spend_frac, seed_budget, target_wr
        self.order_ref, self.vol_ref, self.max_trades = order_ref, vol_ref, max_trades
        self.spec = None
        self.p = None
        self.nobs = 0
        self.pv = None
        # customer type weights (+1 smart, -1 dumb), prior from training markouts
        self.cstat = {}
        for c, t in CONST["cust_t"].items():
            self.cstat[c] = [(t * 1.1 / math.sqrt(1500.0)) * 300.0, 300.0]
        self.pending = []          # [due_obs, customer, product index, side sign, fair at quote]
        self.pend_seen = set()
        self.flow = np.zeros(self.nb)
        self.iv = None
        # cost model: log cost per order = theta . [1, log price, log qty, is_base]
        self.theta = np.array([0.507, 0.394, 0.341, 0.267])
        self.Pm = np.eye(4) * 2.0
        self.lm = 0.0              # log multiplier on predicted cost
        self.flow_scale = 1.0
        self.info = {}             # order_id -> (idx, cs, ref0, qty, x(features), bid_cost or None)
        self.spent = 0.0
        self.sel = sel_start
        self.effs = []
        self.wins = 0
        self.bids = 0
        self.econ = 0.0

    # ---------------------------------------------------------------- helpers
    def _specs(self, market):
        if self.spec is not None:
            return self.spec
        pr = market.get("products", {})
        n = self.n
        hi_i = np.zeros(n); lo_i = np.zeros(n); hi_e = np.zeros(n); lo_e = np.zeros(n)
        fee = np.zeros(n); tick = np.full(n, 0.01); lot = np.ones(n); ok = np.zeros(n, bool); mult = np.ones(n)
        for i, k in enumerate(self.ids):
            s = pr.get(k, {})
            hi_e[i] = float(s.get("max_long", 0) or 0)
            lo_e[i] = -float(s.get("max_short", 0) or 0)
            hi_i[i] = float(s.get("interval_max_long", s.get("max_long", 0)) or 0)
            lo_i[i] = -float(s.get("interval_max_short", s.get("max_short", 0)) or 0)
            fee[i] = float(s.get("fee_per_unit", 0.01) or 0.0)
            tick[i] = float(s.get("tick_size", 0.01) or 0.01)
            lot[i] = float(s.get("lot_size", 1) or 1)
            mult[i] = float(s.get("multiplier", 1) or 1)
            ok[i] = bool(s.get("tradable_against_exchange", False))
        self.spec = (hi_i, lo_i, hi_e, lo_e, fee, tick, lot, ok, mult)
        return self.spec

    def _observe(self, market):
        px = market.get("prices", {})
        try:
            p = np.array([px[k] for k in self.ids], dtype=float)
        except KeyError:
            return False
        if not np.all(np.isfinite(p)) or np.any(p <= 0):
            return False
        pv = market.get("price_version")
        if pv != self.pv or self.p is None:
            self.pv = pv
            self.nobs += 1
        self.p = p
        self.fair = self.W @ p[self.base_idx] + self.C
        self.fair[~self.is_form] = p[~self.is_form]
        self.gap = self.fair - p
        return True

    def _cweight(self, c):
        st = self.cstat.get(c)
        if not st or st[1] <= 0:
            return 0.0
        m = st[0] / st[1]
        return float(np.clip(np.sign(m) * max(0.0, abs(m) - 0.03) / 0.05, -1.0, 1.0))

    def _resolve_pending(self):
        keep = []
        for rec in self.pending:
            due, c, i, sg, f0 = rec
            if self.nobs >= due:
                mv = sg * math.log(max(self.fair[i], 1e-9) / max(f0, 1e-9)) / (0.0033 * math.sqrt(30.0))
                mv = max(-4.0, min(4.0, mv))
                st = self.cstat.setdefault(c, [0.0, 0.0])
                st[0] += mv
                st[1] += 1.0
            else:
                keep.append(rec)
        self.pending = keep

    # ---------------------------------------------------------------- quoting
    def quote(self, orders, market, portfolio):
        out = {}
        try:
            for o in orders:
                if "order_id" in o:
                    out[o["order_id"]] = None
            if not self._observe(market):
                return out
            hi_i, lo_i, hi_e, lo_e, fee, tick, lot, ok, mult = self._specs(market)
            iv = market.get("interval_id")
            if iv != self.iv:
                if self.iv is not None:
                    self.flow *= 0.5 ** (1.0 / self.flow_hl)
                    self._control()
                self.iv = iv
                self.info = {k: v for k, v in self.info.items() if v[6] >= (iv - 2 if isinstance(iv, int) else 0)}
            self._resolve_pending()
            if self.n_ref is None and len(orders) > 0:
                self.n_ref = float(len(orders))
            self.flow_scale = 50.0 / max(self.n_ref or 50.0, 1.0)
            # learn types / flow from new orders
            for o in orders:
                oid = o.get("order_id")
                i = self.idx.get(o.get("product_id"))
                if i is None or oid in self.pend_seen:
                    continue
                self.pend_seen.add(oid)
                side = o.get("side")
                if side not in ("BUY", "SELL"):
                    continue
                cs = 1.0 if side == "BUY" else -1.0
                c = o.get("customer_id")
                self.pending.append([self.nobs + 30, c, i, cs, float(self.fair[i])])
                w = self._cweight(c)
                if w != 0.0:
                    self.flow += cs * w * self.W[i] * self.flow_scale
            if len(self.pend_seen) > 200000:
                self.pend_seen = set(list(self.pend_seen)[-50000:])
            # budget
            try:
                pos = np.array([float(portfolio.get("positions", {}).get(k, 0) or 0) for k in self.ids])
                self.econ = float(portfolio.get("pnl", 0) or 0) + float(np.dot(pos, self.gap))
            except Exception:
                self.econ = 0.0
            allowed = self.seed_budget + self.spend_frac * max(0.0, self.econ) - self.spent
            m = math.exp(self.lm)
            cand = []
            for o in orders:
                oid = o.get("order_id")
                i = self.idx.get(o.get("product_id"))
                side = o.get("side")
                if oid is None or i is None or side not in ("BUY", "SELL") or not ok[i]:
                    continue
                q = float(o.get("quantity", 0) or 0)
                if q <= 0 or not math.isfinite(q):
                    continue
                cs = 1.0 if side == "BUY" else -1.0
                ref0 = float(self.p[i])
                x = np.array([1.0, math.log(ref0), math.log(q), 0.0 if self.is_form[i] else 1.0])
                chat = math.exp(float(self.theta @ x))
                bid = m * chat
                gapc = cs * self.gap[i] * q                     # favourable if negative
                true_cost = max(bid + gapc, 0.15 * bid)
                notional = ref0 * q
                eff = (1.0 / self.order_ref + notional / self.vol_ref) / max(true_cost, 1e-6)
                # inventory guard: skip if the fill would take us far past the limit
                pos_i = float(portfolio.get("positions", {}).get(self.ids[i], 0) or 0)
                after = pos_i - cs * q
                if after > 2.0 * max(hi_i[i], 1.0) or after < 2.0 * min(lo_i[i], -1.0):
                    self.info[oid] = (i, cs, ref0, q, x, None, iv if isinstance(iv, int) else 0)
                    continue
                self.info[oid] = (i, cs, ref0, q, x, None, iv if isinstance(iv, int) else 0)
                cand.append((eff, oid, i, cs, ref0, q, x, bid, o.get("customer_id")))
            for c_ in cand:
                self.effs.append(c_[0])
            if len(self.effs) > 4000:
                self.effs = self.effs[-3000:]
            if cand and len(self.effs) >= 50 and allowed > 0:
                thr = float(np.quantile(self.effs, 1.0 - self.sel))
                cand.sort(key=lambda r: -r[0])
                plan = 0.0
                for eff, oid, i, cs, ref0, q, x, bid, cust in cand:
                    if eff < thr:
                        break
                    if plan + bid * self.target_wr > allowed:
                        continue
                    w = self._cweight(cust)
                    adj = 0.0
                    if w > 0:     # smart customer: price tends to move their way
                        adj = 0.05 * 0.0033 * math.sqrt(30.0) * ref0 * q * w
                    price = ref0 - cs * (bid + adj) / q
                    if price <= 0:
                        continue
                    price = float(round_quote(price, float(tick[i]), "BUY" if cs > 0 else "SELL"))
                    out[oid] = price
                    plan += bid * self.target_wr
                    self.info[oid] = (i, cs, ref0, q, x, bid + adj, iv if isinstance(iv, int) else 0)
        except Exception:
            pass
        return out

    def _control(self):
        # adapt selectivity to the budget and the bid multiplier to the target win rate
        allowed = self.seed_budget + self.spend_frac * max(0.0, self.econ)
        if self.spent < 0.8 * allowed:
            self.sel = min(1.0, self.sel * 1.06)
        elif self.spent > 0.98 * allowed:
            self.sel = max(0.03, self.sel * 0.9)

    def on_customer_result(self, result):
        try:
            oid = result.get("order_id")
            rec = self.info.get(oid)
            if rec is None:
                return
            i, cs, ref0, q, x, bidc, _ = rec
            price = result.get("price")
            traded = bool(result.get("traded"))
            if bidc is not None:
                self.bids += 1
                step = 0.02
                if traded:
                    self.wins += 1
                    self.lm += -step * (1.0 - self.target_wr) * 2.0
                    if price is not None:
                        self.spent += max(0.0, cs * (ref0 - float(price)) * q)
                else:
                    self.lm += step * self.target_wr * 2.0
                self.lm = max(-2.0, min(2.0, self.lm))
            if price is None or traded:
                return
            cost = cs * (ref0 - float(price)) * q
            if cost <= 0.01:
                return
            y = math.log(cost)
            # RLS with forgetting
            lam = 0.9995
            Px = self.Pm @ x
            k = Px / (lam + x @ Px)
            self.theta = self.theta + k * (y - float(self.theta @ x))
            self.Pm = (self.Pm - np.outer(k, Px)) / lam
            self.theta = np.clip(self.theta, [-3.0, 0.0, 0.0, -1.0], [6.0, 1.2, 1.2, 2.0])
            self.info.pop(oid, None)
        except Exception:
            pass

    # ---------------------------------------------------------------- hedging / books
    def hedge(self, market, portfolio):
        try:
            if not self._observe(market):
                return []
            hi_i, lo_i, hi_e, lo_e, fee, tick, lot, ok, mult = self._specs(market)
            closing = bool(market.get("closing"))
            hi, lo = (hi_e, lo_e) if closing else (hi_i, lo_i)
            pos = np.array([float(portfolio.get("positions", {}).get(k, 0) or 0) for k in self.ids])
            cur = np.clip(pos, lo, hi)
            tgt = cur.copy()
            f = self.is_form
            thr = self.th * self.gsd + self.kfee * fee
            if closing:
                thr = self.close_kfee * fee
            g = self.gap
            drift = self.fcoef * self.psd * (self.W @ self.flow)      # flow-implied expected move (price units)
            al = g if closing else self.gcoef * g + self.flow_mult * drift
            up = f & (al > thr)
            dn = f & (al < -thr)
            tgt[up] = hi[up]
            tgt[dn] = lo[dn]
            if self.base_book:
                b = self.base_idx
                ab = drift[b]
                bt = np.where(ab > 0.02 * self.psd[b], 1.0, np.where(ab < -0.02 * self.psd[b], -1.0, 0.0))
                if closing:
                    bt = np.zeros(len(b))
                tgt[b] = np.where(bt > 0, hi[b], np.where(bt < 0, lo[b], cur[b] if closing else 0.0))
                if closing:
                    tgt[b] = cur[b]
            else:
                tgt[self.base_idx] = np.clip(pos[self.base_idx], lo[self.base_idx], hi[self.base_idx])
            tgt = np.where(ok, tgt, pos)
            delta = tgt - pos
            trades = []
            for i in np.nonzero(np.abs(delta) > 1e-9)[0]:
                qty = round_lot(abs(float(delta[i])) + 1e-10, float(lot[i]))
                if not qty:
                    continue
                breach = pos[i] > hi[i] + 1e-9 or pos[i] < lo[i] - 1e-9
                pr = (2 if breach else 1, abs(float(g[i])) * qty)
                trades.append((pr, (self.ids[i], "BUY" if delta[i] > 0 else "SELL", float(qty))))
            trades.sort(key=lambda r: r[0], reverse=True)
            return [t for _, t in trades[: self.max_trades]]
        except Exception:
            return []
