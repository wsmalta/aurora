"""Tests for DXF generation — layers, entities, title block."""

import pytest
import os
import tempfile


class TestDXFLayers:
    def test_setup_layers(self):
        import ezdxf
        from drawings.layers import setup_layers, LAYERS

        doc = ezdxf.new("AC1032")
        setup_layers(doc)
        layer_names = [l.dxf.name for l in doc.layers]
        for name in ["CONTORNO", "CENTER", "DIM", "HATCH", "BORDER", "CORTE"]:
            assert name in layer_names

    def test_layer_colors(self):
        import ezdxf
        from drawings.layers import setup_layers

        doc = ezdxf.new("AC1032")
        setup_layers(doc)
        center = doc.layers.get("CENTER")
        assert center.dxf.color == 1  # red


class TestDXFTitleBlock:
    @pytest.fixture
    def doc(self):
        import ezdxf
        from drawings.layers import setup_layers

        doc = ezdxf.new("AC1032")
        setup_layers(doc)
        return doc

    def test_title_block_border(self, doc):
        from drawings.title_block import draw_title_block, TitleBlockData

        tb = TitleBlockData(title="TEST", drawing_number="T-001")
        draw_title_block(doc, tb)
        entities = list(doc.modelspace().query("LWPOLYLINE"))
        assert len(entities) > 0

    def test_title_block_text(self, doc):
        from drawings.title_block import draw_title_block, TitleBlockData

        tb = TitleBlockData(title="TEST", drawing_number="T-001")
        draw_title_block(doc, tb)
        texts = list(doc.modelspace().query("TEXT"))
        found = any("TEST" in t.dxf.text for t in texts)
        assert found


class TestDXFEngine:
    def test_drawing_context(self):
        from drawings.engine import DrawingContext

        with DrawingContext() as ctx:
            ctx.rect(10, 10, 100, 100)
            ctx.circle(50, 50, 20)
            ctx.line(0, 0, 100, 100)
        entities = list(ctx.msp.query())
        assert len(entities) >= 3

    def test_dim_helpers(self):
        from drawings.engine import DrawingContext

        with DrawingContext() as ctx:
            ctx.dim_h(10, 100, 50, "90 mm")
            ctx.dim_v(50, 10, 100, "90 mm")
        entities = list(ctx.msp.query())
        assert len(entities) >= 8

    def test_save_and_read(self):
        from drawings.engine import DrawingContext
        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as f:
            path = f.name
        with DrawingContext() as ctx:
            ctx.rect(0, 0, 50, 50)
            ctx.save_dxf(path)
        import ezdxf

        doc = ezdxf.readfile(path)
        assert len(list(doc.modelspace())) > 0
        os.unlink(path)

    def test_ortho_view_import(self):
        from drawings.engine import DrawingContext
        from drawings.orthographic import OrthoView

        view = OrthoView("Test", 200, 200)
        view.rect(10, 10, 180, 180)
        with DrawingContext() as ctx:
            ctx.add_ortho_view(view, offset_x=50, offset_y=50)
        entities = list(ctx.msp.query("LWPOLYLINE"))
        assert len(entities) >= 1


class TestDXFExporters:
    def test_satellite_dxf_generates(self):
        from exporters.dxf import generate_satellite_dxf
        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as f:
            path = f.name
        generate_satellite_dxf(path)
        import ezdxf

        doc = ezdxf.readfile(path)
        assert len(list(doc.modelspace())) > 0
        os.unlink(path)

    def test_subwoofer_dxf_generates(self):
        from exporters.dxf import generate_subwoofer_dxf
        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as f:
            path = f.name
        generate_subwoofer_dxf(path)
        import ezdxf

        doc = ezdxf.readfile(path)
        assert len(list(doc.modelspace())) > 0
        os.unlink(path)
