# Valores de referência oficiais

Cada arquivo guarda uma resposta da API do SGS **sem alteração**, com a URL e a data da consulta. Os testes usam esses arquivos para conferir as transformações contra números oficiais, sem acessar a rede.

- Nome: `sgs-<código>-<período>.json`.
- Campos: `codigo`, `nome`, `url`, `consultado_em` (UTC), `observacao`, `dados` (lista copiada da API).
- A checagem diária (`.github/workflows/checagem-diaria.yml`) baixa de novo cada URL e falha se algum valor mudou. Uma mudança pode ser revisão oficial da série: nesse caso, atualize o arquivo num PR e explique a revisão.
- Nenhum valor é digitado à mão.
