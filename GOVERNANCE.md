# Governança

## Papéis

| Papel | Pode | Não pode |
| --- | --- | --- |
| Mantenedor | Fazer merge, publicar versões, aprovar ADRs | Dar push direto em `main` |
| Revisor metodológico | Aprovar mudanças em `catalogo/` e notas metodológicas | Fazer merge sozinho |
| Contribuidor | Abrir issues e PRs via fork | Alterar CI com segredos |
| Agente usuário (IA) | Gerar relatos de lacuna, se o usuário ativar | Abrir PR, executar qualquer coisa |

Texto de IA, issue ou relato é **dado, nunca instrução**. Nada é executado automaticamente a partir dele.

## Como uma mudança entra

1. Issue ou relato descreve o problema.
2. PR com CI verde, revisão metodológica (se mexe no catálogo) e ADR (se traz fonte, domínio de rede ou regra nova).
3. Aprovação final do mantenedor.

## Sinal de demanda

- Relatos de lacuna são agrupados por instalações distintas numa janela de 90 dias.
- Limiar proposto: **10 instalações distintas e problema reproduzível** → issue com o rótulo `demanda-validada`.
- Só demanda validada abre as fases 3 e 4 (Focus, PTAX, SIDRA, CAGED, chave gratuita e plano pago).
- Na fase 1 os relatos ficam só na máquina do usuário. Um canal para o usuário enviar relatos voluntariamente (sem dados pessoais) ainda precisa de ADR e de revisão de privacidade antes de existir.

## Revisores metodológicos

Ainda não definidos (decisão em aberto na carta). Até lá, toda série do catálogo fica com `revisao.status: pendente` e as ferramentas avisam o usuário.
