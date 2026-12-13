// Write-up for the Movie Recommender project page (/projects/movie-recommender).
// Model facts (56 factors, 60 iterations, regularization 0.07, 162,542 users,
// 62,423 movies) were read from the trained model in
// services/movie-recommender/artifacts; the example recommendations are real
// output of that model.
import {Link} from "react-router-dom";

// R ≈ U × Vᵀ: a sparse users-by-movies table approximated by two thin factor tables
function FactorizationDiagram() {
    // Filled cells of the toy ratings table (row, column)
    const filled = [
        [0, 1], [0, 4], [0, 6], [1, 0], [1, 3], [2, 2], [2, 5], [2, 7],
        [3, 1], [3, 6], [4, 0], [4, 4], [5, 3], [5, 7],
    ];
    const cell = 18;
    const rows = 6;
    const cols = 8;
    const k = 2; // factors drawn in the toy picture (the real model uses 56)

    return (
        <svg
            viewBox="0 0 590 190"
            role="img"
            aria-labelledby="mf-title mf-desc"
            style={{width: "100%", maxWidth: "590px", height: "auto"}}
        >
            <title id="mf-title">Matrix factorization</title>
            <desc id="mf-desc">
                A mostly empty table of people by movies is approximated by multiplying a
                tall, thin table of people's factors with a short, wide table of movies' factors.
            </desc>
            <g fontFamily="inherit" fontSize="13" fill="currentColor" transform="translate(24, 0)">
                {/* Ratings table */}
                <g transform="translate(10, 30)">
                    {Array.from({length: rows}).map((_, r) =>
                        Array.from({length: cols}).map((__, c) => {
                            const isFilled = filled.some(([fr, fc]) => fr === r && fc === c);
                            return (
                                <rect
                                    key={`${r}-${c}`}
                                    x={c * cell}
                                    y={r * cell}
                                    width={cell - 2}
                                    height={cell - 2}
                                    rx="2"
                                    fill={isFilled ? "var(--primary)" : "currentColor"}
                                    fillOpacity={isFilled ? 1 : 0.08}
                                />
                            );
                        })
                    )}
                    <text x={(cols * cell) / 2} y={-12} textAnchor="middle">Movies</text>
                    <text x={-4} y={(rows * cell) / 2} textAnchor="middle"
                          transform={`rotate(-90, -4, ${(rows * cell) / 2})`}>People</text>
                    <text x={(cols * cell) / 2} y={rows * cell + 22} textAnchor="middle" fillOpacity="0.75">
                        who watched what
                    </text>
                </g>

                <text x="178" y="88" fontSize="26" textAnchor="middle">≈</text>

                {/* People factors: rows × k */}
                <g transform="translate(205, 30)">
                    {Array.from({length: rows}).map((_, r) =>
                        Array.from({length: k}).map((__, c) => (
                            <rect key={`${r}-${c}`} x={c * cell} y={r * cell} width={cell - 2}
                                  height={cell - 2} rx="2" fill="var(--primary)"
                                  fillOpacity={0.35 + ((r * 3 + c * 5) % 6) / 10}/>
                        ))
                    )}
                    <text x={k * cell / 2} y={rows * cell + 22} textAnchor="middle" fillOpacity="0.75">
                        a profile per person
                    </text>
                </g>

                <text x="262" y="88" fontSize="22" textAnchor="middle">×</text>

                {/* Movie factors: k × cols */}
                <g transform="translate(285, 48)">
                    {Array.from({length: k}).map((_, r) =>
                        Array.from({length: cols}).map((__, c) => (
                            <rect key={`${r}-${c}`} x={c * cell} y={r * cell} width={cell - 2}
                                  height={cell - 2} rx="2" fill="var(--primary)"
                                  fillOpacity={0.35 + ((c * 3 + r * 7) % 6) / 10}/>
                        ))
                    )}
                    <text x={(cols * cell) / 2} y={k * cell + 22} textAnchor="middle" fillOpacity="0.75">
                        a profile per movie
                    </text>
                </g>
            </g>
        </svg>
    );
}

