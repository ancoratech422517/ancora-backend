import { createElement, useEffect, useMemo, useRef, useState } from "react";
import "./css/Conteiner4ConteinerProduto.css";
import ImageDefault from "../../assets/image_card.png";
import optimizedCloudinaryImageUrl from "../../utils/optimizedCloudinaryImageUrl";
import CardProduto from "../conteiner2/Conteiner2RightWindowProdutsCard";
import Cart from "../components/conteinerSvg/cart";
import Erro from "../components/conteinerSvg/erro";
import Editar from "../components/conteinerSvg/editar";
import Mais from "../components/conteinerSvg/mais";
import { Formulario } from "./js/formulario";
import useLojaDashboard from "./useLojaDashboard";
import { FileText, LoaderCircle, Package, ShoppingCart, Sparkles, X } from "lucide-react";
import { fetchComAuth } from "../../utils/api";
import { useUserStore } from "../../useUseSotore";

const X0 = 48;
const X1 = 690;
const Y0 = 30;
const Y1 = 490;
const MAX_ITEMS = 5;
const formatarQuantidade = (value) => new Intl.NumberFormat("pt-AO").format(Number(value) || 0);
const formatarPrecoProduto = (value) => new Intl.NumberFormat("pt-AO", {
    style: "currency",
    currency: "AOA",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
}).format(Number(value) || 0);
const imagemProdutoPreview = (url) => (
    typeof url === "string"
    && url.trim()
    && !["none", "null", "undefined"].includes(url.trim().toLowerCase())
        ? optimizedCloudinaryImageUrl(url, 600)
        : ImageDefault
);
const usarImagemPadrao = (event) => {
    event.currentTarget.onerror = null;
    event.currentTarget.src = ImageDefault;
};
const MODOS = [
    { id: "meus", label: "Meus produtos", icon: Cart },
    { id: "eliminar", label: "Eliminar produto", icon: Erro },
    { id: "editar", label: "Editar produto", icon: Editar },
    { id: "novo", label: "Novo produto", icon: Mais },
];

function ProdutoVazio({ mensagem }) {
    return (
        <div className="produto-vazio" key={mensagem}>
            <svg className="produto-vazio-ilustracao" viewBox="0 0 96 96" fill="none" aria-hidden="true">
                <path d="M48 14 82 30v36L48 82 14 66V30z" fill="var(--product-soft)" stroke="var(--product-accent)" strokeWidth="2.5" strokeLinejoin="round" />
                <path d="M14 30l34 16 34-16M48 46v36" stroke="var(--product-accent)" strokeWidth="2.5" strokeLinejoin="round" />
                <path d="M31 22l34 16" stroke="var(--product-dark)" strokeWidth="2.5" strokeLinecap="round" strokeDasharray="2 7" />
            </svg>
            <p>{mensagem}</p>
        </div>
    );
}

