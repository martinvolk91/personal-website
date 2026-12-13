import React from "react";
import {useSelector} from "react-redux";
import {Link} from "react-router-dom";
import {selectData} from "./homeSlice";
import styled from "styled-components";
// Data
import {projects} from "../projects";
// Components
import {Container} from "react-bootstrap";
import {BackToTop, Title} from "../components/globalStyledComponents";
import Footer from "../components/Footer";

const light = ({theme}) => theme.name === "light";

const StyledSection = styled.section`
  min-height: calc(100vh - var(--min-footer-height) - var(--nav-height));
  padding: 3rem 0 5rem;

  .project-list {
    max-width: 62rem;
    margin: 1rem auto 0;
    display: flex;
    flex-direction: column;
    gap: 2rem;
  }
`;

export const StyledTags = styled.ul`
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
  padding: 0;
  margin: 0;
  list-style: none;

  li {
    padding: 0.2rem 0.65rem;
    border-radius: 999px;
    font-size: 0.78rem;
    line-height: 1.4;
    background: ${(p) => (light(p) ? "rgba(49, 110, 126, 0.1)" : "rgba(97, 219, 251, 0.12)")};
    color: ${(p) => (light(p) ? "var(--primary-dark)" : "var(--primary-light)")};
  }
`;

export const StyledButtons = styled.div`
  display: flex;
  flex-wrap: wrap;
  gap: 0.75rem;

  .btn {
    padding: 0.5rem 1.15rem;
    border-radius: 0.5rem;
    font-weight: 600;
  }

  .btn-project {
    background: var(--primary);
    border: 1px solid var(--primary);
    color: #27272a;

    &:hover,
    &:focus-visible {
      background: var(--primary-light);
      border-color: var(--primary-light);
      color: #27272a;
    }
  }

  .btn-project-outline {
    background: transparent;
    border: 1px solid ${(p) => (light(p) ? "rgba(69, 65, 60, 0.35)" : "rgba(251, 253, 255, 0.35)")};
    color: ${({theme}) => theme.color};

    &:hover,
    &:focus-visible {
      border-color: var(--primary);
      color: ${({theme}) => theme.color};
    }
  }
`;

// Internal demos (e.g. "/MovieRecommender") use the router, external ones a plain link
export function DemoLink({href, className, children}) {
    if (/^https?:\/\//.test(href)) {
        return <a href={href} className={className}>{children}</a>;
    }
    return <Link to={href} className={className}>{children}</Link>;
}

const StyledProjectCard = styled.article`
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border-radius: 1rem;
  border: 1px solid ${(p) => (light(p) ? "rgba(69, 65, 60, 0.14)" : "rgba(251, 253, 255, 0.12)")};
  background: ${(p) => (light(p) ? "rgba(255, 255, 255, 0.6)" : "rgba(255, 255, 255, 0.04)")};
  box-shadow: ${(p) => (light(p) ? "0 1px 3px rgba(69, 65, 60, 0.08)" : "none")};

  .project-image {
    width: 100%;
    height: 12rem;
    object-fit: cover;
    background: ${(p) => (light(p) ? "#fff" : "#1f1f22")};
  }

  .project-body {
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 0.9rem;
    padding: 1.5rem;
  }

  .project-title {
    margin: 0;
    font-size: 1.5rem;
    font-weight: 700;
  }

  .project-tagline {
    margin: 0.35rem 0 0;
    font-size: 1.05rem;
    opacity: 0.85;
  }

  .project-summary {
    margin: 0;
    line-height: 1.6;
    opacity: 0.85;
  }

  @media screen and (min-width: 768px) {
    flex-direction: row;

    .project-image {
      width: 16rem;
      height: auto;
      min-height: 100%;
      flex-shrink: 0;
    }

    .project-body {
      padding: 1.75rem 2rem;
    }
  }
`;

function ProjectCard({project}) {
    const {slug, title, tagline, summary, image, tags, demo} = project;
    return (
        <StyledProjectCard>
            {image && <img src={image} alt="" className="project-image"/>}
            <div className="project-body">
                <div>
                    <h3 className="project-title">{title}</h3>
                    {tagline && <p className="project-tagline">{tagline}</p>}
                </div>
                {tags && tags.length > 0 && (
                    <StyledTags aria-label="Tags">
                        {tags.map((tag) => <li key={tag}>{tag}</li>)}
                    </StyledTags>
                )}
                {summary && <p className="project-summary">{summary}</p>}
                <StyledButtons className="mt-auto pt-1">
                    <Link to={`/projects/${slug}`} className="btn btn-project">
                        How it works
                    </Link>
                    {demo && (
                        <DemoLink href={demo} className="btn btn-project-outline">
                            Try the demo
                        </DemoLink>
                    )}
                </StyledButtons>
            </div>
        </StyledProjectCard>
    );
}

export default function MyProjects() {
    const {name} = useSelector(selectData);

    React.useEffect(
        function () {
            document.title = `${name} | My Projects`;
        },
        [name]
    );

    return (
        <>
            <main>
                <StyledSection>
                    <Container className="d-flex">
                        <Title>
                            <h2>
                                My Projects
                            </h2>
                            <div className="underline"></div>
                        </Title>
                    </Container>
                    <Container>
                        <div className="project-list">
                            {projects.map((project) => (
                                <ProjectCard key={project.slug} project={project}/>
                            ))}
                        </div>
                    </Container>
                </StyledSection>
            </main>
            <BackToTop home={"Home"}/>
            <Footer/>
        </>
    );
}
