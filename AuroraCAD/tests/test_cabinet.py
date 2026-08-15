"""Tests for cabinet models — 3D volume, mass, panels."""

import pytest
from models.satellite import SatelliteCabinet
from models.subwoofer import SubwooferCabinet


class TestSatelliteCabinet:
    @pytest.fixture
    def cab(self):
        return SatelliteCabinet()

    def test_panel_count(self, cab):
        assert len(cab.panels) == 8

    def test_internal_volume(self, cab):
        assert cab.internal_volume_liters == pytest.approx(12.88, abs=0.1)

    def test_3d_volume_matches_formula(self, cab):
        assert cab.cad_internal_volume_liters == pytest.approx(cab.internal_volume_liters, abs=1.0)

    def test_mdf_volume_positive(self, cab):
        assert cab.cad_volume_liters > 0
        assert cab.total_mdf_volume_liters > 0

    def test_mass_reasonable(self, cab):
        mass = cab.estimate_weight_kg()
        assert 5 < mass < 20

    def test_mdf_area_positive(self, cab):
        assert cab.total_mdf_area_m2 > 0.1

    def test_build_3d_returns_solid(self, cab):
        assert cab._solid_3d is not None
        vol = cab._solid_3d.val().Volume()
        assert vol > 0

    def test_panel_dimensions_match_spec(self, cab):
        s = cab.spec
        front = cab.panels[0]
        assert front.width == s.width
        assert front.height == s.height
        assert front.thickness == s.panel
        side = [p for p in cab.panels if "Lateral" in p.name][0]
        assert side.height == s.depth - s.front
        top = [p for p in cab.panels if p.name == "Topo"][0]
        assert top.height == s.depth - s.front

    def test_woofer_center(self, cab):
        cx = cab.spec.woofer_center_x
        assert cx == pytest.approx(cab.spec.width / 2, abs=0.1)


class TestSubwooferCabinet:
    @pytest.fixture
    def cab(self):
        return SubwooferCabinet()

    def test_panel_count(self, cab):
        assert len(cab.panels) == 13

    def test_chamber_volume(self, cab):
        assert cab.chamber_volume_liters == pytest.approx(30.09, abs=0.1)

    def test_3d_volume_positive(self, cab):
        assert cab.cad_internal_volume_liters > 0
        assert cab.cad_volume_liters > 0

    def test_3d_volume_matches_dual_chamber_formula(self, cab):
        expected = cab.chamber_volume_liters * 2
        # Driver pass-through holes + chamfers open the front panel, adding a
        # bit of cavity volume beyond the sealed-box formula (~3 L for 2x Ø233).
        assert cab.cad_internal_volume_liters == pytest.approx(expected, abs=4.0)

    def test_mass_reasonable(self, cab):
        mass = cab.estimate_weight_kg()
        assert 20 < mass < 50

    def test_mdf_area_positive(self, cab):
        assert cab.total_mdf_area_m2 > 0.5

    def test_build_3d_returns_solid(self, cab):
        assert cab._solid_3d is not None
        vol = cab._solid_3d.val().Volume()
        assert vol > 0

    def test_dual_drivers(self, cab):
        s = cab.spec
        assert s.driver_left_x == pytest.approx(s.width / 4, abs=0.1)
        assert s.driver_right_x == pytest.approx(3 * s.width / 4, abs=0.1)

    def test_braces_count(self, cab):
        braces = [p for p in cab.panels if "Travessa" in p.name]
        assert len(braces) == cab.spec.brace_quantity

    def test_dividers_count(self, cab):
        dividers = [p for p in cab.panels if "ivis" in p.name]
        assert len(dividers) == 2

    def test_single_chamber_subwoofer(self):
        from models.subwoofer import SubwooferCabinet
        from config.master_spec import SubwooferSpec

        spec = SubwooferSpec(num_chambers=1)
        cab = SubwooferCabinet(spec=spec)
        assert not spec.has_divider
        assert spec.num_drivers == 1
        dividers = [p for p in cab.panels if "ivis" in p.name]
        assert len(dividers) == 0
        assert cab._solid_3d is not None
        assert cab.cad_internal_volume_liters > 0


