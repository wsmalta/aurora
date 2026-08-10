"""Glossário de termos técnicos do sistema Aurora 2.1.

Fonte única de definições utilizadas tanto no documento autônomo
GEN-005 quanto no anexo do Dossiê consolidado.
"""

GLOSSARY_SECTIONS: list[tuple[str, list[tuple[str, str]]]] = [
    (
        "Abreviações e Códigos de Documentação",
        [
            ("SAT", "Prefixo dos documentos do módulo Satélite S-165 (ex.: SAT-002 = vistas ortográficas)."),
            ("SUB", "Prefixo dos documentos do módulo Subwoofer dual 10\" (ex.: SUB-007 = lista de peças)."),
            ("CEN", "Prefixo dos documentos do módulo Canal Central C-100 (ex.: CEN-008 = manual de montagem)."),
            ("ATM", "Prefixo dos documentos do módulo Atmos A-100 (ex.: ATM-006 = lista de peças)."),
            ("GEN", "Prefixo dos documentos de caráter geral do sistema (ex.: GEN-003 = lista de materiais)."),
            ("MEM", "Prefixo dos documentos do Memorial Técnico (ex.: MEM-001 = especificações técnicas)."),
            ("BOM", "Bill of Materials — lista de materiais/peças com quantidades e dimensões."),
            ("Dossiê", "Conjunto consolidado de toda a documentação técnica de engenharia do projeto."),
        ],
    ),
    (
        "Acústica e Parâmetros Thiele-Small",
        [
            ("Thiele-Small (T/S)", "Conjunto de parâmetros eletromecânicos que caracterizam o alto-falante em baixa frequência (Fs, Vas, Qts, Qes, Qms, Xmax, Re)."),
            ("Fs", "Frequência de ressonância do alto-falante no ar livre (sem caixa)."),
            ("Vas", "Volume de ar com a mesma complacência (maciez) da suspensão do alto-falante, em litros."),
            ("Qts", "Fator de qualidade total do alto-falante — mede o amortecimento da ressonância livre."),
            ("Qtc", "Fator de qualidade do sistema fechado (alto-falante + caixa). Qtc alto (>0.9) indica alinhamento compacto, com resposta de impacto e graves mais controlados."),
            ("Vb", "Volume interno do gabinete (bruto ou líquido) destinado ao driver."),
            ("Fc", "Frequência de ressonância do conjunto alto-falante + caixa selada."),
            ("F3", "Frequência de corte do sistema — ponto em que a resposta cai 3 dB em relação à região plana."),
            ("Xmax", "Excursão linear máxima do cone, em mm — limite de deslocamento antes de distorção não-linear."),
            ("Re", "Resistência DC da bobina do alto-falante, em ohms (Ω)."),
            ("Impedância", "Resistência total do alto-falante ao sinal AC, em ohms. Inclui a resistência DC e a reatância da bobina."),
            ("Caixa selada", "Gabinete acusticamente fechado — o ar interno funciona como mola, amortecendo a suspensão do driver."),
            ("Qts/Qtc ratio", "Relação entre o Q do alto-falante e o do sistema fechado (α = (Qtc/Qts)² − 1) que define o volume da caixa."),
        ],
    ),
    (
        "Materiais e Acabamento",
        [
            ("MDF", "Medium Density Fiberboard — chapa de fibra de madeira de média densidade, usada nos gabinetes."),
            ("MDF Ultra Premium", "MDF de alta densidade (760 kg/m³) usado no projeto, com 18 mm de espessura."),
            ("PU", "Poliuretano — tipo de pintura/acabamento usado na superfície final (preto acetinado)."),
            ("PVA", "Acetato de polivinila — cola de madeira (tipo D3 premium, resistente à água) usada nas colagens."),
            ("OFC", "Oxygen-Free Copper — cobre livre de oxigênio, usado em cabos de alta qualidade."),
            ("Manta acústica", "Material de amortecimento interno (poliéster 40 mm) que reduz ondas estacionárias e ressonâncias internas."),
            ("Seladora", "Primer/base aplicado sobre o MDF antes da pintura para vedar poros e uniformizar a superfície."),
            ("Rebaixo", "Usinagem em profundidade no painel para assentar o transdutor de forma rebaixada (flush)."),
        ],
    ),
    (
        "Geometria e Desenho Técnico",
        [
            ("Vista ortográfica", "Representação bidimensional das faces do gabinete (frente, lateral, traseira) em escala, com cotas."),
            ("Corte A-A / B-B / C-C", "Vista seccionada do gabinete ao longo de um plano de corte, revelando o interior (travessas, drivers, manta)."),
            ("Vista explodida", "Representação em perspectiva dos painéis separados, mostrando a ordem de montagem."),
            ("Plano de corte (cut plan)", "Otimização de aproveitamento das peças sobre a chapa padrão (2750×1850 mm), minimizando sobras."),
            ("Painel frontal (usinagem)", "Desenho detalhado dos furos, rebaixos e chanfros do painel frontal para os transdutores."),
            ("Cota", "Indicação numérica de uma dimensão no desenho técnico, em milímetros."),
            ("Tolerância", "Faixa de variação aceitável em uma dimensão de fabricação (ex.: corte ±0.3 mm)."),
            ("Esquadro", "Perfeito ângulo reto (90°) entre faces/painéis adjacentes."),
            ("Chanfro", "Bisel (corte em 45°) aplicado na borda traseira dos furos dos drivers para aliviar pressão e melhorar o acabamento."),
        ],
    ),
    (
        "Estrutura e Montagem",
        [
            ("Travessa (brace)", "Placa interna de reforço estrutural que reduz vibração dos painéis e divide a caixa."),
            ("Janela (da travessa)", "Abertura oval/circular usinada na travessa para permitir passagem de ar e reduzir massa, mantendo a rigidez."),
            ("Window brace", "Travessa do tipo placa vertical com janela central grande para o ímã do driver atravessar."),
            ("Divisória", "Painel interno que separa câmaras acústicas (no subwoofer dual, separa as duas câmaras)."),
            ("Câmara", "Compartimento interno independente dentro do gabinete, com volume próprio."),
            ("Borne", "Terminal de conexão elétrica no painel traseiro, onde se conecta o cabo do amplificador."),
            ("Crossover", "Circuito divisor de frequência que encaminha graves ao woofer e agudos ao tweeter."),
            ("Crossover ativo", "Divisor de frequência eletrônico (antes do amplificador), como o usado entre satélites e subwoofer (80–100 Hz)."),
            ("Crossover passivo", "Divisor de frequência interno ao gabinete, formado por indutores e capacitores (ex.: ~2.5 kHz no satélite)."),
            ("Torque", "Momento de aperto dos parafusos, em Nm (woofer/subwoofer: 2.5 Nm; tweeter: 1.0 Nm)."),
            ("Bucha americana / porca-garra", "Fixação metálica embutida no MDF que recebe o parafuso do transdutor."),
            ("Bornes/terminal", "Conector elétrico do painel traseiro para ligação do cabo do amplificador."),
        ],
    ),
    (
        "Sistema, Topologia e Eletrônica",
        [
            ("Topologia", "Configuração do sistema multicanal (ex.: 2.1, 5.1, 7.1.4) definindo quantos canais e caixas."),
            ("Timbre matching", "Filosofia de projeto de usar os mesmos drivers em todas as caixas para timbre uniforme entre canais."),
            ("Amplificação externa", "Amplificador separado das caixas (não há amplificador embutido nos gabinetes)."),
            ("RMS", "Root Mean Square — potência contínua real de um sinal de áudio (ex.: 400 W RMS)."),
            ("Homologação", "Aprovação formal de um documento ou revisão do projeto."),
        ],
    ),
]
