import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import EmojiPicker, { Theme as EmojiTheme } from "emoji-picker-react";
import { useUserStore } from "../../../useUseSotore";
import "./css/MessageReactions.css";

const QUICK_REACTION_EMOJIS = ["👍", "❤️", "😂", "😮", "😢", "🙏"];

export default function MessageReactions({
    messageId,
    roomId,
    reactions = [],
    isOwn = false,
    disabled = false,
    children,
}) {
    const { socket, dadosUsuario, aplicarReacaoMensagem } = useUserStore();
    const [pickerOpen, setPickerOpen] = useState(false);
    const [morePickerOpen, setMorePickerOpen] = useState(false);
    const containerRef = useRef(null);
    const pressTimerRef = useRef(null);
    const pointerStartRef = useRef(null);
    const numericMessageId = Number(messageId);
    const canReact = (
        !disabled
        && Number.isSafeInteger(numericMessageId)
        && numericMessageId > 0
        && Boolean(roomId)
    );

    useEffect(() => () => {
        if (pressTimerRef.current) clearTimeout(pressTimerRef.current);
    }, []);

    useEffect(() => {
        if (!pickerOpen) return undefined;
        const closeOnOutsidePress = (event) => {
            if (!containerRef.current?.contains(event.target)) {
                setPickerOpen(false);
                setMorePickerOpen(false);
            }
        };
        document.addEventListener("pointerdown", closeOnOutsidePress);
        return () => document.removeEventListener("pointerdown", closeOnOutsidePress);
    }, [pickerOpen]);

    const stopPressTimer = () => {
        if (pressTimerRef.current) clearTimeout(pressTimerRef.current);
        pressTimerRef.current = null;
        pointerStartRef.current = null;
    };

    const startPressTimer = (event) => {
        if (
            !canReact
            || event.button !== 0
            || event.target.closest?.("button, a, input, video, audio")
        ) return;

        pointerStartRef.current = { x: event.clientX, y: event.clientY };
        pressTimerRef.current = setTimeout(() => {
            setPickerOpen(true);
            pressTimerRef.current = null;
        }, 500);
    };

    const trackPointerMove = (event) => {
        if (!pointerStartRef.current) return;
        const distance = Math.hypot(
            event.clientX - pointerStartRef.current.x,
            event.clientY - pointerStartRef.current.y,
        );
        if (distance > 10) stopPressTimer();
    };

    const reactWith = (emoji) => {
        if (!canReact) return;
        if (!socket?.connected) {
            toast.error("Não foi possível reagir: ligação ao chat indisponível.");
            return;
        }

        setPickerOpen(false);
        setMorePickerOpen(false);
        socket.timeout(10000).emit(
            "reagir_menssagem",
            {
                id_mensagem: numericMessageId,
                nossa_sala: roomId,
                emoji,
            },
            (timeoutError, response) => {
                if (timeoutError) {
                    toast.error("A reação não foi confirmada. Tente novamente.");
                } else if (!response?.ok) {
                    toast.error(response?.erro || "Não foi possível guardar a reação.");
                } else {
                    aplicarReacaoMensagem(response);
                }
            },
        );
    };

    return (
        <div
            ref={containerRef}
            className={`chatMessageReactionShell${isOwn ? " is-own" : " is-other"}${pickerOpen ? " is-picker-open" : ""}`}
            onPointerDown={startPressTimer}
            onPointerUp={stopPressTimer}
            onPointerCancel={stopPressTimer}
            onPointerMove={trackPointerMove}
            onContextMenu={(event) => {
                if (!canReact) return;
                event.preventDefault();
                setPickerOpen(true);
                setMorePickerOpen(false);
            }}
            onKeyDown={(event) => {
                if (event.key === "Escape") {
                    if (morePickerOpen) setMorePickerOpen(false);
                    else setPickerOpen(false);
                }
            }}
        >
            {children}
            {canReact && (
                <>
                    <button
                        type="button"
                        className="chatMessageReactionTrigger"
                        aria-label="Reagir à mensagem"
                        aria-expanded={pickerOpen}
                        title="Reagir à mensagem"
                        onClick={() => {
                            setPickerOpen((open) => !open);
                            setMorePickerOpen(false);
                        }}
                    >
                        ☺
                    </button>
                    {pickerOpen && (
                        <div
                            className={`chatMessageReactionPicker${morePickerOpen ? " is-expanded" : ""}`}
                            onPointerDown={(event) => event.stopPropagation()}
                            onClick={(event) => event.stopPropagation()}
                        >
                            <div className="chatMessageReactionQuickPicker" role="group" aria-label="Reações rápidas">
                                {QUICK_REACTION_EMOJIS.map((emoji) => (
                                    <button
                                        type="button"
                                        key={emoji}
                                        aria-label={`Reagir com ${emoji}`}
                                        onClick={() => reactWith(emoji)}
                                    >
                                        {emoji}
                                    </button>
                                ))}
                                <button
                                    type="button"
                                    className="chatMessageReactionMore"
                                    aria-label="Mais emojis"
                                    aria-expanded={morePickerOpen}
                                    title="Mais emojis"
                                    onClick={() => setMorePickerOpen((open) => !open)}
                                >
                                    +
                                </button>
                            </div>
                            {morePickerOpen && (
                                <div className="chatMessageReactionFullPicker">
                                    <EmojiPicker
                                        aria-label="Escolher outro emoji de reação"
                                        onEmojiClick={(emojiData) => reactWith(emojiData.emoji)}
                                        theme={document.documentElement.dataset.theme === "dark"
                                            ? EmojiTheme.DARK
                                            : EmojiTheme.LIGHT}
                                        width="100%"
                                        height="360px"
                                    />
                                </div>
                            )}
                        </div>
                    )}
                    {Array.isArray(reactions) && reactions.length > 0 && (
                        <div className="chatMessageReactionSummary" aria-label="Reações">
                            {reactions.map((reaction) => {
                                const selected = reaction.user_ids?.some(
                                    (userId) => String(userId) === String(dadosUsuario?.id),
                                ) || false;
                                return (
                                    <button
                                        type="button"
                                        key={reaction.emoji}
                                        aria-label={`${reaction.emoji}, ${reaction.count} reações`}
                                        aria-pressed={selected}
                                        title={`${reaction.count} reações`}
                                        onClick={() => reactWith(reaction.emoji)}
                                    >
                                        <span>{reaction.emoji}</span>
                                        <span>{reaction.count}</span>
                                    </button>
                                );
                            })}
                        </div>
                    )}
                </>
            )}
        </div>
    );
}
