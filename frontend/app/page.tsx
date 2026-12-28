"use client";

import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

declare global {
  interface Window {
    Razorpay?: new (options: Record<string, unknown>) => { open: () => void };
  }
}

type Plan = {
  id: string;
  name: string;
  price_rupees: number;
  node_limit: number;
  interval: string;
};

type Subscription = {
  status: string;
  plan_id: string | null;
  plan_name?: string | null;
  node_limit?: number;
  current_period_end?: string | null;
};

type Snapshot = {
  block_height: number;
  headers: number;
  peer_count: number;
  chain: string;
  captured_at: string | null;
};

type NodeItem = {
  id: string;
  name: string;
  rpc_url: string;
  health: "healthy" | "stale" | "not_checked";
  latest_snapshot: Snapshot | null;
};

type MetricSample = Snapshot;

export default function Home() {
  const [token, setToken] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [org, setOrg] = useState("My Bitcoin Operations");
  const [mode, setMode] = useState<"login" | "register">("register");
  const [message, setMessage] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage("Connecting…");
    try {
      const path = mode === "register" ? "/api/v1/auth/register" : "/api/v1/auth/login";
      const body = mode === "register"
        ? { email, password, organization_name: org }
        : { email, password };
      const response = await fetch(API + path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Authentication failed");
      setToken(data.access_token);
      setMessage("");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Request failed");
    }
  }

  return (
    <main className="shell">
      <nav className="nav">
        <div><div className="tag">BITCOIN NODE OPERATIONS</div><h2 style={{ margin: "6px 0" }}>NodePilot<span style={{ color: "#67e8b5" }}>.</span></h2></div>
        <span className="muted">Cloud console · v0.4</span>
      </nav>
      {token ? (
        <Dashboard token={token} email={email} onLogout={() => setToken("")} />
      ) : (
        <section className="grid auth-layout">
          <div>
            <div className="tag">One place for every node</div>
            <h1 className="hero-title">Your Bitcoin nodes.<br /><span className="accent">Under control.</span></h1>
            <p className="muted">Monitor sync health, peer connectivity and infrastructure from one focused operations dashboard. Paid plans start at ₹199/month.</p>
            <div className="grid">
              <div className="card"><div className="tag">Starter</div><div className="metric">₹199<span className="muted small-unit">/mo</span></div><p className="muted">1 node</p></div>
              <div className="card"><div className="tag">Pro</div><div className="metric">₹799<span className="muted small-unit">/mo</span></div><p className="muted">5 nodes</p></div>
              <div className="card"><div className="tag">Business</div><div className="metric">₹2,499<span className="muted small-unit">/mo</span></div><p className="muted">25 nodes</p></div>
            </div>
          </div>
          <form className="card" onSubmit={submit}>
            <h2>{mode === "register" ? "Create your workspace" : "Welcome back"}</h2>
            <p className="muted">Secure email and password sign-in</p>
            <label>Email</label>
            <input className="field" type="email" value={email} onChange={event => setEmail(event.target.value)} required />
            <label>Password (12+ characters)</label>
            <input className="field" type="password" minLength={12} value={password} onChange={event => setPassword(event.target.value)} required />
            {mode === "register" && <><label>Organization</label><input className="field" value={org} onChange={event => setOrg(event.target.value)} required /></>}
            <button className="btn" style={{ width: "100%" }}>{mode === "register" ? "Create account" : "Sign in"}</button>
            <p className="muted">{message}</p>
            <button type="button" className="text-btn" onClick={() => setMode(mode === "register" ? "login" : "register")}>
              {mode === "register" ? "Already registered? Sign in" : "New to NodePilot? Create account"}
            </button>
          </form>
        </section>
      )}
    </main>
  );
}

