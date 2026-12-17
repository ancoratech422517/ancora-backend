import Grafico from "../conteinerSvg/grafico";
import { ClicarButtom } from "../conteinerComponentsJs/buttonAction";
import "../conteinerComponentesCss/btn3.css"

export default function Button7 ({ativarConteiner, active = false}) {
    return (
        <button
            className="btn3"
            type="button"
            aria-label="Dashboard"
            aria-pressed={active}
            title="Dashboard"
            onClick={(e) => ClicarButtom(e, ativarConteiner, "conteiner4")}
        >
            <Grafico />
        </button>
    )
}