"""
Etapa 1 - Converte cada página do PDF da prova em uma imagem PNG.

Uso:
    python codigo/pdf_para_imagens.py
"""
from pathlib import Path

import pypdfium2 as pdfium

RAIZ = Path(__file__).resolve().parent.parent
PDF = RAIZ / "prova" / "enem_2023_dia1_caderno1_azul.pdf"
SAIDA = RAIZ / "paginas"
DPI = 200  # resolução das imagens geradas


def pdf_para_imagens(pdf: Path = PDF, saida: Path = SAIDA, dpi: int = DPI) -> list[Path]:
    saida.mkdir(parents=True, exist_ok=True)
    documento = pdfium.PdfDocument(str(pdf))
    arquivos = []
    for i in range(len(documento)):
        # o PDF usa 72 pontos por polegada, então a escala é dpi / 72
        imagem = documento[i].render(scale=dpi / 72).to_pil().convert("RGB")
        destino = saida / f"pagina_{i + 1:02d}.png"
        imagem.save(destino, optimize=True)
        arquivos.append(destino)
        print(f"página {i + 1:02d} -> {destino.name} ({imagem.width}x{imagem.height})")
    return arquivos


if __name__ == "__main__":
    pdf_para_imagens()
