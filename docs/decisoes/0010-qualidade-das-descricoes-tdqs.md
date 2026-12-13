# 0010. Qualidade das descrições das ferramentas na CI (TDQS lint)

- Status: proposta
- Data: 2026-12-13

## Contexto

Os assistentes decidem quando e como chamar uma ferramenta só pelo que veem em `tools/list`: nome, descrição, esquema e anotações. O Glama dá nota a essas definições com o TDQS (Tool Definition Quality Score), um padrão aberto. Na avaliação de 11/12/2026, `descrever_serie` e `obter_serie` tiraram B. Sem uma checagem automática, uma descrição pode piorar sem ninguém perceber.

## Decisão

- A CI roda o `tdqs lint` (pacote `tdqs` no PyPI, versão fixada no `uv.lock` com hash) sobre todas as ferramentas, com as fases 3 e 4 ligadas, e **falha em qualquer aviso ou erro**.
- O lint é determinístico: não usa modelo, não usa chave e não acessa a rede. Ele só lê o `tools/list` do servidor iniciado localmente.
- A nota completa (`tdqs score`) usa um modelo de IA e fica fora da CI. Quem quiser conferir a nota usa o playground em tdqs.dev ou a própria chave de API.

## Alternativas

- Pacote `mcp-tdqs` do npm: é a implementação mais nova, mas traria Node para um pipeline todo em Python.
- Rodar `tdqs score` na CI: daria a letra, mas exigiria um segredo de API, teria custo por execução e não seria reproduzível entre modelos.

## Consequências

- Uma dependência de desenvolvimento a mais (`tdqs`), que nunca vai para a imagem nem para o pacote publicado.
- O lint pega lacunas estruturais, como parâmetro sem descrição, descrição vazia ou que só repete o nome, e falta de anotações. Ele não garante a nota A: a clareza do texto ainda depende de revisão.
