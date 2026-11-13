"""Round 6 dealer. Every RFQ is a (noisy) signal of its product's fair move over the next intervals, projected onto the independent products through the settlement formulas. Customer quotes are priced off fair x (1 + expected move) with a margin learned from rivals' winning prices; an exchange alpha book (limit-priced, sized by liquidity and the expected move) holds positions toward the signal, scaled by its own realised markouts; fair = formula-implied legs (robust to other dealers' impact); other dealers' impact overshoot is faded. Every fill stays inside max_risk for products and groups; limits taper to the session limits at the end. Imports: math, time, numpy, rfq.sdk. No files, no network."""
import math

import numpy as np

RULES_R6 = "A051=1.5*A047+0.25*A035;A052=1.5*A041+0.5*A028+2*A050+2*A049;A053=1*A049+0.25*A047+2*A051;A054=1*A051+2*A050+1.5*A019+2*A037+0.5*A023;A055=1.5*A043+0.25*A045+0.5*A054+0.25*A044;A056=3*A034;A057=0.5*A013+0.5*A055+1*A038;A058=1*A036+2*A029+1.5*A027;A059=1.5*A049+0.25*A031;A060=2*A040+1.5*A036+1.5*A047+1.5*A012+2*A033;A061=1*A013+0.5*A025+1*A041+2*A001+2*A036;A062=2*A059+1.5*A011+2*A044;A063=0.5*A014+0.5*A025+1.5*A021+1.5*A052;A064=1.5*A005;A065=3*A063;A066=0.5*A062+0.25*A019+1*A011+1.5*A042+0.5*A053;A067=0.5*A011;A068=1.5*A048+1*A039;A069=1.5*A004+0.5*A019+1.5*A067+0.5*A040;A070=0.25*A042+0.5*A012+0.25*A025+0.25*A060+1.5*A027;A071=2*A003+0.5*A041+1.5*A042+1.5*A054;A072=2*A017+0.25*A015;A073=1*A045+0.25*A018+0.25*A038+1.5*A015+0.5*A030;A074=2*A004;A075=3*A037;A076=0.5*A050+1.5*A039+0.5*A033;A077=2*A023+1.5*A032+0.5*A005+0.25*A036;A078=1.5*A039;A079=1.5*A078+2*A013;A080=2*A048+0.25*A029+2*A024+0.25*A026;A081=1.5*A046+1.5*A048+1.5*A007+2*A003;A082=1.5*A023;A083=1*A008+2*A064+2*A039+1*A050+0.25*A012;A084=0.25*A070+0.25*A001+0.5*A010+1.5*A038;A085=2*A079+2*A023+0.5*A057;A086=2*A041+2*A011+0.25*A005+0.25*A069;A087=0.5*A045;A088=0.5*A038;A089=0.5*A064;A090=2*A024;A091=2*A001+1*A049+2*A018+0.25*A044+0.5*A031;A092=1.5*A006;A093=2*A074+2*A089+1.5*A033+2*A057;A094=1.5*A027+0.25*A037;A095=0.5*A024+0.5*A035+0.5*A011+2*A028+2*A031;A096=1.5*A040;A097=0.25*A038+1*A002+1*A016;A098=2*A046+1*A044;A099=0.5*A023;A100=0.5*A002;A101=1.5*A046;A102=1.5*A007;A103=0.5*A014+0.5*A019;A104=1.5*A028+0.25*A011+1*A048+2*A002;A105=1.5*A001;A106=2*A006;A107=2*A062+0.5*A008;A108=0.5*A071;A109=0.5*A037;A110=0.5*A011+1*A045+0.25*A035+2*A038+0.25*A034;A111=3*A024;A112=0.5*A061;A113=0.5*A038+0.5*A043+0.5*A097+2*A039;A114=2*A028;A115=2*A032+1.5*A002;A116=2*A039+1.5*A026+0.25*A096+1.5*A033+2*A028;A117=2*A021+1*A025+1.5*A022+0.5*A069+0.25*A029;A118=0.5*A028+1.5*A025;A119=0.5*A039+0.25*A043+0.5*A009+2*A026;A120=0.25*A014+1.5*A013+2*A022+1*A007+0.25*A018;A121=3*A027;A122=1.5*A022+2*A115+1*A013;A123=2*A060+0.25*A034+2*A098+0.25*A012;A124=0.5*A008+0.5*A042;A125=1.5*A038;A126=1*A030+1.5*A031+2*A044;A127=1*A035+0.5*A029;A128=0.25*A020+0.5*A042;A129=0.25*A114+1*A003+2*A026;A130=1.5*A078+0.5*A121;A131=0.5*A041+0.25*A013+1*A004+1*A037+0.25*A064;A132=2*A034;A133=0.25*A013+1.5*A002;A134=3*A026;A135=0.5*A036+1*A027+1*A049+2*A046;A136=1.5*A128;A137=2*A110;A138=0.25*A006+1.5*A018+1*A094;A139=2*A036;A140=2*A047+0.25*A017+2*A005+1.5*A030+1.5*A033;A141=2*A007;A142=0.5*A129;A143=1.5*A032+0.25*A109+2*A050+1*A027;A144=0.25*A095+1*A029;A145=1*A014+0.5*A037+0.25*A134+0.5*A029+0.25*A044;A146=3*A095;A147=1.5*A011+0.5*A038+0.25*A009;A148=0.25*A022+1.5*A102+0.5*A004;A149=1.5*A025;A150=0.25*A002+0.5*A013+0.25*A068+2*A032;A151=0.5*A081+2*A122+1.5*A017+1.5*A006+0.25*A015;A152=1*A012+1.5*A129+0.25*A046+2*A014;A153=2*A005;A154=1*A113+1.5*A023+0.5*A033+0.5*A001;A155=0.25*A109+1*A029;A156=0.25*A022+1*A119+0.5*A143+1.5*A019;A157=1.5*A019+1.5*A032+0.25*A012+0.25*A040;A158=1.5*A016;A159=2*A043;A160=1.5*A064;A161=0.5*A028+1*A009+2*A143+1.5*A039+1*A044;A162=1.5*A044;A163=1.5*A023+1.5*A002;A164=2*A045;A165=2*A034+1.5*A007+1*A046;A166=0.5*A049+2*A027+1*A019+1.5*A034;A167=1.5*A148+2*A045+1.5*A141+0.5*A019;A168=0.5*A047+0.25*A034+0.25*A152+0.5*A003+1*A041;A169=1.5*A050+2*A043+0.25*A086+1.5*A031;A170=3*A040;A171=0.25*A007+1*A020+1.5*A016+1*A008+0.25*A012;A172=0.25*A018+0.25*A042+0.25*A040+0.25*A067+2*A029;A173=0.5*A100+2*A032+2*A018+2*A027+2*A043;A174=3*A011;A175=3*A007;A176=0.25*A107+0.5*A008+1.5*A103+1*A037+1*A045;A177=2*A026+0.5*A155+0.25*A069+0.25*A006;A178=1*A019+0.5*A048;A179=1*A101+1.5*A041+1*A009;A180=1*A009+0.25*A131+1*A003+0.5*A027+0.5*A042;A181=0.25*A036+0.5*A015+2*A040;A182=2*A041+0.25*A002+1*A044;A183=2*A115;A184=0.25*A052+0.25*A038+0.5*A020+0.25*A016+0.25*A029;A185=2*A034;A186=0.5*A002;A187=1.5*A053+1.5*A029;A188=1.5*A002+1.5*A017;A189=1.5*A018;A190=0.25*A002+0.5*A045;A191=0.25*A046+2*A063;A192=1*A004+0.5*A039+2*A017+0.5*A028;A193=0.5*A022+1.5*A028;A194=0.5*A018+1*A044;A195=0.5*A039+2*A021+1*A041+1*A022+0.5*A014;A196=1.5*A098+0.5*A036+0.25*A023+0.25*A012;A197=1.5*A045+0.25*A002+1.5*A016+2*A039;A198=3*A024;A199=2*A038+2*A018+2*A045;A200=2*A040+0.25*A061+0.5*A007+1.5*A080+0.25*A043;A201=1*A038+1*A045+0.5*A029;A202=1*A046+0.25*A045+1.5*A031;A203=0.25*A023+1*A006;A204=1.5*A030+1*A021;A205=0.5*A022+2*A020;A206=0.25*A016+2*A018+1*A023;A207=1*A047+1.5*A165+0.25*A015+1*A180+2*A030;A208=2*A169;A209=0.25*A163+1*A012+0.25*A006+1.5*A022;A210=0.25*A036+0.25*A020;A211=1*A028+1*A031+0.25*A046+0.25*A030+1.5*A115;A212=0.5*A037+2*A030+1.5*A064;A213=2*A040;A214=1*A045+0.5*A025+0.25*A033+0.5*A011;A215=0.25*A034+1.5*A041;A216=1.5*A003+0.25*A037+2*A036+0.5*A035+2*A015;A217=0.5*A074;A218=0.5*A040;A219=0.5*A027;A220=1.5*A035;A221=0.25*A129+1*A033+0.5*A074+0.5*A004;A222=0.5*A189+0.5*A001+1.5*A005;A223=0.5*A177+1*A029;A224=0.5*A036+0.5*A017+1.5*A025+2*A002;A225=2*A048+1.5*A017+0.5*A003+2*A002;A226=0.5*A041+0.5*A031+1*A045+0.5*A004;A227=1*A040+1.5*A022+1*A031;A228=0.25*A064+2*A009+1*A047+0.25*A049;A229=1*A008+0.25*A016;A230=1*A038+1*A229+1.5*A010+0.5*A013+2*A179;A231=0.25*A004+0.25*A009+0.25*A036+2*A114+1*A078;A232=2*A046+1*A049+1*A035+0.5*A212+1*A008;A233=3*A146;A234=1.5*A015;A235=0.5*A017+1.5*A008+0.5*A031+2*A034;A236=2*A009+1*A218;A237=0.25*A079+1.5*A132+1.5*A037+0.5*A024+0.25*A018;A238=0.25*A020+1*A032+2*A011+0.25*A041+0.25*A026;A239=2*A051+0.5*A022;A240=1.5*A039;A241=1*A041+2*A012+1.5*A028;A242=2*A085;A243=0.5*A237+0.25*A038+0.25*A049+0.25*A044;A244=1.5*A193;A245=1*A050+2*A045;A246=3*A007;A247=0.5*A041;A248=2*A031;A249=1.5*A001;A250=2*A040+0.25*A034+0.25*A041+1*A016;A251=0.25*A035+0.5*A007;A252=1*A062+2*A048;A253=2*A178;A254=1*A038+0.5*A050+0.5*A065+1.5*A120+1.5*A099;A255=1*A009+2*A016+1*A057;A256=1.5*A030+0.25*A143+1.5*A033+1*A027;A257=2*A127+2*A225+1*A011;A258=0.5*A040;A259=0.25*A045+0.25*A073;A260=0.25*A100+1*A076+0.25*A037+1*A001+1.5*A012;A261=1.5*A046+1.5*A230+0.25*A020;A262=1.5*A013+0.5*A039+0.5*A010+0.25*A038+0.25*A043;A263=0.5*A016+1*A034;A264=2*A004+0.5*A144+1.5*A040+0.25*A011+1.5*A032;A265=1.5*A031+2*A022;A266=1.5*A201+1.5*A014;A267=1.5*A033;A268=0.25*A046+0.5*A043;A269=0.5*A095+0.25*A037+1.5*A020+1.5*A001;A270=2*A017;A271=1*A103+2*A255;A272=2*A047;A273=0.25*A048+0.25*A027+0.5*A042+2*A022+2*A034;A274=0.25*A005+1.5*A048+1.5*A004+2*A204+2*A030;A275=0.5*A019;A276=1*A159+2*A167+1*A030+0.5*A195+0.5*A036;A277=1.5*A150+1*A006;A278=1.5*A028+1*A039+0.25*A016+1.5*A027;A279=0.25*A140+1.5*A036+1.5*A238;A280=1.5*A026+0.5*A194;A281=0.5*A031+1*A011;A282=2*A009;A283=0.5*A042+0.5*A084+0.25*A119;A284=1*A014+0.25*A047+1.5*A043+1*A206+0.25*A024;A285=3*A025;A286=3*A222;A287=0.25*A055+1.5*A008+1*A136+1.5*A030+0.5*A001;A288=0.25*A027+2*A040+1*A002+2*A030;A289=0.25*A014+1*A030;A290=1*A034+1.5*A036;A291=0.5*A038;A292=0.5*A023+1.5*A039+1.5*A012+0.5*A036+2*A042;A293=0.25*A031+2*A036+0.5*A098;A294=0.25*A007+2*A075+1*A043+1.5*A017;A295=1*A041+0.5*A014+1*A038;A296=0.25*A019+1*A032+2*A015;A297=1*A182+1*A017;A298=1*A003+1.5*A049;A299=0.25*A018+0.5*A005+0.25*A010+0.25*A014+1.5*A050;A300=1*A008+1*A015+0.5*A037+0.25*A017+1*A010"

