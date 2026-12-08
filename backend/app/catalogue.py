import re
from . import db
def canon(s): return re.sub(r"[^A-Z0-9]", "", re.sub(r"\bCORE\b", "", s.upper()))
GPU = ("GT 1030,GTX 1050,GTX 1050 Ti,GTX 1060,GTX 1070,GTX 1070 Ti,GTX 1080,GTX 1080 Ti,GTX 1650,GTX 1650 Super,GTX 1660,GTX 1660 Super,GTX 1660 Ti,"
 "RTX 2060,RTX 2060 Super,RTX 2070,RTX 2070 Super,RTX 2080,RTX 2080 Super,RTX 2080 Ti,RTX 3050,RTX 3060,RTX 3060 Ti,RTX 3070,RTX 3070 Ti,RTX 3080,RTX 3080 Ti,RTX 3090,"
 "RTX 4060,RTX 4060 Ti,RTX 4070,RTX 4070 Super,RTX 4070 Ti,RTX 4080,RTX 4090,RTX 5060,RTX 5060 Ti,RTX 5070,RTX 5070 Ti,RTX 5080,RTX 5090,"
 "RX 470,RX 480,RX 570,RX 580,RX 590,RX 5500 XT,RX 5600 XT,RX 5700,RX 5700 XT,RX 6500 XT,RX 6600,RX 6600 XT,RX 6650 XT,RX 6700 XT,RX 6750 XT,RX 6800,RX 6800 XT,RX 6900 XT,"
 "RX 7600,RX 7700 XT,RX 7800 XT,RX 7900 GRE,RX 7900 XT,RX 7900 XTX,Arc A380,Arc A750,Arc A770").split(",")
CPU = {"Ryzen 3": "1200,3100,3300X", "Ryzen 5": "1600,2600,3600,3600X,5500,5600,5600X,5600G,7600,7600X,9600X",
 "Ryzen 7": "1700,2700X,3700X,5700X,5700G,5800X,5800X3D,7700,7700X,7800X3D,9700X,9800X3D", "Ryzen 9": "3900X,5900X,5950X,7900X,7950X",
 "i3": "8100,9100F,10100F,12100F", "i5": "8400,9400F,10400F,11400F,12400F,12600K,13400F,13600K,14400F,14600K",
 "i7": "8700,8700K,9700K,10700,10700K,11700K,12700K,13700K,14700K", "i9": "9900K,10900K,11900K,12900K,13900K,14900K"}
VARIANTS = {"GTX 1060": [3, 6], "RTX 2060": [6, 12], "RTX 3050": [6, 8], "RTX 3060": [8, 12], "RTX 4060 Ti": [8, 16], "RX 570": [4, 8], "RX 580": [4, 8]}
CHIPSETS = "A320 B350 X370 B450 X470 A520 B550 X570 A620 B650 X670 H81 B85 Z97 H110 B150 Z170 Z270 H310 B360 B365 Z370 Z390 H410 B460 Z490 H510 B560 Z590 H610 B660 Z690 B760 Z790".split()
RAM_T, SSD_T, HDD_T, PSU_T = [4, 8, 16, 32, 64], [128, 256, 512, 1000, 2000], [500, 1000, 2000, 3000, 4000], [450, 500, 550, 600, 650, 750, 850, 1000]
def sz(g): return f"{g // 1000}TB" if g >= 1000 else f"{g}GB"
POSTAGE = dict(GPU=12, CPU=4, RAM=4, SSD=4, HDD=8, PSU=10, MOBO=10)

def items():
    for g in GPU:
        for v in VARIANTS.get(g) or [None]:
            n = f"{g} {v}GB" if v else g
            yield "GPU", n, n
    for fam, ms in CPU.items():
        for m in ms.split(","): yield "CPU", f"{fam} {m}", f"{fam} {m}"
    for g in RAM_T:
        for gen in ("DDR3", "DDR4", "DDR5"): yield "RAM", f"{g}GB {gen} RAM", f"{g}GB {gen} desktop RAM memory"
    for t in SSD_T: yield "SSD", f"{sz(t)} SSD", f"{sz(t)} SSD"
    for t in HDD_T: yield "HDD", f"{sz(t)} HDD", f"{sz(t)} hard drive 3.5 desktop"
    for w in PSU_T: yield "PSU", f"{w}W PSU", f"{w}W PSU power supply ATX"
    for c in CHIPSETS: yield "MOBO", f"{c} MOTHERBOARD", f"{c} motherboard"

