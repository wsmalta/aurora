# Checklist — Inspeção manual dos modelos 3D no FreeCAD

Verificação visual complementar à checagem automatizada (`aurora.py check3d`).
O check3d valida sólido, dimensões externas e volume; este checklist valida o
**detalhe geométrico** que só o olho humano confere.

## 1. Preparação

1. Gere os STEP: `py aurora.py all` (ou `py aurora.py step`) — arquivos em `output/step/`
   (ou rode `py aurora.py check3d` que exporta temporários e valida automaticamente).
2. Abra o FreeCAD (GUI): `D:\mega (backup)\FreeCAD\bin\freecad.exe`
3. Arquivo → Abrir → selecione `output/step/SAT_satelite.step`, `SUB_subwoofer.step`,
   `CEN_center.step` (se canal central na topologia) e `ATM_atmos.step` (se Atmos).
4. Workbench: **Part** (Modelo: Sólido importado).

## 2. Verificação geral (aplicar a todos os modelos)

| Verificação | Como | Critério |
|-------------|------|----------|
| Forma geral | Rotação/zoom | Caixa sem faces deformadas, sem falhas de superfície |
| Sólido válido | Part → Check Geometry (Ferramentas) | `Valid solid`, BOP check OK, sem alertas críticos |
| Dimensões externas | Ferramentas → Measure → Distance (faz 3 medidas) | SAT 235×200×470; SUB 340×620×420; CEN 200×420×210; ATM 180×160×250 (Prof×Larg×Alt) |
| Espessura da frente | Medir na abertura do driver até a face externa | SAT/CEN/SUB = 36 mm (dupla), ATM = 18 mm |
| Espessura do fundo | Medir no furo do borne | 18 mm |

## 3. Satélite SAT_satelite.step

- [ ] **Woofer**: furo passante Ø 146 + rebaixo Ø 176 (anel interno visível), chanfro traseiro 45°
- [ ] **Tweeter**: furo passante Ø 74 + rebaixo Ø 104
- [ ] Distância centro a centro woofer↔tweeter ≈ 140 mm
- [ ] **Bornes**: 1 furo Ø 47 no painel traseiro, Y = 70 mm acima da base
- [ ] **Travessas**: 2 placas internas (horizontal) com 4 janelas ovais cada, em ≈1/3 e 2/3 da altura
- [ ] Cross-section (View → Cut away / clip): cavidade interna ≈ 164×434×181 mm

## 4. Subwoofer SUB_subwoofer.step

- [ ] **Drivers A e B**: furos passantes Ø 235 + rebaixo Ø 250, centros X=155 e X=465 mm
- [ ] **Divisória central** visível separando as 2 câmaras
- [ ] **Bornes**: 2 furos Ø 47 no traseiro, um por câmara
- [ ] **Travessas**: tipo horizontal = 4 placas (2/câmara); window = placas com janela central
  para o ímã; vertical = placas full-height
- [ ] Section horizontal no meio: 2 cavidades simétricas ≈ 274×384×286 mm cada

## 5. Canal Central CEN_center.step

- [ ] Woofer (esq, X=140) e tweeter (dir, X=280) no mesmo Y=105 mm
- [ ] Furos/rebaios conforme spec (woofer Ø 106/146, tweeter Ø 74/104)
- [ ] Furo do borne Ø 47 no traseiro
- [ ] Sem travessa (gabinete compacto)

## 6. Atmos ATM_atmos.step

- [ ] Frente simples (18 mm) — sem frente dupla
- [ ] Furo do borne Ø 47 no traseiro
- [ ] Sem travessa

## 7. Cross-check com os desenhos 2D

- Abra os PDFs correspondentes (`output/drawings/SAT-002`, `SUB-002`, etc.) e compare
  a posição dos furos visualmente com o modelo 3D (mesma proporção).
- Qualquer divergência entre 2D e 3D deve ser reportada — o 2D e o 3D devem vir
  da mesma spec paramétrica.

## 8. Limpeza

- Feche o FreeCAD. Arquivos temporários do check3d são removidos automaticamente.
- Configurações do usuário do FreeCAD ficam em `%APPDATA%\FreeCAD` (normal, não afeta a instalação em D:).

---

*Documento de validação manual — complementa `tests/test_freecad_interop.py` e `aurora.py check3d`.*
