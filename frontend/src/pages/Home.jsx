import React from "react";
import {useSelector} from "react-redux";
import {selectData} from "../pages/homeSlice";
// Components
import Hero from "../components/Hero";
import AboutMe from "../components/AboutMe";
import Skills from "../components/Skills";
import {BackToTop} from "../components/globalStyledComponents";
import Footer from "../components/Footer";

export default function Home() {
    const {name} = useSelector(selectData);

    React.useEffect(
        function () {
            document.title = `${name} | Personal Website`;
        },
        [name]
    );

    return (
        <>
            <Hero/>
            <main>
                <AboutMe/>
                <Skills/>
            </main>
            <BackToTop home={"Home"}/>
            <Footer/>
        </>
    );
}
