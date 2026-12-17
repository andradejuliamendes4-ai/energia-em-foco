"""Energia em Foco: cada pessoa acompanha e equilibra o próprio consumo."""
import zipfile
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st
from lxml import etree


class ReferenciaEPE:
    """Lê a planilha da EPE e calcula o consumo médio de uma residência."""
    TABELA = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
    OFFICE = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
    ABA = "CONSUMO E NUMCONS SAM UF"

    def __init__(self, caminho):
        self.dados = self._preparar(self._ler(caminho))

    def _valor(self, c):
        return (c.get(self.OFFICE + "value") or c.get(self.OFFICE + "date-value")
                or "".join(c.itertext()) or None)

    def _ler(self, caminho):
        linhas, dentro = [], False
        with zipfile.ZipFile(caminho).open("content.xml") as xml:
            for evento, el in etree.iterparse(xml, events=("start", "end"), huge_tree=True):
                if el.tag == self.TABELA + "table":
                    if evento == "start":
                        dentro = el.get(self.TABELA + "name") == self.ABA
                    elif dentro:
                        break
                elif evento == "end" and el.tag == self.TABELA + "table-row":
                    if dentro:
                        linha = []
                        for c in el:
                            vezes = int(c.get(self.TABELA + "number-columns-repeated", "1"))
                            linha += [self._valor(c)] * min(vezes, 20)
                        linhas.append(linha)
                    el.clear()
        n = len([c for c in linhas[0] if c])
        return pd.DataFrame([(l + [None] * n)[:n] for l in linhas[1:]],
                            columns=linhas[0][:n])

    def _preparar(self, t):
        t = t[t["Classe"] == "Residencial"].copy()
        t["Data"] = pd.to_datetime(t["Data"], format="%Y%m%d", errors="coerce")
        for coluna in ("Consumo", "Consumidores"):
            t[coluna] = pd.to_numeric(t[coluna], errors="coerce")
        t = t.dropna(subset=["Data", "Consumo", "Consumidores"])
        soma = t.groupby(["UF", "Data"])[["Consumo", "Consumidores"]].sum()
        # a planilha está em MWh: x1000 vira kWh, dividido pelas residências
        soma["kwh"] = soma["Consumo"] * 1000 / soma["Consumidores"]
        return soma.reset_index()[["UF", "Data", "kwh"]]

    def estados(self):
        return sorted(self.dados["UF"].unique())

    def ultimos_meses(self, uf, quantidade=12):
        return self.dados[self.dados["UF"] == uf].sort_values("Data").tail(quantidade)


class HistoricoConsumo:
    """Os dados do cliente: validação e cálculos."""

    def __init__(self, tabela):
        t = tabela.copy()
        t["Data"] = pd.to_datetime(t["Mês"], format="%m/%Y", errors="coerce")
        t["kWh"] = pd.to_numeric(t["kWh"], errors="coerce")
        validas = t.dropna(subset=["Data", "kWh"])
        validas = validas[validas["kWh"] >= 0]
        self.ignoradas = len(t) - len(validas)
        # se o mês aparecer duas vezes, vale o último digitado
        self.dados = validas.drop_duplicates("Data", keep="last").sort_values("Data")

    def vazio(self):
        return self.dados.empty

    def media(self):
        return self.dados["kWh"].mean()

    def ultimo(self):
        return self.dados.iloc[-1]

    def meses_altos(self, tolerancia):
        return self.dados[self.dados["kWh"] > self.media() * (1 + tolerancia / 100)]


class SimuladorAparelhos:
    """Estima o consumo mensal de cada aparelho."""

    def __init__(self, tabela):
        t = tabela.dropna().copy()
        t["kWh no mês"] = (t["Potência (W)"] * t["Quantidade"]
                           * t["Horas por dia"] * t["Dias no mês"] / 1000)
        self.dados = t.sort_values("kWh no mês", ascending=False)

    def total(self):
        return self.dados["kWh no mês"].sum()


class PlanejadorBalanco:
    """Compara o consumo com a meta e sugere onde reduzir."""

    def __init__(self, consumo, meta):
        self.excesso = consumo - meta

    def horas_a_reduzir(self, aparelho):
        """Horas por dia a menos, só neste aparelho, para atingir a meta."""
        kwh_por_hora = (aparelho["Potência (W)"] * aparelho["Quantidade"]
                        * aparelho["Dias no mês"] / 1000)
        if self.excesso <= 0 or kwh_por_hora <= 0:
            return None
        horas = self.excesso / kwh_por_hora
        return horas if horas <= aparelho["Horas por dia"] else None


@st.cache_resource(show_spinner="Lendo a planilha (só na primeira vez)...")
def carregar_referencia(caminho):
    return ReferenciaEPE(caminho)


st.set_page_config(page_title="Energia em Foco", page_icon="⚡", layout="wide")
st.title("⚡ Energia em Foco")
st.write("Registre seu consumo, defina uma meta e descubra onde economizar.")

planilhas = sorted(Path(__file__).parent.glob("*.ods"))
if not planilhas:
    st.error("Coloque a planilha .ods da EPE na mesma pasta do app.py.")
    st.stop()
