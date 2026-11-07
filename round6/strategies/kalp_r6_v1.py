"""Alpha-priced dealer (R6): expected move from every RFQ, inventory skew, limits; optional exchange alpha book.

Built by round6/strategies/build.py from _body_v1.py; edit the body, not this file."""
import math

import numpy as np

RULES_R6 = "A051=1.5*A047+0.25*A035;A052=1.5*A041+0.5*A028+2*A050+2*A049;A053=1*A049+0.25*A047+2*A051;A054=1*A051+2*A050+1.5*A019+2*A037+0.5*A023;A055=1.5*A043+0.25*A045+0.5*A054+0.25*A044;A056=3*A034;A057=0.5*A013+0.5*A055+1*A038;A058=1*A036+2*A029+1.5*A027;A059=1.5*A049+0.25*A031;A060=2*A040+1.5*A036+1.5*A047+1.5*A012+2*A033;A061=1*A013+0.5*A025+1*A041+2*A001+2*A036;A062=2*A059+1.5*A011+2*A044;A063=0.5*A014+0.5*A025+1.5*A021+1.5*A052;A064=1.5*A005;A065=3*A063;A066=0.5*A062+0.25*A019+1*A011+1.5*A042+0.5*A053;A067=0.5*A011;A068=1.5*A048+1*A039;A069=1.5*A004+0.5*A019+1.5*A067+0.5*A040;A070=0.25*A042+0.5*A012+0.25*A025+0.25*A060+1.5*A027;A071=2*A003+0.5*A041+1.5*A042+1.5*A054;A072=2*A017+0.25*A015;A073=1*A045+0.25*A018+0.25*A038+1.5*A015+0.5*A030;A074=2*A004;A075=3*A037;A076=0.5*A050+1.5*A039+0.5*A033;A077=2*A023+1.5*A032+0.5*A005+0.25*A036;A078=1.5*A039;A079=1.5*A078+2*A013;A080=2*A048+0.25*A029+2*A024+0.25*A026;A081=1.5*A046+1.5*A048+1.5*A007+2*A003;A082=1.5*A023;A083=1*A008+2*A064+2*A039+1*A050+0.25*A012;A084=0.25*A070+0.25*A001+0.5*A010+1.5*A038;A085=2*A079+2*A023+0.5*A057;A086=2*A041+2*A011+0.25*A005+0.25*A069;A087=0.5*A045;A088=0.5*A038;A089=0.5*A064;A090=2*A024;A091=2*A001+1*A049+2*A018+0.25*A044+0.5*A031;A092=1.5*A006;A093=2*A074+2*A089+1.5*A033+2*A057;A094=1.5*A027+0.25*A037;A095=0.5*A024+0.5*A035+0.5*A011+2*A028+2*A031;A096=1.5*A040;A097=0.25*A038+1*A002+1*A016;A098=2*A046+1*A044;A099=0.5*A023;A100=0.5*A002;A101=1.5*A046;A102=1.5*A007;A103=0.5*A014+0.5*A019;A104=1.5*A028+0.25*A011+1*A048+2*A002;A105=1.5*A001;A106=2*A006;A107=2*A062+0.5*A008;A108=0.5*A071;A109=0.5*A037;A110=0.5*A011+1*A045+0.25*A035+2*A038+0.25*A034;A111=3*A024;A112=0.5*A061;A113=0.5*A038+0.5*A043+0.5*A097+2*A039;A114=2*A028;A115=2*A032+1.5*A002;A116=2*A039+1.5*A026+0.25*A096+1.5*A033+2*A028;A117=2*A021+1*A025+1.5*A022+0.5*A069+0.25*A029;A118=0.5*A028+1.5*A025;A119=0.5*A039+0.25*A043+0.5*A009+2*A026;A120=0.25*A014+1.5*A013+2*A022+1*A007+0.25*A018;A121=3*A027;A122=1.5*A022+2*A115+1*A013;A123=2*A060+0.25*A034+2*A098+0.25*A012;A124=0.5*A008+0.5*A042;A125=1.5*A038;A126=1*A030+1.5*A031+2*A044;A127=1*A035+0.5*A029;A128=0.25*A020+0.5*A042;A129=0.25*A114+1*A003+2*A026;A130=1.5*A078+0.5*A121;A131=0.5*A041+0.25*A013+1*A004+1*A037+0.25*A064;A132=2*A034;A133=0.25*A013+1.5*A002;A134=3*A026;A135=0.5*A036+1*A027+1*A049+2*A046;A136=1.5*A128;A137=2*A110;A138=0.25*A006+1.5*A018+1*A094;A139=2*A036;A140=2*A047+0.25*A017+2*A005+1.5*A030+1.5*A033;A141=2*A007;A142=0.5*A129;A143=1.5*A032+0.25*A109+2*A050+1*A027;A144=0.25*A095+1*A029;A145=1*A014+0.5*A037+0.25*A134+0.5*A029+0.25*A044;A146=3*A095;A147=1.5*A011+0.5*A038+0.25*A009;A148=0.25*A022+1.5*A102+0.5*A004;A149=1.5*A025;A150=0.25*A002+0.5*A013+0.25*A068+2*A032;A151=0.5*A081+2*A122+1.5*A017+1.5*A006+0.25*A015;A152=1*A012+1.5*A129+0.25*A046+2*A014;A153=2*A005;A154=1*A113+1.5*A023+0.5*A033+0.5*A001;A155=0.25*A109+1*A029;A156=0.25*A022+1*A119+0.5*A143+1.5*A019;A157=1.5*A019+1.5*A032+0.25*A012+0.25*A040;A158=1.5*A016;A159=2*A043;A160=1.5*A064;A161=0.5*A028+1*A009+2*A143+1.5*A039+1*A044;A162=1.5*A044;A163=1.5*A023+1.5*A002;A164=2*A045;A165=2*A034+1.5*A007+1*A046;A166=0.5*A049+2*A027+1*A019+1.5*A034;A167=1.5*A148+2*A045+1.5*A141+0.5*A019;A168=0.5*A047+0.25*A034+0.25*A152+0.5*A003+1*A041;A169=1.5*A050+2*A043+0.25*A086+1.5*A031;A170=3*A040;A171=0.25*A007+1*A020+1.5*A016+1*A008+0.25*A012;A172=0.25*A018+0.25*A042+0.25*A040+0.25*A067+2*A029;A173=0.5*A100+2*A032+2*A018+2*A027+2*A043;A174=3*A011;A175=3*A007;A176=0.25*A107+0.5*A008+1.5*A103+1*A037+1*A045;A177=2*A026+0.5*A155+0.25*A069+0.25*A006;A178=1*A019+0.5*A048;A179=1*A101+1.5*A041+1*A009;A180=1*A009+0.25*A131+1*A003+0.5*A027+0.5*A042;A181=0.25*A036+0.5*A015+2*A040;A182=2*A041+0.25*A002+1*A044;A183=2*A115;A184=0.25*A052+0.25*A038+0.5*A020+0.25*A016+0.25*A029;A185=2*A034;A186=0.5*A002;A187=1.5*A053+1.5*A029;A188=1.5*A002+1.5*A017;A189=1.5*A018;A190=0.25*A002+0.5*A045;A191=0.25*A046+2*A063;A192=1*A004+0.5*A039+2*A017+0.5*A028;A193=0.5*A022+1.5*A028;A194=0.5*A018+1*A044;A195=0.5*A039+2*A021+1*A041+1*A022+0.5*A014;A196=1.5*A098+0.5*A036+0.25*A023+0.25*A012;A197=1.5*A045+0.25*A002+1.5*A016+2*A039;A198=3*A024;A199=2*A038+2*A018+2*A045;A200=2*A040+0.25*A061+0.5*A007+1.5*A080+0.25*A043;A201=1*A038+1*A045+0.5*A029;A202=1*A046+0.25*A045+1.5*A031;A203=0.25*A023+1*A006;A204=1.5*A030+1*A021;A205=0.5*A022+2*A020;A206=0.25*A016+2*A018+1*A023;A207=1*A047+1.5*A165+0.25*A015+1*A180+2*A030;A208=2*A169;A209=0.25*A163+1*A012+0.25*A006+1.5*A022;A210=0.25*A036+0.25*A020;A211=1*A028+1*A031+0.25*A046+0.25*A030+1.5*A115;A212=0.5*A037+2*A030+1.5*A064;A213=2*A040;A214=1*A045+0.5*A025+0.25*A033+0.5*A011;A215=0.25*A034+1.5*A041;A216=1.5*A003+0.25*A037+2*A036+0.5*A035+2*A015;A217=0.5*A074;A218=0.5*A040;A219=0.5*A027;A220=1.5*A035;A221=0.25*A129+1*A033+0.5*A074+0.5*A004;A222=0.5*A189+0.5*A001+1.5*A005;A223=0.5*A177+1*A029;A224=0.5*A036+0.5*A017+1.5*A025+2*A002;A225=2*A048+1.5*A017+0.5*A003+2*A002;A226=0.5*A041+0.5*A031+1*A045+0.5*A004;A227=1*A040+1.5*A022+1*A031;A228=0.25*A064+2*A009+1*A047+0.25*A049;A229=1*A008+0.25*A016;A230=1*A038+1*A229+1.5*A010+0.5*A013+2*A179;A231=0.25*A004+0.25*A009+0.25*A036+2*A114+1*A078;A232=2*A046+1*A049+1*A035+0.5*A212+1*A008;A233=3*A146;A234=1.5*A015;A235=0.5*A017+1.5*A008+0.5*A031+2*A034;A236=2*A009+1*A218;A237=0.25*A079+1.5*A132+1.5*A037+0.5*A024+0.25*A018;A238=0.25*A020+1*A032+2*A011+0.25*A041+0.25*A026;A239=2*A051+0.5*A022;A240=1.5*A039;A241=1*A041+2*A012+1.5*A028;A242=2*A085;A243=0.5*A237+0.25*A038+0.25*A049+0.25*A044;A244=1.5*A193;A245=1*A050+2*A045;A246=3*A007;A247=0.5*A041;A248=2*A031;A249=1.5*A001;A250=2*A040+0.25*A034+0.25*A041+1*A016;A251=0.25*A035+0.5*A007;A252=1*A062+2*A048;A253=2*A178;A254=1*A038+0.5*A050+0.5*A065+1.5*A120+1.5*A099;A255=1*A009+2*A016+1*A057;A256=1.5*A030+0.25*A143+1.5*A033+1*A027;A257=2*A127+2*A225+1*A011;A258=0.5*A040;A259=0.25*A045+0.25*A073;A260=0.25*A100+1*A076+0.25*A037+1*A001+1.5*A012;A261=1.5*A046+1.5*A230+0.25*A020;A262=1.5*A013+0.5*A039+0.5*A010+0.25*A038+0.25*A043;A263=0.5*A016+1*A034;A264=2*A004+0.5*A144+1.5*A040+0.25*A011+1.5*A032;A265=1.5*A031+2*A022;A266=1.5*A201+1.5*A014;A267=1.5*A033;A268=0.25*A046+0.5*A043;A269=0.5*A095+0.25*A037+1.5*A020+1.5*A001;A270=2*A017;A271=1*A103+2*A255;A272=2*A047;A273=0.25*A048+0.25*A027+0.5*A042+2*A022+2*A034;A274=0.25*A005+1.5*A048+1.5*A004+2*A204+2*A030;A275=0.5*A019;A276=1*A159+2*A167+1*A030+0.5*A195+0.5*A036;A277=1.5*A150+1*A006;A278=1.5*A028+1*A039+0.25*A016+1.5*A027;A279=0.25*A140+1.5*A036+1.5*A238;A280=1.5*A026+0.5*A194;A281=0.5*A031+1*A011;A282=2*A009;A283=0.5*A042+0.5*A084+0.25*A119;A284=1*A014+0.25*A047+1.5*A043+1*A206+0.25*A024;A285=3*A025;A286=3*A222;A287=0.25*A055+1.5*A008+1*A136+1.5*A030+0.5*A001;A288=0.25*A027+2*A040+1*A002+2*A030;A289=0.25*A014+1*A030;A290=1*A034+1.5*A036;A291=0.5*A038;A292=0.5*A023+1.5*A039+1.5*A012+0.5*A036+2*A042;A293=0.25*A031+2*A036+0.5*A098;A294=0.25*A007+2*A075+1*A043+1.5*A017;A295=1*A041+0.5*A014+1*A038;A296=0.25*A019+1*A032+2*A015;A297=1*A182+1*A017;A298=1*A003+1.5*A049;A299=0.25*A018+0.5*A005+0.25*A010+0.25*A014+1.5*A050;A300=1*A008+1*A015+0.5*A037+0.25*A017+1*A010"

