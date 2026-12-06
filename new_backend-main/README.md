# Backend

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
