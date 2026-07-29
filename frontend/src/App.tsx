import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  Activity,
  Bot,
  Check,
  ChevronRight,
  Clock3,
  Download,
  FileText,
  FolderOpen,
  History,
  LockKeyhole,
  LogOut,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, download, login, type Session } from "./api";

type View = "runs" | "approvals" | "artifacts" | "audit";
type Agent = { id: string; name: string; description: string };
type Conversation = { id: string; title: string; agent_id: string };
type Approval = {
  id: string;
  run_id: string;
  action_summary: string;
  arguments_preview: Record<string, unknown>;
  arguments_hash: string;
  risk_reason: string;
  status: string;
  expires_at: string;
  created_at: string;
};
type Run = {
  id: string;
  status: string;
  objective: string;
  pending_approval_id: string | null;
  created_at: string;
  completed_at: string | null;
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
type Artifact = {
  id: string;
  kind: string;
  filename: string;
  media_type: string;
  size_bytes: number;
  sha256: string;
  created_by_run_id: string | null;
  created_at: string;
};
type AuditEvent = {
  id: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  run_id: string | null;
  outcome: string;
  details: Record<string, unknown>;
  occurred_at: string;
};

const terminalStatuses = ["succeeded", "failed", "cancelled", "expired"];

function formatDate(value?: string | null) {
  if (!value) return "—";
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

function formatBytes(value: number) {
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

function shortId(value?: string | null) {
  return value ? value.slice(0, 8) : "—";
}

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
        <div className="brand-mark">
          <Sparkles size={18} /> Relay
        </div>
        <div>
          <p className="eyebrow">Governed agent operations</p>
          <h1>
            AI that can act.
            <br />
            Controls you can trust.
          </h1>
          <p className="hero-copy">
            Plan, supervise, and audit multi-step AI workflows across your
            enterprise tools.
          </p>
        </div>
        <div className="trust-row">
          <span>
            <ShieldCheck size={16} /> Approval gates
          </span>
          <span>
            <Activity size={16} /> Live traces
          </span>
          <span>
            <LockKeyhole size={16} /> Tenant isolation
          </span>
        </div>
      </section>
      <section className="login-panel">
        <form onSubmit={submit} className="login-card">
          <p className="eyebrow">Demo workspace</p>
          <h2>Welcome back</h2>
          <p>
            Use the seeded account to explore a supervised finance workflow.
          </p>
          <label>
            Email
            <input
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              type="email"
            />
          </label>
          <label>
            Password
            <input
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              type="password"
            />
          </label>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <button className="primary" disabled={busy}>
            {busy ? "Signing in…" : "Enter workspace"}{" "}
            <ChevronRight size={17} />
          </button>
          <small>Operator approval account: operator@example.com</small>
        </form>
      </section>
    </main>
  );
}

function EmptyPanel({
  icon,
  title,
  copy,
}: {
  icon: React.ReactNode;
  title: string;
  copy: string;
}) {
  return (
    <div className="section-empty">
      {icon}
      <h2>{title}</h2>
      <p>{copy}</p>
    </div>
  );
}

function Workspace({
  session,
  onLogout,
}: {
  session: Session;
  onLogout: () => void;
}) {
  const queryClient = useQueryClient();
  const [view, setView] = useState<View>("runs");
  const [conversationId, setConversationId] = useState<string>();
  const [runId, setRunId] = useState<string>();
  const [objective, setObjective] = useState(
    "Find invoices over USD 10,000 from last month, summarize trends, generate a report, and send it to the finance manager.",
  );
  const [submitting, setSubmitting] = useState(false);
  const [actionError, setActionError] = useState("");

  const agents = useQuery({
    queryKey: ["agents"],
    queryFn: () => api<{ items: Agent[] }>(session, "/agents"),
  });
  const conversations = useQuery({
    queryKey: ["conversations"],
    queryFn: () => api<{ items: Conversation[] }>(session, "/conversations"),
  });
  const runs = useQuery({
    queryKey: ["runs"],
    queryFn: () => api<{ items: Run[] }>(session, "/runs"),
    refetchInterval: 2500,
  });
  const run = useQuery({
    queryKey: ["run", runId],
    queryFn: () => api<Run>(session, `/runs/${runId}`),
    enabled: Boolean(runId),
    refetchInterval: (query) => {
      const state = query.state.data?.status;
      return state && terminalStatuses.includes(state) ? false : 1200;
    },
  });
  const approvals = useQuery({
    queryKey: ["approvals"],
    queryFn: () =>
      api<{ items: Approval[] }>(session, "/approvals?status=pending"),
    refetchInterval: 1500,
  });
  const artifacts = useQuery({
    queryKey: ["artifacts"],
    queryFn: () => api<{ items: Artifact[] }>(session, "/artifacts"),
    enabled: view === "artifacts",
  });
  const canAudit = session.role === "workspace_admin";
  const audit = useQuery({
    queryKey: ["audit-events"],
    queryFn: () => api<{ items: AuditEvent[] }>(session, "/audit-events"),
    enabled: view === "audit" && canAudit,
  });

  const activeAgent = agents.data?.items[0];
  const activeApproval = approvals.data?.items.find(
    (item) => item.run_id === runId,
  );

  async function resolveApproval(
    item: Approval,
    decision: "approve" | "reject",
  ) {
    setActionError("");
    try {
      await api(session, `/approvals/${item.id}/${decision}`, {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({
          comment:
            decision === "approve"
              ? "Reviewed and approved in the operations console."
              : "Rejected in the operations console.",
          expected_arguments_hash: item.arguments_hash,
        }),
      });
      setRunId(item.run_id);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["approvals"] }),
        queryClient.invalidateQueries({ queryKey: ["runs"] }),
        queryClient.invalidateQueries({ queryKey: ["run", item.run_id] }),
      ]);
    } catch (reason) {
      setActionError(
        reason instanceof Error
          ? reason.message
          : "Unable to resolve approval.",
      );
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!activeAgent || !objective.trim()) return;
    setSubmitting(true);
    setActionError("");
    try {
      let selectedConversation = conversationId;
      if (!selectedConversation) {
        const created = await api<Conversation>(session, "/conversations", {
          method: "POST",
          body: JSON.stringify({
            title: "High-value invoice analysis",
            agent_id: activeAgent.id,
          }),
        });
        selectedConversation = created.id;
        setConversationId(created.id);
        await conversations.refetch();
      }
      const detail = await api<{ versions: Array<{ id: string }> }>(
        session,
        `/agents/${activeAgent.id}`,
      );
      const version = detail.versions.at(-1);
      if (!version) throw new Error("Agent version is missing.");
      const createdRun = await api<Run>(
        session,
        `/conversations/${selectedConversation}/runs`,
        {
          method: "POST",
          headers: { "Idempotency-Key": crypto.randomUUID() },
          body: JSON.stringify({
            objective,
            agent_version_id: version.id,
            input_artifact_ids: [],
            metadata: { source: "web" },
          }),
        },
      );
      setRunId(createdRun.id);
      await queryClient.invalidateQueries({ queryKey: ["runs"] });
    } catch (reason) {
      setActionError(
        reason instanceof Error ? reason.message : "Unable to start agent.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function openArtifact(item: Artifact) {
    setActionError("");
    try {
      await download(session, `/artifacts/${item.id}/content`, item.filename);
    } catch (reason) {
      setActionError(
        reason instanceof Error
          ? reason.message
          : "Unable to download artifact.",
      );
    }
  }

  function selectRun(item: Run) {
    setRunId(item.id);
    setView("runs");
  }

  const completedSteps = useMemo(
    () =>
      run.data?.plan?.steps.filter((step) => step.status === "completed")
        .length ?? 0,
    [run.data],
  );
  const headings: Record<View, { eyebrow: string; title: string }> = {
    runs: { eyebrow: "Finance operations", title: "Supervised agent runs" },
    approvals: { eyebrow: "Human oversight", title: "Approval inbox" },
    artifacts: { eyebrow: "Generated outputs", title: "Artifacts" },
    audit: { eyebrow: "Governance", title: "Audit trail" },
  };

  return (
    <div className="app-shell">
      <aside>
        <div className="brand-mark">
          <Sparkles size={18} /> Relay
        </div>
        <nav aria-label="Workspace">
          <button
            className={view === "runs" ? "nav-active" : ""}
            onClick={() => setView("runs")}
          >
            <Bot size={17} /> Agent runs
          </button>
          <button
            className={view === "approvals" ? "nav-active" : ""}
            onClick={() => setView("approvals")}
          >
            <ShieldCheck size={17} /> Approvals{" "}
            <span>{approvals.data?.items.length ?? 0}</span>
          </button>
          <button
            className={view === "artifacts" ? "nav-active" : ""}
            onClick={() => setView("artifacts")}
          >
            <FileText size={17} /> Artifacts
          </button>
          <button
            className={view === "audit" ? "nav-active" : ""}
            onClick={() => setView("audit")}
          >
            <Activity size={17} /> Audit trail
          </button>
        </nav>
        <div className="sidebar-bottom">
          <div className="workspace-chip">
            <span>DF</span>
            <div>
              <strong>Demo Finance</strong>
              <small>{session.role.replaceAll("_", " ")}</small>
            </div>
          </div>
          <button aria-label="Log out" onClick={onLogout}>
            <LogOut size={17} />
          </button>
        </div>
      </aside>
      <main className="workspace">
        <header>
          <div>
            <p className="eyebrow">{headings[view].eyebrow}</p>
            <h1>{headings[view].title}</h1>
          </div>
          {view === "runs" && (
            <span className={`status ${run.data?.status ?? "ready"}`}>
              <span /> {run.data?.status?.replaceAll("_", " ") ?? "ready"}
            </span>
          )}
          {view !== "runs" && (
            <button
              className="refresh-button"
              onClick={() => queryClient.invalidateQueries()}
            >
              <RefreshCw size={15} /> Refresh
            </button>
          )}
        </header>
        {actionError && (
          <p className="workspace-error" role="alert">
            {actionError}
          </p>
        )}

        {view === "runs" && (
          <div className="workspace-grid">
            <section className="conversation-panel">
              <div className="agent-intro">
                <div className="agent-icon">
                  <Bot />
                </div>
                <div>
                  <strong>{activeAgent?.name ?? "Loading agent…"}</strong>
                  <p>{activeAgent?.description}</p>
                </div>
              </div>
              <div className="transcript">
                {!run.data && (
                  <div className="empty-state">
                    <Sparkles />
                    <h2>What should the agent accomplish?</h2>
                    <p>
                      Try the seeded finance workflow. Every tool call will be
                      visible and governed.
                    </p>
                  </div>
                )}
                {run.data && (
                  <>
                    <div className="message user-message">
                      <span>You</span>
                      <p>{run.data.objective}</p>
                    </div>
                    {run.data.result && (
                      <div className="message agent-message">
                        <span>Relay agent</span>
                        <p>{run.data.result.text}</p>
                        {run.data.result.citations.length > 0 && (
                          <div className="citation">
                            Source · {run.data.result.citations[0]?.title}
                          </div>
                        )}
                      </div>
                    )}
                  </>
                )}
              </div>
              <form className="composer" onSubmit={submit}>
                <textarea
                  aria-label="Agent objective"
                  value={objective}
                  onChange={(e) => setObjective(e.target.value)}
                  rows={3}
                />
                <div>
                  <span>
                    <ShieldCheck size={15} /> High-risk actions pause for
                    approval
                  </span>
                  <button className="send-button" disabled={submitting}>
                    <Send size={17} /> {submitting ? "Starting…" : "Run agent"}
                  </button>
                </div>
              </form>
            </section>
            <section className="run-panel">
              <div className="panel-heading">
                <div>
                  <p className="eyebrow">Live execution</p>
                  <h2>Plan & activity</h2>
                </div>
                {run.data?.plan && (
                  <small>
                    {completedSteps}/{run.data.plan.steps.length} complete
                  </small>
                )}
              </div>
              {!run.data?.plan ? (
                <div className="run-empty">
                  <Clock3 />
                  <p>The validated plan will appear here.</p>
                </div>
              ) : (
                <ol className="timeline">
                  {run.data.plan.steps.map((step) => (
                    <li key={step.id} className={step.status}>
                      <div className="step-marker">
                        {step.status === "completed" ? (
                          <Check size={14} />
                        ) : (
                          step.id.slice(1)
                        )}
                      </div>
                      <div>
                        <div className="step-title">
                          <strong>{step.title}</strong>
                          <span className={`risk ${step.risk}`}>
                            {step.risk}
                          </span>
                        </div>
                        <small>{step.tool ?? "reasoning"}</small>
                        {step.output_summary && <p>{step.output_summary}</p>}
                      </div>
                    </li>
                  ))}
                </ol>
              )}
              {activeApproval && (
                <ApprovalCard
                  approval={activeApproval}
                  role={session.role}
                  onResolve={resolveApproval}
                />
              )}
              <div className="recent-runs">
                <div className="mini-heading">
                  <strong>Recent runs</strong>
                  <span>{runs.data?.items.length ?? 0}</span>
                </div>
                {runs.data?.items.slice(0, 4).map((item) => (
                  <button key={item.id} onClick={() => selectRun(item)}>
                    <span className={`status-dot ${item.status}`} />
                    <span>
                      <strong>{item.objective}</strong>
                      <small>{formatDate(item.created_at)}</small>
                    </span>
                    <span className="run-state">
                      {item.status.replaceAll("_", " ")}
                    </span>
                  </button>
                ))}
              </div>
              <div className="proof-strip">
                <div>
                  <strong>Durable</strong>
                  <span>Checkpointed</span>
                </div>
                <div>
                  <strong>Governed</strong>
                  <span>Policy enforced</span>
                </div>
                <div>
                  <strong>Traceable</strong>
                  <span>Event sourced</span>
                </div>
              </div>
            </section>
          </div>
        )}

        {view === "approvals" && (
          <section className="content-card">
            <div className="content-card-heading">
              <div>
                <h2>Pending requests</h2>
                <p>Review side-effecting actions before the agent continues.</p>
              </div>
              <span className="count-pill">
                {approvals.data?.items.length ?? 0} pending
              </span>
            </div>
            {approvals.isLoading && (
              <p className="loading-copy">Loading approval requests…</p>
            )}
            {approvals.data?.items.length === 0 && (
              <EmptyPanel
                icon={<ShieldCheck />}
                title="Nothing needs review"
                copy="New high-risk actions will appear here automatically."
              />
            )}
            <div className="approval-list">
              {approvals.data?.items.map((item) => (
                <ApprovalCard
                  key={item.id}
                  approval={item}
                  role={session.role}
                  onResolve={resolveApproval}
                  expanded
                  onOpenRun={() =>
                    selectRun(
                      runs.data?.items.find(
                        (runItem) => runItem.id === item.run_id,
                      ) ?? ({ id: item.run_id } as Run),
                    )
                  }
                />
              ))}
            </div>
          </section>
        )}

        {view === "artifacts" && (
          <section className="content-card">
            <div className="content-card-heading">
              <div>
                <h2>Generated files</h2>
                <p>Reports and files created by supervised agent runs.</p>
              </div>
              <span className="count-pill">
                {artifacts.data?.items.length ?? 0} files
              </span>
            </div>
            {artifacts.isLoading && (
              <p className="loading-copy">Loading artifacts…</p>
            )}
            {artifacts.isError && (
              <EmptyPanel
                icon={<FolderOpen />}
                title="Artifacts unavailable"
                copy="The artifact service could not be reached. Refresh to try again."
              />
            )}
            {artifacts.data?.items.length === 0 && (
              <EmptyPanel
                icon={<FolderOpen />}
                title="No artifacts yet"
                copy="Run the finance workflow to generate its first report."
              />
            )}
            <div className="data-list">
              {artifacts.data?.items.map((item) => (
                <article key={item.id} className="data-row">
                  <div className="file-icon">
                    <FileText />
                  </div>
                  <div className="row-main">
                    <strong>{item.filename}</strong>
                    <span>
                      {item.media_type} · {formatBytes(item.size_bytes)}
                    </span>
                  </div>
                  <div className="row-meta">
                    <span>Run {shortId(item.created_by_run_id)}</span>
                    <small>{formatDate(item.created_at)}</small>
                  </div>
                  <button
                    className="icon-action"
                    aria-label={`Download ${item.filename}`}
                    onClick={() => openArtifact(item)}
                  >
                    <Download size={17} />
                  </button>
                </article>
              ))}
            </div>
          </section>
        )}

        {view === "audit" && (
          <section className="content-card">
            <div className="content-card-heading">
              <div>
                <h2>Workspace events</h2>
                <p>Immutable governance records for privileged operators.</p>
              </div>
              {canAudit && (
                <span className="count-pill">
                  {audit.data?.items.length ?? 0} events
                </span>
              )}
            </div>
            {!canAudit && (
              <EmptyPanel
                icon={<LockKeyhole />}
                title="Administrator access required"
                copy="Audit events contain workspace-wide governance data and are limited to workspace administrators."
              />
            )}
            {canAudit && audit.isLoading && (
              <p className="loading-copy">Loading audit events…</p>
            )}
            {canAudit && audit.data?.items.length === 0 && (
              <EmptyPanel
                icon={<History />}
                title="No audit events yet"
                copy="Governed actions will be recorded here."
              />
            )}
            {canAudit && (
              <div className="data-list">
                {audit.data?.items.map((item) => (
                  <article key={item.id} className="data-row audit-row">
                    <span className={`outcome-mark ${item.outcome}`} />
                    <div className="row-main">
                      <strong>{item.action.replaceAll(".", " ")}</strong>
                      <span>
                        {item.resource_type} · {shortId(item.resource_id)}
                      </span>
                    </div>
                    <div className="row-meta">
                      <span>Run {shortId(item.run_id)}</span>
                      <small>{formatDate(item.occurred_at)}</small>
                    </div>
                    <span className={`outcome ${item.outcome}`}>
                      {item.outcome}
                    </span>
                  </article>
                ))}
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  );
}

function ApprovalCard({
  approval,
  role,
  onResolve,
  expanded = false,
  onOpenRun,
}: {
  approval: Approval;
  role: string;
  onResolve: (item: Approval, decision: "approve" | "reject") => Promise<void>;
  expanded?: boolean;
  onOpenRun?: () => void;
}) {
  const canResolve = role === "operator" || role === "workspace_admin";
  return (
    <article className={`approval-card ${expanded ? "approval-expanded" : ""}`}>
      <div className="approval-top">
        <ShieldCheck />
        <div>
          <p className="eyebrow">Operator approval required</p>
          <strong>{approval.action_summary}</strong>
        </div>
      </div>
      <p>
        {approval.risk_reason ||
          "This action can create an external side effect."}
      </p>
      {expanded && (
        <div className="approval-details">
          <span>Run {shortId(approval.run_id)}</span>
          <span>Expires {formatDate(approval.expires_at)}</span>
        </div>
      )}
      <div className="approval-actions">
        {onOpenRun && (
          <button className="view-run" onClick={onOpenRun}>
            View run
          </button>
        )}
        {canResolve ? (
          <>
            <button
              className="reject"
              onClick={() => onResolve(approval, "reject")}
            >
              Reject
            </button>
            <button
              className="approve"
              onClick={() => onResolve(approval, "approve")}
            >
              Approve action
            </button>
          </>
        ) : (
          <span>Sign in as an operator or administrator to resolve</span>
        )}
      </div>
    </article>
  );
}

export function App() {
  const [session, setSession] = useState<Session | null>(() => {
    const saved = sessionStorage.getItem("relay-session");
    return saved ? (JSON.parse(saved) as Session) : null;
  });
  useEffect(() => {
    if (session)
      sessionStorage.setItem("relay-session", JSON.stringify(session));
    else sessionStorage.removeItem("relay-session");
  }, [session]);
  return session ? (
    <Workspace session={session} onLogout={() => setSession(null)} />
  ) : (
    <Login onLogin={setSession} />
  );
}