VOL_BPS_R6 = {'A001': 20.52, 'A002': 37.17, 'A003': 32.93, 'A004': 44.6, 'A005': 19.24, 'A006': 30.35, 'A007': 30.65, 'A008': 45.11, 'A009': 25.08, 'A010': 34.86, 'A011': 31.57, 'A012': 27.51, 'A013': 22.61, 'A014': 35.37, 'A015': 33.92, 'A016': 29.66, 'A017': 29.0, 'A018': 20.5, 'A019': 45.39, 'A020': 46.56, 'A021': 28.31, 'A022': 46.71, 'A023': 35.75, 'A024': 19.66, 'A025': 31.84, 'A026': 35.8, 'A027': 29.07, 'A028': 31.27, 'A029': 43.1, 'A030': 41.06, 'A031': 41.33, 'A032': 18.9, 'A033': 38.74, 'A034': 34.54, 'A035': 30.98, 'A036': 36.18, 'A037': 30.58, 'A038': 45.44, 'A039': 21.29, 'A040': 37.04, 'A041': 38.77, 'A042': 38.95, 'A043': 39.33, 'A044': 19.6, 'A045': 44.08, 'A046': 20.74, 'A047': 33.66, 'A048': 36.12, 'A049': 36.96, 'A050': 32.92}

