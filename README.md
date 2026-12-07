# Recorte de questões de prova com tratamento de imagens

Trabalho: escolher uma prova em PDF, transformar o PDF em imagens e recortar
as imagens de modo que cada imagem contenha **uma única questão**, com o nome
correto.

**Prova escolhida:** ENEM 2023 – 1º dia – Caderno 1 (Azul) – Linguagens,
Ciências Humanas e Redação. Fonte oficial: [INEP](https://download.inep.gov.br/enem/provas_e_gabaritos/2023_PV_impresso_D1_CD1.pdf).

## Estrutura do repositório

| Pasta | Conteúdo |
| --- | --- |
| `prova/` | PDF original da prova |
| `paginas/` | 32 imagens, uma por página do PDF (`pagina_01.png` … `pagina_32.png`) |
| `questoes/` | 95 imagens, uma por questão |
| `codigo/` | Códigos em Python |

### Nome das imagens das questões

- `questao_06.png` … `questao_90.png` – questões 6 a 90.
- `questao_01_ingles.png` … `questao_05_ingles.png` – questões 1 a 5 da opção inglês.
- `questao_01_espanhol.png` … `questao_05_espanhol.png` – questões 1 a 5 da opção espanhol.

## Como funciona

### 1. `codigo/pdf_para_imagens.py` – PDF → imagens

Renderiza cada página do PDF em PNG a 200 DPI com a biblioteca `pypdfium2`.

### 2. `codigo/recortar_questoes.py` – imagens → uma questão por imagem

O recorte usa apenas a imagem da página (NumPy + Pillow), sem ler o texto do PDF:

1. **Limiarização** – cria máscaras de pixels escuros (texto e linhas) e de
   pixels azuis.
2. **Projeções** – somando a máscara escura por linha e por coluna, encontra a
   régua do cabeçalho, a régua do rodapé e a linha vertical que separa as duas
   colunas (se ela não existe, a página é tratada como coluna única).
3. **Segmentação por cor** – no ENEM, todo título `QUESTÃO NN` é seguido de uma
   barra azul que vai até o fim da coluna e de um sublinhado preto. Cada barra
   encontrada marca o início de uma questão.
4. **Recorte** – a questão vai da sua barra até a barra seguinte. Quando a
   coluna termina antes, a questão continua na coluna da direita e os pedaços
   são empilhados em uma única imagem.
5. **Acabamento** – remove as margens brancas e a régua de fim de coluna e
   acrescenta uma pequena borda branca.
6. **OCR do título** – o Tesseract lê apenas o título recortado para descobrir
   o número da questão e nomear o arquivo. Como os números 1 a 5 aparecem duas
   vezes, a primeira ocorrência recebe `_ingles` e a segunda `_espanhol`.

## Como executar

Requisitos: Python 3.10+ e o [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) instalado.

```bash
pip install -r requirements.txt
python codigo/pdf_para_imagens.py
python codigo/recortar_questoes.py
```
