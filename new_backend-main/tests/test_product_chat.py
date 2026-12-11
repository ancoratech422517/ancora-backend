import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from service.chat_message_format import format_chat_message_preview
from service.product_chat import enqueue_product_card_message


class ProductChatTests(unittest.TestCase):
    def test_product_card_is_sent_as_chat_content_not_file_attachment(self):
        product = SimpleNamespace(
            id=7,
            nome_produto="Produto",
            descricao_produto="Descrição",
            preco_produto="1500",
            valor_antigo_produto="none",
            tipo_produto="Categoria",
            quantidade_estoque=4,
            url_imagem_produto="https://images.example.test/product.jpg",
            url_imagem_produto_blurhash="hash",
            image_source_url="https://images.example.test/source",
            image_creator="Autor",
            image_license="CC",
            id_usuario=2,
            nome_vendedor="Vendedor",
            avalicao_produto_estrela="5",
            visualizacao_produto="9",
            quantidade_encomenda_produto="3",
            quantidade_adoro_produto="2",
        )
        buyer = SimpleNamespace(id=1, nome="Comprador")
        seller = SimpleNamespace(id=2, nome="Vendedor", foto_usuario="seller.jpg")

        with patch(
            "service.product_chat.enfileirar_mensagem_chat",
            return_value=42,
        ) as enqueue:
            response_message = enqueue_product_card_message(
                product,
                buyer,
                seller,
                "sala_1_2",
            )

        queued_message = enqueue.call_args.args[0]
        envelope = json.loads(response_message["menssagem"])
        card = json.loads(envelope["data"])

        self.assertEqual(envelope["mimeType"], "product/card")
        self.assertNotIn("isFile", envelope)
        self.assertEqual(card["productId"], 7)
        self.assertEqual(card["descricao"], "Descrição")
        self.assertEqual(card["quantidade_estoque"], 4)
        self.assertEqual(card["foto_vendedor"], "seller.jpg")
        self.assertEqual(queued_message["nossa_sala"], "sala_1_2")
        self.assertEqual(
            response_message["client_message_id"],
            queued_message["client_message_id"],
        )
        self.assertEqual(response_message["message_id"], 42)

    def test_product_card_preview_is_readable_in_the_chat_list(self):
        message = json.dumps({
            "mimeType": "product/card",
            "fileName": "Produto",
            "data": json.dumps({"nome": "Produto de teste"}),
        })

        self.assertEqual(format_chat_message_preview(message), "Produto: Produto de teste")


if __name__ == "__main__":
    unittest.main()
