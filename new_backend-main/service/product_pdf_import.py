import csv
import io
import ipaddress
import logging
import re
import socket
import unicodedata
from decimal import Decimal, InvalidOperation
from threading import Lock, Thread
from urllib.parse import urljoin, urlsplit

import cloudinary.uploader
import requests
from pypdf import PdfReader

from service.product_image_curation import (
    build_cleaned_query,
    inspect_product_image,
    rank_image_candidates,
)


MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_IMAGE_REDIRECTS = 5
PRODUCT_CATALOG_PARSER_VERSION = 3
UNSPLASH_SEARCH_URL = "https://api.unsplash.com/search/photos"
UNSPLASH_API_HOST = "api.unsplash.com"
_PDFIUM_LOCK = Lock()
_LOGGER = logging.getLogger(__name__)
MAX_QUANTIDADE_ESTOQUE = Decimal("2147483647")


class PdfOcrUnavailableError(RuntimeError):
    pass


class QuantidadeExcessivaPdfError(ValueError):
    pass


_CAMPOS_POR_ROTULO = {
    "nome": "nome",
    "name": "nome",
    "produto": "nome",
    "nome do produto": "nome",
    "designacao": "nome",
    "artigo": "nome",
    "preco": "preco",
    "price": "preco",
    "valor": "preco",
    "preco unitario": "preco",
    "valor unitario": "preco",
    "quantidade": "quantidade",
    "qtd": "quantidade",
    "qtde": "quantidade",
    "qty": "quantidade",
    "unidades": "quantidade",
    "stock": "quantidade",
    "estoque": "quantidade",
    "categoria": "categoria",
    "category": "categoria",
    "tipo": "categoria",
    "tipo de produto": "categoria",
    "descricao": "descricao",
    "description": "descricao",
    "detalhe": "detalhes",
    "detalhes": "detalhes",
    "observacao": "detalhes",
    "observacoes": "detalhes",
    "marca": "detalhes",
    "cor": "detalhes",
    "tamanho": "detalhes",
    "modelo": "detalhes",
    "fabricante": "detalhes",
    "referencia": "detalhes",
    "codigo": "detalhes",
    "sku": "detalhes",
}

_CATEGORIAS_POR_PALAVRAS = (
    ("Eletrónica", ("telemovel", "celular", "smartphone", "telefone", "computador", "laptop", "notebook", "tablet", "televisao", "carregador", "fone", "auricular", "teclado", "rato")),
    ("Moda e acessórios", ("camisa", "camisola", "calca", "vestido", "saia", "sapato", "tenis", "sandalia", "bolsa", "carteira", "cinto", "roupa", "casaco", "blusa")),
    ("Beleza e cuidados pessoais", ("creme", "perfume", "shampoo", "champu", "sabonete", "maquilhagem", "maquiagem", "batom", "cosmetico")),
    ("Casa e cozinha", ("mesa", "cadeira", "cama", "sofa", "colchao", "panela", "prato", "copo", "cozinha", "detergente", "vassoura")),
    ("Alimentação e bebidas", ("arroz", "farinha", "oleo", "massa", "acucar", "leite", "agua", "sumo", "suco", "refrigerante", "carne", "peixe")),
    ("Desporto e lazer", ("bola", "bicicleta", "halter", "futebol", "ginastica", "treino", "brinquedo", "jogo")),
    ("Farmácia e saúde", ("comprimido", "comprimidos", "medicamento", "medicamentos", "farmaceutico", "ibuprofeno", "paracetamol", "amoxicilina", "azitromicina", "xarope", "capsula", "pomada", "analgesico")),
)


def _normalizar_texto(valor):
    sem_acentos = "".join(
        caractere
        for caractere in unicodedata.normalize("NFKD", str(valor))
        if not unicodedata.combining(caractere)
    )
    return " ".join(sem_acentos.casefold().split())


def _normalizar_texto_com_posicoes(valor):
    return "".join(
        parte.lower()
        for caractere in valor
        for parte in unicodedata.normalize("NFKD", caractere)
        if not unicodedata.combining(parte)
    )


def _campo_por_rotulo(rotulo):
    chave = re.sub(r"\s*\([^)]*\)\s*", "", _normalizar_texto(rotulo)).strip(" :.-")
    if chave in _CAMPOS_POR_ROTULO:
        return _CAMPOS_POR_ROTULO[chave]
    if chave.startswith(("preco ", "valor ")):
        return "preco"
    if chave.startswith(("quantidade ", "qtd ", "qtde ", "qty ")):
        return "quantidade"
    if chave.startswith(("categoria ", "tipo ")):
        return "categoria"
    if chave.startswith(("descricao ", "description ")):
        return "descricao"
    if chave.startswith(("detalhe ", "observacao ")):
        return "detalhes"
    return None