function Dashboard({ token, email, onLogout }: { token: string; email: string; onLogout: () => void }) {
  const [plans, setPlans] = useState<Plan[]>([]);
  const [billingMode, setBillingMode] = useState<"razorpay" | "mock">("razorpay");
  const [subscription, setSubscription] = useState<Subscription | null>(null);
  const [nodes, setNodes] = useState<NodeItem[]>([]);
  const [samples, setSamples] = useState<MetricSample[]>([]);
  const [selectedNodeId, setSelectedNodeId] = useState("");
  const [message, setMessage] = useState("");
  const [busyPlan, setBusyPlan] = useState("");
  const [checkoutLoaded, setCheckoutLoaded] = useState(false);
  const [addingNode, setAddingNode] = useState(false);
  const [checkingNode, setCheckingNode] = useState(false);
  const [nodeName, setNodeName] = useState("");
  const [rpcUrl, setRpcUrl] = useState("");
  const [rpcUsername, setRpcUsername] = useState("");
  const [rpcPassword, setRpcPassword] = useState("");

  const selectedNode = nodes.find(node => node.id === selectedNodeId) || null;
  const headers = useMemo(() => ({ Authorization: "Bearer " + token }), [token]);

  const refresh = useCallback(async () => {
    const [plansResponse, subscriptionResponse, nodesResponse, billingConfigResponse] = await Promise.all([
      fetch(API + "/api/v1/billing/plans"),
      fetch(API + "/api/v1/billing/subscription", { headers }),
      fetch(API + "/api/v1/nodes", { headers }),
      fetch(API + "/api/v1/billing/config"),
    ]);
    if (plansResponse.ok) setPlans(await plansResponse.json());
    if (subscriptionResponse.ok) setSubscription(await subscriptionResponse.json());
    if (billingConfigResponse.ok) {
      const billingConfig = await billingConfigResponse.json();
      setBillingMode(billingConfig.mode === "mock" ? "mock" : "razorpay");
    }
    if (nodesResponse.ok) {
      const rows: NodeItem[] = await nodesResponse.json();
      setNodes(rows);
      setSelectedNodeId(current => current && rows.some(node => node.id === current) ? current : (rows[0]?.id || ""));
    }
  }, [headers]);

  const loadMetrics = useCallback(async () => {
    if (!selectedNodeId) {
      setSamples([]);
      return;
    }
    const response = await fetch(API + "/api/v1/nodes/" + selectedNodeId + "/metrics?hours=24", { headers });
    if (response.ok) {
      const data = await response.json();
      setSamples(data.samples || []);
    }
  }, [headers, selectedNodeId]);

  useEffect(() => {
    let active = true;
    const scriptId = "razorpay-checkout";
    if (!document.getElementById(scriptId)) {
      const script = document.createElement("script");
      script.id = scriptId;
      script.src = "https://checkout.razorpay.com/v1/checkout.js";
      script.async = true;
      script.onload = () => { if (active) setCheckoutLoaded(true); };
      script.onerror = () => { if (active) setMessage("Could not load Razorpay Checkout. Refresh and try again."); };
      document.body.appendChild(script);
    } else {
      setCheckoutLoaded(true);
    }
    void refresh();
    const timer = window.setInterval(() => { void refresh(); }, 30000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [refresh]);

  useEffect(() => {
    void loadMetrics();
    const timer = window.setInterval(() => { void loadMetrics(); }, 30000);
    return () => window.clearInterval(timer);
  }, [loadMetrics]);

  async function startCheckout(plan: Plan) {
    setBusyPlan(plan.id);
    setMessage("");
    try {
      const response = await fetch(API + "/api/v1/billing/checkout", {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: "Bearer " + token },
        body: JSON.stringify({ plan_id: plan.id }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not start checkout");
      if (data.checkout_mode === "mock") {
        setMessage("Demo subscription activated for " + plan.name + ". No payment was charged.");
        await refresh();
        return;
      }
      if (!checkoutLoaded || !window.Razorpay) throw new Error("Razorpay Checkout is still loading.");
      const checkout = new window.Razorpay({
        key: data.key_id,
        subscription_id: data.subscription_id,
        name: "NodePilot",
        description: plan.name + " monthly subscription",
        prefill: { email },
        theme: { color: "#67e8b5" },
        handler: async (payment: { razorpay_payment_id: string; razorpay_subscription_id: string; razorpay_signature: string }) => {
          const verification = await fetch(API + "/api/v1/billing/verify-checkout", {
            method: "POST",
            headers: { "Content-Type": "application/json", Authorization: "Bearer " + token },
            body: JSON.stringify(payment),
          });
          const result = await verification.json();
          if (!verification.ok) setMessage(result.detail || "Payment verification failed.");
          else setMessage("Checkout verified. Paid access activates after the subscription webhook confirms it.");
          await refresh();
        },
        modal: { ondismiss: () => setMessage("Checkout closed. Your subscription is not active yet.") },
      });
      checkout.open();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Checkout failed");
    } finally {
      setBusyPlan("");
    }
  }

  async function addNode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setAddingNode(true);
    setMessage("Testing the read-only Bitcoin RPC connection…");
    try {
      const response = await fetch(API + "/api/v1/nodes", {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: "Bearer " + token },
        body: JSON.stringify({
          name: nodeName,
          rpc_url: rpcUrl,
          rpc_username: rpcUsername,
          rpc_password: rpcPassword,
        }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Could not add node");
      setMessage("Node connected and its first snapshot was saved.");
      setNodeName("");
      setRpcUrl("");
      setRpcUsername("");
      setRpcPassword("");
      await refresh();
      setSelectedNodeId(result.id);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Node onboarding failed");
    } finally {
      setAddingNode(false);
    }
  }

  async function checkNode() {
    if (!selectedNodeId) return;
    setCheckingNode(true);
    setMessage("Checking Bitcoin Core…");
    try {
      const response = await fetch(API + "/api/v1/nodes/" + selectedNodeId + "/check", {
        method: "POST",
        headers,
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Node check failed");
      setMessage("Node check completed successfully.");
      await refresh();
      await loadMetrics();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Node check failed");
    } finally {
      setCheckingNode(false);
    }
  }

  async function removeNode(nodeId: string) {
    if (!window.confirm("Remove this node and its monitoring history?")) return;
    const response = await fetch(API + "/api/v1/nodes/" + nodeId, { method: "DELETE", headers });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      setMessage(data.detail || "Could not remove node");
      return;
    }
    setMessage("Node removed.");
    if (selectedNodeId === nodeId) setSelectedNodeId("");
    await refresh();
  }

  const latest = selectedNode?.latest_snapshot;
  const formatTime = (value: string | null | undefined) => value ? new Date(value).toLocaleString() : "Not checked yet";

  return (
    <>
      <div className="nav">
        <div><div className="tag">WORKSPACE OVERVIEW</div><h1>Operations dashboard</h1><span className="muted">{email}</span></div>
        <button className="btn secondary-btn" onClick={onLogout}>Sign out</button>
      </div>

      <div className="grid">
        <div className="card"><div className="muted">Configured nodes</div><div className="metric">{nodes.length}</div></div>
        <div className="card"><div className="muted">Subscription</div><div className="metric" style={{ textTransform: "capitalize" }}>{subscription?.status || "Loading"}</div><p className="muted">{subscription?.plan_name || "Choose a paid plan to activate node capacity"}</p></div>
        <div className="card"><div className="muted">Node allowance</div><div className="metric">{subscription?.node_limit || 0}</div><p className="muted">Included in current plan</p></div>
      </div>

      <section style={{ marginTop: 28 }}>
        <div className="section-heading"><div><div className="tag">NODE FLEET</div><h2>Your Bitcoin nodes</h2></div><button className="btn secondary-btn" onClick={() => void refresh()}>Refresh dashboard</button></div>
        {nodes.length === 0 ? (
          <div className="card empty-state"><h3>No nodes connected</h3><p className="muted">Subscribe to a paid plan, then add an HTTPS RPC endpoint for your Bitcoin Core node.</p></div>
        ) : (
          <div className="node-list">
            {nodes.map(node => (
              <div className={"card node-card " + (selectedNodeId === node.id ? "selected" : "")} key={node.id}>
                <button className="node-select" onClick={() => setSelectedNodeId(node.id)}>
                  <div className="node-row">
                    <strong>{node.name}</strong>
                    <span className={"status status-" + node.health}>{node.health.replace("_", " ")}</span>
                  </div>
                  <p className="muted endpoint">{node.rpc_url}</p>
                  <div className="node-stats">
                    <span>Height: <b>{node.latest_snapshot?.block_height?.toLocaleString() ?? "—"}</b></span>
                    <span>Peers: <b>{node.latest_snapshot?.peer_count ?? "—"}</b></span>
                    <span>Chain: <b>{node.latest_snapshot?.chain ?? "—"}</b></span>
                  </div>
                  <small className="muted">Last sample: {formatTime(node.latest_snapshot?.captured_at)}</small>
                </button>
                <button className="text-btn danger-btn" onClick={() => void removeNode(node.id)}>Remove</button>
              </div>
            ))}
          </div>
        )}
      </section>

      {selectedNode && (
        <section className="card detail-panel" style={{ marginTop: 18 }}>
          <div className="section-heading">
            <div><div className="tag">LIVE NODE METRICS</div><h2>{selectedNode.name}</h2></div>
            <button className="btn" disabled={checkingNode} onClick={() => void checkNode()}>{checkingNode ? "Checking…" : "Check now"}</button>
          </div>
          <div className="grid">
            <div className="metric-tile"><span className="muted">Block height</span><strong>{latest?.block_height?.toLocaleString() ?? "—"}</strong></div>
            <div className="metric-tile"><span className="muted">Headers</span><strong>{latest?.headers?.toLocaleString() ?? "—"}</strong></div>
            <div className="metric-tile"><span className="muted">Connected peers</span><strong>{latest?.peer_count ?? "—"}</strong></div>
            <div className="metric-tile"><span className="muted">Network</span><strong>{latest?.chain ?? "—"}</strong></div>
          </div>
          <p className="muted">Latest sample: {formatTime(latest?.captured_at)} · Dashboard refreshes every 30 seconds while open.</p>
          <h3>Recent history (24 hours)</h3>
          {samples.length ? (
            <div className="table-wrap"><table className="metrics-table"><thead><tr><th>Captured</th><th>Block height</th><th>Headers</th><th>Peers</th><th>Chain</th></tr></thead><tbody>
              {samples.slice().reverse().slice(0, 12).map((sample, index) => (
                <tr key={sample.captured_at || index}><td>{formatTime(sample.captured_at)}</td><td>{sample.block_height.toLocaleString()}</td><td>{sample.headers.toLocaleString()}</td><td>{sample.peer_count}</td><td>{sample.chain}</td></tr>
              ))}
            </tbody></table></div>
          ) : <p className="muted">No history yet. Run a manual check or start the NodePilot worker.</p>}
        </section>
      )}

      <section className="grid onboarding-grid" style={{ marginTop: 18 }}>
        <form className="card" onSubmit={addNode}>
          <div className="tag">NODE ONBOARDING</div>
          <h2>Add a Bitcoin Core node</h2>
          <p className="muted">NodePilot tests read-only RPC access before saving the node.</p>
          <label>Display name</label>
          <input className="field" value={nodeName} onChange={event => setNodeName(event.target.value)} placeholder="Production node 01" minLength={2} required />
          <label>HTTPS RPC endpoint</label>
          <input className="field" type="url" value={rpcUrl} onChange={event => setRpcUrl(event.target.value)} placeholder="https://btc-node.example.com:443/" required />
          <p className="hint">Use a public HTTPS hostname with a valid TLS certificate. Do not expose Bitcoin Core&apos;s native RPC port directly.</p>
          <label>RPC username</label>
          <input className="field" value={rpcUsername} onChange={event => setRpcUsername(event.target.value)} autoComplete="off" required />
          <label>RPC password</label>
          <input className="field" type="password" value={rpcPassword} onChange={event => setRpcPassword(event.target.value)} autoComplete="new-password" required />
          <button className="btn" style={{ width: "100%" }} disabled={addingNode || subscription?.status !== "active"}>
            {addingNode ? "Testing and adding…" : "Test connection & add node"}
          </button>
          {subscription?.status !== "active" && <p className="hint">An active paid subscription is required before adding nodes.</p>}
        </form>

        <div className="card">
          <div className="tag">SUBSCRIPTION</div>
          <h2>Choose your plan</h2>
          {billingMode === "mock" ? (
            <p className="tag">DEMO BILLING · NO REAL PAYMENT</p>
          ) : (
            <p className="muted">Paid plans only. Node capacity is enforced by the API.</p>
          )}
          <div className="plan-list">
            {plans.map(plan => (
              <div className="plan-row" key={plan.id}>
                <div><strong>{plan.name}</strong><div className="muted">₹{plan.price_rupees.toLocaleString("en-IN")}/month · {plan.node_limit} node{plan.node_limit > 1 ? "s" : ""}</div></div>
                <button
                  className="btn"
                  disabled={
                    busyPlan !== "" ||
                    (subscription?.status === "active" && billingMode !== "mock") ||
                    (billingMode === "mock" && subscription?.status === "active" && subscription.plan_id === plan.id)
                  }
                  onClick={() => void startCheckout(plan)}
                >
                  {busyPlan === plan.id
                    ? "Starting…"
                    : billingMode === "mock" && subscription?.status === "active" && subscription.plan_id === plan.id
                      ? "Current demo plan"
                      : billingMode === "mock" && subscription?.status === "active"
                        ? "Switch demo plan"
                        : subscription?.status === "active"
                          ? "Active"
                          : billingMode === "mock"
                            ? "Activate demo plan"
                            : "Subscribe"}
                </button>
              </div>
            ))}
          </div>
          <p className="hint">
            {billingMode === "mock"
              ? "Preview only: selecting a plan activates a demo subscription for testing. No payment is collected. You can switch demo plans to test node limits."
              : "Razorpay webhooks activate a plan after provider confirmation; the browser checkout callback alone does not grant access."}
          </p>
        </div>
      </section>
      {message && <p className="notice" role="status">{message}</p>}
    </>
  );
}
