import React from "react";
import ReactDOM from "react-dom/client";
// https://reactjs.org/docs/context.html
import {AppProvider} from "./appContext";
// https://redux.js.org/tutorials/fundamentals/part-5-ui-react#passing-the-store-with-provider
import {Provider} from "react-redux";
import {store} from "./store";
// https://create-react-app.dev/docs/adding-bootstrap
import "bootstrap/dist/css/bootstrap.css";
import App from "./App";

// https://reactjs.org/blog/2022/03/08/react-18-upgrade-guide.html
const root = ReactDOM.createRoot(document.getElementById("root"));

root.render(
    <Provider store={store}>
        <AppProvider>
            <App/>
        </AppProvider>
    </Provider>
);

// The site used to register a service worker, which kept serving an old copy of
// the site after deploys. public/service-worker.js now removes itself; this also
// drops any registration left in browsers that load the page without it.
if ("serviceWorker" in navigator) {
    navigator.serviceWorker
        .getRegistrations()
        .then((registrations) => registrations.forEach((r) => r.unregister()))
        .catch(() => {});
}
