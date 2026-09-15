import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";

const nav = [["/", "Dashboard", "⌁"], ["/agents", "Agents", "◫"], ["/registry", "Registry", "⌘"], ["/audit", "Audit", "≋"]];
export function Shell() {
  const { identity, signOut } = useAuth(); const location = useLocation();
  const title = nav.find(([path]) => path === "/" ? location.pathname === "/" : location.pathname.startsWith(path))?.[1] || "Studio";
  return <div className="app-shell"><aside><div className="brand"><div className="brand-mark">ST</div><div><strong>Studio</strong><span>Control plane</span></div></div>
    <nav>{nav.map(([path, label, icon]) => <NavLink key={path} to={path} end={path === "/"}><span>{icon}</span>{label}</NavLink>)}</nav>
    <div className="environment"><span className="pulse" />Local development</div>
  </aside><div className="work-area"><header><div><p className="eyebrow">Agentic Travel Platform</p><h1>{title}</h1></div><div className="identity"><div><strong>{identity?.label}</strong><span>{identity?.subject}</span></div><button className="ghost" onClick={signOut}>Switch</button></div></header><main className="content"><Outlet /></main></div></div>;
}
