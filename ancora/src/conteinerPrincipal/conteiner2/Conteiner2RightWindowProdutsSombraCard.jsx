import { useState } from "react";
import "./css/Conteiner2RightWindowProdutsSombraCard.css"
import { CloseSombraCard } from "./js/Conteiner2SomraCard";
import { useUserStore } from "../../useUseSotore";
import { formatKwanzas } from "../../utils/formatCurrency";
import ImageDefault from "../../assets/image_card.png"
import CachedImage from "../../components/CachedImage";
import optimizedCloudinaryImageUrl from "../../utils/optimizedCloudinaryImageUrl";

export default function Conteiner2RightWindowProdutsSombraCard() {

    const {
        DadosSombra,
        dadosUsuario,
        socket,
        urlBancoDeDados,
        ChatAtivo,
        setChatAtivo,
        setAtivar,
        setMostrarChat,
    } = useUserStore()
    const [contactStatus, setContactStatus] = useState("idle")
    let valor = "none"
    if (DadosSombra.foto_vendedor !== "none"){
        valor = "ativo"
    }
    const [estadoFotoPerfil] = useState(valor)
    const getUrlVideo = (url) => {
      if (typeof url !== "string" || !url.trim()) return "";
      if (["none", "null", "undefined"].includes(url.trim().toLowerCase())) return "";
        // Verifica se a URL já começa com http ou https
        const isUrlCompleta = url.startsWith("http://") || url.startsWith("https://");
        
        return isUrlCompleta
            ? url
            : `${urlBancoDeDados.replace(/\/+$/, "")}/${url.replace(/^\/+/, "")}`;
      };

    const condicaoEstadoFotoPerfil = ()=>{
        switch(estadoFotoPerfil){
            case "none":
                return (
                    <p>
                        <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" fill="currentColor" class="bi bi-person-fill" viewBox="0 0 16 16">
                        <path d="M3 14s-1 0-1-1 1-4 6-4 6 3 6 4-1 1-1 1zm5-6a3 3 0 1 0 0-6 3 3 0 0 0 0 6"/>
                        </svg>
                    </p>
                )
            case "ativo":
                {
                const URLIMAGE = `${getUrlVideo(DadosSombra.foto_vendedor)}`
                return (
                    <div className="dados_vendedorIconeIcone">
                        <img src={URLIMAGE} alt="" />
                    </div>
                )
                }
        }
    }
    const urlImage = optimizedCloudinaryImageUrl(getUrlVideo(DadosSombra.url_imagem_produto) || ImageDefault)


    const handleContactSeller = () => {
        if (!DadosSombra?.id || !socket?.connected || !dadosUsuario?.id) {
            alert("Não foi possível iniciar a conversa. Verifica a ligação e tenta novamente.");
            return;
        }
        if (contactStatus === "sending" || contactStatus === "request_pending") {
            return;
        }

        setContactStatus("sending")
        socket.timeout(15000).emit(
            "iniciar_conversa_produto",
            { id_produto: DadosSombra.id },
            (error, response) => {
                if (error || !response?.success) {
                    setContactStatus("idle")
                    alert(response?.error || "Não foi possível contactar o vendedor. Tenta novamente.")
                    return
                }

                if (response.status === "request_pending") {
                    setContactStatus("request_pending")
                    alert(response.message)
                    return
                }

                const dadosChat = {
                    nome_amigo: response.nome_amigo,
                    id_amigo: response.id_amigo,
                    nossa_sala: response.nossa_sala,
                    foto_amigo: response.foto_amigo,
                    id_remitente: dadosUsuario.id,
                    nome_remitente: dadosUsuario.nome,
                    foto_usuario: dadosUsuario.foto_usuario,
                    sala_antiga: ChatAtivo?.nossa_sala,
                }
                const mensagem = response.mensagem
                if (!mensagem?.client_message_id || !mensagem?.menssagem) {
                    setContactStatus("idle")
                    alert("A conversa foi aberta, mas não foi possível mostrar o cartão do produto.")
                    return
                }

                setChatAtivo(dadosChat)
                useUserStore.getState().setMenssagem({
                    ...mensagem,
                    id: mensagem.message_id ?? `pending:${mensagem.client_message_id}`,
                    pending: mensagem.message_id == null,
                    deliveryState: mensagem.message_id == null ? "queued" : "sent",
                })
                socket.emit("Entrar_na_sala", dadosChat)
                setAtivar("conteiner1")
                setMostrarChat(true)
                CloseSombraCard()
            }
        )
    }

    return (
        <div className="Conteiner2RightWindowProdutsSombraCard">
            <button className="btnCloseCardText" onClick={CloseSombraCard}>
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
            </button>
            <div className="ImageCardSombra">
                <CachedImage
                    src={urlImage}
                    fallbackSrc={ImageDefault}
                    blurHash={DadosSombra.url_imagem_produto_blurhash}
                    alt={DadosSombra.nome_produto}
                />
            </div>
            <div className="textCardSombra">
                <div className="titleCardText">
                    <h3>{DadosSombra.tipo_produto || "Geral"}</h3> 
                </div>
                <h2> {DadosSombra.nome_produto} </h2>
                <li className="comentarioCard">
                     {DadosSombra.descricao_produto}
                </li>
                {DadosSombra.image_creator && DadosSombra.image_license && (
                    <div className="productImageAttribution">
                        <small>Imagem de {DadosSombra.image_creator} · {DadosSombra.image_license}</small>
                        {DadosSombra.image_source_url?.startsWith("https://") && (
                            <a href={DadosSombra.image_source_url} target="_blank" rel="noopener noreferrer">
                                Ver origem e licença
                            </a>
                        )}
                    </div>
                )}
                <div className="textCardSombraBox1">
                    <h3>{formatKwanzas(DadosSombra.preco_produto)}</h3>
                    <div className="boxBox1CardText">
                        <li>★★★★★</li>
                        <b className="avaliacao">4.9</b>
                    </div>
                </div>
                <div className="dados_vendedor">
                        <div className="dados_vendedorIcone">
                            {condicaoEstadoFotoPerfil()}
                        </div>
                        <div className="dados_vendedorCont">
                            <b> {DadosSombra.nome_vendedor} </b>
                            <li>{DadosSombra.quantidade_encomenda_produto} produtos vendidos na ancora</li>
                        </div>
                </div>
                <div className="btnCardText">
                    <button
                        onClick={handleContactSeller}
                        disabled={contactStatus !== "idle"}
                    >
                        {contactStatus === "sending"
                            ? "A contactar..."
                            : contactStatus === "request_pending"
                                ? "Pedido enviado — aguarde aceitação"
                                : "Conversar com o vendedor"}
                    </button>
                </div>
            </div>
        </div>
    )
}
