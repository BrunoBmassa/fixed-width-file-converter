# -*- coding: utf-8 -*-
"""
gerar_dados_exemplo.py
======================
Gera os quatro TXT posicionais com dados FICTÍCIOS, seguindo os layouts
de layouts.py. Os arquivos se cruzam pela chave AGENCIA + CONTA + CARTEIRA
+ CONTRATO, como na rotina real:

- CADASTRO:   uma linha por contrato
- PARCELAS:   várias parcelas em aberto por contrato
- PAGAMENTOS: baixas de parte das parcelas
- GARANTIAS:  só os contratos com veículo em garantia

Uso:
    python gerar_dados_exemplo.py
    python gerar_dados_exemplo.py --contratos 1000 --pasta exemplos/entrada
"""

import argparse
import random
from datetime import date, timedelta
from pathlib import Path

from layouts import CADASTRO, GARANTIAS, PAGAMENTOS, PARCELAS, Layout

UFS = ["PR", "SC", "RS", "SP", "RJ", "MG"]
SEGMENTOS = ["VAREJO", "EMPRESAS", "ALTA RENDA"]
REGIOES = ["SUL", "SUDESTE", "CENTRO-OESTE"]
BAIRROS = ["CENTRO", "JARDIM ESPERANÇA", "VILA NOVA", "SÃO CRISTÓVÃO"]
VEICULOS = ["VEICULO MARCA A MODELO X", "VEICULO MARCA B MODELO Y", "UTILITARIO MARCA C"]


def num(valor: int, largura: int) -> str:
    """Numérico: alinhado à direita com zeros."""
    return str(valor).rjust(largura, "0")[-largura:]


def valor(reais: float, largura: int = 15) -> str:
    """Valor monetário em centavos, sem separador."""
    return num(int(round(reais * 100)), largura)


