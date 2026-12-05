import "./css/Conteiner3ConteinerDashboard.css";
import Conteiner4RightWindowBoxCenter from "./Conteiner4RightWindwBoxCenter";
import Conteiner4WindowGrafico from "./Conteiner4WindowGrafico";
import useLojaDashboard from "./useLojaDashboard";

export default function Conteiner4ConteinerDashboard() {
    const { dashboard, loading, error, refresh } = useLojaDashboard();

    if (!dashboard) {
        if (loading) {
            return (
                <div className="Conteiner3ConteinerDashboard dashboard-skeleton" role="status" aria-label="A carregar os dados da loja">
                    <div className="dashboard-skeleton-stats" aria-hidden="true">
                        {Array.from({ length: 4 }, (_, index) => (
                            <article className="dashboard-skeleton-card" key={index}>
                                <span className="dashboard-skeleton-shape dashboard-skeleton-heading" />
                                <span className="dashboard-skeleton-shape dashboard-skeleton-row" />
                                <span className="dashboard-skeleton-shape dashboard-skeleton-row dashboard-skeleton-row-short" />
                            </article>
                        ))}
                    </div>
                    <div className="dashboard-skeleton-charts" aria-hidden="true">
                        <article className="dashboard-skeleton-card dashboard-skeleton-chart">
                            <span className="dashboard-skeleton-shape dashboard-skeleton-heading" />
                            <div className="dashboard-skeleton-bars">
                                {[42, 68, 52, 82, 60].map((height) => (
                                    <span className="dashboard-skeleton-shape" style={{ height: `${height}%` }} key={height} />
                                ))}
                            </div>
                        </article>
                        <article className="dashboard-skeleton-card dashboard-skeleton-chart">
                            <span className="dashboard-skeleton-shape dashboard-skeleton-heading" />
                            <span className="dashboard-skeleton-donut" />
                        </article>
                    </div>
                </div>
            );
        }
        return (
            <div className="Conteiner3ConteinerDashboard dashboard-data-state" role={error ? "alert" : "status"}>
                <p>{error || "Não há dados disponíveis."}</p>
                <button type="button" onClick={() => void refresh()}>Tentar novamente</button>
            </div>
        );
    }

    return (
        <div className="Conteiner3ConteinerDashboard">
            {error && (
                <div className="dashboard-refresh-error" role="status">
                    <span>Não foi possível actualizar os dados agora: {error}</span>
                    <button type="button" onClick={() => void refresh()}>Tentar novamente</button>
                </div>
            )}
            <Conteiner4RightWindowBoxCenter dashboard={dashboard} />
            <Conteiner4WindowGrafico dashboard={dashboard} />
        </div>
    );
}