def seed():
    for g in VARIANTS: db.q("DELETE FROM components WHERE cat='GPU' AND name=?", (g,))
    for cat, name, query in items():
        db.q("INSERT OR IGNORE INTO components(cat,name,key,query,interval_days,postage) VALUES(?,?,?,?,?,?)",
             (cat, name, canon(name), query, 7 if cat in ("GPU", "CPU") else 30, POSTAGE[cat]))

_G = """GT 1030|GTX 1050|GTX 1050 Ti|GTX 1060 6GB|GTX 1070|GTX 1070 Ti|GTX 1080|GTX 1080 Ti
GTX 1650|GTX 1650 Super|GTX 1660|GTX 1660 Super|GTX 1660 Ti
RTX 2060 6GB|RTX 2060 Super|RTX 2070|RTX 2070 Super|RTX 2080|RTX 2080 Super|RTX 2080 Ti
RTX 3050 6GB|RTX 3060 12GB|RTX 3060 Ti|RTX 3070|RTX 3070 Ti|RTX 3080|RTX 3080 Ti|RTX 3090
RTX 4060|RTX 4060 Ti 8GB|RTX 4070|RTX 4070 Super|RTX 4070 Ti|RTX 4080|RTX 4090
RTX 5060|RTX 5060 Ti|RTX 5070|RTX 5070 Ti|RTX 5080|RTX 5090
RX 5500 XT|RX 5600 XT|RX 5700|RX 5700 XT
RX 570 8GB|RX 580 8GB|RX 590
RX 6500 XT|RX 6600|RX 6600 XT|RX 6650 XT|RX 6700 XT|RX 6750 XT|RX 6800|RX 6800 XT|RX 6900 XT
RX 7600|RX 7700 XT|RX 7800 XT|RX 7900 GRE|RX 7900 XT|RX 7900 XTX
Arc A380|Arc A750|Arc A770
GTX 1060 6GB|RTX 2060 6GB|RTX 3060 12GB|RTX 4060|RTX 5060
GTX 1070|RTX 2070|RTX 3070|RTX 4070|RTX 5070
GTX 1080|RTX 2080|RTX 3080|RTX 4080|RTX 5080
RX 580 8GB|RX 5600 XT|RX 6600|RX 7600
RX 5700 XT|RX 6700 XT|RX 7700 XT"""
_C = """Ryzen 5 5500|Ryzen 5 5600|Ryzen 5 5600X
Ryzen 7 5700X|Ryzen 7 5800X|Ryzen 7 5800X3D
Ryzen 5 5600X|Ryzen 7 5800X|Ryzen 9 5900X|Ryzen 9 5950X
Ryzen 5 7600|Ryzen 5 7600X|Ryzen 7 7700|Ryzen 7 7700X|Ryzen 9 7900X|Ryzen 9 7950X
i3 10100F|i5 10400F|i7 10700|i7 10700K|i9 10900K
i3 12100F|i5 12400F|i5 12600K|i7 12700K|i9 12900K
i5 13400F|i5 13600K|i7 13700K|i9 13900K
i5 14400F|i5 14600K|i7 14700K|i9 14900K
Ryzen 5 1600|Ryzen 5 2600|Ryzen 5 3600|Ryzen 5 5600|Ryzen 5 7600
Ryzen 7 1700|Ryzen 7 2700X|Ryzen 7 3700X|Ryzen 7 5700X|Ryzen 7 7700
i5 8400|i5 10400F|i5 12400F|i5 14400F
i7 8700|i7 10700|i7 12700K|i7 14700K"""
# (names lowest to highest, lowest allowed price ratio between neighbours). Used to flag implausible price gaps.
LADDERS = [(l.split("|"), 0.97) for l in (_G + "\n" + _C).split("\n")]
LADDERS += [([f"{g}GB {d} RAM" for g in RAM_T], 0.85) for d in ("DDR3", "DDR4", "DDR5")]
LADDERS += [([f"{g}GB {d} RAM" for d in ("DDR3", "DDR4", "DDR5")], 0.85) for g in (8, 16, 32)]
LADDERS += [([f"{sz(t)} SSD" for t in SSD_T], 0.85), ([f"{sz(t)} HDD" for t in HDD_T], 0.85), ([f"{w}W PSU" for w in PSU_T], 0.8)]
