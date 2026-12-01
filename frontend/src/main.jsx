import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { AuthProvider } from "./auth";
import { ConfigProvider } from "./config";
import { LangProvider } from "./i18n";
import "./index.css";

createRoot(document.getElementById("root")).render(
  <React.StrictMode><LangProvider><ConfigProvider><AuthProvider><App /></AuthProvider></ConfigProvider></LangProvider></React.StrictMode>
);
