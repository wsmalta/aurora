"""DXF exporter — generates professional DXF files with layers and title block."""

import os
from drawings.engine import DrawingContext
from config.master_spec import SatelliteSpec, SubwooferSpec


def generate_satellite_dxf(filepath: str, cabinet_name: str = "SATELITE S-165", drawing_code: str = "SAT-002") -> None:
    """Generate a professional DXF with orthographic views, sections, layers, and title block."""
    from drawings.orthographic import generate_satellite_orthographic
    from drawings.sections import generate_satellite_sections
    from config.master_spec import SatelliteSpec

    s = SatelliteSpec()

    views = generate_satellite_orthographic()
    sections = generate_satellite_sections()

    with DrawingContext() as ctx:
        ctx.title_block.title = f"{cabinet_name} — VISTAS ORTOGRAFICAS"
        ctx.title_block.drawing_number = drawing_code
        ctx.title_block.scale = "1:2"
        ctx.title_block.material = "MDF 18 mm"

        # Layout: front + top + side, stacked with margins
        ctx.add_ortho_view(views["front"], offset_x=30, offset_y=80)
        ctx.add_ortho_view(views["top"], offset_x=30, offset_y=80 + views["front"].height + 20)
        ctx.add_ortho_view(views["side"], offset_x=30 + views["front"].width + 20, offset_y=80)

        ctx.save_dxf(filepath)


def generate_subwoofer_dxf(filepath: str, cabinet_name: str = 'SUBWOOFER DUAL 10"', drawing_code: str = "SUB-002") -> None:
    """Generate a professional DXF with orthographic views, sections, layers, and title block."""
    from drawings.orthographic import generate_subwoofer_orthographic
    from drawings.sections import generate_subwoofer_sections
    from config.master_spec import SubwooferSpec

    s = SubwooferSpec()

    views = generate_subwoofer_orthographic()
    sections = generate_subwoofer_sections()

    with DrawingContext() as ctx:
        ctx.title_block.title = f'{cabinet_name} — VISTAS ORTOGRAFICAS'
        ctx.title_block.drawing_number = drawing_code
        ctx.title_block.scale = "1:3"
        ctx.title_block.material = "MDF 18 mm"

        ctx.add_ortho_view(views["front"], offset_x=30, offset_y=80)
        ctx.add_ortho_view(views["top"], offset_x=30, offset_y=80 + views["front"].height + 20)
        ctx.add_ortho_view(views["side"], offset_x=30 + views["front"].width + 20, offset_y=80)

        ctx.save_dxf(filepath)