def _categorizar_por_nome(nome):
    nome_normalizado = _normalizar_texto(nome)
    if re.search(
        r"(?<!\w)\d+(?:[.,]\d+)?(?:mg|mcg|ml|iu)(?!\w)",
        nome_normalizado,
    ):
        return "Farmácia e saúde"
    for categoria, palavras in _CATEGORIAS_POR_PALAVRAS:
        if any(
            re.search(
                rf"(?<!\w){re.escape(_normalizar_texto(palavra))}(?!\w)",
                nome_normalizado,
            )
            for palavra in palavras
        ):
            return categoria
    return "Geral"


def _dividir_linha_tabela(linha):
    delimitador = next((valor for valor in ("\t", "|", ";") if valor in linha), None)
    if delimitador is None:
        return None
    return next(csv.reader([linha], delimiter=delimitador, skipinitialspace=True))


def _normalizar_preco(valor):
    numero = re.sub(r"[^\d,.\-]", "", valor)
    if not numero:
        raise ValueError("O preço está vazio.")

    if "," in numero and "." in numero:
        separador_decimal = "," if numero.rfind(",") > numero.rfind(".") else "."
        separador_milhar = "." if separador_decimal == "," else ","
        numero = numero.replace(separador_milhar, "")
        numero = numero.replace(separador_decimal, ".")
    elif "," in numero:
        partes = numero.split(",")
        numero = "".join(partes[:-1]) + ("." + partes[-1] if len(partes[-1]) in (1, 2) else partes[-1])
    elif numero.count(".") > 1:
        partes = numero.split(".")
        numero = "".join(partes[:-1]) + ("." + partes[-1] if len(partes[-1]) in (1, 2) else partes[-1])
    elif "." in numero and len(numero.rsplit(".", 1)[1]) == 3:
        numero = numero.replace(".", "")

    try:
        preco = Decimal(numero)
    except InvalidOperation:
        raise ValueError("O preço não é válido.") from None
    if not preco.is_finite() or preco <= 0 or preco > Decimal("1000000000000"):
        raise ValueError("O preço deve ser maior que zero.")
    return format(preco, "f")


def extract_pdf_pages(pdf_bytes):
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes), strict=False)
    except Exception as error:
        raise ValueError("Não foi possível abrir o PDF enviado.") from error
    if reader.is_encrypted:
        raise ValueError("O PDF está protegido por palavra-passe.")
    if not reader.pages:
        raise ValueError("O PDF não contém páginas.")
    paginas = [
        pagina.extract_text(extraction_mode="layout") or ""
        for pagina in reader.pages
    ]
    paginas_a_ocr = [
        indice for indice, texto in enumerate(paginas) if not texto.strip()
    ]
    if sum(len(re.sub(r"\s", "", texto)) for texto in paginas) <= 40:
        paginas_a_ocr = list(range(len(paginas)))
    if paginas_a_ocr:
        _ocr_pdf_pages(pdf_bytes, paginas, paginas_a_ocr)
    if not any(texto.strip() for texto in paginas):
        raise ValueError(
            "Não consegui ler texto no PDF. Verifique a qualidade do ficheiro e tente novamente."
        )
    return paginas


def _ocr_pdf_pages(pdf_bytes, paginas, indices):
    try:
        import pypdfium2
        import pytesseract
    except ImportError as error:
        raise PdfOcrUnavailableError(
            "A leitura de PDFs digitalizados não está configurada no servidor."
        ) from error

    with _PDFIUM_LOCK:
        documento = pypdfium2.PdfDocument(pdf_bytes)
        try:
            for indice in indices:
                pagina = documento[indice]
                bitmap = None
                imagem = None
                try:
                    bitmap = pagina.render(scale=2.6)
                    imagem = bitmap.to_pil()
                    paginas[indice] = pytesseract.image_to_string(
                        imagem,
                        lang="por+eng",
                        config="--psm 6 -c preserve_interword_spaces=1",
                    )
                except pytesseract.TesseractNotFoundError as error:
                    raise PdfOcrUnavailableError(
                        "O motor de leitura de PDFs digitalizados não está instalado no servidor."
                    ) from error
                except pytesseract.TesseractError as error:
                    raise ValueError(
                        "Não foi possível reconhecer o texto de uma página do PDF."
                    ) from error
                finally:
                    if imagem is not None:
                        imagem.close()
                    if bitmap is not None:
                        bitmap.close()
                    pagina.close()
        finally:
            documento.close()