class TestCenterCabinet:
    @pytest.fixture
    def cab(self):
        from models.center import CenterCabinet

        return CenterCabinet()

    def test_panel_count(self, cab):
        assert len(cab.panels) == 7

    def test_internal_volume(self, cab):
        expected = (
            cab.spec.internal_width * cab.spec.internal_height * cab.spec.internal_depth
        ) / 1_000_000
        assert cab.internal_volume_liters == pytest.approx(expected, abs=0.01)

    def test_3d_volume_positive(self, cab):
        assert cab.cad_internal_volume_liters is not None
        assert cab.cad_internal_volume_liters > 0
        assert cab.cad_volume_liters > 0

    def test_3d_volume_matches_formula(self, cab):
        assert cab.cad_internal_volume_liters == pytest.approx(cab.internal_volume_liters, abs=1.0)

    def test_mass_reasonable(self, cab):
        mass = cab.estimate_weight_kg()
        assert 4 < mass < 15

    def test_mdf_area_positive(self, cab):
        assert cab.total_mdf_area_m2 > 0.1

    def test_build_3d_returns_solid(self, cab):
        assert cab._solid_3d is not None
        vol = cab._solid_3d.val().Volume()
        assert vol > 0

    def test_woofer_and_tweeter_on_front(self, cab):
        front = [p for p in cab.panels if "Frente" in p.name]
        assert len(front) == 2
        assert all(len(p.cutouts) > 0 or len(p.recesses) > 0 for p in front)

    def test_side_panels_height(self, cab):
        sides = [p for p in cab.panels if "Lateral" in p.name]
        assert len(sides) == 2
        body_depth = cab.spec.depth - cab.spec.front
        for s in sides:
            assert s.height == body_depth

    def test_internal_panels_fit_inside(self, cab):
        s = cab.spec
        top = [p for p in cab.panels if p.name == "Topo"][0]
        assert top.width == s.internal_width
        back = [p for p in cab.panels if p.name == "Fundo"][0]
        assert back.width == s.internal_width
        assert back.height == s.internal_height


class TestValidation:
    def test_valid_satellite_spec(self):
        from config.master_spec import SatelliteSpec
        from core.validation import validate_spec

        spec = SatelliteSpec()
        errors = validate_spec(spec)
        errs = [e for e in errors if e.severity == "ERROR"]
        assert len(errs) == 0

    def test_oversized_driver_satellite_spec(self):
        from config.master_spec import SatelliteSpec
        from core.validation import validate_spec

        spec = SatelliteSpec(width=150, woofer_recess_diameter=200)
        errors = validate_spec(spec)
        errs = [e for e in errors if e.severity == "ERROR"]
        assert len(errs) > 0
        assert any("excede" in e.message or "largura" in e.message for e in errs)


