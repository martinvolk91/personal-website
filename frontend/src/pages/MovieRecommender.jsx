import React, {useState, useEffect, useMemo} from 'react';
import {useSelector} from "react-redux";
import {selectData} from "../pages/homeSlice";
import Papa from 'papaparse';
import styled from 'styled-components';
import MovieCard from "../components/movie-recommender/MovieCard";
import {
    Alert,
    FormControl,
    InputGroup,
    Pagination,
    Button
} from "react-bootstrap";
import {Icon} from "@iconify/react";
import {Link} from "react-router-dom";
import {Title} from "../components/globalStyledComponents";

const ListsContainer = styled.div`
  display: flex;
  height: 90vh;
`;

const ListWrapper = styled.div`
  flex: 1;
  margin: 8px;
  display: flex;
  flex-direction: column;
`;

const ListContainer = styled.div`
  flex: 1;
  padding: 16px;
  border: 1px solid #ccc;
  overflow-y: auto; /* Add scroll when content exceeds the container height */
  max-height: ${(props) => props.maxHeight}px;
`;

const CenteredButton = styled(Button)`
  margin-top: 45vh; /* Add margin to separate from lists */
  height: 50px;
//  background-color: ${({theme}) => theme.background};
`;

const PaginationContainer = styled.div`
  display: flex;
  justify-content: center;
  align-items: center;
  margin-top: 20px;
`;

const StyledPagination = styled(Pagination)`
  margin: 0;
`;

// Public S3 URL of the movie catalogue (tab-separated: movie_id, title)
const MOVIES_TSV_URL = 'https://s3.eu-west-1.amazonaws.com/martinvolk.me/movies_recommender/movies.tsv';
const RECOMMEND_URL = '/api/movies/recommend';
const ITEMS_PER_PAGE = 10; // Adjust the number of items per page as needed
const CATALOGUE_ERROR_MESSAGE = 'Could not load the movie list. Please refresh the page to try again.';
const RECOMMEND_ERROR_MESSAGE = 'Could not get recommendations. Please try again later.';

// Compare titles, placing special characters and numbers at the end
function compareTitles(a, b) {
    const titleA = a.title.toUpperCase();
    const titleB = b.title.toUpperCase();

    if (/^[^a-zA-Z]/.test(titleA) && /^[^a-zA-Z]/.test(titleB)) {
        return titleA.localeCompare(titleB);
    } else if (/^[^a-zA-Z]/.test(titleA)) {
        return 1;
    } else if (/^[^a-zA-Z]/.test(titleB)) {
        return -1;
    } else {
        return titleA.localeCompare(titleB);
    }
}

// Parses the catalogue TSV into [{movie_id, title}], sorted by title
function parseCatalogue(tsvText) {
    const result = Papa.parse(tsvText, {
        header: true,
        dynamicTyping: true,
        skipEmptyLines: true,
        delimiter: "\t",
    });
    const movies = result.data
        .filter((row) => Number.isInteger(row.movie_id) && row.title != null)
        .map((row) => ({movie_id: row.movie_id, title: String(row.title)}));
    movies.sort(compareTitles);
    return movies;
}

// Resolves to the recommended titles (rank order). Rejects with an Error whose
// message is safe to show to the user: the backend's {"error": "..."} message
// if there is one, otherwise a generic message.
async function fetchRecommendations(movieIds) {
    let response;
    try {
        response = await fetch(RECOMMEND_URL, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({movie_ids: movieIds}),
        });
    } catch (networkError) {
        console.error('Error:', networkError);
        throw new Error(RECOMMEND_ERROR_MESSAGE);
    }

    let body;
    try {
        body = await response.json();
    } catch {
        body = undefined; // Not JSON, e.g. an HTML error page from a proxy
    }

    if (!response.ok) {
        const backendMessage = body && typeof body.error === 'string' && body.error.trim();
        throw new Error(backendMessage || RECOMMEND_ERROR_MESSAGE);
    }
    if (!Array.isArray(body) || !body.every((title) => typeof title === 'string')) {
        throw new Error(RECOMMEND_ERROR_MESSAGE);
    }
    return body;
}

