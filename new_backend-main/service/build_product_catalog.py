import argparse
import json
import re
from pathlib import Path

from service.product_pdf_import import (
    PRODUCT_CATALOG_PARSER_VERSION,
    extract_pdf_pages,
    extract_products_from_pages,
)


def build_product_catalog(pdf_directory, output_path):
    pdf_directory = Path(pdf_directory)
    output_path = Path(output_path)
    pdf_files = sorted(pdf_directory.glob("*.pdf"))
    if not pdf_files:
        raise FileNotFoundError(f"Não encontrei PDFs de produtos em {pdf_directory}.")

    products = []
    sources = []
    for pdf_path in pdf_files:
        pdf_bytes = pdf_path.read_bytes()
        extracted = extract_products_from_pages(extract_pdf_pages(pdf_bytes))
        sources.append({
            "filename": pdf_path.name,
            "size": len(pdf_bytes),
            "modified_ns": pdf_path.stat().st_mtime_ns,
        })
        occurrences = {}
        identity_occurrences = {}
        for product in extracted:
            reference = re.search(
                r"(?:refer[eê]ncia)\s*:\s*([A-Za-z0-9_-]+)",
                product.get("detalhes", ""),
                re.IGNORECASE,
            )
            normalized_name = " ".join(product["nome"].casefold().split())
            occurrence = occurrences.get(normalized_name, 0) + 1
            occurrences[normalized_name] = occurrence
            identity = (
                reference.group(1).upper()
                if reference
                else f"{occurrence}-{normalized_name}"
            )
            duplicate_number = identity_occurrences.get(identity, 0) + 1
            identity_occurrences[identity] = duplicate_number
            if duplicate_number > 1:
                identity = f"{identity}-{duplicate_number}"
            products.append({
                "source": f"{pdf_path.name}:{identity}",
                "product": product,
            })

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_suffix(output_path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps({
            "parser_version": PRODUCT_CATALOG_PARSER_VERSION,
            "sources": sources,
            "products": products,
        }, ensure_ascii=False),
        encoding="utf-8",
    )
    temporary_path.replace(output_path)
    return len(products)


def main():
    parser = argparse.ArgumentParser(description="Build the bundled product catalog manifest.")
    parser.add_argument("--pdf-dir", required=True)
    parser.add_argument("--output", required=True)
    arguments = parser.parse_args()
    count = build_product_catalog(arguments.pdf_dir, arguments.output)
    print(f"Built product catalog manifest with {count} products.")


if __name__ == "__main__":
    main()
