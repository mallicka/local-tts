import { createRoot } from "react-dom/client";
import "@fontsource-variable/inter";
import "./style.css";
import App from "./App";
import { Overlay } from "./components/Overlay";
const overlay = new URLSearchParams(location.search).has("overlay");
if (overlay) document.documentElement.classList.add("floating");
createRoot(document.getElementById("root")!).render(
  overlay ? <Overlay /> : <App />,
);
