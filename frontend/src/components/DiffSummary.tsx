import type { DiffSummary as DiffType } from "../types";

interface Props {
  diff: DiffType | null;
}

export default function DiffSummary({ diff }: Props) {
  if (!diff || diff.changes.length === 0) return null;

  return (
    <div className="diff-summary">
      <h3>Changes Applied</h3>
      <p>{diff.summary_text}</p>
      <table>
        <thead>
          <tr>
            <th>Object</th>
            <th>Field</th>
            <th>Before</th>
            <th>After</th>
          </tr>
        </thead>
        <tbody>
          {diff.changes.map((c, i) => (
            <tr key={i}>
              <td>
                <code>{c.object_id}</code>
              </td>
              <td>{c.field}</td>
              <td className="old">{c.old_value ?? "—"}</td>
              <td className="new">{c.new_value ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
