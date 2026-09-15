import { useAuth } from "../auth/AuthContext";

export function Login() {
  const { identities, select } = useAuth();
  return <main className="login-shell"><section className="login-card">
    <div className="brand-mark">ST</div><p className="eyebrow">Local control plane</p><h1>Studio access</h1>
    <p className="muted">Choose a persisted test identity. The API still decides every permission from database role assignments.</p>
    {identities.length ? <div className="identity-grid">{identities.map((item) => <button key={item.subject} className="identity-option" onClick={() => select(item)}><strong>{item.label}</strong><span>{item.subject}</span></button>)}</div>
      : <div className="notice error"><strong>Development authentication is disabled</strong><span>Set VITE_ENABLE_DEV_AUTH=true in a development environment.</span></div>}
  </section></main>;
}
