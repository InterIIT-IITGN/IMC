"""Team 3089, Round 5 hem_v3 = Harsh's strategy_r5_v2 (alpha book + alpha-priced flow, held aligned fills) + a self-calibration
gate on the customer-flow alpha.

Gate (new): at each interval start the bot records its own predicted base move over the next 10 ticks (remaining impact
window, in tick-sd units); at the next interval start it regresses the realised base move on it (all 50 bases pooled),
beta = (Sxy + K) / (Sxx + K) with K = gate_k0 x the mean per-interval Sxx (prior beta = 1), and scales every use of the
flow drift by clip(beta, 0, 1). Where the impact model is right (history replay, synthflow) beta stays ~1 and the bot is
strategy_r5_v2; where the live flow behaves differently it switches the flow alpha off and keeps the gap book
(plain synth: B loses ~250k/session on the flow alpha). Everything else is Harsh's code.

Original docstring:
strategy_r5_v2 (team 3089, Round 5): alpha book + ALPHA-PRICED customer flow held as extra inventory.

Concept (round5/harsh/README.md has the evidence). Different from harsh_r5_v2 in how customer flow is treated:
1. Same signal truth as the data: expected move of each product = remaining customer-impact drift of its base legs
   (mapped through the resolved formula) - formula gap (AR(1) reversion). Positions: +-limit in the sign of the
   expected move with a fee/noise hysteresis (expected PnL is linear in each position, limits are per product).
2. Customer fills are NOT limited by the position limits, only checked at interval boundaries, and fills happen right
   after a boundary. A fill in the direction the alpha book already wants is therefore extra exposure we can hold for
   most of the next interval (trimmed back to the limit `trim_tick` price updates into the interval, before the next
   check). Every RFQ is priced at its value to us: units x (expected move over the hold, if aligned; the one-tick move
   and the fee to undo it, if not) + shadow prices for orders and notional. Dumb customers' RFQs are aligned with their
   own impact, so the bot wins them at positive expected PnL; smart ones are bought only as cheap points.
3. Winning-subsidy distribution learnt online per (price bucket, size); the bid is the quantile that maximises
   expected value. Spend cap on the pure-points part tied to gross PnL.

Standard library + numpy + rfq.sdk only, no file I/O, every method wrapped in try/except.
"""
import math
import re

import numpy as np

try:
    from rfq.sdk import round_quote
except Exception:  # pragma: no cover
    round_quote = None