def _valor_de_quantidade(valor):
    if valor is None or valor == "":
        return None
    texto = str(valor).strip()
    numero = re.sub(r"[^\d,.\-]", "", texto)
    if not numero:
        return None
    if "," in numero and "." in numero:
        separador_decimal = "," if numero.rfind(",") > numero.rfind(".") else "."
        separador_milhar = "." if separador_decimal == "," else ","
        numero = numero.replace(separador_milhar, "").replace(separador_decimal, ".")
    elif "," in numero:
        partes = numero.split(",")
        numero = "".join(partes[:-1]) + ("." + partes[-1] if len(partes[-1]) <= 2 else partes[-1])
    elif numero.count(".") > 1:
        partes = numero.split(".")
        numero = "".join(partes[:-1]) + ("." + partes[-1] if len(partes[-1]) <= 2 else partes[-1])
    elif "." in numero and len(numero.rsplit(".", 1)[1]) == 3:
        numero = numero.replace(".", "")
    try:
        quantidade = Decimal(numero)
    except InvalidOperation:
        raise ValueError("A quantidade indicada no PDF não é válida.") from None
    if not quantidade.is_finite() or quantidade < 0 or quantidade != quantidade.to_integral_value():
        raise ValueError("A quantidade de cada produto deve ser um número inteiro.")
    if quantidade > MAX_QUANTIDADE_ESTOQUE:
        raise QuantidadeExcessivaPdfError("A quantidade indicada no PDF é demasiado grande.")
    return int(quantidade)


def _formatar_precos(preco_original, preco_com_iva=None):
    valor_original = _normalizar_preco(str(preco_original))
    valor_final = _normalizar_preco(str(preco_com_iva)) if preco_com_iva else valor_original
    return valor_original, valor_final


def _criar_produto(campos):
    nome = str(campos.get("nome") or "").strip()
    preco_pdf = str(campos.get("preco") or "").strip()
    if not nome:
        return None
    if not preco_pdf:
        raise ValueError(f"Não consegui identificar o preço do produto «{nome}» no PDF.")

    preco_original, preco_final = _formatar_precos(
        preco_pdf,
        campos.get("preco_com_iva"),
    )
    categoria = str(campos.get("categoria") or "").strip() or _categorizar_por_nome(nome)
    descricao_origem = str(campos.get("descricao") or "").strip()
    descricao = re.split(r"(?<=[.!?])\s+", descricao_origem, maxsplit=1)[0] if descricao_origem else f"{nome}."
    return {
        "nome": nome,
        "descricao": descricao,
        "tipo": categoria,
        "preco_original": preco_original,
        "preco": preco_final,
        "quantidade_estoque": _valor_de_quantidade(campos.get("quantidade")),
        "detalhes": str(campos.get("detalhes") or "").strip(),
    }


def _campos_da_linha(celulas, cabecalho):
    campos = {}
    detalhes_adicionais = []
    for indice, campo in enumerate(cabecalho):
        valor = celulas[indice].strip() if indice < len(celulas) else ""
        if campo:
            if campo == "detalhes" and valor:
                anterior = campos.get("detalhes", "")
                campos["detalhes"] = " · ".join(filter(None, (anterior, valor)))
            else:
                campos.setdefault(campo, valor)
        elif valor:
            detalhes_adicionais.append(valor)
    if detalhes_adicionais:
        anterior = campos.get("detalhes", "")
        campos["detalhes"] = " · ".join(filter(None, (anterior, *detalhes_adicionais)))
    return campos


def _cabecalho_delimitado(celulas):
    campos = [_campo_por_rotulo(celula) for celula in celulas]
    if "nome" in campos and "preco" in campos:
        return campos
    return None


def _linha_total(nome):
    return _normalizar_texto(nome) in {
        "total",
        "subtotal",
        "total geral",
        "observacao",
        "observacoes",
    }


def _extrair_tabelas_delimitadas(pagina):
    linhas = pagina.splitlines()
    produtos = []
    indice = 0
    while indice < len(linhas):
        celulas_cabecalho = _dividir_linha_tabela(linhas[indice])
        cabecalho = _cabecalho_delimitado(celulas_cabecalho) if celulas_cabecalho else None
        if not cabecalho:
            indice += 1
            continue

        linha = indice + 1
        while linha < len(linhas):
            texto = linhas[linha].strip()
            if not texto:
                linha += 1
                continue
            celulas = _dividir_linha_tabela(texto)
            if celulas is None:
                break
            novo_cabecalho = _cabecalho_delimitado(celulas)
            if novo_cabecalho:
                break
            if len(celulas) != len(cabecalho):
                break
            campos = _campos_da_linha(celulas, cabecalho)
            if _linha_total(campos.get("nome", "")):
                linha += 1
                continue
            produto = _criar_produto(campos)
            if produto:
                produtos.append(produto)
            linha += 1
        indice = max(linha, indice + 1)
    return produtos


def _cabecalho_de_largura_fixa(linha):
    normalizado = _normalizar_texto_com_posicoes(linha)
    aliases = sorted(_CAMPOS_POR_ROTULO, key=len, reverse=True)
    encontrados = []
    for alias in aliases:
        padrao = re.compile(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])")
        for ocorrencia in padrao.finditer(normalizado):
            if any(
                ocorrencia.start() < fim and ocorrencia.end() > inicio
                for inicio, fim, _campo in encontrados
            ):
                continue
            prefixo = normalizado[max(0, ocorrencia.start() - 24):ocorrencia.start()].strip()
            campo = _CAMPOS_POR_ROTULO[alias]
            if alias == "produto" and prefixo.endswith(("categoria do", "tipo de")):
                continue
            if any(item[2] == campo for item in encontrados):
                continue
            encontrados.append((ocorrencia.start(), ocorrencia.end(), campo))
    encontrados.sort(key=lambda item: item[0])
    campos = [item[2] for item in encontrados]
    if "nome" in campos and "preco" in campos:
        return encontrados
    return None


