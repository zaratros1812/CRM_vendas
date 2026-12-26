"""CRM de vendas a partir de NF-e (XML ou DANFE em PDF).
Instalar: pip install -r requirements.txt
Rodar:    streamlit run painel.py
"""
import io
import re
import zipfile
import xml.etree.ElementTree as ET

import pandas as pd
import pdfplumber
import streamlit as st

from banco import carregar, remover, salvar

CLIENTE = re.compile(r"^(.+?)\s+(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}|\d{3}\.\d{3}\.\d{3}-\d{2})"
                     r"\s+(\d{2}/\d{2}/\d{4})")


def numero(texto):
    return float(texto.replace(".", "").replace(",", "."))


def limpar(itens):
    """Tira o lote do nome do produto e o código interno da frente do cliente."""
    for i in itens:
        i[4] = re.sub(r"^\d+\s*-\s*", "", i[4])
        i[8] = re.sub(r"\s+LOTE:.*$", "", i[8])
    return itens


def extrair_zips(arquivos):
    """Abre os .zip e usa uma nota por chave, preferindo o XML ao PDF."""
    soltos = []
    for arq in arquivos:
        if arq.name.lower().endswith(".zip"):
            with zipfile.ZipFile(arq) as z:
                for nome in z.namelist():
                    if nome.lower().endswith((".xml", ".pdf")):
                        interno = io.BytesIO(z.read(nome))
                        interno.name = nome
                        soltos.append(interno)
        else:
            soltos.append(arq)
    # XML primeiro: o PDF da mesma nota é ignorado na hora de gravar
    return sorted(soltos, key=lambda a: not a.name.lower().endswith(".xml"))


def venda(cfop):
    """Ignora remessa, devolução, bonificação etc."""
    return cfop.replace(".", "")[:2] in ("51", "54", "61", "64")


def ler_xml(arquivo):
    raiz = ET.parse(arquivo).getroot()
    inf = raiz.find(".//{*}infNFe")
    t = lambda no, caminho: (no.findtext(caminho) or "").strip()
    emit, dest = inf.find("{*}emit"), inf.find("{*}dest")
    data = t(inf, "{*}ide/{*}dhEmi") or t(inf, "{*}ide/{*}dEmi")
    itens = []
    for det in inf.findall("{*}det"):
        p = det.find("{*}prod")
        itens.append([inf.get("Id")[3:], int(det.get("nItem")), t(emit, "{*}xNome"),
                      t(emit, "{*}CNPJ"), t(dest, "{*}xNome"),
                      t(dest, "{*}CNPJ") or t(dest, "{*}CPF"), data[:10],
                      t(p, "{*}cProd"), t(p, "{*}xProd"), t(p, "{*}CFOP"),
                      float(t(p, "{*}qCom")),
                      float(t(p, "{*}vProd")) - float(t(p, "{*}vDesc") or 0)])
    return limpar(itens)


# Linha de item: código, descrição, NCM, CST, CFOP, un, qtd, unitário, total
# (aceita código grudado na descrição e CST grudado no CFOP)
ITEM = re.compile(r"^(\d+\s*|\S+\s+)(.+?)\s+(\d{8})\s+(\d{3,4}?)\s*([1-7]\.?\d{3})\s+(\S+)\s+"
                  r"([\d.]+,\d+|\d+)\s+([\d.]+,\d+)\s+([\d.]+,\d{2})")