function ImplicitMovieRecommend() {
    // Sorted catalogue; never modified after it is loaded
    const [catalogue, setCatalogue] = useState([]);
    const [catalogueStatus, setCatalogueStatus] = useState('loading'); // 'loading' | 'loaded' | 'error'
    // Selected movies, in the order the user picked them
    const [selected, setSelected] = useState([]);
    const [recommendations, setRecommendations] = useState([]);
    const [recommendError, setRecommendError] = useState('');
    const [loading, setLoading] = useState(false);
    const [currentPage, setCurrentPage] = useState(1);
    const [searchTerm, setSearchTerm] = useState('');
    const [loadingMessage, setLoadingMessage] = useState('');
    const {name} = useSelector(selectData);

    useEffect(() => {
        document.title = `${name} | Movie Recommender`;
    }, [name]);

    // Load the catalogue once, on mount
    useEffect(() => {
        let cancelled = false;

        fetch(MOVIES_TSV_URL)
            .then((response) => {
                if (!response.ok) {
                    throw new Error(`HTTP ${response.status}`);
                }
                return response.text();
            })
            .then((tsvText) => {
                if (cancelled) {
                    return;
                }
                const movies = parseCatalogue(tsvText);
                if (movies.length === 0) {
                    throw new Error('No movies found in the catalogue');
                }
                setCatalogue(movies);
                setCatalogueStatus('loaded');
            })
            .catch((error) => {
                console.error('Error fetching the movie catalogue:', error);
                if (!cancelled) {
                    setCatalogueStatus('error');
                }
            });

        return () => {
            cancelled = true;
        };
    }, []);

    // Available = catalogue minus selected, so a movie moved back from the
    // selection returns to its sorted position
    const available = useMemo(() => {
        const selectedIds = new Set(selected.map((movie) => movie.movie_id));
        return catalogue.filter((movie) => !selectedIds.has(movie.movie_id));
    }, [catalogue, selected]);

    const filteredMovies = useMemo(() => {
        const term = searchTerm.toLowerCase();
        if (term === '') {
            return available;
        }
        return available.filter((movie) => movie.title.toLowerCase().includes(term));
    }, [available, searchTerm]);

    const totalPages = Math.ceil(filteredMovies.length / ITEMS_PER_PAGE);
    const lastPage = Math.max(totalPages, 1);
    // Clamp when the number of pages shrinks (e.g. after selecting the last
    // movie on the last page). `page` is used for rendering so there is no
    // flash of an empty page; the effect brings the state in line.
    const page = Math.min(currentPage, lastPage);

    useEffect(() => {
        if (currentPage > lastPage) {
            setCurrentPage(lastPage);
        }
    }, [currentPage, lastPage]);

    const selectMovie = (movie) => {
        setSelected((prev) =>
            prev.some((m) => m.movie_id === movie.movie_id) ? prev : [...prev, movie]
        );
    };

    const deselectMovie = (movie) => {
        setSelected((prev) => prev.filter((m) => m.movie_id !== movie.movie_id));
    };

    const handleSearchChange = (e) => {
        setSearchTerm(e.target.value);
        setCurrentPage(1);
    };

    function sendSelection() {
        if (selected.length === 0) {
            return;
        }
        setRecommendations([]); // Empty the results
        setRecommendError('');
        setLoading(true);
        setLoadingMessage('Loading...'); // Display loading message

        const movieIds = selected.map((movie) => movie.movie_id);

        setTimeout(() => {
            fetchRecommendations(movieIds)
                .then((titles) => {
                    setRecommendations(titles);
                })
                .catch((error) => {
                    console.error('Error:', error);
                    setRecommendError(error.message || RECOMMEND_ERROR_MESSAGE);
                })
                .finally(() => {
                    setLoading(false);
                    setLoadingMessage(''); // Clear loading message
                });
        }, 150);
    }

    const goToPage = (pageNumber) => {
        setCurrentPage(Math.min(Math.max(pageNumber, 1), lastPage));
    };

    // Window of up to 3 page numbers around the current page, plus first/last
    const startPage = Math.max(1, page - 1);
    const endPage = Math.min(totalPages, page + 1);

    return (
        <>
            <p className="small text-end mx-3 mt-2 mb-0">
                <Link to="/projects/movie-recommender">How does it work?</Link>
            </p>
            <ListsContainer>
                <ListWrapper>
                    <Title>
                        <h3>Available movies</h3>
                    </Title>
                    <ListContainer>
                        <InputGroup className="mx-auto mb-3">
                            <InputGroup.Text id="search">
                                <Icon icon="ic:round-search"/>
                            </InputGroup.Text>
                            <FormControl
                                placeholder="Search movies"
                                aria-label="Search movies"
                                aria-describedby="search"
                                onChange={handleSearchChange}
                            />
                        </InputGroup>
                        {catalogueStatus === 'error' && (
                            <Alert variant="danger">{CATALOGUE_ERROR_MESSAGE}</Alert>
                        )}
                        {catalogueStatus === 'loaded' && filteredMovies.length === 0 && (
                            <p className="text-center">No movies match your search.</p>
                        )}
                        <ul style={{paddingLeft: 0}}>
                            {filteredMovies
                                .slice((page - 1) * ITEMS_PER_PAGE, page * ITEMS_PER_PAGE)
                                .map((movie) => (
                                    <MovieCard key={movie.movie_id} title={movie.title}
                                               onClick={() => selectMovie(movie)}>
                                    </MovieCard>
                                ))}
                        </ul>
                        <PaginationContainer>
                            <StyledPagination>
                                <Pagination.Prev
                                    onClick={() => goToPage(page - 1)}
                                    disabled={page <= 1}
                                />
                                {startPage > 1 && (
                                    <>
                                        <Pagination.Item onClick={() => goToPage(1)}>
                                            1
                                        </Pagination.Item>
                                        {startPage > 2 && (
                                            <Pagination.Ellipsis disabled/>
                                        )}
                                    </>
                                )}
                                {Array.from({length: 3}).map((_, index) => {
                                    const pageNumber = page - 1 + index;
                                    if (pageNumber >= startPage && pageNumber <= endPage) {
                                        return (
                                            <Pagination.Item
                                                key={pageNumber}
                                                onClick={() => goToPage(pageNumber)}
                                                active={pageNumber === page}
                                            >
                                                {pageNumber}
                                            </Pagination.Item>
                                        );
                                    }
                                    return null;
                                })}
                                {endPage < totalPages && (
                                    <>
                                        {endPage < totalPages - 1 && (
                                            <Pagination.Ellipsis disabled/>
                                        )}
                                        <Pagination.Item onClick={() => goToPage(totalPages)}>
                                            {totalPages}
                                        </Pagination.Item>
                                    </>
                                )}
                                <Pagination.Next
                                    onClick={() => goToPage(page + 1)}
                                    disabled={page >= totalPages}
                                />
                            </StyledPagination>
                        </PaginationContainer>
                    </ListContainer>
                </ListWrapper>
                <ListWrapper>
                    <Title>
                        <h3>Your selection</h3>
                    </Title>
                    <ListContainer>
                        <ul style={{paddingLeft: 0}}>
                            {selected.map((movie) => (
                                <MovieCard
                                    key={movie.movie_id}
                                    title={movie.title}
                                    onClick={() => deselectMovie(movie)}
                                >
                                </MovieCard>
                            ))}
                        </ul>
                    </ListContainer>
                </ListWrapper>
                <CenteredButton
                    variant="primary"
                    onClick={sendSelection}
                    disabled={loading || selected.length === 0}
                >
                    {loading ? loadingMessage : 'Execute'}
                </CenteredButton>
                <ListWrapper>
                    <Title>
                        <h3>Top 10 recommended for you</h3>
                    </Title>
                    <ListContainer>
                        {recommendError && (
                            <Alert variant="danger">{recommendError}</Alert>
                        )}
                        <ul style={{paddingLeft: 0}}>
                            {recommendations.map((title, rank) => (
                                // The list is only ever replaced as a whole, so the rank is a stable key
                                <MovieCard key={rank} title={title}>
                                </MovieCard>
                            ))}
                        </ul>
                    </ListContainer>
                </ListWrapper>
            </ListsContainer>
        </>
    );
}

export default ImplicitMovieRecommend;