export default function MovieRecommenderWriteup() {
    return (
        <>
            <section>
                <h2>What it does</h2>
                <p>
                    You pick a handful of movies you enjoyed, and the recommender suggests ten more you
                    might like. There is no account and nothing is saved: the model works out your taste
                    from the films you picked, on the spot, every time you ask.
                </p>
                <p>
                    For example, picking <em>Toy Story</em>, <em>Finding Nemo</em> and <em>Up</em> returns
                    {" "}<em>Monsters, Inc.</em>, <em>The Incredibles</em>, <em>Shrek</em>, <em>Toy Story 2</em>,
                    {" "}<em>WALL·E</em>, <em>Toy Story 3</em>, <em>Aladdin</em>, <em>Ratatouille</em>,
                    {" "}<em>Back to the Future</em> and <em>The Lion King</em>. The model was never told that
                    these are animated family films. It worked that out by itself, as the rest of this page
                    explains.
                </p>
                <p>
                    You can <Link to="/MovieRecommender">try the live demo</Link>.
                </p>
            </section>

            <section>
                <h2>The idea: learning from other people</h2>
                <p>
                    The recommender uses <strong>collaborative filtering</strong>. It knows nothing about
                    genres, actors or plots. All it has is a record of which people watched which movies,
                    and it relies on one simple observation:
                </p>
                <aside className="callout">
                    People who liked the same things in the past tend to like the same things in the
                    future.
                </aside>
                <p>
                    If many people who watched <em>Toy Story</em> and <em>Finding Nemo</em> also
                    watched <em>Monsters, Inc.</em>, then <em>Monsters, Inc.</em> is a good suggestion for
                    someone who liked the first two. Because it only looks at behaviour, it can find
                    connections that a description of the films would miss, such as two very different
                    films that happen to appeal to the same audience.
                </p>
            </section>

            <section>
                <h2>The data</h2>
                <p>
                    The model is trained on <a href="https://grouplens.org/datasets/movielens/25m/">MovieLens
                    25M</a>, a public research dataset from the GroupLens lab at the University of Minnesota.
                    It contains 25 million ratings of about 62,000 movies by about 162,000 people.
                </p>
                <p>
                    Picture it as a giant table with one row per person and one column per movie. That
                    table has about 10 billion cells, but only 25 million of them are filled: more than
                    99.7% is empty, because each person has seen only a tiny fraction of all movies. The
                    whole job of the recommender is to make good guesses about the empty cells.
                </p>
                <p>
                    MovieLens has star ratings, but the model doesn't use them as scores to predict.
                    It treats the data as <strong>implicit feedback</strong>: what matters is that someone
                    chose to watch and rate a film. This is how most real recommenders work, because
                    streaming services and shops rarely get ratings; they see what people played, clicked
                    or bought. An empty cell then doesn't mean "disliked", only "we don't know", and the
                    model is built with that in mind.
                </p>
            </section>

            <section>
                <h2>Matrix factorization</h2>
                <p>
                    The trick is to describe every person and every movie with a short list of numbers,
                    called <strong>factors</strong>. This model uses 56 of them. They are chosen so that
                    when you combine a person's list with a movie's list (multiply them number by number
                    and add up the results), you get a high score if that person is likely to watch that
                    movie, and a low score if not.
                </p>
                <figure>
                    <FactorizationDiagram/>
                    <figcaption>
                        The huge, mostly empty table is approximated by two much smaller ones: a profile
                        for every person and a profile for every movie. Multiplying them back together
                        fills in every empty cell with a score.
                    </figcaption>
                </figure>
                <p>
                    Nobody tells the model what the factors mean; it discovers them from the data. They
                    often end up capturing recognisable things, such as how family-friendly, how dark or
                    how mainstream a film is, but mostly as mixtures that don't have neat names. Two movies
                    with similar factors are watched by similar people, which is why <em>Toy
                    Story</em> and <em>Monsters, Inc.</em> end up close together.
                </p>
                <p>
                    This also compresses the data enormously: instead of a table with 10 billion cells, the
                    model keeps 56 numbers for each person and each movie.
                </p>
            </section>

            <section>
                <h2>Training with alternating least squares</h2>
                <p>
                    Finding the people factors and the movie factors at the same time is a hard problem.
                    But if you <em>fix</em> the movie factors, finding the best factors for each person is
                    easy: it is an ordinary least-squares fit, the same maths as drawing the best straight
                    line through a set of points. The same holds the other way around.
                </p>
                <p>
                    <strong>Alternating least squares</strong> (ALS) uses exactly that. It starts with random
                    factors and then repeats two steps:
                </p>
                <ol>
                    <li>Keep the movie factors fixed and solve for the best factors for every person.</li>
                    <li>Keep the people factors fixed and solve for the best factors for every movie.</li>
                </ol>
                <p>
                    Each step improves the fit, so the factors settle down after a modest number of
                    rounds; this model ran 60. Every person (and every movie) can be solved independently, so the work
                    spreads well across processor cores.
                </p>
                <p>
                    Two details make it work well for implicit feedback, following the approach of
                    {" "}<a href="http://yifanhu.net/PUB/cf.pdf">Hu, Koren and Volinsky (2008)</a>:
                </p>
                <ul>
                    <li>
                        <strong>Confidence weights.</strong> Watched movies count as strong evidence, and
                        all the empty cells count as weak evidence of "probably not interested". The model
                        tries hard to fit the first and only gently pushes down the second.
                    </li>
                    <li>
                        <strong>Regularization.</strong> A small penalty keeps the factors from growing
                        large, so the model learns general patterns instead of memorising individual
                        people.
                    </li>
                </ul>
            </section>

            <section>
                <h2>Recommending for a new visitor</h2>
                <p>
                    You are not one of the 162,000 people the model was trained on, so there is no profile
                    for you yet. When you send your picks, the server builds one on the spot:
                </p>
                <ol>
                    <li>Your picks become a single new row in the table.</li>
                    <li>
                        With the movie factors fixed, it solves one small least-squares problem to find
                        your 56 factors. This is the same step as in training, and takes milliseconds.
                    </li>
                    <li>
                        It scores every movie against your profile, drops the ones you already picked, and
                        returns the ten highest.
                    </li>
                </ol>
                <p>
                    Your profile is thrown away straight after, so nothing about you is stored and visitors
                    can't affect each other's results.
                </p>
            </section>

            <section>
                <h2>How it's built</h2>
                <ul>
                    <li>
                        <strong>Training</strong> happens offline in Python with
                        the <a href="https://github.com/benfred/implicit">implicit</a> library. The trained
                        model is saved as a single file of about 80 MB.
                    </li>
                    <li>
                        <strong>The API</strong> is a small Flask service in a Docker container. It loads
                        the model once at startup and answers <code>POST /api/movies/recommend</code> with
                        a list of movie ids, replying with ten titles.
                    </li>
                    <li>
                        <strong>The demo page</strong> is part of this React site. It loads the movie list,
                        lets you search and pick films, and calls the API.
                    </li>
                    <li>
                        <strong>Hosting:</strong> everything runs behind a Caddy reverse proxy on one small
                        cloud server, and every push to the repository is deployed automatically.
                    </li>
                </ul>
            </section>

            <section>
                <h2>Limitations</h2>
                <ul>
                    <li>
                        <strong>Popular films get a boost.</strong> Movies that very many people watched
                        are close to almost everyone. Picking <em>The Matrix</em>, <em>Inception</em> and
                        {" "}<em>Interstellar</em> returns sensible films like <em>The Dark Knight</em> and
                        {" "}<em>The Martian</em>, but also <em>The Shawshank Redemption</em>, which is
                        there mostly because everyone has seen it.
                    </li>
                    <li>
                        <strong>New and obscure movies.</strong> A film with only a few ratings has very
                        little behaviour to learn from, so its factors are unreliable and it is rarely
                        recommended. This is known as the cold-start problem.
                    </li>
                    <li>
                        <strong>A snapshot in time.</strong> The data ends in 2019, so newer films are
                        missing.
                    </li>
                </ul>
                <p>
                    Common fixes are to blend in information about the films themselves (genres, tags,
                    descriptions) and to re-rank the results for more variety.
                </p>
            </section>

            <section>
                <h2>Further reading</h2>
                <ul>
                    <li>
                        Y. Hu, Y. Koren and C. Volinsky,
                        {" "}<a href="http://yifanhu.net/PUB/cf.pdf">Collaborative Filtering for Implicit
                        Feedback Datasets</a> (2008), the method behind this model.
                    </li>
                    <li>
                        <a href="https://grouplens.org/datasets/movielens/">MovieLens datasets</a> from
                        GroupLens.
                    </li>
                    <li>
                        <a href="https://github.com/benfred/implicit">implicit</a>, the Python library used
                        for training.
                    </li>
                </ul>
            </section>
        </>
    );
}
