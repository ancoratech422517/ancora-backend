import { Component, lazy, Suspense, useState, useEffect, useLayoutEffect, useRef } from 'react'
import './App.css'
import Conteiner6 from "./conteinerPrincipal/conteiner6/conteiner6"
const Conteiner1 = lazy(() => import("./conteinerPrincipal/conteiner1/conteiner1"))
const Conteiner2 = lazy(() => import('./conteinerPrincipal/conteiner2/conteiner2'))
const Conteiner3 = lazy(() => import('./conteinerPrincipal/conteiner3/conteiner3'))
const Conteiner4 = lazy(() => import('./conteinerPrincipal/conteiner4/conteiner4'))
const Conteiner5 = lazy(() => import('./conteinerPrincipal/conteiner5/conteiner5'))
const CarteiraDigital = lazy(() => import('./conteinerPrincipal/conteiner5/CarteiraDigital'))
const AncoraAcademy = lazy(() => import('./conteinerPrincipal/academy/AncoraAcademy'))
const Conteiner8 = lazy(() => import('./conteinerPrincipal/conteiner8/conteiner8'))
import MenuConteinerLeft from './conteinerPrincipal/conteiner1/conteinerLeft/menuConteinerLeft'
import Conteiner_Animacao_Chamada_Grupo from './conteinerPrincipal/conteiner-animacao/conteiner-animacao-chamada/conteiner-animacao-chamada.jsx'
import { useUserStore } from './useUseSotore'
import { fetchComAuth } from './utils/api'
const ConteinerRightLive = lazy(() => import('./conteinerPrincipal/conteiner1/conteinerRight/ConteinerRightLive.jsx'))
import { CHAT_THEMES, DEFAULT_CHAT_THEME } from './conteinerPrincipal/conteiner1/conteinerRight/chatThemes'
import VoiceCallOverlay from './conteinerPrincipal/conteiner1/conteinerRight/VoiceCallOverlay'
const PublicAdPage = lazy(() => import('./conteinerPrincipal/conteiner3/PublicAdPage'))
import { getInitialTheme } from './utils/theme'
import { preparePrivateMediaStorage } from './utils/privateMediaStorage'
import ContainerLoading from './components/ContainerLoading'
import { ASSISTANT_CHAT_TYPE } from './conteinerPrincipal/assistente/assistantConfig'
import OfflineSyncIndicator from './components/OfflineSyncIndicator'
import ClassLessonPlayer from './conteinerPrincipal/conteiner1/conteinerRight/ClassLessonPlayer'

class ConteinerRenderErrorBoundary extends Component {
  state = { error: null }

  static getDerivedStateFromError(error) {
    return { error }
  }

  componentDidCatch(error, info) {
    console.error("Erro ao abrir o conteiner da Âncora:", error, info.componentStack)
  }

  render() {
    if (!this.state.error) return this.props.children

    return (
      <div className="conteiner-render-error" role="alert">
        <h2>Não foi possível abrir esta área</h2>
        <p>O erro foi registado no navegador. Volta ao início ou recarrega a plataforma.</p>
        <div className="conteiner-render-error-actions">
          <button type="button" onClick={() => this.props.onExit?.()}>Voltar ao início</button>
          <button type="button" onClick={() => window.location.reload()}>Recarregar</button>
        </div>
      </div>
    )
  }
}

