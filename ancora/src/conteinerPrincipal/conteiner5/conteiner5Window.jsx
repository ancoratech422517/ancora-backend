import { useState } from "react";
import "./css/Conteiner5Window.css"
import Conteiner5MenuTop from "./conteiner5MenuTop";
import Conteiner5WindowBottom from "./Conteiner5WindowBottom";
export default function Conteiner5Window ({ ativarConteiner }) {
    return (
        <div className="Conteiner5Window">
            <Conteiner5WindowBottom ativarConteiner={ativarConteiner} />
        </div>
    ) 
}