import "./ContainerLoading.css"

export default function ContainerLoading({
  className = "",
  label = "A carregar",
  overlay = false,
  global = false,
}) {
  const classes = [
    "container-loading",
    overlay ? "container-loading-overlay" : "",
    global ? "container-loading-global" : "",
    className,
  ].filter(Boolean).join(" ")

  return (
    <div className={classes} role="status" aria-label={label} aria-live="polite">
      <div className="container-loading-cart-loader" aria-hidden="true">
        <div className="container-loading-items">
          <svg className="container-loading-item container-loading-item-mobile" viewBox="0 0 24 36">
            <rect x="2" y="2" width="20" height="32" rx="3" fill="#3b82f6" />
            <rect x="4" y="4" width="16" height="25" rx="1" fill="#eff6ff" />
            <circle cx="12" cy="31.5" r="1.5" fill="#eff6ff" />
          </svg>
          <svg className="container-loading-item container-loading-item-laptop" viewBox="0 0 40 30">
            <rect x="6" y="4" width="28" height="18" rx="1" fill="#64748b" />
            <rect x="8" y="6" width="24" height="14" fill="#cbd5e1" />
            <polygon points="2,24 38,24 40,28 0,28" fill="#334155" />
          </svg>
          <svg className="container-loading-item container-loading-item-tablet" viewBox="0 0 32 40">
            <rect x="2" y="2" width="28" height="36" rx="2" fill="#a855f7" />
            <rect x="4" y="4" width="24" height="32" fill="#faf5ff" />
          </svg>
          <svg className="container-loading-item container-loading-item-headphones" viewBox="0 0 32 32">
            <path d="M6 16C6 4 26 4 26 16" fill="none" stroke="#ef4444" strokeWidth="4" />
            <rect x="2" y="14" width="8" height="14" rx="4" fill="#ef4444" />
            <rect x="22" y="14" width="8" height="14" rx="4" fill="#ef4444" />
          </svg>
          <svg className="container-loading-item container-loading-item-mixer" viewBox="0 0 32 40">
            <path d="M8 20h16l4 16H4z" fill="#14b8a6" />
            <circle cx="16" cy="28" r="4" fill="#ccfbf1" />
            <polygon points="10,20 22,20 24,8 8,8" fill="#cbd5e1" />
            <rect x="6" y="4" width="20" height="4" rx="2" fill="#0f766e" />
            <path d="M8 10H3v8h5" fill="none" stroke="#94a3b8" strokeWidth="2.5" />
          </svg>
        </div>

        <svg className="container-loading-cart" viewBox="0 0 140 120">
          <g fill="none" stroke="currentColor" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round">
            <line x1="35" y1="90" x2="110" y2="90" />
            <line x1="40" y1="90" x2="50" y2="70" />
            <polyline points="10,15 25,15 40,30" />
            <line x1="40" y1="30" x2="50" y2="70" />
            <line x1="68" y1="30" x2="71" y2="70" />
            <line x1="96" y1="30" x2="93" y2="70" />
            <line x1="125" y1="30" x2="115" y2="70" />
            <line x1="40" y1="30" x2="125" y2="30" />
            <line x1="43" y1="43" x2="122" y2="43" />
            <line x1="47" y1="57" x2="118" y2="57" />
            <line x1="50" y1="70" x2="115" y2="70" />
            <circle cx="45" cy="105" r="8" />
            <circle cx="105" cy="105" r="8" />
          </g>
        </svg>

        <div className="container-loading-text">
          Âncora<span className="container-loading-dot">.</span>
          <span className="container-loading-dot">.</span>
          <span className="container-loading-dot">.</span>
        </div>
      </div>
    </div>
  )
}
