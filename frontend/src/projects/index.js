/* Projects
 **************************************************************
  One entry per project. The list page (/My-Projects) shows the card fields;
  each project gets its own page at /projects/<slug> with the write-up.

  Fields:
    slug      URL name, e.g. "movie-recommender" -> /projects/movie-recommender
    title     project name
    tagline   one sentence, shown under the title
    summary   2-3 sentences for the card on the list page
    image     imported image, shown on the card and the project page
    tags      short labels, e.g. ["Recommender systems", "Python"]
    demo      optional: link to a live demo; leave out if there is none
    facts     optional: [{label, value}] for the "At a glance" box
    Writeup   component with the article body: <section>s with <h2>, <p>, <figure> ...
*/
import MovieImage from "../images/movie.jpg";
import MovieRecommenderWriteup from "./MovieRecommenderWriteup";

export const projects = [
    {
        slug: "movie-recommender",
        title: "Movie Recommender",
        tagline: "Pick a few films you like and get ten suggestions, learned from the viewing habits of 162,000 people.",
        summary: "A collaborative-filtering recommender trained on the MovieLens 25M dataset. It learns a short numeric profile for every movie from who watched what, and builds one for you on the spot from the films you pick.",
        image: MovieImage,
        tags: ["Recommender systems", "Matrix factorization", "Python", "Flask"],
        demo: "/MovieRecommender",
        facts: [
            {label: "Dataset", value: "MovieLens 25M: 25 million ratings of 62,000 movies by 162,000 people"},
            {label: "Method", value: "Implicit-feedback matrix factorization (alternating least squares)"},
            {label: "Model", value: "56 factors per movie, trained with the implicit library"},
            {label: "Stack", value: "Python, implicit, Flask, React, Docker, Caddy"},
        ],
        Writeup: MovieRecommenderWriteup,
    },
];

export function findProject(slug) {
    return projects.find((project) => project.slug === slug);
}