# ---- embedded constants (train rows 0-1800 only; round5/harsh/build_constants.py) ----
RULES = """
P001|LAST_PRICE
P002|LAST_PRICE
P003|LAST_PRICE
P004|LAST_PRICE
P005|LAST_PRICE
P006|LAST_PRICE
P007|LAST_PRICE
P008|LAST_PRICE
P009|LAST_PRICE
P010|LAST_PRICE
P011|LAST_PRICE
P012|LAST_PRICE
P013|LAST_PRICE
P014|LAST_PRICE
P015|LAST_PRICE
P016|LAST_PRICE
P017|LAST_PRICE
P018|LAST_PRICE
P019|LAST_PRICE
P020|LAST_PRICE
P021|LAST_PRICE
P022|LAST_PRICE
P023|LAST_PRICE
P024|LAST_PRICE
P025|LAST_PRICE
P026|LAST_PRICE
P027|LAST_PRICE
P028|LAST_PRICE
P029|LAST_PRICE
P030|LAST_PRICE
P031|LAST_PRICE
P032|LAST_PRICE
P033|LAST_PRICE
P034|LAST_PRICE
P035|LAST_PRICE
P036|LAST_PRICE
P037|LAST_PRICE
P038|LAST_PRICE
P039|LAST_PRICE
P040|LAST_PRICE
P041|LAST_PRICE
P042|LAST_PRICE
P043|LAST_PRICE
P044|LAST_PRICE
P045|LAST_PRICE
P046|LAST_PRICE
P047|LAST_PRICE
P048|LAST_PRICE
P049|LAST_PRICE
P050|LAST_PRICE
P051|P007 - 0.5*P020 + 312.66
P052|0.5*P051 + 1.5*P049 + 0.5*P013 + 16.75
P053|1.5*P051 + 2*P033 + 1.5*P005 + 1.5*P011
P054|P022 + 0.25*P004 + 0.5*P030 + 1.5*P052
P055|0.5*P053 + 0.25*P044 + 2*P024 + 1.5*P014
P056|0.5*P041 + 1.5*P051 + 2*P031 + rand(-10, 10)
P057|1.5*P055 + 0.25*P017 + P039 + 1.5*P012 + 1.5*P053
P058|P054 + 0.5*P053 + 14.43
P059|1.5*P058 + 0.5*P029 + 32.08
P060|0.5*P006 + 0.25*P056 + 0.25*P058 + 2*P009
P061|P034 + 0.5*P055 + P057 + P037 + 0.25*P044
P062|P037 - P051 + 1319.9
P063|0.5*P010 + 1.5*P059 + 0.5*P055 + 0.5*P049 + 2*P050
P064|2*P038 + rand(-5, 5)
P065|0.25*P059 + 0.25*P051
P066|P033 + 2*P040 + 0.25*P031 + rand(0, 10)
P067|P034 - 0.25*P060 + 946.75
P068|0.25*P022 + 2*P060 + 0.25*P066
P069|1.5*P055 + P002
P070|0.5*P065 + 1.5*P060 + 2*P007 + 0.5*P014
P071|2*P047 + 0.5*P012
P072|0.25*P006 + 1.5*P001 + 0.25*P066
P073|3*P001
P074|P050 + 0.5*P059 + P022 + 33.07
P075|0.25*P067 + 2*P066 + 2*P074 + 0.5*P072
P076|0.25*P026 + P054 + P002 + 2*P007 + 0.25*P033 + rand(0, 10)
P077|0.25*P062 + 0.25*P032 + 19.75
P078|1.5*P071
P079|2*P014
P080|2*P044 + 2*P028 + 2*P014
P081|P080 - 0.25*P015 + 7.94
P082|P002 + P045 + 0.25*P010 + rand(-10, 10)
P083|0.25*P013 + 0.5*P020 + 2*P022 + 0.25*P053 + 1.5*P016
P084|1.5*P052 + 0.25*P081 + P015 + 9.99
P085|3*P003
P086|0.25*P049 + 0.25*P063 + P002
P087|P044 + 0.5*P011 + 1.5*P018 + 0.5*P064 + 27.34 + rand(0, 63)
P088|0.25*P034 + 0.5*P047 + 1.5*P064
P089|2*P009 + 0.5*P005 + 1.5*P077 + 45.26 + rand(-10, 10)
P090|2*P046 + 2*P056 + P051 + P073 + 15.3
P091|1.5*P034 + P053 + 1.5*P017 + 1.5*P001 + P025 + 23.84
P092|P045 + 1.5*P050
P093|1.5*P039 + 0.5*P042 + 1.5*P012 + 1.5*P015 + 10.89
P094|3*P021
P095|P094 + 0.25*P093 + P084 + 36.82
P096|1.5*P016 + 2*P021 + 0.5*P031 + 2*P068 + P053
P097|1.5*P014 + 0.5*P062 + 1.5*P091 + P046
P098|P041 - 0.25*P078 + 680.03
P099|P052 + P067
P100|3*P011
P101|0.5*P008
P102|1.5*P021 + 2*P066 + 0.25*P014 + 18.16
P103|P096 - 0.25*P020 + 10.44
P104|0.25*P005 + 2*P066 + 0.5*P013 + 1.5*P057 + 1.5*P031 + 27.39
P105|0.25*P041 + 1.5*P081 + 0.25*P030 + rand(-5, 5)
P106|1.5*P012 + 0.5*P011
P107|2*P105 + 1.5*P096 + 2*P002 + P075
P108|2*P039 + 0.25*P023 + P030
P109|2*P021
P110|2*P003 + 2*P086 + P106 + 1.5*P107 + 13.88
P111|0.5*P011 + 1.5*P012 + 2*P063 + P078
P112|P103 - 0.5*P082 + 13.23
P113|1.5*P084 + P045
P114|P030 + P093 + rand(-5, 5)
P115|0.25*P018 + 0.25*P088 + P022 + 0.25*P004
P116|2*P103 + 1.5*P023 + rand(0, 20)
P117|P014 - 0.5*P021 + 138.49
P118|P037 + 0.5*P020 + 0.5*P033
P119|0.25*P005 + 0.25*P063 + 1.5*P037 + 46.6
P120|3*P078 + rand(-105, 105)
P121|2*P068 + 0.5*P107 + 2*P097
P122|P037 - 0.5*P106 + 582.24 + rand(-29, 29)
P123|0.5*P041 + 0.5*P039 + P046 + 0.25*P031 + 2*P043
P124|1.5*P040 + P022 + 0.25*P061 + 2*P042 + 0.5*P046
P125|1.5*P015 + 2*P096 + 0.25*P100 + 0.25*P094
P126|0.5*P025 + rand(0, 20)
P127|P068 - 0.5*P045 + 12.97 + rand(-10, 10)
P128|P068 - 0.25*P098 + 100.93
P129|2*P054
P130|P003 - P030 + 476.84
P131|2*P030 + 1.5*P121 + 2*P002 + 2*P008 + 0.5*P064
P132|P002 - P042 + 214.68
P133|2*P061 + 1.5*P033 + 0.25*P005 + 1.5*P110 + 0.25*P036
P134|0.5*P034
P135|2*P046
P136|2*P111 + rand(-1099, 1100)
P137|P132 - 0.5*P031 + 300.53 + rand(-23, 24)
P138|0.5*P036
P139|0.5*P041
P140|0.5*P042 + 0.5*P003 + 1.5*P127 + P007 + 1.5*P102 + 22.6 + rand(0, 517)
P141|P025 - 0.25*P095 + 1474.85
P142|0.25*P037 + 2*P111
P143|P008 - 0.5*P036 + 219.01
P144|P134 - P034 + 496.58
P145|P092 - 0.25*P050 + 91.43
P146|P088 + 0.5*P026 + 0.5*P128 + 2*P006 + 23.37
P147|P016 + 2*P027 + 0.5*P121 + 0.5*P057
P148|2*P119 + P029 + rand(-5, 5)
P149|2*P063
P150|1.5*P034
P151|2*P088 + 0.5*P036 + 1.5*P114 + 2*P044 + 1.5*P136
P152|1.5*P046 + 1.5*P038 + P044
P153|0.5*P019
P154|1.5*P074 + 0.25*P039 + P052 + 1.5*P151 + 8.7 + rand(-2783, 2783)
P155|3*P045 + rand(-10, 10)
P156|1.5*P005 + 1.5*P007 + 29.62
P157|P120 - 0.5*P033 + 9
P158|0.5*P002 + 0.25*P013 + 14.65
P159|P045 + 1.5*P114 + 1.5*P038
P160|0.25*P031 + P080 + 0.5*P021 + P073 + 1.5*P006 + 34.25
P161|P079 - 0.5*P043 + 18.88 + rand(0, 20)
P162|0.5*P139 + 0.25*P102 + 0.25*P078 + 0.25*P055
P163|P023 + P036 + 1.5*P076 + 2*P042 + P105
P164|1.5*P130
P165|1.5*P133 + 1.5*P110 + P047
P166|P046 + 2*P019 + 0.25*P008 + 0.5*P125
P167|2*P013 + P012 + 1.5*P140 + rand(-5, 5)
P168|0.5*P006
P169|0.25*P017 + P048 + 0.25*P007 + P035 + P038
P170|0.5*P028 + P010 + 1.5*P048
P171|0.5*P159 + 0.25*P024 + 0.25*P129 + rand(-54, 55)
P172|0.25*P007 + P004 + 0.5*P033 + 0.5*P014 + 1.5*P060
P173|P017 + 0.5*P042
P174|2*P010
P175|2*P060
P176|0.5*P013 + 1.5*P024 + 0.25*P147 + 2*P026 + 1.5*P167
P177|2*P137
P178|1.5*P081 + 1.5*P145 + P006
P179|0.5*P036 + 2*P057 + 0.25*P018 + 0.25*P038 + P008 + 49.47
P180|0.25*P047 + 1.5*P008 + 0.5*P001 + 0.25*P014 + 0.25*P009
P181|0.5*P076
P182|P031 - P004 + 609.71
P183|3*P003
P184|0.25*P139 + 0.5*P113
P185|0.5*P027 + rand(0, 10)
P186|3*P170
P187|P039 + 0.25*P142 + 2*P038 + 1.5*P008 + 2*P028 + rand(-10, 10)
P188|0.25*P158 + 0.5*P038 + 13.26 + rand(-5, 5)
P189|0.25*P150 + 1.5*P023 + P021 + P017
P190|0.5*P001 + P024
P191|2*P023
P192|0.25*P176 + 2*P110 + rand(0, 20)
P193|1.5*P048 + 0.5*P014 + 0.25*P012 + P015 + 1.5*P021 + 33.69
P194|P016 + 0.5*P048
P195|3*P052
P196|3*P030
P197|0.5*P074
P198|0.5*P042
P199|0.25*P033 + 2*P005
P200|2*P039 + 0.5*P013 + 1.5*P046 + 0.5*P005 + 0.25*P028 + 44.78
P201|1.5*P167
P202|0.5*P030 + 2*P069 + P020 + rand(-5, 5)
P203|P102 - 0.5*P025 + 14.8
P204|0.5*P007 + 0.25*P037 + 30.39
P205|1.5*P042
P206|P046 - P130 + 1708.74
P207|1.5*P041 + rand(0, 10)
P208|P152 + P095 + P135 + P003 + 11.95
P209|2*P099
P210|2*P059 + P162 + 0.25*P123 + 38.39
P211|P016 + 0.5*P050 + 0.5*P132
P212|P049 - P060 + 3843.02
P213|1.5*P050 + P006 + P065 + 0.25*P005 + 2*P197
P214|1.5*P028
P215|2*P005 + 0.5*P019 + P060 + 2*P169
P216|2*P063 + 1.5*P045 + P038 + rand(-5, 5)
P217|1.5*P122 + rand(0, 10)
P218|2*P024 + 0.25*P021 + 2*P025 + 0.5*P074 + 7.27
P219|P030 + 1.5*P167 + P113 + 2*P048
P220|1.5*P038 + P030 + 0.5*P059 + 0.5*P014 + 24.11
P221|1.5*P218
P222|3*P024
P223|1.5*P048 + 0.5*P012
P224|P097 - P001 + 7.31
P225|3*P100
P226|2*P077 + 0.5*P013 + 1.5*P211
P227|P030 + 1.5*P108 + 2*P166 + P158 + 1.5*P031 + 32.29
P228|P171 + 0.5*P025 + 0.25*P028 + 3.97
P229|P015 - 0.5*P216 + 20482.1
P230|P012 - P077 + 1260.61 + rand(-5, 5)
P231|0.5*P033 + 0.5*P168 + 0.5*P046
P232|1.5*P021 + 2*P158 + 2*P028 + 1.5*P047
P233|3*P156
P234|P050 - 0.25*P036 + 82.69
P235|0.5*P189 + 0.25*P021 + P229 + rand(0, 1564)
P236|0.5*P013 + 0.5*P004 + rand(0, 20)
P237|P139 + 0.25*P166 + 2*P048 + 0.25*P034 + 37.43
P238|1.5*P033 + 2*P022 + 0.25*P004 + 2*P167 + 45.81
P239|0.25*P235 + P135
P240|2*P014 + rand(0, 39)
P241|P168 + 0.5*P001 + P069 + P021 + 0.25*P132 + 33.66
P242|P016 - 0.25*P042 + 54.62 + rand(-10, 10)
P243|0.25*P102 + 0.25*P037
P244|1.5*P158
P245|0.5*P003
P246|P108 - 0.25*P044 + 65.56 + rand(0, 20)
P247|3*P034
P248|P027 - 0.5*P128 + 4106.47 + rand(0, 10)
P249|2*P004 + 0.25*P008 + 0.25*P149 + P029 + P147 + rand(0, 10)
P250|2*P002 + 2*P046 + 0.5*P019
P251|2*P011 + 0.5*P015 + 1.5*P032
P252|3*P004 + rand(0, 48)
P253|0.25*P176 + 1.5*P010 + 1.5*P209
P254|0.25*P098 + 2*P247 + 1.5*P044 + 1.5*P006 + 0.25*P140 + rand(-10, 10)
P255|0.5*P098 + 0.5*P015 + 0.5*P087 + 0.5*P045
P256|P203 - 0.5*P036 + 13.92
P257|2*P037 + P229
P258|1.5*P038 + 2*P022 + 0.25*P017 + 0.5*P047
P259|P230 + P016 + 0.25*P035 + P006 + 0.5*P177 + 42.64
P260|P232 + 2*P163 + 0.25*P032 + 1.5*P214 + 2*P003 + rand(-10, 10)
P261|0.25*P031 + 1.5*P215 + 1.5*P001
P262|2*P129 + 0.25*P123 + 0.5*P207 + 35.49
P263|P004 + 2*P013 + 1.5*P006 + 0.25*P010 + 36.15
P264|P142 - P154 + 217143
P265|P028 + 0.25*P055 + 2*P025 + P047 + 28.17
P266|P014 - P027 + 264.4 + rand(0, 20)
P267|1.5*P137 + rand(-5, 5)
P268|0.5*P003 + 0.5*P034 + 0.25*P095
P269|2*P236 + 2*P025 + rand(0, 36)
P270|P038 - P036 + 450.98
P271|P137 - 0.5*P034 + 152.03
P272|2*P196
P273|0.25*P037 + 2*P110
P274|1.5*P016 + P164 + 1.5*P020 + 0.25*P127 + 1.5*P008 + 32.06
P275|2*P074 + 1.5*P023 + 0.25*P116
P276|2*P013
P277|2*P011
P278|P103 + 1.5*P243 + P163 + 0.5*P245 + 20.13
P279|0.5*P008 + 0.25*P077 + 1.5*P016 + 1.5*P042 + 2*P088
P280|0.5*P131 + 1.5*P008 + 1.5*P011 + 0.25*P200 + 2*P061
P281|P249 - P007 + 7.49
P282|P123 + 2*P014
P283|1.5*P021 + 0.25*P042 + P157 + 0.5*P048 + P011 + rand(0, 10)
P284|1.5*P003
P285|1.5*P033 + 0.25*P008 + P013 + 1.5*P096
P286|2*P046
P287|P041 - 0.25*P026 + 46.45
P288|1.5*P215
P289|P009 - 0.25*P234 + 205.06
P290|0.5*P048 + P232 + 0.5*P015 + 2*P047
P291|0.25*P255 + 0.5*P009 + rand(0, 24)
P292|P002 - 0.25*P019 + 57.13 + rand(0, 10)
P293|0.25*P095 + 1.5*P242 + 0.25*P043 + 0.5*P009
P294|1.5*P268 + P027
P295|P230 + 0.25*P006 + 2*P044 + 0.5*P027 + 17.03
P296|1.5*P079 + 0.25*P042 + 9.18 + rand(0, 20)
P297|0.25*P005 + 0.5*P014 + 2*P034 + rand(0, 10)
P298|3*P258
P299|2*P050 + 1.5*P155 + P004
P300|0.25*P020 + P095 + 1.5*P001 + P016 + P296
"""
SIGB = {'P001': 0.82973, 'P002': 0.23926, 'P003': 0.1735, 'P004': 0.76268, 'P005': 0.61479, 'P006': 0.65027, 'P007': 0.25376, 'P008': 0.30164, 'P009': 0.67377, 'P010': 0.24358, 'P011': 0.75342, 'P012': 0.50604, 'P013': 0.19947, 'P014': 0.64205, 'P015': 0.21458, 'P016': 0.25461, 'P017': 0.45706, 'P018': 0.66224, 'P019': 0.25098, 'P020': 0.35771, 'P021': 0.24705, 'P022': 0.41735, 'P023': 0.32751, 'P024': 0.43704, 'P025': 0.20006, 'P026': 0.2375, 'P027': 0.172, 'P028': 0.76044, 'P029': 0.25727, 'P030': 0.22689, 'P031': 0.59339, 'P032': 0.19043, 'P033': 0.81861, 'P034': 0.47554, 'P035': 0.38635, 'P036': 0.5587, 'P037': 0.3442, 'P038': 0.49708, 'P039': 0.25566, 'P040': 0.37071, 'P041': 0.27, 'P042': 0.17165, 'P043': 0.12997, 'P044': 0.43114, 'P045': 0.29832, 'P046': 0.48273, 'P047': 0.46213, 'P048': 0.69802, 'P049': 0.74582, 'P050': 0.4753}
GAPSD = {'P051': 0.18324, 'P052': 0.22971, 'P053': 0.63379, 'P054': 0.59459, 'P055': 0.63962, 'P056': 0.55965, 'P057': 2.97107, 'P058': 1.02328, 'P059': 1.97724, 'P060': 0.56894, 'P061': 4.16074, 'P062': 0.57887, 'P063': 3.66537, 'P064': 0.11252, 'P065': 0.63171, 'P066': 0.27288, 'P067': 0.43239, 'P068': 1.5461, 'P069': 1.25473, 'P070': 1.27411, 'P071': 0.25014, 'P072': 0.26197, 'P073': 0.26813, 'P074': 1.36841, 'P075': 3.67359, 'P076': 0.92343, 'P077': 0.21786, 'P078': 0.49892, 'P079': 0.20181, 'P080': 0.49048, 'P081': 0.67455, 'P082': 0.10363, 'P083': 0.45915, 'P084': 0.66393, 'P085': 0.10857, 'P086': 1.01873, 'P087': 0.32174, 'P088': 0.29022, 'P089': 0.53356, 'P090': 1.8131, 'P091': 1.18131, 'P092': 0.18899, 'P093': 0.23592, 'P094': 0.12847, 'P095': 0.97077, 'P096': 4.40109, 'P097': 2.741, 'P098': 0.32615, 'P099': 0.76812, 'P100': 0.27406, 'P101': 0.05082, 'P102': 0.88998, 'P103': 5.20442, 'P104': 5.75196, 'P105': 1.09298, 'P106': 0.14373, 'P107': 10.84933, 'P108': 0.13697, 'P109': 0.09246, 'P110': 21.31063, 'P111': 8.99809, 'P112': 5.95953, 'P113': 1.40936, 'P114': 0.3807, 'P115': 0.19864, 'P116': 11.61146, 'P117': 0.13986, 'P118': 0.1743, 'P119': 1.18879, 'P120': 1.90212, 'P121': 14.25037, 'P122': 0.29926, 'P123': 0.16418, 'P124': 1.29918, 'P125': 9.87219, 'P126': 0.04787, 'P127': 1.77573, 'P128': 1.87762, 'P129': 1.48125, 'P130': 0.18237, 'P131': 26.72636, 'P132': 0.12251, 'P133': 40.67996, 'P134': 0.05352, 'P135': 0.09872, 'P136': 21.39181, 'P137': 0.26758, 'P138': 0.04953, 'P139': 0.04826, 'P140': 3.87529, 'P141': 0.59073, 'P142': 21.86907, 'P143': 0.11542, 'P144': 0.22816, 'P145': 0.27111, 'P146': 1.33698, 'P147': 10.43201, 'P148': 2.75995, 'P149': 9.10977, 'P150': 0.09383, 'P151': 34.87805, 'P152': 0.22973, 'P153': 0.05439, 'P154': 61.59349, 'P155': 0.15289, 'P156': 0.22691, 'P157': 2.29163, 'P158': 0.04727, 'P159': 0.73763, 'P160': 1.072, 'P161': 0.25589, 'P162': 0.43277, 'P163': 2.59102, 'P164': 0.44166, 'P165': 113.58165, 'P166': 5.94932, 'P167': 7.19672, 'P168': 0.04918, 'P169': 0.22801, 'P170': 0.1908, 'P171': 0.71778, 'P172': 1.27711, 'P173': 0.05744, 'P174': 0.05309, 'P175': 1.65736, 'P176': 12.21091, 'P177': 0.69057, 'P178': 1.44694, 'P179': 6.52436, 'P180': 0.1501, 'P181': 0.55694, 'P182': 0.3101, 'P183': 0.12346, 'P184': 0.88421, 'P185': 0.04969, 'P186': 0.85384, 'P187': 6.28968, 'P188': 0.05172, 'P189': 0.19566, 'P190': 0.09294, 'P191': 0.08652, 'P192': 53.07303, 'P193': 0.29599, 'P194': 0.06476, 'P195': 0.91696, 'P196': 0.18987, 'P197': 0.80508, 'P198': 0.05083, 'P199': 0.19138, 'P200': 0.28384, 'P201': 12.89964, 'P202': 2.92529, 'P203': 0.99615, 'P204': 0.05641, 'P205': 0.04518, 'P206': 0.73935, 'P207': 0.07862, 'P208': 1.3997, 'P209': 2.05166, 'P210': 5.45064, 'P211': 0.13465, 'P212': 1.86456, 'P213': 2.58973, 'P214': 0.14173, 'P215': 1.49267, 'P216': 8.43671, 'P217': 0.60122, 'P218': 0.85323, 'P219': 14.00094, 'P220': 1.37335, 'P221': 1.58899, 'P222': 0.13743, 'P223': 0.13607, 'P224': 3.45388, 'P225': 1.15935, 'P226': 0.74358, 'P227': 13.94325, 'P228': 0.9105, 'P229': 8.92762, 'P230': 0.52193, 'P231': 0.08548, 'P232': 0.46464, 'P233': 0.92383, 'P234': 0.10327, 'P235': 11.69102, 'P236': 0.05852, 'P237': 1.80953, 'P238': 16.87663, 'P239': 3.86443, 'P240': 0.18575, 'P241': 1.67756, 'P242': 0.04843, 'P243': 0.26869, 'P244': 0.09668, 'P245': 0.04965, 'P246': 0.20797, 'P247': 0.18214, 'P248': 1.8417, 'P249': 13.63142, 'P250': 0.21249, 'P251': 0.25016, 'P252': 0.22786, 'P253': 5.88409, 'P254': 1.73117, 'P255': 0.41272, 'P256': 1.14232, 'P257': 11.5948, 'P258': 0.30407, 'P259': 1.06917, 'P260': 6.7316, 'P261': 2.80689, 'P262': 3.34709, 'P263': 0.29813, 'P264': 100.43978, 'P265': 0.44939, 'P266': 0.18126, 'P267': 0.52286, 'P268': 0.3261, 'P269': 0.22089, 'P270': 0.22219, 'P271': 0.38879, 'P272': 0.59014, 'P273': 50.88049, 'P274': 0.89455, 'P275': 5.66166, 'P276': 0.05605, 'P277': 0.17125, 'P278': 8.45492, 'P279': 0.81312, 'P280': 21.08858, 'P281': 16.44762, 'P282': 0.42596, 'P283': 2.57423, 'P284': 0.06012, 'P285': 8.19016, 'P286': 0.10691, 'P287': 0.06313, 'P288': 2.66921, 'P289': 0.11723, 'P290': 0.94756, 'P291': 0.17429, 'P292': 0.06712, 'P293': 0.38716, 'P294': 0.63454, 'P295': 0.79756, 'P296': 0.40604, 'P297': 0.20687, 'P298': 1.31989, 'P299': 0.48799, 'P300': 1.56668}


