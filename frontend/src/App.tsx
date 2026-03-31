import { useState, useCallback } from "react";
import type {
  ActionPlan,
  ChatMessage,
  DiffSummary as DiffType,
  ReferenceStyleSummary,
  SceneGraph,
} from "./types";
import FileUpload from "./components/FileUpload";
import ChatPanel from "./components/ChatPanel";
import SlidePreview from "./components/SlidePreview";
import ActionPlanView from "./components/ActionPlanView";
import DiffSummaryView from "./components/DiffSummary";
import { generatePlan, applyPlan, undo, downloadUrl } from "./api/client";

export default function App() {
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [sceneGraph, setSceneGraph] = useState<SceneGraph | null>(null);
  const [refStyle, setRefStyle] = useState<ReferenceStyleSummary | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [plan, setPlan] = useState<ActionPlan | null>(null);
  const [diff, setDiff] = useState<DiffType | null>(null);
  const [planLoading, setPlanLoading] = useState(false);
  const [applyLoading, setApplyLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSessionCreated = useCallback(
    (data: {
      sessionId: string;
      sceneGraph: SceneGraph;
      referenceStyle: ReferenceStyleSummary | null;
    }) => {
      setSessionId(data.sessionId);
      setSceneGraph(data.sceneGraph);
      setRefStyle(data.referenceStyle);
      setMessages([]);
      setPlan(null);
      setDiff(null);
      setError(null);
    },
    []
  );

  const handlePlanRequested = useCallback(async () => {
    if (!sessionId) return;
    setPlanLoading(true);
    setError(null);
    try {
      const actionPlan = await generatePlan(sessionId);
      setPlan(actionPlan);
      setDiff(null);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setPlanLoading(false);
    }
  }, [sessionId]);

  const handleApply = useCallback(async () => {
    if (!sessionId) return;
    setApplyLoading(true);
    setError(null);
    try {
      const result = await applyPlan(sessionId);
      setSceneGraph(result.updated_scene_graph);
      setDiff(result.diff);
      setPlan(null);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setApplyLoading(false);
    }
  }, [sessionId]);

  const handleUndo = useCallback(async () => {
    if (!sessionId) return;
    setError(null);
    try {
      const result = await undo(sessionId);
      setSceneGraph(result.scene_graph);
      setPlan(null);
      setDiff(null);
    } catch (err: any) {
      setError(err.message);
    }
  }, [sessionId]);

  return (
    <div className="app-layout">
      {/* Top bar */}
      <header className="top-bar">
        <h1>AI Slide Editor</h1>
        {sessionId && (
          <div className="top-actions">
            <button onClick={handleUndo}>Undo</button>
            <a
              href={downloadUrl(sessionId)}
              download="edited_slide.pptx"
              className="btn"
            >
              Download PPTX
            </a>
          </div>
        )}
      </header>

      <div className="main-panels">
        {/* Left panel: upload + chat */}
        <aside className="left-panel">
          {!sessionId ? (
            <FileUpload onSessionCreated={handleSessionCreated} />
          ) : (
            <>
              <FileUpload
                onSessionCreated={handleSessionCreated}
                disabled={false}
              />
              <ChatPanel
                sessionId={sessionId}
                messages={messages}
                onMessagesChange={setMessages}
                onPlanRequested={handlePlanRequested}
                planLoading={planLoading}
              />
            </>
          )}
        </aside>

        {/* Right panel: preview + plan + diff */}
        <main className="right-panel">
          <SlidePreview sceneGraph={sceneGraph} />

          {error && <p className="error">{error}</p>}

          <ActionPlanView
            plan={plan}
            sceneGraph={sceneGraph}
            onApply={handleApply}
            applying={applyLoading}
          />

          <DiffSummaryView diff={diff} />

          {refStyle && (
            <details className="ref-style">
              <summary>Reference Style Summary</summary>
              <pre>{JSON.stringify(refStyle, null, 2)}</pre>
            </details>
          )}
        </main>
      </div>
    </div>
  );
}
