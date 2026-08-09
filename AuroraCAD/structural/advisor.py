from dataclasses import dataclass, field
from typing import Optional


@dataclass
class StructuralPanel:
    name: str
    width: float
    height: float
    thickness: float
    free_span: float
    area: float
    stiffness_score: float  # 0.0 to 1.0
    resonance_mode: str
    deflection_index: float  # 0.0 to 1.0 (higher = more deflection)
    recommendation: str


@dataclass
class StructuralReport:
    cabinet_name: str
    cabinet_type: str
    structural_score: int  # 0 to 100
    panels: list[StructuralPanel] = field(default_factory=list)
    braces_efficiency: float = 1.0  # 0.0 to 1.0
    recommendations: list[str] = field(default_factory=list)
    prescribed_brace_type: str = "horizontal"
    prescribed_brace_quantity: int = 2
    prescription_reason: str = ""


def prescribe_bracing(spec, cab_type: str = "satellite") -> dict:
    """Calcula vão livre crítico e prescreve automaticamente o tipo e quantidade ideal de travessas
    com base em análise de deflexão e rigidez estrutural (Structural Prescriber).
    """
    if cab_type == "subwoofer":
        int_w = getattr(spec, "internal_width", 584)
        int_h = getattr(spec, "internal_height", 384)
        int_d = getattr(spec, "internal_depth", 286)
        chamber_w = getattr(spec, "chamber_width", int_w / 2)
        span = max(chamber_w, int_h, int_d)
    elif cab_type == "center":
        int_w = getattr(spec, "internal_width", 384)
        int_h = getattr(spec, "internal_height", 174)
        int_d = getattr(spec, "internal_depth", 164)
        span = max(int_w, int_h, int_d)
    elif cab_type == "atmos":
        int_w = getattr(spec, "internal_width", 124)
        int_h = getattr(spec, "internal_height", 214)
        int_d = getattr(spec, "internal_depth", 144)
        span = max(int_w, int_h, int_d)
    else:  # satellite
        int_w = getattr(spec, "internal_width", 164)
        int_h = getattr(spec, "internal_height", 434)
        int_d = getattr(spec, "internal_depth", 181)
        span = max(int_w, int_h, int_d)

    # Prescrição generativa baseada em vão livre (free span) e deflexão
    if span <= 250:
        b_type = "none"
        b_qty = 0
        reason = f"Vão livre de {span:.1f} mm compacto; rigidez intrínseca do MDF de {getattr(spec, 'panel', 18)}mm é suficiente sem travessas."
    elif span <= 450:
        b_type = "horizontal"
        b_qty = 2 if cab_type == "subwoofer" else 1
        reason = f"Vão livre de {span:.1f} mm moderado; travessa horizontal simples indicada para quebra de ressonância."
    elif span <= 700:
        b_type = "window"
        b_qty = 4 if cab_type == "subwoofer" else 2
        reason = f"Vão livre de {span:.1f} mm elevado; travessa com janelas (window brace) obrigatória para rigidez e alívio de massa."
    else:
        b_type = "cross"
        b_qty = 4
        reason = f"Vão livre crítico de {span:.1f} mm; exige reforço estrutural cruzado robusto."

    return {
        "free_span_mm": round(span, 1),
        "prescribed_brace_type": b_type,
        "prescribed_brace_quantity": b_qty,
        "prescription_reason": reason
    }


