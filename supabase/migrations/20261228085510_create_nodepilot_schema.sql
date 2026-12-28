-- NodePilot application schema.
-- This intentionally lives outside public so existing Supabase app tables stay untouched.
BEGIN;

CREATE SCHEMA IF NOT EXISTS nodepilot AUTHORIZATION postgres;
REVOKE ALL ON SCHEMA nodepilot FROM PUBLIC, anon, authenticated, service_role;
GRANT USAGE, CREATE ON SCHEMA nodepilot TO postgres;

CREATE TYPE nodepilot.subscriptionstatus AS ENUM (
    'pending',
    'active',
    'past_due',
    'cancelled',
    'expired'
);

CREATE TABLE nodepilot.users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email varchar(320) NOT NULL,
    password_hash varchar(255) NOT NULL,
    is_active boolean NOT NULL DEFAULT true,
    email_verified_at timestamptz NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX ix_users_email ON nodepilot.users (email);

CREATE TABLE nodepilot.organizations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name varchar(120) NOT NULL,
    owner_id uuid NOT NULL REFERENCES nodepilot.users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE nodepilot.memberships (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id uuid NOT NULL REFERENCES nodepilot.organizations(id) ON DELETE CASCADE,
    user_id uuid NOT NULL REFERENCES nodepilot.users(id) ON DELETE CASCADE,
    role varchar(20) NOT NULL DEFAULT 'owner',
    CONSTRAINT uq_memberships_organization_user UNIQUE (organization_id, user_id)
);

CREATE TABLE nodepilot.plans (
    id varchar(32) PRIMARY KEY,
    name varchar(80) NOT NULL,
    price_paise integer NOT NULL,
    node_limit integer NOT NULL,
    interval varchar(16) NOT NULL DEFAULT 'month',
    is_active boolean NOT NULL DEFAULT true
);

CREATE TABLE nodepilot.subscriptions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id uuid NOT NULL UNIQUE REFERENCES nodepilot.organizations(id),
    plan_id varchar(32) NOT NULL REFERENCES nodepilot.plans(id),
    status nodepilot.subscriptionstatus NOT NULL DEFAULT 'pending',
    provider varchar(32) NOT NULL DEFAULT 'razorpay',
    provider_subscription_id varchar(128) NULL UNIQUE,
    current_period_end timestamptz NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE nodepilot.nodes (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id uuid NOT NULL REFERENCES nodepilot.organizations(id) ON DELETE CASCADE,
    name varchar(120) NOT NULL,
    rpc_url text NOT NULL,
    rpc_username varchar(120) NOT NULL,
    encrypted_rpc_password text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_nodes_organization_id ON nodepilot.nodes (organization_id);

CREATE TABLE nodepilot.node_snapshots (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    node_id uuid NOT NULL REFERENCES nodepilot.nodes(id) ON DELETE CASCADE,
    block_height integer NOT NULL DEFAULT 0,
    headers integer NOT NULL DEFAULT 0,
    peer_count integer NOT NULL DEFAULT 0,
    chain varchar(32) NOT NULL DEFAULT 'unknown',
    captured_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_node_snapshots_node_id ON nodepilot.node_snapshots (node_id);
CREATE INDEX ix_node_snapshots_node_id_captured_at
    ON nodepilot.node_snapshots (node_id, captured_at);

CREATE TABLE nodepilot.webhook_events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    provider_event_id varchar(160) NOT NULL UNIQUE,
    event_type varchar(100) NOT NULL,
    payload jsonb NOT NULL,
    received_at timestamptz NOT NULL DEFAULT now()
);

-- Defense in depth: no user-facing Data API policies are granted on this private schema.
ALTER TABLE nodepilot.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE nodepilot.organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE nodepilot.memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE nodepilot.plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE nodepilot.subscriptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE nodepilot.nodes ENABLE ROW LEVEL SECURITY;
ALTER TABLE nodepilot.node_snapshots ENABLE ROW LEVEL SECURITY;
ALTER TABLE nodepilot.webhook_events ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON ALL TABLES IN SCHEMA nodepilot FROM PUBLIC, anon, authenticated, service_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA nodepilot
    REVOKE ALL ON TABLES FROM PUBLIC, anon, authenticated, service_role;

COMMIT;