GROUPS_R6 = "AG01=2*A061,2*A091,1.5*A105|100,50,150,1.6,8;AG02=6*A151,4*A257,3*A122|100,50,150,1.5,7.5;AG03=2*A071,2*A081,1.5*A152|100,50,150,0.7,3.5;AG04=4*A093,2*A074,2*A264|100,50,150,0.75,3.75;AG05=4.5*A286,3*A083,2.25*A160|100,50,150,1.48,7.4;AG06=2*A106,1.5*A092,1.5*A151|100,50,150,1.63,8.15;AG07=12.75*A276,6.38*A167,3*A175|100,50,150,0.65,3.25;AG08=1.5*A235,1.5*A261,1.5*A287|100,50,150,1.12,5.6;AG09=3*A261,2*A228,2*A230|100,50,150,0.6,3;AG10=2.25*A261,1.5*A230,1*A300|100,50,150,1.66,8.3;AG11=4.5*A233,3*A107,3*A174|100,50,150,0.72,3.6;AG12=3.25*A123,2*A241,1.5*A060|100,50,150,1.42,7.1;AG13=8.5*A242,4.25*A085,2.25*A254|100,50,150,1.63,8.15;AG14=2*A152,1.5*A065,1.5*A266|100,50,150,1.83,9.15;AG15=2*A216,2*A296,1.5*A073|100,50,150,0.61,3.05;AG16=4*A271,2*A255,1.5*A158|100,50,150,1.98,9.9;AG17=3*A257,2*A072,2*A192|100,50,150,0.62,3.1;AG18=2.25*A286,2*A091,2*A173|100,50,150,0.61,3.05;AG19=2.25*A071,2*A253,1.5*A054|100,50,150,1.66,8.3;AG20=2*A205,1.5*A269,1*A171|100,50,150,0.99,4.95;AG21=4.5*A065,3*A191,2.25*A254|100,50,150,1.25,6.25;AG22=3*A151,3*A254,2*A120|100,50,150,1.48,7.4;AG23=4.12*A242,2.06*A085,2*A077|100,50,150,1.44,7.2;AG24=4.5*A233,3*A111,3*A198|100,50,150,1.25,6.25;AG25=3*A285,1.5*A065,1.5*A118|100,50,150,1.79,8.95;AG26=3*A134,3*A152,2*A119|100,50,150,1.59,7.95;AG27=3*A121,2*A161,2*A166|100,50,150,1.28,6.4;AG28=18*A233,6*A146,4*A231|100,50,150,0.6,3;AG29=2*A058,2*A172,1.5*A187|100,50,150,1.31,6.55;AG30=5*A274,2*A207,2*A212|100,50,150,0.71,3.55;AG31=18*A233,6*A146,3*A208|100,50,150,0.85,4.25;AG32=8*A151,4*A122,4*A183|100,50,150,1.7,8.5;AG33=4*A123,2*A060,1.5*A093|100,50,150,2,10;AG34=3*A056,3*A207,3*A237|100,50,150,1.2,6;AG35=4.5*A233,2*A257,1.5*A146|100,50,150,1.06,5.3;AG36=3*A123,2*A061,2*A139|100,50,150,0.63,3.15;AG37=6*A294,3*A071,3*A075|100,50,150,1.7,8.5;AG38=4*A137,2*A093,2*A110|100,50,150,1.13,5.65;AG39=9*A242,4.5*A085,2.25*A079|100,50,150,1.04,5.2;AG40=4*A123,3*A170,2*A060|100,50,150,1.04,5.2;AG41=6.75*A065,4.5*A191,4.5*A261|100,50,150,1.08,5.4;AG42=2*A292,1.5*A066,1.5*A071|100,50,150,1.74,8.7;AG43=4*A208,2*A159,2*A169|100,50,150,1.5,7.5;AG44=4*A107,2*A062,2*A123|100,50,150,1.87,9.35;AG45=4*A276,2*A137,2*A164|100,50,150,0.54,2.7;AG46=6*A261,4*A123,3*A196|100,50,150,1.85,9.25;AG47=4.88*A187,3.25*A053,3*A123|100,50,150,0.8,4;AG48=4*A257,3*A200,2*A080|100,50,150,0.58,2.9;AG49=9*A065,6*A107,6*A191|100,50,150,0.79,3.95;AG50=9*A065,6*A191,5*A254|100,50,150,0.6,3"

