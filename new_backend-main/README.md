# Backend

## Importação de produtos por PDF

Configure `API_KEY_SERPER` no ambiente do backend para pesquisar imagens dos
produtos. A extração do PDF é feita pelo backend e não chama o Assistente nem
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
idioma necessários. A curadoria das imagens usa OCR para rejeitar selos,
promoções e texto sobreposto; por isso, o backend local também precisa do
Tesseract e dos idiomas português e inglês. A imagem só é guardada quando a
consulta e os metadados correspondem ao produto, o fundo branco e o
enquadramento passam pela análise visual e a confiança mínima é atingida. Se
nenhuma candidata passar, a pré-visualização devolve curadoria_imagem no
formato JSON definido e mantém o produto sem foto.

## Catálogo oficial automático

Os PDFs versionados em `new_backend-main/catalog_pdfs` são incluídos na imagem Docker,
analisados durante a construção e sincronizados automaticamente no arranque para
a conta oficial `Âncora Ecommerce` (`ancoranew18@gmail.com`). A sincronização é
idempotente: atualiza os produtos já importados e não duplica o catálogo. Não há
limite configurado para páginas ou produtos. Os preços guardados incluem o
acréscimo de 10% e os dados não são processados pelo Assistente.

Configure `OFFICIAL_STORE_EMAIL` e `OFFICIAL_STORE_NAME` apenas se precisar de
alterar a identidade da loja; `OFFICIAL_CATALOG_PDF_DIR` permite mudar a pasta
dos PDFs. O proprietário inicia sessão através de código de seis dígitos enviado
por email, sem uma senha de acesso à conta oficial. As imagens são pesquisadas
no Serper e enviadas para o Cloudinary em segundo plano quando as credenciais
`API_KEY_SERPER`, `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY` e
`CLOUDINARY_API_SECRET` estão configuradas. Uma falha de imagem é registada no
log e não impede o carregamento dos produtos.

## Confirmação de email e recuperação de senha

Configure o envio SMTP no backend com `SMTP_HOST` (ou `SMTP_SERVER`),
`SMTP_PORT`, `SMTP_USERNAME` (ou `SMTP_USER`), `SMTP_PASSWORD` e `SMTP_FROM`
(ou `SMTP_FROM_EMAIL`). O TLS está ativo por padrão;
para servidores com TLS implícito, use `SMTP_USE_SSL=true` e
`SMTP_USE_TLS=false`. Os códigos expiram após 10 minutos e têm limite de
tentativas. A senha de registo e a nova senha devem ter pelo menos 6 caracteres.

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