referencia = carregar_referencia(str(planilhas[0]))

estados = referencia.estados()
uf = st.sidebar.selectbox("Seu estado", estados,
                          index=estados.index("RJ") if "RJ" in estados else 0)
tarifa = st.sidebar.number_input("Tarifa (R$ por kWh, veja na conta)", 0.0, 5.0, 1.0, 0.05)
media_uf = referencia.ultimos_meses(uf)

aba1, aba2 = st.tabs(["Meu consumo", "Meus aparelhos"])

with aba1:
    st.info("A tabela começa com dados de TESTE: a média por residência do seu "
            "estado (EPE). Apague e digite os valores das suas contas.")
    arquivo = st.file_uploader("Ou envie um CSV com as colunas Mês e kWh", type="csv")
    inicial = pd.DataFrame({"Mês": media_uf["Data"].dt.strftime("%m/%Y"),
                            "kWh": media_uf["kwh"].round()}).reset_index(drop=True)
    if arquivo:
        try:
            lido = pd.read_csv(arquivo, sep=None, engine="python")
            inicial = lido[["Mês", "kWh"]].astype({"Mês": str})
        except (KeyError, ValueError):
            st.error("O CSV precisa ter as colunas Mês (MM/AAAA) e kWh.")
    chave = f"historico-{uf}-{arquivo.file_id if arquivo else 'teste'}"
    editada = st.data_editor(inicial, num_rows="dynamic", key=chave)
    st.download_button("Salvar meus dados (CSV)",
                       editada.to_csv(index=False).encode("utf-8-sig"),
                       "meu_consumo.csv", "text/csv")

    historico = HistoricoConsumo(editada)
    if historico.ignoradas:
        st.warning(f"{historico.ignoradas} linha(s) incompleta(s) ou inválida(s) ignorada(s).")
    if historico.vazio():
        st.info("Digite pelo menos um mês (MM/AAAA) e o consumo.")
    else:
        atual = historico.ultimo()
        meta = st.number_input("Minha meta mensal (kWh)", 1.0,
                               value=float(max(1, round(historico.media() * 0.9))))
        a, b, c = st.columns(3)
        a.metric("Último mês", f"{atual['kWh']:.0f} kWh",
                 f"{atual['kWh'] - meta:+.0f} em relação à meta", delta_color="inverse")
        b.metric("Sua média", f"{historico.media():.0f} kWh")
        c.metric("Custo estimado do último mês", f"R$ {atual['kWh'] * tarifa:.2f}")

        comparacao = historico.dados[["Data", "kWh"]].rename(columns={"kWh": "Você"})
        estado = referencia.dados[referencia.dados["UF"] == uf]
        comparacao = comparacao.merge(estado[["Data", "kwh"]], on="Data", how="left")
        comparacao = comparacao.rename(columns={"kwh": f"Média {uf}"})
        figura = px.line(comparacao, x="Data", y=["Você", f"Média {uf}"], markers=True,
                         labels={"value": "kWh", "variable": ""})
        figura.add_hline(y=meta, line_dash="dash", annotation_text="Meta")
        st.plotly_chart(figura)

        altos = historico.meses_altos(15)
        if not altos.empty:
            st.write("Meses mais de 15% acima da sua média: "
                     + ", ".join(altos["Data"].dt.strftime("%m/%Y")))

with aba2:
    st.caption("Os valores são exemplos. Confira a potência na etiqueta dos seus aparelhos. "
               "Para geladeira, o ideal é usar o consumo em kWh/mês da etiqueta.")
    exemplo = pd.DataFrame(
        [["Chuveiro", 5500, 1, 0.5, 30], ["Ar-condicionado", 1100, 1, 4.0, 20],
         ["Geladeira", 150, 1, 10.0, 30], ["Televisão", 100, 1, 4.0, 30],
         ["Lâmpadas", 9, 8, 5.0, 30]],
        columns=["Aparelho", "Potência (W)", "Quantidade", "Horas por dia", "Dias no mês"])
    aparelhos = st.data_editor(exemplo, num_rows="dynamic", key="aparelhos")
    simulador = SimuladorAparelhos(aparelhos)
    st.metric("Consumo estimado", f"{simulador.total():.0f} kWh por mês")
    meta_ap = st.number_input("Meta para os aparelhos (kWh)", 1.0,
                              value=float(max(1, round(simulador.total() * 0.9))))
    if not simulador.dados.empty:
        st.plotly_chart(px.bar(simulador.dados, x="Aparelho", y="kWh no mês",
                               title="Quem gasta mais"))
        plano = PlanejadorBalanco(simulador.total(), meta_ap)
        if plano.excesso <= 0:
            st.success("Você está dentro da meta.")
        else:
            st.write(f"Faltam reduzir **{plano.excesso:.0f} kWh**. Opções:")
            for _, item in simulador.dados.iterrows():
                horas = plano.horas_a_reduzir(item)
                if horas and item["Aparelho"] != "Geladeira":
                    st.write(f"- {item['Aparelho']}: usar {horas * 60:.0f} minutos a menos por dia.")
