# language: pt
Funcionalidade: Descobrir a série certa sem saber o código
  Como cidadão, jornalista ou pesquisador que não decora códigos do SGS
  Quero encontrar a série a partir de uma palavra em português
  Para chegar ao número oficial sem chutar

  Contexto:
    Dado que o catálogo curado está carregado

  @critico
  Cenário: Encontrar o IPCA pelo termo "inflação"
    Quando busco o termo "inflação"
    Então recebo 5 séries
    E a primeira é a série 433
    E a série 433 se chama "Índice Nacional de Preços ao Consumidor Amplo (IPCA) - variação mensal"
    E a série 433 tem unidade "% a.m." e periodicidade "mensal"
    E o catálogo aponta a série oficial 13522 como equivalente do acumulado em 12 meses

  Cenário: O termo traz também as séries vizinhas que o usuário confunde
    Quando busco o termo "inflação"
    Então a lista contém as séries 433, 13522, 7478, 4466 e 188
    E a série 13522 vem marcada como "%" e não como "% a.m."
    E a série 7478 é descrita como prévia do IPCA
    E a série 188 (INPC) é descrita como usada em reajuste de salário

  @critico
  Cenário: Termo sem correspondência não inventa resultado
    Quando busco o termo "xyzabc"
    Então recebo uma lista vazia
    E a resposta diz que nenhuma série corresponde ao termo
    E a resposta sugere usar o código direto em obter_serie
    E a resposta sugere reportar_lacuna

  Cenário: Buscar "selic" devolve as várias faces da taxa
    Quando busco o termo "selic"
    Então recebo as séries 432, 1178, 4189, 11, 4390 e 195
    E a série 432 é a meta definida pelo Copom, em "% a.a.", diária
    E a série 11 é a Selic diária em "% a.d."
    E a série 4390 é a Selic acumulada no mês, em "% a.m."
    E a nota da série 432 orienta buscar a taxa efetiva nas séries 11, 1178 e 4390

  @critico
  Cenário: Código fora do catálogo falha de forma honesta
    Quando descrevo a série 999999
    Então recebo erro dizendo que a série não está no catálogo curado
    E o erro informa que obter_serie ainda busca os valores, sem metadados revisados
    E nenhum metadado é inventado

  @critico
  Cenário: Metadados do IPCA entregam o que um auditor precisa
    Quando descrevo a série 433
    Então a unidade é "% a.m." e a fonte primária é "IBGE"
    E a ficha registra a quebra de série de 2020-01-01 (estrutura de pesos da POF 2017-2018)
    E a ficha informa que o IBGE não revisa a variação mensal já publicada
    E a ficha traz a documentação oficial do IBGE
    E a ficha cita o uso legal do IPCA como índice supletivo (art. 389 do Código Civil, Lei 14.905/2024)
    E o nível de revisão é "pendente" e lista o que falta conferir

  Cenário: O catálogo só oferece as transformações que a série aceita
    Quando listo as transformações da série 433
    Então recebo 6 transformações
    E estão presentes acumulado_12_meses, acumulado_no_periodo, numero_indice
    E estão presentes media_movel_3_meses, media_movel_12_meses e anualizar
    E acumulado_12_meses aponta a série oficial equivalente 13522

  Cenário: A série diária da Selic não aceita acumulado_12_meses
    Quando listo as transformações da série 432
    Então recebo apenas media_mensal e fim_de_mes
    E acumulado_12_meses não está na lista
