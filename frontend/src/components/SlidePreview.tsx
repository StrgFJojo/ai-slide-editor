import type { SceneGraph, SceneObject } from "../types";

interface Props {
  sceneGraph: SceneGraph | null;
}

const PREVIEW_WIDTH = 480;

function objectColor(obj: SceneObject): string {
  if (obj.style.fill_color) return `#${obj.style.fill_color}`;
  if (obj.type === "text_box") return "#f0f4ff";
  if (obj.type === "picture") return "#e8e8e8";
  return "#f5f5f5";
}

export default function SlidePreview({ sceneGraph }: Props) {
  if (!sceneGraph) {
    return <div className="slide-preview empty">No slide loaded</div>;
  }

  const scale = PREVIEW_WIDTH / sceneGraph.width;
  const previewHeight = sceneGraph.height * scale;

  return (
    <div className="slide-preview">
      <div
        className="slide-canvas"
        style={{
          width: PREVIEW_WIDTH,
          height: previewHeight,
          position: "relative",
          background: "#fff",
          border: "1px solid #ccc",
          overflow: "hidden",
        }}
      >
        {sceneGraph.objects.map((obj) => {
          const left = obj.x * scale;
          const top = obj.y * scale;
          const w = obj.width * scale;
          const h = obj.height * scale;
          const fontSize = obj.style.font_size
            ? Math.max(8, obj.style.font_size * scale * 0.7)
            : 9;

          return (
            <div
              key={obj.id}
              title={`${obj.id} (${obj.candidate_roles.join(", ")})`}
              style={{
                position: "absolute",
                left,
                top,
                width: w,
                height: h,
                background: objectColor(obj),
                border: "1px solid #ccc",
                fontSize,
                lineHeight: 1.2,
                overflow: "hidden",
                padding: 2,
                boxSizing: "border-box",
                fontFamily: obj.style.font_family ?? "sans-serif",
                fontWeight: obj.style.bold ? 700 : 400,
                fontStyle: obj.style.italic ? "italic" : "normal",
              }}
            >
              {obj.text ?? ""}
            </div>
          );
        })}
      </div>
      <p className="meta">
        {sceneGraph.objects.length} object(s) &middot; slide{" "}
        {sceneGraph.slide_index}
      </p>
    </div>
  );
}