def _colunas_catalogo_com_referencia(linha):
    normalizado = _normalizar_texto_com_posicoes(linha)
    nome = re.search(r"(?<![a-z0-9])nome do produto(?![a-z0-9])", normalizado)
    referencia = re.search(r"(?<![a-z0-9])nova referencia(?![a-z0-9])", normalizado)
    precos = list(re.finditer(r"(?<![a-z0-9])preco(?![a-z0-9])", normalizado))
    quantidades = list(re.finditer(r"(?<![a-z0-9])quantidade(?![a-z0-9])", normalizado))
    if not nome or not referencia or len(precos) < 2:
        return None

    quantidade = next(
        (item for item in quantidades if item.start() > precos[1].start()),
        None,
    )
    if not quantidade:
        return None
    preco_seguinte = next(
        (item for item in precos[2:] if item.start() > quantidade.start()),
        None,
    )
    return {
        "referencia": referencia.start(),
        "preco": precos[0].start(),
        "preco_iva": precos[1].start(),
        "quantidade": quantidade.start(),
        "fim_quantidade": preco_seguinte.start() if preco_seguinte else None,
    }


def _extrair_tabelas_catalogo_com_referencia(pagina):
    linhas = pagina.splitlines()
    produtos = []
    produto_anterior = None
    for indice, cabecalho in enumerate(linhas):
        colunas = _colunas_catalogo_com_referencia(cabecalho)
        if not colunas:
            continue

        for linha in linhas[indice + 1:]:
            if _colunas_catalogo_com_referencia(linha):
                break
            if _normalizar_texto(linha).startswith(
                "para mais quantidades contacte"
            ):
                break

            referencia = linha[
                colunas["referencia"]:colunas["preco"]
            ].strip()
            codigo = re.search(
                r"(?<![A-Z0-9])[A-Z]{1,6}\d{2,}(?![A-Z0-9])",
                referencia,
                re.IGNORECASE,
            )
            if not codigo:
                continuacao = linha[:colunas["referencia"]].strip()
                if (
                    produto_anterior
                    and continuacao
                    and re.search(r"(?:\b(?:de|do|da|dos|das|em|com|para|e)|\+)$",
                                  produto_anterior["nome"], re.IGNORECASE)
                ):
                    produto_anterior["nome"] = f"{produto_anterior['nome']} {continuacao}"
                    produto_anterior["descricao"] = f"{produto_anterior['nome']}."
                    produto_anterior["tipo"] = _categorizar_por_nome(produto_anterior["nome"])
                continue

            nome = linha[:colunas["referencia"]].strip()
            if not nome:
                continue
            dados_produto = linha[
                linha.find(codigo.group()) + len(codigo.group()):
            ]
            correspondencias_precos = list(
                re.finditer(r"(?<![\d.,])\d[\d.,]*", dados_produto)
            )
            if not correspondencias_precos:
                raise ValueError(
                    f"Não consegui identificar o preço do produto «{nome}» no PDF."
                )
            correspondencia_quantidade = re.search(
                r"(?<![\d.,])(\d[\d.,]*)\s*[A-Za-zÀ-ÿ]+",
                dados_produto[correspondencias_precos[0].end():],
            )
            quantidade = (
                correspondencia_quantidade.group(1)
                if correspondencia_quantidade
                else None
            )
            inicio_quantidade = (
                correspondencias_precos[0].end() + correspondencia_quantidade.start()
                if correspondencia_quantidade
                else None
            )
            correspondencia_preco_com_iva = next(
                (
                    correspondencia
                    for correspondencia in correspondencias_precos[1:]
                    if inicio_quantidade is None or correspondencia.start() < inicio_quantidade
                ),
                None,
            )
            produto_anterior = _criar_produto({
                "nome": nome,
                "preco": correspondencias_precos[0].group(),
                "preco_com_iva": (
                    correspondencia_preco_com_iva.group()
                    if correspondencia_preco_com_iva
                    else None
                ),
                "quantidade": quantidade,
                "detalhes": f"Referência: {codigo.group().upper()}",
            })
            if produto_anterior:
                produtos.append(produto_anterior)
    return produtos


