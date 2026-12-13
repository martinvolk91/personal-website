// Icons - https://icon-sets.iconify.design/
import {Icon} from "@iconify/react";

// Projects Images (add your images to the images directory and import below)
import Logo from "./images/logo.svg";

// Hero Images (add your images to the /images directory with the same names)
//import HeroLight from "./images/hero-light.jpg";
//import HeroDark from "./images/hero-dark.jpg";

import ViennaLight from "./images/vienna-light.jpg";
import ViennaDark from "./images/vienna-dark.jpg";

import Movie from "./images/movie.jpg";

// If you change the import names above then you need to change the export names below
//export {HeroLight as Light};
//export {HeroDark as Dark};
export {ViennaLight as Light};
export {ViennaDark as Dark};



/* START HERE
 **************************************************************
  Add your GitHub username (string - "YourUsername") below.
*/
export const githubUsername = "martinvolk91";

// Navbar Logo image
export const navLogo = undefined;

// Blog link icon - https://icon-sets.iconify.design/
export const Blog = <Icon icon="ph:link-bold"/>;

/* About Me
 **************************************************************
  The introduction shown in the About Me section.
*/
export const aboutMe = (
    <>
        <p>
            Hi, I'm Martin. I'm a computer scientist at heart, and I work as a data scientist and software
            developer. I studied computer science at the University of Ljubljana and later started a master's
            in cognitive science, focusing on cognitive psychology, though I never finished it.
        </p>
        <p>
            I spent seven years at an international online sports entertainment company, first in business
            intelligence and analytics, and later building recommender systems and machine learning models
            for CRM and personalisation. Since February 2024 I've been working at a
            B2B company that provides analytics solutions to online casinos and mobile game studios.
        </p>
        <p>
            This site is where I share things I build and topics I find interesting. Have a look
            at <a href="/My-Projects">My Projects</a> for demos, or browse my interests below.
        </p>
    </>
);

/* Interests
 **************************************************************
  Each interest shows its name with the summary below it. Optional field:
  link ({url, label}), shown after the summary.
  Icons - https://icon-sets.iconify.design/
*/
export const interestData = [
    {
        id: "data-science",
        name: "Data Science",
        icon: "mdi:chart-scatter-plot",
        summary: "Turning messy, real-world data into models and decisions, from exploration and statistics to machine learning in production.",
    },
    {
        id: "information-theory",
        name: "Information Theory",
        icon: "mdi:sine-wave",
        summary: "The mathematics of information: entropy, compression and communication, and how they connect to learning and inference.",
    },
    {
        id: "robotics",
        name: "Robotics",
        icon: "mdi:robot-industrial",
        summary: "Machines that sense, plan and act in the physical world, where perception, control and uncertainty all meet.",
    },
    {
        id: "homomorphic-encryption",
        name: "Homomorphic Encryption",
        icon: "mdi:shield-lock-outline",
        summary: "Computing on encrypted data without decrypting it, so data can be analysed while it stays private.",
    },
    {
        id: "computer-vision",
        name: "Computer Vision",
        icon: "mdi:eye-outline",
        summary: "Teaching computers to understand images and video, from recognising objects to reconstructing scenes.",
    },
    {
        id: "optimization",
        name: "Optimization",
        icon: "mdi:summit",
        summary: "Finding the best solution under constraints: the engine behind machine learning, logistics and scheduling.",
    },
    {
        id: "recommender-systems",
        name: "Recommender Systems",
        icon: "mdi:matrix",
        summary: "Matching people with things they will like. I have built recommendation and personalisation systems in production for several years.",
    },
];

// Resume link (string - "https://YourResumeUrl") - I am using CloudFront to share my resume (https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/Introduction.html)
export const resume = null;

/* Projects
 ************************************************************** 
  List the repo names (string - "your-repo-name") you want to include (they will be sorted alphabetically). If empty, only the first 3 will be included.
*/
export const filteredProjects = ["example-1", "example-2", "example-3"];

// Replace the defualt GitHub image for matching repos below (images imported above - lines 4-5)
export const projectCardImages = [
    {
        name: "example-1",
        image: Logo,
    },
];

export const projectData = [
    {
        image: Movie,
        name: 'Movie Recommender',
        description: "A movie recommender system based on the MovieLens 25M dataset.",
        homepage: "/MovieRecommender",
//        html_url: "https://www.bing.com",
    },
//    {
//        name: 'repo2',
        // other properties
//    },
    // Add more data as needed
];
