# Conversor de Arquivos Posicionais

> **EN:** Python tool that converts fixed-width (positional) TXT files received daily from a bank into Excel spreadsheets ready for lookup and for feeding dashboards.

![Antes e depois: o TXT posicional recebido do banco e o Excel gerado pelo processador.](docs/antes-depois.png)
<sub>Antes e depois: o TXT posicional recebido do banco e o Excel gerado pelo processador.</sub>


Converte arquivos TXT de **largura fixa** (posicionais), recebidos diariamente de um banco, em planilhas Excel prontas para consulta e para alimentar painéis.

São quatro arquivos por dia: cadastro dos contratos, parcelas em aberto, pagamentos (baixas) e garantias. Na versão original eram quatro scripts quase idênticos. Aqui viraram **um único processador** e os layouts passaram a ser **configuração**: incluir um arquivo novo é só declarar os campos em `layouts.py`.

O repositório tem duas peças:

- **`processador.py`**: a conversão TXT → Excel, por linha de comando.
- **`fluxo_download.py`**: a rotina diária completa, com interface gráfica. Baixa os quatro TXT de uma pasta compartilhada no OneDrive, roda o processador de cada um e confere se as planilhas do dia foram gravadas.

<!-- Adicione aqui um print da tela do fluxo: ![Fluxo](docs/fluxo.png) -->

## Conversão (processador.py)

- Localiza o TXT do dia pelo trecho fixo do nome. Aceita prefixos como `2_...` (quando o navegador baixa um arquivo duplicado) e, se houver mais de um, usa o mais recente.
- Corta cada linha nas posições do layout. Remove caracteres que o Excel não aceita, ignora linhas em branco e trata BOM.
- Grava um Excel por processo e por dia (`saida/<PROCESSO>/<PROCESSO>_AAAA-MM-DD.xlsx`) com carimbo de data/hora da carga (`DT_INSERCAO`).
- Lê o arquivo linha a linha e grava em modo *write-only*, então arquivos grandes não estouram a memória.
- Registra cada execução em log (processo, quantidade de registros, arquivo gerado).
- Pode apagar o TXT depois de processar, para a rotina diária não reprocessar o arquivo do dia anterior.
- Devolve código de saída diferente de zero quando algum processo falha, para ser orquestrado por outro script ou pelo Agendador de Tarefas.

## Rotina diária (fluxo_download.py)

```
abrir pasta no OneDrive ─► esperar a página ─► limpar Downloads ─► baixar 4 TXT ─► processar cada um ─► conferir Excel do dia
```

- Abre o link da pasta compartilhada no navegador e espera a página carregar, lendo o título das janelas. Se cair numa tela de aprovação de acesso, para na hora com uma mensagem clara.
- Apaga TXT antigos da pasta Downloads antes de baixar. Sem isso, um arquivo que sobrou de uma execução que quebrou poderia ser processado como se fosse o do dia.
- Baixa cada arquivo automatizando mouse e teclado (pyautogui), com cliques em posições proporcionais à tela.
- Roda o processador de cada layout num processo separado e lê a saída em tempo real para mostrar o progresso.
- Depois de cada processo, confere se o Excel do dia existe na pasta de saída. Um processo que "terminou sem erro" mas não gravou a planilha conta como falha.
- Só termina em verde se tudo deu certo. Com falha parcial, mostra quais processos falharam.
- Interface com etapas, ícones de status por arquivo, barra de progresso, log e botão Parar. O trabalho roda numa thread separada e conversa com a tela por uma fila de eventos, então a janela nunca trava.

Requisitos: Windows, navegador Edge, tela 1920×1080 com escala de 100% (onde as posições de clique foram calibradas). Durante a execução não mexa no mouse; levar o mouse a um canto da tela aborta tudo (fail-safe).

## Layouts

