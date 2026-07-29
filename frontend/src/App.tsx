import { useState } from "react";
import { theme } from "./theme";
import TopBar from "./components/TopBar";
import ChatPane from "./components/ChatPane";

// Auth is disabled in this deployment (backend AUTH_ENABLED=false); the empty
// key satisfies component props without sending a meaningful credential.
const API_KEY = "";

export default function App() {
  const [sessionId, setSessionId] = useState(() => crypto.randomUUID());

  const clearSession = async () => {
    try {
      await fetch(`/api/chat/${sessionId}`, { method: "DELETE" });
    } finally {
      setSessionId(crypto.randomUUID());
    }
  };

  return (
    <div style={{ height: "100%", display: "flex", flexDirection: "column", background: theme.bg }}>
      <TopBar onClearSession={clearSession} />
      <ChatPane apiKey={API_KEY} sessionId={sessionId} />
    </div>
  );
}
