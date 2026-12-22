# -*- coding: utf-8 -*-
"""
fluxo_download.py
=================
Rotina diária completa, com interface gráfica:

1. abre a pasta compartilhada do OneDrive no navegador;
2. espera a página carregar (e aborta se cair numa tela de aprovação de acesso);
3. limpa TXT antigos da pasta Downloads;
4. baixa os quatro TXT do dia, automatizando mouse e teclado (pyautogui);
5. roda o processador de cada layout (processador.py) e acompanha o progresso;
6. confere se o Excel do dia realmente foi gravado na pasta de saída.

Windows. As posições de clique são proporcionais à tela e foram calibradas
para 1920x1080 com escala de 100%. Durante a execução não mexa no mouse;
levar o mouse a um canto da tela aborta tudo (fail-safe do pyautogui).
"""

import os
import re
import sys
import time
import glob as globmod
import queue
import threading
import subprocess
import webbrowser
import traceback

from datetime import datetime
from pathlib import Path

import tkinter as tk
from tkinter import ttk

import pyautogui
import pygetwindow as gw

import processador
from layouts import LAYOUTS

try:
    from PIL import Image, ImageTk, ImageSequence
    PIL_OK = True
except Exception:
    PIL_OK = False


# =========================
# CONFIGURAÇÕES
# =========================
# Os nomes dos arquivos e a pasta de saída vêm do processador/layouts
# (e do .env), para os dois scripts nunca ficarem desencontrados.

PROCESSOS = list(LAYOUTS)
TEXTOS_PESQUISA = {nome: processador.padrao_arquivo(nome) for nome in PROCESSOS}

PASTA_DOWNLOADS = Path(os.getenv("FLUXO_PASTA_DOWNLOADS", "~/Downloads")).expanduser()
TITULO_PAGINA = os.getenv("FLUXO_TITULO_PAGINA", "remessa").lower()
NAVEGADOR = os.getenv("FLUXO_NAVEGADOR", "Edge")
EXE_PROCESSADOR = "ConversorPosicional.exe"   # usado quando o fluxo roda como .exe

# Posições de clique, em fração da tela (calibradas em 1920x1080)
PERC_X_PESQUISA = 0.4125
PERC_Y_PESQUISA = 0.1472

PERC_X_FINAL = 0.1073
PERC_Y_FINAL = 0.4296

PERC_X_DOWNLOAD = 0.0177
PERC_Y_DOWNLOAD = 0.1481

PERC_X_FECHAR = 0.9771
PERC_Y_FECHAR = 0.1481

PERC_X_VOLTAR = 0.3656
PERC_Y_VOLTAR = 0.1537

PADRAO_PROGRESSO = re.compile(r'(\d+)\s*(?:linhas?|registros?|regs?|reg\.)',
                              re.IGNORECASE)

NOMES_LOGO = ["logo.png", "logo.webp"]
NOMES_GIF = ["animacao.gif"]
GIF_TAM = 96
GIF_POS_X = 24
GIF_POS_Y = 24
GIF_DUR_PADRAO = 60
HEADER_ALTURA = 150
TITULO_APP = "Download e Processamento"

COR_PRIMARIA = "#1F4E79"
COR_SECUNDARIA = "#2E75B6"
COR_PRIMARIA_ESC = "#163A5C"
COR_ERRO = "#B3261E"
COR_SUCESSO = "#1E8E3E"
COR_FUNDO = "#FFFFFF"
COR_TEXTO = "#2B2B2B"
COR_LOG_BG = "#1E1E1E"
COR_LOG_FG = "#E8E8E8"
COR_ALERTA = "#9A6B00"

ICO_PENDENTE = "○"
ICO_ANDAMENTO = "●"
ICO_OK = "✔"
ICO_ERRO = "✖"


# =========================
# FILA DE EVENTOS + CONTROLE DE PARADA
# =========================
# A thread de trabalho nunca mexe na tela: ela publica eventos nesta fila
# e a interface consome a cada 100 ms.

eventos = queue.Queue()
parar_evento = threading.Event()


class ParadaSolicitada(Exception):
    pass


def emitir(tipo, **dados):
    dados["tipo"] = tipo
    eventos.put(dados)


def log(msg):
    emitir("log", msg=msg)


def checar_parada():
    if parar_evento.is_set():
        raise ParadaSolicitada()


def dormir(segundos):
    """sleep que pode ser interrompido pelo botão Parar."""
    fim = time.time() + segundos
    while time.time() < fim:
        checar_parada()
        time.sleep(0.1)


