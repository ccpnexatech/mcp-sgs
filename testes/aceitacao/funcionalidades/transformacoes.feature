# language: pt
Funcionalidade: Cálculos prontos, feitos em código, sem conta de cabeça
  Como pesquisador ou analista
  Quero pedir a transformação já pronta
  Para não errar juros compostos e poder citar a fórmula

  Cenário: O catálogo de transformações é autoexplicativo
    Quando listo todas as transformações
    Então recebo 15 transformações
    E cada uma traz nome, fórmula, quando usar, unidade do resultado e tipos de série aceitos
    E acumulado_12_meses avisa que usa juros compostos
    E media_movel_12_meses avisa que a média não é o acumulado
    E anualizar avisa que difere da série oficial 4189 para Selic mensal

  Cenário: Cada transformação aponta a série oficial equivalente
    Quando listo as transformações da série 11
    Então acumulado_mensal aponta a série oficial 4390
    E anualizar aponta a série oficial 1178

  @sgs-fora @critico
  Cenário: Inflação acumulada em 12 meses pelo IPCA
    Quando resumo a série 433 com a transformação "acumulado_12_meses"
    Então recebo último valor, data, mínimo, máximo, média e mediana do período
    E recebo o acumulado em 12 meses e a variação no período
    E recebo a citação da fonte e a data da consulta
    E o resultado não difere do IBGE além do arredondamento

  @sgs-fora
  Cenário: A transformação confere com a série oficial equivalente
    Quando comparo a série 433 com acumulado_12_meses contra a série oficial 13522
    Então a diferença fica dentro de 0,01 p.p.
    E a resposta informa que a diferença vem do arredondamento das variações mensais

  @sgs-fora @pendente
  Cenário: Série fora do catálogo é aceita sem transformação
    Quando peço valores da série 999999
    Então recebo os valores, se existirem
    E recebo um aviso de que a série não está no catálogo
    E nenhuma transformação é aplicada
