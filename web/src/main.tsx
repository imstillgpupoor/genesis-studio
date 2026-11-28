import { createRoot } from "react-dom/client";
import { App } from "./App";
import { net } from "./net";
import { handleServerMessage, useStudio } from "./store";
import "./styles.css";

net.onMessage = handleServerMessage;
net.onConnection = (connected) => useStudio.setState({ connected });

createRoot(document.getElementById("root")!).render(<App />);
net.connect();
