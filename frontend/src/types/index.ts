// Mirrors the Pydantic schemas from the backend.

export interface StyleProfile {
  fill_color: string | null;
  font_family: string | null;
  font_size: number | null;
  bold: boolean | null;
  italic: boolean | null;
  align: "left" | "center" | "right" | null;
}

export interface ReferenceStyleSummary {
  dominant_colors: string[];
  font_families: string[];
  title_font_sizes: number[];
  body_font_sizes: number[];
  common_alignments: string[];
}

export interface SceneObject {
  id: string;
  type: string;
  text: string | null;
  x: number;
  y: number;
  width: number;
  height: number;
  style: StyleProfile;
  candidate_roles: string[];
}

export interface SceneGraph {
  slide_index: number;
  width: number;
  height: number;
  objects: SceneObject[];
}

export interface Action {
  id: string;
  type: string;
  target_object_id: string;
  text?: string | null;
  fill_color?: string | null;
  dx?: number | null;
  dy?: number | null;
  font_size?: number | null;
  font_family?: string | null;
  new_width?: number | null;
  new_height?: number | null;
}

export interface ActionPlan {
  description: string;
  actions: Action[];
}

export interface ObjectDiff {
  object_id: string;
  field: string;
  old_value: string | null;
  new_value: string | null;
}

export interface DiffSummary {
  changes: ObjectDiff[];
  summary_text: string;
}

export interface ChatMessage {
  role: "user" | "assistant" | "system";
  content: string;
}

export interface SessionState {
  sessionId: string | null;
  sceneGraph: SceneGraph | null;
  referenceStyle: ReferenceStyleSummary | null;
  messages: ChatMessage[];
  actionPlan: ActionPlan | null;
  diff: DiffSummary | null;
  loading: boolean;
  error: string | null;
}
