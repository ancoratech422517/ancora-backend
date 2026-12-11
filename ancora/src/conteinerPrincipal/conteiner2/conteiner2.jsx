import { useCallback, useEffect, useMemo, useRef } from "react";
import { toast } from "sonner";
import Home from "../../../ancora/client/src/pages/Home";
import ImageDefault from "../../assets/image_card.png";
import Loja from "../../assets/loja.jfif";
import { useUserStore } from "../../useUseSotore";
import { parseKwanzas } from "../../utils/formatCurrency";
import optimizedCloudinaryImageUrl from "../../utils/optimizedCloudinaryImageUrl";
import { fetchComAuth } from "../../utils/api";
import { Sistema_de_adoro_dinamico } from "./js/ConteinerSistemaAdoro";
import { CloseSombraCard } from "./js/Conteiner2SomraCard";
import Conteiner2RightWindowProdutsSombra from "./Conteiner2RightWindowProdutsMarketPlaceSompbra";
import "./css/Conteiner2.css";
import "./marketplace.css";

const productTones = ["tone-sand", "tone-ink", "tone-teal", "tone-rose", "tone-stone", "tone-clay"];

function parsePrice(value) {
    const price = parseKwanzas(value);
    return Number.isFinite(price) ? price : 0;
}

function getProductImage(path, baseUrl) {
    const imagePath = String(path ?? "").trim();
    if (!imagePath || ["none", "null", "undefined"].includes(imagePath.toLowerCase())) {
        return ImageDefault;
    }
    if (/^(https?:|data:|blob:)/i.test(imagePath)) return imagePath;
    return `${baseUrl.replace(/\/+$/, "")}/${imagePath.replace(/^\/+/, "")}`;
}

export default function Conteiner2() {
    const {
        TodosProdutos,
        TodosProdutosEstado,
        TodosProdutosTotal,
        TodosProdutosCategorias,
        TodosProdutosCursor,
        TodosProdutosHasMore,
        TodosProdutosPageLoading,
        dadosUsuario,
        urlBancoDeDados,
        setDadosSombra,
        setTodosProdutos,
        setTodosProdutosPagina,
        setTodosProdutosPageLoading,
        socket,
        atualizarImagemProduto,
    } = useUserStore();
    const loadingMoreRef = useRef(false);

    useEffect(() => {
        if (!socket) return undefined;
        const receberImagemAtualizada = (produto) => atualizarImagemProduto(produto);
        socket.on("produto_imagem_atualizada", receberImagemAtualizada);
        return () => socket.off("produto_imagem_atualizada", receberImagemAtualizada);
    }, [atualizarImagemProduto, socket]);
    const products = useMemo(() => (Array.isArray(TodosProdutos) ? TodosProdutos : [])
        .map((product, index) => ({
            id: product.id,
            name: product.nome_produto || "Produto sem nome",
            category: product.tipo_produto || "Geral",
            price: parsePrice(product.preco_produto),
            likes: Number(product.quantidade_adoro_produto) || 0,
            isFavorite: product.estado_adoro === true || product.estado_adoro === "True",
            seller: product.nome_vendedor || "",
            image: optimizedCloudinaryImageUrl(getProductImage(product.url_imagem_produto, urlBancoDeDados)),
            tone: productTones[index % productTones.length],
            description: product.descricao_produto || "Fale com o vendedor para saber mais sobre este produto.",
            source: product,
        })), [TodosProdutos, urlBancoDeDados]);

    const loadMoreProducts = useCallback(async () => {
        if (
            loadingMoreRef.current
            || !TodosProdutosHasMore
            || TodosProdutosCursor == null
            || !dadosUsuario?.id
        ) return;

        loadingMoreRef.current = true;
        setTodosProdutosPageLoading(true);
        try {
            const query = new URLSearchParams({
                limit: "30",
                cursor: String(TodosProdutosCursor),
            });
            const response = await fetchComAuth(
                `${urlBancoDeDados}/buscar_todos_produtos/${dadosUsuario.id}?${query}`,
                { method: "GET", offlineQueue: false },
            );
            if (!response.ok) {
                throw new Error(`Erro HTTP ao carregar mais produtos: ${response.status}`);
            }
            const page = await response.json();
            if (Array.isArray(page)) {
                setTodosProdutos(page);
                return;
            }
            if (
                !page
                || !Array.isArray(page.produtos)
                || !Number.isInteger(page.total)
                || typeof page.has_more !== "boolean"
            ) {
                throw new Error("Resposta inválida ao carregar mais produtos.");
            }
            setTodosProdutosPagina(page);
        } finally {
            loadingMoreRef.current = false;
            setTodosProdutosPageLoading(false);
        }
    }, [
        TodosProdutosCursor,
        TodosProdutosHasMore,
        dadosUsuario?.id,
        setTodosProdutos,
        setTodosProdutosPagina,
        setTodosProdutosPageLoading,
        urlBancoDeDados,
    ]);

    const openProduct = (product) => {
        if (!product?.source) return;
        void CloseSombraCard(product.source, setDadosSombra).catch((error) => {
            console.error("Não foi possível registar a visualização do produto:", error);
            toast.error("Não foi possível abrir os detalhes do produto.");
        });
    };

    const toggleFavorite = (product) => {
        const source = product?.source;
        if (!source?.id) {
            toast.error("Não foi possível identificar este produto.");
            return;
        }
        void Sistema_de_adoro_dinamico(
            source.id,
            () => {},
            source.estado_adoro === true || source.estado_adoro === "True" ? "True" : "False",
            () => {},
            Number(source.quantidade_adoro_produto) || 0,
        );
    };

    const startCheckout = (items) => {
        const selectedItem = items[0];
        if (!selectedItem) return;
        if (items.length > 1) {
            toast.info("O pagamento atual é iniciado produto a produto. Vamos abrir o primeiro item do carrinho.");
        }
        openProduct(selectedItem);
    };

    return (
        <div className="Conteiner2">
            <div className="Conteiner2RightMarketPlace ancora-marketplace">
                <Home
                    products={products}
                    productsTotal={TodosProdutosTotal}
                    productCategories={TodosProdutosCategorias}
                    currency="AOA"
                    location="Angola"
                    heroImage={products[0]?.image || Loja}
                    productsLoading={products.length === 0 && ["idle", "loading"].includes(TodosProdutosEstado)}
                    productsError={TodosProdutosEstado === "error" ? "Não foi possível carregar os produtos da plataforma." : ""}
                    productsHasMore={TodosProdutosHasMore}
                    productsLoadingMore={TodosProdutosPageLoading}
                    onLoadMore={loadMoreProducts}
                    onToggleFavorite={toggleFavorite}
                    onSelectProduct={openProduct}
                    onCheckout={startCheckout}
                />
                <Conteiner2RightWindowProdutsSombra />
            </div>
        </div>
    );
}