def data(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def montar_linha(layout: Layout, valores: dict) -> str:
    """Monta a linha de largura fixa: cada valor é cortado/preenchido na largura do campo."""
    partes = []
    for campo in layout.campos:
        texto = str(valores.get(campo.nome, ""))
        partes.append(texto[:campo.largura].ljust(campo.largura))
    return "".join(partes)


def novo_contrato(rnd: random.Random, seq: int) -> dict:
    return {
        "seq": seq,
        "AGENCIA": num(rnd.randint(1, 9999), 5),
        "CONTA": num(rnd.randint(1, 9999999), 7),
        "CARTEIRA": num(rnd.choice([101, 205, 310]), 3),
        "CONTRATO": num(rnd.randint(10000000, 99999999), 8),
        "CPF_ADVOGADO": num(rnd.randint(1, 999999999), 9),
        "tem_veiculo": rnd.random() < 0.35,
        "saldo": round(rnd.uniform(1500, 120000), 2),
        "parcelas": rnd.randint(1, 6),
    }


def linha_cadastro(rnd: random.Random, c: dict, hoje: date) -> dict:
    pj = rnd.random() < 0.15
    juros = round(c["saldo"] * 0.08, 2)
    multa = round(c["saldo"] * 0.02, 2)
    return {
        **c,
        "NOME": f"CLIENTE EXEMPLO {c['seq']:05d}",
        "CPF_CNPJ_NUMERO": num(rnd.randint(1, 999999999), 9),
        "CPF_CNPJ_FILIAL": "0001" if pj else "0000",
        "CPF_CNPJ_CONTROLE": num(rnd.randint(0, 99), 2),
        "LOGRADOURO": f"RUA EXEMPLO {rnd.randint(1, 999)}",
        "BAIRRO": rnd.choice(BAIRROS),
        "CEP": "99999000",
        "CIDADE": "CIDADE EXEMPLO",
        "UF": rnd.choice(UFS),
        "DDD": "0000",
        "TELEFONE": num(c["seq"], 9),
        "CLASSIFICACAO": f"RISCO {rnd.choice('ABCDEFGH')}",
        "GARANTIA": "VEICULO" if c["tem_veiculo"] else "SEM GARANTIA",
        "PARCELAS_EM_ATRASO": num(c["parcelas"], 3),
        "DATA_VENCIMENTO": data(hoje - timedelta(days=30 * c["parcelas"])),
        "ID_REGISTRO": "01",
        "VALOR_LIQUIDO": valor(c["saldo"]),
        "VALOR_COBRANCA": valor(c["saldo"] + juros + multa),
        "TAXA_REMUNERATORIA": num(rnd.randint(100, 499), 8),
        "VALOR_REMUNERATORIO": valor(c["saldo"] * 0.05),
        "VALOR_JUROS_MORA": valor(juros),
        "VALOR_MULTA": valor(multa),
        "VALOR_TOTAL_CONTRATO": valor(c["saldo"] * 1.4),
        "SALDO_A_VENCER": valor(c["saldo"] * 0.4),
        "DIRETORIA": "DIRETORIA EXEMPLO",
        "GERENCIA_REGIONAL": f"GERENCIA REGIONAL {rnd.randint(1, 9):02d}",
        "SEGMENTO": rnd.choice(SEGMENTOS),
        "REGIAO": rnd.choice(REGIOES),
        "TIPO_REGISTRO": rnd.choice(["INCLUSAO", "ALTERACAO"]),
        "DATA_MOVIMENTO": data(hoje),
        "NOME_ADVOGADO": f"ADVOGADO EXEMPLO {int(c['CPF_ADVOGADO']) % 20 + 1:02d}",
    }


def linha_garantia(rnd: random.Random, c: dict) -> dict:
    ano = rnd.randint(2012, 2024)
    fipe = round(rnd.uniform(25000, 160000), 2)
    letras = "ABCDEFGHJKLMNPRSTUVWXYZ"
    return {
        **c,
        "VALOR_VENDA_IMEDIATA": valor(fipe * 0.7),
        "VALOR_ORIGINAL_GARANTIA": valor(fipe * 1.2),
        "VALOR_ATUALIZADO_GARANTIA": valor(fipe),
        "ANO_FABRICACAO": num(ano, 8),
        "ANO_MODELO": num(ano + rnd.randint(0, 1), 8),
        "PLACA": f"TST{rnd.randint(0, 9)}{rnd.choice(letras)}{rnd.randint(0, 99):02d}",
        "CHASSI": f"EXEMPLO{rnd.randint(0, 10**10 - 1):010d}",
        "RENAVAM": num(rnd.randint(1, 10**11), 13),
        "VALOR_MINIMO_VEICULO": valor(fipe * 0.9),
        "VALOR_MAXIMO_VEICULO": valor(fipe * 1.1),
        "CODIGO_TABELA_VEICULO": num(rnd.randint(1, 99999), 8),
        "DESCRICAO_GARANTIA": rnd.choice(VEICULOS),
    }


def gravar(pasta: Path, nome_arquivo: str, layout: Layout, linhas: list) -> int:
    caminho = pasta / nome_arquivo
    with open(caminho, "w", encoding=layout.encoding, newline="") as f:
        for valores in linhas:
            f.write(montar_linha(layout, valores) + "\r\n")
    print(f"{nome_arquivo}: {len(linhas)} linhas")
    return len(linhas)


def gerar(pasta, contratos: int = 300, seed: int = 42, hoje: date = date(2026, 12, 18)) -> dict:
    """Gera os quatro arquivos e devolve a quantidade de linhas de cada um."""
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(seed)

    base = [novo_contrato(rnd, i + 1) for i in range(contratos)]
    cadastro, garantias, parcelas, pagamentos = [], [], [], []

    for c in base:
        cadastro.append(linha_cadastro(rnd, c, hoje))
        if c["tem_veiculo"]:
            garantias.append(linha_garantia(rnd, c))

        valor_parcela = c["saldo"] / c["parcelas"]
        for n in range(1, c["parcelas"] + 1):
            vencimento = hoje - timedelta(days=30 * (c["parcelas"] - n + 1))
            parcelas.append({
                **c,
                "DATA_VENCIMENTO_PARCELA": data(vencimento),
                "NUMERO_PARCELA": num(n, 3),
                "VALOR_LIQUIDO": valor(valor_parcela),
                "VALOR_COBRANCA": valor(valor_parcela * 1.1),
                "TAXA_DIA": num(rnd.randint(10, 99), 8),
            })
            if rnd.random() < 0.2:  # parte das parcelas recebe baixa
                pagamentos.append({
                    **c,
                    "DATA_VENCIMENTO": data(vencimento),
                    "VALOR_DEBITO": valor(valor_parcela),
                    "TIPO_BAIXA": rnd.choice("TP"),  # T = total, P = parcial
                    "DATA_BAIXA": data(vencimento + timedelta(days=rnd.randint(1, 25))),
                })

    return {
        "CADASTRO": gravar(pasta, f"{CADASTRO.padrao_arquivo}.txt", CADASTRO, cadastro),
        "GARANTIAS": gravar(pasta, f"{GARANTIAS.padrao_arquivo}.txt", GARANTIAS, garantias),
        "PARCELAS": gravar(pasta, f"{PARCELAS.padrao_arquivo}.txt", PARCELAS, parcelas),
        "PAGAMENTOS": gravar(pasta, f"{PAGAMENTOS.padrao_arquivo}.txt", PAGAMENTOS, pagamentos),
    }


def main():
    parser = argparse.ArgumentParser(description="Gera TXT posicionais fictícios para teste.")
    parser.add_argument("--pasta", default=str(Path("exemplos") / "entrada"))
    parser.add_argument("--contratos", type=int, default=300)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    gerar(args.pasta, args.contratos, args.seed)


if __name__ == "__main__":
    main()