class TestTerminalHole:
    """Furo redondo do borne no painel traseiro (terminal_hole_diameter)."""

    def _back_panel(self, cab):
        return [p for p in cab.panels if p.name == "Fundo"][0]

    def test_satellite_back_has_terminal_cutout(self):
        from models.satellite import SatelliteCabinet

        s = SatelliteCabinet().spec
        back = self._back_panel(SatelliteCabinet())
        assert len(back.cutouts) == 1
        c = back.cutouts[0]
        assert c.diameter == s.terminal_hole_diameter
        assert c.x == pytest.approx(s.internal_width / 2)
        assert c.y == pytest.approx(s.internal_height - 70)
        assert "borne" in c.description.lower()

    def test_subwoofer_dual_back_has_two_cutouts(self):
        from models.subwoofer import SubwooferCabinet

        cab = SubwooferCabinet()
        back = self._back_panel(cab)
        assert len(back.cutouts) == 2
        xs = sorted(c.x for c in back.cutouts)
        assert xs[0] == pytest.approx(cab.spec.internal_width / 4)
        assert xs[1] == pytest.approx(3 * cab.spec.internal_width / 4)
        for c in back.cutouts:
            assert c.diameter == cab.spec.terminal_hole_diameter

    def test_subwoofer_single_chamber_has_one_cutout(self):
        from models.subwoofer import SubwooferCabinet
        from config.master_spec import SubwooferSpec

        cab = SubwooferCabinet(spec=SubwooferSpec(num_chambers=1))
        back = self._back_panel(cab)
        assert len(back.cutouts) == 1
        assert back.cutouts[0].x == pytest.approx(cab.spec.internal_width / 2)

    def test_custom_diameter_respected(self):
        from models.satellite import SatelliteCabinet
        from config.master_spec import SatelliteSpec

        spec = SatelliteSpec(terminal_hole_diameter=60.0)
        cab = SatelliteCabinet(spec=spec)
        back = self._back_panel(cab)
        assert back.cutouts[0].diameter == 60.0
        assert "60" in back.notes

    def test_center_back_has_terminal_cutout(self):
        from models.center import CenterCabinet

        cab = CenterCabinet()
        back = self._back_panel(cab)
        assert len(back.cutouts) == 1
        assert back.cutouts[0].diameter == cab.spec.terminal_hole_diameter

    def test_profile_builders_propagate_diameter(self):
        from config.profile import default_profile, build_satellite_spec, build_subwoofer_spec

        p = default_profile()
        p.advanced_engineering["satellite"]["terminal_hole_diameter"] = 55.5
        p.advanced_engineering["subwoofer"]["terminal_hole_diameter"] = 52.0
        assert build_satellite_spec(p).terminal_hole_diameter == 55.5
        assert build_subwoofer_spec(p).terminal_hole_diameter == 52.0

    def test_system_borne_propagates_to_all_cabinets(self):
        """Borne selecionado no SISTEMA vale para todas as caixas (perfil.borne)."""
        from config.profile import ProjectProfile, build_satellite_spec, build_subwoofer_spec, build_center_spec, build_atmos_spec
        from config.components.borne_db import load_all_bornes

        p = ProjectProfile()
        p.borne = "borne_banana_duplo"
        expected = load_all_bornes()["borne_banana_duplo"].hole_diameter_mm
        assert build_satellite_spec(p).terminal_hole_diameter == expected
        assert build_subwoofer_spec(p).terminal_hole_diameter == expected
        assert build_center_spec(p).terminal_hole_diameter == expected
        assert build_atmos_spec(p).terminal_hole_diameter == expected

    def test_system_borne_fallback_to_cabinet_borne(self):
        """Sem borne no sistema, o borne por caixa do Modo Avançado prevalece."""
        from config.profile import ProjectProfile, build_satellite_spec

        p = ProjectProfile()
        p.borne = ""
        p.advanced_engineering["satellite"]["borne"] = "borne_banana_duplo"
        from config.components.borne_db import load_all_bornes
        expected = load_all_bornes()["borne_banana_duplo"].hole_diameter_mm
        assert build_satellite_spec(p).terminal_hole_diameter == expected

    def test_system_borne_custom_hole_overrides(self):
        """Furo customizado no avançado sobrescreve o borne do sistema."""
        from config.profile import ProjectProfile, build_satellite_spec

        p = ProjectProfile()
        p.borne = "borne_banana_duplo"
        p.advanced_engineering["satellite"]["terminal_hole_diameter"] = 55.0
        assert build_satellite_spec(p).terminal_hole_diameter == 55.0

    def test_system_borne_unknown_key_falls_back(self):
        """Borne do sistema com chave inexistente cai no borne por caixa."""
        from config.profile import ProjectProfile, build_satellite_spec

        p = ProjectProfile()
        p.borne = "borne_inexistente"
        p.advanced_engineering["satellite"]["borne"] = "borne_banana_duplo"
        from config.components.borne_db import load_all_bornes
        expected = load_all_bornes()["borne_banana_duplo"].hole_diameter_mm
        assert build_satellite_spec(p).terminal_hole_diameter == expected

    def test_ortho_rear_view_uses_diameter(self):
        from drawings.orthographic import generate_subwoofer_orthographic
        from config.master_spec import SubwooferSpec

        s = SubwooferSpec(terminal_hole_diameter=50.0)
        views = generate_subwoofer_orthographic(s)
        rear = views["rear"]
        circles = [e for e in rear.elements if e.type == "circle"]
        r = s.terminal_hole_diameter / 2
        assert any(abs(e.props["r"] - r) < 1e-6 for e in circles)


