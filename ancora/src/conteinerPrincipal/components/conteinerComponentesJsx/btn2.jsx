import { ClicarButtom } from "../conteinerComponentsJs/buttonAction";
import "../conteinerComponentesCss/btn2.css"
import Chat from "../conteinerSvg/chat"

export default function Button2({ativarConteiner, active = false}){
    return (
        <button
            className="btn3"
            type="button"
            aria-label="Mensagens"
            aria-pressed={active}
            onClick={(e)=> ClicarButtom (e , ativarConteiner , "conteiner1")}
        >
           <Chat />
        </button>
    )
}