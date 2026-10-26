import { Link } from "react-router-dom";
import type { EvaluationRun, Version } from "../api/types";
export function EvaluationPanel({
  version,
  contextRevision = "",
}: {
  version: Version;
  permissions: string[];
  contextRevision?: string;
  onContext?: (revision: string) => void;
}) {
  return (
    <section className="card">
      <h3>Offline evaluations</h3>
      <p>
        Author assets, launch a frozen version, and inspect durable evidence in
        the Evaluate workspace.
      </p>
      <Link
        to={
          "/evaluate/launch?version=" +
          version.id +
          (contextRevision ? "&context=" + contextRevision : "")
        }
      >
        Evaluate this exact version
      </Link>{" "}
      <Link to="/evaluate">Browse authorized runs</Link>
    </section>
  );
}
export function CertificationSummary({ run }: { run: EvaluationRun }) {
  return run.certification_summary === "RESTRICTED" ? (
    <p className="muted">
      Certification details are restricted. Status is available without hidden
      cases or counts.
    </p>
  ) : null;
}
