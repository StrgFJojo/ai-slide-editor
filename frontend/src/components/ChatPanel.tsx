import { useRef, useState, useEffect, useMemo, type FormEvent } from "react";
import type { ChatMessage } from "../types";

const INSTRUCTION_START = "===INSTRUCTIONS_START===";
const INSTRUCTION_END = "===INSTRUCTIONS_END===";

interface Props {
  sessionId: string;
  messages: ChatMessage[];
  onMessagesChange: (msgs: ChatMessage[]) => void;
  onPlanRequested: () => void;
  planLoading?: boolean;
}

function extractInstructions(content: string): string | null {
  const startIdx = content.lastIndexOf(INSTRUCTION_START);
  const endIdx = content.lastIndexOf(INSTRUCTION_END);
  if (startIdx === -1 || endIdx === -1 || endIdx <= startIdx) return null;
  return content.slice(startIdx + INSTRUCTION_START.length, endIdx).trim();
}

function formatMessage(content: string): string {
  return content
    .replace(INSTRUCTION_START, "")
    .replace(INSTRUCTION_END, "");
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

  // Check if the latest assistant message contains a precise instruction block
  const latestInstructions = useMemo(() => {
    for (let i = messages.length - 1; i >= 0; i--) {
      if (messages[i].role === "assistant") {
        return extractInstructions(messages[i].content);
      }
    }
    return null;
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
            <p>{formatMessage(m.content)}</p>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      {/* Instruction confirmation banner */}
      {latestInstructions && !streaming && (
        <div className="instruction-confirm">
          <p className="confirm-label">Instructions ready to apply:</p>
          <pre className="confirm-instructions">{latestInstructions}</pre>
          <div className="confirm-actions">
            <button
              onClick={onPlanRequested}
              disabled={planLoading}
              className="btn-confirm"
            >
              {planLoading ? "Generating plan..." : "Confirm & Generate Plan"}
            </button>
            <span className="confirm-hint">
              or keep chatting to adjust
            </span>
          </div>
        </div>
      )}

      <form onSubmit={handleSend} className="chat-input">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={
            latestInstructions
              ? "Adjust instructions or confirm above..."
              : "Describe what you want to change..."
          }
          disabled={streaming}
        />
        <button type="submit" disabled={streaming || !input.trim()}>
          Send
        </button>
      </form>
    </div>
  );
}
