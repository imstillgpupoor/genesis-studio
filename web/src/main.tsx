import { createRoot } from "react-dom/client";
import { App } from "./App";
import { net } from "./net";
import { handleServerMessage, useStudio } from "./store";
import "@fontsource/atkinson-hyperlegible-next/400.css";
import "@fontsource/atkinson-hyperlegible-next/500.css";
import "@fontsource/atkinson-hyperlegible-next/700.css";
import "@fontsource/atkinson-hyperlegible-mono/400.css";
import "@fontsource/atkinson-hyperlegible-mono/500.css";
import "./design/tokens.css";
import "./styles.css";

net.onMessage = handleServerMessage;
net.onConnection = (connected) => useStudio.setState({ connected });

createRoot(document.getElementById("root")!).render(<App />);
net.connect();
