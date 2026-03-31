import type {
  ActionPlan,
  ChatMessage,
  DiffSummary,
  ReferenceStyleSummary,
  SceneGraph,
} from "../types";

const BASE = "";

// ---------------------------------------------------------------------------
// Session lifecycle
// ---------------------------------------------------------------------------

export async function createSession(
  pptxFile: File,
  slideIndex: number,
  referenceFile?: File | null
): Promise<{
  session_id: string;
  scene_graph: SceneGraph;
  reference_style: ReferenceStyleSummary | null;
}> {
  const form = new FormData();
  form.append("pptx_file", pptxFile);
  form.append("slide_index", String(slideIndex));
  if (referenceFile) {
    form.append("reference_file", referenceFile);
  }
  const res = await fetch(`${BASE}/sessions`, { method: "POST", body: form });
  if (!res.ok) throw new Error((await res.json()).detail ?? res.statusText);
  return res.json();
}

// ---------------------------------------------------------------------------
// Chat (SSE streaming)
// ---------------------------------------------------------------------------

export async function sendMessage(
  sessionId: string,
  message: string,
  onToken: (token: string) => void
): Promise<string> {
  const res = await fetch(`${BASE}/sessions/${sessionId}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message }),
  });

  if (!res.ok) throw new Error((await res.json()).detail ?? res.statusText);
  if (!res.body) throw new Error("No response body");

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let fullText = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    const chunk = decoder.decode(value, { stream: true });
    // Parse SSE lines: "data: <token>\n\n"
    for (const line of chunk.split("\n")) {
      if (!line.startsWith("data: ")) continue;
      const payload = line.slice(6);
      if (payload === "[DONE]") break;
      if (payload.startsWith("[ERROR]")) throw new Error(payload);
      fullText += payload;
      onToken(payload);
    }
  }
  return fullText;
}

// ---------------------------------------------------------------------------
// Plan + apply + undo + download
// ---------------------------------------------------------------------------

export async function generatePlan(
  sessionId: string
): Promise<ActionPlan> {
  const res = await fetch(`${BASE}/sessions/${sessionId}/plan`, {
    method: "POST",
  });
  if (!res.ok) throw new Error((await res.json()).detail ?? res.statusText);
  const data = await res.json();
  return data.action_plan;
}

export async function applyPlan(
  sessionId: string
): Promise<{ updated_scene_graph: SceneGraph; diff: DiffSummary }> {
  const res = await fetch(`${BASE}/sessions/${sessionId}/apply`, {
    method: "POST",
  });
  if (!res.ok) throw new Error((await res.json()).detail ?? res.statusText);
  return res.json();
}

export async function undo(
  sessionId: string
): Promise<{ scene_graph: SceneGraph }> {
  const res = await fetch(`${BASE}/sessions/${sessionId}/undo`, {
    method: "POST",
  });
  if (!res.ok) throw new Error((await res.json()).detail ?? res.statusText);
  return res.json();
}

export function downloadUrl(sessionId: string): string {
  return `${BASE}/sessions/${sessionId}/download`;
}
