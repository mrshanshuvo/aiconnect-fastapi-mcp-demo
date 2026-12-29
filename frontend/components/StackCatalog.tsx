'use client';

import { useEffect, useState } from 'react';

interface StackItem {
  id: string;
  name: string;
  category: string;
  languages: string[];
  summary: string;
  best_for: string;
  base_monthly_cost_usd: number;
  managed_db_cost_usd: number;
  complexity: string;
  deployment: string[];
  strengths: string[];
  tradeoffs: string[];
}

export function StackCatalog() {
  const [categories, setCategories] = useState<string[]>([]);
  const [selected, setSelected] = useState<string>('All');
  const [keyword, setKeyword] = useState<string>('');
  const [stacks, setStacks] = useState<StackItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    async function load() {
      setLoading(true);
      setError('');
      try {
        const params = new URLSearchParams();
        if (selected !== 'All') params.set('category', selected);
        if (keyword.trim()) params.set('keyword', keyword.trim());
        const qs = params.toString() ? `?${params.toString()}` : '';
        const resp = await fetch(`/api/stacks${qs}`);
        if (!resp.ok) throw new Error(`Catalog API returned HTTP ${resp.status}`);
        const data = await resp.json();
        if (!cancelled) {
          setCategories(['All', ...(data.categories || [])]);
          setStacks(data.stacks || []);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Could not load stacks from FastAPI backend.');
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [selected, keyword]);

  return (
    <section className="catalog">
      <div className="catalog-controls">
        <div className="tabs" role="tablist" aria-label="Stack categories">
          {(categories.length ? categories : ['All', 'Full-Stack', 'AI / LLM', 'Backend', 'Data']).map((cat) => (
            <button
              key={cat}
              role="tab"
              aria-selected={selected === cat}
              className={`tab ${selected === cat ? 'active' : ''}`}
              onClick={() => setSelected(cat)}
            >
              {cat}
            </button>
          ))}
        </div>
        <input
          type="search"
          className="search-input"
          aria-label="Search stacks"
          placeholder="Search stacks (e.g. FastAPI, RAG, Postgres)…"
          value={keyword}
          onChange={(e) => setKeyword(e.target.value)}
        />
      </div>

      <p className="disclaimer">
        Curated example blueprints for demonstration. Monthly hosting costs shown are indicative
        starter estimates (compute + optional managed database) and exclude LLM API tokens.
      </p>

      {error && <div className="alert">{error} — ensure FastAPI is running on port 8000.</div>}
      {loading && <p className="muted">Loading architecture blueprints…</p>}
      {!loading && !error && stacks.length === 0 && (
        <p className="muted">No stacks match your current filter. Try clearing the search box or switching categories.</p>
      )}

      <div className="grid">
        {stacks.map((s) => (
          <article key={s.id} className="card">
            <div className="card-head">
              <span className="pill">{s.category}</span>
              <span className="cost">
                ~${s.base_monthly_cost_usd + s.managed_db_cost_usd}/mo est.
              </span>
            </div>
            <h3>{s.name}</h3>
            <p className="summary">{s.summary}</p>
            <div className="meta">
              <span>{s.languages.join(' · ')}</span>
              <span>Complexity: {s.complexity}</span>
            </div>
            <p className="best-for"><strong>Best for:</strong> {s.best_for}</p>
            <div className="chips">
              {s.deployment.map((d) => (
                <span key={d} className="chip">{d}</span>
              ))}
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}
