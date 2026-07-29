import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  Activity,
  Bot,
  Check,
  ChevronRight,
  Clock3,
  FileText,
  LockKeyhole,
  LogOut,
  Send,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api, login, type Session } from "./api";

type Agent = { id: string; name: string; description: string };
type Conversation = { id: string; title: string; agent_id: string };
type Approval = {
  id: string;
  run_id: string;
  action_summary: string;
  arguments_preview: Record<string, unknown>;
  arguments_hash: string;
  status: string;
};
type Run = {
  id: string;
  status: string;
  objective: string;
  pending_approval_id: string | null;
  result: { text: string; citations: Array<{ title: string }> } | null;
  plan: {
    steps: Array<{
      id: string;
      title: string;
      tool: string | null;
      status: string;
      risk: string;
      output_summary: string | null;
    }>;
  } | null;
};

function Login({ onLogin }: { onLogin: (session: Session) => void }) {
  const [email, setEmail] = useState("member@example.com");
  const [password, setPassword] = useState("DemoPass123!");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      onLogin(await login(email, password));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Sign-in failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login-shell">
      <section className="login-story">
        <div className="brand-mark"><Sparkles size={18} /> Relay</div>
        <div>
          <p className="eyebrow">Governed agent operations</p>
          <h1>AI that can act.<br />Controls you can trust.</h1>
          <p className="hero-copy">
            Plan, supervise, and audit multi-step AI workflows across your enterprise tools.
          </p>
        </div>
        <div className="trust-row">
          <span><ShieldCheck size={16} /> Approval gates</span>
          <span><Activity size={16} /> Live traces</span>
          <span><LockKeyhole size={16} /> Tenant isolation</span>
        </div>
      </section>
      <section className="login-panel">
        <form onSubmit={submit} className="login-card">
          <p className="eyebrow">Demo workspace</p>
          <h2>Welcome back</h2>
          <p>Use the seeded account to explore a supervised finance workflow.</p>
          <label>Email<input value={email} onChange={(e) => setEmail(e.target.value)} type="email" /></label>
          <label>Password<input value={password} onChange={(e) => setPassword(e.target.value)} type="password" /></label>
          {error && <p className="error" role="alert">{error}</p>}
          <button className="primary" disabled={busy}>{busy ? "Signing in…" : "Enter workspace"} <ChevronRight size={17} /></button>
          <small>Operator approval account: operator@example.com</small>
        </form>
      </section>
    </main>
  );
}

