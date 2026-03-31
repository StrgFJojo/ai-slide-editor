import { useRef, useState, useEffect, type FormEvent } from "react";
import type { ChatMessage } from "../types";

interface Props {
  sessionId: string;
  messages: ChatMessage[];
  onMessagesChange: (msgs: ChatMessage[]) => void;
  onPlanRequested: () => void;
  planLoading?: boolean;
}

export default function ChatPanel({
  sessionId,
  messages,
  onMessagesChange,
  onPlanRequested,
  planLoading,
}: Props) {
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function handleSend(e: FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (!text || streaming) return;

    setInput("");
    const userMsg: ChatMessage = { role: "user", content: text };
    const updated = [...messages, userMsg];
    onMessagesChange(updated);

    setStreaming(true);
    let assistantText = "";

    try {
      const { sendMessage } = await import("../api/client");
      await sendMessage(sessionId, text, (token) => {
        assistantText += token;
        onMessagesChange([
          ...updated,
          { role: "assistant", content: assistantText },
        ]);
      });
    } catch (err: any) {
      assistantText = `[Error] ${err.message}`;
    }

    onMessagesChange([
      ...updated,
      { role: "assistant", content: assistantText },
    ]);
    setStreaming(false);
  }

  return (
    <div className="chat-panel">
      <div className="messages">
        {messages.map((m, i) => (
          <div key={i} className={`message ${m.role}`}>
            <span className="role">{m.role}</span>
            <p>{m.content}</p>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      <form onSubmit={handleSend} className="chat-input">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Describe what you want to change..."
          disabled={streaming}
        />
        <button type="submit" disabled={streaming || !input.trim()}>
          Send
        </button>
        <button
          type="button"
          onClick={onPlanRequested}
          disabled={streaming || planLoading || messages.length === 0}
        >
          {planLoading ? "Planning..." : "Generate Plan"}
        </button>
      </form>
    </div>
  );
}
