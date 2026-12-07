import { describe, expect, it } from "vitest";
import {
  deleteConnection,
  deleteNodeCascade,
  findBlockSpan,
  findNodeBlockSpan,
  insertConnection,
  insertFlow,
  insertNode,
  renameNode,
  updateNodeAttribute,
} from "../src/utils/slafPatcher";

const BASE_SCRIPT = `// Architecture Header Comment
node APIGateway {
    provider: "aws"
    service:  "api-gateway-http"
    port:     443
}

node API {
    provider: "aws"
    service:  "ec2-t3.small"
}

connection APIGateway -> API { network: "public-to-vpc" }

flow CheckoutProcess {
    contract SLA max 150ms
    step APIGateway -> API
}
`;

describe("slafPatcher", () => {
  it("locates block span using balanced braces without regex truncation", () => {
    const span = findBlockSpan(BASE_SCRIPT, "node", "APIGateway");
    expect(span).not.toBeNull();
    expect(span?.header).toBe("node APIGateway");
    expect(span?.body).toContain('service:  "api-gateway-http"');
    expect(span?.body).toContain("port:     443");
  });

  it("renames a node without corrupting sub-string collisions (API vs APIGateway)", () => {
    const updated = renameNode(BASE_SCRIPT, "API", "CoreService");

    // APIGateway must NOT be corrupted
    expect(updated).toContain("node APIGateway {");
    expect(updated).toContain("node CoreService {");
    expect(updated).not.toContain("node CoreServiceGateway");

    // Connection source/target verification
    expect(updated).toContain("connection APIGateway -> CoreService {");
    expect(updated).not.toContain("connection CoreServiceGateway ->");

    // Flow step verification
    expect(updated).toContain("step APIGateway -> CoreService");
    expect(updated).not.toContain("step CoreServiceGateway ->");
  });

  it("updates an existing attribute in a node block", () => {
    const updated = updateNodeAttribute(BASE_SCRIPT, "APIGateway", "port", 8443);
    expect(updated).toContain("port: 8443");
    expect(updated).not.toContain("port: 443");
    expect(updated).toContain("// Architecture Header Comment"); // Comments preserved
  });

  it("inserts a missing attribute into an existing node block before closing brace", () => {
    const updated = updateNodeAttribute(BASE_SCRIPT, "API", "port", 8000);
    const span = findNodeBlockSpan(updated, "API");
    expect(span?.body).toContain("port: 8000");
    expect(span?.body).toContain('service:  "ec2-t3.small"');
  });

  it("removes an attribute when passed null value", () => {
    const updated = updateNodeAttribute(BASE_SCRIPT, "APIGateway", "port", null);
    const span = findNodeBlockSpan(updated, "APIGateway");
    expect(span?.body).not.toContain("port:");
  });

  it("inserts a new node block in the node section", () => {
    const updated = insertNode(BASE_SCRIPT, {
      name: "Cache",
      provider: "aws",
      service: "elasticache-redis-cache.t3.micro",
      port: 6379,
    });
    expect(updated).toContain("node Cache {");
    expect(updated).toContain('service:  "elasticache-redis-cache.t3.micro"');
    expect(updated).toContain("port:     6379");
    expect(updated).toContain("connection APIGateway -> API");
  });

  it("inserts a connection block and optionally adds step to flow", () => {
    const updated = insertConnection(BASE_SCRIPT, {
      source: "API",
      target: "APIGateway",
      network: "vpc-internal",
      addStepToFlow: "CheckoutProcess",
    });
    expect(updated).toContain('connection API -> APIGateway { network: "vpc-internal" }');
    expect(updated).toContain("step API -> APIGateway");
  });

  it("cascade-deletes a node, its connections, and removes flow when left with 0 steps", () => {
    // If API is deleted, CheckoutProcess has 0 steps left and must be pruned to avoid 422
    const updated = deleteNodeCascade(BASE_SCRIPT, "API");
    expect(updated).not.toContain("node API {");
    expect(updated).toContain("node APIGateway {");
    expect(updated).not.toContain("connection APIGateway -> API");
    expect(updated).not.toContain("step APIGateway -> API");
    expect(updated).not.toContain("flow CheckoutProcess"); // Entire flow deleted to protect syntax
  });

  it("inserts a new flow block cleanly at the bottom", () => {
    const updated = insertFlow(BASE_SCRIPT, {
      name: "NewHealthCheck",
      maxLatency: 50,
      maxBudget: 20,
      steps: [{ source: "APIGateway", target: "API" }],
    });
    expect(updated).toContain("flow NewHealthCheck {");
    expect(updated).toContain("contract SLA max 50ms");
    expect(updated).toContain("contract Budget max 20$/month");
    expect(updated).toContain("step APIGateway -> API");
  });

  it("deletes a connection and removes matching step without deleting the flow", () => {
    const updated = deleteConnection(BASE_SCRIPT, "APIGateway", "API", true);
    expect(updated).not.toContain("connection APIGateway -> API");
    expect(updated).not.toContain("step APIGateway -> API");
  });

  it("cascade-deletes connections even when preceded by non-matching connections", () => {
    const script = `
node A { provider: "aws" service: "ec2-t3.small" }
node B { provider: "aws" service: "ec2-t3.small" }
node C { provider: "aws" service: "ec2-t3.small" }

connection A -> B { network: "vpc-internal" }
connection B -> C { network: "vpc-internal" }

flow F {
    contract SLA max 100ms
    step A -> B
    step B -> C
}
`;
    const updated = deleteNodeCascade(script, "C");
    expect(updated).not.toContain("node C");
    expect(updated).toContain("connection A -> B");
    expect(updated).not.toContain("connection B -> C"); // Verified: MUST BE DELETED
    expect(updated).toContain("step A -> B");
    expect(updated).not.toContain("step B -> C");
    expect(updated).toContain("flow F"); // F still has step A -> B so it must be preserved
  });

});