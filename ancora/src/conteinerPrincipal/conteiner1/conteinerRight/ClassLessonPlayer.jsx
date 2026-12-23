import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Bell,
  BookOpen,
  BadgeCheck,
  Check,
  ChevronDown,
  Code2,
  Eye,
  Expand,
  Heart,
  Home,
  ListVideo,
  LoaderCircle,
  Menu,
  MessageCircle,
  Play,
  Pause,
  Search,
  Send,
  SkipForward,
  Volume2,
  VolumeX,
  X,
  Copy,
  Maximize,
} from "lucide-react";
import { useUserStore } from "../../../useUseSotore";
import { fetchComAuth } from "../../../utils/api";
import ancoraLogo from "../../../assets/IMGPERFIL.png";
import defaultProfileImage from "../../../assets/img_fundo_vazio/perfil.png";
import "./ClassLessonPlayer.css";

const codeRunnerDocument = `
<!doctype html>
<html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval' blob:; worker-src blob:; connect-src 'none'; style-src 'unsafe-inline'">
<style>body{font:13px ui-monospace,monospace;color:#e5e7eb;background:#111827;margin:0;padding:12px;white-space:pre-wrap}#output{color:#d1fae5}</style>
</head><body><pre id="output">Execute o código para ver o resultado.</pre>
<script>
addEventListener("message",function(event){
 if(event.source!==parent||!event.data||event.data.type!=="run-lesson-code")return;
 var workerSource='onmessage=function(event){var wrote=false;function write(){wrote=true;var value=Array.from(arguments).map(function(item){try{return typeof item==="string"?item:JSON.stringify(item)}catch{return String(item)}}).join(" ");postMessage({kind:"line",value:value})}try{(new Function("console",event.data))({log:write,warn:write,error:write,info:write});if(!wrote)write("Código executado sem saída.");postMessage({kind:"done"})}catch(error){write("Erro: "+(error&&error.message||String(error)));postMessage({kind:"done"})}}';
 var workerUrl=URL.createObjectURL(new Blob([workerSource],{type:"text/javascript"})),worker=new Worker(workerUrl),finished=false;
 var outputLines=[];
 worker.onmessage=function(result){if(finished)return;if(result.data.kind==="line"){outputLines.push(result.data.value);if(outputLines.length>100)outputLines.shift();document.getElementById("output").textContent=outputLines.join("\\n");parent.postMessage({type:"lesson-code-output",value:result.data.value},"*");return}finished=true;worker.terminate();URL.revokeObjectURL(workerUrl)};
 worker.onerror=function(){if(finished)return;finished=true;worker.terminate();URL.revokeObjectURL(workerUrl);document.getElementById("output").textContent="Não foi possível executar este código.";parent.postMessage({type:"lesson-code-output",value:"Não foi possível executar este código."},"*")};
 worker.postMessage(event.data.code);
 setTimeout(function(){if(finished)return;finished=true;worker.terminate();URL.revokeObjectURL(workerUrl);document.getElementById("output").textContent="Execução interrompida após 2 segundos.";parent.postMessage({type:"lesson-code-output",value:"Execução interrompida após 2 segundos."},"*")},2000);
});
</script></body></html>`;

async function requestJson(url, options = {}) {
  const response = await fetchComAuth(url, { ...options, offlineQueue: false });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data?.error || data?.erro || "Não foi possível concluir o pedido.");
  }
  return data;
}

function getLessonId(lesson) {
  const value = lesson?.id_aula ?? lesson?.id;
  const parsed = Number(value);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}

function getLessonVideo(lesson) {
  return lesson?.url_video || lesson?.video_url || (typeof lesson === "string" ? lesson : "");
}

function formatDuration(seconds) {
  const value = Number(seconds);
  if (!Number.isFinite(value) || value <= 0) return "Vídeo";
  const minutes = Math.floor(value / 60);
  const remainingSeconds = Math.floor(value % 60);
  return `${minutes}:${String(remainingSeconds).padStart(2, "0")}`;
}