class TestTweeterCutout:
    """Furo passante do tweeter configurável no Modo Avançado (tweeter_cutout)."""

    def test_default_from_driver_db(self):
        from config.profile import default_profile, build_satellite_spec

        spec = build_satellite_spec(default_profile())
        assert spec.tweeter_cutout == pytest.approx(74.0)

    def test_advanced_value_overrides_driver_db(self):
        from config.profile import default_profile, build_satellite_spec

        p = default_profile()
        p.advanced_engineering["satellite"]["tweeter_cutout"] = 60.0
        spec = build_satellite_spec(p)
        assert spec.tweeter_cutout == pytest.approx(60.0)

    def test_advanced_value_reflected_in_panel_cutout(self):
        from config.profile import default_profile, build_satellite_spec
        from models.satellite import SatelliteCabinet

        p = default_profile()
        p.advanced_engineering["satellite"]["tweeter_cutout"] = 60.0
        spec = build_satellite_spec(p)
        cab = SatelliteCabinet(spec=spec)
        front = [p for p in cab.panels if "Frente" in p.name]
        tweeter_cutouts = [c for p in front for c in p.cutouts if "Tweeter" in c.description]
        assert any(c.diameter == 60.0 for c in tweeter_cutouts)

    def test_empty_string_falls_back_to_default(self):
        from config.profile import default_profile, build_satellite_spec

        p = default_profile()
        p.advanced_engineering["satellite"]["tweeter_cutout"] = ""
        spec = build_satellite_spec(p)
        assert spec.tweeter_cutout == pytest.approx(74.0)

    def test_center_and_atmos_override(self):
        from config.profile import default_profile, build_center_spec, build_atmos_spec

        p = default_profile()
        p.advanced_engineering["center"]["tweeter_cutout"] = 58.0
        p.advanced_engineering["atmos"]["tweeter_cutout"] = 50.0
        assert build_center_spec(p).tweeter_cutout == pytest.approx(58.0)
        assert build_atmos_spec(p).tweeter_cutout == pytest.approx(50.0)


class TestTweeterDriverApplied:
    """A geometria do tweeter de central/atmos deriva do banco de drivers (perfil)."""

    def _tweeter_from_db(self, key: str):
        from acoustic.driver_db import load_all_specs

        return load_all_specs().get(key)

    def test_center_follows_tweeter_driver_db(self):
        from config.profile import default_profile, build_center_spec

        db = self._tweeter_from_db("CAT378")
        assert db is not None
        p = default_profile()
        p.tweeter_driver = "CAT378"
        spec = build_center_spec(p)
        assert spec.tweeter_cutout == pytest.approx(db.cutout_mm)
        assert spec.tweeter_recess_diameter == pytest.approx(db.faceplate_diameter_mm)
        assert spec.tweeter_recess_depth == pytest.approx(db.recess_depth_mm)
        assert spec.tweeter_screw_count == db.screw_count
        assert spec.tweeter_screw_pcd == pytest.approx(db.screw_pcd_mm)

    def test_atmos_follows_tweeter_driver_db(self):
        from config.profile import default_profile, build_atmos_spec

        db = self._tweeter_from_db("SB26ADC")
        assert db is not None
        p = default_profile()
        p.tweeter_driver = "SB26ADC"
        spec = build_atmos_spec(p)
        assert spec.tweeter_cutout == pytest.approx(db.cutout_mm)
        assert spec.tweeter_recess_diameter == pytest.approx(db.faceplate_diameter_mm)
        assert spec.tweeter_screw_size == db.screw_size

    def test_unknown_tweeter_falls_back_to_defaults(self):
        from config.profile import default_profile, build_center_spec, build_atmos_spec

        p = default_profile()
        p.tweeter_driver = "FAKE-TW"
        assert build_center_spec(p).tweeter_cutout == pytest.approx(74.0)
        assert build_atmos_spec(p).tweeter_cutout == pytest.approx(74.0)

    def test_advanced_cutout_still_overrides_center_atmos(self):
        from config.profile import default_profile, build_center_spec, build_atmos_spec

        p = default_profile()
        p.tweeter_driver = "CAT378"
        p.advanced_engineering["center"]["tweeter_cutout"] = 55.0
        p.advanced_engineering["atmos"]["tweeter_cutout"] = 45.0
        assert build_center_spec(p).tweeter_cutout == pytest.approx(55.0)
        assert build_atmos_spec(p).tweeter_cutout == pytest.approx(45.0)


