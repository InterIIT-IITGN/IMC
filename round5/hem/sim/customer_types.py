"""Round 5 customer types, inferred (the R5 kit does not give them, unlike R4's r4_participant.CUSTOMER_TYPES).

Method (round5/hem/analysis/study.py, split check in round5/hem/README.md): signed move of the RFQ product's formula fair value over the
next 10/30/100 ticks, in units of its per-tick sd, per customer. Fitted on train intervals 1-180; the sign of every labelled id
holds on dev (191-240) and holdout (241-299). Smart ~ +0.06..+0.12 sd*sqrt(30) after 30 ticks, dumb ~ -0.07..-0.15.
UD5M is the weakest smart id. R4's method, run on R4 data, recovers the given R4 types with weaker signals.
"""
CUSTOMER_TYPES = {
    "TC8R": "smart", "BL2Y": "smart", "PG1H": "smart", "UD5M": "smart",
    "MW1V": "dumb", "YK3S": "dumb", "VN9G": "dumb",
    "JH4X": "normal", "LR8E": "normal", "QS3Z": "normal", "EK6B": "normal", "XF7A": "normal",
}