# =========================
# CAMINHOS E RECURSOS
# =========================
def pasta_base():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def dirs_recursos():
    """
    Pastas candidatas para arquivos de apoio (GIF, logo, linkURL.txt,
    processador .exe), em ordem de prioridade:
      1) pasta do .exe final (ou do .py)
      2) pasta pai dessa pasta (só no .exe)
      3) pasta temporária do PyInstaller (_MEIPASS), se houver
      4) diretório de trabalho atual
    Para cada uma, considera também as subpastas "assets", "dist" e "exes".
    """
    dirs = []
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(sys.executable)
        dirs.append(exe_dir)
        dirs.append(os.path.dirname(exe_dir))
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            dirs.append(meipass)
    else:
        dirs.append(os.path.dirname(os.path.abspath(__file__)))
    dirs.append(os.getcwd())

    vistos = []
    for d in dirs:
        for candidato in (d, os.path.join(d, "assets"), os.path.join(d, "dist"),
                          os.path.join(d, "exes")):
            if candidato and candidato not in vistos:
                vistos.append(candidato)
    return vistos


def achar_recurso(nomes):
    for d in dirs_recursos():
        for nome in nomes:
            caminho = os.path.join(d, nome)
            if os.path.exists(caminho):
                return caminho
    return None


def achar_por_extensao(padroes):
    for d in dirs_recursos():
        for padrao in padroes:
            achados = sorted(globmod.glob(os.path.join(d, padrao)))
            if achados:
                return achados[0]
    return None


def comando_processador(nome):
    """
    Monta o comando que converte o TXT de um processo.
    - como .py: roda processador.py com o mesmo Python;
    - como .exe: procura ConversorPosicional.exe ao lado do fluxo.
    """
    if getattr(sys, "frozen", False):
        exe = achar_recurso([EXE_PROCESSADOR])
        if exe is None:
            raise FileNotFoundError(
                f"{EXE_PROCESSADOR} não encontrado. Pastas verificadas: " +
                " | ".join(dirs_recursos()))
        base = [exe]
    else:
        base = [sys.executable, "-u", os.path.join(pasta_base(), "processador.py")]

    return base + [nome,
                   "--entrada", str(PASTA_DOWNLOADS),
                   "--saida", str(processador.PASTA_SAIDA),
                   "--apagar-entrada"]


# =========================
# LINK DA PASTA COMPARTILHADA
# =========================
def ler_link():
    """Link do OneDrive: variável FLUXO_LINK_ONEDRIVE ou arquivo linkURL.txt."""
    link = os.getenv("FLUXO_LINK_ONEDRIVE", "").strip()
    if link:
        return link
    caminho = achar_recurso(["linkURL.txt"])
    if caminho is None:
        raise FileNotFoundError(
            "Defina FLUXO_LINK_ONEDRIVE no .env ou crie um linkURL.txt. Pastas verificadas: " +
            " | ".join(dirs_recursos()))
    with open(caminho, "r", encoding="utf-8") as f:
        return f.read().strip()


# =========================
# LIMPAR TXT ANTIGOS DA PASTA DOWNLOADS
# =========================
def limpar_downloads_antigos():
    """
    Apaga qualquer TXT dos processos que tenha sobrado em Downloads antes
    dos downloads do dia.

    Por que é obrigatório: se uma execução anterior baixou o arquivo e quebrou
    no meio, o TXT velho fica na pasta e o navegador salva o novo como
    "NOME (1).txt". Sem a limpeza, o processador pode converter o dado do dia
    anterior, gravar com a data de hoje e apagar o arquivo, sem erro nenhum
    na tela. Limpando antes, só o arquivo do dia está na pasta.
    """
    if not PASTA_DOWNLOADS.exists():
        log(f"⚠ Pasta Downloads não encontrada: {PASTA_DOWNLOADS}")
        return

    apagados = 0
    falhas = 0

    for base in TEXTOS_PESQUISA.values():
        # nome limpo, prefixos ("2_...") e variantes "(1)", "(2)" etc.
        for caminho in sorted(PASTA_DOWNLOADS.glob(f"*{base}*.txt")):
            try:
                caminho.unlink()
                apagados += 1
                log(f"   removido: {caminho.name}")
            except Exception as e:
                falhas += 1
                log(f"   ⚠ não foi possível remover {caminho.name}: {e}")

    if apagados == 0 and falhas == 0:
        log("✔ Pasta Downloads limpa (nenhum TXT residual)")
    else:
        log(f"✔ Limpeza concluída: {apagados} removido(s), {falhas} falha(s)")

    if falhas:
        log("⚠ TXT residual não removido pode fazer o processo gravar dado "
            "de execução anterior — verifique a pasta Downloads.")


