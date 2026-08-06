from dataclasses import dataclass, field
from typing import Optional


@dataclass
class SpeakerPosition:
    name: str
    cab_type: str  # "satellite", "subwoofer", "center"
    qty: int
    default_driver: str
    spec_key: str = ""  # key into profile.spec_overrides, falls back to profile.<cab_type>


@dataclass
class SystemTopology:
    name: str
    label: str
    channels: int
    subs: int
    atmos: int
    description: str
    positions: list[SpeakerPosition] = field(default_factory=list)

    @property
    def total_speakers(self) -> int:
        return sum(p.qty for p in self.positions)

    @property
    def amplified_channels(self) -> int:
        """Canais amplificados que o sistema exige (frontais + sub + atmos).

        Ex: 2.0 → 2, 2.1 → 3, 5.1 → 6, 7.1 → 8, 7.1.4 → 12.
        Usado para validar o amplificador escolhido no perfil.
        """
        return self.channels + (1 if self.subs > 0 else 0) + self.atmos

    @property
    def label_short(self) -> str:
        if self.atmos:
            return f"{self.channels}.{self.subs}.{self.atmos}"
        return f"{self.channels}.{self.subs}"


# Missing relevant topologies analysis:
#   2.0  — Stereo (exists)
#   2.1  — HT básico (exists)
#   2.2  — Stereo + 2 subs (exists)
#   3.1  — Front + center + sub (exists)
#   4.1  — Front + surround + sub (exists)
#   5.1  — HT completo (exists)
#   5.1.2 — 5.1 + 2 atmos (exists)
#   7.1.4 — Imersivo full (exists)
#   7.1  — 7.1 sem atmos (added below)
#   6.1  — 6.1 com rear center (added below)
#   5.1.4 — 5.1 + 4 atmos (added below)
#   7.1.2 — 7.1 + 2 atmos (added below)
#   3.0  — Front + center sem sub (added below)
#   6.0  — 6.0 sem sub (added below)
TOPOLOGIES: dict[str, SystemTopology] = {
    "2.0": SystemTopology(
        name="2.0", label="2.0 — Estéreo",
        channels=2, subs=0, atmos=0,
        description="Dois satélites stereo, sem subwoofer. Ideal para música.",
        positions=[
            SpeakerPosition("Front L/R", "satellite", 2, "BOMBER6-100-4"),
        ],
    ),
    "2.1": SystemTopology(
        name="2.1", label="2.1 — Home Theater Básico",
        channels=2, subs=1, atmos=0,
        description="Dois satélites + subwoofer. Configuração atual do Aurora.",
        positions=[
            SpeakerPosition("Front L/R", "satellite", 2, "BOMBER6-100-4"),
            SpeakerPosition("Subwoofer", "subwoofer", 1, "BOMBER10-4"),
        ],
    ),
    "3.1": SystemTopology(
        name="3.1", label="3.1 — Central + Sub",
        channels=3, subs=1, atmos=0,
        description="Front L/R +中央 + subwoofer. Diálogo dedicado.",
        positions=[
            SpeakerPosition("Front L/R", "satellite", 2, "BOMBER6-100-4"),
            SpeakerPosition("Center", "center", 1, "BOMBER6-100-4"),
            SpeakerPosition("Subwoofer", "subwoofer", 1, "BOMBER10-4"),
        ],
    ),
    "4.1": SystemTopology(
        name="4.1", label="4.1 — Surround",
        channels=4, subs=1, atmos=0,
        description="Front + surround + sub. Surround compacto.",
        positions=[
            SpeakerPosition("Front L/R", "satellite", 2, "BOMBER6-100-4"),
            SpeakerPosition("Surround L/R", "satellite", 2, "BOMBER6-60-4"),
            SpeakerPosition("Subwoofer", "subwoofer", 1, "BOMBER10-4"),
        ],
    ),
    "5.1": SystemTopology(
        name="5.1", label="5.1 — Home Theater Completo",
        channels=5, subs=1, atmos=0,
        description="Front + center + surround + sub. Padrão home theater.",
        positions=[
            SpeakerPosition("Front L/R", "satellite", 2, "BOMBER6-100-4"),
            SpeakerPosition("Center", "center", 1, "BOMBER6-100-4"),
            SpeakerPosition("Surround L/R", "satellite", 2, "BOMBER6-60-4"),
            SpeakerPosition("Subwoofer", "subwoofer", 1, "BOMBER10-4"),
        ],
    ),
    "5.1.2": SystemTopology(
        name="5.1.2", label="5.1.2 — Dolby Atmos",
        channels=5, subs=1, atmos=2,
        description="5.1 + 2 atmos embutidos no teto.",
        positions=[
            SpeakerPosition("Front L/R", "satellite", 2, "BOMBER6-100-4"),
            SpeakerPosition("Center", "center", 1, "BOMBER6-100-4"),
            SpeakerPosition("Surround L/R", "satellite", 2, "BOMBER6-60-4"),
            SpeakerPosition("Atmos L/R", "atmos", 2, "BOMBER6-100-4"),
            SpeakerPosition("Subwoofer", "subwoofer", 1, "BOMBER10-4"),
        ],
    ),
    "2.2": SystemTopology(
        name="2.2", label="2.2 — Estéreo + Sub Duplo",
        channels=2, subs=2, atmos=0,
        description="Estéreo com dois subwoofers para resposta de graves mais uniforme.",
        positions=[
            SpeakerPosition("Front L/R", "satellite", 2, "BOMBER6-100-4"),
            SpeakerPosition("Subwoofer L", "subwoofer", 1, "BOMBER10-4"),
            SpeakerPosition("Subwoofer R", "subwoofer", 1, "BOMBER10-4"),
        ],
    ),
    "7.1.4": SystemTopology(
        name="7.1.4", label="7.1.4 — Imersivo Full",
        channels=7, subs=1, atmos=4,
        description="Sistema imersivo completo: front, center, surround, rear, atmos, sub.",
        positions=[
            SpeakerPosition("Front L/R", "satellite", 2, "BOMBER6-100-4"),
            SpeakerPosition("Center", "center", 1, "BOMBER6-100-4"),
            SpeakerPosition("Surround L/R", "satellite", 2, "BOMBER6-60-4"),
            SpeakerPosition("Rear L/R", "satellite", 2, "BOMBER6-60-4"),
            SpeakerPosition("Atmos L/R", "atmos", 2, "BOMBER6-100-4"),
            SpeakerPosition("Atmos Rear L/R", "atmos", 2, "BOMBER6-100-4"),
            SpeakerPosition("Subwoofer", "subwoofer", 1, "BOMBER10-4"),
        ],
    ),
    "7.1": SystemTopology(
        name="7.1", label="7.1 — 7.1 Sem Atmos",
        channels=7, subs=1, atmos=0,
        description="Front, center, surround, rear e sub. Sem canais de altura.",
        positions=[
            SpeakerPosition("Front L/R", "satellite", 2, "BOMBER6-100-4"),
            SpeakerPosition("Center", "center", 1, "BOMBER6-100-4"),
            SpeakerPosition("Surround L/R", "satellite", 2, "BOMBER6-60-4"),
            SpeakerPosition("Rear L/R", "satellite", 2, "BOMBER6-60-4"),
            SpeakerPosition("Subwoofer", "subwoofer", 1, "BOMBER10-4"),
        ],
    ),
    "7.1.2": SystemTopology(
        name="7.1.2", label="7.1.2 — Atmos Básico",
        channels=7, subs=1, atmos=2,
        description="7.1 com 2 atmos frontais. Imersão moderada.",
        positions=[
            SpeakerPosition("Front L/R", "satellite", 2, "BOMBER6-100-4"),
            SpeakerPosition("Center", "center", 1, "BOMBER6-100-4"),
            SpeakerPosition("Surround L/R", "satellite", 2, "BOMBER6-60-4"),
            SpeakerPosition("Rear L/R", "satellite", 2, "BOMBER6-60-4"),
            SpeakerPosition("Atmos L/R", "atmos", 2, "BOMBER6-100-4"),
            SpeakerPosition("Subwoofer", "subwoofer", 1, "BOMBER10-4"),
        ],
    ),
    "5.1.4": SystemTopology(
        name="5.1.4", label="5.1.4 — Atmos Completo",
        channels=5, subs=1, atmos=4,
        description="5.1 com 4 atmos (frontais + traseiras). Máxima imersão sem rear dedicados.",
        positions=[
            SpeakerPosition("Front L/R", "satellite", 2, "BOMBER6-100-4"),
            SpeakerPosition("Center", "center", 1, "BOMBER6-100-4"),
            SpeakerPosition("Surround L/R", "satellite", 2, "BOMBER6-60-4"),
            SpeakerPosition("Atmos L/R", "atmos", 2, "BOMBER6-100-4"),
            SpeakerPosition("Atmos Rear L/R", "atmos", 2, "BOMBER6-100-4"),
            SpeakerPosition("Subwoofer", "subwoofer", 1, "BOMBER10-4"),
        ],
    ),
    "6.1": SystemTopology(
        name="6.1", label="6.1 — 6.1 com Surround Traseiro",
        channels=6, subs=1, atmos=0,
        description="Front, center, surround, rear center e sub. Configuração cinema clássica.",
        positions=[
            SpeakerPosition("Front L/R", "satellite", 2, "BOMBER6-100-4"),
            SpeakerPosition("Center", "center", 1, "BOMBER6-100-4"),
            SpeakerPosition("Surround L/R", "satellite", 2, "BOMBER6-60-4"),
            SpeakerPosition("Rear Center", "center", 1, "BOMBER6-60-4"),
            SpeakerPosition("Subwoofer", "subwoofer", 1, "BOMBER10-4"),
        ],
    ),
    "3.0": SystemTopology(
        name="3.0", label="3.0 — Estéreo + Central",
        channels=3, subs=0, atmos=0,
        description="Front L/R + central, sem subwoofer. Ideal para música e diálogo.",
        positions=[
            SpeakerPosition("Front L/R", "satellite", 2, "BOMBER6-100-4"),
            SpeakerPosition("Center", "center", 1, "BOMBER6-100-4"),
        ],
    ),
    "6.0": SystemTopology(
        name="6.0", label="6.0 — 6.0 Sem Sub",
        channels=6, subs=0, atmos=0,
        description="Front, center, surround, rear center. Sem subwoofer, resposta estendida pelos frontais.",
        positions=[
            SpeakerPosition("Front L/R", "satellite", 2, "BOMBER6-100-4"),
            SpeakerPosition("Center", "center", 1, "BOMBER6-100-4"),
            SpeakerPosition("Surround L/R", "satellite", 2, "BOMBER6-60-4"),
            SpeakerPosition("Rear Center", "center", 1, "BOMBER6-60-4"),
        ],
    ),
}


def get_topology(name: str) -> SystemTopology:
    return TOPOLOGIES[name]


def list_topologies() -> list[str]:
    return list(TOPOLOGIES.keys())


def topology_choices() -> list[tuple[str, str]]:
    return [(k, v.label) for k, v in TOPOLOGIES.items()]
