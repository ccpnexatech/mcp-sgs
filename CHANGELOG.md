# Changelog

Formato: [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/). Versionamento semântico.

## [Não publicado]

### Adicionado

- Cenários de aceitação em Gherkin (descoberta, transformações, mercado e Copom, renda fixa) executados com pytest-bdd contra o servidor MCP, sem rede, em `testes/aceitacao/`.

### Corrigido

- `painel_mercado` com o SGS fora do ar devolvia `itens` vazio e `isError=false`, com a falha só nos avisos. Agora o indicador que falha vem com valor nulo e `erro` preenchido, e se nenhum foi coletado a chamada retorna erro.

## [0.2.0] - 2026-12-13

Release no GitHub, ainda sem publicação no PyPI. Vêm ligadas por padrão 13 ferramentas, todas sobre o SGS. Focus, SIDRA e Tesouro Direto continuam atrás de `MCP_SGS_FOCUS=1`, `MCP_SGS_SIDRA=1` e `MCP_SGS_TESOURO=1`. Nenhuma série do catálogo está marcada como `revisada` ainda.

### Adicionado

- Com `MCP_SGS_TESOURO=1`: `obter_tesouro_direto`, taxas e preços de compra e de venda dos títulos do Tesouro Direto por dia, do arquivo oficial do Tesouro Transparente (licença ODbL), com cópia em cache por 12 horas. Domínio novo `www.tesourotransparente.gov.br`. ADR 0016.
- `painel_mercado` (meta Selic, Selic efetiva, CDI, IPCA, juro real e dólar numa chamada, cada um com data), `historico_copom` (altas, cortes e manutenções derivadas da série 432, ciclo atual) e `proximos_eventos` (agenda curada do Copom 2026 e 2027 em `catalogo/agenda.yaml`, com fonte por data). ADR 0017.
- Poupança completa: TR por período (série 226) no catálogo, regra da poupança nova em código (0,5% a.m. + TR com meta Selic acima de 8,5%; senão 70% da meta mensalizada + TR) conferida contra a série oficial 195, e `poupanca` em `corrigir_valor`.
- `simular_renda_fixa`: quanto rendeu de verdade um CDB/LC/LCI/LCA (% do CDI), Tesouro Selic, prefixado, IPCA+ ou poupança entre duas datas passadas, com IOF, IR regressivo, rentabilidade líquida ao ano e real, e comparação com a poupança. `taxa_equivalente`: LCI/LCA x CDB pelo IR do prazo. Regras tributárias como dado em `catalogo/tributacao.yaml`, com lei e vigência (ADR 0014).
- Com `MCP_SGS_FOCUS=1`: `obter_focus_inflacao_12_meses` (IPCA ou IGP-M esperado para os 12 meses seguintes, série suavizada), `obter_focus_selic_copom` (meta Selic esperada por reunião do Copom e trajetória da última coleta) e `calcular_juro_real_ex_ante` (meta Selic vigente contra o IPCA esperado, por Fisher, com as duas fontes citadas). ADR 0015.
- Prompts para quem investe: `boletim_do_dia`, `simular_investimento` e `explicar_para_investidor`, com aviso de que não é recomendação de investimento.
- Caso de uso de educadores financeiros, assessores e investidores pessoa física no guia e no README.
- Ferramentas `listar_transformacoes`, `comparar_series` (2 a 5 séries alinhadas por data), `resumir_serie` (último valor, mínimo, máximo, média, mediana, 12 meses, "maior/menor desde", frescor do dado e frase pronta) e `corrigir_valor` (IPCA, IPCA-15, INPC, IGP-M, IGP-DI, Selic e CDI, com a regra de datas na resposta). ADR 0013.
- Transformações `media_movel_3_meses`, `media_movel_12_meses`, `anualizar`, `media_mensal`, `fim_de_mes`, `acumulado_mensal`, `juro_real` e `juro_real_12_meses` (Fisher, nunca subtração), todas com fórmula e "quando usar".
- Séries oficiais equivalentes no catálogo: Selic diária (11) acumulada no mês = 4390 e anualizada = 1178; CDI diário (12) acumulado no mês = 4391.
- Seis prompts MCP prontos por público: `checar_afirmacao`, `corrigir_valor_por_indice`, `panorama_conjuntura`, `preparar_dados_pesquisa`, `explicar_indicador` e `acompanhar_credito` (ADR 0011).
- Guia de casos de uso por público em `docs/casos-de-uso.md`: pergunta real, ferramenta, por que usar e exemplo de resposta citada.
- Revisão metodológica em três níveis (`pendente`, `verificada_automaticamente`, `revisada`) com o que foi e o que falta conferir em cada série (ADR 0012).
- Ficha metodológica no catálogo: documentação oficial, quebras de série, se a fonte revisa valores, divulgação, usos legais e outras fontes, sempre com URL oficial. Preenchida em parte para 23 das 29 séries; nenhuma marcada como revisada.
- Avisos de quebra de série quando o período pedido atravessa a data, e de série revisável (o SGS não guarda safras).
- Fichas de revisão e painel gerados em `docs/revisao/`, guia de revisão e modelo de issue.
- Workflow "Verificação do catálogo" contra a API real, que empurra o resultado para a branch `automacao/verificacao-catalogo`.

### Alterado

- README começa pelos casos de uso e pelos públicos atendidos.
- A citação nomeia o produtor do dado quando não é o BCB (ex.: "IBGE, via Banco Central do Brasil, SGS").
- `descrever_serie` devolve `metodologia` e `revisao`; `revisao_metodologica` ganha o valor `verificada_automaticamente`.
- Nota da PTAX (séries 1 e 10813): quatro consultas entre 10h e 13h10 e divulgação no início da tarde, conforme a Circular 3.506.

## [0.1.1] - 2026-12-13

Release no GitHub, ainda sem publicação no PyPI. A revisão metodológica do catálogo e a bateria de perguntas, que são o portão da fase 1, continuam pendentes.

### Adicionado

- Etapa de CI que roda o `tdqs lint` (Tool Definition Quality Score) sobre todas as ferramentas e falha em qualquer aviso (ADR 0010); descrições dos parâmetros `limite` e `codigo_serie`.
- `glama.json` registrando o mantenedor da listagem no Glama.

### Alterado

- Descrições de `descrever_serie` e `obter_serie` dizem quando usar cada ferramenta e como se comportam (só leitura, cache de 12 horas, janelas de 10 anos, séries fora do catálogo).

## [0.1.0] - 2026-12-09

Primeira versão, com o código das fases 1 a 4. Não foi publicada no PyPI.

### Adicionado

- Fase 1: adaptador do SGS com paginação em janelas de 10 anos, retentativas e limite por minuto; cache local; transformações em `Decimal` (acumulado em 12 meses, acumulado no período, número-índice, variações, rebase, deflação); catálogo de 29 séries com revisão metodológica pendente; servidor MCP stdio com `buscar_serie`, `descrever_serie`, `obter_serie` e `reportar_lacuna`; referências oficiais nos testes; checagem diária contra a API; bateria de 30 perguntas.
- Fase 2: transporte Streamable HTTP com validação de Host e Origin, cota anônima por IP, Dockerfile e guia de implantação; governança.
- Fase 3 (desligada por padrão): expectativas Focus via Olinda; PTAX no catálogo.
- Fase 4 (desligada por padrão): tabelas do SIDRA.
