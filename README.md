# armory

Script Python para gerar um relatório de empréstimos da armory da facção no Torn.

## O que o script faz

1. Consulta a API de membros da facção e filtra apenas `id` e `name`.
2. Consulta a API de armory (`selections=armor`) e lê os itens + campo `loaned_to`.
3. Cruza os IDs de `loaned_to` com os IDs dos membros da facção.
4. Gera um relatório com:
   - quantidade total de itens na armory;
   - lista de nomes por item emprestado;
   - lista de cada membro e quais itens ele possui em loan.

## Como executar

```bash
python3 armory_report.py --api-key SUA_CHAVE_AQUI
```

Opções:

- `--faction-id` (default: `47676`)
- `--output-json` (default: `armory_report.json`)

Exemplo completo:

```bash
python3 armory_report.py --api-key SUA_CHAVE --faction-id 47676 --output-json relatorio.json
```

O script imprime um resumo em texto no terminal e salva o JSON no arquivo informado.