export default function Conteiner4ConteinerProduto() {
    const { dashboard, loading, error, refresh } = useLojaDashboard();
    const [modoGrafico, setModoGrafico] = useState("bar");
    const [modoProduto, setModoProduto] = useState("meus");
    const [animado, setAnimado] = useState(false);
    const [tooltip, setTooltip] = useState(null);
    const [importacaoAberta, setImportacaoAberta] = useState(false);
    const [ficheiroPdf, setFicheiroPdf] = useState(null);
    const [loteImportacao, setLoteImportacao] = useState(null);
    const [importacaoOcupada, setImportacaoOcupada] = useState(false);
    const [erroImportacao, setErroImportacao] = useState("");
    const [importacaoConcluida, setImportacaoConcluida] = useState(0);
    const caixaGraficoRef = useRef(null);
    const dados = useMemo(() => (dashboard?.produtos_detalhe || [])
        .filter((item) => item?.id != null && Number.isFinite(Number(item.visualizacoes)))
        .slice(0, MAX_ITEMS)
        .map((item) => ({ label: item.nome || "Produto", value: Number(item.visualizacoes) || 0 })), [dashboard]);
    const total = dados.reduce((sum, item) => sum + Number(item.value), 0);
    const media = dados.length ? total / dados.length : 0;
    const maxValue = Math.max(5, Math.ceil(Math.max(0, ...dados.map((item) => item.value)) / 5) * 5);
    const pontos = dados.map((item, index) => {
        const step = dados.length > 1 ? (X1 - X0) / dados.length : 0;
        const x = dados.length === 1 ? (X0 + X1) / 2 : X0 + step * (index + 0.5);
        const y = Y1 - (Number(item.value) / maxValue) * (Y1 - Y0);
        return { item, x, y };
    });
    const linha = pontos.map(({ x, y }, index) => {
        if (index === 0) return `M${x},${y}`;
        const anterior = pontos[index - 1];
        const meio = (anterior.x + x) / 2;
        return `C${meio},${anterior.y} ${meio},${y} ${x},${y}`;
    }).join(" ");
    const area = pontos.length
        ? `${linha} L${pontos[pontos.length - 1].x},${Y1} L${pontos[0].x},${Y1} Z`
        : "";
    const produtos = Array.isArray(dashboard?.produtos_lista) ? dashboard.produtos_lista : [];
    const mensagensVazias = {
        meus: "Você ainda não tem produtos registrados.",
        eliminar: "Não há produtos para eliminar.",
        editar: "Não há produtos para editar.",
        novo: "Comece por registar o seu primeiro produto.",
    };

    useEffect(() => {
        const frame = requestAnimationFrame(() => setAnimado(true));
        return () => cancelAnimationFrame(frame);
    }, [modoGrafico]);

    const mostrarTooltip = (event, item) => {
        const bounds = caixaGraficoRef.current?.getBoundingClientRect();
        if (!bounds) return;
        setTooltip({
            nome: item.label,
            valor: Number(item.value),
            esquerda: Math.min(event.clientX - bounds.left + 12, bounds.width - 150),
            topo: event.clientY - bounds.top - 40,
        });
    };

    const alterarModoGrafico = (modo) => {
        setAnimado(false);
        setTooltip(null);
        setModoGrafico(modo);
    };

    const selecionarModoProduto = (modo) => {
        setModoProduto(modo);
        if (modo === "novo") Formulario(null, "novo_produto");
    };

    const pedir = async (endpoint, options) => {
        const baseUrl = useUserStore.getState().urlBancoDeDados.replace(/\/+$/, "");
        const response = await fetchComAuth(`${baseUrl}${endpoint}`, {
            ...options,
            offlineQueue: false,
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
            throw new Error(data.error || "Não foi possível concluir a importação.");
        }
        return data;
    };

    const prepararImportacao = async (event) => {
        event.preventDefault();
        if (!(ficheiroPdf instanceof File) || ficheiroPdf.size === 0) {
            setErroImportacao("Escolha um ficheiro PDF válido.");
            return;
        }
        if (ficheiroPdf.size > 120 * 1024 * 1024) {
            setErroImportacao("O PDF deve ter no máximo 120 MB.");
            return;
        }
        setImportacaoOcupada(true);
        setErroImportacao("");
        try {
            const formData = new FormData();
            formData.append("pdf", ficheiroPdf);
            const resultado = await pedir("/api/produtos/importacao/pdf/preview", {
                method: "POST",
                body: formData,
            });
            setLoteImportacao(resultado);
        } catch (erro) {
            setErroImportacao(erro.message || "Não foi possível preparar os produtos.");
        } finally {
            setImportacaoOcupada(false);
        }
    };

    const cancelarImportacao = async () => {
        if (loteImportacao?.batch_id) {
            setImportacaoOcupada(true);
            setErroImportacao("");
            try {
                await pedir("/api/produtos/importacao/cancelar", {
                    method: "POST",
                    body: JSON.stringify({ batch_id: loteImportacao.batch_id }),
                });
            } catch (erro) {
                setErroImportacao(erro.message || "Não foi possível cancelar o lote.");
                setImportacaoOcupada(false);
                return;
            }
            setImportacaoOcupada(false);
        }
        setImportacaoAberta(false);
        setFicheiroPdf(null);
        setLoteImportacao(null);
        setErroImportacao("");
        setImportacaoConcluida(0);
    };

    const confirmarImportacao = async () => {
        if (!loteImportacao?.batch_id) return;
        setImportacaoOcupada(true);
        setErroImportacao("");
        try {
            const resultado = await pedir("/api/produtos/importacao/confirmar", {
                method: "POST",
                body: JSON.stringify({ batch_id: loteImportacao.batch_id }),
            });
            setImportacaoConcluida(resultado.quantidade);
            setLoteImportacao(null);
            void refresh();
        } catch (erro) {
            setErroImportacao(erro.message || "Não foi possível registar os produtos.");
        } finally {
            setImportacaoOcupada(false);
        }
    };

    return (
        <div className="Conteiner4ConteinerProduto">
            <section className="produto-grafico" ref={caixaGraficoRef}>
                <div className="produto-grafico-cabecalho">
                    <div className="produto-grafico-legenda"><i aria-hidden="true" />Visualizações por produto</div>
                    <div className="produto-grafico-alternador" role="group" aria-label="Tipo de gráfico">
                        <span className={modoGrafico === "area" ? "produto-grafico-indicador is-area" : "produto-grafico-indicador"} />
                        <button
                            type="button"
                            className={modoGrafico === "bar" ? "is-active" : ""}
                            aria-pressed={modoGrafico === "bar"}
                            onClick={() => alterarModoGrafico("bar")}
                        >
                            Barras
                        </button>
                        <button
                            type="button"
                            className={modoGrafico === "area" ? "is-active" : ""}
                            aria-pressed={modoGrafico === "area"}
                            onClick={() => alterarModoGrafico("area")}
                        >
                            Área
                        </button>
                    </div>
                </div>
                {!dashboard && (
                    <div className="produto-grafico-estado" role={error ? "alert" : "status"}>
                        <span>{loading ? "A carregar os produtos…" : error || "Não há produtos registados nesta conta."}</span>
                        {!loading && <button type="button" onClick={() => void refresh()}>Tentar novamente</button>}
                    </div>
                )}
                {dashboard && dados.length === 0 && (
                    <div className="produto-grafico-estado" role="status">Ainda não há produtos registados nesta conta.</div>
                )}
                <svg className={`produto-grafico-svg${modoGrafico === "area" ? " is-area" : ""}`} viewBox="0 0 700 540" role="img" aria-label="Visualizações reais dos produtos da conta">
                    <defs>
                        <linearGradient id="produto-gradiente-barras" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="0" stopColor="var(--chat-chart-accent, #3cc9b8)" />
                            <stop offset="1" stopColor="var(--chat-chart-accent-soft, #a8ebe2)" stopOpacity=".85" />
                        </linearGradient>
                        <linearGradient id="produto-gradiente-barra-destaque" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="0" stopColor="var(--chat-chart-accent-soft, #0d8a80)" />
                            <stop offset="1" stopColor="var(--chat-chart-accent, #6fd3c7)" />
                        </linearGradient>
                        <linearGradient id="produto-gradiente-area" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="0" stopColor="var(--chat-chart-accent)" stopOpacity=".45" />
                            <stop offset="1" stopColor="var(--chat-chart-accent)" stopOpacity="0" />
                        </linearGradient>
                        <clipPath id="produto-grafico-recorte">
                            <rect x="0" y="0" width="700" height="540" />
                        </clipPath>
                        <clipPath id="produto-area-recorte">
                            <rect className={`produto-area-recorte${animado ? " is-animated" : ""}`} x="0" y="0" width={animado ? 700 : 0} height="540" />
                        </clipPath>
                    </defs>
                    {Array.from({ length: 6 }, (_, index) => maxValue * (5 - index) / 5).map((value, index) => {
                        const y = Y1 - (value / maxValue) * (Y1 - Y0);
                        return (
                            <g key={`${value}-${index}`}>
                                <line className="produto-grafico-grade" x1={X0} x2={X1} y1={y} y2={y} strokeDasharray={value ? "3 6" : "0"} />
                                <text className="produto-grafico-y-label" x={X0 - 9} y={y + 4}>{formatarQuantidade(value)}</text>
                            </g>
                        );
                    })}
                    {pontos.map(({ item, x }) => {
                        return (
                            <text className="produto-grafico-x-label" key={item.label} x={x} y={Y1 + 26}>
                                {item.label}
                            </text>
                        );
                    })}
                    {modoGrafico === "bar" ? (
                        <g className="produto-grafico-barras" clipPath="url(#produto-grafico-recorte)">
                            {pontos.map(({ item, x }) => {
                                const step = (X1 - X0) / dados.length;
                                const largura = Math.min(120, step * 0.7);
                                const altura = (Number(item.value) / maxValue) * (Y1 - Y0);
                                return (
                                    <g key={item.label}>
                                        <rect
                                            className="produto-grafico-barra"
                                            x={x - largura / 2}
                                            y={animado ? Y1 - altura : Y1}
                                            width={largura}
                                            height={animado ? altura + 16 : 0}
                                            rx="14"
                                            fill={Number(item.value) === Math.max(...dados.map((entry) => Number(entry.value))) ? "url(#produto-gradiente-barra-destaque)" : "url(#produto-gradiente-barras)"}
                                            onPointerMove={(event) => mostrarTooltip(event, item)}
                                            onPointerLeave={() => setTooltip(null)}
                                        />
                                        <text className="produto-grafico-valor" x={x} y={animado ? Y1 - altura - 12 : Y1 - 8} opacity={animado ? 1 : 0}>
                                            {formatarQuantidade(item.value)}
                                        </text>
                                    </g>
                                );
                            })}
                        </g>
                    ) : (
                        <g clipPath="url(#produto-area-recorte)">
                            <path className="produto-grafico-area" d={area} />
                            <path className="produto-grafico-linha" d={linha} />
                            {pontos.map(({ item, x, y }) => (
                                <g key={item.label}>
                                <text className="produto-grafico-valor" x={x} y={y - 16} opacity={animado ? 1 : 0}>{formatarQuantidade(item.value)}</text>
                                    <circle
                                        className="produto-grafico-ponto"
                                        cx={x}
                                        cy={y}
                                        r="6"
                                        onPointerMove={(event) => mostrarTooltip(event, item)}
                                        onPointerLeave={() => setTooltip(null)}
                                    />
                                </g>
                            ))}
                        </g>
                    )}
                    <line
                        className={`produto-grafico-media${animado ? " is-visible" : ""}`}
                        x1={X0}
                        x2={X1}
                        y1={Y1 - (media / maxValue) * (Y1 - Y0)}
                        y2={Y1 - (media / maxValue) * (Y1 - Y0)}
                    />
                    <g className={`produto-grafico-etiqueta-media${animado ? " is-visible" : ""}`}>
                        <rect x={X1 - 92} y={Y1 - (media / maxValue) * (Y1 - Y0) - 11} width="92" height="22" rx="11" />
                        <text x={X1 - 46} y={Y1 - (media / maxValue) * (Y1 - Y0) + 4}>
                            média {formatarQuantidade(media)}
                        </text>
                    </g>
                </svg>
                {tooltip && (
                    <div className="produto-grafico-tooltip" style={{ left: tooltip.esquerda, top: tooltip.topo }}>
                        <strong>{tooltip.nome}</strong>
                        <br />
                        {formatarQuantidade(tooltip.valor)} · {total ? Math.round((tooltip.valor / total) * 100) : 0}% do total
                    </div>
                )}
            </section>

            <section className="Conteiner4ConteinerProdutoProduto">
                <div className="produto-menu-cabecalho">
                    <nav className="produto-menu" aria-label="Ações de produtos">
                        {MODOS.map(({ id, label, icon }) => (
                            <button
                                type="button"
                                key={id}
                                className={`produto-menu-aba${modoProduto === id ? " is-active" : ""}`}
                                aria-pressed={modoProduto === id}
                                onClick={() => selecionarModoProduto(id)}
                            >
                                {createElement(icon)}
                                <span>{label}</span>
                            </button>
                        ))}
                        <span className={`produto-menu-indicador produto-menu-indicador-${modoProduto}`} />
                    </nav>
                    <button
                        type="button"
                        className="produto-importar-pdf"
                        onClick={() => {
                            setImportacaoAberta(true);
                            setErroImportacao("");
                        }}
                    >
                        <FileText size={17} aria-hidden="true" />
                        <span>Importar PDF</span>
                    </button>
                </div>
                <div className="Conteiner4ConteinerProdutoProdutoDados">
                    {produtos.length > 0 ? (
                        produtos.map((item, index) => (
                            <CardProduto key={item.id || index} dados={item} />
                        ))
                    ) : (
                        <ProdutoVazio mensagem={mensagensVazias[modoProduto]} />
                    )}
                </div>
            </section>

            {importacaoAberta && (
                <div className="produto-pdf-overlay">
                    <section
                        className="produto-pdf-dialog"
                        role="dialog"
                        aria-modal="true"
                        aria-labelledby="produto-pdf-titulo"
                    >
                        {!importacaoConcluida && (
                            <button
                                type="button"
                                className="produto-pdf-fechar"
                                aria-label="Fechar importação"
                                disabled={importacaoOcupada}
                                onClick={() => void cancelarImportacao()}
                            >
                                <X size={20} />
                            </button>
                        )}
                        {importacaoConcluida ? (
                            <div className="produto-pdf-sucesso" role="status">
                                <span className="produto-pdf-sucesso-icone"><Sparkles size={26} /></span>
                                <h2 id="produto-pdf-titulo">Catálogo pronto para vender!</h2>
                                <p>{importacaoConcluida} produtos foram registados na sua loja.</p>
                                <button type="button" className="produto-pdf-confirmar" onClick={() => void cancelarImportacao()}>
                                    Ver os meus produtos
                                </button>
                            </div>
                        ) : (
                            <>
                                <header className="produto-pdf-cabecalho">
                                    <span className="produto-pdf-icon"><FileText size={22} /></span>
                                    <div>
                                        <p className="produto-pdf-eyebrow">IMPORTAÇÃO INTELIGENTE</p>
                                        <h2 id="produto-pdf-titulo">
                                            {loteImportacao ? "Revise o seu catálogo" : "Do PDF para a sua loja"}
                                        </h2>
                                        <p>
                                            {loteImportacao
                                                ? `${loteImportacao.produtos.length} produtos encontrados. Confirme para publicar todos.`
                                                : "O sistema lê os dados do PDF e prepara as imagens dos produtos automaticamente."}
                                        </p>
                                    </div>
                                </header>
                                {!loteImportacao ? (
                                    <form className="produto-pdf-form" onSubmit={prepararImportacao}>
                                        <label className="produto-pdf-dropzone" htmlFor="produto-pdf-ficheiro">
                                            <span className="produto-pdf-upload-icon"><FileText size={27} /></span>
                                            <strong>{ficheiroPdf?.name || "Escolha o seu catálogo PDF"}</strong>
                                            <span>{ficheiroPdf ? "Ficheiro pronto para analisar" : "PDF com texto · sem limite de produtos · até 120 MB"}</span>
                                        </label>
                                        <input
                                            id="produto-pdf-ficheiro"
                                            type="file"
                                            accept="application/pdf,.pdf"
                                            onChange={(event) => {
                                                setFicheiroPdf(event.target.files?.[0] || null);
                                                setErroImportacao("");
                                            }}
                                        />
                                        <p className="produto-pdf-ajuda">
                                            O sistema extrai nome, preço, quantidade e detalhes. A categoria e a descrição vêm do PDF ou são completadas automaticamente, sem usar o assistente.
                                        </p>
                                        {erroImportacao && <p className="produto-pdf-erro" role="alert">{erroImportacao}</p>}
                                        <button type="submit" className="produto-pdf-confirmar" disabled={!ficheiroPdf || importacaoOcupada}>
                                            <Sparkles size={17} />
                                            Preparar pré-visualização
                                        </button>
                                    </form>
                                ) : (
                                    <>
                                        <div className="produto-pdf-grade">
                                            {loteImportacao.produtos.map((produto, index) => (
                                                <article className="produto-pdf-card" key={`${produto.nome}-${index}`}>
                                                    <img src={imagemProdutoPreview(produto.imagem)} alt={`Imagem de ${produto.nome}`} loading="lazy" onError={usarImagemPadrao} />
                                                    <div className="produto-pdf-card-conteudo">
                                                        <div className="produto-pdf-card-etiquetas">
                                                            <span className="produto-pdf-card-tipo">{produto.tipo}</span>
                                                            {produto.quantidade_estoque != null && (
                                                                <span className="produto-pdf-card-quantidade">
                                                                    <Package size={12} aria-hidden="true" />
                                                                    {produto.quantidade_estoque} un.
                                                                </span>
                                                            )}
                                                        </div>
                                                        <h3>{produto.nome}</h3>
                                                        <p>{produto.descricao}</p>
                                                        {produto.detalhes && <p className="produto-pdf-card-detalhes">{produto.detalhes}</p>}
                                                        <div className="produto-pdf-card-precos">
                                                            {produto.preco_original !== produto.preco && (
                                                                <span>PDF: {formatarPrecoProduto(produto.preco_original)}</span>
                                                            )}
                                                            <strong>{formatarPrecoProduto(produto.preco)}</strong>
                                                        </div>
                                                    </div>
                                                </article>
                                            ))}
                                        </div>
                                        {erroImportacao && <p className="produto-pdf-erro" role="alert">{erroImportacao}</p>}
                                        <footer className="produto-pdf-acoes">
                                            <button type="button" className="produto-pdf-cancelar" disabled={importacaoOcupada} onClick={() => void cancelarImportacao()}>
                                                Cancelar
                                            </button>
                                            <button type="button" className="produto-pdf-confirmar" disabled={importacaoOcupada} onClick={() => void confirmarImportacao()}>
                                                Confirmar {loteImportacao.produtos.length} produtos
                                            </button>
                                        </footer>
                                    </>
                                )}
                            </>
                        )}
                    </section>
                </div>
            )}
            {importacaoOcupada && (
                <div className="produto-pdf-loading" role="status" aria-live="polite">
                    <div className="produto-pdf-loading-card">
                        <div className="produto-pdf-cart-track">
                            <ShoppingCart className="produto-pdf-cart" size={38} />
                            <i /><i /><i />
                        </div>
                        <LoaderCircle className="produto-pdf-spinner" size={20} />
                        <strong>
                            {loteImportacao
                                ? "A registar os seus produtos..."
                                : "A preparar o seu catálogo..."}
                        </strong>
                        <span>A ler o PDF, encontrar imagens e organizar tudo para si.</span>
                    </div>
                </div>
            )}
        </div>
    );
}