def _extrair_tabelas_largura_fixa(pagina):
    linhas = pagina.splitlines()
    produtos = []
    indice = 0
    while indice < len(linhas):
        colunas = _cabecalho_de_largura_fixa(linhas[indice])
        if not colunas:
            indice += 1
            continue

        linha = indice + 1
        while linha < len(linhas):
            texto = linhas[linha]
            if not texto.strip() or set(texto.strip()) <= {"-", "_", "=", "─"}:
                linha += 1
                continue
            if _cabecalho_de_largura_fixa(texto):
                break
            celulas = []
            for posicao, coluna in enumerate(colunas):
                fim = colunas[posicao + 1][0] if posicao + 1 < len(colunas) else len(texto)
                celulas.append(texto[coluna[0]:fim].strip())
            campos = _campos_da_linha(celulas, [coluna[2] for coluna in colunas])
            if _linha_total(campos.get("nome", "")):
                linha += 1
                continue
            produto = _criar_produto(campos)
            if produto:
                produtos.append(produto)
            linha += 1
        indice = max(linha, indice + 1)
    return produtos


def _analisar_linha_com_valores(linha, tem_coluna_taxa):
    linha = linha.translate(str.maketrans({"（": "(", "）": ")", "，": ","}))
    tokens = linha.replace("|", " ").replace("_", " ").split()
    if not tokens:
        return {"nome": "", "preco": None, "quantidade": None}

    quantidade = None
    if len(tokens) > 2 and re.fullmatch(r"\d{1,4}(?:[.,]\d)?", tokens[0]):
        quantidade = _valor_de_quantidade(tokens.pop(0))

    tokens_combinados = []
    indice = 0
    while indice < len(tokens):
        if (
            indice + 1 < len(tokens)
            and re.fullmatch(r"\d{1,3}", tokens[indice])
            and re.fullmatch(r"\d{3}(?:[.,]\d{1,2})?", tokens[indice + 1])
        ):
            tokens_combinados.append(tokens[indice] + tokens[indice + 1])
            indice += 2
        else:
            tokens_combinados.append(tokens[indice])
            indice += 1
    tokens = tokens_combinados

    valores = []
    indice = len(tokens) - 1
    while indice >= 0 and len(valores) < 5:
        token = tokens[indice]
        if token.upper() in {"KZ", "AOA"} or token.endswith("%"):
            indice -= 1
            continue
        if not re.fullmatch(r"\d[\d.,]*[IlOo|]?", token):
            break
        try:
            valor = Decimal(_normalizar_preco(token))
        except ValueError:
            break
        valores.insert(0, (valor, indice))
        indice -= 1

    if (
        tem_coluna_taxa
        and len(valores) >= 3
        and valores[-1][0] in {Decimal("0"), Decimal("5"), Decimal("7"), Decimal("14")}
    ):
        valores.pop()

    if not valores:
        return {
            "nome": " ".join(tokens).replace("(", " ").replace(")", " ").strip(),
            "preco": None,
            "quantidade": quantidade,
        }

    par_escolhido = None
    for inicio in range(len(valores) - 1):
        for fim in range(inicio + 1, len(valores)):
            unitario, total = valores[inicio][0], valores[fim][0]
            if unitario <= 0 or total <= 0:
                continue
            if quantidade is not None:
                quantidade_estimada = quantidade
            else:
                quantidade_estimada = int(total / unitario + Decimal("0.5"))
                if quantidade_estimada > MAX_QUANTIDADE_ESTOQUE:
                    continue
            diferenca = abs(quantidade_estimada * unitario - total)
            if diferenca <= max(Decimal("1"), total * Decimal("0.01")):
                par_escolhido = (inicio, fim)

    if par_escolhido:
        posicao_preco = valores[par_escolhido[0]][1]
        preco = valores[par_escolhido[0]][0]
        total = valores[par_escolhido[1]][0]
        if quantidade is None and preco > 0:
            estimada = int(total / preco + Decimal("0.5"))
            if (
                estimada <= MAX_QUANTIDADE_ESTOQUE
                and abs(estimada * preco - total) <= max(Decimal("1"), total * Decimal("0.01"))
            ):
                quantidade = estimada
    else:
        posicao_preco = valores[-1][1]
        preco = valores[-1][0]

    nome = " ".join(tokens[:posicao_preco]).replace("(", " ").replace(")", " ")
    nome = re.sub(r"\s+", " ", nome).strip()
    return {
        "nome": nome,
        "preco": format(preco, "f"),
        "quantidade": quantidade,
    }


def _linha_de_rodape_tabela(linha):
    return bool(re.match(
        r"^(?:total|sub\s*total|resumo|iva\b|descontos?\b|pagamento\b|"
        r"m[eé]todo\b|observa[cç][aã]o\b|assinatura\b|processado\b|tpa\b)",
        _normalizar_texto(linha),
    ))


