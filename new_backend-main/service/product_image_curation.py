import io
import re
import unicodedata


PROMOTIONAL_TERMS = {
    "oferta", "promocao", "gratis", "desconto", "compre", "aproveite",
    "imperdivel", "liquidacao", "frete gratis", "leve 2", "sale",
    "discount", "free", "limited offer", "buy now", "best seller",
}
GRAPHIC_TERMS = {
    "infografico", "infographic", "diagrama", "diagram", "fluxograma",
    "screenshot", "printscreen", "captura de ecran", "meme", "banner",
    "tabela periodica", "periodic table", "grafico", "chart", "fluxograma",
}
GENERIC_TERMS = {
    "produto", "artigo", "item", "product", "goods", "mercadoria",
}
STOP_WORDS = {
    "de", "da", "do", "das", "dos", "e", "em", "com", "para", "por",
    "a", "o", "as", "os", "um", "uma", "the", "and", "for", "with",
    "of", "in", "on", "pack", "foto", "imagem", "produto", "product",
    "branco", "white", "background", "fundo", "catalogo", "packshot",
}
TYPO_CORRECTIONS = {
    "celuar": "celular",
    "telemovl": "telemovel",
    "carregadorr": "carregador",
    "fone ouvdo": "fone ouvido",
    "tubo vridro": "tubo vidro",
    "imgaem": "imagem",
    "imagensm": "imagens",
}
MIN_CONFIDENCE = 0.80
MIN_RELEVANCE = 0.50


def _fold(value):
    value = unicodedata.normalize("NFKD", str(value or ""))
    return "".join(ch for ch in value if not unicodedata.combining(ch)).casefold()


def _clean_name(value):
    text = str(value or "")
    text = re.sub(r"\([^)]*\)|\[[^\]]*\]|\{[^}]*\}", " ", text)
    text = re.sub(
        r"\b(?:sku|ref(?:erencia)?|lote|batch|codigo|code)\s*[:#-]?\s*[A-Za-z0-9._/-]+\b",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"(?<!\w)#[A-Za-z0-9._/-]+", " ", text)
    text = re.sub(r"\b\d{5,}\b", " ", text)
    text = re.sub(
        r"\b(?=[A-Za-z0-9._/-]{5,}\b)(?=[A-Za-z0-9._/-]*[A-Za-z])"
        r"(?=[A-Za-z0-9._/-]*\d)[A-Za-z0-9][A-Za-z0-9._/-]*\b",
        " ",
        text,
    )
    text = re.sub(r"\s+", " ", text).strip(" -_,.;:")
    folded = _fold(text)
    for wrong, right in TYPO_CORRECTIONS.items():
        folded = re.sub(r"\b" + re.escape(wrong) + r"\b", right, folded)
    return folded.strip()


def _tokens(value, include_short=False):
    words = re.findall(r"[a-z0-9]+", _fold(value))
    return {
        word for word in words
        if word not in STOP_WORDS and (include_short or len(word) >= 3)
    }


def build_cleaned_query(product):
    name = _clean_name(product.get("nome") or product.get("nome_produto"))
    category = _clean_name(product.get("tipo") or product.get("tipo_produto") or product.get("categoria"))
    context = _clean_name(
        " ".join(str(product.get(key) or "") for key in ("descricao", "descricao_produto", "detalhes"))
    )
    context_words = [
        word for word in context.split()
        if word not in STOP_WORDS and len(word) >= 3
    ][:5]
    suffix = "fundo branco packshot"
    remaining = 120 - len(suffix) - 1
    components = []
    for component in (name, category, " ".join(context_words)):
        words = []
        for word in component.split():
            candidate = " ".join(words + [word])
            if len(candidate) > remaining:
                break
            words.append(word)
        selected = " ".join(words)
        if selected:
            components.append(selected)
            remaining -= len(selected) + 1
        if remaining <= 0:
            break
    return " ".join(components + [suffix])


def score_candidate_metadata(candidate, product):
    name = _clean_name(product.get("nome") or product.get("nome_produto"))
    name_tokens = _tokens(name, include_short=True) - GENERIC_TERMS
    if not name_tokens:
        return 0.0
    metadata = " ".join(
        str(candidate.get(key) or "")
        for key in ("title", "source", "creator", "source_url", "link", "image_url")
    )
    folded_metadata = _fold(metadata)
    candidate_tokens = _tokens(metadata, include_short=True)

    def overlap(tokens):
        if not tokens:
            return 0.0
        matched = sum(
            1 for token in tokens
            if token in candidate_tokens or (len(token) >= 5 and token in folded_metadata)
        )
        return matched / len(tokens)

    name_score = overlap(name_tokens)
    category = _clean_name(
        product.get("tipo") or product.get("tipo_produto") or product.get("categoria")
    )
    category_tokens = _tokens(category, include_short=True) - GENERIC_TERMS
    return 0.8 * name_score + 0.2 * overlap(category_tokens) if category_tokens else name_score


