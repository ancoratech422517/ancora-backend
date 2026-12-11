FROM python:3.12-slim

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-por tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

COPY new_backend-main/requirements.txt ./
COPY new_backend-main/vendor/ancorashield ./vendor/ancorashield
RUN pip install --no-cache-dir -r requirements.txt

RUN addgroup --system --gid 10001 ancora \
    && adduser --system --uid 10001 --ingroup ancora --home /home/ancora ancora \
    && mkdir -p /app/instance \
    && chown ancora:ancora /app/instance

COPY --chown=ancora:ancora new_backend-main/ .
COPY --chown=ancora:ancora new_backend-main/catalog_pdfs/ ./ancora/src/assets/produtos/
RUN python -m service.build_product_catalog \
    --pdf-dir /app/ancora/src/assets/produtos \
    --output /app/instance/official-product-catalog.json

USER ancora:ancora

EXPOSE 5000

CMD ["sh", "-c", "gunicorn -k geventwebsocket.gunicorn.workers.GeventWebSocketWorker -w 1 --bind 0.0.0.0:${PORT:-5000} --access-logfile - --error-logfile - --log-level info app:app"]