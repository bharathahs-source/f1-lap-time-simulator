"""Real 2026 qualifying benchmark laps for circuits on the 2027 calendar.

`fastest_s` is the fastest lap of Grand Prix qualifying (Q3), not the grid
pole after penalties (Las Vegas 2026: Antonelli fastest, Verstappen started
from pole after Antonelli's grid penalty). Sprint qualifying is not used.

`usable` is False for sessions that are not representative of a dry
qualifying lap (wet, or rain-affected). `conditions` records what the
source said; "not stated" means the source gave no weather information and
no rain was reported.

2027 circuits without a 2026 Grand Prix: Jeddah (2026 race cancelled),
Bahrain/Sakhir (2026 round moved to Sepang), Portimao and Istanbul (not on
the 2026 calendar).

Sources were read on 28 December 2026.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Benchmark:
    key: str
    fastest_s: float
    driver: str
    conditions: str
    usable: bool
    source: str


def _t(text):
    m, s = text.split(":")
    return int(m) * 60 + float(s)


WIKI = "https://en.wikipedia.org/wiki/2026_{}_Grand_Prix"
CRASH = "https://www.crash.net/f1/results/"

POLES_2026 = (
    Benchmark("melbourne", _t("1:18.518"), "George Russell", "not stated", True, WIKI.format("Australian")),
    Benchmark("shanghai", _t("1:32.064"), "Kimi Antonelli", "not stated (no rain reported)", True, WIKI.format("Chinese")),
    Benchmark("suzuka", _t("1:28.778"), "Kimi Antonelli", "not stated", True, WIKI.format("Japanese")),
    Benchmark("miami", _t("1:27.798"), "Kimi Antonelli", "dry, hot", True, WIKI.format("Miami")),
    Benchmark("montreal", _t("1:12.578"), "George Russell", "not stated (rain only before the race)", True, WIKI.format("Canadian")),
    Benchmark("monaco", _t("1:12.051"), "Kimi Antonelli", "not stated", True, WIKI.format("Monaco")),
    Benchmark("spielberg", _t("1:06.113"), "George Russell", "dry, hot", True, WIKI.format("Austrian")),
    Benchmark("silverstone", _t("1:28.111"), "Kimi Antonelli", "dry", True, WIKI.format("British")),
    Benchmark("spa", _t("1:44.361"), "Kimi Antonelli", "dry", True, WIKI.format("Belgian")),
    Benchmark("hungaroring", _t("1:17.207"), "Lando Norris", "not stated", True,
              CRASH + "1101808/1/2026-f1-hungarian-gp-full-qualifying-results"),
    Benchmark("monza", _t("1:21.786"), "Pierre Gasly", "not stated", True,
              CRASH + "1103771/1/f1-2026-italian-grand-prix-full-qualifying-result-monza"),
    Benchmark("madring", _t("1:31.824"), "Lando Norris", "dry tyres used", True, WIKI.format("Spanish")),
    Benchmark("baku", _t("1:42.526"), "George Russell", "not stated", True,
              CRASH + "1105457/1/f1-azerbaijan-grand-prix-full-qualifying-results"),
    Benchmark("singapore", _t("1:31.373"), "Max Verstappen", "not stated", True,
              CRASH + "1107170/1/f1-singapore-grand-prix-full-qualifying-results"),
    Benchmark("austin", _t("1:34.035"), "Kimi Antonelli", "not stated", True,
              CRASH + "1108380/1/f1-us-grand-prix-full-qualifying-results"),
    Benchmark("mexico_city", _t("1:16.514"), "Lewis Hamilton", "not stated", True,
              CRASH + "1109056/1/f1-mexico-grand-prix-full-qualifying-results"),
    Benchmark("sao_paulo", _t("1:27.470"), "Lando Norris", "WET, red-flagged for heavy rain", False,
              CRASH + "1109817/1/f1-brazil-grand-prix-full-qualifying-results"),
    Benchmark("las_vegas", _t("1:33.893"), "Kimi Antonelli (Verstappen started on pole after penalty)",
              "not stated", True, "https://www.planetf1.com/news/f1-results-las-vegas-grand-prix-2026-qualifying"),
    Benchmark("lusail", _t("1:21.695"), "George Russell", "not stated", True,
              "https://crash.net/f1/results/1111355/1/f1-qatar-grand-prix-full-qualifying-results"),
    Benchmark("yas_marina", _t("1:23.956"), "Isack Hadjar", "not stated (night session)", True,
              CRASH + "1112083/1/f1-abu-dhabi-grand-prix-full-qualifying-results"),
)

BY_KEY = {b.key: b for b in POLES_2026}
USABLE = tuple(b for b in POLES_2026 if b.usable)
