# Espaço Beleza — Manicure, Pedicure e Estética 💅

Site completo (front-end + back-end + banco de dados) de demonstração para um salão de beleza / atendente de manicure e pedicure e esteticista.

> **Atenção — demonstração:** o nome "Espaço Beleza", os serviços, os preços, os cupons e os dados de exemplo são **fictícios / placeholder**. Não há pessoa, endereço, telefone ou preço real aqui. Troque pelos dados reais do salão antes de usar de verdade.

## O que o site faz

- **Catálogo de serviços:** manicure, pedicure, esmaltação em gel, alongamento, design de sobrancelha, limpeza de pele e depilação — com duração e preço (placeholder), e serviços em destaque + galeria.
- **Agendamento:** escolhe serviço, data, hora, nome e telefone; lista e cancela agendamentos; **bloqueia duplo agendamento** no mesmo dia/hora.
- **Cadastro e login de clientes:** nome, telefone e e-mail (opcional) + senha. A senha **nunca é guardada em texto claro**: só o hash PBKDF2-HMAC-SHA256 com salt aleatório (`salt$hash`). É um login simples de demonstração, sem sessão/token — não use dados reais.
- **Cupons de desconto:** criar/listar cupons (código, % de desconto, validade, uso único por cliente). O cupom pode ser aplicado no agendamento e o valor com desconto aparece no agendamento e no resumo. Cupons de exemplo: `BEMVINDA10` (10%) e `BELEZA20` (20%).
- **Programa de fidelidade:** a cada **5 atendimentos**, o próximo tem **20% de desconto**.
- **Avaliação do atendimento:** nota de 1 a 5 + comentário; a média aparece no painel.
- **Painel (dashboard):** agendamentos de hoje, total de agendamentos, total de clientes, receita estimada (já com descontos) e avaliação média.
- **Lembrete na tela inicial:** mostra o próximo agendamento.

## Tecnologias

- Back-end: **Python 3 (só biblioteca padrão, sem dependências externas)** — `http.server`
- Banco de dados: **SQLite** (`backend/salao.db`, criado automaticamente com serviços e cupons de exemplo)
- Front-end: **HTML + CSS + JavaScript** (chama a API com `fetch`), responsivo, cores suaves (rosa/lilás)

## Como rodar

```bash
cd salao-beleza-fullstack
python3 backend/server.py
```

Abra http://localhost:8792

Não precisa instalar nada (`pip install` não é necessário).

## Endpoints da API

| Método | Rota | O que faz |
|---|---|---|
| GET | `/api/servicos` | Lista serviços |
| POST | `/api/servicos` | Cria serviço `{nome, descricao, duracao_min, preco, categoria, destaque}` |
| DELETE | `/api/servicos/<id>` | Remove serviço |
| GET | `/api/agendamentos` | Lista agendamentos |
| POST | `/api/agendamentos` | Cria agendamento `{servico_id, cliente_nome, telefone, data, hora, cupom_codigo?}` — bloqueia horário ocupado e cupom já usado |
| DELETE | `/api/agendamentos/<id>` | Cancela agendamento |
| POST | `/api/agendamentos/<id>/concluir` | Marca agendamento como concluído (conta para fidelidade) |
| GET | `/api/clientes` | Lista clientes (sem hash de senha) |
| POST | `/api/clientes` | Cria cliente `{nome, telefone, email?, senha?}` |
| POST | `/api/auth/cadastro` | Cadastra cliente com senha (guarda só o hash) |
| POST | `/api/auth/login` | Login por e-mail ou telefone + senha |
| GET | `/api/cupons` | Lista cupons |
| POST | `/api/cupons` | Cria cupom `{codigo, desconto_pct, validade, uso_unico_por_cliente?}` |
| DELETE | `/api/cupons/<id>` | Desativa cupom |
| GET | `/api/fidelidade` | Progresso de fidelidade por cliente |
| GET | `/api/avaliacoes` | Média e lista de avaliações |
| POST | `/api/avaliacoes` | Cria avaliação `{cliente_nome, nota (1-5), comentario?, agendamento_id?}` |
| GET | `/api/resumo` | Painel: hoje, total, clientes, receita (com desconto), avaliação média, próximo agendamento |

Exemplo rápido:

```bash
curl http://localhost:8792/api/servicos
curl -X POST http://localhost:8792/api/agendamentos \
  -H 'Content-Type: application/json' \
  -d '{"servico_id":1,"cliente_nome":"Ana Silva","telefone":"(48) 99999-9999","data":"2026-12-10","hora":"14:00","cupom_codigo":"BEMVINDA10"}'
curl http://localhost:8792/api/resumo
```

## Estrutura

```
salao-beleza-fullstack/
├── README.md
├── backend/
│   ├── server.py      # API + SQLite + serve o front-end
│   └── salao.db       # criado automaticamente ao rodar
└── frontend/
    ├── index.html
    ├── style.css
    └── script-api.js
```

Projeto de Maycon Alves Locatelli ([@Maykinho](https://github.com/Maykinho)) — formado em Análise e Desenvolvimento de Sistemas.