def _extrair_tabelas_com_linhas_partidas(pagina):
    linhas = pagina.splitlines()
    produtos = []
    indice = 0
    while indice < len(linhas):
        celulas_cabecalho = _dividir_linha_tabela(linhas[indice])
        cabecalho = _cabecalho_delimitado(celulas_cabecalho) if celulas_cabecalho else None
        colunas = None if cabecalho else _cabecalho_de_largura_fixa(linhas[indice])
        if not cabecalho and not colunas:
            indice += 1
            continue

        tem_coluna_taxa = bool(re.search(r"\b(?:tx|taxa|iva)\b", linhas[indice], re.IGNORECASE))
        nomes_pendentes = []
        linha = indice + 1
        while linha < len(linhas):
            texto = linhas[linha].strip()
            if not texto:
                linha += 1
                continue
            if _cabecalho_delimitado(_dividir_linha_tabela(texto) or []) or _cabecalho_de_largura_fixa(texto):
                break
            if _linha_de_rodape_tabela(texto):
                if nomes_pendentes:
                    raise ValueError(
                        f"Não consegui identificar o preço do produto «{' '.join(nomes_pendentes)}» no PDF."
                    )
                break
            if set(texto) <= {"-", "_", "=", "─"}:
                linha += 1
                continue

            if cabecalho:
                celulas = _dividir_linha_tabela(texto) or []
                campos = _campos_da_linha(celulas, cabecalho)
            else:
                celulas = []
                for posicao, coluna in enumerate(colunas):
                    fim = colunas[posicao + 1][0] if posicao + 1 < len(colunas) else len(linhas[linha])
                    celulas.append(linhas[linha][coluna[0]:fim].strip())
                campos = _campos_da_linha(celulas, [coluna[2] for coluna in colunas])

            analisado = _analisar_linha_com_valores(texto, tem_coluna_taxa)
            nome = str(campos.get("nome") or analisado["nome"] or "").strip()
            preco = str(analisado["preco"] or campos.get("preco") or "").strip()
            quantidade = campos.get("quantidade")
            if quantidade is None or quantidade == "":
                quantidade = analisado["quantidade"]
            else:
                try:
                    _valor_de_quantidade(quantidade)
                except QuantidadeExcessivaPdfError:
                    if analisado["quantidade"] is None:
                        raise
                    quantidade = analisado["quantidade"]

            if preco:
                if nome:
                    nome = " ".join((*nomes_pendentes, nome))
                elif nomes_pendentes:
                    nome = " ".join(nomes_pendentes)
                if nome:
                    produto = _criar_produto({
                        "nome": nome,
                        "preco": preco,
                        "quantidade": quantidade,
                        "categoria": campos.get("categoria"),
                        "descricao": campos.get("descricao"),
                        "detalhes": campos.get("detalhes"),
                    })
                    if produto:
                        produtos.append(produto)
                nomes_pendentes = []
            elif nome:
                nomes_pendentes.append(nome)
            linha += 1
        if nomes_pendentes:
            raise ValueError(
                f"Não consegui identificar o preço do produto «{' '.join(nomes_pendentes)}» no PDF."
            )
        indice = max(linha, indice + 1)
    return produtos


def _rotulos_na_linha(linha):
    partes = _dividir_linha_tabela(linha) or [linha]
    encontrados = []
    for parte in partes:
        correspondencia = re.match(r"^\s*([^:：]{1,60})\s*[:：]\s*(.*?)\s*$", parte)
        if correspondencia:
            campo = _campo_por_rotulo(correspondencia.group(1))
            if campo:
                encontrados.append((campo, correspondencia.group(2).strip()))
                continue
        campo = _campo_por_rotulo(parte.strip().rstrip(":："))
        if campo:
            encontrados.append((campo, ""))
    return encontrados


def _extrair_blocos_rotulados(pagina):
    produtos = []
    campos = {}
    campo_pendente = None

    def concluir():
        nonlocal campos
        produto = _criar_produto(campos)
        campos = {}
        return produto

    for linha in pagina.splitlines() + [""]:
        texto = linha.strip()
        if not texto:
            if campos.get("preco"):
                produto = concluir()
                if produto:
                    produtos.append(produto)
                campo_pendente = None
            continue

        rotulos = _rotulos_na_linha(texto)
        if rotulos:
            for campo, valor in rotulos:
                if campo == "nome" and campos.get("nome"):
                    produto = concluir()
                    if produto:
                        produtos.append(produto)
                if valor:
                    if campo == "detalhes":
                        anterior = campos.get("detalhes", "")
                        campos["detalhes"] = " · ".join(filter(None, (anterior, valor)))
                    else:
                        campos[campo] = valor
                    campo_pendente = None
                else:
                    campo_pendente = campo
            continue

        if campo_pendente:
            campos[campo_pendente] = texto
            campo_pendente = None
    produto = concluir()
    if produto:
        produtos.append(produto)
    return produtos


