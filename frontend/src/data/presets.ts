export interface DslPreset {
  id: string;
  label: string;
  source: string;
}

export const DSL_PRESETS: DslPreset[] = [
  {
    id: "ecommerce-cloud",
    label: "ecommerce-cloud.slaf (v2 AWS)",
    source: `// 1. Cloud Infrastructure & Compute Nodes
node APIGateway {
    provider: "aws"
    service:  "api-gateway-http"
}

node BackendService {
    provider: "aws"
    service:  "ec2-t3.small"
    runtime:  "docker-nestjs"
}

node Cache {
    provider: "aws"
    service:  "elasticache-redis-cache.t3.micro"
}

node MainDB {
    provider: "aws"
    service:  "rds-postgres-db.t3.micro"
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
    id: "hybrid-saas",
    label: "hybrid-saas.slaf (Multi-Flow + Overrides)",
    source: `// Hybrid Azure + Custom SaaS Architecture
node EdgeProxy {
    provider: "azure"
    service:  "vm-b1s"
    runtime:  "docker-nginx"
}

node CoreAPI {
    provider: "aws"
    service:  "ec2-t3.medium"
    runtime:  "docker-fastapi"
}

node PrimarySQL {
    provider: "azure"
    service:  "azure-sql-basic"
    storage:  30GB
}

node StripeAPI {
    provider: "saas"
    service:  "stripe-payments"
    latency:  45ms
    cost:     25$/month
}

connection EdgeProxy -> CoreAPI     { network: "public-to-vpc" }
connection CoreAPI -> PrimarySQL    { network: "cross-region" }
connection CoreAPI -> StripeAPI     { latency: 18ms }

flow FastProfileRead {
    contract SLA max 150ms
    contract Budget max 100$/month

    step EdgeProxy -> CoreAPI
    step CoreAPI -> PrimarySQL
}

flow PaymentCheckout {
    contract SLA max 180ms
    contract Budget max 100$/month

    step EdgeProxy -> CoreAPI
    step CoreAPI -> StripeAPI
    step CoreAPI -> PrimarySQL
}
`,
  },
  {
    id: "checkout-v1",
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