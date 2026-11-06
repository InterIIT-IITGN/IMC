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

CONST = {"gsd":[0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.1832,0.2296,0.6339,0.5944,0.6396,0.5596,2.9709,1.0232,1.9769,0.5688,4.1601,0.5788,3.6645,0.1125,0.6315,0.2729,0.4323,1.5459,1.255,1.2739,0.2503,0.2619,0.2681,1.3683,3.6728,0.9232,0.2179,0.4992,0.2018,0.4906,0.6748,0.1037,0.4591,0.6638,0.1085,1.0185,0.3217,0.2902,0.5337,1.8127,1.181,0.189,0.2359,0.1285,0.9708,4.3999,2.7404,0.3262,0.7681,0.2743,0.0508,0.8897,5.2031,5.7513,1.0937,0.1437,10.8475,0.1369,0.0925,21.3047,8.9957,5.9582,1.409,0.3806,0.1986,11.6082,0.1399,0.1743,1.1887,1.9019,14.2466,0.2992,0.1644,1.2989,9.8699,0.0479,1.7763,1.8772,1.481,0.1824,26.7189,0.1225,40.6807,0.0535,0.0988,21.3859,0.2675,0.0495,0.0483,3.8794,0.5906,21.8647,0.1154,0.2282,0.271,1.3379,10.4295,2.7605,9.1072,0.0938,34.8716,0.2298,0.0544,61.5901,0.1529,0.2269,2.2914,0.0473,0.7375,1.0725,0.2558,0.4329,2.5919,0.4417,113.5512,5.9485,7.2083,0.0492,0.2279,0.1909,0.7176,1.2768,0.0574,0.0531,1.6579,12.2173,0.6904,1.4503,6.5247,0.1501,0.5568,0.3101,0.1234,0.884,0.0497,0.8541,6.2883,0.0517,0.1957,0.093,0.0865,53.0847,0.2959,0.0647,0.9167,0.1898,0.8052,0.0508,0.1914,0.2838,12.9133,2.9257,0.996,0.0564,0.0452,0.7395,0.0787,1.4008,2.0511,5.4493,0.1346,1.8647,2.5897,0.1418,1.4925,8.4349,0.6016,0.8532,14.0122,1.373,1.5889,0.1374,0.1361,3.4539,1.1592,0.7435,13.9452,0.9103,8.9253,0.5218,0.0855,0.4652,0.9237,0.1033,11.698,0.0585,1.809,16.8908,3.873,0.1857,1.6775,0.0485,0.2686,0.0967,0.0497,0.2079,0.1821,1.8413,13.6303,0.2124,0.2501,0.2278,5.8833,1.7313,0.4127,1.1425,11.5953,0.304,1.0693,6.7316,2.8061,3.3462,0.2981,100.5025,0.4497,0.1812,0.5229,0.3261,0.2209,0.2222,0.3889,0.59,50.8687,0.8946,5.6603,0.0561,0.1713,8.4526,0.8129,21.0835,16.4485,0.4259,2.5738,0.0601,8.1889,0.1069,0.0631,2.6688,0.1173,0.9474,0.1743,0.0671,0.3871,0.6344,0.7979,0.406,0.2069,1.3197,0.4882,1.5663],"psd":[0.83031,0.23926,0.17347,0.76336,0.61469,0.65049,0.25371,0.30162,0.67389,0.24377,0.75338,0.50595,0.19947,0.64235,0.21452,0.25454,0.45702,0.66234,0.25126,0.35768,0.24699,0.41723,0.32764,0.43698,0.20024,0.23744,0.17202,0.76078,0.2572,0.22687,0.59378,0.19038,0.81843,0.47545,0.38627,0.5592,0.34416,0.49702,0.25575,0.37063,0.26998,0.1717,0.12995,0.43106,0.29834,0.4826,0.46203,0.69786,0.74568,0.4752,0.32803,1.14083,2.27481,1.78826,1.70071,1.33322,5.53615,2.17224,3.31987,1.58821,6.34391,0.5263,5.78445,0.99586,0.86109,1.11755,0.62825,3.25745,2.57547,2.79068,0.95823,1.28806,2.49527,1.87407,4.98073,1.97896,0.155,1.44361,1.28656,2.16731,2.17576,0.38367,1.08753,1.82691,0.52164,1.6123,1.26419,1.50562,1.42761,3.84064,2.77991,0.78613,0.92255,0.74171,2.0012,7.65998,4.30687,0.47176,1.20748,2.25626,0.15235,2.26282,7.773,9.81802,3.27465,0.84613,16.46805,0.57173,0.49664,27.45063,12.03541,7.85096,2.77824,0.9553,0.62262,15.78257,0.66284,0.58043,1.59563,4.34389,19.37808,0.56011,0.59467,1.81029,15.69951,0.10136,3.28108,3.26752,3.60473,0.29611,29.74131,0.29906,51.08862,0.23869,0.96611,24.27276,0.42656,0.28086,0.13565,6.6404,0.57551,24.48688,0.42141,0.24983,0.68456,2.76439,11.89231,3.25015,11.7662,0.71478,37.42926,1.10762,0.12705,60.24314,0.89663,1.00476,4.38845,0.13271,1.65215,3.44544,1.28827,0.91514,4.59675,0.45572,118.50759,7.93802,10.10113,0.32599,0.96609,1.12541,1.23683,2.66848,0.46674,0.48831,3.20223,17.64649,0.86835,3.52603,11.21804,0.65533,0.99867,0.96103,0.52193,1.40205,0.08761,3.38576,6.46791,0.25143,0.70776,0.59322,0.65675,59.54601,1.19236,0.4323,3.43047,0.6836,0.95262,0.08749,1.24282,0.97054,15.25441,5.15375,2.27838,0.15402,0.25834,0.60953,0.40539,2.80916,2.48492,7.1114,0.38456,1.63772,3.08445,1.14067,2.84696,11.80563,0.85274,1.38485,16.4436,1.90369,2.08891,1.30999,1.08276,4.03397,6.77574,0.6851,16.39553,1.27433,6.58866,0.56176,0.49967,1.74866,3.02471,0.50207,7.29045,0.39528,2.45971,21.15939,2.17685,1.2861,2.6647,0.25866,0.57954,0.20061,0.08774,0.58725,1.42746,1.74066,14.35737,1.0753,1.54333,2.2946,5.95318,3.63226,0.70461,2.31298,7.18262,1.1254,1.04145,11.32522,4.53303,7.27468,1.31778,51.46412,1.06257,0.67004,0.65156,0.57275,0.8859,0.76454,0.49409,1.37714,55.97462,1.21903,6.78252,0.39973,1.50538,10.40142,3.0675,25.98734,14.66685,1.44253,4.51319,0.2609,12.1411,0.9663,0.27647,4.29789,0.6887,2.29422,0.37343,0.24955,0.70743,0.89423,1.09293,1.93219,1.01755,3.39958,1.84232,3.27406],"cust_t":{"BL2Y":3.69,"EK6B":-0.65,"JH4X":1.11,"LR8E":0.46,"MW1V":-2.01,"PG1H":2.94,"QS3Z":0.12,"TC8R":4.21,"UD5M":2.18,"VN9G":-3.41,"XF7A":-0.62,"YK3S":-2.52},"rules":"P051=P007 - 0.5*P020 + 312.66;P052=0.5*P051 + 1.5*P049 + 0.5*P013 + 16.75;P053=1.5*P051 + 2*P033 + 1.5*P005 + 1.5*P011;P054=P022 + 0.25*P004 + 0.5*P030 + 1.5*P052;P055=0.5*P053 + 0.25*P044 + 2*P024 + 1.5*P014;P056=0.5*P041 + 1.5*P051 + 2*P031 + rand(-10, 10);P057=1.5*P055 + 0.25*P017 + P039 + 1.5*P012 + 1.5*P053;P058=P054 + 0.5*P053 + 14.43;P059=1.5*P058 + 0.5*P029 + 32.08;P060=0.5*P006 + 0.25*P056 + 0.25*P058 + 2*P009;P061=P034 + 0.5*P055 + P057 + P037 + 0.25*P044;P062=P037 - P051 + 1319.9;P063=0.5*P010 + 1.5*P059 + 0.5*P055 + 0.5*P049 + 2*P050;P064=2*P038 + rand(-5, 5);P065=0.25*P059 + 0.25*P051;P066=P033 + 2*P040 + 0.25*P031 + rand(0, 10);P067=P034 - 0.25*P060 + 946.75;P068=0.25*P022 + 2*P060 + 0.25*P066;P069=1.5*P055 + P002;P070=0.5*P065 + 1.5*P060 + 2*P007 + 0.5*P014;P071=2*P047 + 0.5*P012;P072=0.25*P006 + 1.5*P001 + 0.25*P066;P073=3*P001;P074=P050 + 0.5*P059 + P022 + 33.07;P075=0.25*P067 + 2*P066 + 2*P074 + 0.5*P072;P076=0.25*P026 + P054 + P002 + 2*P007 + 0.25*P033 + rand(0, 10);P077=0.25*P062 + 0.25*P032 + 19.75;P078=1.5*P071;P079=2*P014;P080=2*P044 + 2*P028 + 2*P014;P081=P080 - 0.25*P015 + 7.94;P082=P002 + P045 + 0.25*P010 + rand(-10, 10);P083=0.25*P013 + 0.5*P020 + 2*P022 + 0.25*P053 + 1.5*P016;P084=1.5*P052 + 0.25*P081 + P015 + 9.99;P085=3*P003;P086=0.25*P049 + 0.25*P063 + P002;P087=P044 + 0.5*P011 + 1.5*P018 + 0.5*P064 + 27.34 + rand(0, 63);P088=0.25*P034 + 0.5*P047 + 1.5*P064;P089=2*P009 + 0.5*P005 + 1.5*P077 + 45.26 + rand(-10, 10);P090=2*P046 + 2*P056 + P051 + P073 + 15.3;P091=1.5*P034 + P053 + 1.5*P017 + 1.5*P001 + P025 + 23.84;P092=P045 + 1.5*P050;P093=1.5*P039 + 0.5*P042 + 1.5*P012 + 1.5*P015 + 10.89;P094=3*P021;P095=P094 + 0.25*P093 + P084 + 36.82;P096=1.5*P016 + 2*P021 + 0.5*P031 + 2*P068 + P053;P097=1.5*P014 + 0.5*P062 + 1.5*P091 + P046;P098=P041 - 0.25*P078 + 680.03;P099=P052 + P067;P100=3*P011;P101=0.5*P008;P102=1.5*P021 + 2*P066 + 0.25*P014 + 18.16;P103=P096 - 0.25*P020 + 10.44;P104=0.25*P005 + 2*P066 + 0.5*P013 + 1.5*P057 + 1.5*P031 + 27.39;P105=0.25*P041 + 1.5*P081 + 0.25*P030 + rand(-5, 5);P106=1.5*P012 + 0.5*P011;P107=2*P105 + 1.5*P096 + 2*P002 + P075;P108=2*P039 + 0.25*P023 + P030;P109=2*P021;P110=2*P003 + 2*P086 + P106 + 1.5*P107 + 13.88;P111=0.5*P011 + 1.5*P012 + 2*P063 + P078;P112=P103 - 0.5*P082 + 13.23;P113=1.5*P084 + P045;P114=P030 + P093 + rand(-5, 5);P115=0.25*P018 + 0.25*P088 + P022 + 0.25*P004;P116=2*P103 + 1.5*P023 + rand(0, 20);P117=P014 - 0.5*P021 + 138.49;P118=P037 + 0.5*P020 + 0.5*P033;P119=0.25*P005 + 0.25*P063 + 1.5*P037 + 46.6;P120=3*P078 + rand(-105, 105);P121=2*P068 + 0.5*P107 + 2*P097;P122=P037 - 0.5*P106 + 582.24 + rand(-29, 29);P123=0.5*P041 + 0.5*P039 + P046 + 0.25*P031 + 2*P043;P124=1.5*P040 + P022 + 0.25*P061 + 2*P042 + 0.5*P046;P125=1.5*P015 + 2*P096 + 0.25*P100 + 0.25*P094;P126=0.5*P025 + rand(0, 20);P127=P068 - 0.5*P045 + 12.97 + rand(-10, 10);P128=P068 - 0.25*P098 + 100.93;P129=2*P054;P130=P003 - P030 + 476.84;P131=2*P030 + 1.5*P121 + 2*P002 + 2*P008 + 0.5*P064;P132=P002 - P042 + 214.68;P133=2*P061 + 1.5*P033 + 0.25*P005 + 1.5*P110 + 0.25*P036;P134=0.5*P034;P135=2*P046;P136=2*P111 + rand(-1099, 1100);P137=P132 - 0.5*P031 + 300.53 + rand(-23, 24);P138=0.5*P036;P139=0.5*P041;P140=0.5*P042 + 0.5*P003 + 1.5*P127 + P007 + 1.5*P102 + 22.6 + rand(0, 517);P141=P025 - 0.25*P095 + 1474.85;P142=0.25*P037 + 2*P111;P143=P008 - 0.5*P036 + 219.01;P144=P134 - P034 + 496.58;P145=P092 - 0.25*P050 + 91.43;P146=P088 + 0.5*P026 + 0.5*P128 + 2*P006 + 23.37;P147=P016 + 2*P027 + 0.5*P121 + 0.5*P057;P148=2*P119 + P029 + rand(-5, 5);P149=2*P063;P150=1.5*P034;P151=2*P088 + 0.5*P036 + 1.5*P114 + 2*P044 + 1.5*P136;P152=1.5*P046 + 1.5*P038 + P044;P153=0.5*P019;P154=1.5*P074 + 0.25*P039 + P052 + 1.5*P151 + 8.7 + rand(-2783, 2783);P155=3*P045 + rand(-10, 10);P156=1.5*P005 + 1.5*P007 + 29.62;P157=P120 - 0.5*P033 + 9;P158=0.5*P002 + 0.25*P013 + 14.65;P159=P045 + 1.5*P114 + 1.5*P038;P160=0.25*P031 + P080 + 0.5*P021 + P073 + 1.5*P006 + 34.25;P161=P079 - 0.5*P043 + 18.88 + rand(0, 20);P162=0.5*P139 + 0.25*P102 + 0.25*P078 + 0.25*P055;P163=P023 + P036 + 1.5*P076 + 2*P042 + P105;P164=1.5*P130;P165=1.5*P133 + 1.5*P110 + P047;P166=P046 + 2*P019 + 0.25*P008 + 0.5*P125;P167=2*P013 + P012 + 1.5*P140 + rand(-5, 5);P168=0.5*P006;P169=0.25*P017 + P048 + 0.25*P007 + P035 + P038;P170=0.5*P028 + P010 + 1.5*P048;P171=0.5*P159 + 0.25*P024 + 0.25*P129 + rand(-54, 55);P172=0.25*P007 + P004 + 0.5*P033 + 0.5*P014 + 1.5*P060;P173=P017 + 0.5*P042;P174=2*P010;P175=2*P060;P176=0.5*P013 + 1.5*P024 + 0.25*P147 + 2*P026 + 1.5*P167;P177=2*P137;P178=1.5*P081 + 1.5*P145 + P006;P179=0.5*P036 + 2*P057 + 0.25*P018 + 0.25*P038 + P008 + 49.47;P180=0.25*P047 + 1.5*P008 + 0.5*P001 + 0.25*P014 + 0.25*P009;P181=0.5*P076;P182=P031 - P004 + 609.71;P183=3*P003;P184=0.25*P139 + 0.5*P113;P185=0.5*P027 + rand(0, 10);P186=3*P170;P187=P039 + 0.25*P142 + 2*P038 + 1.5*P008 + 2*P028 + rand(-10, 10);P188=0.25*P158 + 0.5*P038 + 13.26 + rand(-5, 5);P189=0.25*P150 + 1.5*P023 + P021 + P017;P190=0.5*P001 + P024;P191=2*P023;P192=0.25*P176 + 2*P110 + rand(0, 20);P193=1.5*P048 + 0.5*P014 + 0.25*P012 + P015 + 1.5*P021 + 33.69;P194=P016 + 0.5*P048;P195=3*P052;P196=3*P030;P197=0.5*P074;P198=0.5*P042;P199=0.25*P033 + 2*P005;P200=2*P039 + 0.5*P013 + 1.5*P046 + 0.5*P005 + 0.25*P028 + 44.78;P201=1.5*P167;P202=0.5*P030 + 2*P069 + P020 + rand(-5, 5);P203=P102 - 0.5*P025 + 14.8;P204=0.5*P007 + 0.25*P037 + 30.39;P205=1.5*P042;P206=P046 - P130 + 1708.74;P207=1.5*P041 + rand(0, 10);P208=P152 + P095 + P135 + P003 + 11.95;P209=2*P099;P210=2*P059 + P162 + 0.25*P123 + 38.39;P211=P016 + 0.5*P050 + 0.5*P132;P212=P049 - P060 + 3843.02;P213=1.5*P050 + P006 + P065 + 0.25*P005 + 2*P197;P214=1.5*P028;P215=2*P005 + 0.5*P019 + P060 + 2*P169;P216=2*P063 + 1.5*P045 + P038 + rand(-5, 5);P217=1.5*P122 + rand(0, 10);P218=2*P024 + 0.25*P021 + 2*P025 + 0.5*P074 + 7.27;P219=P030 + 1.5*P167 + P113 + 2*P048;P220=1.5*P038 + P030 + 0.5*P059 + 0.5*P014 + 24.11;P221=1.5*P218;P222=3*P024;P223=1.5*P048 + 0.5*P012;P224=P097 - P001 + 7.31;P225=3*P100;P226=2*P077 + 0.5*P013 + 1.5*P211;P227=P030 + 1.5*P108 + 2*P166 + P158 + 1.5*P031 + 32.29;P228=P171 + 0.5*P025 + 0.25*P028 + 3.97;P229=P015 - 0.5*P216 + 20482.1;P230=P012 - P077 + 1260.61 + rand(-5, 5);P231=0.5*P033 + 0.5*P168 + 0.5*P046;P232=1.5*P021 + 2*P158 + 2*P028 + 1.5*P047;P233=3*P156;P234=P050 - 0.25*P036 + 82.69;P235=0.5*P189 + 0.25*P021 + P229 + rand(0, 1564);P236=0.5*P013 + 0.5*P004 + rand(0, 20);P237=P139 + 0.25*P166 + 2*P048 + 0.25*P034 + 37.43;P238=1.5*P033 + 2*P022 + 0.25*P004 + 2*P167 + 45.81;P239=0.25*P235 + P135;P240=2*P014 + rand(0, 39);P241=P168 + 0.5*P001 + P069 + P021 + 0.25*P132 + 33.66;P242=P016 - 0.25*P042 + 54.62 + rand(-10, 10);P243=0.25*P102 + 0.25*P037;P244=1.5*P158;P245=0.5*P003;P246=P108 - 0.25*P044 + 65.56 + rand(0, 20);P247=3*P034;P248=P027 - 0.5*P128 + 4106.47 + rand(0, 10);P249=2*P004 + 0.25*P008 + 0.25*P149 + P029 + P147 + rand(0, 10);P250=2*P002 + 2*P046 + 0.5*P019;P251=2*P011 + 0.5*P015 + 1.5*P032;P252=3*P004 + rand(0, 48);P253=0.25*P176 + 1.5*P010 + 1.5*P209;P254=0.25*P098 + 2*P247 + 1.5*P044 + 1.5*P006 + 0.25*P140 + rand(-10, 10);P255=0.5*P098 + 0.5*P015 + 0.5*P087 + 0.5*P045;P256=P203 - 0.5*P036 + 13.92;P257=2*P037 + P229;P258=1.5*P038 + 2*P022 + 0.25*P017 + 0.5*P047;P259=P230 + P016 + 0.25*P035 + P006 + 0.5*P177 + 42.64;P260=P232 + 2*P163 + 0.25*P032 + 1.5*P214 + 2*P003 + rand(-10, 10);P261=0.25*P031 + 1.5*P215 + 1.5*P001;P262=2*P129 + 0.25*P123 + 0.5*P207 + 35.49;P263=P004 + 2*P013 + 1.5*P006 + 0.25*P010 + 36.15;P264=P142 - P154 + 217143;P265=P028 + 0.25*P055 + 2*P025 + P047 + 28.17;P266=P014 - P027 + 264.4 + rand(0, 20);P267=1.5*P137 + rand(-5, 5);P268=0.5*P003 + 0.5*P034 + 0.25*P095;P269=2*P236 + 2*P025 + rand(0, 36);P270=P038 - P036 + 450.98;P271=P137 - 0.5*P034 + 152.03;P272=2*P196;P273=0.25*P037 + 2*P110;P274=1.5*P016 + P164 + 1.5*P020 + 0.25*P127 + 1.5*P008 + 32.06;P275=2*P074 + 1.5*P023 + 0.25*P116;P276=2*P013;P277=2*P011;P278=P103 + 1.5*P243 + P163 + 0.5*P245 + 20.13;P279=0.5*P008 + 0.25*P077 + 1.5*P016 + 1.5*P042 + 2*P088;P280=0.5*P131 + 1.5*P008 + 1.5*P011 + 0.25*P200 + 2*P061;P281=P249 - P007 + 7.49;P282=P123 + 2*P014;P283=1.5*P021 + 0.25*P042 + P157 + 0.5*P048 + P011 + rand(0, 10);P284=1.5*P003;P285=1.5*P033 + 0.25*P008 + P013 + 1.5*P096;P286=2*P046;P287=P041 - 0.25*P026 + 46.45;P288=1.5*P215;P289=P009 - 0.25*P234 + 205.06;P290=0.5*P048 + P232 + 0.5*P015 + 2*P047;P291=0.25*P255 + 0.5*P009 + rand(0, 24);P292=P002 - 0.25*P019 + 57.13 + rand(0, 10);P293=0.25*P095 + 1.5*P242 + 0.25*P043 + 0.5*P009;P294=1.5*P268 + P027;P295=P230 + 0.25*P006 + 2*P044 + 0.5*P027 + 17.03;P296=1.5*P079 + 0.25*P042 + 9.18 + rand(0, 20);P297=0.25*P005 + 0.5*P014 + 2*P034 + rand(0, 10);P298=3*P258;P299=2*P050 + 1.5*P155 + P004;P300=0.25*P020 + P095 + 1.5*P001 + P016 + P296"}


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
                 sel_start=0.35, type_hl=1.0, max_trades=600, th_hi=0.6, hi_q=0.75):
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
        self.th, self.kfee, self.close_kfee = th, kfee, close_kfee
        fg = self.gsd[self.is_form]
        cut = float(np.quantile(fg, hi_q)) if fg.size else 0.0
        self.th_vec = np.where(self.gsd >= cut, th_hi, th)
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
                    self.flow += cs * w * self.W[i]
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
            thr = self.th_vec * self.gsd + self.kfee * fee
            if closing:
                thr = self.close_kfee * fee
            g = self.gap
            up = f & (g > thr)
            dn = f & (g < -thr)
            tgt[up] = hi[up]
            tgt[dn] = lo[dn]
            if self.base_book:
                b = self.base_idx
                sc = self.flow
                scale = float(np.abs(sc).mean()) + 1e-9
                s = np.clip(sc / scale, -3.0, 3.0)
                bt = np.where(s > 0.05, 1.0, np.where(s < -0.05, -1.0, 0.0))
                bh = np.where(bt > 0, hi[b], np.where(bt < 0, lo[b], cur[b]))
                if not closing:
                    bh = np.where(bt > 0, np.minimum(hi[b], self.base_frac * hi[b]),
                                  np.where(bt < 0, np.maximum(lo[b], self.base_frac * lo[b]), cur[b]))
                tgt[b] = bh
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
