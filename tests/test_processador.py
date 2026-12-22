# -*- coding: utf-8 -*-
import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gerar_dados_exemplo  # noqa: E402
import processador  # noqa: E402
from layouts import LAYOUTS, PAGAMENTOS, PARCELAS  # noqa: E402


@pytest.mark.parametrize("layout", LAYOUTS.values(), ids=list(LAYOUTS))
def test_layout_sem_buracos_nem_sobreposicao(layout):
    """Cada campo começa exatamente onde o anterior termina."""
    esperado = 1
    for campo in layout.campos:
        assert campo.inicio == esperado, f"{layout.nome}.{campo.nome}"
        esperado = campo.fim + 1


@pytest.mark.parametrize("layout", LAYOUTS.values(), ids=list(LAYOUTS))
def test_nomes_de_campo_unicos(layout):
    assert len(layout.nomes_campos) == len(set(layout.nomes_campos))


def test_extrair_campos_mantem_espacos_por_padrao():
    linha = "00012" "0000345" "101" "12345678" "18/12/2026" "001" + "0" * 15 + "0" * 15 + "00000012\n"
    valores = processador.extrair_campos(linha, PARCELAS)
    assert valores[:6] == ["00012", "0000345", "101", "12345678", "18/12/2026", "001"]


def test_extrair_campos_com_strip_e_linha_curta():
    valores = processador.extrair_campos("\ufeff00012  ", PAGAMENTOS)
    assert valores[0] == "00012"
    assert all(v == "" for v in valores[1:])


def test_ignora_linhas_em_branco(tmp_path):
    txt = tmp_path / "x.txt"
    txt.write_text("00012000034510112345678\n" + " " * 60 + "\n\n", encoding="utf-8")
    assert len(list(processador.ler_registros(txt, PAGAMENTOS))) == 1


def test_localizar_aceita_prefixo_e_usa_o_mais_recente(tmp_path):
    antigo = tmp_path / "PARCELAS_EMPRESA_EXEMPLO.txt"
    novo = tmp_path / "2_PARCELAS_EMPRESA_EXEMPLO.txt"
    antigo.write_text("a")
    novo.write_text("b")
    import os
    os.utime(antigo, (1, 1))
    assert processador.localizar_arquivo(tmp_path, "PARCELAS_EMPRESA_EXEMPLO") == novo


def test_fluxo_completo(tmp_path, monkeypatch):
    entrada, saida = tmp_path / "entrada", tmp_path / "saida"
    monkeypatch.setattr(processador, "ARQUIVO_LOG", tmp_path / "logs" / "execucao.log")
    linhas = gerar_dados_exemplo.gerar(entrada, contratos=50)

    codigo = processador.main(["--todos", "--entrada", str(entrada), "--saida", str(saida),
                               "--apagar-entrada"])
    assert codigo == 0

    for nome, layout in LAYOUTS.items():
        arquivos = list((saida / nome).glob(f"{nome}_*.xlsx"))
        assert len(arquivos) == 1
        ws = load_workbook(arquivos[0], read_only=True)["Dados"]
        dados = list(ws.iter_rows(values_only=True))
        assert list(dados[0]) == layout.nomes_campos + ["DT_INSERCAO"]
        assert len(dados) - 1 == linhas[nome]

    assert not list(entrada.glob("*.txt")), "TXT deveria ter sido apagado"
    assert len((tmp_path / "logs" / "execucao.log").read_text(encoding="utf-8").splitlines()) == 4


def test_processo_sem_arquivo_retorna_erro(tmp_path, monkeypatch):
    monkeypatch.setattr(processador, "ARQUIVO_LOG", tmp_path / "execucao.log")
    assert processador.main(["CADASTRO", "--entrada", str(tmp_path), "--saida", str(tmp_path)]) == 1