# =========================
# CONFERIR O EXCEL DO DIA NA SAÍDA
# =========================
def conferir_saida(nome):
    """
    Confere se o Excel do dia apareceu na pasta de saída do processo.

    Retorna (status, detalhe):
      "ok"          -> arquivo do dia encontrado
      "ausente"     -> pasta acessível, mas o arquivo do dia não existe
      "sem_acesso"  -> pasta não pôde ser lida (só avisa, não conta como falha)
    """
    esperado = processador.arquivo_saida(processador.PASTA_SAIDA, nome, datetime.now())
    pasta = esperado.parent

    try:
        if not pasta.is_dir():
            return "sem_acesso", f"pasta indisponível: {pasta}"

        if esperado.exists():
            kb = esperado.stat().st_size / 1024
            return "ok", f"{esperado.name} ({kb:,.0f} KB)"

        # não achou o de hoje: mostra o mais recente (ajuda quando a execução
        # virou a meia-noite)
        candidatos = sorted(pasta.glob(f"{nome}_*.xlsx"),
                            key=lambda p: p.stat().st_mtime, reverse=True)
        if candidatos:
            ultimo = candidatos[0]
            quando = datetime.fromtimestamp(ultimo.stat().st_mtime)
            return "ausente", (f"{esperado.name} não existe; mais recente na "
                               f"pasta: {ultimo.name} ({quando:%Y-%m-%d %H:%M})")
        return "ausente", f"{esperado.name} não existe e a pasta está vazia"

    except Exception as e:
        return "sem_acesso", f"erro ao verificar {pasta}: {e}"


# =========================
# AGUARDAR A PÁGINA CARREGAR
# =========================
def aguardar_pagina(timeout=60, intervalo=1.5):
    """
    Espera a página da pasta compartilhada carregar, olhando o título das janelas.
    Aborta se detectar uma página de aprovação de acesso.
    """
    log("⏳ Aguardando a página da pasta carregar...")
    inicio = time.time()

    while True:
        checar_parada()

        decorrido = time.time() - inicio
        if decorrido > timeout:
            raise TimeoutError(f"Página da pasta não detectada em {timeout}s.")

        for titulo in (w.title for w in gw.getAllWindows() if w.title):
            t = titulo.lower()

            if "aprovar" in t or "solicitação" in t or "approve" in t:
                raise RuntimeError(
                    "Página de aprovação detectada — aguarde liberar o acesso e tente novamente."
                )

            if TITULO_PAGINA in t and "onedrive" in t:
                log(f"✔ Página detectada ({decorrido:.1f}s)")
                dormir(1.5)  # espera a interface terminar de renderizar
                return

        log(f"   aguardando... ({decorrido:.1f}s)")
        dormir(intervalo)


# =========================
# MAXIMIZAR O NAVEGADOR
# =========================
def maximizar_navegador():
    dormir(2)
    janelas = gw.getWindowsWithTitle(NAVEGADOR)
    if not janelas:
        log(f"⚠ Janela do {NAVEGADOR} não encontrada.")
        return
    janela = janelas[0]
    janela.activate()
    dormir(0.5)
    janela.maximize()


# =========================
# BAIXAR UM ARQUIVO
# =========================
def baixar_arquivo(texto):
    """Pesquisa o arquivo na pasta, abre, baixa, fecha e volta para a lista."""
    largura, altura = pyautogui.size()

    pyautogui.click(int(largura * PERC_X_PESQUISA), int(altura * PERC_Y_PESQUISA))
    dormir(0.5)

    pyautogui.hotkey("ctrl", "a")
    pyautogui.press("backspace")

    pyautogui.write(texto, interval=0.05)
    pyautogui.press("enter")
    dormir(3)

    pyautogui.doubleClick(int(largura * PERC_X_FINAL), int(altura * PERC_Y_FINAL))
    dormir(6)

    pyautogui.click(int(largura * PERC_X_DOWNLOAD), int(altura * PERC_Y_DOWNLOAD))
    dormir(2)

    pyautogui.click(int(largura * PERC_X_FECHAR), int(altura * PERC_Y_FECHAR))
    dormir(3)

    pyautogui.click(int(largura * PERC_X_VOLTAR), int(altura * PERC_Y_VOLTAR))
    dormir(3)