function Workspace({ session, onLogout }: { session: Session; onLogout: () => void }) {
  const [conversationId, setConversationId] = useState<string>();
  const [runId, setRunId] = useState<string>();
  const [objective, setObjective] = useState(
    "Find invoices over USD 10,000 from last month, summarize trends, generate a report, and send it to the finance manager.",
  );
  const [submitting, setSubmitting] = useState(false);

  const agents = useQuery({
    queryKey: ["agents"],
    queryFn: () => api<{ items: Agent[] }>(session, "/agents"),
  });
  const conversations = useQuery({
    queryKey: ["conversations"],
    queryFn: () => api<{ items: Conversation[] }>(session, "/conversations"),
  });
  const run = useQuery({
    queryKey: ["run", runId],
    queryFn: () => api<Run>(session, `/runs/${runId}`),
    enabled: Boolean(runId),
    refetchInterval: (query) => {
      const state = query.state.data?.status;
      return state && ["succeeded", "failed", "cancelled", "expired"].includes(state) ? false : 1200;
    },
  });
  const approvals = useQuery({
    queryKey: ["approvals"],
    queryFn: () => api<{ items: Approval[] }>(session, "/approvals?status=pending"),
    refetchInterval: 1500,
  });

  const activeAgent = agents.data?.items[0];
  const activeApproval = approvals.data?.items.find((item) => item.run_id === runId);

  async function resolveApproval(item: Approval, decision: "approve" | "reject") {
    await api(session, `/approvals/${item.id}/${decision}`, {
      method: "POST",
      headers: { "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({
        comment:
          decision === "approve"
            ? "Reviewed and approved in the demo console."
            : "Rejected in the demo console.",
        expected_arguments_hash: item.arguments_hash,
      }),
    });
    setRunId(item.run_id);
    await approvals.refetch();
    await run.refetch();
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!activeAgent || !objective.trim()) return;
    setSubmitting(true);
    try {
      let selectedConversation = conversationId;
      if (!selectedConversation) {
        const created = await api<Conversation>(session, "/conversations", {
          method: "POST",
          body: JSON.stringify({ title: "High-value invoice analysis", agent_id: activeAgent.id }),
        });
        selectedConversation = created.id;
        setConversationId(created.id);
        await conversations.refetch();
      }
      const detail = await api<{ versions: Array<{ id: string }> }>(session, `/agents/${activeAgent.id}`);
      const version = detail.versions.at(-1);
      if (!version) throw new Error("Agent version is missing.");
      const createdRun = await api<Run>(session, `/conversations/${selectedConversation}/runs`, {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({
          objective,
          agent_version_id: version.id,
          input_artifact_ids: [],
          metadata: { source: "web" },
        }),
      });
      setRunId(createdRun.id);
    } finally {
      setSubmitting(false);
    }
  }

  const completedSteps = useMemo(
    () => run.data?.plan?.steps.filter((step) => step.status === "completed").length ?? 0,
    [run.data],
  );

  return (
    <div className="app-shell">
      <aside>
        <div className="brand-mark"><Sparkles size={18} /> Relay</div>
        <nav>
          <button className="nav-active"><Bot size={17} /> Agent runs</button>
          <button><ShieldCheck size={17} /> Approvals <span>{approvals.data?.items.length ?? 0}</span></button>
          <button><FileText size={17} /> Artifacts</button>
          <button><Activity size={17} /> Audit trail</button>
        </nav>
        <div className="sidebar-bottom">
          <div className="workspace-chip"><span>DF</span><div><strong>Demo Finance</strong><small>{session.role}</small></div></div>
          <button aria-label="Log out" onClick={onLogout}><LogOut size={17} /></button>
        </div>
      </aside>
      <main className="workspace">
        <header>
          <div><p className="eyebrow">Finance operations</p><h1>Supervised agent run</h1></div>
          <span className={`status ${run.data?.status ?? "ready"}`}><span /> {run.data?.status?.replaceAll("_", " ") ?? "ready"}</span>
        </header>
        <div className="workspace-grid">
          <section className="conversation-panel">
            <div className="agent-intro">
              <div className="agent-icon"><Bot /></div>
              <div><strong>{activeAgent?.name ?? "Loading agent…"}</strong><p>{activeAgent?.description}</p></div>
            </div>
            <div className="transcript">
              {!run.data && <div className="empty-state"><Sparkles /><h2>What should the agent accomplish?</h2><p>Try the seeded finance workflow. Every tool call will be visible and governed.</p></div>}
              {run.data && <>
                <div className="message user-message"><span>You</span><p>{run.data.objective}</p></div>
                {run.data.result && <div className="message agent-message"><span>Relay agent</span><p>{run.data.result.text}</p>{run.data.result.citations.length > 0 && <div className="citation">Source · {run.data.result.citations[0]?.title}</div>}</div>}
              </>}
            </div>
            <form className="composer" onSubmit={submit}>
              <textarea aria-label="Agent objective" value={objective} onChange={(e) => setObjective(e.target.value)} rows={3} />
              <div><span><ShieldCheck size={15} /> High-risk actions pause for approval</span><button className="send-button" disabled={submitting}><Send size={17} /> {submitting ? "Starting…" : "Run agent"}</button></div>
            </form>
          </section>
          <section className="run-panel">
            <div className="panel-heading"><div><p className="eyebrow">Live execution</p><h2>Plan & activity</h2></div>{run.data?.plan && <small>{completedSteps}/{run.data.plan.steps.length} complete</small>}</div>
            {!run.data?.plan ? <div className="run-empty"><Clock3 /><p>The validated plan will appear here.</p></div> : <ol className="timeline">
              {run.data.plan.steps.map((step) => <li key={step.id} className={step.status}>
                <div className="step-marker">{step.status === "completed" ? <Check size={14} /> : step.id.slice(1)}</div>
                <div><div className="step-title"><strong>{step.title}</strong><span className={`risk ${step.risk}`}>{step.risk}</span></div><small>{step.tool ?? "reasoning"}</small>{step.output_summary && <p>{step.output_summary}</p>}</div>
              </li>)}
            </ol>}
            {(activeApproval ?? approvals.data?.items[0]) && (() => {
              const approval = activeApproval ?? approvals.data!.items[0]!;
              const canResolve = session.role === "operator" || session.role === "workspace_admin";
              return <div className="approval-card"><div className="approval-top"><ShieldCheck /><div><p className="eyebrow">Operator approval required</p><strong>{approval.action_summary}</strong></div></div><p>The exact arguments are cryptographically bound to this request.</p><div className="approval-actions">{canResolve ? <><button className="reject" onClick={() => resolveApproval(approval, "reject")}>Reject</button><button className="approve" onClick={() => resolveApproval(approval, "approve")}>Approve action</button></> : <span>Sign in as the seeded operator to resolve</span>}</div></div>;
            })()}
            <div className="proof-strip"><div><strong>Durable</strong><span>Checkpointed</span></div><div><strong>Governed</strong><span>Policy enforced</span></div><div><strong>Traceable</strong><span>Event sourced</span></div></div>
          </section>
        </div>
      </main>
    </div>
  );
}

export function App() {
  const [session, setSession] = useState<Session | null>(() => {
    const saved = sessionStorage.getItem("relay-session");
    return saved ? (JSON.parse(saved) as Session) : null;
  });
  useEffect(() => {
    if (session) sessionStorage.setItem("relay-session", JSON.stringify(session));
    else sessionStorage.removeItem("relay-session");
  }, [session]);
  return session ? <Workspace session={session} onLogout={() => setSession(null)} /> : <Login onLogin={setSession} />;
}
