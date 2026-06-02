export type ReviewType =
  | "input_filter"
  | "dag_plan"
  | "dag_layer"
  | "output_filter"
  | "graphrag_update";

export type ReviewAction = "approve" | "reject" | "modify" | "skip";

export interface ReviewRequest {
  id: string;
  review_type: ReviewType;
  thread_id: string;
  user_id: string;
  data: Record<string, unknown>;
  description: string;
}

export interface SubmitReviewBody {
  action: ReviewAction;
  modifications?: Record<string, unknown>;
  comment?: string;
}
