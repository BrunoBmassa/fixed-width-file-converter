# -*- coding: utf-8 -*-
"""
layouts.py
==========
Layouts dos arquivos TXT de largura fixa (posicionais).

Cada campo é definido por (nome, posição inicial, largura), com a posição
começando em 1, como nas especificações de layout bancário.
Para incluir um arquivo novo, basta acrescentar um Layout em LAYOUTS.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Campo:
    nome: str
    inicio: int   # posição inicial (1 = primeiro caractere da linha)
    largura: int

    @property
    def fim(self) -> int:
        return self.inicio + self.largura - 1


@dataclass(frozen=True)
class Layout:
    nome: str
    padrao_arquivo: str            # trecho fixo do nome do TXT (aceita prefixo/sufixo)
    campos: tuple
    encoding: str = "utf-8"
    remover_espacos: bool = False  # aplica strip() em cada valor

    @property
    def nomes_campos(self) -> list:
        return [c.nome for c in self.campos]

    @property
    def tamanho_linha(self) -> int:
        return max(c.fim for c in self.campos)


def _campos(*definicoes) -> tuple:
    return tuple(Campo(nome, inicio, largura) for nome, inicio, largura in definicoes)


# Chave comum aos quatro arquivos: AGENCIA + CONTA + CARTEIRA + CONTRATO

GARANTIAS = Layout(
    nome="GARANTIAS",
    padrao_arquivo="GARANTIAS_EMPRESA_EXEMPLO",
    campos=_campos(
        ("AGENCIA", 1, 5),
        ("CONTA", 6, 7),
        ("CARTEIRA", 13, 3),
        ("CONTRATO", 16, 8),
        ("CPF_ADVOGADO", 24, 9),
        ("VALOR_VENDA_IMEDIATA", 33, 15),
        ("VALOR_ORIGINAL_GARANTIA", 48, 15),
        ("VALOR_ATUALIZADO_GARANTIA", 63, 15),
        ("ANO_FABRICACAO", 78, 8),
        ("ANO_MODELO", 86, 8),
        ("PLACA", 94, 8),
        ("CHASSI", 102, 21),
        ("RENAVAM", 123, 13),
        ("VALOR_MINIMO_VEICULO", 136, 15),
        ("VALOR_MAXIMO_VEICULO", 151, 15),
        ("CODIGO_TABELA_VEICULO", 166, 8),
        ("DESCRICAO_GARANTIA", 174, 40),
    ),
)

PAGAMENTOS = Layout(
    nome="PAGAMENTOS",
    padrao_arquivo="PAGAMENTOS_EMPRESA_EXEMPLO",
    remover_espacos=True,
    campos=_campos(
        ("AGENCIA", 1, 5),
        ("CONTA", 6, 7),
        ("CARTEIRA", 13, 3),
        ("CONTRATO", 16, 8),
        ("DATA_VENCIMENTO", 24, 10),
        ("VALOR_DEBITO", 34, 15),
        ("TIPO_BAIXA", 49, 1),
        ("DATA_BAIXA", 50, 10),
        ("CPF_ADVOGADO", 60, 9),
    ),
)

PARCELAS = Layout(
    nome="PARCELAS",
    padrao_arquivo="PARCELAS_EMPRESA_EXEMPLO",
    campos=_campos(
        ("AGENCIA", 1, 5),
        ("CONTA", 6, 7),
        ("CARTEIRA", 13, 3),
        ("CONTRATO", 16, 8),
        ("DATA_VENCIMENTO_PARCELA", 24, 10),
        ("NUMERO_PARCELA", 34, 3),
        ("VALOR_LIQUIDO", 37, 15),
        ("VALOR_COBRANCA", 52, 15),
        ("TAXA_DIA", 67, 8),
    ),
)

CADASTRO = Layout(
    nome="CADASTRO",
    padrao_arquivo="CADASTRO_EMPRESA_EXEMPLO",
    encoding="latin-1",
    campos=_campos(
        ("NOME", 1, 40),
        ("CPF_CNPJ_NUMERO", 41, 9),
        ("CPF_CNPJ_FILIAL", 50, 4),
        ("CPF_CNPJ_CONTROLE", 54, 2),
        ("LOGRADOURO", 56, 40),
        ("COMPLEMENTO", 96, 3),
        ("BAIRRO", 99, 40),
        ("CEP", 139, 8),
        ("CIDADE", 147, 30),
        ("UF", 177, 2),
        ("DDD", 179, 4),
        ("TELEFONE", 183, 9),
        ("AGENCIA", 192, 5),
        ("CONTA", 197, 7),
        ("CARTEIRA", 204, 3),
        ("CONTRATO", 207, 8),
        ("CLASSIFICACAO", 215, 10),
        ("GARANTIA", 225, 30),
        ("PARCELAS_EM_ATRASO", 255, 3),
        ("DATA_VENCIMENTO", 258, 10),
        ("ID_REGISTRO", 268, 2),
        ("VALOR_LIQUIDO", 270, 15),
        ("VALOR_COBRANCA", 285, 15),
        ("TAXA_REMUNERATORIA", 300, 8),
        ("VALOR_REMUNERATORIO", 308, 15),
        ("VALOR_JUROS_MORA", 323, 15),
        ("VALOR_MULTA", 338, 15),
        ("VALOR_TOTAL_CONTRATO", 353, 15),
        ("SALDO_A_VENCER", 368, 15),
        ("DIRETORIA", 383, 30),
        ("GERENCIA_REGIONAL", 413, 30),
        ("SEGMENTO", 443, 14),
        ("REGIAO", 457, 15),
        ("TIPO_REGISTRO", 472, 10),
        ("DATA_MOVIMENTO", 482, 10),
        ("CPF_ADVOGADO", 492, 9),
        ("NOME_ADVOGADO", 501, 40),
    ),
)

LAYOUTS = {layout.nome: layout for layout in (CADASTRO, GARANTIAS, PAGAMENTOS, PARCELAS)}