def rank_image_candidates(candidates, product):
    return sorted(
        (
            candidate for candidate in candidates
            if isinstance(candidate, dict)
            and score_candidate_metadata(candidate, product) >= MIN_RELEVANCE
        ),
        key=lambda candidate: score_candidate_metadata(candidate, product),
        reverse=True,
    )


def _empty_result(cleaned_query, reason):
    return {
        "cleaned_query": cleaned_query,
        "image_url": None,
        "white_background_confirmed": False,
        "confidence_score": 0.0,
        "rejection_reason": reason,
    }


def inspect_product_image(image_bytes, product, candidate):
    cleaned_query = build_cleaned_query(product)
    relevance = score_candidate_metadata(candidate, product)
    metadata_text = _fold(
        " ".join(str(candidate.get(key) or "") for key in ("title", "source", "source_url"))
    )
    if not cleaned_query or relevance < MIN_RELEVANCE:
        return _empty_result(cleaned_query, "Os dados da imagem nao confirmam correspondencia suficiente com o produto."), None
    if any(term in metadata_text for term in GRAPHIC_TERMS):
        return _empty_result(cleaned_query, "Os metadados identificam um grafico, diagrama, captura ou banner."), None

    try:
        from PIL import Image, ImageOps
        from pytesseract import Output, image_to_data
    except Exception:
        return _empty_result(cleaned_query, "A validacao de imagem/OCR nao esta instalada no servidor."), None

    try:
        with Image.open(io.BytesIO(image_bytes)) as source:
            if getattr(source, "n_frames", 1) != 1:
                return _empty_result(cleaned_query, "A imagem animada nao pode ser validada como foto de catalogo."), None
            image = ImageOps.exif_transpose(source)
            has_alpha = image.mode in ("RGBA", "LA") or "transparency" in image.info
            if has_alpha:
                rgba = image.convert("RGBA")
                if rgba.getchannel("A").getextrema()[0] < 255:
                    return _empty_result(
                        cleaned_query,
                        "A imagem tem transparencia e nao permite confirmar fundo branco no ficheiro original.",
                    ), None
            image = image.convert("RGB")
            width, height = image.size
            if width < 400 or height < 400:
                return _empty_result(cleaned_query, "A imagem tem resolucao insuficiente para um cartao de produto."), None
            if width > 12000 or height > 12000 or width * height > 65000000:
                return _empty_result(cleaned_query, "A imagem excede os limites de dimensao para validacao."), None
            sample = image.copy()
    except Exception:
        return _empty_result(cleaned_query, "O ficheiro encontrado nao e uma imagem valida."), None

    scale_to_sample = min(1.0, 320 / width, 320 / height)
    small = sample.resize((
        max(1, round(width * scale_to_sample)),
        max(1, round(height * scale_to_sample)),
    ))
    pixels = small.load()
    sw, sh = small.size
    margin_x = max(2, round(sw * 0.025))
    margin_y = max(2, round(sh * 0.025))

    def is_white(pixel):
        return min(pixel) >= 240 and max(pixel) - min(pixel) <= 22

    edge_pixels = [
        pixels[x, y]
        for y in range(sh)
        for x in range(sw)
        if x < margin_x or x >= sw - margin_x or y < margin_y or y >= sh - margin_y
    ]
    edge_ratio = sum(is_white(pixel) for pixel in edge_pixels) / max(1, len(edge_pixels))
    corner_width = max(3, round(sw * 0.08))
    corner_height = max(3, round(sh * 0.08))
    corner_regions = (
        (0, 0, corner_width, corner_height),
        (sw - corner_width, 0, sw, corner_height),
        (0, sh - corner_height, corner_width, sh),
        (sw - corner_width, sh - corner_height, sw, sh),
    )
    corner_ratios = []
    for left, top, right, bottom in corner_regions:
        region = [pixels[x, y] for y in range(top, bottom) for x in range(left, right)]
        corner_ratios.append(sum(is_white(pixel) for pixel in region) / max(1, len(region)))
    white_confirmed = edge_ratio >= 0.92 and min(corner_ratios) >= 0.82
    if not white_confirmed:
        rejected = _empty_result(cleaned_query, "O fundo branco limpo nao foi confirmado nos contornos e cantos.")
        rejected["white_background_confirmed"] = False
        return rejected, None

    foreground = [
        (x, y)
        for y in range(sh)
        for x in range(sw)
        if min(pixels[x, y]) < 232 or max(pixels[x, y]) - min(pixels[x, y]) > 30
    ]
    if not foreground:
        rejected = _empty_result(cleaned_query, "Nao foi detectado um produto fisico na imagem.")
        rejected["white_background_confirmed"] = True
        return rejected, None
    left = min(point[0] for point in foreground)
    right = max(point[0] for point in foreground)
    top = min(point[1] for point in foreground)
    bottom = max(point[1] for point in foreground)
    box_width = right - left + 1
    box_height = bottom - top + 1
    occupancy = (box_width * box_height) / (sw * sh)
    margin_ratio = min(left / sw, top / sh, (sw - right - 1) / sw, (sh - bottom - 1) / sh)
    if occupancy < 0.025 or occupancy > 0.93 or margin_ratio < 0.012:
        rejected = _empty_result(cleaned_query, "O produto esta pequeno demais, cortado ou encosta no limite da imagem.")
        rejected["white_background_confirmed"] = True
        return rejected, None

    try:
        import pytesseract
        ocr_image = sample
        if max(width, height) > 1800:
            scale = 1800 / max(width, height)
            ocr_image = sample.resize((round(width * scale), round(height * scale)))
        ocr_data = image_to_data(
            ocr_image,
            lang="por+eng",
            config="--psm 11",
            output_type=Output.DICT,
            timeout=7,
        )
        ocr_scale_x = sw / ocr_image.width
        ocr_scale_y = sh / ocr_image.height
    except Exception:
        rejected = _empty_result(
            cleaned_query,
            "Nao foi possivel validar textos: instale Tesseract com os idiomas portugues e ingles.",
        )
        rejected["white_background_confirmed"] = True
        return rejected, None

    words = []
    text_area = 0
    outside_text = False
    for index, raw_text in enumerate(ocr_data.get("text", [])):
        text = str(raw_text or "").strip()
        try:
            confidence = float(ocr_data.get("conf", [])[index])
        except (ValueError, TypeError, IndexError):
            confidence = -1
        if confidence < 40 or not re.search(r"[A-Za-z0-9]", text):
            continue
        words.append(text)
        try:
            x = round(int(ocr_data["left"][index]) * ocr_scale_x)
            y = round(int(ocr_data["top"][index]) * ocr_scale_y)
            w = round(int(ocr_data["width"][index]) * ocr_scale_x)
            h = round(int(ocr_data["height"][index]) * ocr_scale_y)
        except (ValueError, TypeError, KeyError, IndexError):
            continue
        text_area += max(0, w) * max(0, h)
        tolerance_x = round(sw * 0.04)
        tolerance_y = round(sh * 0.04)
        if (
            x < left - tolerance_x or y < top - tolerance_y
            or x + w > right + tolerance_x or y + h > bottom + tolerance_y
        ):
            outside_text = True

    ocr_text = _fold(" ".join(words))
    if any(term in ocr_text for term in PROMOTIONAL_TERMS):
        rejected = _empty_result(cleaned_query, "A imagem contem texto promocional ou selo de oferta.")
        rejected["white_background_confirmed"] = True
        return rejected, None
    if outside_text or len(words) > 22 or len(ocr_text) > 120 or text_area / (sw * sh) > 0.06:
        rejected = _empty_result(cleaned_query, "A imagem contem texto ou marcas sobrepostos fora do produto.")
        rejected["white_background_confirmed"] = True
        return rejected, None

    relevance_score = min(1.0, relevance)
    white_score = min(1.0, edge_ratio * 0.8 + min(corner_ratios) * 0.2)
    resolution_score = min(1.0, min(width, height) / 1000.0)
    framing_score = 1.0 if 0.08 <= occupancy <= 0.82 else 0.85
    confidence = round(
        0.40 * relevance_score
        + 0.35 * white_score
        + 0.15 * resolution_score
        + 0.10 * framing_score,
        3,
    )
    if confidence < MIN_CONFIDENCE:
        rejected = _empty_result(cleaned_query, "A confianca de correspondencia, enquadramento ou nitidez ficou abaixo do minimo.")
        rejected["white_background_confirmed"] = True
        rejected["confidence_score"] = confidence
        return rejected, None

    output = io.BytesIO()
    try:
        delivery_image = image.copy()
        delivery_image.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
        delivery_image.save(output, format="JPEG", quality=92, optimize=True)
    except Exception:
        rejected = _empty_result(cleaned_query, "Nao foi possivel normalizar a imagem selecionada.")
        rejected["white_background_confirmed"] = True
        return rejected, None
    normalized_bytes = output.getvalue()
    if len(normalized_bytes) > 8 * 1024 * 1024:
        rejected = _empty_result(cleaned_query, "A imagem normalizada excede o tamanho permitido.")
        rejected["white_background_confirmed"] = True
        return rejected, None
    return {
        "cleaned_query": cleaned_query,
        "image_url": candidate.get("image_url") or candidate.get("url"),
        "white_background_confirmed": True,
        "confidence_score": confidence,
        "rejection_reason": None,
    }, normalized_bytes