class TestTweeterNoRecess:
    """Tweeters que montam em superfície (sem rebaixo/counterbore) — recess_required=False."""

    def _make_driver(self, key="BOMBER-TW"):
        from acoustic.driver_db import DriverSpec, save_spec
        from pathlib import Path
        from contextlib import contextmanager

        @contextmanager
        def _cm():
            spec = DriverSpec(
                key=key,
                manufacturer="Bomber",
                model="Kit Tweeter",
                diameter="1.0 in",
                fs=1800.0, qts=1.1, qes=1.3, qms=6.0, vas=0.3, sd_cm2=7.1,
                xmax=0.5, re=4.0, le=0.1, sensitivity=89.0, power_rms=60,
                cutout_mm=50.0, faceplate_diameter_mm=66.0, recess_depth_mm=None,
                recess_required=False, screw_count=4, screw_pcd_mm=60.0,
                screw_size="M3", depth_mm=25.0,
            )
            save_spec(spec)
            try:
                yield key
            finally:
                p = Path(__file__).parent.parent / "drivers" / f"{key}.json"
                if p.exists():
                    p.unlink()

        return _cm()

    def test_spec_sets_zero_depth(self):
        from config.profile import default_profile, build_satellite_spec

        with self._make_driver() as key:
            p = default_profile()
            p.tweeter_driver = key
            spec = build_satellite_spec(p)
            assert spec.tweeter_cutout == pytest.approx(50.0)
            assert spec.tweeter_recess_depth == 0.0

    def test_panels_omit_tweeter_recess(self):
        from config.profile import default_profile, build_satellite_spec

        with self._make_driver() as key:
            p = default_profile()
            p.tweeter_driver = key
            spec = build_satellite_spec(p)
            from models.satellite import SatelliteCabinet

            cab = SatelliteCabinet(spec=spec)
            front = cab.panels[0]
            tweeter_recesses = [r for r in front.recesses if abs(r.y - spec.tweeter_center_y) < 1e-6]
            assert len(tweeter_recesses) == 0
            assert any(r.y == pytest.approx(spec.woofer_center_y) for r in front.recesses)

    def test_validation_skips_no_recess_checks(self):
        from config.profile import default_profile, build_satellite_spec
        from core.validation import validate_spec

        with self._make_driver() as key:
            p = default_profile()
            p.tweeter_driver = key
            spec = build_satellite_spec(p)
            errors = validate_spec(spec)
            recess_msgs = [e.message for e in errors if "Tweeter" in e.message and "recess" in e.message]
            assert recess_msgs == []

    def test_center_atmos_follow_no_recess(self):
        from config.profile import default_profile, build_center_spec, build_atmos_spec

        with self._make_driver() as key:
            p = default_profile()
            p.tweeter_driver = key
            assert build_center_spec(p).tweeter_recess_depth == 0.0
            assert build_atmos_spec(p).tweeter_recess_depth == 0.0

    def test_recess_still_applied_when_required(self):
        from config.profile import default_profile, build_satellite_spec

        p = default_profile()
        p.tweeter_driver = "CAT378"
        spec = build_satellite_spec(p)
        assert spec.tweeter_recess_depth == pytest.approx(5.0)


