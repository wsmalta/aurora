#!/usr/bin/env python3
"""Run AuroraCAD — all documentation generation."""
import sys, os, subprocess

root = os.path.dirname(os.path.abspath(__file__))
app = os.path.join(root, "AuroraCAD", "run.py")

if not os.path.exists(app):
    print(f"ERRO: {app} nao encontrado")
    sys.exit(1)

os.chdir(os.path.join(root, "AuroraCAD"))
result = subprocess.run([sys.executable, "run.py"])
sys.exit(result.returncode)
