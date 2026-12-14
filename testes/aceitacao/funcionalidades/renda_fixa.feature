# language: pt
Funcionalidade: Comparar ofertas com tributação diferente
  Como analista de investimentos
  Quero saber quanto um CDB precisa pagar para empatar com uma LCI
  Para comparar o que é comparável

  @critico
  Cenário: LCI a 90% do CDI em 200 dias equivale a CDB
    Quando converto 90% do CDI de isento para tributado em 200 dias
    Então a taxa equivalente é 112,5000% do CDI
    E a alíquota de IR aplicada é 20%
    E a fórmula informada é isento / (1 - IR)
    E a fonte legal é a Lei 11.033/2004, art. 1º

  Cenário: A alíquota segue a tabela regressiva
    Quando converto 90% do CDI de isento para tributado em 30 dias
    Então a alíquota de IR é 22,5%
    E a taxa equivalente é 116,1290% do CDI

  Cenário: Prazo longo cai na alíquota mínima
    Quando converto 90% do CDI de isento para tributado em 800 dias
    Então a alíquota de IR é 15%
    E a taxa equivalente é 105,8824% do CDI

  @critico
  Cenário: A conversão é reversível
    Quando converto 112,5% do CDI de tributado para isento em 200 dias
    Então a taxa equivalente é 90,0000% do CDI

  # O último cenário @critico chegou cortado; entra quando o texto completo chegar.
