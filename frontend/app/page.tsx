"use client";

import { FormEvent, useEffect, useState } from "react";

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
        <span className="muted">Cloud console · v0.3</span>
      </nav>
      {token ? (
        <Dashboard token={token} email={email} onLogout={() => setToken("")} />
      ) : (
        <section className="grid" style={{ gridTemplateColumns: "repeat(auto-fit,minmax(300px,1fr))", alignItems: "center" }}>
          <div>
            <div className="tag">One place for every node</div>
            <h1 style={{ fontSize: 48, lineHeight: 1.05 }}>Your Bitcoin nodes.<br /><span style={{ color: "#67e8b5" }}>Under control.</span></h1>
            <p className="muted">Monitor sync health, peer connectivity and infrastructure from one focused operations dashboard. Paid plans start at ₹199/month.</p>
            <div className="grid">
              <div className="card"><div className="tag">Starter</div><div className="metric">₹199<span className="muted" style={{ fontSize: 14 }}>/mo</span></div><p className="muted">1 node</p></div>
              <div className="card"><div className="tag">Pro</div><div className="metric">₹799<span className="muted" style={{ fontSize: 14 }}>/mo</span></div><p className="muted">5 nodes</p></div>
              <div className="card"><div className="tag">Business</div><div className="metric">₹2,499<span className="muted" style={{ fontSize: 14 }}>/mo</span></div><p className="muted">25 nodes</p></div>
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
            <button type="button" onClick={() => setMode(mode === "register" ? "login" : "register")} style={{ background: "none", border: 0, color: "#67e8b5", cursor: "pointer" }}>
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
  const [subscription, setSubscription] = useState<Subscription | null>(null);
  const [nodes, setNodes] = useState<Array<{ id: string; name: string; rpc_url: string }>>([]);
  const [message, setMessage] = useState("");
  const [busyPlan, setBusyPlan] = useState("");
  const [checkoutLoaded, setCheckoutLoaded] = useState(false);

  async function refresh() {
    const headers = { Authorization: "Bearer " + token };
    const [plansResponse, subscriptionResponse, nodesResponse] = await Promise.all([
      fetch(API + "/api/v1/billing/plans"),
      fetch(API + "/api/v1/billing/subscription", { headers }),
      fetch(API + "/api/v1/nodes", { headers }),
    ]);
    if (plansResponse.ok) setPlans(await plansResponse.json());
    if (subscriptionResponse.ok) setSubscription(await subscriptionResponse.json());
    if (nodesResponse.ok) setNodes(await nodesResponse.json());
  }

  useEffect(() => {
    let active = true;
    const scriptId = "razorpay-checkout";
    if (!document.getElementById(scriptId)) {
      const script = document.createElement("script");
      script.id = scriptId;
      script.src = "https://checkout.razorpay.com/v1/checkout.js";
      script.async = true;
      script.onload = () => { if (active) setCheckoutLoaded(true); };
      script.onerror = () => { if (active) setMessage("Could not load Razorpay Checkout. Please refresh and try again."); };
      document.body.appendChild(script);
    } else {
      setCheckoutLoaded(true);
    }
    void refresh();
    return () => { active = false; };
  }, [token]);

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
      if (!checkoutLoaded || !window.Razorpay) throw new Error("Razorpay Checkout is still loading. Please try again.");
      const Checkout = window.Razorpay;
      const checkout = new Checkout({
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
          if (!verification.ok) {
            setMessage(result.detail || "Payment verification failed.");
            return;
          }
          setMessage("Checkout verified. Your plan becomes active after Razorpay confirms it through the subscription webhook.");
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

  return (
    <>
      <div className="nav">
        <div><div className="tag">WORKSPACE OVERVIEW</div><h1>Operations dashboard</h1><span className="muted">{email}</span></div>
        <button className="btn" onClick={onLogout}>Sign out</button>
      </div>
      <div className="grid">
        <div className="card"><div className="muted">Configured nodes</div><div className="metric">{nodes.length}</div></div>
        <div className="card"><div className="muted">Subscription</div><div className="metric" style={{ textTransform: "capitalize" }}>{subscription?.status || "Loading"}</div><p className="muted">{subscription?.plan_name || "Choose a paid plan to activate node capacity"}</p></div>
        <div className="card"><div className="muted">Node allowance</div><div className="metric">{subscription?.node_limit || 0}</div><p className="muted">Included in current plan</p></div>
      </div>
      <section style={{ marginTop: 24 }}>
        <div className="nav"><div><div className="tag">SUBSCRIPTION</div><h2>Choose your plan</h2></div><button className="btn" onClick={() => void refresh()}>Refresh status</button></div>
        <div className="grid">
          {plans.map(plan => (
            <div className="card" key={plan.id}>
              <div className="tag">{plan.name}</div>
              <div className="metric">₹{plan.price_rupees.toLocaleString("en-IN")}<span className="muted" style={{ fontSize: 14 }}>/mo</span></div>
              <p className="muted">{plan.node_limit} Bitcoin Core node{plan.node_limit > 1 ? "s" : ""}</p>
              <button className="btn" style={{ width: "100%" }} disabled={busyPlan !== "" || subscription?.status === "active"} onClick={() => void startCheckout(plan)}>
                {busyPlan === plan.id ? "Starting…" : subscription?.status === "active" ? "Subscription active" : "Subscribe"}
              </button>
            </div>
          ))}
        </div>
      </section>
      <section className="card" style={{ marginTop: 20 }}>
        <h2>Your nodes</h2>
        {nodes.length ? nodes.map(node => <p key={node.id}>{node.name} <span className="muted">{node.rpc_url}</span></p>) : <p className="muted">No nodes added yet. Node onboarding becomes available after an active paid subscription.</p>}
      </section>
      <p className="muted">{message}</p>
    </>
  );
}
