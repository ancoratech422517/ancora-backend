import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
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
    showSummary = true,
    summaryInFlow = false,
    children,
}) {
    const { socket, dadosUsuario, aplicarReacaoMensagem } = useUserStore();
    const [pickerOpen, setPickerOpen] = useState(false);
    const [morePickerOpen, setMorePickerOpen] = useState(false);
    const [pickerPosition, setPickerPosition] = useState(null);
    const containerRef = useRef(null);
    const pickerRef = useRef(null);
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
            if (
                !containerRef.current?.contains(event.target)
                && !pickerRef.current?.contains(event.target)
            ) {
                setPickerOpen(false);
                setMorePickerOpen(false);
            }
        };
        document.addEventListener("pointerdown", closeOnOutsidePress);
        return () => document.removeEventListener("pointerdown", closeOnOutsidePress);
    }, [pickerOpen]);

    useLayoutEffect(() => {
        if (!pickerOpen) return undefined;

        const updatePickerPosition = () => {
            const message = containerRef.current?.closest(".textoUserEle, .textoUserMim");
            const chatViewport = message?.closest(".ConteinerRightWindowMenssage");
            if (!message || !chatViewport) return;

            const messageRect = message.getBoundingClientRect();
            const viewportRect = chatViewport.getBoundingClientRect();
            const leftLimit = Math.max(8, viewportRect.left + 8);
            const rightLimit = Math.min(window.innerWidth - 8, viewportRect.right - 8);
            const topLimit = Math.max(8, viewportRect.top + 8);
            const bottomLimit = Math.min(window.innerHeight - 8, viewportRect.bottom - 8);
            const availableWidth = Math.max(0, rightLimit - leftLimit);
            const availableHeight = Math.max(0, bottomLimit - topLimit);
            if (!availableWidth || !availableHeight) return;

            const width = Math.min(morePickerOpen ? 320 : 258, availableWidth);
            const height = Math.min(morePickerOpen ? 394 : 42, availableHeight);
            const gap = 8;
            const aboveTop = messageRect.top - height - gap;
            const belowTop = messageRect.bottom + gap;
            const top = aboveTop >= topLimit
                ? aboveTop
                : belowTop + height <= bottomLimit
                    ? belowTop
                    : Math.min(Math.max(aboveTop, topLimit), bottomLimit - height);
            const left = Math.min(
                Math.max(messageRect.right - width, leftLimit),
                rightLimit - width,
            );

            setPickerPosition({ top, left, width, height });
        };

        updatePickerPosition();
        const message = containerRef.current?.closest(".textoUserEle, .textoUserMim");
        const chatViewport = message?.closest(".ConteinerRightWindowMenssage");
        chatViewport?.addEventListener("scroll", updatePickerPosition, { passive: true });
        window.addEventListener("resize", updatePickerPosition);
        window.visualViewport?.addEventListener("resize", updatePickerPosition);
        window.visualViewport?.addEventListener("scroll", updatePickerPosition);

        return () => {
            chatViewport?.removeEventListener("scroll", updatePickerPosition);
            window.removeEventListener("resize", updatePickerPosition);
            window.visualViewport?.removeEventListener("resize", updatePickerPosition);
            window.visualViewport?.removeEventListener("scroll", updatePickerPosition);
        };
    }, [pickerOpen, morePickerOpen]);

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
        <>
        <article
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
                        onClick={(event) => {
                            event.stopPropagation();
                            setPickerOpen((open) => !open);
                            setMorePickerOpen(false);
                        }}
                    >
                        ☺
                    </button>
                    {showSummary && Array.isArray(reactions) && reactions.length > 0 && (
                        <div
                            className={`chatMessageReactionSummary${summaryInFlow ? " in-flow" : ""}${isOwn ? " is-own" : " is-other"}`}
                            aria-label="Reações"
                        >
                            {reactions.map((reaction) => {
                                const reactionCount = Number(reaction.count) || 0;
                                const selected = reaction.user_ids?.some(
                                    (userId) => String(userId) === String(dadosUsuario?.id),
                                ) || false;
                                return (
                                    <button
                                        type="button"
                                        key={reaction.emoji}
                                        className={reactionCount > 1 ? "has-count" : ""}
                                        aria-label={`${reaction.emoji}, ${reactionCount} ${reactionCount === 1 ? "reação" : "reações"}`}
                                        aria-pressed={selected}
                                        title={`${reactionCount} ${reactionCount === 1 ? "reação" : "reações"}`}
                                        onClick={(event) => {
                                            event.stopPropagation();
                                            reactWith(reaction.emoji);
                                        }}
                                    >
                                        <span>{reaction.emoji}</span>
                                        {reactionCount > 1 && (
                                            <span className="chatMessageReactionCount">{reactionCount}</span>
                                        )}
                                    </button>
                                );
                            })}
                        </div>
                    )}
                </>
            )}
        </article>
        {canReact && pickerOpen && pickerPosition && createPortal(
            <div
                ref={pickerRef}
                className={`chatMessageReactionPicker${morePickerOpen ? " is-expanded" : ""}`}
                style={{
                    top: `${pickerPosition.top}px`,
                    left: `${pickerPosition.left}px`,
                    width: `${pickerPosition.width}px`,
                    height: `${pickerPosition.height}px`,
                    maxWidth: `${pickerPosition.width}px`,
                    maxHeight: `${pickerPosition.height}px`,
                    overflowY: morePickerOpen ? "auto" : "hidden",
                }}
                onPointerDown={(event) => event.stopPropagation()}
                onClick={(event) => event.stopPropagation()}
                onKeyDown={(event) => {
                    if (event.key === "Escape") {
                        if (morePickerOpen) setMorePickerOpen(false);
                        else setPickerOpen(false);
                    }
                }}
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
            </div>,
            document.body,
        )}
        </>
    );
}