def extract_products_from_pages(paginas):
    paginas = list(paginas)
    produtos_catalogo = _extrair_tabelas_catalogo_com_referencia("\n".join(paginas))
    if produtos_catalogo:
        return produtos_catalogo

    produtos = []
    for pagina in paginas:
        try:
            produtos_da_pagina = _extrair_tabelas_delimitadas(pagina)
            if not produtos_da_pagina:
                produtos_da_pagina = _extrair_tabelas_largura_fixa(pagina)
            if not produtos_da_pagina:
                produtos_da_pagina = _extrair_blocos_rotulados(pagina)
        except ValueError as error:
            erro_preco_ausente = "Não consegui identificar o preço do produto" in str(error)
            if not erro_preco_ausente and not isinstance(error, QuantidadeExcessivaPdfError):
                raise
            produtos_da_pagina = _extrair_tabelas_com_linhas_partidas(pagina)
            if not produtos_da_pagina:
                raise error
        produtos.extend(produtos_da_pagina)

    if not produtos:
        raise ValueError(
            "Não encontrei produtos estruturados no PDF. "
            "Inclui cabeçalhos de nome e preço ou campos como «Nome:» e «Preço:»."
        )
    return produtos


def search_unsplash_product_images(access_key, product, limit=10):
    if not isinstance(access_key, str) or not access_key.strip():
        raise ValueError("Configure UNSPLASH_ACCESS_KEY para pesquisar imagens.")
    query = build_cleaned_query(product)
    response = requests.get(
        UNSPLASH_SEARCH_URL,
        headers={"Authorization": f"Client-ID {access_key.strip()}"},
        params={
            "query": query,
            "page": 1,
            "per_page": max(1, min(int(limit), 30)),
            "content_filter": "high",
            "color": "white",
            "orientation": "squarish",
        },
        timeout=(3.05, 8),
    )
    response.raise_for_status()
    payload = response.json()
    photos = payload.get("results", []) if isinstance(payload, dict) else None
    if not isinstance(photos, list):
        raise ValueError("A pesquisa do Unsplash devolveu uma resposta inválida.")

    candidates = []
    for photo in photos:
        if not isinstance(photo, dict):
            continue
        urls = photo.get("urls") if isinstance(photo.get("urls"), dict) else {}
        links = photo.get("links") if isinstance(photo.get("links"), dict) else {}
        user = photo.get("user") if isinstance(photo.get("user"), dict) else {}
        user_links = user.get("links") if isinstance(user.get("links"), dict) else {}
        image_url = urls.get("regular")
        profile_url = user_links.get("html")
        download_location = links.get("download_location")
        if not all(
            isinstance(value, str) and value.startswith("https://")
            for value in (image_url, profile_url, download_location)
        ):
            continue
        if urlsplit(image_url).hostname != "images.unsplash.com":
            continue
        if urlsplit(profile_url).hostname != "unsplash.com":
            continue
        if urlsplit(download_location).hostname != UNSPLASH_API_HOST:
            continue
        profile_url += (
            "&" if "?" in profile_url else "?"
        ) + "utm_source=ancora_ecommerce&utm_medium=referral"
        candidates.append({
            "id": photo.get("id"),
            "url": image_url,
            "preview_url": urls.get("small") or image_url,
            "image_url": image_url,
            "thumbnail_url": urls.get("small"),
            "source_url": profile_url,
            "photo_url": links.get("html"),
            "creator": user.get("name") or user.get("username"),
            "license": "Unsplash",
            "provider": "Unsplash",
            "download_location": download_location,
            "title": photo.get("alt_description") or photo.get("description") or "",
        })
    return candidates


def _validar_url_publica(url):
    partes = urlsplit(url)
    if partes.scheme != "https" or not partes.hostname or partes.username or partes.password:
        raise ValueError("A origem da imagem não é segura.")

    try:
        endereco = ipaddress.ip_address(partes.hostname)
        enderecos = [endereco]
    except ValueError:
        try:
            enderecos = [
                ipaddress.ip_address(resultado[4][0])
                for resultado in socket.getaddrinfo(partes.hostname, 443, type=socket.SOCK_STREAM)
            ]
        except OSError:
            raise ValueError("Não foi possível validar a origem da imagem.") from None
    if not enderecos or any(not endereco.is_global for endereco in enderecos):
        raise ValueError("A origem da imagem não é pública.")


def _download_product_image(image_url):
    url_atual = image_url
    imagem = bytearray()
    for redirecionamentos in range(MAX_IMAGE_REDIRECTS + 1):
        _validar_url_publica(url_atual)
        with requests.get(
            url_atual,
            timeout=(4, 8),
            stream=True,
            allow_redirects=False,
        ) as response:
            if response.is_redirect:
                localizacao = response.headers.get("Location")
                if not localizacao:
                    raise ValueError("A origem da imagem redirecionou sem destino.")
                if redirecionamentos == MAX_IMAGE_REDIRECTS:
                    raise ValueError("A origem da imagem excedeu o limite de redirecionamentos.")
                url_atual = urljoin(url_atual, localizacao)
                continue
            response.raise_for_status()
            if not response.headers.get("Content-Type", "").lower().startswith("image/"):
                raise ValueError("A origem não devolveu uma imagem.")
            try:
                tamanho = int(response.headers.get("Content-Length", "0"))
            except ValueError:
                tamanho = 0
            if tamanho > MAX_IMAGE_BYTES:
                raise ValueError("A imagem encontrada excede o tamanho permitido.")
            for bloco in response.iter_content(chunk_size=64 * 1024):
                imagem.extend(bloco)
                if len(imagem) > MAX_IMAGE_BYTES:
                    raise ValueError("A imagem encontrada excede o tamanho permitido.")
            break
    else:
        raise ValueError("Não foi possível descarregar a imagem encontrada.")
    if not imagem:
        raise ValueError("A imagem encontrada está vazia.")
    return bytes(imagem)


