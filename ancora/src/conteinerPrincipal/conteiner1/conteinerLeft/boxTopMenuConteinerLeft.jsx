import "./css/boxTopMenuConteinerLeft.css"
import Button2 from "../../components/conteinerComponentesJsx/btn2";
import Button3 from "../../components/conteinerComponentesJsx/btn3";
import Button5 from "../../components/conteinerComponentesJsx/btn5";
import Button9 from "../../components/conteinerComponentesJsx/btn9";
export default function BoxTopMenuConteinerLeft({ativarConteiner, setDadosUsuario, activeContainer}){
    return (
        <div className="boxTopMenuConteinerLeft">
            <div className="boxTopMenuConteinerLeftBTN">
                <Button2 ativarConteiner={ativarConteiner} active={activeContainer === "conteiner1"}/>
            </div>
            <div className="boxTopMenuConteinerLeftBTN">
                <Button3 ativarConteiner={ativarConteiner}/>
            </div>
            <div className="boxTopMenuConteinerLeftBTN">
                <Button9 ativarConteiner={ativarConteiner}/>
            </div>
            <div className="boxTopMenuConteinerLeftBTN">
                <Button5 ativarConteiner={ativarConteiner} setDadosUsuario={setDadosUsuario} />
            </div>
        </div>
    )
}

// agora analiza bem a minha UI no que toca as paletas de cor na hora de alternar de modo escuro , nem todas os elementos na minha UI teem variaveis de ambiante , algumas eu mete mesmo assim a puro , entao tens que ver la issoo e trocar , tambem a imagem de fundo do chat de conversa tem que trocar ou veja uma imagem de fundo preto que condiz com o tema escuro na inaternet ou mete apenas uma paleta de cor em vez de imagem