function formatDate(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat("pt", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function LessonAvatar({ photo, name }) {
  const validPhoto = typeof photo === "string" && photo.trim() && !/^(none|null)$/i.test(photo.trim());
  return (
    <span className="classLessonAvatar">
      <img src={validPhoto ? photo : defaultProfileImage} alt={validPhoto ? (name || "Perfil do utilizador") : "Perfil padrão"} />
    </span>
  );
}

function LessonPoster({ lesson, number, duration, compact = false }) {
  const title = lesson?.tema_video || lesson?.title || "Aula da turma";
  const moduleName = lesson?.modulo_aula || lesson?.module || "AULA";
  return (
    <span className={`classLessonPoster${compact ? " is-compact" : ""}`}>
      <Code2 className="classLessonPosterCode" aria-hidden="true" />
      <span className="classLessonPosterLabel">{moduleName}</span>
      <span className="classLessonPosterTitle">
        <b>{String(number).padStart(2, "0")}</b>
        <span>{title}</span>
      </span>
      {duration && <span className="classLessonPosterDuration">{duration}</span>}
    </span>
  );
}

const DEFAULT_MODULES = ["Fundamentos", "Lógica da loja", "Projeto"];

export default function ClassLessonPlayer({
  lesson: initialLesson,
  lessons = [],
  classInfo,
  onClose,
  onLessonChange,
}) {
  const backendUrl = useUserStore((state) => state.urlBancoDeDados);
  const currentUser = useUserStore((state) => state.dadosUsuario);
  const notifications = useUserStore((state) => state.notificacoes);
  const playerRef = useRef(null);
  const videoRef = useRef(null);
  const codeFrameRef = useRef(null);
  const viewedLessonsRef = useRef(new Set());
  const commentsRef = useRef(null);
  const playlistRef = useRef(null);
  const practiceRef = useRef(null);
  const searchInputRef = useRef(null);
  const [activeLesson, setActiveLesson] = useState(initialLesson);
  const [engagement, setEngagement] = useState({ views: 0, likes: 0, liked: false, comments: 0 });
  const [comments, setComments] = useState([]);
  const [commentsOffset, setCommentsOffset] = useState(0);
  const [hasMoreComments, setHasMoreComments] = useState(false);
  const [commentText, setCommentText] = useState("");
  const [loading, setLoading] = useState(Boolean(getLessonId(initialLesson)));
  const [loadingMore, setLoadingMore] = useState(false);
  const [sendingComment, setSendingComment] = useState(false);
  const [liking, setLiking] = useState(false);
  const [error, setError] = useState(
    () => getLessonId(initialLesson) ? "" : "Esta aula ainda não possui um identificador válido.",
  );
  const [commentError, setCommentError] = useState("");
  const [menuExpanded, setMenuExpanded] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [activeModule, setActiveModule] = useState("Todas");
  const [detailTab, setDetailTab] = useState("description");
  const [videoPlaying, setVideoPlaying] = useState(false);
  const [videoPaused, setVideoPaused] = useState(false);
  const [videoCurrentTime, setVideoCurrentTime] = useState(0);
  const [videoDuration, setVideoDuration] = useState(0);
  const [videoMuted, setVideoMuted] = useState(false);
  const [cinemaMode, setCinemaMode] = useState(false);
  const [descriptionExpanded, setDescriptionExpanded] = useState(false);
  const [starterCode, setStarterCode] = useState(
    () => initialLesson?.codigo_aula || initialLesson?.starter_code || "",
  );
  const [codeOutput, setCodeOutput] = useState([]);
  const [copied, setCopied] = useState(false);

  const lessonId = getLessonId(activeLesson);
  const lessonVideo = getLessonVideo(activeLesson);
  const sortedLessons = useMemo(
    () => [...lessons].sort((a, b) => {
      const aNumber = Number(a.numero_aula || a.lesson_number || 0);
      const bNumber = Number(b.numero_aula || b.lesson_number || 0);
      return aNumber - bNumber || (getLessonId(a) || 0) - (getLessonId(b) || 0);
    }),
    [lessons],
  );
  const moduleOptions = useMemo(() => {
    const actualModules = [...new Set(lessons
      .map((item) => item.modulo_aula || item.module || "")
      .map((item) => item.trim())
      .filter(Boolean))];
    const preferredModules = DEFAULT_MODULES.filter((item) => actualModules.includes(item));
    const extraModules = actualModules.filter((item) => !DEFAULT_MODULES.includes(item));
    const hasUncategorizedLessons = lessons.some((item) => !(item.modulo_aula || item.module || "").trim());
    return ["Todas", ...preferredModules, ...extraModules, ...(hasUncategorizedLessons ? ["Sem módulo"] : [])];
  }, [lessons]);
  const objectives = useMemo(
    () => (activeLesson?.objetivos_aula || activeLesson?.learning_points || "")
      .split(/\r?\n/)
      .map((item) => item.trim())
      .filter(Boolean),
    [activeLesson],
  );
  const filteredLessons = useMemo(() => {
    const query = search.trim().toLocaleLowerCase();
    return sortedLessons.filter((item) => {
      const itemModule = (item.modulo_aula || item.module || "").trim() || "Sem módulo";
      const matchesModule = activeModule === "Todas" || itemModule === activeModule;
      const matchesSearch = !query
        || (item.tema_video || item.title || "").toLocaleLowerCase().includes(query)
        || itemModule.toLocaleLowerCase().includes(query);
      return matchesModule && matchesSearch;
    });
  }, [activeModule, search, sortedLessons]);

  const apiUrl = useCallback((path) => `${backendUrl}/api/turma/aulas/${lessonId}${path}`, [backendUrl, lessonId]);

  const loadComments = useCallback(async (offset = 0, append = false) => {
    if (!lessonId) return;
    if (append) setLoadingMore(true);
    else setCommentError("");
    try {
      const data = await requestJson(apiUrl(`/comentarios?limit=50&offset=${offset}`));
      setComments((previous) => append ? [...previous, ...data.items] : data.items);
      setCommentsOffset(data.next_offset);
      setHasMoreComments(data.has_more);
      setEngagement((previous) => ({ ...previous, comments: data.total }));
    } catch (requestError) {
      setCommentError(requestError.message);
    } finally {
      if (append) setLoadingMore(false);
    }
  }, [apiUrl, lessonId]);

  const loadPlayerData = useCallback(async () => {
    if (!lessonId) return;
    try {
      const data = await requestJson(apiUrl("/interacoes"));
      setEngagement(data);
      await loadComments(0, false);
      if (!viewedLessonsRef.current.has(lessonId)) {
        viewedLessonsRef.current.add(lessonId);
        try {
          const viewData = await requestJson(apiUrl("/visualizacoes"), { method: "POST" });
          setEngagement((previous) => ({ ...previous, views: viewData.views }));
        } catch (viewError) {
          viewedLessonsRef.current.delete(lessonId);
          throw viewError;
        }
      }
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }, [apiUrl, lessonId, loadComments]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadPlayerData();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [loadPlayerData]);

  useEffect(() => {
    const onKeyDown = (event) => {
      if (event.key === "Escape") onClose();
    };
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [onClose]);

  useEffect(() => {
    const onMessage = (event) => {
      if (event.source !== codeFrameRef.current?.contentWindow || event.data?.type !== "lesson-code-output") return;
      setCodeOutput((previous) => [...previous, String(event.data.value).slice(0, 1000)].slice(-100));
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, []);

  const selectLesson = (nextLesson) => {
    setLoading(true);
    setError("");
    setCommentError("");
    setComments([]);
    setCommentsOffset(0);
    setHasMoreComments(false);
    setStarterCode(nextLesson?.codigo_aula || nextLesson?.starter_code || "");
    setDetailTab("description");
    setDescriptionExpanded(false);
    setVideoPlaying(false);
    setCodeOutput([]);
    setActiveLesson(nextLesson);
    onLessonChange?.(nextLesson);
    if (videoRef.current) {
      videoRef.current.pause();
      videoRef.current.currentTime = 0;
    }
  };

  const retryPlayerData = () => {
    setLoading(true);
    setError("");
    void loadPlayerData();
  };

  const sortedCurrentIndex = sortedLessons.findIndex((item) => getLessonId(item) === lessonId);
  const nextLesson = sortedCurrentIndex >= 0 ? sortedLessons[sortedCurrentIndex + 1] : null;

  const toggleLike = async () => {
    if (liking) return;
    const liked = !engagement.liked;
    const previous = engagement;
    setLiking(true);
    setEngagement((current) => ({
      ...current,
      liked,
      likes: Math.max(0, current.likes + (liked ? 1 : -1)),
    }));
    try {
      const data = await requestJson(apiUrl("/adoro"), {
        method: "PUT",
        body: JSON.stringify({ liked }),
      });
      setEngagement((current) => ({ ...current, liked: data.liked, likes: data.likes }));
    } catch (requestError) {
      setEngagement(previous);
      setError(requestError.message);
    } finally {
      setLiking(false);
    }
  };

  const submitComment = async (event) => {
    event.preventDefault();
    const body = commentText.trim();
    if (!body || sendingComment) return;
    setSendingComment(true);
    setCommentError("");
    try {
      const comment = await requestJson(apiUrl("/comentarios"), {
        method: "POST",
        body: JSON.stringify({ body }),
      });
      setComments((previous) => [comment, ...previous]);
      setEngagement((previous) => ({ ...previous, comments: previous.comments + 1 }));
      setCommentText("");
    } catch (requestError) {
      setCommentError(requestError.message);
    } finally {
      setSendingComment(false);
    }
  };

  const runCode = () => {
    setCodeOutput([]);
    codeFrameRef.current?.contentWindow?.postMessage(
      { type: "run-lesson-code", code: starterCode },
      "*",
    );
  };

  const copyCode = async () => {
    try {
      await navigator.clipboard.writeText(starterCode);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setError("Não foi possível copiar o código neste dispositivo.");
    }
  };

  const openFullscreen = async () => {
    try {
      if (!document.fullscreenElement) await videoRef.current?.requestFullscreen?.();
      else await document.exitFullscreen();
    } catch {
      setError("Não foi possível ativar o ecrã inteiro neste dispositivo.");
    }
  };

  const toggleVideoPlayback = async () => {
    const video = videoRef.current;
    if (!video) return;
    if (video.paused) {
      try {
        await video.play();
        setVideoPaused(false);
      } catch {
        setError("Não foi possível reproduzir este vídeo.");
      }
    } else {
      video.pause();
      setVideoPaused(true);
    }
  };

  const seekVideo = (value) => {
    const nextTime = Number(value);
    if (!videoRef.current || !Number.isFinite(nextTime)) return;
    videoRef.current.currentTime = nextTime;
    setVideoCurrentTime(nextTime);
  };

  const toggleVideoMute = () => {
    if (!videoRef.current) return;
    const muted = !videoRef.current.muted;
    videoRef.current.muted = muted;
    setVideoMuted(muted);
  };

  const description = activeLesson?.descricao_aula || activeLesson?.description || "";
  const duration = formatDuration(activeLesson?.duracao_segundos || activeLesson?.duration_seconds);
  const title = activeLesson?.tema_video || activeLesson?.title || "Aula";
  const courseTitle = classInfo?.nome_Turma || activeLesson?.nome_turma || "Curso da turma";
  const moduleName = activeLesson?.modulo_aula || activeLesson?.module || "Sem módulo";
  const lessonNumber = activeLesson?.numero_aula || activeLesson?.lesson_number || sortedCurrentIndex + 1;
  const notificationCount = Number(notifications?.[0]?.total_notificacao || 0);

  const handlePlay = () => {
    if (!lessonVideo) {
      setError("O vídeo desta aula não está disponível.");
      return;
    }
    setError("");
    setVideoPlaying(true);
  };

  const selectModule = (value) => {
    setActiveModule(value);
    playlistRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    if (window.innerWidth < 768) setMenuExpanded(false);
  };

  const activateNavItem = (item) => {
    if (item === "Início") {
      setActiveModule("Todas");
      setSearch("");
      selectLesson(sortedLessons[0] || activeLesson);
    } else if (item === "Aulas") {
      playlistRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    } else if (item === "Código") {
      setDetailTab("practice");
      practiceRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    } else if (item === "Pesquisar") {
      searchInputRef.current?.focus();
      searchInputRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
    } else {
      setMenuExpanded((expanded) => !expanded);
    }
    if (window.innerWidth < 768 && item !== "Módulos" && item !== "Pesquisar") setMenuExpanded(false);
  };

  return (
    <div className="classLessonPlayer" ref={playerRef} role="dialog" aria-modal="true" aria-label={`Aula ${title}`}>
      <header className="classLessonHeader">
        <div className="classLessonHeaderBrand">
          <button type="button" className="classLessonIconButton" onClick={() => setMenuExpanded((expanded) => !expanded)} aria-label="Menu">
            <Menu size={20} />
          </button>
          <button type="button" className="classLessonBrand" onClick={() => activateNavItem("Início")} aria-label="Âncora Ecommerce — início">
            <img className="classLessonBrandMark" src={ancoraLogo} alt="Âncora" />
            <span className="classLessonBrandText"><b>Âncora<span>.</span></b><small>Ecommerce</small></span>
          </button>
        </div>
        <form className="classLessonHeaderSearch" onSubmit={(event) => {
          event.preventDefault();
          playlistRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
        }}>
          <input ref={searchInputRef} value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Pesquisar aulas" aria-label="Pesquisar aulas" />
          {search && <button type="button" aria-label="Limpar pesquisa" onClick={() => setSearch("")}><X size={18} /></button>}
          <button type="submit" aria-label="Pesquisar"><Search size={19} /></button>
        </form>
        <div className="classLessonHeaderActions">
          <div className="classLessonNotificationWrap">
            <button type="button" className="classLessonIconButton classLessonNotificationButton" onClick={() => setNotificationsOpen((open) => !open)} aria-label="Notificações">
              <Bell size={20} />
              {notificationCount > 0 && <span>{notificationCount}</span>}
            </button>
            {notificationsOpen && (
              <div className="classLessonNotifications">
                <b>Notificações</b>
                {notifications?.length ? notifications.slice(0, 4).map((item, index) => (
                  <p key={item.id || index}>{item.mensagem || item.conteudo || item.texto || "Nova notificação"}</p>
                )) : <p>Não há notificações novas.</p>}
              </div>
            )}
          </div>
          <button type="button" className="classLessonAccount" aria-label="A tua conta">
            <LessonAvatar photo={currentUser?.foto_usuario} name={currentUser?.nome || "Â"} />
          </button>
        </div>
      </header>

      <div className={`classLessonBody${menuExpanded ? " is-menu-expanded" : ""}`}>
        <nav className="classLessonNav" aria-label="Navegação da academia">
          {menuExpanded && (
            <div className="classLessonExpandedNav">
              <div className="classLessonExpandedNavBrand">
                <img className="classLessonBrandMark" src={ancoraLogo} alt="Âncora" />
                <b>Âncora<span>.</span></b>
                <button type="button" className="classLessonIconButton classLessonNavClose" onClick={() => setMenuExpanded(false)} aria-label="Fechar menu"><X size={18} /></button>
              </div>
              <button type="button" className="classLessonNavLink" onClick={() => activateNavItem("Início")}><Home size={20} />Início</button>
              <button type="button" className="classLessonNavLink" onClick={() => activateNavItem("Aulas")}><ListVideo size={20} />Todas as aulas</button>
              <button type="button" className="classLessonNavLink" onClick={() => activateNavItem("Código")}><Code2 size={20} />Praticar código</button>
              <hr />
              <h2>{courseTitle}</h2>
              {moduleOptions.map((item) => {
                const count = item === "Todas"
                  ? lessons.length
                  : lessons.filter((lessonItem) => ((lessonItem.modulo_aula || lessonItem.module || "").trim() || "Sem módulo") === item).length;
                return (
                  <button type="button" key={item} className={`classLessonModuleLink${activeModule === item ? " is-active" : ""}`} onClick={() => selectModule(item)}>
                    <span>{item}</span><b>{count}</b>
                  </button>
                );
              })}
              <hr />
              <p className="classLessonNavCaption">Aulas, prática e conversas com a tua turma num só lugar.</p>
              <button type="button" className="classLessonNavExit" onClick={onClose}>Voltar à turma</button>
            </div>
          )}
          <div className="classLessonCollapsedNav">
              <button type="button" className="classLessonRailLink" onClick={() => activateNavItem("Início")} aria-label="Início"><Home size={20} /></button>
              <button type="button" className="classLessonRailLink" onClick={() => activateNavItem("Aulas")} aria-label="Aulas"><ListVideo size={20} /></button>
              <button type="button" className={`classLessonRailLink${detailTab === "practice" ? " is-active" : ""}`} onClick={() => activateNavItem("Código")} aria-label="Código"><Code2 size={20} /></button>
              <button type="button" className="classLessonRailLink" onClick={() => activateNavItem(window.innerWidth < 768 ? "Pesquisar" : "Módulos")} aria-label={window.innerWidth < 768 ? "Pesquisar" : "Módulos"}>
                <BookOpen className="classLessonDesktopNavIcon" size={20} />
                <Search className="classLessonMobileNavIcon" size={20} />
              </button>
          </div>
        </nav>

        <main className="classLessonMain">
          <div className={`classLessonGrid${cinemaMode ? " is-cinema" : ""}`}>
            <section className="classLessonContent">
              <div className="classLessonHero">
                {videoPlaying ? (
                  <div className="classLessonVideoFrame">
                    <video
                      ref={videoRef}
                      key={lessonId || lessonVideo}
                      src={lessonVideo}
                      autoPlay
                      playsInline
                      preload="metadata"
                      aria-label={title}
                      onPlay={() => setVideoPaused(false)}
                      onPause={() => setVideoPaused(true)}
                      onLoadedMetadata={(event) => setVideoDuration(Number(event.currentTarget.duration) || 0)}
                      onTimeUpdate={(event) => setVideoCurrentTime(Number(event.currentTarget.currentTime) || 0)}
                      onEnded={() => {
                        setVideoPaused(true);
                        setVideoCurrentTime(0);
                      }}
                    />
                    <div className="classLessonCustomControls">
                      <button type="button" onClick={toggleVideoPlayback} aria-label={videoPaused ? "Reproduzir" : "Pausar"}>
                        {videoPaused ? <Play size={18} fill="currentColor" /> : <Pause size={18} fill="currentColor" />}
                      </button>
                      <input
                        type="range"
                        min="0"
                        max={videoDuration || 0}
                        step="0.1"
                        value={Math.min(videoCurrentTime, videoDuration || 0)}
                        onChange={(event) => seekVideo(event.target.value)}
                        aria-label="Posição do vídeo"
                        style={{ "--lesson-progress": `${videoDuration ? (videoCurrentTime / videoDuration) * 100 : 0}%` }}
                      />
                      <span>{formatDuration(videoCurrentTime)} / {formatDuration(videoDuration)}</span>
                      <button type="button" onClick={toggleVideoMute} aria-label={videoMuted ? "Ativar som" : "Desativar som"}>
                        {videoMuted ? <VolumeX size={18} /> : <Volume2 size={18} />}
                      </button>
                      <button
                        type="button"
                        className={cinemaMode ? "is-active" : ""}
                        onClick={() => setCinemaMode((active) => !active)}
                        aria-label="Modo cinema"
                        aria-pressed={cinemaMode}
                      >
                        <Expand size={18} />
                      </button>
                      <button type="button" onClick={openFullscreen} aria-label="Ecrã inteiro"><Maximize size={18} /></button>
                    </div>
                  </div>
                ) : (
                  <button type="button" className="classLessonHeroPlay" onClick={handlePlay} aria-label={`Reproduzir Aula ${String(lessonNumber).padStart(2, "0")} — ${title}`}>
                    <LessonPoster lesson={activeLesson} number={lessonNumber} duration={duration} />
                    <span className="classLessonPlayButton"><Play size={34} fill="currentColor" /></span>
                  </button>
                )}
              </div>

              <h1 className="classLessonTitle">Aula {String(lessonNumber).padStart(2, "0")} — {title}</h1>
              <section className="classLessonHeading">
                <div className="classLessonInstructor">
                  <LessonAvatar photo={classInfo?.foto_admin} name={classInfo?.nome_admin || "Â"} />
                  <div>
                    <b>{classInfo?.nome_admin || "Âncora Ecommerce"} <BadgeCheck size={15} /></b>
                    <span>{courseTitle} · {moduleName}</span>
                  </div>
                  <button type="button" className="classLessonActionButton classLessonQueueShortcut" onClick={() => playlistRef.current?.scrollIntoView({ behavior: "smooth", block: "start" })}>Ver playlist</button>
                </div>
                <div className="classLessonActions">
                  <div className="classLessonViewCount" title="Total de visualizações desta aula">
                    <Eye size={18} />
                    <b>{engagement.views}</b>
                    <span>{engagement.views === 1 ? "visualização" : "visualizações"}</span>
                  </div>
                  <button type="button" className={`classLessonActionButton${engagement.liked ? " is-liked" : ""}`} onClick={toggleLike} disabled={loading || liking} aria-pressed={engagement.liked}>
                    {liking ? <LoaderCircle size={17} className="classLessonSpinner" /> : <Heart size={17} fill={engagement.liked ? "currentColor" : "none"} />}
                    <span>Adoro</span>{engagement.likes > 0 && <b>{engagement.likes}</b>}
                  </button>
                  <button type="button" className="classLessonActionButton" onClick={() => commentsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" })}>
                    <MessageCircle size={17} /><span>Comentários</span>
                  </button>
                  <button type="button" className="classLessonActionButton" onClick={() => {
                    setDetailTab("practice");
                    practiceRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
                  }}>
                    <Code2 size={17} /><span>Praticar código</span>
                  </button>
                  {nextLesson && <button type="button" className="classLessonActionButton classLessonNextButton" onClick={() => selectLesson(nextLesson)}>Seguinte <SkipForward size={17} /></button>}
                </div>
              </section>

            {error && (
              <div className="classLessonError" role="alert">
                <span>{error}</span>
                <button type="button" onClick={retryPlayerData}>Tentar novamente</button>
              </div>
            )}

            <section className="classLessonDetails" ref={practiceRef}>
              <div className="classLessonTabs" role="tablist" aria-label="Detalhes da aula">
                <button type="button" role="tab" aria-selected={detailTab === "description"} className={detailTab === "description" ? "is-selected" : ""} onClick={() => setDetailTab("description")}>
                  Descrição
                </button>
                <button type="button" role="tab" aria-selected={detailTab === "practice"} className={detailTab === "practice" ? "is-selected" : ""} onClick={() => setDetailTab("practice")}>
                  <Code2 size={16} /> Praticar código
                </button>
              </div>
              {detailTab === "description" ? (
                <div className="classLessonDescription">
                  <p className="classLessonDescriptionMeta">{moduleName} <span>·</span> Aula {String(lessonNumber).padStart(2, "0")}</p>
                  <p className={descriptionExpanded ? "" : "is-collapsed"}>
                    {description || "O administrador ainda não adicionou uma descrição para esta aula."}
                  </p>
                  {objectives.length > 0 && (
                    <ul>{objectives.map((objective, index) => <li key={`${index}-${objective}`}>{objective}</li>)}</ul>
                  )}
                  {description.length > 180 && (
                    <button type="button" className="classLessonTextButton" onClick={() => setDescriptionExpanded((expanded) => !expanded)}>
                      {descriptionExpanded ? "Mostrar menos" : "Mostrar mais"} <ChevronDown size={16} />
                    </button>
                  )}
                </div>
              ) : (
                <div className="classLessonPractice">
                  <div className="classLessonPracticeToolbar">
                    <span><Code2 size={16} /> aula{String(lessonNumber).padStart(2, "0")}.js</span>
                    <span>Executa o código no ambiente isolado desta página.</span>
                    <button type="button" onClick={copyCode} aria-label="Copiar código">{copied ? <Check size={16} /> : <Copy size={16} />}</button>
                  </div>
                  <textarea
                    value={starterCode}
                    onChange={(event) => setStarterCode(event.target.value)}
                    spellCheck="false"
                    aria-label="Editor de código da aula"
                    placeholder={"// O professor ainda não adicionou código de prática.\nconsole.log('Olá, turma!');"}
                  />
                  <div className="classLessonPracticeFooter">
                    <span>{codeOutput.length ? "Resultado da execução" : "O código é executado num frame isolado, sem acesso à sessão."}</span>
                    <button type="button" onClick={runCode}><Play size={15} fill="currentColor" /> Executar</button>
                  </div>
                  {codeOutput.length > 0 && <pre className="classLessonCodeOutput">{codeOutput.join("\n")}</pre>}
                  <iframe
                    ref={codeFrameRef}
                    title="Ambiente isolado para executar o código da aula"
                    sandbox="allow-scripts"
                    srcDoc={codeRunnerDocument}
                    className="classLessonCodeRunner"
                    aria-hidden="true"
                    tabIndex={-1}
                  />
                </div>
              )}
            </section>

            <section className="classLessonComments" ref={commentsRef}>
              <div className="classLessonCommentsHeading">
                <div><MessageCircle size={19} /><h2>Comentários</h2><span>{engagement.comments}</span></div>
                <p>Partilha uma dúvida ou ajuda os teus colegas.</p>
              </div>
              <form className="classLessonCommentForm" onSubmit={submitComment}>
                <LessonAvatar photo={currentUser?.foto_usuario} name={currentUser?.nome} />
                <div className="classLessonCommentFields">
                  <input aria-label="O teu nome" value={currentUser?.nome || "A tua conta"} readOnly />
                  <label className="sr-only" htmlFor="class-lesson-comment">Escreve um comentário</label>
                  <textarea
                    id="class-lesson-comment"
                    value={commentText}
                    onChange={(event) => setCommentText(event.target.value)}
                    maxLength={1000}
                    placeholder="Adiciona um comentário…"
                    rows={2}
                  />
                </div>
                <button type="submit" disabled={!commentText.trim() || sendingComment} aria-label="Publicar comentário">
                  {sendingComment ? <LoaderCircle size={17} className="classLessonSpinner" /> : <Send size={17} />}
                </button>
              </form>
              {commentError && <p className="classLessonInlineError" role="alert">{commentError}</p>}
              <div className="classLessonCommentList">
                {loading ? (
                  <div className="classLessonLoading"><LoaderCircle size={20} className="classLessonSpinner" /> A carregar comentários...</div>
                ) : comments.length ? comments.map((comment) => (
                  <article className="classLessonComment" key={comment.id}>
                    <LessonAvatar photo={comment.photo} name={comment.author} />
                    <div>
                      <div className="classLessonCommentMeta"><b>{comment.author}</b><time>{formatDate(comment.created_at)}</time></div>
                      <p>{comment.body}</p>
                    </div>
                  </article>
                )) : <p className="classLessonEmpty">Ainda não há comentários. Sê o primeiro a comentar.</p>}
              </div>
              {hasMoreComments && (
                <button type="button" className="classLessonLoadMore" onClick={() => loadComments(commentsOffset, true)} disabled={loadingMore}>
                  {loadingMore ? <LoaderCircle size={16} className="classLessonSpinner" /> : null}
                  Carregar mais comentários
                </button>
              )}
              {commentError && <button type="button" className="classLessonTextButton" onClick={() => loadComments(0, false)}>Tentar carregar novamente</button>}
            </section>
            </section>

            <aside className="classLessonPlaylist" ref={playlistRef} aria-label="Aulas seguintes">
              <div className="classLessonModuleFilters" aria-label="Filtrar por módulo">
                {moduleOptions.map((item) => (
                  <button type="button" key={item} className={activeModule === item ? "is-active" : ""} onClick={() => setActiveModule(item)}>{item}</button>
                ))}
              </div>
              <h2>A seguir <span>·</span> {courseTitle}</h2>
              <div className="classLessonPlaylistList">
                {filteredLessons.length ? filteredLessons.map((item, index) => {
                  const itemId = getLessonId(item);
                  const active = itemId === lessonId;
                  const itemNumber = item.numero_aula || item.lesson_number || index + 1;
                  const itemDuration = formatDuration(item.duracao_segundos || item.duration_seconds);
                  const itemModule = (item.modulo_aula || item.module || "").trim() || "Sem módulo";
                  return (
                    <button
                      type="button"
                      key={itemId || `${item.tema_video}-${index}`}
                      className={`classLessonPlaylistItem${active ? " is-active" : ""}`}
                      onClick={() => selectLesson(item)}
                    >
                      <LessonPoster lesson={item} number={itemNumber} duration={itemDuration} compact />
                      <span className="classLessonPlaylistText">
                        <b>Aula {String(itemNumber).padStart(2, "0")} — {item.tema_video || item.title || "Aula sem título"}</b>
                        <small>{classInfo?.nome_admin || "Âncora Ecommerce"}</small>
                        <span className="classLessonPlaylistMeta">{itemModule} · {itemDuration}{active && <i>· A reproduzir</i>}</span>
                      </span>
                      <span className="classLessonPlaylistViews" title="Total de visualizações"><Eye size={14} />{active ? engagement.views : (item.visualizacoes || 0)}</span>
                    </button>
                  );
                }) : <p className="classLessonEmpty">Nenhuma aula encontrada neste módulo.</p>}
              </div>
            </aside>
          </div>
        </main>
      </div>
    </div>
  );
}
