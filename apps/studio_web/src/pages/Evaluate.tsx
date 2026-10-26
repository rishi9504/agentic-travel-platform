import { Link, Outlet } from "react-router-dom";
import { Tabs } from "../components/Workspace";
export function Evaluate() {
  return (
    <>
      <p className="muted">
        Offline evaluation - LOCAL_SIMULATED. Frozen assets are immutable.
        Browser logout does not cancel worker execution.
      </p>
      <Tabs
        items={[
          { to: "/evaluate", label: "Runs" },
          { to: "/evaluate/datasets", label: "Datasets" },
          { to: "/evaluate/evaluators", label: "Evaluators" },
          { to: "/evaluate/suites", label: "Suites" },
          { to: "/evaluate/launch", label: "Launch" },
        ]}
      />
      <Outlet />
      <p>
        <Link to="/agents">Open Build</Link> to prepare a frozen agent version.
      </p>
    </>
  );
}