class TestCabinetElementsToggle:
    def test_satellite_with_and_without_elements(self):
        from core.cad import build_satellite_3d
        from config.master_spec import SatelliteSpec

        spec = SatelliteSpec()
        solid_with = build_satellite_3d(spec, include_elements=True)
        solid_without = build_satellite_3d(spec, include_elements=False)
        assert solid_with is not None
        assert solid_without is not None
        vol_with = solid_with.val().Volume()
        vol_without = solid_without.val().Volume()
        assert vol_with > vol_without


class TestDriver3DMonochrome:
    """Driver 3D monocromático: geometria realista exportada como UM sólido único.

    A janela "Ajustar" e o preview SAÍDA carregam um único STL por elemento —
    sem manifest de partes coloridas (cada parte carregava assíncrona e exibia
    fatias do driver a cada instante). As rotinas de construção continuam
    separando os componentes internamente, mas a exportação gera um único sólido.
    """

    def _woofer_parts(self):
        import cadquery as cq
        from core.cad import _build_realistic_woofer_parts
        return _build_realistic_woofer_parts(
            cq, r_out=86.5, r_in=72.6, depth=83.0, recess_depth=7.0,
            coil_diam=35.0, magnet_diam=100.0, screw_count=8, screw_pcd=146.0)

    def _tweeter_parts(self):
        import cadquery as cq
        from core.cad import _build_realistic_tweeter_parts
        return _build_realistic_tweeter_parts(
            cq, r_out=51.6, r_in=36.6, depth=30.0, recess_depth=5.0,
            screw_count=4, screw_pcd=60.0)

    def test_realistic_woofer_single_compound(self):
        import cadquery as cq
        from core.cad import _build_realistic_woofer_3d
        parts = self._woofer_parts()
        compound = _build_realistic_woofer_3d(
            cq, r_out=86.5, r_in=72.6, depth=83.0, recess_depth=7.0,
            coil_diam=35.0, magnet_diam=100.0, screw_count=8, screw_pcd=146.0)
        sum_parts = sum(p.Volume() for p in parts.values())
        assert compound.Volume() == pytest.approx(sum_parts, rel=1e-6)

    def test_realistic_tweeter_single_compound(self):
        import cadquery as cq
        from core.cad import _build_realistic_tweeter_3d
        parts = self._tweeter_parts()
        compound = _build_realistic_tweeter_3d(
            cq, r_out=51.6, r_in=36.6, depth=30.0, recess_depth=5.0,
            screw_count=4, screw_pcd=60.0)
        sum_parts = sum(p.Volume() for p in parts.values())
        assert compound.Volume() == pytest.approx(sum_parts, rel=1e-6)

    def test_generic_driver_builds_single_solid(self):
        from acoustic.driver_db import load_all_specs
        from core.cad import build_generic_driver_3d
        specs = load_all_specs()
        for key in ("BOMBER10-4", "BOMBER6-100-4", "DC28F-8"):
            drv = build_generic_driver_3d(specs.get(key))
            assert drv is not None

    def test_generic_driver_all_db_builds(self):
        from acoustic.driver_db import load_all_specs
        from core.cad import build_generic_driver_3d
        specs = load_all_specs()
        for key, spec in specs.items():
            drv = build_generic_driver_3d(spec)
            assert drv is not None, f"driver {key} não gerou sólido"

    def test_elements_export_single_stl(self, tmp_path):
        from core.cad import export_stl_elements
        from config.profile import default_profile, build_satellite_spec

        spec = build_satellite_spec(default_profile())
        out = tmp_path / "SAT_elements.stl"
        export_stl_elements(spec, str(out))
        assert out.exists() and out.stat().st_size > 0
        header = out.read_text(encoding="utf-8", errors="ignore")
        assert header.lstrip().lower().startswith("solid")

