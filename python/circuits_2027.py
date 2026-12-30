"""2027 Formula 1 calendar: circuit metadata used by the multi-track simulator.

Calendar source: Formula 1 / FIA 2027 provisional calendar (24 rounds),
as published in December 2026. Dates and order may change.

Track lengths are official published lap lengths. Geometry for every
circuit except Las Vegas comes from the open "f1-circuits" GeoJSON
dataset (Tomislav Bacinger, MIT licence, vendored in data/source/). Las
Vegas keeps this project's own hand-digitised centreline and curvature.

`geojson_id` is the feature id inside data/source/f1-circuits.geojson.
`benchmark_s` is an optional historical qualifying reference lap (pole)
used only as a comparison point; leave it as None when not known.
"""
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Circuit:
    round: int
    key: str
    grand_prix: str
    circuit: str
    country: str
    dates_2027: str
    length_m: float
    geojson_id: str
    benchmark_s: Optional[float] = None
    benchmark_label: str = ""
    # Use the project's own hand-made curvature file instead of the GeoJSON.
    curvature_override: Optional[str] = None
    aliases: tuple = ()


CIRCUITS_2027 = (
    Circuit(1, "bahrain", "Bahrain Grand Prix", "Bahrain International Circuit", "Bahrain", "12-14 Mar", 5412.0, "bh-2002", aliases=('sakhir',)),
    Circuit(2, "jeddah", "Saudi Arabian Grand Prix", "Jeddah Corniche Circuit", "Saudi Arabia", "19-21 Mar", 6174.0, "sa-2021", aliases=('saudi',)),
    Circuit(3, "melbourne", "Australian Grand Prix", "Albert Park Circuit", "Australia", "2-4 Apr", 5278.0, "au-1953", aliases=('albert park',)),
    Circuit(4, "suzuka", "Japanese Grand Prix", "Suzuka International Racing Course", "Japan", "9-11 Apr", 5807.0, "jp-1962"),
    Circuit(5, "shanghai", "Chinese Grand Prix", "Shanghai International Circuit", "China", "16-18 Apr", 5451.0, "cn-2004"),
    Circuit(6, "miami", "Miami Grand Prix", "Miami International Autodrome", "USA", "30 Apr-2 May", 5412.0, "us-2022"),
    Circuit(7, "montreal", "Canadian Grand Prix", "Circuit Gilles-Villeneuve", "Canada", "21-23 May", 4361.0, "ca-1978", aliases=('gilles',)),
    Circuit(8, "monaco", "Monaco Grand Prix", "Circuit de Monaco", "Monaco", "4-6 Jun", 3337.0, "mc-1929"),
    Circuit(9, "portimao", "Portuguese Grand Prix", "Autodromo Internacional do Algarve", "Portugal", "18-20 Jun", 4653.0, "pt-2008", aliases=('algarve',)),
    Circuit(10, "silverstone", "British Grand Prix", "Silverstone Circuit", "Great Britain", "2-4 Jul", 5891.0, "gb-1948"),
    Circuit(11, "spielberg", "Austrian Grand Prix", "Red Bull Ring", "Austria", "9-11 Jul", 4318.0, "at-1969", aliases=('red bull ring',)),
    Circuit(12, "spa", "Belgian Grand Prix", "Circuit de Spa-Francorchamps", "Belgium", "23-25 Jul", 7004.0, "be-1925", aliases=('francorchamps',)),
    Circuit(13, "hungaroring", "Hungarian Grand Prix", "Hungaroring", "Hungary", "30 Jul-1 Aug", 4381.0, "hu-1986", aliases=('budapest',)),
    Circuit(14, "monza", "Italian Grand Prix", "Autodromo Nazionale Monza", "Italy", "3-5 Sep", 5793.0, "it-1922"),
    Circuit(15, "madring", "Spanish Grand Prix", "Madring", "Spain", "10-12 Sep", 5414.0, "es-2026", aliases=('madrid',)),
    Circuit(16, "baku", "Azerbaijan Grand Prix", "Baku City Circuit", "Azerbaijan", "24-26 Sep", 6003.0, "az-2016", aliases=('azerbaijan',)),
    Circuit(17, "istanbul", "Turkish Grand Prix", "Istanbul Park", "Turkey", "1-3 Oct", 5338.0, "tr-2005", aliases=('turkiye',)),
    Circuit(18, "singapore", "Singapore Grand Prix", "Marina Bay Street Circuit", "Singapore", "8-10 Oct", 4940.0, "sg-2008", aliases=('marina bay',)),
    Circuit(19, "austin", "United States Grand Prix", "Circuit of the Americas", "USA", "22-24 Oct", 5513.0, "us-2012", aliases=('cota',)),
    Circuit(20, "mexico_city", "Mexico City Grand Prix", "Autodromo Hermanos Rodriguez", "Mexico", "29-31 Oct", 4304.0, "mx-1962", aliases=('mexico',)),
    Circuit(21, "sao_paulo", "Sao Paulo Grand Prix", "Autodromo Jose Carlos Pace (Interlagos)", "Brazil", "5-7 Nov", 4309.0, "br-1940", aliases=('interlagos', 'brazil')),
    Circuit(22, "las_vegas", "Las Vegas Grand Prix", "Las Vegas Strip Circuit", "USA", "19-21 Nov", 6201.0, "us-2023",
            benchmark_s=92.312, benchmark_label="2024 Las Vegas GP pole",
            curvature_override="data/las_vegas_curvature.csv", aliases=('vegas',)),
    Circuit(23, "lusail", "Qatar Grand Prix", "Lusail International Circuit", "Qatar", "3-5 Dec", 5419.0, "qa-2004", aliases=('losail',)),
    Circuit(24, "yas_marina", "Abu Dhabi Grand Prix", "Yas Marina Circuit", "UAE", "10-12 Dec", 5281.0, "ae-2009", aliases=('abu dhabi',)),
)

BY_KEY = {c.key: c for c in CIRCUITS_2027}


def get_circuit(name):
    """Look up a circuit by key, round number, or a case-insensitive fragment."""
    text = str(name).strip().lower()
    if text in BY_KEY:
        return BY_KEY[text]
    if text.isdigit():
        for c in CIRCUITS_2027:
            if c.round == int(text):
                return c
    hits = [c for c in CIRCUITS_2027
            if text in c.key or text in c.grand_prix.lower()
            or text in c.circuit.lower() or text in c.country.lower()
            or any(text in a for a in c.aliases)]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise KeyError(f"No 2027 circuit matches '{name}'. Use --list to see options.")
    raise KeyError(f"'{name}' matches several circuits: {', '.join(c.key for c in hits)}")


if __name__ == "__main__":
    for c in CIRCUITS_2027:
        print(f"R{c.round:02d}  {c.key:<12} {c.grand_prix:<26} {c.length_m/1000:.3f} km  {c.dates_2027}")
