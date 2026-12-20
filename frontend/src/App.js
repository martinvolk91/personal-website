import React from "react";
import {useAppContext} from "./appContext";
import {BrowserRouter, Routes, Route} from "react-router-dom";
import {Element} from "react-scroll";
import {ThemeProvider} from "styled-components";
// Data
import {navLogo} from "./data";
// Components
import ScrollToTop from "./components/ScrollToTop";
import GlobalStyles from "./components/GlobalStyles";
import NavBar from "./components/NavBar";
// Pages
import Home from "./pages/Home";
import MyProjects from "./pages/MyProjects";
import MovieRecommender from "./pages/MovieRecommender";
import TimeSpaceMap from "./pages/TimeSpaceMap";
import ProjectDetail from "./pages/ProjectDetail";
import NotFound from "./pages/NotFound";

const darkMode = window.matchMedia("(prefers-color-scheme: dark)").matches;
const themes = {
    light: {
        name: "light",
        color: "#45413C",
        background: "#F5F2E8",
    },
    dark: {
        name: "dark",
        color: "#FBFDFF",
        background: "#27272A",
    },
};

export default function App() {
    const {theme, setTheme} = useAppContext();

    React.useEffect(
        function () {
            const updateTheme = () =>
                darkMode ? setTheme("dark") : setTheme("light");
            updateTheme();
        },
        [setTheme]
    );

    window
        .matchMedia("(prefers-color-scheme: dark)")
        .addEventListener("change", (e) =>
            e.matches ? setTheme("dark") : setTheme("light")
        );

    return (
        <BrowserRouter>
            <ThemeProvider theme={themes[theme]}>
                <ScrollToTop/>
                <GlobalStyles/>
                <Element name={"Home"} id="home">
                    <NavBar Logo={navLogo}/>
                </Element>
                <Routes>
                    <Route exact path="/" element={<Home/>}/>
                    <Route path="/My-Projects" element={<MyProjects/>}/>
                    <Route path="/MovieRecommender" element={<MovieRecommender/>}/>
                    <Route path="/TimeSpaceMap" element={<TimeSpaceMap/>}/>
                    <Route path="/projects/:slug" element={<ProjectDetail/>}/>
                    <Route path="*" element={<NotFound/>}/>
                </Routes>
            </ThemeProvider>
        </BrowserRouter>
    );
}
