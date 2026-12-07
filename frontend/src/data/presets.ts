export interface DslPreset {
  id: string;
  name: string;
  label: string;
  source: string;
}

export const NEW_SCHEMA_TEMPLATE = `// New ArchSim Architecture Schema
node Gateway {
    provider: "aws"
    service:  "api-gateway-http"
    port:     443
}

node AppService {
    provider: "azure"
    service:  "vm-b2s"
    runtime:  "docker-fastapi"
    port:     8000
}

connection Gateway -> AppService { network: "public-to-vpc" }

flow MainFlow {
    contract SLA max 120ms
    contract Budget max 50$/month

    step Gateway -> AppService
}
`;

export const DSL_PRESETS: DslPreset[] = [
  {
    id: "ecommerce-cloud",
    name: "ecommerce-cloud",
    label: "ecommerce-cloud.slaf (AWS)",
    source: `// 1. Cloud Infrastructure & Compute Nodes
node APIGateway {
    provider: "aws"
    service:  "api-gateway-http"
    port:     443
}

node BackendService {
    provider: "aws"
    service:  "ec2-t3.small"
    runtime:  "docker-nestjs"
    port:     3000
}

node Cache {
    provider: "aws"
    service:  "elasticache-redis-cache.t3.micro"
    port:     6379
}

node MainDB {
    provider: "aws"
    service:  "rds-postgres-db.t3.micro"
    port:     5432
    storage:  50GB
}

node MediaStorage {
    provider: "aws"
    service:  "s3-standard"
    storage:  200GB
}

// 2. Network Boundaries & Topology
connection APIGateway -> BackendService   { network: "public-to-vpc" }
connection BackendService -> Cache        { network: "vpc-internal" }
connection BackendService -> MainDB       { network: "vpc-internal" }
connection BackendService -> MediaStorage { network: "aws-backbone" }

// 3. Execution Flow with Dual Contracts (Latency + Budget)
flow CheckoutProcess {
    contract SLA max 150ms
    contract Budget max 80$/month

    step APIGateway -> BackendService
    step BackendService -> Cache
    step BackendService -> MainDB
}
`,
  },
  {
    id: "multicloud-aws-azure",
    name: "multicloud-aws-azure",
    label: "multicloud-aws-azure.slaf (AWS + Azure + SaaS)",
    source: `// Multi-Cloud AWS + Azure + Custom SaaS Architecture
node AzureEdge {
    provider: "azure"
    service:  "azure-api-management"
    port:     443
}

node CoreAPI {
    provider: "aws"
    service:  "ec2-t3.medium"
    runtime:  "docker-fastapi"
    port:     8000
}

node AzureCache {
    provider: "azure"
    service:  "azure-redis-basic"
    port:     6380
}

node AzureSQL {
    provider: "azure"
    service:  "azure-sql-basic"
    port:     1433
    storage:  40GB
}

node StripeAPI {
    provider: "saas"
    service:  "stripe-payments"
    port:     443
    latency:  45ms
    cost:     25$/month
}

connection AzureEdge -> CoreAPI    { network: "public-to-vpc" }
connection CoreAPI -> AzureCache   { network: "cross-region" }
connection CoreAPI -> AzureSQL     { network: "cross-region" }
connection CoreAPI -> StripeAPI    { latency: 18ms }

flow FastRead {
    contract SLA max 180ms
    contract Budget max 150$/month

    step AzureEdge -> CoreAPI
    step CoreAPI -> AzureCache
}

flow PaymentCheckout {
    contract SLA max 300ms
    contract Budget max 150$/month

    step AzureEdge -> CoreAPI
    step CoreAPI -> StripeAPI
    step CoreAPI -> AzureSQL
}
`,
  },
  {
    id: "checkout-v1",
    name: "checkout-v1",
    label: "checkout.slaf (v1 Legacy)",
    source: `// 1. Component Declarations (v1 Syntax)
component APIGateway { latency: 15ms }
component Auth { latency: 35ms }
component OrderService { latency: 40ms }
component PostgresDB { latency: 10ms }

// 2. Connection Definitions
connection APIGateway -> Auth { latency: 10ms }
connection APIGateway -> OrderService { latency: 12ms }
connection OrderService -> PostgresDB { latency: 5ms }

// 3. Flow and SLA Definition
flow CheckoutProcess {
    contract SLA max 150ms

    step APIGateway -> Auth
    step APIGateway -> OrderService
    step OrderService -> PostgresDB
}
`,
  },
];