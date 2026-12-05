import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import "./styles.css";
import { applyInitialTheme } from "./theme.jsx";

applyInitialTheme();

createRoot(document.getElementById("root")).render(<App />);
