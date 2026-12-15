# Backend

## Anexos do Assistente

O Assistente aceita até 10 fotografias JPG, PNG ou WebP por mensagem (10 MB
cada) e um ficheiro adicional até 10 MB. As fotografias são analisadas pelo
modelo Groq indicado em `GROQ_VISION_MODEL` (por omissão,
`qwen/qwen3.8-27b`); configure um modelo de visão ativo no ambiente do backend
se esse modelo deixar de estar disponível. Conteúdo de texto e PDFs com texto
é extraído para análise; outros formatos são enviados como anexos com ligação.

## Importação de produtos por PDF

Configure `UNSPLASH_ACCESS_KEY` no ambiente do backend para pesquisar imagens dos
produtos através da API oficial do Unsplash. Crie uma aplicação em
`https://unsplash.com/developers` e use o Access Key no `.env` local e no ambiente
do Render. A extração do PDF é feita pelo backend e não chama o Assistente nem
requer `SECRETY_KEY_IA_GROQ`. PDFs com texto são lidos diretamente; páginas
digitalizadas são convertidas em imagem e lidas por OCR. Cada produto deve ter
nome e preço, e a quantidade, categoria, descrição e
outros detalhes são lidos do documento quando disponíveis. Se categoria ou
descrição não constarem no PDF, o sistema usa uma categoria por palavras-chave
do nome e o próprio nome como descrição curta. O preço registado inclui um
acréscimo de 10% sobre o preço do PDF.

Não há limite fixo de produtos ou páginas por lote. O utilizador revê todos os
produtos numa pré-visualização antes de confirmar; as pré-visualizações expiram
após 30 minutos. O importador não rejeita nem corta nomes, categorias ou
detalhes por comprimento. PDFs digitalizados requerem Tesseract OCR com os
idiomas português e inglês; a imagem Docker instala esse motor e os dados de
idioma necessários. A curadoria de imagens não usa OCR: verifica a
correspondência da pesquisa e dos metadados, o fundo branco, a resolução, o
enquadramento e uma pontuação mínima. Se
nenhuma candidata passar, a pré-visualização devolve curadoria_imagem no
formato JSON definido e mantém o produto sem foto.

## Catálogo oficial automático

Os PDFs versionados em `new_backend-main/catalog_pdfs` são incluídos na imagem
Docker e analisados durante a construção do manifesto. A aplicação não chama
`sync_official_product_catalog()` no arranque; a sincronização do catálogo só
ocorre quando essa função é invocada explicitamente. A função é idempotente e
associa os produtos à conta oficial `Âncora Ecommerce`.

Configure `OFFICIAL_STORE_EMAIL` e `OFFICIAL_STORE_NAME` apenas se precisar de
alterar a identidade da loja; `OFFICIAL_CATALOG_PDF_DIR` permite mudar a pasta
dos PDFs. O proprietário inicia sessão através de código de seis dígitos enviado
por email, sem uma senha de acesso à conta oficial. As imagens são pesquisadas
no Unsplash e apresentadas através dos URLs oficiais devolvidos pela plataforma.
O catálogo preserva o crédito do fotógrafo e o link para o seu perfil; ao usar
uma imagem, o backend também notifica o endpoint de download do Unsplash. A
pesquisa e o enriquecimento automático do catálogo requerem `UNSPLASH_ACCESS_KEY`.
Uma falha de imagem é registada no log e não impede o carregamento dos produtos.

## Escala horizontal

Configure `REDIS_URL` para partilhar eventos Socket.IO e limites de requisições
entre processos. Sem Redis, ambos usam estado local ao processo e não oferecem
coordenação completa entre instâncias. O deploy mantém um worker Gunicorn por
instância; aumente-o apenas depois de medir a carga e dimensionar o pool da base
de dados.

## Confirmação de email e recuperação de senha

Em produção, prefira configurar `BREVO_API_KEY` no ambiente do backend para enviar
por HTTPS (`api.brevo.com`, porta 443), evitando dependência de conexões SMTP
bloqueadas pela hospedagem. A chave API da Brevo é diferente da chave SMTP e
deve ser criada no painel da Brevo. Se `BREVO_API_KEY` não estiver definida,
o backend mantém o envio SMTP como alternativa.

Para SMTP, configure `SMTP_HOST` (ou `SMTP_SERVER`),
`SMTP_PORT`, `SMTP_USERNAME` (ou `SMTP_USER`), `SMTP_PASSWORD` e `SMTP_FROM`
(ou `SMTP_FROM_EMAIL`). O TLS está ativo por padrão;
para servidores com TLS implícito, use `SMTP_USE_SSL=true` e
`SMTP_USE_TLS=false`. Os códigos expiram após 10 minutos e têm limite de
tentativas. A senha de registo e a nova senha devem ter pelo menos 6 caracteres.
Adicione a chave API ou as variáveis SMTP em **Render → serviço do backend → Environment**;
o Render não carrega o arquivo `.env` do computador local. O log de inicialização
identifica se há uma configuração de envio disponível, sem imprimir valores secretos.

## Redis para mensagens

Configure `REDIS_URL` para uma instância Redis acessível pelo backend. O envio
de mensagens usa Redis Streams e requer Redis 6.2 ou superior; sem Redis, os
envios falham explicitamente em vez de confirmar mensagens que não foram
aceites.

Como a fila contém mensagens ainda não persistidas no SQL, use uma instância
com persistência ativada (AOF e política `maxmemory-policy noeviction`) e
capacidade de armazenamento suficiente. A durabilidade efetiva também depende
da configuração de replicação e sincronização do serviço Redis contratado.

O backend inicia consumidores da fila automaticamente. A mensagem só fica
confirmada como persistida quando o consumidor grava no banco e emite
`mensagem_persistida`; enquanto isso, o cliente mantém a mensagem na fila local
e pode reenviá-la com o mesmo `client_message_id`.