ROSTER_R6 = {"UU9Y": 0.560, "FR3J": 0.556, "CJ2K": 0.537, "AC8U": 0.510, "QH3B": 0.508, "VZ2N": 0.510,
             "SV6O": 0.495, "WC8J": 0.498, "ZB2X": 0.497, "CE3M": 0.434, "TJ3G": 0.435, "TN8B": 0.452}

# ----------------------------------------------------------------------------------------------------------------
# helpers (rfq.sdk versions are used when the live kit provides them)
# ----------------------------------------------------------------------------------------------------------------
try:
    from rfq.sdk import round_quote as _round_quote
except Exception:  # pragma: no cover
    _round_quote = None
try:
    from rfq.sdk import risk_groups as _risk_groups
except Exception:  # pragma: no cover
    _risk_groups = None
try:
    from rfq.sdk import breach_count as _breach_count
except Exception:  # pragma: no cover
    _breach_count = None
try:
    from rfq.sdk import price_events as _price_events
except Exception:  # pragma: no cover
    _price_events = None
try:
    from rfq.sdk import round_info as _round_info
except Exception:  # pragma: no cover
    _round_info = None


def round_quote(price, tick, side):
    if _round_quote is not None:
        try:
            return _round_quote(price, tick, side)
        except Exception:
            pass
    t = float(tick)
    n = math.ceil(price / t - 1e-9) if side == "BUY" else math.floor(price / t + 1e-9)
    return round(n * t, 10)


def parse_rules(text):
    out = {}
    for item in text.split(";"):
        if not item:
            continue
        p, f = item.split("=")
        terms = {}
        for t in f.split("+"):
            w, q = t.split("*")
            terms[q] = terms.get(q, 0.0) + float(w)
        out[p] = terms
    return out


