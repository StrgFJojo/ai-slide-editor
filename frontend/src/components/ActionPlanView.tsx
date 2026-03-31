import type { ActionPlan, SceneGraph } from "../types";

interface Props {
  plan: ActionPlan | null;
  sceneGraph: SceneGraph | null;
  onApply: () => void;
  applying?: boolean;
}

function targetLabel(targetId: string, sg: SceneGraph | null): string {
  if (!sg) return targetId;
  const obj = sg.objects.find((o) => o.id === targetId);
  if (!obj) return targetId;
  const role = obj.candidate_roles[0] ?? obj.type;
  const snippet = obj.text ? ` "${obj.text.slice(0, 30)}"` : "";
  return `${targetId} (${role}${snippet})`;
}

export default function ActionPlanView({
  plan,
  sceneGraph,
  onApply,
  applying,
}: Props) {
  if (!plan) return null;

  return (
    <div className="action-plan">
      <h3>Action Plan</h3>
      <p className="plan-desc">{plan.description}</p>

      {plan.actions.length === 0 ? (
        <p className="muted">No actions in the plan.</p>
      ) : (
        <ul>
          {plan.actions.map((a) => (
            <li key={a.id}>
              <strong>{a.type}</strong> on{" "}
              <code>{targetLabel(a.target_object_id, sceneGraph)}</code>
              {a.text != null && (
                <span>
                  {" "}
                  &rarr; <em>"{a.text.slice(0, 60)}"</em>
                </span>
              )}
              {a.fill_color && <span> &rarr; #{a.fill_color}</span>}
              {a.font_size != null && <span> &rarr; {a.font_size}pt</span>}
              {a.font_family && <span> &rarr; {a.font_family}</span>}
              {(a.dx != null || a.dy != null) && (
                <span>
                  {" "}
                  &rarr; dx={a.dx ?? 0}, dy={a.dy ?? 0}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}

      <button
        onClick={onApply}
        disabled={applying || plan.actions.length === 0}
      >
        {applying ? "Applying..." : "Apply Changes"}
      </button>
    </div>
  );
}