def _upload_product_image_bytes(image_bytes):
    resultado = cloudinary.uploader.upload(
        io.BytesIO(image_bytes),
        folder="usuario/produto",
        resource_type="image",
    )
    secure_url = resultado.get("secure_url")
    public_id = resultado.get("public_id")
    if not isinstance(secure_url, str) or not secure_url.startswith("https://"):
        raise ValueError("Não foi possível confirmar a imagem no Cloudinary.")
    if not isinstance(public_id, str) or not public_id:
        raise ValueError("O Cloudinary não devolveu o identificador da imagem.")
    return {"url": secure_url, "public_id": public_id}


def upload_product_image(image_url, image_bytes=None):
    image_bytes = image_bytes if image_bytes is not None else _download_product_image(image_url)
    return _upload_product_image_bytes(image_bytes)


def curate_remote_product_image(candidate, product):
    candidate_urls = []
    for url in (
        candidate.get("image_url") or candidate.get("url"),
        candidate.get("thumbnail_url") or candidate.get("preview_url"),
    ):
        if isinstance(url, str) and url.startswith("https://") and url not in candidate_urls:
            candidate_urls.append(url)
    for index, image_url in enumerate(candidate_urls):
        try:
            image_bytes = _download_product_image(image_url)
        except Exception:
            continue
        metadata = {
            "title": candidate.get("title"),
            "source": candidate.get("provider"),
            "source_url": candidate.get("source_url"),
            "image_url": image_url,
            "creator": candidate.get("creator"),
        }
        curation, _ = inspect_product_image(image_bytes, product, metadata)
        if curation["rejection_reason"] is None:
            curation["image_url"] = image_url
            return {**candidate, "curadoria_imagem": curation}
        if index == 0:
            break
    return None


class ProductImageCurationError(ValueError):
    def __init__(self, curation_result):
        self.curation_result = curation_result
        super().__init__(
            curation_result.get("rejection_reason")
            or "Nenhuma imagem passou pela curadoria."
        )


def _send_unsplash_download_event(download_location, access_key):
    try:
        if urlsplit(download_location).hostname != UNSPLASH_API_HOST:
            return
        response = requests.get(
            download_location,
            headers={"Authorization": f"Client-ID {access_key}"},
            timeout=(3.05, 6),
        )
        response.raise_for_status()
    except Exception as error:
        _LOGGER.warning(
            "Não foi possível notificar o Unsplash sobre a utilização da foto (%s).",
            type(error).__name__,
        )


def track_unsplash_download(download_location, access_key):
    if not isinstance(download_location, str) or not access_key:
        return
    Thread(
        target=_send_unsplash_download_event,
        args=(download_location, access_key),
        daemon=True,
        name="unsplash-download-event",
    ).start()


def curate_unsplash_product_images(access_key, product, limit=3):
    candidates = search_unsplash_product_images(access_key, product, limit=10)
    curated = []
    for candidate in rank_image_candidates(candidates, product):
        approved = curate_remote_product_image(candidate, product)
        if approved:
            curated.append(approved)
        if len(curated) >= limit:
            break
    return curated


def find_and_upload_product_image(access_key, product):
    candidates = search_unsplash_product_images(access_key, product, limit=10)
    last_rejection = None
    for candidate in rank_image_candidates(candidates, product)[:3]:
        image_url = candidate["image_url"]
        try:
            image_bytes = _download_product_image(image_url)
        except Exception as error:
            _LOGGER.info(
                "Imagem Unsplash indisponível (%s).",
                type(error).__name__,
            )
            continue
        metadata = {
            "title": candidate.get("title"),
            "source": candidate.get("provider"),
            "source_url": candidate.get("source_url"),
            "image_url": image_url,
            "creator": candidate.get("creator"),
        }
        curation, _ = inspect_product_image(image_bytes, product, metadata)
        if curation["rejection_reason"] is not None:
            last_rejection = curation
            if "instale Tesseract" in curation["rejection_reason"]:
                break
            continue
        curation["image_url"] = image_url
        return {
            **candidate,
            "url": image_url,
            "public_id": None,
            "curadoria_imagem": curation,
        }

    if last_rejection is None:
        last_rejection = {
            "cleaned_query": build_cleaned_query(product),
            "image_url": None,
            "white_background_confirmed": False,
            "confidence_score": 0.0,
            "rejection_reason": (
                "O Unsplash não devolveu uma foto correspondente que pudesse ser "
                "confirmada com fundo branco, enquadramento e nitidez suficientes."
            ),
        }
    raise ProductImageCurationError(last_rejection)