def ler_pdf(arquivo):
    with pdfplumber.open(arquivo) as pdf:
        texto = "\n".join(p.extract_text() or "" for p in pdf.pages)
    linhas = [l.strip() for l in texto.splitlines()]

    chave = re.search(r"(?:\d{4}[ ]?){11}", texto)
    if not chave:
        raise ValueError("chave de acesso não encontrada (PDF escaneado?)")
    chave = re.sub(r"\D", "", chave.group())
    cnpj = chave[6:20]  # o CNPJ do emitente faz parte da chave

    # Nome do vendedor: canhoto "RECEBEMOS DE..." ou a primeira linha da nota
    emitente = re.search(r"RECEBEMOS DE\s+(.+?)\s+(?:OS|AS)\s+(?:PRODUTOS|MERCADORIAS)",
                         texto, re.I)
    pasta = emitente.group(1) if emitente else linhas[0].replace("DANFE", "").strip()

    # Cliente, layout 1: rótulos e valores na mesma linha (ex.: Martins)
    rotulado = re.search(r"NOME\s*/\s*RAZÃO SOCIAL\s+(.+?)\s+FONE\s*/\s*FAX.*?"
                         r"CNPJ\s*/\s*CPF\s+([\d./-]{11,18})", texto)
    emissao = re.search(r"DATA D[AE] EMISSÃO\s+(\d{2}/\d{2}/\d{4})", texto)
    if rotulado and emissao:
        nome, doc = rotulado.groups()
        data = emissao.group(1)
    else:
        # Layout 2: nome, documento e data numa linha só (ex.: Kalk)
        inicio = next((i for i, l in enumerate(linhas) if "DESTINAT" in l.upper()), 0)
        cliente = next((m for l in linhas[inicio:] if (m := CLIENTE.match(l))), None)
        if not cliente:
            raise ValueError("cliente não identificado")
        nome, doc, data = cliente.groups()
    data = f"{data[6:]}-{data[3:5]}-{data[:2]}"

    itens = []
    for linha in linhas:
        if m := ITEM.match(linha):
            cod, desc, _, _, cfop, _, qtd, _, total = m.groups()
            itens.append([chave, len(itens) + 1, pasta, cnpj, nome, re.sub(r"\D", "", doc),
                          data, cod.strip(), desc, cfop, numero(qtd), numero(total)])
    if not itens:
        raise ValueError("nenhum item reconhecido")
    return limpar(itens)


def importar(arquivos):
    for arq in extrair_zips(arquivos):
        try:
            ler = ler_xml if arq.name.lower().endswith(".xml") else ler_pdf
            itens = [i for i in ler(arq) if venda(i[9])]
            if not itens:
                st.sidebar.warning(f"{arq.name}: sem itens de venda")
                continue
            novos = salvar(itens)
            st.sidebar.success(f"{arq.name}: {novos} itens novos")
        except Exception as erro:
            st.sidebar.error(f"{arq.name}: {erro}")


def reais(v):
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


st.set_page_config(page_title="CRM de vendas", layout="wide")
st.title("CRM de vendas")

st.sidebar.subheader("Detalhes")
arquivos = st.sidebar.file_uploader("Notas fiscais (ZIP, XML ou PDF)", type=["zip", "xml", "pdf"],
                                    accept_multiple_files=True)
if st.sidebar.button("Importar notas", disabled=not arquivos):
    importar(arquivos)

df = carregar()
if df.empty:
    st.info("Envie as notas pela barra lateral e clique em Importar notas.")
    st.stop()

# Um nome por CNPJ, para XML e PDF caírem na mesma pasta e no mesmo cliente
df["pasta"] = df.groupby("cnpj_pasta")["pasta"].transform("first")
df["cliente"] = df.groupby("doc_cliente")["cliente"].transform("first")

pasta = st.selectbox("Pasta", ["Todas"] + sorted(df.pasta.unique()))
if pasta != "Todas":
    df = df[df.pasta == pasta]
dias_parado = st.sidebar.slider("Sem comprar há mais de (dias)", 15, 365, 60)

c1, c2, c3 = st.columns(3)
c1.metric("Faturamento", reais(df.valor.sum()))
c2.metric("Notas", df.chave.nunique())
c3.metric("Clientes", df.doc_cliente.nunique())

# Resumo por pasta e cliente (hábito de compra)
notas = df.groupby(["pasta", "cliente", "doc_cliente", "chave", "data"], as_index=False).valor.sum()
res = notas.groupby(["pasta", "cliente", "doc_cliente"], as_index=False).agg(
    compras=("chave", "count"), total=("valor", "sum"), ticket_medio=("valor", "mean"),
    primeira=("data", "min"), ultima=("data", "max"), dias_compra=("data", "nunique"))
