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
        <iframe
          className="container-loading-explosion"
          src="/loading-explosao.html"
          title=""
          tabIndex={-1}
          aria-hidden="true"
        />
        <div className="container-loading-text">
          Âncora<span className="container-loading-dot">.</span>
          <span className="container-loading-dot">.</span>
          <span className="container-loading-dot">.</span>
        </div>
      </div>
    </div>
  )
}
