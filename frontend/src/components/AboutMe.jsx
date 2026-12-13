import styled from "styled-components";
import {Element} from "react-scroll";
// Data
import {aboutMe} from "../data";
// Components
import {Container} from "react-bootstrap";
import {Title} from "./globalStyledComponents";

const StyledAboutMe = styled.section`
  .intro {
    max-width: 46rem;
    margin: 0 auto;
    font-size: 1.25rem;
    line-height: 1.6;
  }
`;

export default function AboutMe() {
    return (
        <Element name={"About"} id="about">
            <StyledAboutMe className="section compact">
                <Container className="text-center">
                    <Title>
                        <h2>About Me</h2>
                        <div className="underline"></div>
                    </Title>
                    <div className="intro mt-4">{aboutMe}</div>
                </Container>
            </StyledAboutMe>
        </Element>
    );
}
