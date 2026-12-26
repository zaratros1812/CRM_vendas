# CRM de vendas

Painel em Streamlit que lê notas fiscais de venda (NF-e) e mostra o comportamento de compra dos clientes, separado por empresa vendedora (pasta).

## O que faz

- Importa notas em ZIP, XML ou PDF (DANFE), sem duplicar pela chave de acesso
- Ranking de melhores clientes, com filtro por produto
- Produtos mais vendidos, com destaque para os 5 primeiros
- Clientes sem comprar há um número de dias escolhido
- Hábitos de compra e histórico por cliente
- Relatório em Excel e remoção de notas canceladas

## Arquivos

| Arquivo            | Função                            |
| ------------------ | --------------------------------- |
| `painel.py`        | Aplicativo e leitura das notas    |
| `banco.py`         | Gravação e consulta no PostgreSQL |
| `requirements.txt` | Dependências                      |

## Como rodar

1. Instale as dependências (Python 3.9 ou mais recente):

   ```bash
   pip install -r requirements.txt
   ```

2. Crie um banco PostgreSQL (por exemplo, no Neon).

3. Crie o arquivo `.streamlit/secrets.toml`:

   ```toml
   DATABASE_URL = "postgresql://usuario:senha@servidor/banco?sslmode=require"
   ```

4. Rode:

   ```bash
   streamlit run painel.py
   ```

A tabela `vendas` é criada automaticamente.

## Publicar no Streamlit Community Cloud

1. Em share.streamlit.io, escolha este repositório e o arquivo `painel.py`.
2. Em **Advanced settings > Secrets**, cole a linha `DATABASE_URL`.
3. Deixe o app privado e convide os e-mails autorizados.

## Limitações

- A leitura de PDF depende do layout de cada emissor. Prefira o XML.
- PDFs escaneados não são lidos.
- Só entram itens com CFOP iniciado em 51, 54, 61 ou 64.

## Segurança

Este projeto lida com dados de clientes. Mantenha o repositório privado e nunca envie notas fiscais, relatórios ou senhas.
