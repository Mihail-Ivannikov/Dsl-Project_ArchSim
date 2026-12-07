import type { FC, ReactElement } from "react";

interface CloudIconProps {
  icon: string;
  className?: string;
}

interface IconMeta {
  badge: string;
  bg: string;
  border: string;
  text: string;
  shape: "gateway" | "compute" | "cache" | "database" | "storage" | "serverless" | "docker" | "custom";
}

const ICON_MAP: Record<string, IconMeta> = {
  "aws-api-gateway": {
    badge: "APIGW",
    bg: "bg-purple-500/15",
    border: "border-purple-400/40",
    text: "text-purple-300",
    shape: "gateway",
  },
  "aws-ec2": {
    badge: "EC2",
    bg: "bg-amber-500/15",
    border: "border-amber-400/40",
    text: "text-amber-300",
    shape: "compute",
  },
  "aws-elasticache": {
    badge: "REDIS",
    bg: "bg-rose-500/15",
    border: "border-rose-400/40",
    text: "text-rose-300",
    shape: "cache",
  },
  "aws-rds": {
    badge: "RDS",
    bg: "bg-blue-500/15",
    border: "border-blue-400/40",
    text: "text-blue-300",
    shape: "database",
  },
  "aws-s3": {
    badge: "S3",
    bg: "bg-emerald-500/15",
    border: "border-emerald-400/40",
    text: "text-emerald-300",
    shape: "storage",
  },
  "aws-lambda": {
    badge: "λ",
    bg: "bg-orange-500/15",
    border: "border-orange-400/40",
    text: "text-orange-300",
    shape: "serverless",
  },
  "azure-api-management": {
    badge: "APIM",
    bg: "bg-indigo-500/15",
    border: "border-indigo-400/40",
    text: "text-indigo-300",
    shape: "gateway",
  },
  "azure-redis": {
    badge: "CACHE",
    bg: "bg-pink-500/15",
    border: "border-pink-400/40",
    text: "text-pink-300",
    shape: "cache",
  },
  "azure-functions": {
    badge: "FN",
    bg: "bg-yellow-500/15",
    border: "border-yellow-400/40",
    text: "text-yellow-300",
    shape: "serverless",
  },
  "azure-vm": {
    badge: "AZ",
    bg: "bg-sky-500/15",
    border: "border-sky-400/40",
    text: "text-sky-300",
    shape: "compute",
  },
  "azure-sql": {
    badge: "SQL",
    bg: "bg-cyan-500/15",
    border: "border-cyan-400/40",
    text: "text-cyan-300",
    shape: "database",
  },
  "azure-blob": {
    badge: "BLOB",
    bg: "bg-teal-500/15",
    border: "border-teal-400/40",
    text: "text-teal-300",
    shape: "storage",
  },
  docker: {
    badge: "DKR",
    bg: "bg-sky-500/15",
    border: "border-sky-400/40",
    text: "text-sky-300",
    shape: "docker",
  },
};

const DEFAULT_META: IconMeta = {
  badge: "SVC",
  bg: "bg-slate-700/40",
  border: "border-slate-500/40",
  text: "text-slate-300",
  shape: "custom",
};

function renderGlyph(shape: IconMeta["shape"]): ReactElement {
  switch (shape) {
    case "database":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-5 w-5">
          <ellipse cx="12" cy="5" rx="8" ry="3" />
          <path d="M4 5v14c0 1.66 3.58 3 8 3s8-1.34 8-3V5" />
          <path d="M4 12c0 1.66 3.58 3 8 3s8-1.34 8-3" />
        </svg>
      );
    case "storage":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-5 w-5">
          <path d="M5 7l2 12a2 2 0 002 1.7h6a2 2 0 002-1.7l2-12" />
          <ellipse cx="12" cy="7" rx="7" ry="2.5" />
        </svg>
      );
    case "cache":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-5 w-5">
          <path d="M13 2L4 14h7l-1 8 10-12h-7l0-8z" />
        </svg>
      );
    case "gateway":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-5 w-5">
          <path d="M4 12h16M14 6l6 6-6 6M4 6v12" />
        </svg>
      );
    case "serverless":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-5 w-5">
          <path d="M7 20l5-10m0 0L9 4h6m-3 6l5 10" />
        </svg>
      );
    case "docker":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-5 w-5">
          <rect x="3" y="11" width="18" height="7" rx="2" />
          <rect x="6" y="7" width="3" height="4" />
          <rect x="10" y="7" width="3" height="4" />
          <rect x="14" y="7" width="3" height="4" />
        </svg>
      );
    case "compute":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-5 w-5">
          <rect x="6" y="6" width="12" height="12" rx="2" />
          <path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4" />
        </svg>
      );
    default:
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-5 w-5">
          <rect x="4" y="4" width="16" height="6" rx="1.5" />
          <rect x="4" y="14" width="16" height="6" rx="1.5" />
          <circle cx="8" cy="7" r="1" fill="currentColor" />
          <circle cx="8" cy="17" r="1" fill="currentColor" />
        </svg>
      );
  }
}

export const CloudIcon: FC<CloudIconProps> = ({ icon, className = "" }) => {
  const meta = ICON_MAP[icon] ?? DEFAULT_META;
  return (
    <div
      title={meta.badge}
      className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border ${meta.bg} ${meta.border} ${meta.text} ${className}`}
    >
      {renderGlyph(meta.shape)}
    </div>
  );
};