# A Bíblia do Muse AI e Muse Code — materiais complementares

Materiais educacionais de Deivison Viana Andrade. Edição de desenvolvimento 0.4 — dezembro de 2026. Projeto independente, sem afiliação oficial com a Meta.

## Laboratórios e documentos

- `labs_muse.py`: persistência, recuperação lexical, autorização didática, avaliação e processamento de CSV.
- `test_labs_muse.py`: oito testes locais.
- `advanced_labs.py`: validação JSON, fila de eventos, autorização, política ilustrativa de falhas, cálculo decimal, aprovação vinculada a conteúdo e métricas.
- `test_advanced_labs.py`: dezenove testes locais adicionais.
- `PROMPTS.md` e `PROMPTS_EXPANDIDOS.md`: orientações por nível.
- `test_results.txt`: resultados locais da versão 0.4.
- `meta_api_example.py`: cliente opcional da API direta, não executado em endpoint real nesta edição.

## Execução local

Python 3.10 ou superior. Os 50 testes locais utilizam somente a biblioteca padrão e dados sintéticos:

```bash
python -m unittest discover -v
```

Os exemplos de fila e autorização são didáticos e não implementam persistência concorrente, autenticação real nem controles de uma plataforma de produção.

## Exemplo de API opcional

Leia a documentação oficial da Meta (https://dev.meta.ai/) e confirme acesso, versão do SDK, modelo e custos. O arquivo requer o SDK `openai` em ambiente virtual, variáveis `MODEL_API_KEY` e `MUSE_MODEL` configuradas pelo usuário e autorização para a chamada. Não registre chaves em código ou logs. Não é necessário executar esse exemplo para completar os testes.

A execução de serviços externos (Muse pessoal, Muse Code, Foundry, conectores) depende de acesso real, permissões e documentação vigente. Os testes locais não comprovam a operação desses serviços.

## Extensão da versão 0.4

- `workflow_labs.py`: persistência SQLite de eventos e controle otimista de versão, recuperação lexical autorizada, despacho de ferramenta de leitura, qualidade de dados e métricas binárias.
- `test_workflow_labs.py`: 23 testes adicionais, sem rede.
- `PROMPTS_V04.md`: novas orientações de Muse Network, espaços, mídia, regras de projeto e operação.

Execute a suíte inteira com `python -m unittest discover -v` (50 testes na execução registrada). Todos os casos usam dados sintéticos. Papéis simulados e SQLite local não substituem autenticação, autorização, filas e segurança de produção.
