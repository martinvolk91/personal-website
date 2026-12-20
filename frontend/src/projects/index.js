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
import LaserScannerImage from "../images/laser-scanner/card.jpg";
import LaserScannerWriteup from "./LaserScannerWriteup";
import TimeSpaceMapImage from "../images/time-space-map/card.jpg";
import TimeSpaceMapWriteup from "./TimeSpaceMapWriteup";

export const projects = [
    {
        slug: "movie-recommender",
        title: "Movie Recommender",
        tagline: "Pick a few films you like and get ten suggestions, learned from the viewing habits of 162,000 people.",
        summary: "A collaborative-filtering recommender trained on the MovieLens 25M dataset. It learns a short numeric profile for every movie from who watched what, and builds one for you on the spot from the films you pick.",
        image: MovieImage,
        tags: ["Recommender systems", "Matrix factorization", "Python"],
        demo: "/MovieRecommender",
        facts: [
            {label: "Dataset", value: "MovieLens 25M: 25 million ratings of 62,000 movies by 162,000 people"},
            {label: "Method", value: "Implicit-feedback matrix factorization (alternating least squares)"},
            {label: "Model", value: "56 factors per movie, trained with the implicit library"},
        ],
        Writeup: MovieRecommenderWriteup,
    },
    {
        slug: "laser-plank-scanner",
        title: "Laser Plank Scanner",
        tagline: "Measuring planks in 3D on a conveyor with one camera and a line laser, to find where to cut them.",
        summary: "A laser-triangulation scanner that turns video of a passing plank into a 3D point cloud, and tries to find where its flat top ends so the cutting line can be placed. The scanning worked; the planks turned out too curved for a single camera to find the cut reliably, and the project was stopped in August 2026.",
        image: LaserScannerImage,
        tags: ["Computer vision", "Laser triangulation", "Point clouds", "OpenCV", "Python"],
        facts: [
            {label: "Hardware", value: "One 1080p camera and a green line laser above a conveyor"},
            {label: "Method", value: "Laser triangulation with sub-pixel line detection, then height-profile analysis of the point cloud"},
            {label: "Output", value: "A 3D point cloud of every plank, about 60,000–180,000 points each"},
            {label: "Status", value: "Stopped in August 2026: too unreliable on curved planks"},
        ],
        Writeup: LaserScannerWriteup,
    },
    {
        slug: "time-space-map",
        title: "Time-Space Map of Vienna",
        tagline: "Vienna's U-Bahn redrawn so that the distance on the map is the travel time from the station you pick.",
        summary: "Every station keeps its direction from the station you choose, but sits as far away as it takes to get there. Built from Wiener Linien open data and journey-planner times between all 95 U-Bahn stations.",
        image: TimeSpaceMapImage,
        tags: ["Data visualization", "Open data", "Public transport", "Python"],
        demo: "/TimeSpaceMap",
        facts: [
            {label: "Data", value: "Wiener Linien open data and journey planner: 95 U-Bahn stations, 9,025 station pairs"},
            {label: "Snapshot", value: "Wednesday 1 December 2021, 12:00"},
            {label: "Method", value: "Each station keeps its direction from the centre station; its distance is the travel time in minutes"},
        ],
        Writeup: TimeSpaceMapWriteup,
    },
];

export function findProject(slug) {
    return projects.find((project) => project.slug === slug);
}