# =========================
# WATCHDOG (encerra o processador se o usuário clicar em Parar)
# =========================
def _watchdog_proc(proc):
    while proc.poll() is None:
        if parar_evento.wait(0.2):
            try:
                proc.terminate()
            except Exception:
                pass
            return


# =========================
# RODAR OS PROCESSADORES
# =========================
def executar_processadores():
    """
    Roda o processador de cada layout em sequência, lendo a saída em tempo
    real para mostrar o progresso. Devolve a lista de falhas, para o fluxo
    não terminar em verde quando algum processo quebrou.
    """
    log("▶ Iniciando o processamento dos arquivos...")
    falhas = []

    for i, nome in enumerate(PROCESSOS):
        checar_parada()

        try:
            comando = comando_processador(nome)
        except FileNotFoundError as e:
            log(f"⚠ {e}")
            emitir("exe", idx=i, estado="erro", detalhe="não encontrado")
            falhas.append(f"{nome} (processador não encontrado)")
            emitir("progresso", passo=1)
            continue

        emitir("exe", idx=i, estado="andamento", detalhe="iniciando…")
        emitir("fase", texto=f"Processando {nome}")
        log(f"▶ Processando {nome}")

        try:
            flags = 0
            if os.name == "nt":
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.Popen(
                comando,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1, encoding="utf-8", errors="replace",
                creationflags=flags,
                env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"},
            )
        except Exception as e:
            log(f"❌ Falha ao iniciar {nome}: {e}")
            emitir("exe", idx=i, estado="erro", detalhe="falhou")
            falhas.append(f"{nome} (falha ao iniciar)")
            emitir("progresso", passo=1)
            continue

        threading.Thread(target=_watchdog_proc, args=(proc,), daemon=True).start()

        linhas = 0
        valor = 0
        ultimas_saidas = []

        if proc.stdout is not None:
            for linha in proc.stdout:
                if parar_evento.is_set():
                    try:
                        proc.terminate()
                    except Exception:
                        pass
                    emitir("exe", idx=i, estado="erro", detalhe="interrompido")
                    raise ParadaSolicitada()

                linha = linha.rstrip()
                if not linha:
                    continue

                linhas += 1
                ultimas_saidas.append(linha)
                if len(ultimas_saidas) > 5:
                    ultimas_saidas.pop(0)

                m = PADRAO_PROGRESSO.search(linha)
                if m:
                    valor = int(m.group(1))

                metrica = valor if valor else linhas
                rotulo = "registros" if valor else "linhas"

                emitir("exe_prog", idx=i, valor=metrica, rotulo=rotulo)

                if m or linhas % 50 == 0 or linhas == 1:
                    log(f"   {nome}: {linha}")

        proc.wait()
        ok = proc.returncode == 0
        detalhe = f"{(valor or linhas)} {'registros' if valor else 'linhas'}"

        if not ok:
            # o erro do processador vem no stdout (stderr foi redirecionado)
            for s in ultimas_saidas:
                log(f"   {nome} ✖ {s}")
            log(f"✖ {nome} finalizado com erro (retorno {proc.returncode})")
            emitir("exe", idx=i, estado="erro", detalhe=f"retorno {proc.returncode}")
            falhas.append(f"{nome} (retorno {proc.returncode})")
            emitir("progresso", passo=1)
            dormir(1)
            continue

        status, info = conferir_saida(nome)

        if status == "ok":
            log(f"✔ {nome} finalizado (retorno 0, {detalhe})")
            log(f"   planilha do dia: {info}")
            emitir("exe", idx=i, estado="ok", detalhe=detalhe)
        elif status == "ausente":
            log(f"✖ {nome} retornou 0 mas a planilha do dia não está na pasta de saída")
            log(f"   {info}")
            emitir("exe", idx=i, estado="erro", detalhe="planilha ausente")
            falhas.append(f"{nome} (planilha do dia não encontrada)")
        else:  # sem_acesso
            log(f"✔ {nome} finalizado (retorno 0, {detalhe})")
            log(f"   ⚠ não foi possível conferir a planilha — {info}")
            emitir("exe", idx=i, estado="ok", detalhe=f"{detalhe} · não conferido")

        emitir("progresso", passo=1)
        dormir(2)

    return falhas


