"""Banco online (PostgreSQL). O endereço fica em st.secrets, nunca no código."""
import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text

COLUNAS = ["chave", "item", "pasta", "cnpj_pasta", "cliente", "doc_cliente",
           "data", "codigo", "produto", "cfop", "qtd", "valor"]


@st.cache_resource
def motor():
    eng = create_engine(st.secrets["DATABASE_URL"], pool_pre_ping=True)
    with eng.begin() as con:
        con.execute(text("""CREATE TABLE IF NOT EXISTS vendas (
            chave TEXT, item INTEGER, pasta TEXT, cnpj_pasta TEXT, cliente TEXT,
            doc_cliente TEXT, data TEXT, codigo TEXT, produto TEXT, cfop TEXT,
            qtd DOUBLE PRECISION, valor DOUBLE PRECISION,
            PRIMARY KEY (chave, item))"""))
    return eng


def salvar(itens):
    """Grava os itens e devolve quantos eram novos."""
    campos = ", ".join(f":{c}" for c in COLUNAS)
    sql = text(f"INSERT INTO vendas VALUES ({campos}) ON CONFLICT (chave, item) DO NOTHING")
    with motor().begin() as con:
        return sum(con.execute(sql, dict(zip(COLUNAS, i))).rowcount for i in itens)


def carregar():
    with motor().connect() as con:
        return pd.read_sql(text("SELECT * FROM vendas"), con, parse_dates=["data"])


def remover(chave):
    with motor().begin() as con:
        con.execute(text("DELETE FROM vendas WHERE chave = :c"), {"c": chave})