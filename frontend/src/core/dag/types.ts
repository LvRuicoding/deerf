export type TaskNodeStatus =
  | "pending"
  | "running"
  | "done"
  | "failed"
  | "skipped";

export interface DAGNode {
  id: string;
  description: string;
  agent_type: string;
  prompt: string;
  dependencies: string[];
  status: TaskNodeStatus;
  result?: string | null;
  error?: string | null;
}

export interface DAGResponse {
  goal: string;
  nodes: DAGNode[];
  layers: string[][];
}

export interface PlanRequest {
  goal: string;
  context?: string;
  model_name?: string | null;
}

export interface ExecuteRequest {
  dag: DAGResponse;
  max_concurrency?: number;
}
