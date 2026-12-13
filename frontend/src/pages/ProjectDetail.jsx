import React from "react";
import {useSelector} from "react-redux";
import {Link, useParams} from "react-router-dom";
import {selectData} from "./homeSlice";
import styled from "styled-components";
// Data
import {findProject} from "../projects";
// Icons
import {Icon} from "@iconify/react";
// Components
import {Container} from "react-bootstrap";
import {BackToTop} from "../components/globalStyledComponents";
import {DemoLink, StyledButtons, StyledTags} from "./MyProjects";
import Footer from "../components/Footer";
import NotFound from "./NotFound";

const light = ({theme}) => theme.name === "light";
const accent = (p) => (light(p) ? "var(--primary-dark)" : "var(--primary)");
const subtleBorder = (p) => (light(p) ? "rgba(69, 65, 60, 0.14)" : "rgba(251, 253, 255, 0.12)");

const StyledProject = styled.main`
  min-height: calc(100vh - var(--min-footer-height) - var(--nav-height));
  padding: 2rem 0 5rem;

  .page-column {
    max-width: 46rem;
    margin: 0 auto;
  }

  .back-link {
    display: inline-flex;
    align-items: center;
    gap: 0.35rem;
    font-size: 0.95rem;
    color: ${({theme}) => theme.color};
    opacity: 0.75;
    text-decoration: none;

    &:hover {
      color: ${accent};
      opacity: 1;
    }
  }

  .project-header {
    margin: 1.75rem 0 2rem;

    h1 {
      margin: 0 0 0.6rem;
      font-size: clamp(2rem, 5vw, 2.75rem);
      font-weight: 700;
      line-height: 1.15;
    }

    .tagline {
      margin: 0 0 1.1rem;
      font-size: 1.2rem;
      line-height: 1.5;
      opacity: 0.85;
    }
  }

  .at-a-glance {
    margin: 2rem 0 0;
    padding: 1.25rem 1.5rem;
    border-radius: 0.75rem;
    border: 1px solid ${subtleBorder};
    background: ${(p) => (light(p) ? "rgba(255, 255, 255, 0.6)" : "rgba(255, 255, 255, 0.04)")};

    h2 {
      margin: 0 0 0.9rem;
      font-size: 0.8rem;
      font-weight: 700;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      opacity: 0.7;
    }

    dl {
      display: grid;
      grid-template-columns: 1fr;
      gap: 0.15rem 1.5rem;
      margin: 0;
    }

    dt {
      font-weight: 600;
    }

    dd {
      margin: 0 0 0.6rem;
      opacity: 0.85;
    }

    @media screen and (min-width: 576px) {
      dl {
        grid-template-columns: max-content 1fr;
      }

      dd {
        margin: 0 0 0.5rem;
      }
    }
  }
`;

const StyledWriteup = styled.article`
  max-width: 46rem;
  margin: 3rem auto 0;
  font-size: 1.075rem;
  line-height: 1.75;

  section + section {
    margin-top: 2.75rem;
  }

  h2 {
    margin: 0 0 1rem;
    padding-bottom: 0.4rem;
    font-size: 1.65rem;
    font-weight: 700;
    line-height: 1.25;
    border-bottom: 1px solid ${subtleBorder};
  }

  h3 {
    margin: 2rem 0 0.75rem;
    font-size: 1.25rem;
    font-weight: 700;
    line-height: 1.3;
  }

  p,
  ul,
  ol {
    margin: 0 0 1.15rem;
  }

  ul,
  ol {
    padding-left: 1.5rem;
  }

  li + li {
    margin-top: 0.35rem;
  }

  a {
    color: ${accent};
    text-underline-offset: 0.2em;

    &:hover {
      color: ${(p) => (light(p) ? "#45413C" : "var(--primary-light)")};
    }
  }

  code {
    padding: 0.1em 0.35em;
    border-radius: 0.3rem;
    font-size: 0.88em;
    color: inherit;
    background: ${(p) => (light(p) ? "rgba(69, 65, 60, 0.08)" : "rgba(251, 253, 255, 0.1)")};
  }

  figure {
    margin: 2rem auto;
    text-align: center;

    img,
    svg {
      display: block;
      max-width: 100%;
      height: auto;
      margin: 0 auto;
    }
  }

  figcaption {
    max-width: 38rem;
    margin: 0.75rem auto 0;
    font-size: 0.9rem;
    line-height: 1.5;
    opacity: 0.75;
  }

  table {
    width: 100%;
    margin: 0 0 1.25rem;
    border-collapse: collapse;
    font-size: 0.98rem;
    line-height: 1.5;

    th,
    td {
      padding: 0.5rem 0.75rem;
      text-align: left;
      vertical-align: top;
      border-bottom: 1px solid ${subtleBorder};
    }

    th {
      font-weight: 600;
      border-bottom-width: 2px;
    }
  }

  .callout {
    margin: 1.75rem 0;
    padding: 1rem 1.25rem;
    border-left: 4px solid var(--primary);
    border-radius: 0 0.5rem 0.5rem 0;
    background: ${(p) => (light(p) ? "rgba(97, 219, 251, 0.14)" : "rgba(97, 219, 251, 0.08)")};

    > :last-child {
      margin-bottom: 0;
    }
  }
`;

export default function ProjectDetail() {
    const {slug} = useParams();
    const project = findProject(slug);
    const {name} = useSelector(selectData);

    React.useEffect(
        function () {
            if (project) {
                document.title = `${name} | ${project.title}`;
            }
        },
        [name, project]
    );

    if (!project) {
        return <NotFound/>;
    }

    const {title, tagline, tags, demo, facts, Writeup} = project;

    return (
        <>
            <StyledProject>
                <Container>
                    <div className="page-column">
                        <Link to="/My-Projects" className="back-link">
                            <Icon icon="ic:round-arrow-back" aria-hidden="true"/>
                            All projects
                        </Link>
                        <header className="project-header">
                            <h1>{title}</h1>
                            {tagline && <p className="tagline">{tagline}</p>}
                            {tags && tags.length > 0 && (
                                <StyledTags aria-label="Tags">
                                    {tags.map((tag) => <li key={tag}>{tag}</li>)}
                                </StyledTags>
                            )}
                            {demo && (
                                <StyledButtons className="mt-4">
                                    <DemoLink href={demo} className="btn btn-project">
                                        Try the live demo
                                    </DemoLink>
                                </StyledButtons>
                            )}
                        </header>
                        {facts && facts.length > 0 && (
                            <aside className="at-a-glance" aria-labelledby="at-a-glance-title">
                                <h2 id="at-a-glance-title">At a glance</h2>
                                <dl>
                                    {facts.map(({label, value}) => (
                                        <React.Fragment key={label}>
                                            <dt>{label}</dt>
                                            <dd>{value}</dd>
                                        </React.Fragment>
                                    ))}
                                </dl>
                            </aside>
                        )}
                    </div>
                    {Writeup && (
                        <StyledWriteup className="writeup">
                            <Writeup/>
                        </StyledWriteup>
                    )}
                </Container>
            </StyledProject>
            <BackToTop home={"Home"}/>
            <Footer/>
        </>
    );
}
