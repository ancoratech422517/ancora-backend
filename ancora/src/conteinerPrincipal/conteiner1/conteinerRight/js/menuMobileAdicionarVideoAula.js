import axios from 'axios';
import { useUserStore } from "../../../../useUseSotore";
import { fetchComAuth } from "../../../../utils/api";

export async function MenuMobileAdicionarVideoAula(nome_turma, id_admin_turma, setProgresso, setEstadoProgresso, setTextoProgresso, setOutroSvg, setEstadoConteinerAdicionarVideo) {
    const URLBACKEND = useUserStore.getState().urlBancoDeDados;
    const mySocket = useUserStore.getState().socket;
    const tema_video = document.getElementById("tema_video").value;
    const inputVideo = document.getElementById("video");
    const numeroAulaValue = document.getElementById("numero_aula")?.value.trim() || "";
    const moduloAula = document.getElementById("modulo_aula")?.value.trim() || "";
    const descricaoAula = document.getElementById("descricao_aula")?.value.trim() || "";
    const objetivosAula = document.getElementById("objetivos_aula")?.value.trim() || "";
    const codigoAula = document.getElementById("codigo_aula")?.value || "";

    if (tema_video.trim() === "" || !inputVideo.files || inputVideo.files.length === 0) {
        alert("Preencha o tema e selecione um vídeo.");
        return;
    }

    const arquivo = inputVideo.files[0];

    try {
        setEstadoProgresso(true);
        setTextoProgresso("Enviando vídeo...");

        const parametrosAssinatura = new URLSearchParams({
            id_admin_turma: String(id_admin_turma),
            nome_turma,
        });
        const respostaAssinatura = await fetchComAuth(
            `${URLBACKEND}/gerar_assinatura?${parametrosAssinatura}`,
            { method: "GET", offlineQueue: false },
        );
        const dadosAssinatura = await respostaAssinatura.json().catch(() => ({}));
        if (!respostaAssinatura.ok) {
            throw new Error(
                dadosAssinatura?.erro
                    || dadosAssinatura?.error?.message
                    || "Não foi possível preparar o upload do vídeo.",
            );
        }
        if (
            !dadosAssinatura.api_key
            || !dadosAssinatura.signature
            || !dadosAssinatura.timestamp
            || !dadosAssinatura.cloud_name
        ) {
            throw new Error("O servidor devolveu uma assinatura de upload incompleta.");
        }

        const formData = new FormData();
        formData.append("file", arquivo);
        formData.append("api_key", dadosAssinatura.api_key);
        formData.append("timestamp", String(dadosAssinatura.timestamp));
        formData.append("signature", dadosAssinatura.signature);
        formData.append("folder", "video_aulas");

        const cloudinaryResponse = await axios.post(
            `https://api.cloudinary.com/v1_1/${dadosAssinatura.cloud_name}/video/upload`,
            formData,
            {
                onUploadProgress: (progressEvent) => {
                    const percentCompleted = progressEvent.total
                        ? Math.round((progressEvent.loaded * 100) / progressEvent.total)
                        : 0;
                    setProgresso(percentCompleted);
                }
            }
        );

        const videoUrl = cloudinaryResponse.data.secure_url;

        setTextoProgresso("Registrando aula...");
        const respostaAula = await fetchComAuth(`${URLBACKEND}/registrar_aula`, {
            method: "POST",
            body: JSON.stringify({
                nome_turma,
                id_admin_turma,
                tema_video,
                video_url: videoUrl,
                numero_aula: numeroAulaValue || null,
                modulo_aula: moduloAula,
                descricao_aula: descricaoAula,
                objetivos_aula: objetivosAula,
                codigo_aula: codigoAula,
                duracao_segundos: Number.isFinite(cloudinaryResponse.data.duration)
                    ? Math.round(cloudinaryResponse.data.duration)
                    : null,
            }),
        });
        if (!respostaAula.ok) {
            const erroAula = await respostaAula.json().catch(() => ({}));
            throw new Error(
                erroAula?.erro
                    || erroAula?.error?.message
                    || erroAula?.error
                    || erroAula?.mensagem
                    || "Não foi possível registar a aula.",
            );
        }

        // O registo pode ser concluído mesmo quando o evento Socket.IO não chega
        // (por exemplo, se o utilizador não estiver na sala ou a ligação cair).
        // Atualizar diretamente a partir da resposta da API evita depender desse evento.
        const respostaBiblioteca = await fetchComAuth(
            `${URLBACKEND}/buscar_video_turma/${encodeURIComponent(nome_turma)}/${encodeURIComponent(String(id_admin_turma))}`,
            { method: "GET", offlineQueue: false },
        );
        if (respostaBiblioteca.ok) {
            const dadosBiblioteca = await respostaBiblioteca.json();
            useUserStore.getState().set_Dados_Biblioteca_Video_Turma(
                    Array.isArray(dadosBiblioteca) ? dadosBiblioteca : [],
            );
        } else {
            console.warn("A aula foi registada, mas a biblioteca não pôde ser recarregada.");
        }

        // 4. Finalização visual
        setTextoProgresso("Aula adicionada com sucesso!");
        setOutroSvg(true);
        ["tema_video", "numero_aula", "modulo_aula", "descricao_aula", "objetivos_aula", "codigo_aula", "video"]
            .forEach((id) => {
                const field = document.getElementById(id);
                if (field) field.value = "";
            });
        
        // Notifica via socket
        mySocket.emit("buscar_nova_aula", { nome_turma, id_admin_turma });

        setTimeout(() => {
            setEstadoProgresso(false);
            setOutroSvg(false);
            setEstadoConteinerAdicionarVideo(false);
            setProgresso(0);
            setTextoProgresso("Aguarde...");
        }, 2000);

    } catch (error) {
        console.error("Erro no fluxo de upload:", error);
        const mensagemErro = error.response?.data?.erro
            || error.response?.data?.error?.message
            || error.message
            || "Erro de conexão";
        alert("Falha no envio: " + mensagemErro);
        setEstadoProgresso(false);
    }
}