res["dias_sem_comprar"] = (pd.Timestamp.today().normalize() - res.ultima).dt.days
res["intervalo_medio"] = ((res.ultima - res.primeira).dt.days
                          / (res.dias_compra - 1).where(res.dias_compra > 1)).round()
res["atrasado"] = res.dias_sem_comprar > res.intervalo_medio * 1.5

prod = df.groupby(["pasta", "codigo"], as_index=False).agg(
    produto=("produto", "first"), quantidade=("qtd", "sum"),
    total=("valor", "sum"), clientes=("doc_cliente", "nunique"))

abas = st.tabs(["Melhores clientes", "Produtos", "Sem comprar", "Hábitos", "Histórico"])

with abas[0]:
    escolhidos = st.multiselect("Produtos", sorted(df["produto"].unique()),
                                placeholder="Todos os produtos")
    ordem_cli = st.radio("Ordenar por", ["total", "quantidade"],
                         horizontal=True, key="ordem_clientes")

    # Sem nada marcado, considera todos os produtos
    base = df[df["produto"].isin(escolhidos)] if escolhidos else df

    top = base.groupby(["pasta", "doc_cliente"], as_index=False).agg(
        cliente=("cliente", "first"), compras=("chave", "nunique"),
        quantidade=("qtd", "sum"), total=("valor", "sum"))
    top["ticket_medio"] = top["total"] / top["compras"]
    top = top.sort_values(ordem_cli, ascending=False)

    st.bar_chart(top.groupby("cliente")[ordem_cli].sum().nlargest(10), horizontal=True)
    st.dataframe(top[["pasta", "cliente", "compras", "quantidade", "total", "ticket_medio"]],
                 hide_index=True)

with abas[1]:
    ordem = st.radio("Ordenar por", ["total", "quantidade"], horizontal=True)
    ranking = prod.sort_values(ordem, ascending=False)

    # Cartões dos 5 produtos que mais venderam
    top5 = ranking.head(5)
    colunas = st.columns(5)
    for posicao, (coluna, item) in enumerate(zip(colunas, top5.itertuples()), start=1):
        with coluna.container(border=True):
            st.markdown(f"**{posicao}º {item.produto}**")
            st.caption(item.pasta)
            if ordem == "total":
                st.write(reais(item.total))
            else:
                st.write(f"{item.quantidade:g} un.")

    st.bar_chart(prod.groupby("produto")[ordem].sum().nlargest(10), horizontal=True)
    st.dataframe(ranking, hide_index=True)
    
with abas[2]:
    parados = res[res.dias_sem_comprar > dias_parado].sort_values("total", ascending=False)
    st.dataframe(parados[["pasta", "cliente", "ultima", "dias_sem_comprar", "total"]],
                 hide_index=True)

with abas[3]:
    st.caption("Atrasado: passou 50% do intervalo normal de compra daquele cliente.")
    st.dataframe(res.sort_values(["atrasado", "compras"], ascending=False)[
        ["pasta", "cliente", "compras", "intervalo_medio", "dias_sem_comprar", "atrasado"]],
        hide_index=True)
with abas[4]:
    quem = st.selectbox("Cliente", sorted(df.cliente.unique()))
    st.dataframe(df[df.cliente == quem].sort_values("data", ascending=False)[
        ["data", "pasta", "produto", "qtd", "valor", "chave"]], hide_index=True)

excel = io.BytesIO()
with pd.ExcelWriter(excel, engine="openpyxl") as w:
    res.to_excel(w, sheet_name="Clientes", index=False)
    prod.to_excel(w, sheet_name="Produtos", index=False)
st.sidebar.download_button("Baixar relatório em Excel", excel.getvalue(), "crm_vendas.xlsx")

with st.sidebar.expander("Remover nota cancelada"):
    apagar = st.text_input("Chave de acesso (44 números)")
    if st.button("Remover nota") and apagar:
        remover(re.sub(r"\D", "", apagar))
        st.rerun()