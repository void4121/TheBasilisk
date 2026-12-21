import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import AuthGate from "./components/AuthGate";
import "./index.css";
import { applyTheme, loadTheme } from "./theme";

applyTheme(loadTheme(), false); // before the first paint, so there is no flash of the default theme

ReactDOM.createRoot(document.getElementById("root")!).render(<React.StrictMode><AuthGate><App /></AuthGate></React.StrictMode>);
