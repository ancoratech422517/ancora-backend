import { useEffect, useState } from "react";

export default function OfflineSyncIndicator() {
  const [online, setOnline] = useState(navigator.onLine);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    const refresh = () => {
      setOnline(navigator.onLine);
    };
    const showOfflineNotice = (event) => {
      setNotice(event.detail || "Você está offline. Esta ação precisa de ligação à internet.");
      window.setTimeout(() => setNotice(""), 3500);
    };
    window.addEventListener("online", refresh);
    window.addEventListener("offline", refresh);
    window.addEventListener("ancora:offline-request", showOfflineNotice);
    refresh();
    return () => {
      window.removeEventListener("online", refresh);
      window.removeEventListener("offline", refresh);
      window.removeEventListener("ancora:offline-request", showOfflineNotice);
    };
  }, []);

  if (online && !notice) return null;

  const label = notice || "Sem ligação";

  return (
    <div
      role="status"
      aria-live="polite"
      style={{
        position: "fixed",
        zIndex: 100000,
        left: "50%",
        bottom: 16,
        transform: "translateX(-50%)",
        maxWidth: "calc(100vw - 24px)",
        padding: "9px 14px",
        borderRadius: 999,
        background: "var(--teal-700, #006b68)",
        color: "var(--text-on-primary, #fff)",
        boxShadow: "0 4px 16px rgba(0,0,0,.2)",
        fontSize: 13,
        fontWeight: 600,
        textAlign: "center",
      }}
    >
      {label}
    </div>
  );
}