VOL_BPS_R6 = {'A001': 20.52, 'A002': 37.17, 'A003': 32.93, 'A004': 44.6, 'A005': 19.24, 'A006': 30.35, 'A007': 30.65, 'A008': 45.11, 'A009': 25.08, 'A010': 34.86, 'A011': 31.57, 'A012': 27.51, 'A013': 22.61, 'A014': 35.37, 'A015': 33.92, 'A016': 29.66, 'A017': 29.0, 'A018': 20.5, 'A019': 45.39, 'A020': 46.56, 'A021': 28.31, 'A022': 46.71, 'A023': 35.75, 'A024': 19.66, 'A025': 31.84, 'A026': 35.8, 'A027': 29.07, 'A028': 31.27, 'A029': 43.1, 'A030': 41.06, 'A031': 41.33, 'A032': 18.9, 'A033': 38.74, 'A034': 34.54, 'A035': 30.98, 'A036': 36.18, 'A037': 30.58, 'A038': 45.44, 'A039': 21.29, 'A040': 37.04, 'A041': 38.77, 'A042': 38.95, 'A043': 39.33, 'A044': 19.6, 'A045': 44.08, 'A046': 20.74, 'A047': 33.66, 'A048': 36.12, 'A049': 36.96, 'A050': 32.92}

GROUPS_R6 = "AG01=2*A061,2*A091,1.5*A105|100,50,150,1.6,8;AG02=6*A151,4*A257,3*A122|100,50,150,1.5,7.5;AG03=2*A071,2*A081,1.5*A152|100,50,150,0.7,3.5;AG04=4*A093,2*A074,2*A264|100,50,150,0.75,3.75;AG05=4.5*A286,3*A083,2.25*A160|100,50,150,1.48,7.4;AG06=2*A106,1.5*A092,1.5*A151|100,50,150,1.63,8.15;AG07=12.75*A276,6.38*A167,3*A175|100,50,150,0.65,3.25;AG08=1.5*A235,1.5*A261,1.5*A287|100,50,150,1.12,5.6;AG09=3*A261,2*A228,2*A230|100,50,150,0.6,3;AG10=2.25*A261,1.5*A230,1*A300|100,50,150,1.66,8.3;AG11=4.5*A233,3*A107,3*A174|100,50,150,0.72,3.6;AG12=3.25*A123,2*A241,1.5*A060|100,50,150,1.42,7.1;AG13=8.5*A242,4.25*A085,2.25*A254|100,50,150,1.63,8.15;AG14=2*A152,1.5*A065,1.5*A266|100,50,150,1.83,9.15;AG15=2*A216,2*A296,1.5*A073|100,50,150,0.61,3.05;AG16=4*A271,2*A255,1.5*A158|100,50,150,1.98,9.9;AG17=3*A257,2*A072,2*A192|100,50,150,0.62,3.1;AG18=2.25*A286,2*A091,2*A173|100,50,150,0.61,3.05;AG19=2.25*A071,2*A253,1.5*A054|100,50,150,1.66,8.3;AG20=2*A205,1.5*A269,1*A171|100,50,150,0.99,4.95;AG21=4.5*A065,3*A191,2.25*A254|100,50,150,1.25,6.25;AG22=3*A151,3*A254,2*A120|100,50,150,1.48,7.4;AG23=4.12*A242,2.06*A085,2*A077|100,50,150,1.44,7.2;AG24=4.5*A233,3*A111,3*A198|100,50,150,1.25,6.25;AG25=3*A285,1.5*A065,1.5*A118|100,50,150,1.79,8.95;AG26=3*A134,3*A152,2*A119|100,50,150,1.59,7.95;AG27=3*A121,2*A161,2*A166|100,50,150,1.28,6.4;AG28=18*A233,6*A146,4*A231|100,50,150,0.6,3;AG29=2*A058,2*A172,1.5*A187|100,50,150,1.31,6.55;AG30=5*A274,2*A207,2*A212|100,50,150,0.71,3.55;AG31=18*A233,6*A146,3*A208|100,50,150,0.85,4.25;AG32=8*A151,4*A122,4*A183|100,50,150,1.7,8.5;AG33=4*A123,2*A060,1.5*A093|100,50,150,2,10;AG34=3*A056,3*A207,3*A237|100,50,150,1.2,6;AG35=4.5*A233,2*A257,1.5*A146|100,50,150,1.06,5.3;AG36=3*A123,2*A061,2*A139|100,50,150,0.63,3.15;AG37=6*A294,3*A071,3*A075|100,50,150,1.7,8.5;AG38=4*A137,2*A093,2*A110|100,50,150,1.13,5.65;AG39=9*A242,4.5*A085,2.25*A079|100,50,150,1.04,5.2;AG40=4*A123,3*A170,2*A060|100,50,150,1.04,5.2;AG41=6.75*A065,4.5*A191,4.5*A261|100,50,150,1.08,5.4;AG42=2*A292,1.5*A066,1.5*A071|100,50,150,1.74,8.7;AG43=4*A208,2*A159,2*A169|100,50,150,1.5,7.5;AG44=4*A107,2*A062,2*A123|100,50,150,1.87,9.35;AG45=4*A276,2*A137,2*A164|100,50,150,0.54,2.7;AG46=6*A261,4*A123,3*A196|100,50,150,1.85,9.25;AG47=4.88*A187,3.25*A053,3*A123|100,50,150,0.8,4;AG48=4*A257,3*A200,2*A080|100,50,150,0.58,2.9;AG49=9*A065,6*A107,6*A191|100,50,150,0.79,3.95;AG50=9*A065,6*A191,5*A254|100,50,150,0.6,3"

