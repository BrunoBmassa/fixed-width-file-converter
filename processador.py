# -*- coding: utf-8 -*-
"""
processador.py
==============
Converte arquivos TXT de largura fixa (posicionais) em planilhas Excel,
uma por processo e por dia. Os layouts ficam em layouts.py.

Uso:
    python processador.py GARANTIAS
    python processador.py PAGAMENTOS PARCELAS
    python processador.py --todos
    python processador.py --todos --apagar-entrada   # rotina diária
"""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook

from layouts import LAYOUTS, Layout


# ============================================================
# CONFIGURAÇÕES (variáveis de ambiente ou .env)
# ============================================================

if getattr(sys, "frozen", False):          # executável do PyInstaller
    PASTA_BASE = Path(sys.executable).resolve().parent
else:
    PASTA_BASE = Path(__file__).resolve().parent

try:
    from dotenv import load_dotenv
    load_dotenv(PASTA_BASE / ".env")       # .env ao lado do script/executável
    load_dotenv()                          # ou no diretório atual
except ImportError:
    pass


def _caminho_env(variavel: str, padrao: Path) -> Path:
    return Path(os.getenv(variavel, str(padrao))).expanduser()


PASTA_ENTRADA = _caminho_env("PROCESSADOR_PASTA_ENTRADA", PASTA_BASE / "exemplos" / "entrada")
PASTA_SAIDA = _caminho_env("PROCESSADOR_PASTA_SAIDA", PASTA_BASE / "saida")
ARQUIVO_LOG = _caminho_env("PROCESSADOR_ARQUIVO_LOG", PASTA_BASE / "logs" / "execucao.log")


# ============================================================
# LEITURA DO TXT POSICIONAL
# ============================================================

def limpa_excel(texto: str) -> str:
    """Remove caracteres não imprimíveis, que o Excel não aceita."""
    if not texto:
        return ""
    return "".join(c for c in texto if c.isprintable())


def extrair_campos(linha: str, layout: Layout) -> list:
    """Corta uma linha nas posições do layout e devolve a lista de valores."""
    linha = linha.replace("\ufeff", "").rstrip("\r\n")
    valores = []
    for campo in layout.campos:
        inicio = campo.inicio - 1
        valor = limpa_excel(linha[inicio:inicio + campo.largura])
        valores.append(valor.strip() if layout.remover_espacos else valor)
    return valores


def ler_registros(caminho: Path, layout: Layout):
    """Lê o TXT linha a linha (sem carregar tudo na memória), ignorando linhas vazias."""
    with open(caminho, "r", encoding=layout.encoding) as arquivo:
        for linha in arquivo:
            valores = extrair_campos(linha, layout)
            if any(v.strip() for v in valores):
                yield valores


def localizar_arquivo(pasta: Path, padrao: str) -> Path:
    """
    Procura *padrao*.txt na pasta. Aceita prefixo/sufixo (ex.: "2_..." quando o
    navegador baixa um arquivo duplicado) e, se houver mais de um, usa o mais recente.
    """
    arquivos = sorted(
        pasta.glob(f"*{padrao}*.txt"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not arquivos:
        raise FileNotFoundError(f"Nenhum arquivo *{padrao}*.txt encontrado em {pasta}")
    return arquivos[0]


# ============================================================
# GRAVAÇÃO DO EXCEL
# ============================================================

def gerar_excel(registros, layout: Layout, destino: Path, carimbo: str) -> int:
    """Grava os registros em modo write_only (rápido e com pouca memória)."""
    destino.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook(write_only=True)
    ws = wb.create_sheet(title="Dados")
    ws.append(layout.nomes_campos + ["DT_INSERCAO"])

    inseridos = 0
    for valores in registros:
        ws.append(valores + [carimbo])
        inseridos += 1
        if inseridos % 10000 == 0:
            print(f"  {inseridos} registros inseridos")

    wb.save(destino)
    wb.close()
    return inseridos


def escrever_log(processo: str, inseridos: int, arquivo: str):
    ARQUIVO_LOG.parent.mkdir(parents=True, exist_ok=True)
    data = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(ARQUIVO_LOG, "a", encoding="utf-8") as log:
        log.write(f"{data} | {processo} | INSERIDOS={inseridos} | {arquivo}\n")


# ============================================================
# PROCESSAMENTO
# ============================================================

def padrao_arquivo(nome: str) -> str:
    """Trecho fixo do nome do TXT do processo (pode ser trocado por PADRAO_<NOME>)."""
    return os.getenv(f"PADRAO_{nome}", LAYOUTS[nome].padrao_arquivo)


def arquivo_saida(pasta_saida: Path, nome: str, quando: datetime) -> Path:
    """Caminho do Excel do dia: <saida>/<PROCESSO>/<PROCESSO>_AAAA-MM-DD.xlsx"""
    return Path(pasta_saida) / nome / f"{nome}_{quando:%Y-%m-%d}.xlsx"


def processar(nome: str, pasta_entrada: Path = PASTA_ENTRADA, pasta_saida: Path = PASTA_SAIDA,
              apagar_entrada: bool = False) -> dict:
    """Converte o TXT do processo `nome` no Excel do dia. Devolve um resumo."""
    layout = LAYOUTS[nome]
    txt = localizar_arquivo(Path(pasta_entrada), padrao_arquivo(nome))
    agora = datetime.now()
    destino = arquivo_saida(pasta_saida, nome, agora)

    print(f"[{nome}] Lendo {txt.name}")
    inseridos = gerar_excel(ler_registros(txt, layout), layout, destino, f"{agora:%Y-%m-%d %H:%M:%S}")

    if apagar_entrada:
        txt.unlink()
    escrever_log(nome, inseridos, destino.name)

    print(f"[{nome}] {inseridos} registros -> {destino}")
    return {"processo": nome, "entrada": txt.name, "inseridos": inseridos, "saida": str(destino)}


def main(argv=None) -> int:
    # Saída linha a linha: o fluxo de download lê o progresso em tempo real
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)

    parser = argparse.ArgumentParser(
        description="Converte TXT posicionais em Excel.",
        epilog=f"Processos disponíveis: {', '.join(LAYOUTS)}",
    )
    parser.add_argument("processos", nargs="*", type=str.upper, help="um ou mais processos")
    parser.add_argument("--todos", action="store_true", help="processa todos os layouts")
    parser.add_argument("--apagar-entrada", action="store_true",
                        help="apaga o TXT depois de gerar o Excel (uso na rotina diária)")
    parser.add_argument("--entrada", type=Path, default=PASTA_ENTRADA, help="pasta dos TXT")
    parser.add_argument("--saida", type=Path, default=PASTA_SAIDA, help="pasta dos Excel")
    args = parser.parse_args(argv)

    processos = list(LAYOUTS) if args.todos else args.processos
    if not processos:
        parser.error("informe ao menos um processo ou use --todos")
    desconhecidos = [p for p in processos if p not in LAYOUTS]
    if desconhecidos:
        parser.error(f"processo(s) desconhecido(s): {', '.join(desconhecidos)}")

    falhas = 0
    for nome in processos:
        try:
            processar(nome, args.entrada, args.saida, args.apagar_entrada)
        except Exception as erro:
            falhas += 1
            print(f"[{nome}] ERRO: {erro}", file=sys.stderr)

    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