# customer impact prior (train fit, round5/harsh/flow_fit.py): +1 smart, -1 dumb
TYPE_PRIOR = {"TC8R": 1.0, "BL2Y": 1.0, "PG1H": 1.0, "YK3S": -1.0, "VN9G": -1.0, "MW1V": -1.0}
SIZE_IMPACT = {2.0: 0.05, 4.0: 0.17, 10.0: 0.35}     # total move of each leg, in leg tick sd, over the impact life
TICKS = 10


def _parse_rules(text):
    rules = {}
    for line in text.strip().splitlines():
        pid, _, r = line.partition("|")
        pid, r = pid.strip(), r.strip()
        if not pid:
            continue
        if r == "LAST_PRICE":
            rules[pid] = None
            continue
        legs, const, rnd = {}, 0.0, None
        m = re.search(r"rand\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)", r)
        if m:
            rnd = (float(m.group(1)), float(m.group(2)))
            r = r[:m.start()] + "0" + r[m.end():]
        s = r.replace(" ", "")
        for sign, term in re.findall(r"([+-]?)([^+-]+)", s):
            sg = -1.0 if sign == "-" else 1.0
            if "P" in term:
                if "*" in term:
                    a, b = term.split("*")
                    coef, p = (float(a), b) if "P" not in a else (float(b), a)
                else:
                    coef, p = 1.0, term
                legs[p] = legs.get(p, 0.0) + sg * coef
            elif term:
                const += sg * float(term)
        if rnd:
            const += 0.5 * (rnd[0] + rnd[1])
        rules[pid] = (legs, const)
    return rules


