import React from "react";
import styled from "styled-components";
import {Element} from "react-scroll";
import {useAppContext} from "../appContext";
// Icons
import {Icon} from "@iconify/react";
// Data
import {interestData} from "../data";
// Components
import {Col, Container, Modal, Row} from "react-bootstrap";
import {Title} from "./globalStyledComponents";

const StyledInterests = styled.section`
  .tile {
    width: 100%;
    height: 100%;
    padding: 1.5rem 0.75rem;
    border: 1px solid transparent;
    border-radius: 0.75rem;
    background: transparent;
    color: inherit;
    transition: transform 0.2s ease, border-color 0.2s ease,
      background-color 0.2s ease;

    &:hover,
    &:focus-visible {
      transform: translateY(-4px);
      border-color: var(--primary);
      background: ${({theme}) =>
        theme.name === "light" ? "rgba(0, 0, 0, 0.04)" : "rgba(255, 255, 255, 0.06)"};
    }
  }

  .tile-icon {
    font-size: 3.5rem;
    color: var(--primary);
  }

  .tile-name {
    margin-top: 0.75rem;
    font-size: 1.1rem;
  }

  @media (prefers-reduced-motion: reduce) {
    .tile {
      transition: none;

      &:hover,
      &:focus-visible {
        transform: none;
      }
    }
  }
`;

export default function Interests() {
    const {theme} = useAppContext();
    const [selected, setSelected] = React.useState(null);
    const dark = theme === "dark";

    return (
        <Element name={"Interests"} id="interests">
            <StyledInterests className="section">
                <Container className="text-center">
                    <Title>
                        <h2>Interests</h2>
                        <div className="underline"></div>
                    </Title>
                    <Row className="mt-3 g-3 justify-content-center">
                        {interestData.map((interest) => (
                            <Col xs={6} md={4} lg={3} key={interest.id}>
                                <button
                                    type="button"
                                    className="tile"
                                    onClick={() => setSelected(interest)}
                                    aria-haspopup="dialog"
                                >
                                    <Icon icon={interest.icon} className="tile-icon"/>
                                    <div className="tile-name">{interest.name}</div>
                                </button>
                            </Col>
                        ))}
                    </Row>
                </Container>
            </StyledInterests>

            <Modal
                show={selected !== null}
                onHide={() => setSelected(null)}
                centered
                contentClassName={dark ? "bg-dark text-light" : ""}
                aria-labelledby="interest-title"
            >
                {selected && (
                    <>
                        <Modal.Header closeButton closeVariant={dark ? "white" : undefined}>
                            <Modal.Title id="interest-title" className="d-flex align-items-center gap-2">
                                <Icon icon={selected.icon} style={{color: "var(--primary)"}}/>
                                {selected.name}
                            </Modal.Title>
                        </Modal.Header>
                        <Modal.Body>
                            <p>{selected.summary}</p>
                            {selected.details && <div>{selected.details}</div>}
                            {selected.link && (
                                <a href={selected.link.url}>{selected.link.label}</a>
                            )}
                        </Modal.Body>
                    </>
                )}
            </Modal>
        </Element>
    );
}