ROSTER_R6 = {"UU9Y": 0.560, "FR3J": 0.556, "CJ2K": 0.537, "AC8U": 0.510, "QH3B": 0.508, "VZ2N": 0.510,
             "SV6O": 0.495, "WC8J": 0.498, "ZB2X": 0.497, "CE3M": 0.434, "TJ3G": 0.435, "TN8B": 0.452}
import time as _time  # wall clock: the row inside the interval from market["closes_at"]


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


def _num(v):
    """float(v), or NaN for None / non-numeric / non-finite values (never raises)."""
    try:
        x = float(v)
    except Exception:
        return float("nan")
    return x if math.isfinite(x) else float("nan")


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
    def __init__(self,
                 # --- reservation price
                 w_alpha=1.0, skew_bps=6.0, unwind_w=0.0, through_max_bps=40.0, limit_hi_bps=25.0, lim_lo_bps=3.0,
                 # --- margin: competitive learner (Kaplan-Meier on rival quotes) or fixed edge
                 learner=True, edge_bps=2.0, grid_lo=-40, grid_hi=40, prior_n=20.0, prior_lo=-5.0, prior_hi=15.0,
                 forget=0.9995, tie_win=0.5, min_value_bps=0.0,
                 # --- points: value of a filled order (currency) and of notional (bps)
                 order_bonus=3.0, vol_bonus_bps=3.0,
                 # --- limits
                 cap_frac=0.97, hedge_frac=0.99, end_intervals=6, end_frac=0.9,
                 # --- signal
                 horizon=5, prior_strength=600.0, new_prior_strength=40.0, learn=True, vol_scale=1.0, alpha_scale=1.0,
                 roster=None,
                 # --- exchange alpha book
                 book=True, book_gamma=0.75, book_frac=1.0, book_min=2, book_formula=True, book_rows=(0,), book_lambda=0.5, book_chunks=3,
                 # --- hedging mode: "limits" (only for limits) or "flatten" (every fill hedged at once)
                 hedge_mode="limits",
                 # --- fair value: "own" (screen less tracked impact), "blend" (formula products: mix with legs formula) or
                 #     "hybrid" (anchor every product on robust formula-implied legs; tracked fair may deviate by hyb_clip_bps)
                 fair_mode='hybrid', blend=0.5, hyb_clip_bps=4.0, hyb_gap_bps=2.0, hyb_iters=3, hyb_huber=2.5, hyb_leg_w=0.1,
                 # --- events: scale capacity on products exposed to an announced window; event_mode "informed" = customers'
                 #     sides include the event jump (the RFQ signal is scaled up and lands on the event leg), "off" = diffusion only
                 event_scale=1.0, event_pad=0, event_mode="off", event_j2=2.0,
                 # --- fade: trade against other dealers' impact when the screen is beyond fair x e^(m +- (fee + margin))
                 fade=True, fade_margin_bps=5.0, fade_k=0.5, fade_min=2, fade_until=2,
                 # --- impact tracking: price changes without a new price_version are dealers' impact
                 impact_track=True, book_vs_screen=False,
                 # --- horizon profile: expected move per lag learned online (prior: flat over `horizon`)
                 profile_learn=True, profile_lags=10, profile_prior=60.0,
                 # --- impact decay: expected decay of a trade with a lognormal half-life (sigma hl_sigma); 0 = exponential
                 hl_sigma=0.4, impact_ages=240, unc_z=1.0,
                 # --- crowd: others' impact in our signal's direction, relative to our own book trading
                 crowd_w=0.0, crowd_alpha=0.1, crowd_max=8.0,
                 # --- bonus budget: realised flow PnL (fill vs fair `horizon` intervals later) may fall at most
                 #     bonus_budget per interval below zero; beyond that the bonuses fade out (None = off)
                 bonus_budget=30.0, budget_band=20.0,
                 # --- bonus upside: while realised flow PnL per interval is positive, bonuses grow by
                 # (flow PnL per interval) / bonus_up_scale, up to bonus_up x (1.0 = no upside)
                 bonus_up=1.0, bonus_up_scale=30.0,
                 # --- latency: at an interval's first row only ingest the RFQs (no quotes), so book orders leave sooner
                 fast_row0=True,
                 # --- safety: stop quoting, book and fade at this many max-risk breaches (11th breach halts the bot;
                 # one fill can add several: the product plus each of its groups)
                 breach_stop=5,
                 # --- clock: the live engine issues a new price_version for impact updates too. A clock tick moves
                 # (nearly) every independent product, an impact update only the traded ones: classify each update by
                 # the share of independent products that moved, and take the row from closes_at and the wall clock
                 clock_detect=True, clock_frac=0.5, wall_clock=True,
                 # --- speed: on impact-only updates (no new RFQs, same position) reuse the last quotes
                 quote_cache=True,
                 # --- crowd adaptation from our own results: every book trade is marked to fair book_adapt_h intervals
                 # later; the decayed average markout (bps of notional) scales the book by 1 + markout / book_adapt_bps,
                 # inside [book_scale_min, book_scale_max] (a crowded exchange shrinks the book, a quiet one grows it)
                 book_adapt=True, book_adapt_h=5, book_adapt_bps=10.0, book_adapt_hl=40.0, book_adapt_min=20000.0,
                 book_scale_min=0.2, book_scale_max=1.5):
        _kw = dict(locals())
        _kw.pop("self", None)
        self._kw = _kw
        self.breach_stop = int(breach_stop)
        self.clock_detect = bool(clock_detect); self.clock_frac = float(clock_frac); self.wall_clock = bool(wall_clock)
        self.n_clock = 0; self.n_impact = 0                       # diagnostics: updates classified each way
        self.quote_cache = bool(quote_cache); self._qc = None; self.last_impact_upd = False
        self.book_adapt = bool(book_adapt); self.ba_h = max(1, int(book_adapt_h)); self.ba_bps = max(1e-6, float(book_adapt_bps))
        self.ba_dec = 0.5 ** (1.0 / max(float(book_adapt_hl), 1.0)); self.ba_min = float(book_adapt_min)
        self.bs_lo = float(book_scale_min); self.bs_hi = float(book_scale_max)
        self.bk_pending = []; self.bk_new = []; self.bk_num = 0.0; self.bk_den = 0.0; self.bscale = 1.0
        self.q_up = self.q_dn = self.q_gup = self.q_gdn = None     # worst-case fills of the live quotes (this interval)
        self.w_alpha = w_alpha; self.skew_bps = skew_bps; self.unwind_w = unwind_w
        self.through_max_bps = through_max_bps; self.limit_hi_bps = limit_hi_bps; self.lim_lo_bps = lim_lo_bps
        self.learner = learner; self.edge_bps = edge_bps
        self.E = np.arange(grid_lo, grid_hi + 1, 1.0)
        self.prior_n, self.prior_lo, self.prior_hi = prior_n, prior_lo, prior_hi
        self.forget = forget; self.tie_win = tie_win; self.min_value_bps = min_value_bps
        self.order_bonus = order_bonus; self.vol_bonus_bps = vol_bonus_bps
        self.cap_frac = cap_frac; self.hedge_frac = hedge_frac; self.end_intervals = end_intervals; self.end_frac = end_frac
        self.horizon = horizon; self.prior_strength = prior_strength; self.new_prior_strength = new_prior_strength
        self.learn = learn; self.vol_scale = vol_scale; self.alpha_scale = alpha_scale
        self.roster = dict(ROSTER_R6 if roster is None else roster)
        self.book = book; self.book_gamma = book_gamma; self.book_frac = book_frac; self.book_min = book_min
        self.book_formula = book_formula; self.book_rows = tuple(book_rows)
        self.book_lambda = book_lambda    # book orders: average fill at most fair x e^(lambda (|m| - fee)); None = no limit
        self.book_chunks = book_chunks    # split each book order into this many limit-priced chunks
        self.expect_pos = None
        self.hedge_mode = hedge_mode
        self.fair_mode = fair_mode; self.blend = blend
        self.hyb_clip = hyb_clip_bps * 1e-4; self.hyb_gap = hyb_gap_bps * 1e-4; self.hyb_iters = int(hyb_iters)
        self.hyb_huber = hyb_huber; self.hyb_leg_w = hyb_leg_w; self.legs_hat = None
        self.event_scale = event_scale; self.event_pad = event_pad
        self.event_mode = event_mode; self.event_j2 = event_j2
        self.fade = fade; self.fade_margin = fade_margin_bps * 1e-4; self.fade_k = fade_k; self.fade_min = fade_min
        self.fade_until = int(fade_until); self.screen = None
        self.impact_track = impact_track; self.book_vs_screen = book_vs_screen
        self.profile_learn = profile_learn; self.J = max(int(profile_lags), int(horizon))
        self.profile_prior = profile_prior
        self.hl_sigma = hl_sigma; self.AGES = int(impact_ages); self.unc_z = unc_z
        self.crowd_w = crowd_w; self.crowd_alpha = crowd_alpha; self.crowd_max = crowd_max
        self.crowd = 0.0; self.c_others = None; self.c_own = 0.0; self.c_sign = None; self.c_pend = None
        self.bonus_budget = bonus_budget; self.budget_band = budget_band
        self.bonus_up = max(1.0, float(bonus_up)); self.bonus_up_scale = max(1e-6, float(bonus_up_scale))
        self.fast_row0 = fast_row0
        self.flow_pnl = 0.0; self.fl_pending = []; self.bmul = 1.0; self.k0 = None
        self.c_prior = np.array([SQRT_2_PI / math.sqrt(horizon) if j < horizon else 0.0 for j in range(self.J)])
        self.c = self.c_prior.copy()
        self.p_num = np.zeros(self.J); self.p_den = np.zeros(self.J); self.p_ints = 0
        self.p_hist = {}                  # interval -> (product idx, signal units, sigma_p)
        self.lf_start = {}                # interval -> log fair at its first call
        self.km = {}; self.surv = {}; self.qlog = {}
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
        spec = market["products"]

        def g(key, d):
            out = []
            for p in prods:
                v = spec[p].get(key, d)
                out.append(float(d if v is None else v))
            return np.array(out)

        self.tick = g("tick_size", 0.01); self.lot = g("lot_size", 1.0)
        self.liq = g("liquidity", 1e9); self.hl = g("impact_half_life", 10.0)
        # non-positive or non-finite liquidity / half-life would divide by zero in the impact model
        self.liq = np.where(np.isfinite(self.liq) & (self.liq > 0), self.liq, 1e9)
        self.hl = np.where(np.isfinite(self.hl) & (self.hl > 0), np.maximum(self.hl, 0.5), 10.0)
        self.fee = g("fee_rate", 0.0); self.fee_u = g("fee_per_unit", 0.0)
        self.il = g("interval_max_long", 1e9); self.ish = g("interval_max_short", 1e9)
        self.sl = g("max_long", 1e9); self.ssh = g("max_short", 1e9)
        self.mr = g("max_risk", 1e9)
        # missing limit fields must never mean "no limit". R6 specs: interval = 2 x session, max_risk = 3 x session;
        # with no session limit either, assume the smallest R6 product (5 / 10 / 15).
        BIG = 1e8
        self.sl = np.where(self.sl >= BIG, np.where(self.il < BIG, self.il / 2.0, 5.0), self.sl)
        self.ssh = np.where(self.ssh >= BIG, np.where(self.ish < BIG, self.ish / 2.0, 5.0), self.ssh)
        self.il = np.where(self.il >= BIG, 2.0 * self.sl, self.il)
        self.ish = np.where(self.ish >= BIG, 2.0 * self.ssh, self.ish)
        self.mr = np.where(self.mr >= BIG, 1.5 * np.minimum(self.il, self.ish), self.mr)
        self.tradable = np.array([bool(spec[p].get("tradable_against_exchange", True)) for p in prods])
        groups = None
        try:
            if _risk_groups is not None:
                groups = _risk_groups(market)
        except Exception:
            groups = None
        if not groups:
            groups = market.get("groups") or market.get("risk_groups")
        groups = self._norm_groups(groups)
        emb = parse_groups(GROUPS_R6)
        if not groups:
            groups = emb
        else:
            # a live group without a limit field takes the embedded R6 group's limits (same members and weights)
            key = lambda gr: tuple(sorted((p, round(float(w), 9)) for p, w in gr["weights"].items()))
            by_w = {key(gr): gr for gr in emb}
            for gr in groups:
                e = by_w.get(key(gr))
                for f in ("interval_limit", "limit", "max_risk"):
                    if gr.get(f, 1e9) >= 1e8:
                        gr[f] = e[f] if e is not None else min(gr.get("interval_limit", 1e9), 100.0)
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
        self.var_int = 10.0 * vol ** 2
        info = {}
        try:
            info = _round_info(market) if _round_info is not None else (market.get("round") or {})
        except Exception:
            info = market.get("round") or {}
        if not isinstance(info, dict):
            info = market.get("round") if isinstance(market.get("round"), dict) else {}
        try:
            self.n_int = int(info.get("NUM_INTERVALS", 400) or 400)
        except Exception:
            self.n_int = 400
        try:
            self.max_breaches = int(info.get("MAX_BREACHES", 10) or 10)
        except Exception:
            self.max_breaches = 10
        self.BUF = 32
        self.A = np.zeros((self.BUF, m))               # expected log return of each leg during interval (mod BUF)
        self.Aev = np.zeros((self.BUF, m))             # expected event jump landing at the START of interval (mod BUF)
        self.seen = set()
        self.last_k = None
        self.row = 0
        self.own_I = np.zeros(n)                       # estimated outstanding log impact (ours, + others' if tracked)
        # impact by birth row (ring of AGES rows) and its expected remaining fraction by age
        self.Rimp = np.zeros((n, self.AGES)); self.grow = 0
        ages = np.arange(self.AGES) * 0.5
        if self.hl_sigma > 0:
            z, w = np.polynomial.hermite_e.hermegauss(15)
            w = w / w.sum()
            h = self.hl[:, None] * np.exp(self.hl_sigma * z[None, :] - self.hl_sigma ** 2 / 2)   # n x nodes
            dec = 0.5 ** (ages[None, None, :] / h[:, :, None])
            self.Fdec = np.einsum('k,nka->na', w, dec)
            self.Vdec = np.maximum(np.einsum('k,nka->na', w, dec ** 2) - self.Fdec ** 2, 0.0)
        else:
            self.Fdec = 0.5 ** (ages[None, :] / self.hl[:, None])
            self.Vdec = np.zeros_like(self.Fdec)
        self.I_sd = np.zeros(n)
        self.own_dec = 0.5 ** (0.5 / self.hl)
        self.own_only = np.zeros(n)                    # impact of our own trades only (same decay model)
        self.Rown = np.zeros((n, self.AGES))
        self.last_version = None; self.exp_screen = None; self.k_version = None
        self.vscale = 1.0; self.vacc = 0.0; self.last_k_seen = None
        self.fair = None
        self.pending = []
        self.cstats = {}
        # direct-legs formula for the blended fair
        self.D = np.zeros((n, n))
        for p, f in rules.items():
            for q, w in f.items():
                self.D[self.ix[p], self.ix[q]] = w
        self.gap = np.zeros(n)                         # EWMA of log(price / legs formula) for formula products
        # events: exposure of each product to each announced event leg
        self.events = []
        try:
            evs = _price_events(market) if _price_events is not None else (market.get("events") or [])
        except Exception:
            evs = market.get("events") or []
        if isinstance(evs, dict):
            evs = list(evs.values())
        for e in evs if isinstance(evs, (list, tuple)) else []:
            try:
                p = e.get("product_id")
                if p in self.iix:
                    self.events.append((self.iix[p], int(e.get("first_interval") or 0), int(e.get("last_interval") or 0),
                                        float(e.get("mean_abs_pct") or 0.0)))
            except Exception:
                continue
        self.ready = True

    @staticmethod
    def _norm_groups(groups):
        """Groups as a list of {"weights": {product: w}, "interval_limit", "limit", "max_risk", ...}, whatever shape the
        engine uses (list of dicts, dict keyed by group id, entries with "products"/"members" instead of "weights")."""
        if not groups:
            return []
        if isinstance(groups, dict):
            groups = [dict(v, group_id=k) if isinstance(v, dict) else None for k, v in groups.items()]
        out = []
        for gr in groups if isinstance(groups, (list, tuple)) else []:
            try:
                if not isinstance(gr, dict):
                    continue
                w = gr.get("weights") or gr.get("products") or gr.get("members")
                if isinstance(w, (list, tuple)):
                    w = {str(x[0]): float(x[1]) for x in w} if w and isinstance(w[0], (list, tuple)) else None
                if not isinstance(w, dict) or not w:
                    continue
                g2 = dict(gr); g2["weights"] = {str(p): float(v) for p, v in w.items()}
                for key in ("interval_limit", "limit", "max_risk"):
                    v = g2.get(key)
                    g2[key] = float(v) if v is not None else 1e9
                out.append(g2)
            except Exception:
                continue
        return out

    # ------------------------------------------------------------------------------------------------------------
    def _update(self, market, portfolio):
        k = int(market.get("interval_id", 0) or 0)
        ver = market.get("price_version")
        try:
            ver = int(ver) if ver is not None else None
        except Exception:
            ver = None
        new_interval = k != self.last_k
        if new_interval:
            self.expect_pos = None             # customer fills land at the match: start a new reconciliation
            self.q_up = self.q_dn = self.q_gup = self.q_gdn = None   # last interval's quotes are matched: in positions now
            if self.last_k is not None:
                for kk in range(self.last_k, k):
                    self.A[kk % self.BUF] = 0.0
                    self.Aev[kk % self.BUF] = 0.0
            self.last_k = k
            if self.forget < 1.0:
                for a in self.km.values():
                    a[0] *= self.forget; a[1] *= self.forget
                self.surv = {}
            if len(self.qlog) > 20000:
                self.qlog = {}
        px = market.get("prices") or {}
        screen = np.array([_num(px.get(p)) for p in self.prods])
        # classify this update: clock tick (most independent products moved) or impact update (only traded ones)
        newer = ver is not None and self.last_version is not None and ver > self.last_version
        clock_upd, impact_upd = True, False
        if self.clock_detect and newer and not new_interval and self.exp_screen is not None:
            li = self.ind_rows
            a, b = screen[li], self.exp_screen[li]
            okc = np.isfinite(a) & np.isfinite(b) & (a > 0) & (b > 0)
            if okc.sum() >= 5:
                mv = np.abs(np.log(np.where(okc, a, 1.0) / np.where(okc, b, 1.0))) > 0.6 * self.tick[li] / np.where(okc, a, 1.0)
                frac = float(mv[okc].mean())
                clock_upd = frac >= self.clock_frac
                impact_upd = not clock_upd
        row_t = None
        if self.wall_clock:
            try:
                cl = market.get("closes_at"); isec = market.get("interval_seconds")
                if cl is not None and isec:
                    isec = float(isec)
                    row_t = int(min(max((isec - max(float(cl) - _time.time(), 0.0)) / (isec / 10.0), 0.0), 9.0))
            except Exception:
                row_t = None
        if self.clock_detect and newer and not new_interval:
            # impact decays in clock time: count clock rows only (skipped updates included through the wall clock)
            if clock_upd:
                steps = max((row_t - self.row) if row_t is not None else 1, 1)
                self.n_clock += 1
            else:
                steps = 0
                self.n_impact += 1
        else:
            # clock and impact decay: by price_version steps when available, else by calls
            if new_interval and ver is not None and self.k_version is not None and ver > self.k_version:
                vpi = (ver - self.k_version) / max(k - (self.last_k_seen or k - 1), 1)
                # more than ~10 versions per interval: versions also move on trades; rescale steps to rows
                self.vscale = 1.0 if vpi <= 10.5 else 10.0 / vpi
            if ver is not None and self.last_version is not None:
                self.vacc += max(ver - self.last_version, 0) * self.vscale
                steps = int(self.vacc)
                self.vacc -= steps
            else:
                steps = 0 if (self.last_version is None and ver is not None) else (1 if not new_interval else 1)
            if ver is None and not new_interval:
                steps = 0          # without versions the hedge-call clock (_tick) decays
        if steps:
            self._imp_advance(min(steps, 20))
        if new_interval:
            self.k_version = ver
            self.last_k_seen = k
            self.row = 0
        elif self.clock_detect and newer:
            if clock_upd:
                self.row = int(min(row_t if row_t is not None else self.row + 1, 9))
        elif ver is not None and self.k_version is not None:
            self.row = int(min(max((ver - self.k_version) * self.vscale, 0), 9))
        if self.impact_track and ver is not None and self.exp_screen is not None and (
                ver == self.last_version or impact_upd):
            ok = np.isfinite(screen) & np.isfinite(self.exp_screen) & (self.exp_screen > 0) & (screen > 0)
            chg = np.zeros(len(screen))
            chg[ok] = np.log(screen[ok] / self.exp_screen[ok])
            thr = 0.6 * self.tick / np.maximum(np.where(ok, screen, 1.0), 1e-9)
            chg[np.abs(chg) < thr] = 0.0
            self._imp_add(chg)
            if self.c_others is not None:
                self.c_others += chg
        self.last_impact_upd = bool(impact_upd)
        self.last_version = ver
        self.exp_screen = screen.copy()
        self.screen = screen
        if new_interval:
            self._resolve(k)
            if self.k0 is None:
                self.k0 = k
            if self.fl_pending and self.fair is not None:
                keep = []
                for item in self.fl_pending:
                    if item[0] <= k:
                        _, ii, sq, pr = item
                        if np.isfinite(self.fair[ii]):
                            self.flow_pnl += sq * (self.fair[ii] - pr)
                    else:
                        keep.append(item)
                self.fl_pending = keep
            if self.book_adapt and self.fair is not None:
                self._book_markouts(k)
            if self.bonus_budget:
                slack = self.flow_pnl + self.bonus_budget * (k - self.k0)
                self.bmul = 1.0 if slack >= 0 else max(0.0, 1.0 + slack / (self.bonus_budget * self.budget_band))
                if self.bonus_up > 1.0 and slack >= 0 and k > self.k0:
                    rate = self.flow_pnl / (k - self.k0)          # realised flow PnL per interval
                    if rate > 0:
                        self.bmul = min(self.bonus_up, 1.0 + rate / self.bonus_up_scale)
            if self.c_sign is not None and self.c_others is not None and self.c_own > 1e-9:
                ratio = float((self.c_others * self.c_sign).sum()) / self.c_own
                ratio = min(max(ratio, 0.0), self.crowd_max)
                self.crowd = (1 - self.crowd_alpha) * self.crowd + self.crowd_alpha * ratio
            self.c_others = np.zeros(len(self.prods)); self.c_own = 0.0; self.c_sign = None
            if self.profile_learn:
                self._learn_profile(k, screen * np.exp(-self.own_I))
        fair = screen * np.exp(-self.own_I)
        if self.fair_mode == "cheat" and market.get("_fair_true"):
            ft = market["_fair_true"]
            fair = np.array([float(ft.get(p, np.nan)) for p in self.prods])
        if self.fair_mode == "hybrid":
            fair = self._hybrid(fair)
        if self.fair_mode == "blend":
            legs = self.D @ np.where(np.isfinite(fair), fair, 0.0)
            ok = ~self.is_ind & (legs > 0) & np.isfinite(fair)
            g = np.log(np.where(ok, fair / np.where(legs > 0, legs, 1.0), 1.0))
            self.gap = np.where(ok, 0.9 * self.gap + 0.1 * g, self.gap)
            alt = legs * np.exp(self.gap)
            fair = np.where(ok, (1 - self.blend) * fair + self.blend * alt, fair)
        bad = ~np.isfinite(fair) | (fair <= 0)
        if bad.any() and self.fair is not None:
            fair[bad] = self.fair[bad]
        bad = ~np.isfinite(fair) | (fair <= 0)
        if bad.any():                                   # no usable estimate yet: the screen, else unquotable (NaN)
            okS = np.isfinite(screen) & (screen > 0)
            fair[bad] = np.where(okS[bad], screen[bad], np.nan)
        self.fair = fair
        # projections use a finite stand-in for unpriced products so one missing price cannot poison every leg
        okF = np.isfinite(fair) & (fair > 0)
        fs = np.where(okF, fair, 1.0)
        fi = fs[self.ind_rows]
        beta = self.W * fi[None, :] / np.maximum(fs[:, None], 1e-9)
        beta[~okF] = 0.0
        beta[:, ~okF[self.ind_rows]] = 0.0
        self.beta = np.nan_to_num(beta, nan=0.0, posinf=0.0, neginf=0.0)
        self.var_p = (self.beta ** 2) @ self.var_int
        return k


    def _hybrid(self, tr):
        """Robust (Huber) weighted LS of all products' tracked prices on the independent legs (formula products pin
        each leg within ~2 bps), then every product's fair = formula-implied anchor x e^(clip(tracked deviation))."""
        ok = np.isfinite(tr) & (tr > 0)
        if ok.sum() < len(self.indep):
            return tr
        y = np.where(ok, tr, 0.0)
        w0 = np.where(ok, 1.0 / (np.where(ok, tr, 1.0) * self.hyb_gap), 0.0)
        w0[self.ind_rows] *= self.hyb_leg_w             # a leg's own (possibly crowd-impacted) screen
        W = self.W
        est = self.legs_hat
        if est is None or not np.all(np.isfinite(est)):
            est = np.where(ok[self.ind_rows], tr[self.ind_rows], 1.0)
        for _ in range(max(self.hyb_iters, 1)):
            fit = W @ est
            res = np.where(ok & (fit > 0), np.log(np.where(ok, y, 1.0) / np.maximum(fit, 1e-12)) / self.hyb_gap, 0.0)
            hw = np.minimum(1.0, self.hyb_huber / np.maximum(np.abs(res), 1e-9))
            w = w0 * hw
            A = W * w[:, None]
            AtA = A.T @ A + 1e-9 * np.eye(W.shape[1])
            new = np.linalg.solve(AtA, A.T @ (y * w))
            if not np.all(np.isfinite(new)) or np.any(new <= 0):
                break
            est = new
        self.legs_hat = est
        anchor = W @ est
        good = ok & (anchor > 0)
        dev = np.clip(np.log(np.where(good, tr, 1.0) / np.where(good, anchor, 1.0)), -self.hyb_clip, self.hyb_clip)
        return np.where(good, anchor * np.exp(dev), tr)

    def _event_parts(self, k):
        """Extra variance per leg from announced events that may land inside (k, k + horizon], and their landings."""
        h = self.horizon
        ev = np.zeros(len(self.indep)); parts = []
        for j, a, b, mu in self.events:
            Ls = [L for L in range(max(a, k + 1), min(b, k + h) + 1)]
            if not Ls or mu <= 0:
                continue
            p = len(Ls) / max(b - a + 1, 1)
            v = p * self.event_j2 * (mu / 100.0) ** 2
            ev[j] += v
            parts.append((j, v, Ls))
        return ev, parts

    # ---- impact estimate by birth row
    def _imp_eval(self):
        age = (self.grow - np.arange(self.AGES)) % self.AGES
        F = self.Fdec[:, age]
        self.own_I = (self.Rimp * F).sum(1)
        if self.fade:
            self.own_only = (self.Rown * F).sum(1)
        self.I_sd = np.sqrt((self.Rimp ** 2 * self.Vdec[:, age]).sum(1))

    def _imp_advance(self, steps):
        steps = int(min(steps, self.AGES))
        for _ in range(steps):
            self.grow += 1
            self.Rimp[:, self.grow % self.AGES] = 0.0
            self.Rown[:, self.grow % self.AGES] = 0.0
        self._imp_eval()

    def _imp_add(self, vec):
        self.Rimp[:, self.grow % self.AGES] += vec
        self.own_I = self.own_I + vec

    def _imp_add_one(self, i, a):
        self.Rimp[i, self.grow % self.AGES] += a
        self.own_I[i] += a

    def _tick(self):
        if self.last_version is None and self.row < 9:
            self.row += 1
            self._imp_advance(1)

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
                if np.isfinite(d) and d != 0:
                    st = self.cstats.setdefault(c, [0.0, 0.0])
                    st[0] += 1.0 if (d > 0) == (s > 0) else 0.0
                    st[1] += 1.0
            else:
                keep.append(item)
        self.pending = keep

    def _ingest(self, orders, k):
        new = [o for o in orders if o.get("order_id") not in self.seen]
        if not new:
            return
        idx = []; amp = []
        lf = np.log(np.maximum(self.fair, 1e-12))
        for o in new:
            self.seen.add(o.get("order_id"))
            i = self.ix.get(o.get("product_id"))
            if i is None:
                continue
            c = o.get("customer_id")
            s = 1.0 if o.get("side") == "BUY" else -1.0
            a = 2.0 * self._x(c) - 1.0
            if self.learn:
                self.pending.append((k + self.horizon, c, i, s, lf[i]))
            if a == 0.0:
                continue
            idx.append(i); amp.append(s * a)
        if len(self.seen) > 200000:
            self.seen = set(o.get("order_id") for o in orders)
        if not idx:
            return
        idx = np.array(idx); amp = np.array(amp) * self.alpha_scale
        B = self.beta[idx]
        vp = np.maximum(self.var_p[idx], 1e-12)
        sig = np.sqrt(vp)
        unit = amp * sig                                  # signal in units of one interval's sd of the product
        evd = None
        if self.event_mode == "informed" and self.events:
            ev, parts = self._event_parts(k)
            if parts:
                h = float(self.horizon)
                vtot = h * vp + (B ** 2) @ ev
                unit = unit * np.sqrt(h * vp / np.maximum(vtot, 1e-18))          # the diffusion share shrinks
                amp_tot = amp * SQRT_2_PI * np.sqrt(vtot)                          # E|move| incl. the jump (Gaussian approx)
                tot_e = (B * ev[None, :] / vtot[:, None] * amp_tot[:, None]).sum(0)
                evd = (ev, parts, tot_e)
        proj = B * self.var_int[None, :] / vp[:, None] * unit[:, None]
        tot = proj.sum(0)
        if evd is not None:
            ev, parts, tot_e = evd
            for j, v, Ls in parts:
                amt = tot_e[j] * v / max(ev[j], 1e-18) / len(Ls)
                for L in Ls:                                  # lands at the start of L: after the match of L - 1
                    self.Aev[L % self.BUF, j] += amt
        for j in range(self.J):
            if self.c[j] != 0.0:
                self.A[(k + j) % self.BUF] += tot * self.c[j]
        if self.profile_learn:
            h = self.p_hist.get(k)
            if h is None:
                self.p_hist[k] = (idx, amp, sig)
            else:
                self.p_hist[k] = (np.concatenate([h[0], idx]), np.concatenate([h[1], amp]), np.concatenate([h[2], sig]))


    def _learn_profile(self, k, fair_now):
        """Per-lag regression of realised per-interval log returns on the signals of earlier RFQs."""
        ok = np.isfinite(fair_now) & (fair_now > 0)
        lf = np.where(ok, np.log(np.where(ok, fair_now, 1.0)), np.nan)
        self.lf_start[k] = lf
        prev = self.lf_start.get(k - 1)
        if prev is not None:
            r = lf - prev                                  # return over interval k-1
            for tau in range(k - self.J, k):
                h = self.p_hist.get(tau)
                if h is None:
                    continue
                j = k - 1 - tau
                idx, u, sg = h
                rr = r[idx]
                m = np.isfinite(rr)
                if m.any():
                    self.p_num[j] += float((u[m] * rr[m] / sg[m]).sum())
                    self.p_den[j] += float((u[m] ** 2).sum())
            self.p_ints += 1
            if self.p_ints >= 5:
                w = self.profile_prior * (self.p_den.sum() / max(self.p_ints * self.J, 1)) + 1e-12
                self.c = (self.c_prior * w + self.p_num) / (w + self.p_den)
                self.c = np.maximum(self.c, 0.0)
        for kk in [kk for kk in self.lf_start if kk < k - self.J - 1]:
            del self.lf_start[kk]
        for kk in [kk for kk in self.p_hist if kk < k - self.J]:
            del self.p_hist[kk]

    def _expected(self, k, from_now=False):
        last = min(k + self.J, self.n_int + 1)
        M = np.zeros(len(self.indep))
        for kk in range(k + 1, last + 1):
            M += self.A[kk % self.BUF]
        if from_now:
            M += self.A[k % self.BUF] * max(0.0, (10 - self.row) / 10.0)
        if self.event_mode == "informed" and self.events:
            for kk in range(k + 1, last + 1):              # jumps still to land (one at the start of k has landed)
                M += self.Aev[kk % self.BUF]
        return M

    def _event_factor(self, k):
        """Capacity multiplier per product (1 = normal) around announced event windows."""
        if not self.events or self.event_scale >= 1.0:
            return None
        lf = np.ones(len(self.indep))
        for j, a, b, _ in self.events:
            if a - self.event_pad <= k <= b:
                lf[j] = self.event_scale
        if (lf == 1.0).all():
            return None
        # a product is exposed through any leg in a window, by its share of variance
        share = (self.beta ** 2 * self.var_int[None, :]) / np.maximum(self.var_p[:, None], 1e-12)
        return 1.0 - share @ (1.0 - lf)

    # ------------------------------------------------------------------------------------------------------------
    def _km_arrays(self, c):
        a = self.km.get(c)
        if a is None:
            nb = len(self.E)
            ev = np.zeros(nb); ce = np.zeros(nb)
            mk = (self.E >= self.prior_lo) & (self.E <= self.prior_hi)
            ev[mk] = self.prior_n / max(mk.sum(), 1)
            a = [ev, ce]
            self.km[c] = a
        return a

    def _bin(self, e):
        return int(min(max(round(e - self.E[0]), 0), len(self.E) - 1))

    def _survival(self, c):
        """P(we beat the best rival quote) at each grid edge e (Kaplan-Meier on rival edges, right-censored)."""
        s = self.surv.get(c)
        if s is not None:
            return s
        ev, ce = self._km_arrays(c)
        tot = ev + ce
        at_risk = np.cumsum(tot[::-1])[::-1]
        h = np.where(at_risk > 1e-9, ev / np.maximum(at_risk, 1e-9), 0.0)
        S = np.cumprod(1.0 - h)                    # P(rival edge > e_j)
        S_prev = np.concatenate(([1.0], S[:-1]))   # P(rival edge >= e_j)
        s = S + self.tie_win * (S_prev - S)
        self.surv[c] = s
        return s

    def on_customer_result(self, result):
        try:
            info = self.qlog.pop(result.get("order_id"), None)
            if info is None:
                return None
            c, buy, f, e_us = info[:4]
            if result.get("traded") and len(info) > 4 and result.get("price") is not None:
                self.fl_pending.append(((self.last_k or 0) + self.horizon, info[4],
                                        -info[5] if buy else info[5], float(result["price"])))
            if not self.learner:
                return None
            ev, ce = self._km_arrays(c)
            if result.get("traded"):
                if e_us is not None:
                    ce[self._bin(e_us)] += 1.0
            elif result.get("status") == "filled" and result.get("price") is not None and f > 0:
                p = float(result["price"])
                e = (p / f - 1.0) * 1e4 if buy else (1.0 - p / f) * 1e4
                ev[self._bin(e)] += 1.0
            elif e_us is not None:
                ce[self._bin(e_us)] += 1.0
            self.surv.pop(c, None)
        except Exception:
            pass
        return None

    # ------------------------------------------------------------------------------------------------------------
    def _limits(self, k, closing=False):
        if closing or k > self.n_int - self.end_intervals:
            left = max(self.n_int - k, 0)
            w = left / max(self.end_intervals, 1)
            lo = self.end_frac * self.sl * (1 - w) + self.cap_frac * self.il * w
            sh = self.end_frac * self.ssh * (1 - w) + self.cap_frac * self.ish * w
            return np.minimum(lo, self.cap_frac * self.il), np.minimum(sh, self.cap_frac * self.ish)
        return self.cap_frac * np.minimum(self.il, self.mr), self.cap_frac * np.minimum(self.ish, self.mr)

    def _glimits(self, k, closing=False):
        """Group caps for new risk: cap_frac x min(interval limit, max_risk), tapered to end_frac x the session limit
        over the last end_intervals (as _limits does for products)."""
        base = self.cap_frac * np.minimum(self.g_il, self.g_mr)
        if closing or k > self.n_int - self.end_intervals:
            w = max(self.n_int - k, 0) / max(self.end_intervals, 1)
            return np.minimum(self.end_frac * self.g_l * (1 - w) + base * w, base)
        return base

    def _breaches(self, portfolio):
        """Max-risk breaches so far: the sdk's count or the portfolio's own field, whichever is larger."""
        n = 0
        if _breach_count is not None:
            try:
                n = int(_breach_count(portfolio) or 0)
            except Exception:
                n = 0
        pf = portfolio or {}
        for key in ("breach_count", "breaches", "max_risk_breaches", "n_breaches"):
            v = pf.get(key) if isinstance(pf, dict) else None
            if isinstance(v, (int, float)) and math.isfinite(v):
                n = max(n, int(v))
            elif isinstance(v, (list, tuple)):
                n = max(n, len(v))
        return n

    def _maybe_reset(self, market):
        """A new session in the same object (interval id went back): rebuild all state from the constructor args."""
        try:
            k = int(market.get("interval_id", 0) or 0)
        except Exception:
            return
        if self.ready and self.last_k is not None and k < self.last_k:
            self.__init__(**self._kw)

    def quote(self, orders, market, portfolio):
        try:
            self._maybe_reset(market)
            return self._quote(orders, market, portfolio)
        except Exception:
            self.failed += 1
            try:
                return {o.get("order_id"): None for o in orders}
            except Exception:
                return {}

    def _quote(self, orders, market, portfolio):
        if not orders:
            return {}
        if not self.ready:
            self._setup(market)
        k = self._update(market, portfolio)
        self._ingest(orders, k)
        if self.fast_row0 and self.row == 0 and self.last_version is not None:
            return {}                         # quotes from the next price update; matching uses the latest quote
        if self._breaches(portfolio) >= min(self.breach_stop, self.max_breaches - 1):
            return {o.get("order_id"): None for o in orders}
        posd = (portfolio or {}).get("positions") or {}
        pos = np.nan_to_num(np.array([_num(posd.get(p, 0.0)) for p in self.prods]))
        # an impact-only update (others' trades) leaves fair, the signal and our position unchanged: reuse the quotes
        okey = (k, len(orders))
        if (self.quote_cache and self.last_impact_upd and self._qc is not None and self._qc[0] == okey
                and np.array_equal(self._qc[1], pos)):
            return dict(self._qc[2])
        M = self._expected(k)
        mp = self.beta @ M
        lim_l, lim_s = self._limits(k)
        ef = self._event_factor(k)
        if ef is not None:
            lim_l = lim_l * ef; lim_s = lim_s * ef
        fair = self.fair
        E = self.E
        cust_ok = np.clip((self.limit_hi_bps - E) / max(self.limit_hi_bps - self.lim_lo_bps, 1e-9), 0.0, 1.0)
        rows = []
        for o in orders:
            i = self.ix.get(o.get("product_id"))
            if i is None or not np.isfinite(fair[i]):
                rows.append(None); continue
            q = float(o["quantity"])
            buy = o["side"] == "BUY"
            d = -q if buy else q
            f = fair[i]
            V = f * (1.0 + self.w_alpha * mp[i])
            L = self.il[i] if d > 0 else self.ish[i]
            skew = self.skew_bps * 1e-4 * f * (pos[i] + d / 2.0) / max(L, 1.0)
            R = V - skew
            hc = f * (self.fee[i] + (q + 1.0) / (2.0 * self.liq[i])) + self.fee_u[i]
            uw = 1.0 if self.hedge_mode == "flatten" else self.unwind_w
            uc = self.unc_z * self.I_sd[i] * f
            Rb = (R + uw * hc + uc) if buy else (R - uw * hc - uc)
            c = o.get("customer_id")
            if self.learner:
                price = f * (1 + E * 1e-4) if buy else f * (1 - E * 1e-4)
                val = (price - Rb) if buy else (Rb - price)
                bonus = self.bmul * (self.order_bonus + self.vol_bonus_bps * 1e-4 * q * price)
                obj = (q * val + bonus) * (self._survival(c) * cust_ok)
                okm = (q * val + bonus >= self.min_value_bps * 1e-4 * f * q) & (E >= -self.through_max_bps)
                obj = np.where(okm, obj, -np.inf)
                jb = int(np.argmax(obj))
                if not np.isfinite(obj[jb]) or obj[jb] <= 0:
                    rows.append(None); continue
                px = float(price[jb]); score = float(obj[jb]); e_us = float(E[jb])
            else:
                bonus = self.bmul * ((self.order_bonus / q) + f * self.vol_bonus_bps * 1e-4)
                if buy:
                    px = max(Rb + f * self.edge_bps * 1e-4 - bonus, f * (1 - self.through_max_bps * 1e-4))
                    if px > f * (1 + self.limit_hi_bps * 1e-4):
                        rows.append(None); continue
                else:
                    px = min(Rb - f * self.edge_bps * 1e-4 + bonus, f * (1 + self.through_max_bps * 1e-4))
                    if px < f * (1 - self.limit_hi_bps * 1e-4):
                        rows.append(None); continue
                score = ((px - Rb) if buy else (Rb - px)) * q
                e_us = ((px / f - 1) if buy else (1 - px / f)) * 1e4
            rows.append((o["order_id"], i, d, px, score, buy, c, f, e_us))
        order_idx = sorted([j for j, r in enumerate(rows) if r is not None], key=lambda j: -rows[j][4])
        up = np.zeros(len(self.prods)); dn = np.zeros(len(self.prods))
        gup = np.zeros(len(self.g_il)); gdn = np.zeros(len(self.g_il))
        gpos = self.G @ pos
        g_lim = self._glimits(k)
        out = {o["order_id"]: None for o in orders}
        for j in order_idx:
            oid, i, d, px, score, buy, c, f, e_us = rows[j]
            if d > 0:
                if pos[i] + up[i] + d > lim_l[i]:
                    continue
            elif pos[i] - dn[i] + d < -lim_s[i]:
                continue
            ok = True
            gs = self.groups_of[i]
            for gk in gs:
                cc = self.G[gk, i] * d
                if cc > 0 and gpos[gk] + gup[gk] + cc > g_lim[gk]:
                    ok = False; break
                if cc < 0 and gpos[gk] - gdn[gk] + cc < -g_lim[gk]:
                    ok = False; break
            if not ok:
                continue
            if d > 0:
                up[i] += d
            else:
                dn[i] -= d
            for gk in gs:
                cc = self.G[gk, i] * d
                if cc > 0:
                    gup[gk] += cc
                else:
                    gdn[gk] -= cc
            out[oid] = round_quote(px, self.tick[i], "BUY" if buy else "SELL")
            self.qlog[oid] = (c, buy, f, e_us, i, abs(d))
        # worst case of the live quote set (each call replaces the previous set): exchange trades placed before the
        # match (fade, book) must leave room for all of it
        self.q_up, self.q_dn, self.q_gup, self.q_gdn = up, dn, gup, gdn
        self._qc = (okey, pos.copy(), dict(out))
        return out

    # ------------------------------------------------------------------------------------------------------------
    def hedge(self, market, portfolio):
        try:
            self._maybe_reset(market)
            return self._hedge(market, portfolio)
        except Exception:
            self.failed += 1
            return []

    def _allowed(self, i, s, pos, cap_p, cap_g, quotes=False):
        """Largest q >= 0 such that a trade of s*q (s = +-1) on product i leaves the product inside cap_p and every
        group inside cap_g, or (if already beyond) no further beyond. quotes=True also counts the worst case of the
        live quotes in the same direction (they can all fill at the match, after this trade)."""
        best = 1e18
        qa = self.q_up is not None and quotes
        a0 = pos[i] + ((self.q_up[i] if s > 0 else -self.q_dn[i]) if qa else 0.0)
        terms = [(a0, s, cap_p)]
        for g in self.groups_of[i]:
            b = s * self.G[g, i]
            a = float(self.G[g] @ pos)
            if qa:
                a += self.q_gup[g] if b > 0 else -self.q_gdn[g]
            terms.append((a, b, cap_g[g]))
        for a, b, C in terms:
            if b == 0:
                continue
            if abs(a) > C:
                lim = (-2.0 * a / b) if (a * b < 0) else 0.0
            elif b > 0:
                lim = (C - a) / b
            else:
                lim = (a + C) / (-b)
            best = min(best, max(lim, 0.0))
        return best

    def _trade(self, trades, i, qty, pos, book=False, limit=None):
        s = 1.0 if qty > 0 else -1.0
        q = abs(qty)
        if book:
            # book and fade trades stay inside cap_frac x the interval limits of the product and its groups (tapered
            # toward the session limits at the end), leaving room for every live quote to fill
            cap_p = self.cap_frac * min(self.il[i] if s > 0 else self.ish[i], self.mr[i])
            cap_g = self._glimits(self.last_k or 0)
        else:
            cap_p = 0.999 * self.mr[i]
            cap_g = 0.999 * self.g_mr
        q = min(q, self._allowed(i, s, pos, cap_p, cap_g, quotes=book))
        q = float(int(q / self.lot[i] + 1e-9) * self.lot[i])
        if q <= 0 or not self.tradable[i]:
            return
        side = "BUY" if s > 0 else "SELL"
        if limit is None:
            trades.append((self.prods[i], side, q))
        else:
            nc = max(1, min(int(self.book_chunks), int(q // 2)))
            base = int(q // nc); rem = int(q - base * nc)
            for c in range(nc):
                qc = float(base + (1 if c < rem else 0))
                if qc > 0:
                    trades.append((self.prods[i], side, qc, float(limit)))
        self._imp_add_one(i, s * q / self.liq[i])
        self.own_only[i] += s * q / self.liq[i]
        self.Rown[i, self.grow % self.AGES] += s * q / self.liq[i]
        if self.exp_screen is not None:
            self.exp_screen[i] *= math.exp(s * q / self.liq[i])
        pos[i] += s * q

    def _reconcile(self, pos, new_interval):
        if self.expect_pos is not None and not new_interval and getattr(self, "c_pend", None) is not None:
            miss0 = self.expect_pos - pos
            filled = np.where(np.sign(self.c_pend) * (self.c_pend - miss0) > 0, self.c_pend - miss0, 0.0)
            self.c_own += float((np.abs(filled) / self.liq).sum())
            self.c_pend = None
        if self.expect_pos is not None and not new_interval:
            miss = self.expect_pos - pos            # units we traded for that did not fill
            j = np.nonzero(np.abs(miss) > 0.5)[0]
            if len(j):
                d = np.zeros(len(self.own_I)); d[j] = -miss[j] / self.liq[j]
                self._imp_add(d)
                self.own_only += d
                self.Rown[:, self.grow % self.AGES] += d
                if self.exp_screen is not None:
                    self.exp_screen[j] *= np.exp(-miss[j] / self.liq[j])
                # book trades that did not fill (limit rejected) are not marked out
                left = miss.copy()
                for idx in reversed(self.bk_new):
                    e = self.bk_pending[idx] if idx < len(self.bk_pending) else None
                    if e is None:
                        continue
                    jj = e[1]
                    if abs(left[jj]) > 0.5 and e[2] * left[jj] > 0:
                        cut = math.copysign(min(abs(e[2]), abs(left[jj])), e[2])
                        e[4] *= (1.0 - cut / e[2]) if e[2] else 0.0
                        e[2] -= cut; left[jj] -= cut
        self.bk_new = []
        self.expect_pos = None

    def _book_markouts(self, k):
        """Mark book trades due this interval to the current fair; update the decayed markout and the book scale."""
        if not self.bk_pending:
            return
        self.bk_num *= self.ba_dec; self.bk_den *= self.ba_dec
        keep = []
        for e in self.bk_pending:
            if e[0] <= k:
                _, i, dq, est, fee = e
                f = self.fair[i]
                if dq != 0 and np.isfinite(f) and f > 0:
                    self.bk_num += dq * (f - est) - fee
                    self.bk_den += abs(dq) * est
            else:
                keep.append(e)
        if len(keep) != len(self.bk_pending):
            self.bk_new = []              # indices into the old list are no longer valid
        self.bk_pending = keep
        if self.bk_den >= self.ba_min:
            mk = 1e4 * self.bk_num / self.bk_den
            self.bscale = min(max(1.0 + mk / self.ba_bps, self.bs_lo), self.bs_hi)

    def _hedge(self, market, portfolio):
        if not self.ready:
            self._setup(market)
        k_prev = self.last_k
        k = self._update(market, portfolio)
        self._tick()
        closing = bool(market.get("closing"))
        posd = (portfolio or {}).get("positions") or {}
        pos = np.nan_to_num(np.array([_num(posd.get(p, 0.0)) for p in self.prods]))
        self._reconcile(pos, k != k_prev)
        act = market.get("active_orders")
        if act and not closing:
            self._ingest(act, k)              # idempotent; covers the case where quote() was not called first
        trades = []
        if self.hedge_mode == "flatten" and not closing:
            # every product back to the book's alpha target (0 without the book) at once
            tgt = self._targets(k) if self.book else np.zeros(len(pos))
            for i in np.nonzero(np.abs(pos - tgt) >= 1)[0]:
                self._trade(trades, i, tgt[i] - pos[i], pos)
            return trades
        if closing:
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
        if len(self.g_il):
            if closing:
                glim = self.end_frac * self.g_l
            else:
                glim = np.minimum(self.hedge_frac * np.minimum(self.g_il, self.g_mr),
                                  self._glimits(k) / self.cap_frac * self.hedge_frac)
            gpos = self.G @ pos
            for gk in np.nonzero(np.abs(gpos) > glim + 1e-9)[0]:
                ex = abs(gpos[gk]) - glim[gk]
                sgn = 1.0 if gpos[gk] > 0 else -1.0
                members = [i for i in np.nonzero(self.G[gk])[0] if self.G[gk, i] * pos[i] * sgn > 0]
                members.sort(key=lambda i: -abs(self.G[gk, i] * pos[i]))
                for i in members:
                    if ex <= 1e-9:
                        break
                    w = abs(self.G[gk, i])
                    units = min(abs(pos[i]), math.ceil(ex / w))
                    self._trade(trades, i, -units if pos[i] > 0 else units, pos)
                    ex -= units * w
        # risk-adding trading (fade, book) stops once breaches build up; the limit hedges above always go out, and a
        # failure in fade or book never discards them
        risk_ok = self._breaches(portfolio) < min(self.breach_stop, self.max_breaches - 1)
        faded = set()
        if risk_ok and self.fade and not closing and self.screen is not None and k <= self.n_int - self.fade_until:
            n0 = len(trades); p_save = pos.copy()
            try:
                Mf = self._expected(k, from_now=True)
                mpf = np.nan_to_num(self.beta @ Mf)
                okf = np.isfinite(self.screen) & (self.screen > 0) & np.isfinite(self.fair) & (self.fair > 0)
                I = np.where(okf, np.log(np.where(okf, self.screen, 1.0) / np.where(okf, self.fair, 1.0)), 0.0)
                I_oth = I - self.own_only                 # fade other dealers' impact, never our own (no self round trips)
                thr = self.fee + self.fade_margin + self.unc_z * self.I_sd
                sell = np.maximum(0.0, np.minimum(I - mpf - thr, I_oth))      # the part of the overshoot the others caused
                buy = np.maximum(0.0, np.minimum(mpf - I - thr, -I_oth))
                amt = np.nan_to_num(np.where(okf, sell - buy, 0.0))
                for i in np.nonzero(amt != 0.0)[0]:
                    s_ = -1.0 if amt[i] > 0 else 1.0
                    q = math.floor(self.fade_k * self.liq[i] * abs(amt[i]))
                    if q < self.fade_min:
                        continue
                    lim = self.fair[i] * math.exp(mpf[i] - s_ * thr[i])
                    if not (math.isfinite(lim) and lim > 0):
                        continue
                    self._trade(trades, i, s_ * q, pos, book=True, limit=lim)
                    faded.add(int(i))
            except Exception:
                self.failed += 1
                del trades[n0:]; pos[:] = p_save; faded = set()
        if risk_ok and self.book and not closing and self.row in self.book_rows:
            n0 = len(trades); p_save = pos.copy()
            try:
                tgt = np.nan_to_num(self._targets(k))
                cand = np.arange(len(self.prods)) if self.book_formula else self.ind_rows
                mp = np.nan_to_num(self._mp_book)
                self.c_sign = np.sign(mp)
                pos0 = pos.copy()
                for i in cand:
                    if faded and int(i) in faded:
                        continue
                    if not (np.isfinite(self.fair[i]) and self.fair[i] > 0):
                        continue
                    t = tgt[i]
                    lim = None
                    if self.book_lambda is not None:
                        a = max(abs(mp[i]) - self.fee[i], 0.0) * self.book_lambda
                        lim = self.fair[i] * math.exp(a if t > 0 else -a)
                    before = pos[i]
                    if t > 0 and t - pos[i] >= self.book_min:
                        self._trade(trades, i, t - pos[i], pos, book=True, limit=lim)
                    elif t < 0 and t - pos[i] <= -self.book_min:
                        self._trade(trades, i, t - pos[i], pos, book=True, limit=lim)
                    dq = pos[i] - before
                    if self.book_adapt and dq != 0 and np.isfinite(self.screen[i]) and self.screen[i] > 0:
                        # expected average fill: the screen walked by half the order, plus the fee
                        est = float(self.screen[i] * math.exp(dq / (2.0 * self.liq[i])))
                        fee = float(self.fee[i] * est * abs(dq) + self.fee_u[i] * abs(dq))
                        self.bk_pending.append([k + self.ba_h, int(i), float(dq), est, fee])
                        self.bk_new.append(len(self.bk_pending) - 1)
                self.c_pend = pos - pos0            # intended book trades; counted when reconciled (limits may reject)
            except Exception:
                self.failed += 1
                del trades[n0:]; pos[:] = p_save
        self.expect_pos = pos.copy() if trades else None
        return trades

    def _targets(self, k):
        """Alpha-book target per product: liquidity x (expected move - fee) / gamma, inside book_frac x limits."""
        M = self._expected(k, from_now=True)
        mp = self.beta @ M
        self._mp_book = mp.copy()
        if self.book_vs_screen:
            mp = mp - self.own_I            # we buy at the screen = fair x e^I
        lim_l, lim_s = self._limits(k)
        ef = self._event_factor(k)
        if ef is not None:
            lim_l = lim_l * ef; lim_s = lim_s * ef
        a = np.maximum(np.abs(mp) - self.fee, 0.0)
        t = self.liq * a / (self.book_gamma * (1.0 + self.crowd_w * self.crowd)) * (self.bscale if self.book_adapt else 1.0)
        t = np.where(mp > 0, np.minimum(t, self.book_frac * lim_l), -np.minimum(t, self.book_frac * lim_s))
        if not self.book_formula:
            t = np.where(self.is_ind, t, 0.0)
        return np.trunc(t)
