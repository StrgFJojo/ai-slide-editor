import { useRef, useState, type FormEvent } from "react";

interface Props {
  onSessionCreated: (data: {
    sessionId: string;
    sceneGraph: any;
    referenceStyle: any;
  }) => void;
  disabled?: boolean;
}

export default function FileUpload({ onSessionCreated, disabled }: Props) {
  const pptxRef = useRef<HTMLInputElement>(null);
  const refRef = useRef<HTMLInputElement>(null);
  const [slideIndex, setSlideIndex] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const file = pptxRef.current?.files?.[0];
    if (!file) return;

    setLoading(true);
    setError(null);

    try {
      const { createSession } = await import("../api/client");
      const refFile = refRef.current?.files?.[0] ?? null;
      const data = await createSession(file, slideIndex, refFile);
      onSessionCreated({
        sessionId: data.session_id,
        sceneGraph: data.scene_graph,
        referenceStyle: data.reference_style,
      });
    } catch (err: any) {
      setError(err.message ?? "Upload failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="file-upload">
      <div className="field">
        <label htmlFor="pptx">Working Deck (.pptx)</label>
        <input
          id="pptx"
          ref={pptxRef}
          type="file"
          accept=".pptx"
          required
          disabled={disabled || loading}
        />
      </div>

      <div className="field">
        <label htmlFor="ref">Reference Deck (optional)</label>
        <input
          id="ref"
          ref={refRef}
          type="file"
          accept=".pptx"
          disabled={disabled || loading}
        />
      </div>

      <div className="field">
        <label htmlFor="slide-idx">Slide Index</label>
        <input
          id="slide-idx"
          type="number"
          min={0}
          value={slideIndex}
          onChange={(e) => setSlideIndex(Number(e.target.value))}
          disabled={disabled || loading}
          style={{ width: 60 }}
        />
      </div>

      <button type="submit" disabled={disabled || loading}>
        {loading ? "Uploading..." : "Start Session"}
      </button>

      {error && <p className="error">{error}</p>}
    </form>
  );
}