| Processo | Conteúdo | Encoding |
|---|---|---|
| `CADASTRO` | dados do cliente e do contrato, valores e responsável | latin-1 |
| `PARCELAS` | parcelas em aberto por contrato | utf-8 |
| `PAGAMENTOS` | baixas de parcelas (valores sem espaços) | utf-8 |
| `GARANTIAS` | veículos dados em garantia | utf-8 |

Os quatro se cruzam pela chave `AGENCIA + CONTA + CARTEIRA + CONTRATO`.

Exemplo de definição:

```python
PARCELAS = Layout(
    nome="PARCELAS",
    padrao_arquivo="PARCELAS_EMPRESA_EXEMPLO",
    campos=_campos(
        ("AGENCIA", 1, 5),       # (nome, posição inicial, largura)
        ("CONTA", 6, 7),
        ...
    ),
)
```

## Estrutura

```
layouts.py               definição declarativa dos layouts
processador.py           leitura, conversão, log e linha de comando
fluxo_download.py        rotina diária com interface (download + processamento)
gerar_dados_exemplo.py   gera os quatro TXT com dados fictícios
exemplos/entrada/        arquivos fictícios prontos para testar
tests/                   testes automatizados (pytest)
```

## Como rodar

Requer Python 3.10 ou superior.

```bash
pip install -r requirements.txt

python processador.py --todos                 # os quatro processos
python processador.py PARCELAS PAGAMENTOS     # só alguns
python processador.py --todos --apagar-entrada

python fluxo_download.py                      # rotina completa (Windows)
```

Com a configuração padrão, o processador lê `exemplos/entrada/` e grava em `saida/`. O fluxo precisa do link da pasta compartilhada (veja a configuração abaixo).

Para gerar outra massa de teste:

```bash
python gerar_dados_exemplo.py --contratos 5000
```

## Configuração

Copie `.env.example` para `.env` e ajuste:

| Variável | Para que serve |
|---|---|
| `PROCESSADOR_PASTA_ENTRADA` | onde ficam os TXT (ex.: `~/Downloads`) |
| `PROCESSADOR_PASTA_SAIDA` | onde gravar os Excel (pode ser uma pasta de rede) |
| `PROCESSADOR_ARQUIVO_LOG` | arquivo de log das execuções |
| `PADRAO_<PROCESSO>` | substitui o trecho fixo do nome do TXT de um processo |
| `FLUXO_LINK_ONEDRIVE` | link da pasta compartilhada (ou crie um `linkURL.txt` ao lado do script) |
| `FLUXO_PASTA_DOWNLOADS` | onde o navegador salva os downloads (padrão: `~/Downloads`) |
| `FLUXO_TITULO_PAGINA` | trecho do título da página da pasta, usado para saber que ela carregou |
| `FLUXO_NAVEGADOR` | título da janela do navegador a maximizar (padrão: `Edge`) |

O cabeçalho do fluxo aceita uma animação (`assets/animacao.gif`) ou uma imagem (`assets/logo.png`). Os dois são opcionais.

## Testes

```bash
pip install pytest
pytest
```

Os testes conferem se os layouts não têm buracos nem sobreposição de posições, o corte dos campos, as linhas em branco, a escolha do arquivo mais recente e o fluxo completo (gerar TXT, converter e conferir cabeçalho e quantidade de linhas de cada Excel).

## Gerar executável (Windows)

```bash
pip install pyinstaller
pyinstaller --onefile --name ConversorPosicional processador.py
pyinstaller --onefile --windowed --name FluxoDownload fluxo_download.py
```

Coloque `ConversorPosicional.exe`, `FluxoDownload.exe`, o `.env` (ou `linkURL.txt`) e a pasta `assets/` na mesma pasta. O fluxo encontra o processador sozinho.

## Tecnologias

Python, openpyxl, Tkinter, pyautogui, pygetwindow, threading, subprocess, dataclasses, argparse, pytest, PyInstaller.

---

Os dados de `exemplos/` são fictícios, gerados por `gerar_dados_exemplo.py`. Os nomes de campo foram padronizados para este repositório.
