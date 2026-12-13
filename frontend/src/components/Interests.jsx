import styled from "styled-components";
import {Element} from "react-scroll";
// Icons
import {Icon} from "@iconify/react";
// Data
import {interestData} from "../data";
// Components
import {Col, Container, Row} from "react-bootstrap";
import {Title} from "./globalStyledComponents";

const StyledInterests = styled.section`
  &.section.compact {
    padding-bottom: 5rem;
  }

  .interest-icon {
    font-size: 2.75rem;
    color: var(--primary);
  }

  .interest-name {
    margin: 0.75rem 0 0.5rem;
    font-size: 1.35rem;
    font-weight: 700;
  }

  .interest-summary {
    max-width: 22rem;
    margin: 0 auto;
    font-size: 0.95rem;
    line-height: 1.5;
    opacity: 0.85;
  }
`;

export default function Interests() {
    return (
        <Element name={"Interests"} id="interests">
            <StyledInterests className="section compact">
                <Container className="text-center">
                    <Title>
                        <h2>Interests</h2>
                        <div className="underline"></div>
                    </Title>
                    <Row className="mt-0 gx-4 gy-4 justify-content-center">
                        {interestData.map((interest) => (
                            <Col xs={12} sm={6} lg={4} key={interest.id}>
                                <Icon icon={interest.icon} className="interest-icon" aria-hidden="true"/>
                                <h3 className="interest-name">{interest.name}</h3>
                                <p className="interest-summary">
                                    {interest.summary}
                                    {interest.link && (
                                        <>
                                            {" "}
                                            <a href={interest.link.url}>{interest.link.label}</a>
                                        </>
                                    )}
                                </p>
                            </Col>
                        ))}
                    </Row>
                </Container>
            </StyledInterests>
        </Element>
    );
}
