import { useCallback, useState } from "react";
import "../css/GeralConteinerPrincipalLeft.css";
import GeralChat from "./geralChat";
import GeralChatAmigo from "./geralChatAmigo";
import Conteiner7 from "../../../../conteiner7/conteiner7";
import "../css/GeralChatTurma.css";
import GeralChatEstadoUser from "./geralChatEstdoUser";
import { useUserStore } from "../../../../../useUseSotore";
import { DadosActive } from "../js/geralChatDadosAction";
import GeralConteinerPrincipalLeftConteinerEstado from "./GeralConteinerPrincipalLeftConteinerEstado";
import Perfil from "../../../../../assets/img_fundo_vazio/perfil.png"
import { toast } from "sonner";
export default function GeralConteinerPrincialLeft () {
    const [viwChat, setViewChat] = useState("chat");
    const {
        dadosUsuario, 
        TurmaUsuario, 
        setChatAtivo, 
        ChatAtivo, 
        setMenssagemLida, 
        setProdutoUsuarioChat, 
        setMostrarChat,
        setDadosTurma,
        urlBancoDeDados,
        setAlunTurma,
        AlunTurma , 
        setDadosTurmaAtual,
        set_Dados_Agenda_Turma,
        set_Dados_Biblioteca_Video_Turma,
        Dados_Biblioteca_Video_Turma,
        setEstadoMenuMobila , 
        CONDICACAOMOSTRARESTADOETRURMAVIEWS , 
        set_CONDICACAOMOSTRARESTADOETRURMAVIEWS , 
        set_Tipo_Chat_Turma
    } = useUserStore();

    const getUrlVideo = (url) => {
      if (!url) return "";
        // Verifica se a URL já começa com http ou https
        const isUrlCompleta = url.startsWith("http://") || url.startsWith("https://");
        
        return isUrlCompleta ? url : `${urlBancoDeDados}/${url}`;
      };

    const URLIMAGE = getUrlVideo(dadosUsuario.foto_usuario)
    const [mostrar_conteiner_cursos, setmostrarConteinerCurso] = useState(false);
    const buscar_aluno_turma = useCallback(async (nome_Turma , id_admin_Turma)=>{
        try {
            const params = new URLSearchParams({
                nome_Turma: String(nome_Turma ?? ""),
                id_admin_Turma: String(id_admin_Turma ?? "")
            })
            const resposta = await fetch(
                `${urlBancoDeDados}/buscar_aluno_turma?${params.toString()}`
            )
            if (!resposta.ok) {
                throw new Error(`Falha ao buscar alunos da turma: HTTP ${resposta.status}`)
            }

            const dados = await resposta.json()
            if (!Array.isArray(dados)) {
                throw new Error("Resposta inválida ao buscar alunos da turma.")
            }

            setAlunTurma(dados)
        } catch (erro) {
            console.error("Erro ao buscar alunos da turma:", erro)
        }
    } , [setAlunTurma, urlBancoDeDados])
    //buscar a agenda das live da turma
    const buscar_agenda_turma = useCallback((nome_turma , id_admin_turma)=>{
        fetch(`${urlBancoDeDados}/buscar_agenda_turma/${nome_turma}/${id_admin_turma}`)
        .then(res=>res.json())
        .then(dados=>{
            set_Dados_Agenda_Turma(dados)
        })
    } , [set_Dados_Agenda_Turma])
    //buscar os videos da turma
    const buscar_video_turma = useCallback((nome_turma , id_admin_turma)=>{
        fetch(`${urlBancoDeDados}/buscar_video_turma/${nome_turma}/${id_admin_turma}`)
        .then(res=> res.json())
        .then(dados=>{
            set_Dados_Biblioteca_Video_Turma(dados)
        })

    } , [set_Dados_Biblioteca_Video_Turma])

    // ALTERADO: Agora recebemos a 'turmaSelecionada' diretamente no clique
    const entrar_na_turma = (e, turmaSelecionada , setmostrarConteinerCurso) => {
        set_Tipo_Chat_Turma(true)
        const socketAtual = useUserStore.getState().socket;
        
        if(!turmaSelecionada.id_admin_Turma){
           
            setEstadoMenuMobila("normal")
        }
        else{
            setEstadoMenuMobila("turma")
        }
        
        setDadosTurma(turmaSelecionada)
        buscar_aluno_turma(turmaSelecionada.nome_Turma , turmaSelecionada.id_admin_Turma)
        buscar_agenda_turma(turmaSelecionada.nome_Turma , turmaSelecionada.id_admin_Turma)
        buscar_video_turma(turmaSelecionada.nome_Turma , turmaSelecionada.id_admin_Turma)
        setmostrarConteinerCurso(false)
            //sala_Turma
        console.log("✅ Entrando na sala de grupo:", turmaSelecionada.sala_Turma);
        //adicionar os dados da turma actual na store apos ao clique
        setDadosTurmaAtual(turmaSelecionada)
        // Chamando a ação com os dados EXCLUSIVOS da turma clicada
        DadosActive(
            e,
            turmaSelecionada.nome_Turma,          // nome
            turmaSelecionada.id_aluno_Turma,     // id do destino/turma
            turmaSelecionada.sala_Turma,         // a sala correta do Socket.io
            turmaSelecionada.foto_aluno_turma, // foto
            setChatAtivo, 
            socketAtual,
            dadosUsuario.id,
            dadosUsuario.nome,
            dadosUsuario.foto_usuario,
            ChatAtivo?.nossa_sala,               // Boa prática: passar a sala anterior se houver
            setMenssagemLida,
            setProdutoUsuarioChat, 
            setMostrarChat,
            urlBancoDeDados , 
            
            
            
        );
        if (!socketAtual?.connected) {
            useUserStore.getState().conectarSocket().catch((error) => {
                console.error("Não foi possível conectar ao chat da turma:", error)
                toast.error("A turma abriu, mas a ligação ao chat falhou. Verifique a internet e tente novamente.")
            })
        }
    };

    const dadosTurma = () => {
        if (!TurmaUsuario) return null;
        
        return TurmaUsuario.map((turma, index) => {
            const URLIMAGE_TURMA = `${urlBancoDeDados}/${turma.imagem_perfil_Turma}`;
            return (
                /* ALTERADO: Passando uma arrow function para enviar a 'turma' atual no clique */
                <div 
                    key={turma.id || index} 
                    className="widgetConteinerTurmaMenuTopScrollDados" 
                    onClick={(e) => entrar_na_turma(e, turma , setmostrarConteinerCurso)}
                >
                    <div className="widgetConteinerTurmaMenuTopScrollDadosIcone">
                        <img src={getUrlVideo(turma.imagem_perfil_Turma)} alt="" />
                    </div>
                    <div className="widgetConteinerTurmaMenuTopScrollDadosConteudo">
                        <b>{turma.nome_Turma}</b>
                        <li>aprenda ao seu ritmo</li>
                    </div>
                </div>
            );
        });
    };

    const condição_conteiner_curso = () => {
        const PerfilPadrao = URLIMAGE !== `${urlBancoDeDados}/none` ? URLIMAGE:Perfil
        const classePerfilPadrao = URLIMAGE !== `${urlBancoDeDados}/none` ? "widgetConteinerTurmaMenuTopIcone":"widgetConteinerTurmaMenuTopIcone IconePerfilPadraoMenuTurma"
        if (mostrar_conteiner_cursos) {
            return (
                <div className="widgetConteinerTurma">
                    <div className="widgetConteinerTurmaMenuTop">
                        <div className={classePerfilPadrao}>
                            <img src={PerfilPadrao} alt="" />
                        </div>
                        <div className="widgetConteinerTurmaMenuTopConteudo">
                            <b>{dadosUsuario.nome}</b>
                            <li>Faça bom proveito da sua formação</li>
                        </div>
                    </div>
                    <div className="widgetConteinerTurmaMenuTopScroll">
                        {dadosTurma()}
                    </div>
                </div>
            );
        }
        return null;
    };

    const ViewAba = () => {
        switch(viwChat){
            case "chat": return <GeralChat setViewChat={setViewChat}/>;
            case "amigo_chat": return <GeralChatAmigo setViewChat={setViewChat} />;
            case "conteiner7": return <Conteiner7 setViewChat={setViewChat} />;
            case "estado_usuario": return <GeralChatEstadoUser setViewChat={setViewChat} />

            default: return <GeralChat setViewChat={setViewChat} />;
        }
    };
    const condicao_conteiner_estado_e_turma = ()=>{
        switch(CONDICACAOMOSTRARESTADOETRURMAVIEWS){
            case true:
                return(
                    <GeralConteinerPrincipalLeftConteinerEstado setViewChat={setViewChat} />
                )
        }
    }
    return (
        <div className="GeralConteinerPrincipalLeft">
            {ViewAba()}
            <div className="widgetTurma" onClick={() => setmostrarConteinerCurso(!mostrar_conteiner_cursos)}>
                <svg xmlns="http://www.w3.org/2000/svg" fill="currentColor" className="bi bi-shop" viewBox="0 0 16 16">
                    <path d="M2.97 1.35A1 1 0 0 1 3.73 1h8.54a1 1 0 0 1 .76.35l2.609 3.044A1.5 1.5 0 0 1 16 5.37v.255a2.375 2.375 0 0 1-4.25 1.458A2.37 2.37 0 0 1 9.875 8 2.37 2.37 0 0 1 8 7.083 2.37 2.37 0 0 1 6.125 8a2.37 2.37 0 0 1-1.875-.917A2.375 2.375 0 0 1 0 5.625V5.37a1.5 1.5 0 0 1 .361-.976zm1.78 4.275a1.375 1.375 0 0 0 2.75 0 .5.5 0 0 1 1 0 1.375 1.375 0 0 0 2.75 0 .5.5 0 0 1 1 0 1.375 1.375 0 1 0 2.75 0V5.37a.5.5 0 0 0-.12-.325L12.27 2H3.73L1.12 5.045A.5.5 0 0 0 1 5.37v.255a1.375 1.375 0 0 0 2.75 0 .5.5 0 0 1 1 0M1.5 8.5A.5.5 0 0 1 2 9v6h1v-5a1 1 0 0 1 1-1h3a1 1 0 0 1 1 1v5h6V9a.5.5 0 0 1 1 0v6h.5a.5.5 0 0 1 0 1H.5a.5.5 0 0 1 0-1H1V9a.5.5 0 0 1 .5-.5M4 15h3v-5H4zm5-5a1 1 0 0 1 1-1h2a1 1 0 0 1 1 1v3a1 1 0 0 1-1 1h-2a1 1 0 0 1-1-1zm3 0h-2v3h2z"/>
                </svg>
            </div>
            <div className="widgetEstado" onClick={()=>{set_CONDICACAOMOSTRARESTADOETRURMAVIEWS(true)}}>
                <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" fill="currentColor" class="bi bi-radar" viewBox="0 0 16 16">
                <path d="M6.634 1.135A7 7 0 0 1 15 8a.5.5 0 0 1-1 0 6 6 0 1 0-6.5 5.98v-1.005A5 5 0 1 1 13 8a.5.5 0 0 1-1 0 4 4 0 1 0-4.5 3.969v-1.011A2.999 2.999 0 1 1 11 8a.5.5 0 0 1-1 0 2 2 0 1 0-2.5 1.936v-1.07a1 1 0 1 1 1 0V15.5a.5.5 0 0 1-1 0v-.518a7 7 0 0 1-.866-13.847"/>
                </svg>
            </div>
            {condição_conteiner_curso()}
            {condicao_conteiner_estado_e_turma()}
        </div>
    );
}