def parse_groups(text):
    out = []
    for item in text.split(";"):
        if not item:
            continue
        head, nums = item.split("|")
        gid, ws = head.split("=")
        weights = {}
        for t in ws.split(","):
            w, q = t.split("*")
            weights[q] = float(w)
        il, lim, mr, pen, mrp = (float(x) for x in nums.split(","))
        out.append({"group_id": gid, "weights": weights, "interval_limit": il, "limit": lim, "max_risk": mr,
                    "breach_penalty_per_unit": pen, "max_risk_penalty_per_unit": mrp})
    return out


SQRT_2_PI = math.sqrt(2.0 / math.pi)


class Dealer:
    def __init__(self, w_alpha=1.0, edge_bps=1.0, through_max_bps=40.0, skew_bps=6.0, unwind_w=0.0,
                 cap_frac=0.9, hedge_frac=0.95, end_intervals=6, end_frac=0.9,
                 horizon=5, prior_strength=600.0, new_prior_strength=40.0, learn=True,
                 book=False, book_gamma=2.0, book_frac=0.8, book_min=2, book_formula=False,
                 vol_scale=1.0, fair_mode="own", limit_hi_bps=25.0, order_bonus=0.0, vol_bonus_bps=0.0,
                 alpha_now=True, max_order_frac=1.0, event_scale=0.0, quote_smart=True, roster=None):
        self.w_alpha = w_alpha            # weight of the expected move in the reservation price
        self.edge_bps = edge_bps          # margin added to the reservation price (bps of fair)
        self.through_max_bps = through_max_bps  # never quote more than this through fair
        self.skew_bps = skew_bps          # inventory skew: bps of fair at full interval-limit usage
        self.unwind_w = unwind_w          # share of the cost of unwinding on the exchange priced into the quote
        self.cap_frac = cap_frac          # quote only while the worst case stays inside cap_frac x interval limit
        self.hedge_frac = hedge_frac      # trade back inside hedge_frac x interval limit
        self.end_intervals = end_intervals  # last intervals: work toward the session limits
        self.end_frac = end_frac
        self.horizon = horizon            # customer information horizon (intervals)
        self.prior_strength = prior_strength
        self.new_prior_strength = new_prior_strength
        self.learn = learn
        self.book = book                  # exchange alpha book on independent products
        self.book_gamma = book_gamma      # impact cost multiplier (entry + exit)
        self.book_frac = book_frac        # alpha-book position cap as a fraction of the interval limit
        self.book_min = book_min          # minimum lots per alpha trade
        self.book_formula = book_formula
        self.vol_scale = vol_scale
        self.fair_mode = fair_mode        # "own": screen less our own estimated impact; "screen"
        self.limit_hi_bps = limit_hi_bps  # customers never accept more than this away from fair
        self.order_bonus = order_bonus    # value of one filled order (currency), for the points
        self.vol_bonus_bps = vol_bonus_bps  # value of filled notional (bps), for the points
        self.alpha_now = alpha_now        # include the rest of the current interval's expected move
        self.max_order_frac = max_order_frac
        self.event_scale = event_scale
        self.quote_smart = quote_smart
        self.roster = dict(ROSTER_R6 if roster is None else roster)
        self.ready = False
        self.failed = 0

    # ------------------------------------------------------------------------------------------------------------
    def _setup(self, market):
        prods = sorted(market["products"])
        self.prods = prods
        self.ix = {p: i for i, p in enumerate(prods)}
        n = len(prods)
        rules = {p: f for p, f in parse_rules(RULES_R6).items() if p in self.ix}
        if any(q not in self.ix for f in rules.values() for q in f):
            rules = {}
        indep = [p for p in prods if p not in rules]
        self.indep = indep
        self.iix = {p: k for k, p in enumerate(indep)}
        m = len(indep)
        self.is_ind = np.array([p not in rules for p in prods])
        self.ind_rows = np.array([self.ix[p] for p in indep])
        depth = {}

        def dep(p):
            if p not in depth:
                depth[p] = 0 if p not in rules else 1 + max(dep(q) for q in rules[p])
            return depth[p]

        for p in prods:
            dep(p)
        W = np.zeros((n, m))
        for p in sorted(prods, key=lambda p: depth[p]):
            i = self.ix[p]
            if p not in rules:
                W[i, self.iix[p]] = 1.0
            else:
                for q, w in rules[p].items():
                    W[i] += w * W[self.ix[q]]
        self.W = W
        self.D = np.zeros((n, n))
        for p, f in rules.items():
            for q, w in f.items():
                self.D[self.ix[p], self.ix[q]] = w
        spec = market["products"]
        g = lambda key, d: np.array([float(spec[p].get(key, d) if spec[p].get(key, d) is not None else d) for p in prods])
        self.tick = g("tick_size", 0.01); self.lot = g("lot_size", 1.0)
        self.liq = g("liquidity", 1e9); self.hl = g("impact_half_life", 10.0)
        self.fee = g("fee_rate", 0.0); self.fee_u = g("fee_per_unit", 0.0)
        self.il = g("interval_max_long", 1e9); self.ish = g("interval_max_short", 1e9)
        self.sl = g("max_long", 1e9); self.ssh = g("max_short", 1e9)
        self.mr = g("max_risk", 1e9)
        self.tradable = np.array([bool(spec[p].get("tradable_against_exchange", True)) for p in prods])
        groups = None
        try:
            if _risk_groups is not None:
                groups = _risk_groups(market)
        except Exception:
            groups = None
        if not groups:
            groups = market.get("groups") or market.get("risk_groups") or parse_groups(GROUPS_R6)
        groups = [gr for gr in groups if all(p in self.ix for p in gr.get("weights", {}))]
        self.G = np.zeros((len(groups), n))
        for k, gr in enumerate(groups):
            for p, w in gr["weights"].items():
                self.G[k, self.ix[p]] = float(w)
        self.g_il = np.array([float(gr.get("interval_limit", 1e9)) for gr in groups])
        self.g_l = np.array([float(gr.get("limit", 1e9)) for gr in groups])
        self.g_mr = np.array([float(gr.get("max_risk", 1e9)) for gr in groups])
        self.groups_of = [np.nonzero(self.G[:, i])[0] for i in range(n)]
        vol = np.array([VOL_BPS_R6.get(p, 30.0) for p in indep]) / 1e4 * self.vol_scale
        self.var_row = vol ** 2                      # per-row log variance of each independent leg
        self.var_int = 10.0 * self.var_row           # per interval
        info = {}
        try:
            info = _round_info(market) if _round_info is not None else (market.get("round") or {})
        except Exception:
            info = market.get("round") or {}
        self.n_int = int(info.get("NUM_INTERVALS", 400) or 400)
        self.max_breaches = int(info.get("MAX_BREACHES", 10) or 10)
        self.BUF = 32
        self.A = np.zeros((self.BUF, m))              # expected log return of each leg during interval (mod BUF)
        self.seen = set()
        self.last_k = None
        self.row = 0                                   # rows into the current interval (capped at 9)
        self.own_I = np.zeros(n)                       # our own outstanding log impact
        self.own_dec = 0.5 ** (0.5 / self.hl)
        self.fair = None
        self.prev_fair_ind = None
        self.pending = []                              # (resolve interval, cust, product idx, sign, log fair at k)
        self.cstats = {}                               # cust -> [agree, n]
        self.beta = None
        self.events = []
        self.ready = True

    # ------------------------------------------------------------------------------------------------------------
    def _prices(self, market):
        px = market["prices"]
        return np.array([float(px.get(p, np.nan)) for p in self.prods])

    def _update(self, market, portfolio):
        """Clock, own-impact decay, fair prices, expected-move buffer housekeeping."""
        k = int(market.get("interval_id", 0) or 0)
        if k != self.last_k:
            if self.last_k is not None:
                for kk in range(self.last_k, k):        # interval(s) finished: clear their slot
                    self.A[kk % self.BUF] = 0.0
                if self.row < 9:
                    self.own_I *= self.own_dec ** (9 - self.row)
                self.own_I *= self.own_dec
            self.last_k = k
            self.row = 0
            self._resolve(k)
        screen = self._prices(market)
        if self.fair_mode == "screen":
            fair = screen
        else:
            fair = screen * np.exp(-self.own_I)
        bad = ~np.isfinite(fair) | (fair <= 0)
        if bad.any() and self.fair is not None:
            fair[bad] = self.fair[bad]
        self.fair = fair
        self.screen = screen
        fi = fair[self.ind_rows]
        self.beta = self.W * fi[None, :] / np.maximum(fair[:, None], 1e-9)
        self.var_p = (self.beta ** 2) @ self.var_int        # per-interval log variance of every product
        return k

    def _tick(self):
        """Called once per hedge() call: advance the row clock (capped) and decay our own impact."""
        if self.row < 9:
            self.row += 1
            self.own_I *= self.own_dec

    def _x(self, cust):
        x0 = self.roster.get(cust)
        st = self.cstats.get(cust)
        if x0 is None:
            x0, s = 0.5, self.new_prior_strength
        else:
            s = self.prior_strength
        if not self.learn or st is None:
            return x0
        return (x0 * s + st[0]) / (s + st[1])

    def _resolve(self, k):
        if not self.pending or self.fair is None:
            return
        keep = []
        lf = np.log(np.maximum(self.fair, 1e-12))
        for item in self.pending:
            if item[0] <= k:
                _, c, i, s, l0 = item
                d = lf[i] - l0
                if d != 0:
                    st = self.cstats.setdefault(c, [0.0, 0.0])
                    st[0] += 1.0 if (d > 0) == (s > 0) else 0.0
                    st[1] += 1.0
            else:
                keep.append(item)
        self.pending = keep

    def _ingest(self, orders, k):
        """Add the information of new RFQs to the expected-move buffer."""
        new = [o for o in orders if o["order_id"] not in self.seen]
        if not new:
            return
        idx = []; amp = []
        lf = np.log(np.maximum(self.fair, 1e-12))
        for o in new:
            self.seen.add(o["order_id"])
            i = self.ix.get(o["product_id"])
            if i is None:
                continue
            c = o.get("customer_id")
            s = 1.0 if o["side"] == "BUY" else -1.0
            a = 2.0 * self._x(c) - 1.0
            if self.learn:
                self.pending.append((k + self.horizon, c, i, s, lf[i]))
            if a == 0.0:
                continue
            idx.append(i); amp.append(s * a)
        if len(self.seen) > 200000:
            self.seen = set(o["order_id"] for o in orders)
        if not idx:
            return
        idx = np.array(idx); amp = np.array(amp)
        B = self.beta[idx]                                   # (r, m)
        vp = np.maximum(self.var_p[idx], 1e-12)
        e5 = amp * SQRT_2_PI * np.sqrt(self.horizon * vp)     # expected log move of the product over the horizon
        proj = B * self.var_int[None, :] / vp[:, None] * e5[:, None]
        tot = proj.sum(0) / self.horizon
        for kk in range(k, k + self.horizon):
            self.A[kk % self.BUF] += tot

    def _expected(self, k, from_now=False):
        """Expected log return of each independent leg from the end of interval k (or from now) to the horizon,
        truncated at settlement (one interval after the last)."""
        last = min(k + self.horizon, self.n_int + 1)
        M = np.zeros(len(self.indep))
        for kk in range(k + 1, last + 1):
            M += self.A[kk % self.BUF]
        if from_now:
            M += self.A[k % self.BUF] * max(0.0, (10 - self.row) / 10.0)
        elif self.alpha_now:
            M += self.A[k % self.BUF] * max(0.0, (9 - self.row) / 10.0) * 0.0
        return M

    # ------------------------------------------------------------------------------------------------------------
    def quote(self, orders, market, portfolio):
        try:
            return self._quote(orders, market, portfolio)
        except Exception:
            self.failed += 1
            return {o.get("order_id"): None for o in orders} if isinstance(orders, list) else {}

    def _limits(self, k, closing=False):
        end = closing or k > self.n_int - self.end_intervals
        if end:
            # interval checkpoint still applies; tighten toward the session limit as the end approaches
            left = max(self.n_int - k, 0)
            w = left / max(self.end_intervals, 1)
            lo = self.end_frac * self.sl * (1 - w) + self.cap_frac * self.il * w
            sh = self.end_frac * self.ssh * (1 - w) + self.cap_frac * self.ish * w
            return np.minimum(lo, self.cap_frac * self.il), np.minimum(sh, self.cap_frac * self.ish)
        return self.cap_frac * np.minimum(self.il, self.mr), self.cap_frac * np.minimum(self.ish, self.mr)

    def _quote(self, orders, market, portfolio):
        if not orders:
            return {}
        if not self.ready:
            self._setup(market)
        k = self._update(market, portfolio)
        self._ingest(orders, k)
        if _breach_count is not None:
            try:
                if _breach_count(portfolio) >= self.max_breaches - 1:
                    return {o["order_id"]: None for o in orders}
            except Exception:
                pass
        posd = portfolio.get("positions", {})
        pos = np.array([float(posd.get(p, 0.0)) for p in self.prods])
        M = self._expected(k)
        mp = self.beta @ M                                     # expected log return of every product to the horizon
        lim_l, lim_s = self._limits(k)
        fair = self.fair
        rows = []
        for o in orders:
            i = self.ix.get(o["product_id"])
            if i is None or not np.isfinite(fair[i]):
                rows.append(None); continue
            q = float(o["quantity"])
            buy = o["side"] == "BUY"
            d = -q if buy else q                               # our position change if filled
            f = fair[i]
            x = self._x(o.get("customer_id"))
            if not self.quote_smart and x > 0.52:
                rows.append(None); continue
            V = f * (1.0 + self.w_alpha * mp[i])
            L = self.il[i] if d > 0 else self.ish[i]
            skew = self.skew_bps * 1e-4 * f * (pos[i] + d / 2.0) / max(L, 1.0)
            R = V - skew
            hc = f * (self.fee[i] + (q + 1.0) / (2.0 * self.liq[i])) + self.fee_u[i]
            bonus = self.order_bonus / q + f * self.vol_bonus_bps * 1e-4
            if buy:
                px = R + self.unwind_w * hc + f * self.edge_bps * 1e-4 - bonus
                px = max(px, f * (1 - self.through_max_bps * 1e-4))
                if px > f * (1 + self.limit_hi_bps * 1e-4):
                    rows.append(None); continue
                gain = f * (1 + self.limit_hi_bps * 1e-4) - px
            else:
                px = R - self.unwind_w * hc - f * self.edge_bps * 1e-4 + bonus
                px = min(px, f * (1 + self.through_max_bps * 1e-4))
                if px < f * (1 - self.limit_hi_bps * 1e-4):
                    rows.append(None); continue
                gain = px - f * (1 - self.limit_hi_bps * 1e-4)
            # value of the fill to us vs its reservation, for capacity priority
            val = (px - (R + self.unwind_w * hc)) if buy else ((R - self.unwind_w * hc) - px)
            rows.append((o["order_id"], i, d, px, val, buy))
        # capacity: worst case (all same-direction quotes fill) inside the limits, best value first
        order_idx = sorted([j for j, r in enumerate(rows) if r is not None], key=lambda j: -rows[j][4])
        up = np.zeros(len(self.prods)); dn = np.zeros(len(self.prods))
        gup = np.zeros(len(self.g_il)); gdn = np.zeros(len(self.g_il))
        gpos = self.G @ pos
        g_lim = self.cap_frac * np.minimum(self.g_il, self.g_mr)
        out = {o["order_id"]: None for o in orders}
        for j in order_idx:
            oid, i, d, px, val, buy = rows[j]
            if d > 0:
                if pos[i] + up[i] + d > lim_l[i]:
                    continue
            else:
                if pos[i] - dn[i] + d < -lim_s[i]:
                    continue
            ok = True
            gs = self.groups_of[i]
            for gk in gs:
                c = self.G[gk, i] * d
                if c > 0 and gpos[gk] + gup[gk] + c > g_lim[gk]:
                    ok = False; break
                if c < 0 and gpos[gk] - gdn[gk] + c < -g_lim[gk]:
                    ok = False; break
            if not ok:
                continue
            if d > 0:
                up[i] += d
            else:
                dn[i] -= d
            for gk in gs:
                c = self.G[gk, i] * d
                if c > 0:
                    gup[gk] += c
                else:
                    gdn[gk] -= c
            out[oid] = round_quote(px, self.tick[i], "BUY" if buy else "SELL")
        return out

    # ------------------------------------------------------------------------------------------------------------
    def hedge(self, market, portfolio):
        try:
            return self._hedge(market, portfolio)
        except Exception:
            self.failed += 1
            return []

    def _trade(self, trades, i, qty, pos):
        q = float(int(abs(qty) / self.lot[i]) * self.lot[i])
        if q <= 0 or not self.tradable[i]:
            return
        side = "BUY" if qty > 0 else "SELL"
        trades.append((self.prods[i], side, q))
        # our own impact (log), capped loosely
        self.own_I[i] += (q if qty > 0 else -q) / self.liq[i]
        pos[i] += q if qty > 0 else -q

    def _hedge(self, market, portfolio):
        if not self.ready:
            self._setup(market)
        k = self._update(market, portfolio)
        self._tick()
        closing = bool(market.get("closing"))
        posd = portfolio.get("positions", {})
        pos = np.array([float(posd.get(p, 0.0)) for p in self.prods])
        trades = []
        if closing:
            # trade inside the session limits (end checkpoint)
            tl, ts = self.end_frac * self.sl, self.end_frac * self.ssh
        else:
            lim_l, lim_s = self._limits(k)
            tl = np.minimum(self.hedge_frac * self.il, lim_l / self.cap_frac * self.hedge_frac)
            ts = np.minimum(self.hedge_frac * self.ish, lim_s / self.cap_frac * self.hedge_frac)
        over = np.nonzero((pos > tl + 1e-9) | (pos < -ts - 1e-9))[0]
        for i in over:
            if pos[i] > tl[i]:
                self._trade(trades, i, -(pos[i] - np.floor(tl[i])), pos)
            else:
                self._trade(trades, i, (-pos[i] - np.floor(ts[i])), pos)
        # group limits: bring each group inside hedge_frac x its interval limit (session limit when closing)
        if len(self.g_il):
            glim = (self.end_frac * self.g_l) if closing else self.hedge_frac * np.minimum(self.g_il, self.g_mr)
            gpos = self.G @ pos
            for gk in np.nonzero(np.abs(gpos) > glim + 1e-9)[0]:
                ex = abs(gpos[gk]) - glim[gk]
                sgn = 1.0 if gpos[gk] > 0 else -1.0
                # reduce the member with the largest contribution in the group's direction
                members = [i for i in np.nonzero(self.G[gk])[0] if self.G[gk, i] * pos[i] * sgn > 0]
                members.sort(key=lambda i: -abs(self.G[gk, i] * pos[i]))
                for i in members:
                    if ex <= 1e-9:
                        break
                    w = abs(self.G[gk, i])
                    units = min(abs(pos[i]), math.ceil(ex / w))
                    self._trade(trades, i, -units if pos[i] > 0 else units, pos)
                    ex -= units * w
        if self.book and not closing and self.row <= 1:
            self._book(trades, pos, k)
        return trades

    def _book(self, trades, pos, k):
        """Cost-aware exchange alpha: per independent leg, move toward k_liq x (m - fee) / gamma."""
        M = self._expected(k, from_now=True)
        mp = self.beta @ M
        cand = self.ind_rows if not self.book_formula else np.arange(len(self.prods))
        lim_l, lim_s = self._limits(k)
        for i in cand:
            m_ = mp[i]
            fe = self.fee[i]
            if abs(m_) <= fe:
                continue
            tgt = self.liq[i] * (abs(m_) - fe) / self.book_gamma
            tgt = math.copysign(min(tgt, self.book_frac * (lim_l[i] if m_ > 0 else lim_s[i])), m_)
            dq = tgt - pos[i]
            if m_ > 0 and dq >= self.book_min:
                self._trade(trades, i, dq, pos)
            elif m_ < 0 and dq <= -self.book_min:
                self._trade(trades, i, dq, pos)

    def on_customer_result(self, result):
        return None
