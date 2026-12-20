import { ArrowRight, Zap } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { errorMessage } from "../lib/api";

export default function AuthPage({ register = false }: { register?: boolean }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { authenticate } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await authenticate(email, password, register);
      navigate(params.get("next") || "/");
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-page">
      <div className="auth-brand"><div className="brand-mark"><Zap size={21} fill="currentColor" /></div><strong>WattWise<span>AI</span></strong></div>
      <section className="auth-card">
        <p className="eyebrow">{register ? "YOUR ENERGY, YOURS" : "WELCOME BACK"}</p>
        <h1>{register ? "Create your account" : "Sign in to WattWise"}</h1>
        <p className="auth-description">Personal energy insights, grounded in your own data.</p>
        {error && <div className="error-banner">{error}</div>}
        <form onSubmit={submit} className="form-stack">
          <label>Email address<input type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@example.com" /></label>
          <label>Password<input type="password" autoComplete={register ? "new-password" : "current-password"} minLength={8} required value={password} onChange={(event) => setPassword(event.target.value)} placeholder="At least 8 characters" /></label>
          <button type="submit" className="button button-primary full-width" disabled={busy}>
            {busy ? "Please wait…" : register ? "Create account" : "Sign in"} <ArrowRight size={17} />
          </button>
        </form>
        <p className="auth-switch">{register ? "Already have an account?" : "New to WattWise?"}{" "}
          <Link to={register ? "/login" : "/register"}>{register ? "Sign in" : "Create account"}</Link>
        </p>
      </section>
      <p className="auth-footnote">Historical feeder data is clearly labeled. Your personal data remains private.</p>
    </main>
  );
}
