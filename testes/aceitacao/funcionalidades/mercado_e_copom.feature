# language: pt
Funcionalidade: Boletim de mercado em uma chamada
  Como jornalista que precisa publicar em dez minutos
  Quero todos os indicadores com a data de cada um
  Para não misturar número de dezembro com número de novembro

  @critico
  Cenário: Painel traz cada indicador com a própria data
    Quando peço o painel de mercado de hoje
    Então recebo meta Selic, Selic efetiva, CDI ao ano, IPCA do mês, IPCA em 12 meses, juro real e dólar
    E cada item traz valor, data de referência e proveniência
    E os itens mensais vêm com data anterior ao dia de hoje
    E a resposta traz a próxima reunião do Copom

  # Gherkin não tem a palavra-chave "Ou": as duas saídas aceitáveis ficam num passo só.
  @defeito @critico
  Cenário: Painel totalmente indisponível não pode parecer sucesso
    Dado que o SGS está fora do ar
    Quando peço o painel de mercado
    Então a resposta deve sinalizar falha total ao cliente automatizado ou cada item deve vir com valor nulo e o erro preenchido
    E os avisos não podem ser o único sinal de que nada foi coletado
    # Observado em 2026-12-14: itens vazio e isError = false.

  Cenário: O painel não promete o que não entrega
    Quando peço o painel de mercado
    Então a resposta avisa que juro real ex-ante contra o Focus não entra no painel
    E a resposta avisa que índices mensais saem semanas depois do mês de referência

  @critico
  Cenário: Próxima reunião do Copom sem chute
    Quando consulto os próximos eventos do Copom
    Então o primeiro evento é 2027-01-27, descrito como reunião de 26 e 27/01/2027
    E a resposta traz a URL da fonte de cada data
    E a resposta avisa que a agenda foi curada à mão e não está revisada
    E a resposta avisa que reuniões extraordinárias não estão previstas
    E a resposta informa até quando a agenda vai (2027-12-08)

  Cenário: Agenda sem IPCA pede desculpa em vez de silêncio
    Quando consulto os próximos eventos de IPCA
    Então recebo lista vazia
    E a resposta avisa que as datas de IPCA e IPCA-15 ainda não estão na agenda
    E a resposta orienta consultar o calendário do IBGE

  @sgs-fora @critico
  Cenário: Histórico de decisões do Copom
    Quando peço o histórico do Copom desde 2024
    Então recebo as decisões em pontos-base, com alta, corte ou manutenção
    E recebo a meta atual e desde quando vale
    E recebo o ciclo atual e a próxima reunião
    E a resposta avisa que manutenções só aparecem de 2026 em diante
