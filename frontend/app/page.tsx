import { AdvisorChat } from '@/components/AdvisorChat';
import { StackCatalog } from '@/components/StackCatalog';

export default function HomePage() {
  return (
    <div className="layout">
      <main className="main">
        <header className="hero">
          <div className="eyebrow">TensorPass AI Connect · FastAPI Stateless MCP</div>
          <h1>DevStack Advisor</h1>
          <p>
            Explore curated software architectures and ask the assistant to compare tradeoffs,
            estimate monthly hosting costs, or build a launch checklist — running directly on
            your own AI account with zero server-side LLM API keys.
          </p>
        </header>
        <StackCatalog />
      </main>
      <aside className="chat-rail" aria-label="AI Connect Assistant">
        <AdvisorChat />
      </aside>
    </div>
  );
}