# =========================
# FLUXO PRINCIPAL
# =========================
def fluxo_completo():
    try:
        emitir("fase", texto="Abrindo a pasta no OneDrive...")
        log("▶ Abrindo a pasta no OneDrive...")
        webbrowser.open(ler_link())

        emitir("fase", texto=f"Maximizando o {NAVEGADOR}...")
        maximizar_navegador()

        emitir("fase", texto="Aguardando a página carregar...")
        aguardar_pagina(timeout=60)

        emitir("fase", texto="Limpando TXT residuais da pasta Downloads...")
        log("▶ Limpando TXT residuais da pasta Downloads...")
        limpar_downloads_antigos()

        dormir(1)
        emitir("progresso", passo=1)

        for i, (nome, texto) in enumerate(TEXTOS_PESQUISA.items()):
            checar_parada()
            emitir("arquivo", idx=i, estado="andamento")
            emitir("fase", texto=f"Baixando: {nome}")
            log(f"⬇ Baixando: {texto}")
            try:
                baixar_arquivo(texto)
            except ParadaSolicitada:
                emitir("arquivo", idx=i, estado="erro")
                raise
            emitir("arquivo", idx=i, estado="ok")
            emitir("progresso", passo=1)

        log("✔ Todos os downloads concluídos")

        emitir("fase", texto="Processando arquivos...")
        falhas = executar_processadores()

        if falhas:
            resumo = (f"{len(falhas)} de {len(PROCESSOS)} processos "
                      f"falharam: " + " | ".join(falhas))
            emitir("fase", texto=f"Finalizado com falhas ⚠ ({len(falhas)} de "
                                 f"{len(PROCESSOS)})")
            log(f"⚠ {resumo}")
            emitir("fim", sucesso=False, parcial=True, msg=resumo)
            return

        emitir("fase", texto="Fluxo finalizado com sucesso ✅")
        log("✅ Fluxo finalizado com sucesso")
        emitir("fim", sucesso=True)

    except ParadaSolicitada:
        log("⏹ Execução interrompida pelo usuário.")
        emitir("fim", sucesso=False, msg="Interrompido pelo usuário.")
    except pyautogui.FailSafeException:
        log("⛔ Abortado pelo FAIL-SAFE (mouse no canto da tela).")
        emitir("fim", sucesso=False, msg="Abortado pelo fail-safe.")
    except TimeoutError as e:
        log(f"⏱ TIMEOUT: {e}")
        emitir("fim", sucesso=False, msg=str(e))
    except RuntimeError as e:
        log(f"⛔ {e}")
        emitir("fim", sucesso=False, msg=str(e))
    except Exception as e:
        log(f"❌ ERRO: {e}")
        emitir("fim", sucesso=False, msg=str(e))