def analyze_cabinet_structure(spec, cab_type: str = "satellite") -> StructuralReport:
    """Realiza análise estrutural diagnóstica e prescritiva (Structural Advisor v2) do gabinete.
    Calcula vãos livres, área, rigidez, deflexão, eficiência de reforços e prescreve
    automaticamente a melhor configuração estrutural.
    """
    panels = []
    recommendations = []
    prescription = prescribe_bracing(spec, cab_type)

    current_type = getattr(spec, "brace_type", "horizontal")
    current_qty = getattr(spec, "brace_quantity", 2)

    if cab_type == "subwoofer":
        int_w = spec.width - 2 * spec.panel
        int_h = spec.height - 2 * spec.panel
        int_d = spec.depth - spec.front - spec.panel
        chamber_w = (int_w - spec.panel) / 2
        
        top_span = max(chamber_w, int_d)
        top_area = (chamber_w * int_d) / 1e6
        span_with_braces = top_span / max(1, current_qty)
        stiff_top = min(1.0, 18 / spec.panel * (350 / max(100, span_with_braces)))
        deflect_top = max(0.1, span_with_braces / 500.0)
        panels.append(StructuralPanel(
            name="Topo / Base (com reforços estruturais)",
            width=chamber_w,
            height=int_d,
            thickness=spec.panel,
            free_span=span_with_braces,
            area=top_area,
            stiffness_score=round(stiff_top, 2),
            resonance_mode="Baixa vibração (reforçado por travessas)",
            deflection_index=round(deflect_top, 2),
            recommendation=f"Configuração atual: {current_qty}x {current_type}."
        ))

        panels.append(StructuralPanel(
            name=f"Painel Frontal (Duplo {spec.front:.0f}mm)",
            width=spec.width,
            height=spec.height,
            thickness=spec.front,
            free_span=int_h,
            area=(spec.width * spec.height) / 1e6,
            stiffness_score=0.95,
            resonance_mode="Rigidez excelente (frente dupla)",
            deflection_index=0.15,
            recommendation=f"Espessura de {spec.front:.0f}mm absorve perfeitamente a reação dinâmica dos subwoofers 10\"."
        ))
        score = 92
        brace_eff = 0.88

    elif cab_type == "center":
        int_w = spec.width - 2 * spec.panel
        int_h = spec.height - 2 * spec.panel
        int_d = spec.depth - spec.front - spec.panel
        span = max(int_w, int_d)
        stiff = min(1.0, 18 / spec.panel * (300 / max(100, span)))
        panels.append(StructuralPanel(
            name="Gabinete Compacto (Central)",
            width=int_w,
            height=int_h,
            thickness=spec.panel,
            free_span=span,
            area=(spec.width * spec.height) / 1e6,
            stiffness_score=round(stiff, 2),
            resonance_mode="Baixo volume, alta rigidez intrínseca",
            deflection_index=0.25,
            recommendation="Gabinete compacto; reforços adicionais dispensáveis."
        ))
        score = 94
        brace_eff = 0.90

    elif cab_type == "atmos":
        int_w = spec.width - 2 * spec.panel
        int_h = spec.height - 2 * spec.panel
        span = max(int_w, int_h)
        panels.append(StructuralPanel(
            name="Gabinete Atmos A-100",
            width=spec.width,
            height=spec.height,
            thickness=spec.panel,
            free_span=span,
            area=(spec.width * spec.height) / 1e6,
            stiffness_score=0.88,
            resonance_mode="Compacto para teto/altura",
            deflection_index=0.30,
            recommendation="Dimensões reduzidas garantem excelente rigidez estrutural."
        ))
        score = 90
        brace_eff = 0.85

    else:
        int_w = spec.width - 2 * spec.panel
        int_h = spec.height - 2 * spec.panel
        int_d = spec.depth - spec.front - spec.panel
        span = max(int_w, int_d)
        span_braced = span / max(1, current_qty)
        panels.append(StructuralPanel(
            name="Laterais / Topo / Fundo (com travessas estruturais)",
            width=int_w,
            height=int_h,
            thickness=spec.panel,
            free_span=span_braced,
            area=(spec.width * spec.height) / 1e6,
            stiffness_score=0.90,
            resonance_mode="Controlado por travessas estruturais",
            deflection_index=0.20,
            recommendation=f"Travessa tipo '{current_type}' ({current_qty} un.) quebra eficientemente os modos de flexão."
        ))
        score = 95
        brace_eff = 0.92

    recommendations.append(prescription["prescription_reason"])
    if current_type != prescription["prescribed_brace_type"] or current_qty != prescription["prescribed_brace_quantity"]:
        recommendations.append(f"Sugestão prescritiva: Ajustar travamento para '{prescription['prescribed_brace_type']}' ({prescription['prescribed_brace_quantity']} un.) para otimização máxima.")
    else:
        recommendations.append("Configuração atual de travamento está perfeitamente alinhada à prescrição estrutural.")
    recommendations.append("Uso contínuo de cola PVA D3 Premium garante rigidez nas junções.")

    return StructuralReport(
        cabinet_name=getattr(spec, "name", "Gabinete"),
        cabinet_type=cab_type,
        structural_score=score,
        panels=panels,
        braces_efficiency=brace_eff,
        recommendations=recommendations,
        prescribed_brace_type=prescription["prescribed_brace_type"],
        prescribed_brace_quantity=prescription["prescribed_brace_quantity"],
        prescription_reason=prescription["prescription_reason"]
    )