class Dealer:
    def __init__(self, k_flow=1.2, k_gap=1.0, impact_ticks=30, slow_ticks=60, prior_slow=40.0, th_fee=1.5, th_gap=0.25, th_base=0.3,
                 size_frac=1.0, learn=True, prior_n=6.0, quote_on=True, lam_o=70.0, lam_v_bps=40.0,
                 lam_min=0.0, lam_max_o=200.0, lam_max_bps=200.0, rank_margin=0.10, lam_step=0.15,
                 spend_frac=0.30, spend_floor=0.0, warmup_intervals=1, ignore_spender=1.5, quote_edge=0.0,
                 min_samples=15, close_gap_only=True, hold=True, trim_tick=7,
                 trim_tick_hi=6, pen_hi=50.0, hold_mult=1.0, gate=True, gate_k0=4.0, gate_min_iv=2):
        self.k_flow, self.k_gap, self.T = float(k_flow), float(k_gap), float(impact_ticks)
        self.T2, self.prior_slow = float(slow_ticks), float(prior_slow)
        self.th_fee, self.th_gap, self.th_base, self.size_frac = th_fee, th_gap, th_base, size_frac
        self.learn, self.prior_n = learn, prior_n
        self.quote_on, self.lam_o, self.lam_v = quote_on, lam_o, lam_v_bps / 1e4
        self.lam_o0, self.lam_v0 = self.lam_o, self.lam_v
        self.lam_min, self.lam_max_o, self.lam_max_v = lam_min, lam_max_o, lam_max_bps / 1e4
        self.rank_margin, self.lam_step = rank_margin, lam_step
        self.spend_frac, self.spend_floor, self.warmup = spend_frac, spend_floor, warmup_intervals
        self.ignore_spender, self.quote_edge, self.min_samples = ignore_spender, quote_edge, min_samples
        self.close_gap_only = close_gap_only
        self.hold, self.trim_tick, self.trim_tick_hi, self.pen_hi, self.hold_mult = hold, trim_tick, trim_tick_hi, pen_hi, hold_mult
        self.iv_ver = None
        self.use_gate, self.gate_k0, self.gate_min_iv = bool(gate), float(gate_k0), int(gate_min_iv)
        self.gate = 1.0; self.g_iv = None; self.g_x = None; self.g_pred = None; self.g_sxx = 0.0; self.g_sxy = 0.0; self.g_n = 0
        self.g_due = False
        self.ok = False
        try:
            self._setup()
            self.ok = True
        except Exception:
            self.ok = False

    # ------------------------------------------------------------------ setup
    def _setup(self):
        rules = _parse_rules(RULES)
        self.ids = list(rules)
        self.n = len(self.ids)
        self.idx = {p: i for i, p in enumerate(self.ids)}
        self.base_ids = [p for p in self.ids if rules[p] is None]
        self.nb = len(self.base_ids)
        bpos = {p: k for k, p in enumerate(self.base_ids)}
        W = np.zeros((self.n, self.nb)); c = np.zeros(self.n)
        done = set()

        def res(p):
            i = self.idx[p]
            if p in done:
                return
            r = rules[p]
            if r is None:
                W[i, bpos[p]] = 1.0
            else:
                legs, const = r
                c[i] = const
                for q, w in legs.items():
                    res(q)
                    j = self.idx[q]
                    W[i] += w * W[j]
                    c[i] += w * c[j]
            done.add(p)
        for p in self.ids:
            res(p)
        self.W, self.c = W, c
        self.S = np.sign(W)
        self.bidx = np.array([self.idx[p] for p in self.base_ids])
        self.is_base = np.zeros(self.n, bool); self.is_base[self.bidx] = True
        self.sigb = np.array([SIGB.get(p, 0.3) for p in self.base_ids])
        self.var_b = self.sigb ** 2
        self.gsd = np.array([GAPSD.get(p, 0.0) for p in self.ids])
        self.sign = np.zeros(self.n)              # bang-bang state per product
        self.flow = []                            # [(t0, V (m x nb) per customer slot)]
        self.cust = {}                            # id -> slot
        self.m = 24
        self.w0 = np.zeros(self.m)
        self.A = np.diag(np.r_[np.full(self.m, self.prior_n), np.full(self.m, self.prior_slow)])
        self.bvec = np.zeros(2 * self.m)
        self.w = np.zeros(self.m)          # fast-kernel weight per customer slot
        self.w2 = np.zeros(self.m)         # slow-kernel weight per customer slot
        for c_, v in TYPE_PRIOR.items():
            self._slot(c_)
        self.seen = set()
        self.oside = {}
        self.last_px = None; self.last_ver = None
        self.px_hist = {}
        self.specs = None
        self.t = 0
        # customer side
        self.bins = np.array([4.5, 5.0, 5.5, 6.0, 6.5, 7.0, 7.5, 8.0, 8.5, 9.0, 10.0, 11.0])
        self.sub = {}                             # (bin, size) -> list of winning subsidy bps
        self.tally = {}                           # dealer -> [orders, notional, spend]
        self.me = None
        self.my_o = 0; self.my_n = 0.0; self.spend = 0.0
        self.interval = 0
        self.pnl = 0.0
        self.order_val = {}

    def _slot(self, cid):
        s = self.cust.get(cid)
        if s is None:
            if len(self.cust) >= self.m:
                return None
            s = len(self.cust); self.cust[cid] = s
            v = TYPE_PRIOR.get(cid, 0.0)
            self.w0[s] = v; self.bvec[s] = self.A[s, s] * v; self.w[s] = v
        return s

    def _specs(self, market):
        if self.specs is not None:
            return
        P = market.get("products") or {}
        g = lambda k, d: np.array([float(P.get(p, {}).get(k) if P.get(p, {}).get(k) is not None else d) for p in self.ids])
        self.fee = g("fee_per_unit", 0.01)
        self.tick = g("tick_size", 0.01)
        il = g("interval_max_long", 10); ish = g("interval_max_short", 10)
        el = g("max_long", 5); es = g("max_short", 5)
        self.L_int = np.floor(np.minimum(il, ish) * self.size_frac)
        self.L_end = np.minimum(el, es)
        self.int_long, self.int_short = il, ish
        self.pen = g("breach_penalty_per_unit", 1.0)
        self.specs = P

    # ------------------------------------------------------------------ signal
    def _prices(self, market):
        pr = market.get("prices") or {}
        x = np.array([float(pr.get(p, np.nan)) for p in self.ids])
        if self.last_px is not None:
            bad = ~np.isfinite(x)
            x[bad] = self.last_px[bad]
        return x

    def _register(self, orders, t0):
        """New RFQs of an interval: per-customer-slot base-drift vectors (price units, full impact life)."""
        V = None
        for o in orders:
            oid = o.get("order_id")
            if oid in self.seen:
                continue
            self.seen.add(oid)
            i = self.idx.get(o.get("product_id"))
            if i is None:
                continue
            s = self._slot(str(o.get("customer_id")))
            if s is None:
                continue
            g = SIZE_IMPACT.get(float(o.get("quantity", 0)), 0.17 * float(o.get("quantity", 4)) / 4.0)
            sd = 1.0 if o.get("side") == "BUY" else -1.0
            self.oside[oid] = sd
            if V is None:
                V = np.zeros((self.m, self.nb))
            V[s] += sd * g * self.S[i]
        if V is not None:
            self.flow.append([t0, V * self.sigb])
            if len(self.seen) > 4000:
                self.seen = set(); self.oside = {}

    def _learn(self, x_new):
        """Ridge RLS of the last tick's base moves on the per-slot drift rates that were active."""
        if self.last_px is None or not self.learn:
            return
        dt = 1.0
        y = (x_new[self.bidx] - self.last_px[self.bidx]) / self.sigb
        Z = np.zeros((self.nb, 2 * self.m))
        for t0, V in self.flow:
            age = self.t - 1 - t0
            if 0 <= age < self.T2:
                Vs = (V / self.sigb).T
                if age < self.T:
                    Z[:, :self.m] += Vs / self.T
                Z[:, self.m:] += Vs / self.T2
        if not Z.any():
            return
        self.A += Z.T @ Z
        self.bvec += Z.T @ y
        try:
            th = np.linalg.solve(self.A, self.bvec)
            self.w, self.w2 = th[:self.m], th[self.m:]
        except Exception:
            pass

    def _remaining(self):
        R = np.zeros(self.nb)
        keep = []
        for f in self.flow:
            t0, V = f
            age = self.t - t0
            if age < self.T2 + 5:
                rem = max(0.0, 1.0 - age / self.T); rem2 = max(0.0, 1.0 - age / self.T2)
                if rem > 0 or rem2 > 0:
                    R += rem * (self.w @ V) + rem2 * (self.w2 @ V)
                keep.append(f)
        self.flow = keep[-int(self.T2 / TICKS + 3):]
        return R

    def _gate_update(self, market, x):
        """At a new interval: score last interval's predicted base move against the realised one; arm a new snapshot."""
        if not self.use_gate:
            return
        iv = market.get("interval_id")
        if iv == self.g_iv:
            return
        self.g_iv = iv
        if self.g_pred is not None and self.g_x is not None:
            y = (x[self.bidx] - self.g_x[self.bidx]) / self.sigb
            p = self.g_pred
            pp = float(p @ p)
            if pp > 0 and np.all(np.isfinite(y)):
                self.g_sxx += pp; self.g_sxy += float(p @ y); self.g_n += 1
                if self.g_n >= self.gate_min_iv:
                    K = self.gate_k0 * self.g_sxx / self.g_n
                    self.gate = min(1.0, max(0.0, (self.g_sxy + K) / (self.g_sxx + K)))
        self.g_pred = None; self.g_x = x.copy(); self.g_due = True

    def _gate_snapshot(self, x):
        if not self.use_gate or not self.g_due:
            return
        self.g_due = False
        self.g_x = x.copy()
        self.g_pred = self._remaining_window(0, TICKS) / self.sigb

    def _alpha(self, x):
        fair = self.W @ x[self.bidx] + self.c
        gap = x - fair
        gap[self.is_base] = 0.0
        R = self._remaining()
        drift = self.gate * (self.W @ R)
        return self.k_flow * drift - self.k_gap * gap, gap, drift

    # ------------------------------------------------------------------ API
    def on_market(self, market, portfolio, exchange=None):
        try:
            if not self.ok:
                return
            self._specs(market)
            k = int(market.get("interval_id") or 0)
            if k != self.interval:
                self.interval = k
                self.iv_ver = market.get("price_version")
                self._controller(portfolio)
        except Exception:
            pass

    def _tick(self, market):
        ver = market.get("price_version")
        if ver == self.last_ver:
            return self.last_px
        x = self._prices(market)
        self.t += 1
        self._learn(x)
        self.last_px = x; self.last_ver = ver
        self._gate_update(market, x)
        self.px_hist[ver] = x
        if len(self.px_hist) > 30:
            for v in sorted(self.px_hist)[:-20]:
                self.px_hist.pop(v, None)
        return x

    def quote(self, orders, market, portfolio):
        out = {}
        try:
            if not self.ok:
                return out
            self._specs(market)
            x = self._tick(market)
            self._register(orders, self.t)
            self._gate_snapshot(x)
            if not self.quote_on or self.interval <= self.warmup:
                return out
            alpha, gap, drift = self._alpha(x)
            step1 = drift / self.T - 0.07 * gap          # expected move over the next tick
            h = self.trim_tick + 1
            moveh = self.k_flow * self.gate * self.W @ self._remaining_window(1, h + 1) - (1 - 0.93 ** (h + 1)) * gap
            pos = portfolio.get("positions", {}) if portfolio else {}
            for o in orders:
                q = self._price_rfq(o, x, step1, pos, moveh)
                if q is not None:
                    out[o["order_id"]] = q
        except Exception:
            pass
        return out

    def _bucket(self, p, qty):
        b = int(np.searchsorted(self.bins, math.log(max(p, 1e-6))))
        return (b, int(qty))

    def _remaining_window(self, a, b):
        """Expected base drift between a and b ticks from now (linear impact profile)."""
        R = np.zeros(self.nb)
        for t0, V in self.flow:
            age = self.t - t0
            lo = min(max(age + a, 0.0), self.T); hi = min(max(age + b, 0.0), self.T)
            if hi > lo:
                R += (hi - lo) / self.T * (self.w @ V)
            lo = min(max(age + a, 0.0), self.T2); hi = min(max(age + b, 0.0), self.T2)
            if hi > lo:
                R += (hi - lo) / self.T2 * (self.w2 @ V)
        return R

    def _price_rfq(self, o, x, step1, pos, moveh):
        i = self.idx.get(o.get("product_id"))
        if i is None:
            return None
        P = x[i]; q = float(o.get("quantity", 0)); buy = o.get("side") == "BUY"
        if not (P > 0) or q <= 0:
            return None
        tick = self.tick[i]
        # rebalancing cost (fee) + the one-tick expected move against the inventory we take on
        dd = -1.0 if buy else 1.0                                     # our side: +1 we buy
        aligned = self.hold and self.sign[i] * dd > 0 and not self.is_base[i] or (self.hold and self.is_base[i] and self.sign[i] * dd > 0)
        if aligned:
            unit = self.hold_mult * dd * moveh[i] - self.fee[i]       # held to the trim, then undone at the fee
        else:
            unit = -self.fee[i] - max(0.0, -dd * step1[i])
        V = self.lam_o + self.lam_v * q * P + q * unit
        if V <= 0:
            return None
        b, sz = self._bucket(P, q)
        hist = list(self.sub.get((b, sz), ())[-400:])
        if len(hist) < self.min_samples:                              # thin cell: pool the neighbouring price buckets
            hist = hist + list(self.sub.get((b - 1, sz), ())[-200:]) + list(self.sub.get((b + 1, sz), ())[-200:])
        if len(hist) < self.min_samples:
            return None
        arr = np.sort(np.asarray(hist)) * P / 1e4                     # winning subsidy per unit (price units)
        best, best_s = 0.0, None
        n = len(arr)
        for pq in (0.15, 0.3, 0.45, 0.6, 0.75, 0.85, 0.93, 0.98):
            s = arr[min(n - 1, int(pq * n))] + tick
            ev = pq * (V - q * s)
            if ev > best:
                best, best_s = ev, s
        if best_s is None:
            return None
        price = P - best_s if buy else P + best_s
        if price <= tick:
            return None
        if round_quote:
            return round_quote(price, tick, "BUY" if buy else "SELL")
        return round(price / tick) * tick

    def hedge(self, market, portfolio):
        trades = []
        try:
            if not self.ok:
                return trades
            self._specs(market)
            x = self._tick(market)
            if "active_orders" in market and market.get("active_orders"):
                self._register(market["active_orders"], self.t)
            self._gate_snapshot(x)
            self.pnl = float(portfolio.get("pnl", 0.0)) if portfolio else 0.0
            alpha, gap, drift = self._alpha(x)
            closing = bool(market.get("closing"))
            th = self.th_fee * self.fee + self.th_gap * self.gsd
            thb = self.th_fee * self.fee + self.th_base * self.sigb_full()
            th = np.where(self.is_base, thb, th)
            if closing:
                # settlement: formula products settle at the formula (capture -gap), bases at the last price
                a = -gap if self.close_gap_only else alpha
                s = np.where(a > self.fee, 1.0, np.where(a < -self.fee, -1.0, self.sign))
                s[self.is_base] = self.sign[self.is_base]
                self.sign = s
                L = self.L_end
            else:
                self.sign = np.where(alpha > th, 1.0, np.where(alpha < -th, -1.0, self.sign))
                L = self.L_int
            target = self.sign * L
            pos = portfolio.get("positions", {}) if portfolio else {}
            cur = np.array([float(pos.get(p, 0.0)) for p in self.ids])
            if self.hold and not closing:
                try:
                    j = int(market.get("price_version")) - int(self.iv_ver)
                except Exception:
                    j = 99
                tt = np.where(self.pen > self.pen_hi, self.trim_tick_hi, self.trim_tick)
                keep = (j < tt) & (self.sign != 0) & (cur * self.sign > np.abs(target))
                target = np.where(keep, cur, target)
            d = np.round(target - cur)
            for i in np.nonzero(d)[0]:
                q = abs(float(d[i]))
                if q >= 1:
                    trades.append((self.ids[i], "BUY" if d[i] > 0 else "SELL", q))
        except Exception:
            return []
        return trades

    def sigb_full(self):
        v = np.zeros(self.n)
        v[self.bidx] = self.sigb
        return v

    # ------------------------------------------------------------------ customers
    def on_fill(self, fill, portfolio=None, exchange=None):
        try:
            if fill.get("source") == "customer" or fill.get("counterparty") == "customer":
                self.me = fill.get("dealer_id", self.me)
        except Exception:
            pass

    def on_customer_result(self, result):
        try:
            if not self.ok:
                return
            pid = result.get("product_id"); i = self.idx.get(pid)
            if i is None:
                return
            k = int(result.get("interval_id") or 0)
            ref = self.px_hist.get(k * TICKS)
            if ref is None:
                ref = self.last_px
            if ref is None:
                return
            P = float(ref[i]); q = float(result.get("quantity") or 0.0)
            if not result.get("winner"):
                # nobody quoted inside the customer's limit (>= 0.05 from the reference): a quote 0.04 inside wins
                if P > 0 and q > 0:
                    h = self.sub.setdefault(self._bucket(P, q), [])
                    h.append(-0.04 / P * 1e4)
                    if len(h) > 800:
                        del h[:400]
                return
            pr = float(result.get("price") or 0.0)
            if not (P > 0 and pr > 0 and q > 0):
                return
            # customer side is not in the result: the winner gave a price through the reference in the customer's
            # favour, so |ref - price| is the subsidy (prices above/below by more than a few % are ignored)
            sd = self.oside.get(result.get("order_id"))
            if sd is None:
                return
            s = (P - pr) if sd > 0 else (pr - P)
            if abs(s) / P > 0.2:
                return
            key = self._bucket(P, q)
            h = self.sub.setdefault(key, [])
            h.append(s / P * 1e4)
            if len(h) > 800:
                del h[:400]
            w = result.get("winner")
            if result.get("traded"):
                self.me = w
                self.my_o += 1; self.my_n += q * pr; self.spend += q * s
            else:
                t = self.tally.setdefault(w, [0, 0.0, 0.0])
                t[0] += 1; t[1] += q * pr; t[2] += q * s
        except Exception:
            pass

    def _controller(self, portfolio):
        """Once per interval. lam_o / lam_v are fixed shadow prices (price units per order and per unit of notional):
        an RFQ is bought only when its expected points value beats its expected subsidy. When we are already ahead of
        the best plausibly-eligible rival by the margin, the shadow price decays (no need to pay for a rank we hold);
        a hard spend cap tied to the alpha book's gross PnL is the backstop."""
        if not self.tally:
            return
        gross = self.pnl + self.spend
        cap = self.spend_frac * max(0.0, gross) + self.spend_floor
        live = [v for v in self.tally.values() if v[2] <= self.ignore_spender * max(gross, 1.0)]
        top_o = max([v[0] for v in live], default=0)
        top_n = max([v[1] for v in live], default=0.0)
        ahead_o = self.my_o > (1 + self.rank_margin) * top_o and self.interval > 10
        ahead_n = self.my_n > (1 + self.rank_margin) * top_n and self.interval > 10
        dn = math.exp(-self.lam_step)
        self.lam_o = self.lam_o * dn if ahead_o else self.lam_o0
        self.lam_v = self.lam_v * dn if ahead_n else self.lam_v0
        if self.spend > cap:
            self.lam_o = 0.0; self.lam_v = 0.0
