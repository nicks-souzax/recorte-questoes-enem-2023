"""
Etapa 2 - Recorta as imagens das páginas, gerando uma imagem por questão.

Todo o recorte é feito com processamento de imagem (NumPy + Pillow), sem ler o
texto do PDF:

1. Limiarização: a página vira uma máscara de pixels "escuros" e outra de
   pixels "azuis".
2. Projeções horizontais/verticais (soma da máscara por linha ou coluna) para
   achar a régua do cabeçalho, a régua do rodapé e a linha que separa as duas
   colunas de texto.
3. Segmentação por cor: toda questão do ENEM começa com o título "QUESTÃO NN"
   seguido de uma barra azul que vai até o fim da coluna. Cada barra azul
   encontrada marca o início de uma questão.
4. Cada questão vai da sua barra até a barra seguinte. Se a coluna acaba antes,
   a questão continua na coluna da direita da mesma página e os pedaços são
   empilhados em uma única imagem.
5. Corte automático das margens brancas e da régua de fim de coluna.
6. OCR (Tesseract) só no título recortado, para ler o número da questão e dar
   o nome correto ao arquivo.

Uso:
    python codigo/recortar_questoes.py
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pytesseract
from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
PAGINAS = RAIZ / "paginas"
SAIDA = RAIZ / "questoes"

MARGEM = 16  # borda branca deixada em volta de cada questão (pixels)


# ---------------------------------------------------------------- máscaras
def mascara_escura(img: np.ndarray) -> np.ndarray:
    """Pixels de texto/linhas pretas (limiarização em tons de cinza)."""
    return img.mean(axis=2) < 110


def mascara_tinta(img: np.ndarray) -> np.ndarray:
    """Qualquer pixel que não seja papel branco."""
    return img.min(axis=2) < 235


def mascara_azul(img: np.ndarray) -> np.ndarray:
    """Pixels com o azul-ciano da barra do título das questões."""
    r, g, b = (img[..., i].astype(int) for i in range(3))
    return (b > 180) & (r < 90) & (g > 110) & (g < 215) & (b - r > 120)


def grupos(vetor: np.ndarray) -> list[tuple[int, int]]:
    """Intervalos [inicio, fim) em que um vetor booleano é verdadeiro."""
    v = np.concatenate(([0], vetor.astype(np.int8), [0]))
    d = np.diff(v)
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0]))


# ------------------------------------------------------- layout da página
def area_util(img: np.ndarray) -> tuple[int, int]:
    """Linhas (topo, base) entre a régua do cabeçalho e a do rodapé."""
    h, w = img.shape[:2]
    cobertura = mascara_escura(img).sum(axis=1) / w
    # a régua do cabeçalho é o primeiro traço largo no alto da página
    cima = grupos(cobertura[: int(h * 0.12)] > 0.6)
    # a régua do rodapé é um traço fino (linhas de texto são mais altas e mais vazadas)
    inicio = int(h * 0.90)
    baixo = [inicio + a for a, b in grupos(cobertura[inicio:] > 0.45) if b - a <= 8]
    topo = (cima[0][1] + 6) if cima else int(h * 0.085)
    base = (min(baixo) - 14) if baixo else int(h * 0.945)
    return topo, base


def colunas(img: np.ndarray, topo: int, base: int) -> list[tuple[int, int]]:
    """Limites (x0, x1) de cada coluna (duas, se houver a linha vertical central)."""
    h, w = img.shape[:2]
    tinta = mascara_tinta(img[topo:base])
    com_tinta = np.where(tinta.any(axis=0))[0]
    esquerda, direita = int(com_tinta.min()), int(com_tinta.max()) + 1

    centro0, centro1 = int(w * 0.44), int(w * 0.56)
    escuro = mascara_escura(img[topo:base, centro0:centro1])
    # a linha separadora é a faixa vertical mais "cheia" perto do centro
    fracao = escuro.sum(axis=0) / escuro.shape[0]
    linhas = np.where(fracao > 0.35)[0]
    if len(linhas) == 0:  # sem linha separadora: página de coluna única
        return [(esquerda, direita)]
    # o separador é um traço duplo: pega o primeiro traço e o vizinho colado
    # nele (bordas de figuras da coluna direita ficam de fora)
    tracos = grupos(fracao > 0.35)
    fim = tracos[0][1]
    for a, b in tracos[1:2]:
        if a - fim <= 14:
            fim = b
    sep0, sep1 = centro0 + int(tracos[0][0]), centro0 + int(fim)
    return [(esquerda, sep0 - 4), (sep1 + 4, direita)]


def barras_de_titulo(img: np.ndarray, x0: int, x1: int, topo: int, base: int) -> list[tuple[int, int]]:
    """Posição (y do topo do título, y da base da barra) de cada questão da coluna."""
    azul = mascara_azul(img[topo:base, x0:x1])
    escuro = mascara_escura(img[topo:base, x0:x1])
    largura = x1 - x0
    linhas_azuis = azul.sum(axis=1) > largura * 0.25
    achadas = []
    for y0, y1 in grupos(linhas_azuis):
        altura = y1 - y0
        if not 8 <= altura <= 40:
            continue
        xs = np.where(azul[y0:y1].any(axis=0))[0]
        if xs.max() < largura * 0.93:  # a barra sempre encosta no fim da coluna
            continue
        # logo abaixo da barra há um traço preto sublinhando o título inteiro
        sublinhado = escuro[y1: y1 + 10].mean(axis=1)
        if sublinhado.size == 0 or sublinhado.max() < 0.85:
            continue
        # o título (com o til de "QUESTÃO") fica um pouco acima da barra
        achadas.append((topo + y0 - int(altura * 0.9), topo + y1))
    return achadas


# ------------------------------------------------------------- recortes
def aparar(img: np.ndarray) -> np.ndarray | None:
    """Remove margens brancas e a régua preta que fecha a coluna."""
    while True:
        tinta = mascara_tinta(img)
        linhas = np.where(tinta.any(axis=1))[0]
        if len(linhas) == 0:
            return None
        cols = np.where(tinta.any(axis=0))[0]
        img = img[linhas.min(): linhas.max() + 1, cols.min(): cols.max() + 1]
        # régua de fim de coluna: última "linha" é um traço fino e largo
        escuro = mascara_escura(img)
        blocos = grupos(escuro.any(axis=1))
        y0, y1 = blocos[-1] if blocos else (0, 0)
        if blocos and (y1 - y0) <= 8 and escuro[y0:y1].any(axis=0).mean() > 0.9:
            if y0 <= 3:
                return None
            img = img[: y0 - 3]  # 3 px a mais para levar a borda suavizada do traço
            continue
        return img


def empilhar(pedacos: list[np.ndarray]) -> Image.Image:
    """Junta os pedaços de uma questão, um embaixo do outro, com borda branca."""
    largura = max(p.shape[1] for p in pedacos) + 2 * MARGEM
    altura = sum(p.shape[0] for p in pedacos) + MARGEM * (len(pedacos) + 1)
    tela = np.full((altura, largura, 3), 255, dtype=np.uint8)
    y = MARGEM
    for p in pedacos:
        tela[y: y + p.shape[0], MARGEM: MARGEM + p.shape[1]] = p
        y += p.shape[0] + MARGEM
    return Image.fromarray(tela)


def ler_numero(titulo: np.ndarray) -> int | None:
    """OCR do título 'QUESTÃO NN' (só a parte à esquerda da barra azul)."""
    azul = np.where(mascara_azul(titulo).any(axis=0))[0]
    if len(azul):
        titulo = titulo[:, : max(azul.min() - 4, 1)]
    img = Image.fromarray(titulo).convert("L")
    img = img.resize((img.width * 2, img.height * 2), Image.LANCZOS)
    img = Image.fromarray(np.pad(np.array(img), 20, constant_values=255))
    texto = pytesseract.image_to_string(img, config="--psm 7")
    numeros = re.findall(r"\d+", texto.replace("O", "0") if "QUEST" not in texto.upper() else texto)
    return int(numeros[-1]) if numeros else None


# ---------------------------------------------------------------- principal
def recortar_questoes(paginas: Path = PAGINAS, saida: Path = SAIDA) -> list[Path]:
    saida.mkdir(parents=True, exist_ok=True)
    for antigo in saida.glob("*.png"):
        antigo.unlink()

    questoes = []  # cada item: {"pagina", "titulo", "pedacos"}
    for arquivo in sorted(paginas.glob("pagina_*.png")):
        img = np.array(Image.open(arquivo).convert("RGB"))
        topo, base = area_util(img)
        cols = colunas(img, topo, base)
        aberta = None  # questão que ainda pode continuar na próxima coluna
        for x0, x1 in cols:
            barras = barras_de_titulo(img, x0, x1, topo, base)
            inicios = [b[0] for b in barras]
            # trecho antes do primeiro título = continuação da questão anterior
            fim_continuacao = inicios[0] if inicios else base
            if aberta is not None:
                aberta["pedacos"].append(img[topo:fim_continuacao, x0:x1])
            for i, (y0, y_barra) in enumerate(barras):
                y1 = inicios[i + 1] if i + 1 < len(inicios) else base
                aberta = {
                    "pagina": arquivo.stem,
                    "titulo": img[y0: y_barra + 6, x0:x1],
                    "pedacos": [img[y0:y1, x0:x1]],
                }
                questoes.append(aberta)
        # as questões do ENEM não passam de uma página para a outra

    arquivos, vistos, anterior = [], {}, 0
    for q in questoes:
        numero = ler_numero(q["titulo"])
        if numero is None or not 1 <= numero <= 180:
            numero = anterior + 1  # se o OCR falhar, segue a sequência
            print(f"  aviso: número não lido em {q['pagina']}, usando {numero}")
        anterior = numero
        vistos[numero] = vistos.get(numero, 0) + 1
        nome = f"questao_{numero:02d}"
        # as questões 01 a 05 aparecem duas vezes: primeiro inglês, depois espanhol
        if numero <= 5:
            nome += "_ingles" if vistos[numero] == 1 else "_espanhol"
        elif vistos[numero] > 1:
            nome += f"_{vistos[numero]}"
        pedacos = [p for p in (aparar(p) for p in q["pedacos"]) if p is not None]
        destino = saida / f"{nome}.png"
        imagem = empilhar(pedacos)
        imagem.save(destino, optimize=True)
        arquivos.append(destino)
        print(f"{destino.name}  ({q['pagina']}, {len(pedacos)} parte(s), {imagem.width}x{imagem.height})")
    print(f"\n{len(arquivos)} questões recortadas em {saida}")
    return arquivos


if __name__ == "__main__":
    recortar_questoes()