function App() {
  const publicAdId = new URLSearchParams(window.location.search).get("ad")
  useLayoutEffect(() => {
    document.documentElement.dataset.theme = getInitialTheme();
  }, []);
  const { 
    dadosUsuario, 
    conectarSocket, 
    autenticarSocket,
    socket, setDados, 
    setNotificacoes , 
    limparSessaoLocal,
    urlBancoDeDados , 
    ativar , 
    setAtivar,
    estado_conteiner_live,
    Dados_Live_Ancora , 
    EstadoConteinerVideoTurmaExibir,
    set_EstadoConteinerVideoTurmaExibir,
    set_Dados_Video_Atual_Click,
    Dados_Video_Atual_Click,
    Dados_Biblioteca_Video_Turma,
    DadosTurmaAtual,
    EstadoChamadaGrupo,
    ChatAtivo,
    chatThemeId
  } = useUserStore()
  const [sessaoInicializada, setSessaoInicializada] = useState(false)
  const [navegacaoDuranteSessao, setNavegacaoDuranteSessao] = useState(false)
  const [aberturaVisivel, setAberturaVisivel] = useState(true)
  const navegacaoDuranteSessaoRef = useRef(false)
  const buscouNotificacoes = useRef(false)
  const jaChegouSessao = useRef(false)
  const chatThemePalette = CHAT_THEMES.find((theme) => theme.id === chatThemeId)
  const condicaoEstadoChamadaGrupo = ()=>{
    switch(EstadoChamadaGrupo){
      case true:
        return(
          <Conteiner_Animacao_Chamada_Grupo />
        )
    }

  }
  
  const condicaoEstadoConteinerTurmaVideoExibir = ()=>{
    switch(EstadoConteinerVideoTurmaExibir){
      case true:
        return(
          <ClassLessonPlayer
            lesson={Dados_Video_Atual_Click}
            lessons={Dados_Biblioteca_Video_Turma}
            classInfo={DadosTurmaAtual}
            onClose={() => set_EstadoConteinerVideoTurmaExibir(false)}
            onLessonChange={set_Dados_Video_Atual_Click}
          />
        )
    }
  }

  const condicaoEstadoMenuLiveAncora = ()=>{
    switch(estado_conteiner_live){
      case true:
        return(
          <ConteinerRightLive
            roomName={Dados_Live_Ancora.sala_Turma}
            nome_Turma={Dados_Live_Ancora.nome_Turma}
            id_admin_turma={Dados_Live_Ancora.id_admin_turma}
            agendaId={Dados_Live_Ancora.id_agenda_live}
          />
        )
    }
  }
  
  const containerAtual = sessaoInicializada || navegacaoDuranteSessao
    ? ativar
    : dadosUsuario?.id ? "conteiner1" : "conteiner6"
  const navegarParaConteiner = (container) => {
    if (!sessaoInicializada) {
      navegacaoDuranteSessaoRef.current = true
      setNavegacaoDuranteSessao(true)
    }
    setAtivar(container)
  }
  const assistantChatActive = containerAtual === "conteiner1"
    && ChatAtivo?.tipo_chat === ASSISTANT_CHAT_TYPE
  const academyActive = containerAtual === "academy"
  const walletActive = containerAtual === "wallet"

  useEffect(() => {
    preparePrivateMediaStorage().catch((error) => {
      console.error("Não foi possível preparar o armazenamento privado da Âncora:", error)
    })
  }, [])

  useEffect(() => {
    const handleAbertura = (event) => {
      if (event.data?.type !== 'ancora-opening-complete') return
      setAberturaVisivel(false)
    }
    window.addEventListener('message', handleAbertura)
    return () => window.removeEventListener('message', handleAbertura)
  }, [])

  useEffect(() => {
    if (!socket) return

    const handleNovoEstadoAmigo = (novoEstado) => {
      if (!novoEstado?.id || !novoEstado?.id_usuario) {
        console.error("Estado recebido via socket inválido:", novoEstado)
        return
      }

      useUserStore.setState((state) => {
        const estados = Array.isArray(state.DADOSESTADOAMIGO)
          ? state.DADOSESTADOAMIGO
          : []
        if (estados.some((estado) => String(estado?.id) === String(novoEstado.id))) {
          return state
        }
        return { DADOSESTADOAMIGO: [...estados, novoEstado] }
      })
    }

    socket.on("novo_estado_amigo", handleNovoEstadoAmigo)
    return () => socket.off("novo_estado_amigo", handleNovoEstadoAmigo)
  }, [socket])

  // --- BUSCA INICIAL DE NOTIFICAÇÕES ---
  useEffect(() => {
    if (dadosUsuario?.id && !buscouNotificacoes.current) {
      buscouNotificacoes.current = true
      console.log("Engenharia: Executando busca única de notificações...")

      fetchComAuth(`${urlBancoDeDados}/notificacoes/${dadosUsuario.id}`)
       .then(res => res.json())
       .then(dados => {
          if (Array.isArray(dados)) {
            setNotificacoes(dados)
          }
        })
       .catch(err => {
          console.error("Erro na busca inicial:", err)
        })
    }
  }, [dadosUsuario?.id, setNotificacoes, urlBancoDeDados])

  // --- LÓGICA DO WEBSOCKET ---
  useEffect(() => {
    if (!dadosUsuario?.id) return

    if (!socket?.connected) {
      console.log("Conectando WebSocket para o ID:", dadosUsuario.id)
      conectarSocket().catch((error) => {
        console.error("Não foi possível conectar o WebSocket:", error)
      })
      return
    }

    autenticarSocket()
  }, [dadosUsuario?.id, socket, conectarSocket, autenticarSocket])

  // --- CHECAGEM DE SESSÃO COM REFRESH TOKEN ---
  useEffect(() => {
    if (jaChegouSessao.current) return // SÓ RODA 1 VEZ
    jaChegouSessao.current = true

    async function checarSessao() {
      if (publicAdId) {
        return
      }
      const returnToWallet = new URLSearchParams(window.location.search).get("wallet_return") === "1"
      const cachedUser = useUserStore.getState().dadosUsuario
      if (!cachedUser?.id) setAtivar("conteiner6")

      if (!navigator.onLine && cachedUser?.id) {
        setSessaoInicializada(true)
        return
      }

      try {
        console.log("🔍 Verificando sessão...")
        const res = await fetchComAuth(`${urlBancoDeDados}/api/me`)

        if (res.ok) {
          const dados = await res.json()
          setDados(dados)
          if (!navegacaoDuranteSessaoRef.current) {
            setAtivar(returnToWallet ? "wallet" : "conteiner1")
          }
          console.log("✅ Sessão restaurada:", dados.nome)
        } else if (res.status === 401) {
          limparSessaoLocal()
          console.log("❌ Sem sessão ativa")
        } else if (!cachedUser?.id) {
          setAtivar("conteiner6")
        }
      } catch (err) {
        console.warn("Não foi possível validar a sessão com o servidor:", err)
        if (cachedUser?.id && err?.message !== "Sessão expirada" && !navegacaoDuranteSessaoRef.current) {
          setAtivar(returnToWallet ? "wallet" : "conteiner1")
        } else if (!cachedUser?.id || err?.message === "Sessão expirada") {
          setAtivar("conteiner6")
        }
      } finally {
        setSessaoInicializada(true)
      }
    }
    checarSessao()
  }, [limparSessaoLocal, publicAdId, setAtivar, setDados, urlBancoDeDados])

  const renderizar_conteiner = () => {
    switch(containerAtual) {
      case "conteiner1": return <Conteiner1 ativarConteiner={navegarParaConteiner} />
      case "conteiner2": return <Conteiner2 />
      case "conteiner3": return <Conteiner3 />
      case "conteiner4": return <Conteiner4 />
      case "conteiner8": return <Conteiner8 />
      case "conteiner5": return <Conteiner5 dadosUsuario={dadosUsuario} ativarConteiner={navegarParaConteiner} />
      case "wallet": return <CarteiraDigital onBack={() => setAtivar("conteiner5")} />
      case "academy": return <AncoraAcademy />
      case "conteiner6": return <Conteiner6 ativarConteiner={setAtivar} setConta={setAtivar} />
      default:
        return <Conteiner2 ativarConteiner={setAtivar} setConta={setAtivar} />
    }
  }

  if (publicAdId) {
    return (
      <>
        <Suspense fallback={<ContainerLoading className="container-loading-page" label="A carregar anúncio" />}>
          <PublicAdPage adId={publicAdId} />
        </Suspense>
      </>
    )
  }

  return (
    <>
      {aberturaVisivel && (
        <iframe
          className="ancora-opening"
          src="/ancora-opening.html"
          title="A iniciar a Âncora"
        />
      )}
      <section
        className={`conteinerPrincipal${assistantChatActive ? " assistantOpen" : ""}${academyActive ? " academyOpen" : ""}`}
        data-chat-theme-palette={
          chatThemeId !== DEFAULT_CHAT_THEME.id
            ? chatThemeId
            : undefined
        }
        style={chatThemePalette?.style}
      >
      <OfflineSyncIndicator />
      {containerAtual !== "conteiner6" && !academyActive && !walletActive && (
        <MenuConteinerLeft
          ativarConteiner={navegarParaConteiner}
          setDadosUsuario={setDados}
          activeContainer={containerAtual}
        />
      )}
      <div className="conteinerPrincipalConteudo">
        <Suspense fallback={<ContainerLoading overlay label="A carregar aba" />}>
          <ConteinerRenderErrorBoundary key={containerAtual} onExit={() => setAtivar("conteiner1")}>
            {renderizar_conteiner()}
          </ConteinerRenderErrorBoundary>
        </Suspense>
        <Suspense fallback={null}>
        {condicaoEstadoMenuLiveAncora()}
        {condicaoEstadoConteinerTurmaVideoExibir()}
        {condicaoEstadoChamadaGrupo()}
        </Suspense>
      </div>
        <VoiceCallOverlay />
      </section>
    </>
  )
}

export default App
