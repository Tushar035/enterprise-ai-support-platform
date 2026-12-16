import { useEffect, useState } from "react";

type HealthResponse = {
  status: string;
  service: string;
  version: string;
};

function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/v1/health")
      .then((response) => {
        if (!response.ok) throw new Error(`API returned HTTP ${response.status}`);
        return response.json() as Promise<HealthResponse>;
      })
      .then(setHealth)
      .catch((err: Error) => setError(err.message));
  }, []);

  return (
    <main className="page">
      <header className="topbar">
        <div className="brand-mark">AI</div>
        <div>
          <p className="eyebrow">PROJECT FOUNDATION · M0</p>
          <h1>Enterprise AI Support Platform</h1>
        </div>
      </header>

      <section className="hero">
        <p className="eyebrow">WELCOME</p>
        <h2>One support platform. Multiple organisations. Secure AI assistance.</h2>
        <p className="intro">
          We are building a multi-tenant SaaS platform that helps companies support
          customers using their own approved knowledge and human agents.
        </p>
      </section>

      <section className="status-card" aria-live="polite">
        <div>
          <p className="eyebrow">BACKEND CONNECTION</p>
          <h3>FastAPI service status</h3>
        </div>
        {health ? (
          <div className="status success">● Connected · {health.status} · v{health.version}</div>
        ) : error ? (
          <div className="status failure">● Not connected · {error}</div>
        ) : (
          <div className="status pending">Checking API connection…</div>
        )}
      </section>

      <section className="grid">
        <article className="feature">
          <span className="number">01</span>
          <h3>Tenant management</h3>
          <p>Each company will have its own workspace, users, roles and settings.</p>
        </article>
        <article className="feature">
          <span className="number">02</span>
          <h3>AI support assistant</h3>
          <p>Answers will be grounded in the active company's authorised knowledge.</p>
        </article>
        <article className="feature">
          <span className="number">03</span>
          <h3>Human support</h3>
          <p>Unresolved questions can be escalated to a support agent through tickets.</p>
        </article>
      </section>

      <footer>
        <span>Learning build · Not for production use</span>
        <span>{health?.service ?? "API status pending"}</span>
      </footer>
    </main>
  );
}

export default App;
