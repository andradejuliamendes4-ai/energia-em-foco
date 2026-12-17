# ⚡ Energia em Foco

Aplicativo em Python (Streamlit) para cada pessoa acompanhar e equilibrar o próprio consumo de energia elétrica.

## O que dá para fazer
- Registrar e editar o consumo de cada mês, ou enviar um CSV.
- Definir uma meta e comparar com a média residencial do seu estado.
- Estimar o gasto de cada aparelho e ver quanto reduzir o uso.
- Estimar o custo a partir da tarifa informada.
- Salvar o histórico de consumo em CSV.

## Como usar
1. Escolha seu estado e informe a tarifa na barra lateral.
2. Na aba **Meu consumo**, troque os dados de teste pelos das suas contas.
3. Defina a meta.
4. Na aba **Meus aparelhos**, ajuste os exemplos para os seus.

O CSV deve ter as colunas `Mês` (MM/AAAA) e `kWh`:

    Mês,kWh
    01/2026,180
    02/2026,165

## Como executar no computador
Coloque a planilha `.ods` na mesma pasta do `app.py` e rode:

    pip install -r requirements.txt
    streamlit run app.py

## Dados
Planilha de consumo mensal da EPE (Empresa de Pesquisa Energética), aba `CONSUMO E NUMCONS SAM UF`.
A média por residência é o consumo residencial do estado (MWh × 1000) dividido pelo número de consumidores.

## Organização do código (orientação a objetos)

```mermaid
classDiagram
    class ReferenciaEPE { estados() ultimos_meses() }
    class HistoricoConsumo { vazio() media() ultimo() meses_altos() }
    class SimuladorAparelhos { total() }
    class PlanejadorBalanco { horas_a_reduzir() }
```

| Classe | Responsabilidade |
|---|---|
| `ReferenciaEPE` | Lê a planilha e calcula a média por residência |
| `HistoricoConsumo` | Valida os dados do usuário e calcula a média |
| `SimuladorAparelhos` | Estima o consumo de cada aparelho |
| `PlanejadorBalanco` | Compara com a meta e calcula a redução |

Cada classe tem uma responsabilidade. A interface Streamlit, no fim do `app.py`, cria os objetos e mostra os resultados.

## Limitações
- Os valores dos aparelhos são estimativas; o consumo real varia.
- O custo não detalha impostos nem bandeiras tarifárias.
- Os dados são mensais, então não há análise de horários de pico.
- O app não salva os dados: baixe o CSV do histórico. A lista de aparelhos não é salva.
