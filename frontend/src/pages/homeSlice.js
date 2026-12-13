import {createSlice} from "@reduxjs/toolkit";
// Images
import avatar from "../images/github-avatar.png";

// Static profile data. This used to be fetched from the GitHub API on page
// load, which meant a GitHub outage or rate limit took the whole site down.
const initialState = {
    data: {
        name: "Martin Volk",
        avatar_url: avatar,
        html_url: "https://github.com/martinvolk91",
    },
};

export const homeSlice = createSlice({
    name: "home",
    initialState,
    reducers: {},
});

export const selectData = (state) => state.home.data;

export default homeSlice.reducer;