# =========================
# INTERFACE GRÁFICA
# =========================
class App:
    def __init__(self, root):
        self.root = root
        root.title(TITULO_APP)
        root.configure(bg=COR_FUNDO)
        root.geometry("660x780")
        root.minsize(620, 700)

        self.logo_img = None
        self.total_passos = 1 + 2 * len(PROCESSOS)
        self.passo_atual = 0
        self.rodando = False

        self.gif_frames = []
        self.gif_durs = []
        self.gif_idx = 0
        self.animando = False
        self._anim_job = None
        self._gif_erro = None
        self.gif_item = None

        self._estilos()
        self._cabecalho()
        self._corpo()
        self._rodape()

        if self._gif_erro:
            self._log_ui("ℹ " + self._gif_erro)

        self.root.protocol("WM_DELETE_WINDOW", self.fechar)
        self.root.after(100, self._processar_eventos)

    def _estilos(self):
        st = ttk.Style()
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure("Fluxo.Horizontal.TProgressbar",
                     troughcolor="#E3EAF2", background=COR_PRIMARIA,
                     bordercolor="#E3EAF2", lightcolor=COR_SECUNDARIA,
                     darkcolor=COR_PRIMARIA_ESC, thickness=18)

    def _cabecalho(self):
        altura = HEADER_ALTURA
        self.canvas = tk.Canvas(self.root, height=altura, highlightthickness=0, bd=0)
        self.canvas.pack(fill="x")
        self.root.update_idletasks()
        largura = self.root.winfo_width() or 660
        self._gradiente(self.canvas, largura, altura)
        self.canvas.bind("<Configure>", self._redesenhar_cabecalho)

        self._carregar_gif()

        if self.gif_frames:
            self.gif_item = self.canvas.create_image(
                GIF_POS_X, GIF_POS_Y, anchor="nw",
                image=self.gif_frames[0], tags="gif")
            self.canvas.create_text(
                GIF_POS_X + GIF_TAM + 16, GIF_POS_Y + GIF_TAM // 2,
                anchor="w", text=TITULO_APP, fill="white",
                font=("Segoe UI", 20, "bold"), tags="logo")
        else:
            logo = self._carregar_logo(largura, altura)
            if logo is not None:
                self.logo_img = logo
                self.canvas.create_image(largura // 2, altura // 2,
                                         image=self.logo_img, anchor="center",
                                         tags="logo")
            else:
                self.canvas.create_text(largura // 2, altura // 2, text=TITULO_APP,
                                        fill="white", font=("Segoe UI", 24, "bold"),
                                        tags="logo")

    def _redesenhar_cabecalho(self, event):
        self.canvas.delete("grad")
        self._gradiente(self.canvas, event.width, event.height)
        self.canvas.tag_lower("grad")

    def _gradiente(self, canvas, largura, altura):
        r1, g1, b1 = self.root.winfo_rgb(COR_PRIMARIA)
        r2, g2, b2 = self.root.winfo_rgb(COR_SECUNDARIA)
        passos = max(largura, 1)
        for x in range(passos):
            t = x / passos
            r = int((r1 + (r2 - r1) * t) / 256)
            g = int((g1 + (g2 - g1) * t) / 256)
            b = int((b1 + (b2 - b1) * t) / 256)
            canvas.create_line(x, 0, x, altura, fill=f"#{r:02x}{g:02x}{b:02x}",
                               tags="grad")

    def _carregar_logo(self, largura, altura):
        if not PIL_OK:
            return None
        caminho = achar_recurso(NOMES_LOGO)
        if caminho is None:
            return None
        try:
            im = Image.open(caminho).convert("RGBA")
            lw, lh = im.size
            novo_h = int(lw / (largura / altura))
            if novo_h < lh:
                topo = (lh - novo_h) // 2
                im = im.crop((0, topo, lw, topo + novo_h))
            im = im.resize((largura, altura), Image.LANCZOS)
            return ImageTk.PhotoImage(im)
        except Exception:
            return None

    def _carregar_gif(self):
        self._gif_erro = None
        if not PIL_OK:
            self._gif_erro = "Pillow não instalado: cabeçalho sem animação."
            return
        caminho = achar_recurso(NOMES_GIF) or achar_por_extensao(["*.gif"])
        if caminho is None:
            return  # GIF é opcional
        try:
            im = Image.open(caminho)
            frames, durs = [], []
            for quadro in ImageSequence.Iterator(im):
                rgba = quadro.convert("RGBA")
                fundo = Image.new("RGBA", rgba.size, (255, 255, 255, 0))
                fundo.alpha_composite(rgba)
                fundo = fundo.resize((GIF_TAM, GIF_TAM), Image.LANCZOS)
                frames.append(ImageTk.PhotoImage(fundo))
                durs.append(quadro.info.get("duration", GIF_DUR_PADRAO) or
                            GIF_DUR_PADRAO)
            self.gif_frames = frames
            self.gif_durs = durs
        except Exception as e:
            self.gif_frames = []
            self.gif_durs = []
            self._gif_erro = f"Erro ao carregar GIF ({os.path.basename(caminho)}): {e}"

    def _iniciar_anim(self):
        if not self.gif_frames or self.animando:
            return
        self.animando = True
        self.gif_idx = 0
        self._animar()

    def _parar_anim(self):
        self.animando = False
        if self._anim_job is not None:
            try:
                self.root.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None
        if self.gif_frames and self.gif_item is not None:
            self.canvas.itemconfig(self.gif_item, image=self.gif_frames[0])

    def _animar(self):
        if not self.animando or not self.gif_frames or self.gif_item is None:
            return
        self.canvas.itemconfig(self.gif_item, image=self.gif_frames[self.gif_idx])
        dur = self.gif_durs[self.gif_idx]
        self.gif_idx = (self.gif_idx + 1) % len(self.gif_frames)
        self._anim_job = self.root.after(dur, self._animar)

    def _corpo(self):
        wrap = tk.Frame(self.root, bg=COR_FUNDO)
        wrap.pack(fill="both", expand=True, padx=20, pady=(16, 8))

        self.lbl_fase = tk.Label(wrap, text="Pronto para iniciar.",
                                 bg=COR_FUNDO, fg=COR_PRIMARIA,
                                 font=("Segoe UI", 13, "bold"), anchor="w")
        self.lbl_fase.pack(fill="x")

        self.progress = ttk.Progressbar(wrap, maximum=self.total_passos,
                                        style="Fluxo.Horizontal.TProgressbar")
        self.progress.pack(fill="x", pady=(8, 4))
        self.lbl_pct = tk.Label(wrap, text="0%", bg=COR_FUNDO, fg=COR_TEXTO,
                                font=("Segoe UI", 9), anchor="e")
        self.lbl_pct.pack(fill="x")

        listas = tk.Frame(wrap, bg=COR_FUNDO)
        listas.pack(fill="x", pady=(6, 4))
        listas.columnconfigure(0, weight=1)
        listas.columnconfigure(1, weight=1)
        self.rows_arq = self._secao(listas, 0, "Downloads", PROCESSOS)
        self.rows_exe = self._secao(listas, 1, "Processamento", PROCESSOS)

        tk.Label(wrap, text="Log", bg=COR_FUNDO, fg=COR_TEXTO,
                 font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x", pady=(8, 2))
        log_frame = tk.Frame(wrap, bg=COR_FUNDO)
        log_frame.pack(fill="both", expand=True)
        scroll = tk.Scrollbar(log_frame)
        scroll.pack(side="right", fill="y")
        self.txt_log = tk.Text(log_frame, height=8, bg=COR_LOG_BG, fg=COR_LOG_FG,
                               font=("Consolas", 9), bd=0, padx=8, pady=6,
                               wrap="word", state="disabled",
                               yscrollcommand=scroll.set)
        self.txt_log.pack(side="left", fill="both", expand=True)
        scroll.config(command=self.txt_log.yview)

    def _secao(self, parent, col, titulo, itens):
        frame = tk.Frame(parent, bg=COR_FUNDO)
        frame.grid(row=0, column=col, sticky="nsew",
                   padx=(0, 10) if col == 0 else (10, 0))
        tk.Label(frame, text=titulo, bg=COR_FUNDO, fg=COR_TEXTO,
                 font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x", pady=(0, 4))
        rows = []
        for item in itens:
            linha = tk.Frame(frame, bg=COR_FUNDO)
            linha.pack(fill="x", pady=1)
            ico = tk.Label(linha, text=ICO_PENDENTE, bg=COR_FUNDO, fg="#B0B0B0",
                           font=("Segoe UI", 11), width=2)
            ico.pack(side="left")
            nome = item if len(item) <= 18 else item[:17] + "…"
            txt = tk.Label(linha, text=nome, bg=COR_FUNDO, fg=COR_TEXTO,
                           font=("Segoe UI", 9), anchor="w")
            txt.pack(side="left")
            det = tk.Label(linha, text="", bg=COR_FUNDO, fg="#888888",
                           font=("Segoe UI", 8), anchor="e")
            det.pack(side="right")
            rows.append({"ico": ico, "txt": txt, "det": det})
        return rows

    def _rodape(self):
        bar = tk.Frame(self.root, bg=COR_FUNDO)
        bar.pack(fill="x", padx=20, pady=(0, 16))

        self.aviso = tk.Label(bar, text="⚠ Não mexa no mouse/teclado durante a execução.",
                              bg=COR_FUNDO, fg=COR_ALERTA, font=("Segoe UI", 8))
        self.aviso.pack(side="left")

        self.btn_fechar = tk.Button(bar, text="Fechar", command=self.fechar,
                                    bg="#E0E0E0", fg=COR_TEXTO, bd=0,
                                    activebackground="#CCCCCC",
                                    font=("Segoe UI", 10), padx=16, pady=8,
                                    cursor="hand2")
        self.btn_fechar.pack(side="right", padx=(8, 0))

        self.btn_parar = tk.Button(bar, text="Parar", command=self.parar,
                                   bg="#7A7A7A", fg="white", bd=0,
                                   activebackground="#5E5E5E", activeforeground="white",
                                   font=("Segoe UI", 11, "bold"), padx=20, pady=8,
                                   cursor="hand2", state="disabled")
        self.btn_parar.pack(side="right", padx=(8, 0))

        self.btn_iniciar = tk.Button(bar, text="Iniciar", command=self.iniciar,
                                     bg=COR_PRIMARIA, fg="white", bd=0,
                                     activebackground=COR_PRIMARIA_ESC,
                                     activeforeground="white",
                                     font=("Segoe UI", 11, "bold"),
                                     padx=24, pady=8, cursor="hand2")
        self.btn_iniciar.pack(side="right")

    def iniciar(self):
        self.rodando = True
        parar_evento.clear()
        self.passo_atual = 0
        self.progress["value"] = 0
        self.lbl_pct.config(text="0%")
        self.lbl_fase.config(fg=COR_PRIMARIA)
        self._limpar_estados()
        self._log_ui("=== Início ===")
        self.btn_iniciar.config(state="disabled", text="Em execução…")
        self.btn_parar.config(state="normal")
        self._iniciar_anim()
        threading.Thread(target=fluxo_completo, daemon=True).start()

    def parar(self):
        parar_evento.set()
        self.btn_parar.config(state="disabled")
        self.lbl_fase.config(text="Parando… aguarde finalizar a etapa atual",
                             fg=COR_ALERTA)
        self._log_ui("⏹ Pedido de parada enviado…")

    def fechar(self):
        parar_evento.set()
        self.root.after(150, self.root.destroy)

    def _limpar_estados(self):
        for r in self.rows_arq + self.rows_exe:
            r["ico"].config(text=ICO_PENDENTE, fg="#B0B0B0")
            r["det"].config(text="")

    def _aplicar_estado(self, rows, idx, estado, detalhe=None):
        if idx >= len(rows):
            return
        mapa = {
            "andamento": (ICO_ANDAMENTO, COR_SECUNDARIA),
            "ok": (ICO_OK, COR_SUCESSO),
            "erro": (ICO_ERRO, COR_ERRO),
        }
        simbolo, cor = mapa.get(estado, (ICO_PENDENTE, "#B0B0B0"))
        rows[idx]["ico"].config(text=simbolo, fg=cor)
        if detalhe is not None:
            rows[idx]["det"].config(text=detalhe)

    def _log_ui(self, msg):
        self.txt_log.config(state="normal")
        self.txt_log.insert("end", time.strftime("[%H:%M:%S] ") + msg + "\n")
        self.txt_log.see("end")
        self.txt_log.config(state="disabled")

    def _processar_eventos(self):
        try:
            while True:
                ev = eventos.get_nowait()
                t = ev.get("tipo")

                if t == "log":
                    self._log_ui(ev["msg"])
                elif t == "fase":
                    self.lbl_fase.config(text=ev["texto"])
                elif t == "arquivo":
                    self._aplicar_estado(self.rows_arq, ev["idx"], ev["estado"])
                elif t == "exe":
                    self._aplicar_estado(self.rows_exe, ev["idx"], ev["estado"],
                                         ev.get("detalhe"))
                elif t == "exe_prog":
                    if ev["idx"] < len(self.rows_exe):
                        self.rows_exe[ev["idx"]]["det"].config(
                            text=f"{ev['valor']} {ev['rotulo']}")
                elif t == "progresso":
                    self.passo_atual += ev.get("passo", 1)
                    self.progress["value"] = self.passo_atual
                    pct = int(self.passo_atual / self.total_passos * 100)
                    self.lbl_pct.config(text=f"{min(pct, 100)}%")
                elif t == "fim":
                    self.rodando = False
                    self._parar_anim()
                    self.btn_parar.config(state="disabled")
                    self.btn_iniciar.config(state="normal", text="Iniciar novamente")
                    if ev.get("sucesso"):
                        self.progress["value"] = self.total_passos
                        self.lbl_pct.config(text="100%")
                        self.lbl_fase.config(text="Concluído ✅", fg=COR_SUCESSO)
                    elif ev.get("parcial"):
                        # terminou tudo, mas com processo(s) em erro
                        self.progress["value"] = self.total_passos
                        self.lbl_pct.config(text="100%")
                        self.lbl_fase.config(text="Concluído com falhas ⚠",
                                             fg=COR_ALERTA)
                        if ev.get("msg"):
                            self._log_ui(ev["msg"])
                    else:
                        self.lbl_fase.config(text="Interrompido ✖", fg=COR_ERRO)
                        if ev.get("msg"):
                            self._log_ui(ev["msg"])
        except queue.Empty:
            pass
        self.root.after(100, self._processar_eventos)


# =========================
# EXECUÇÃO
# =========================
if __name__ == "__main__":
    pyautogui.FAILSAFE = True
    try:
        root = tk.Tk()
        app = App(root)
        root.mainloop()
    except Exception:
        traceback.print_exc()
        input("Pressione Enter para fechar...")
