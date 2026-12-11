import { useState } from "react";
import { useUserStore } from "../../useUseSotore";
import "./css/Conteiner6WindowBoxLogin.css";
import Logo from "../../assets/IMGPERFIL.png";
import { Login } from "./js/Conteiner6WindowBoxLogin";
import {
    ConfirmarRegistro,
    Registro,
} from "./js/Conteiner6WindowBoxRegistro";
import { fetchComAuth, setAccessToken } from "../../utils/api";
import ContainerLoading from "../../components/ContainerLoading";
import Erro from "../components/conteinerSvg/erro";

export default function Conteiner6WindowBoxLogin({ ativarConteiner }) {
    const setDados = useUserStore((state) => state.setDados);
    const URL_BACKEND_ANCORA = useUserStore((state) => state.urlBancoDeDados);
    const codigoConviteInicial = new URLSearchParams(window.location.search).get("convite") || "";

    const [activeView, setActiveView] = useState(codigoConviteInicial ? "register" : "login");
    const [registerStep, setRegisterStep] = useState("details");
    const [forgotStep, setForgotStep] = useState("email");
    const [officialLoginStep, setOfficialLoginStep] = useState("request");
    const [isLoading, setIsLoading] = useState(false);
    const [registerEmail, setRegisterEmail] = useState("");
    const [erro, setErro] = useState("");
    const [feedback, setFeedback] = useState("");
    const [avatarPreview, setAvatarPreview] = useState("");

    const mensagemErro = erro && erro !== "False" ? erro : "";
    const limparMensagens = () => {
        setErro("");
        setFeedback("");
    };

    const handleLogin = async (event) => {
        event.preventDefault();
        if (isLoading) return;
        setIsLoading(true);
        try {
            await Login(ativarConteiner, setDados, setErro);
        } finally {
            setIsLoading(false);
        }
    };

    const handleOfficialLoginRequest = async (event) => {
        event.preventDefault();
        if (isLoading) return;
        limparMensagens();
        setIsLoading(true);
        try {
            const resposta = await fetchComAuth(
                `${URL_BACKEND_ANCORA}/api/auth/official-store/request-code`,
                {
                    method: "POST",
                    body: JSON.stringify({ email: "ancoranew18@gmail.com" }),
                },
            );
            const resultado = await resposta.json();
            if (!resposta.ok || resultado.status !== true) {
                throw new Error(resultado.message || "Não foi possível enviar o código.");
            }
            setOfficialLoginStep("verify");
            setFeedback(resultado.message);
        } catch (error) {
            setErro(error.message || "Não foi possível enviar o código.");
        } finally {
            setIsLoading(false);
        }
    };

    const handleOfficialLoginConfirm = async (event) => {
        event.preventDefault();
        if (isLoading) return;
        limparMensagens();
        setIsLoading(true);
        try {
            const codigo = document.getElementById("official-store-code").value.trim();
            const resposta = await fetchComAuth(
                `${URL_BACKEND_ANCORA}/api/auth/official-store/confirm`,
                {
                    method: "POST",
                    body: JSON.stringify({
                        email: "ancoranew18@gmail.com",
                        codigo,
                    }),
                },
            );
            const resultado = await resposta.json();
            if (!resposta.ok || resultado.status !== "True") {
                throw new Error(resultado.message || "Código inválido ou expirado.");
            }
            setAccessToken(resultado.access_token, resultado.expires_in);
            const dadosUsuario = { ...resultado };
            delete dadosUsuario.access_token;
            delete dadosUsuario.expires_in;
            setDados(dadosUsuario);
            ativarConteiner("conteiner1");
        } catch (error) {
            setErro(error.message || "Não foi possível iniciar sessão.");
        } finally {
            setIsLoading(false);
        }
    };

    const handleRegister = async (event) => {
        event.preventDefault();
        if (isLoading) return;
        limparMensagens();
        setIsLoading(true);
        try {
            if (registerStep === "details") {
                const email = document.getElementById("register-email").value.trim().toLowerCase();
                const codigoEnviado = await Registro(setIsLoading, setErro);
                if (codigoEnviado) {
                    setRegisterEmail(email);
                    setRegisterStep("verify");
                    setFeedback("Enviámos um código de 6 dígitos para o seu email.");
                }
                return;
            }

            const email = registerEmail.trim().toLowerCase();
            const codigo = document.getElementById("register-code").value.trim();
            await ConfirmarRegistro(email, codigo);
            setActiveView("login");
            setRegisterStep("details");
            setFeedback("Email confirmado e conta criada. Já pode iniciar sessão.");
        } catch (error) {
            setErro(error.message || "Não foi possível confirmar o registo.");
        } finally {
            setIsLoading(false);
        }
    };

    const handleResetRequest = async (event) => {
        event.preventDefault();
        if (isLoading) return;
        limparMensagens();
        setIsLoading(true);
        try {
            const email = document.getElementById("reset-email").value.trim().toLowerCase();
            const resposta = await fetchComAuth(
                `${URL_BACKEND_ANCORA}/api/auth/password-reset/request`,
                {
                    method: "POST",
                    body: JSON.stringify({ email }),
                },
            );
            const resultado = await resposta.json();
            if (!resposta.ok || resultado.status !== true) {
                throw new Error(resultado.message || "Não foi possível solicitar a recuperação.");
            }
            setForgotStep("verify");
            setFeedback(resultado.message);
        } catch (error) {
            setErro(error.message || "Não foi possível solicitar a recuperação.");
        } finally {
            setIsLoading(false);
        }
    };

    const handleResetPassword = async (event) => {
        event.preventDefault();
        if (isLoading) return;
        limparMensagens();
        const senha = document.getElementById("reset-password").value;
        const confirmarSenha = document.getElementById("reset-confirm").value;
        if (senha !== confirmarSenha) {
            setErro("As senhas não coincidem.");
            return;
        }

        setIsLoading(true);
        try {
            const email = document.getElementById("reset-email").value.trim().toLowerCase();
            const codigo = document.getElementById("reset-code").value.trim();
            const resposta = await fetchComAuth(
                `${URL_BACKEND_ANCORA}/api/auth/password-reset/confirm`,
                {
                    method: "POST",
                    body: JSON.stringify({ email, codigo, senha }),
                },
            );
            const resultado = await resposta.json();
            if (!resposta.ok || resultado.status !== true) {
                throw new Error(resultado.message || "Não foi possível atualizar a senha.");
            }
            setActiveView("login");
            setForgotStep("email");
            setFeedback("Senha atualizada. Já pode iniciar sessão.");
        } catch (error) {
            setErro(error.message || "Não foi possível atualizar a senha.");
        } finally {
            setIsLoading(false);
        }
    };

    const abrirVista = (view) => {
        setActiveView(view);
        limparMensagens();
    };

    return (
        <>
            <div className="container_form">
                {mensagemErro && (
                    <div className="Menssagem-log" role="alert">
                        <Erro /> {mensagemErro}
                    </div>
                )}
                {feedback && (
                    <div className="auth-feedback" role="status">
                        {feedback}
                    </div>
                )}
                <div className="Conteiner_form_Icone_ancora">
                    <img src={Logo} alt="Âncora" />
                </div>
                <div className="logo">
                    <h1>Bem-vindo</h1>
                    <p>Acesse sua conta ou crie uma nova</p>
                </div>

                {!["forgot", "official-store"].includes(activeView) && (
                    <div className="tabs">
                        <button
                            type="button"
                            className={`tab ${activeView === "login" ? "active" : ""}`}
                            onClick={() => abrirVista("login")}
                        >
                            Entrar
                        </button>
                        <button
                            type="button"
                            className={`tab ${activeView === "register" ? "active" : ""}`}
                            onClick={() => abrirVista("register")}
                        >
                            Cadastrar
                        </button>
                    </div>
                )}

                <form
                    className={`form ${activeView === "login" ? "active" : ""}`}
                    id="login-form"
                    onSubmit={handleLogin}
                >
                    <div className="input-group">
                        <label htmlFor="TerminalLogin">Telefone</label>
                        <div className="input-wrapper">
                            <svg fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M16 12a4 4 0 10-8 0 4 4 0 008 0zm0 0v1.5a2.5 2.5 0 015 0V12a9 9 0 10-9 9m4.5-1.206a8.959 8.959 0 01-4.5 1.207" />
                            </svg>
                            <input type="tel" id="TerminalLogin" className="form-input" placeholder="Digite seu telefone" autoComplete="tel" required />
                        </div>
                    </div>

                    <div className="input-group">
                        <label htmlFor="SenhaLogin">Senha</label>
                        <div className="input-wrapper">
                            <svg fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6zm10-10V7a4 4 0 00-8 0v4h8z" />
                            </svg>
                            <input type="password" id="SenhaLogin" className="form-input" placeholder="••••••••" autoComplete="current-password" required />
                        </div>
                    </div>

                    <div className="form-options">
                        <label className="checkbox">
                            <input type="checkbox" />
                            Lembrar de mim
                        </label>
                        <button type="button" className="link auth-link-button" onClick={() => {
                            setForgotStep("email");
                            abrirVista("forgot");
                        }}>
                            Esqueceu a senha?
                        </button>
                    </div>

                    <button type="submit" className="btn-submit" disabled={isLoading}>Entrar na conta</button>
                </form>

                {activeView === "login" && (
                    <button
                        type="button"
                        className="auth-secondary-button"
                        onClick={() => {
                            setOfficialLoginStep("request");
                            abrirVista("official-store");
                        }}
                    >
                        Aceder à conta Âncora Ecommerce
                    </button>
                )}

                <form
                    className={`form ${activeView === "official-store" ? "active" : ""}`}
                    id="official-store-login-form"
                    onSubmit={officialLoginStep === "request"
                        ? handleOfficialLoginRequest
                        : handleOfficialLoginConfirm}
                >
                    <h2 className="auth-form-title">Conta oficial da loja</h2>
                    <p className="auth-step-description">
                        Âncora Ecommerce · ancoranew18@gmail.com
                    </p>
                    {officialLoginStep === "verify" && (
                        <div className="input-group">
                            <label htmlFor="official-store-code">Código de acesso</label>
                            <div className="input-wrapper">
                                <input
                                    type="text"
                                    id="official-store-code"
                                    className="form-input"
                                    inputMode="numeric"
                                    pattern="[0-9]{6}"
                                    minLength={6}
                                    maxLength={6}
                                    autoComplete="one-time-code"
                                    placeholder="000000"
                                    required
                                />
                            </div>
                        </div>
                    )}
                    <button type="submit" className="btn-submit" disabled={isLoading}>
                        {officialLoginStep === "request" ? "Enviar código de acesso" : "Entrar"}
                    </button>
                    <button
                        type="button"
                        className="auth-secondary-button"
                        onClick={() => abrirVista("login")}
                    >
                        Voltar ao login
                    </button>
                </form>

                <form
                    className={`form ${activeView === "register" ? "active" : ""}`}
                    id="register-form"
                    onSubmit={handleRegister}
                >
                    {registerStep === "details" ? (
                        <>
                            <div className="avatar-upload">
                                <div className="avatar-wrapper">
                                    <label htmlFor="avatar-input" className="avatar-preview" id="avatar-preview">
                                        {avatarPreview ? (
                                            <img src={avatarPreview} alt="Pré-visualização do avatar" />
                                        ) : (
                                            <svg fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
                                            </svg>
                                        )}
                                    </label>
                                    <input
                                        type="file"
                                        id="avatar-input"
                                        className="avatar-input"
                                        accept="image/*"
                                        onChange={(event) => setAvatarPreview(
                                            event.target.files?.[0] ? URL.createObjectURL(event.target.files[0]) : "",
                                        )}
                                    />
                                    <label htmlFor="avatar-input" className="avatar-edit">
                                        <svg fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 4v16m8-8H4" />
                                        </svg>
                                    </label>
                                </div>
                            </div>

                            <div className="input-group">
                                <label htmlFor="register-name">Nome completo</label>
                                <div className="input-wrapper">
                                    <input type="text" id="register-name" className="form-input" placeholder="João Silva" autoComplete="name" required />
                                </div>
                            </div>

                            <div className="input-group">
                                <label htmlFor="register-email">Email</label>
                                <div className="input-wrapper">
                                    <input
                                        type="email"
                                        id="register-email"
                                        className="form-input"
                                        placeholder="nome@exemplo.com"
                                        autoComplete="email"
                                        maxLength={254}
                                        value={registerEmail}
                                        onChange={(event) => setRegisterEmail(event.target.value)}
                                        required
                                    />
                                </div>
                            </div>

                            <div className="input-group">
                                <label htmlFor="register-phone">Telefone</label>
                                <div className="input-wrapper">
                                    <input type="tel" id="register-phone" className="form-input" placeholder="999-999-999" autoComplete="tel" required />
                                </div>
                            </div>

                            <div className="input-group">
                                <label htmlFor="register-invite-code">Código de convite (opcional)</label>
                                <div className="input-wrapper">
                                    <input
                                        type="text"
                                        id="register-invite-code"
                                        className="form-input"
                                        placeholder="Código recebido de um utilizador"
                                        maxLength={16}
                                        defaultValue={codigoConviteInicial}
                                        autoComplete="off"
                                    />
                                </div>
                            </div>

                            <div className="input-row">
                                <div className="input-group">
                                    <label htmlFor="register-password">Senha</label>
                                    <div className="input-wrapper">
                                        <input type="password" id="register-password" className="form-input" placeholder="Mínimo 6 caracteres" minLength={6} maxLength={128} autoComplete="new-password" required />
                                    </div>
                                </div>
                                <div className="input-group">
                                    <label htmlFor="register-confirm">Confirmar senha</label>
                                    <div className="input-wrapper">
                                        <input type="password" id="register-confirm" className="form-input" placeholder="Repita a senha" minLength={6} maxLength={128} autoComplete="new-password" required />
                                    </div>
                                </div>
                            </div>
                            <button type="submit" className="btn-submit" disabled={isLoading}>Enviar código de confirmação</button>
                        </>
                    ) : (
                        <>
                            <p className="auth-step-description">
                                Introduza o código de 6 dígitos enviado para o email indicado.
                            </p>
                            <div className="input-group">
                                <label htmlFor="register-code">Código de confirmação</label>
                                <div className="input-wrapper">
                                    <input type="text" id="register-code" className="form-input" inputMode="numeric" pattern="[0-9]{6}" minLength={6} maxLength={6} autoComplete="one-time-code" placeholder="000000" required />
                                </div>
                            </div>
                            <button type="submit" className="btn-submit" disabled={isLoading}>Confirmar registo</button>
                            <button type="button" className="auth-secondary-button" onClick={() => {
                                setRegisterStep("details");
                                limparMensagens();
                            }}>
                                Voltar aos dados do registo
                            </button>
                        </>
                    )}
                    <p className="terms">
                        Ao criar uma conta, você concorda com nossos{" "}
                        <a href="#" className="link">Termos</a> e{" "}
                        <a href="#" className="link">Privacidade</a>
                    </p>
                </form>

                <form
                    className={`form ${activeView === "forgot" ? "active" : ""}`}
                    id="forgot-form"
                    onSubmit={forgotStep === "email" ? handleResetRequest : handleResetPassword}
                >
                    <h2 className="auth-form-title">Recuperar senha</h2>
                    <div className="input-group">
                        <label htmlFor="reset-email">Email da conta</label>
                        <div className="input-wrapper">
                            <input type="email" id="reset-email" className="form-input" placeholder="nome@exemplo.com" autoComplete="email" maxLength={254} required />
                        </div>
                    </div>
                    {forgotStep === "verify" && (
                        <>
                            <div className="input-group">
                                <label htmlFor="reset-code">Código de confirmação</label>
                                <div className="input-wrapper">
                                    <input type="text" id="reset-code" className="form-input" inputMode="numeric" pattern="[0-9]{6}" minLength={6} maxLength={6} autoComplete="one-time-code" placeholder="000000" required />
                                </div>
                            </div>
                            <div className="input-group">
                                <label htmlFor="reset-password">Nova senha</label>
                                <div className="input-wrapper">
                                    <input type="password" id="reset-password" className="form-input" placeholder="Mínimo 6 caracteres" minLength={6} maxLength={128} autoComplete="new-password" required />
                                </div>
                            </div>
                            <div className="input-group">
                                <label htmlFor="reset-confirm">Confirmar nova senha</label>
                                <div className="input-wrapper">
                                    <input type="password" id="reset-confirm" className="form-input" placeholder="Repita a nova senha" minLength={6} maxLength={128} autoComplete="new-password" required />
                                </div>
                            </div>
                        </>
                    )}
                    <button type="submit" className="btn-submit" disabled={isLoading}>
                        {forgotStep === "email" ? "Enviar código" : "Atualizar senha"}
                    </button>
                    <button type="button" className="auth-secondary-button" onClick={() => abrirVista("login")}>
                        Voltar ao login
                    </button>
                </form>
            </div>
            {isLoading && (
                <div className="auth-loading-overlay">
                    <ContainerLoading label="A processar pedido" />
                </div>
            )}
        </>
    );
}
