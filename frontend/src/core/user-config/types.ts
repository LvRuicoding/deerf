export type FilterRuleAction = "reject" | "rewrite" | "flag";
export type OutputRuleAction = "rewrite" | "redact" | "flag" | "block";

export interface FilterRule {
  id: string;
  name: string;
  description: string;
  action: FilterRuleAction;
  priority: number;
  enabled: boolean;
}

export interface OutputRule {
  id: string;
  name: string;
  description: string;
  action: OutputRuleAction;
  priority: number;
  enabled: boolean;
}

export interface UserPreferences {
  language: string;
  verbosity: "concise" | "normal" | "detailed";
  dag_auto_approve: boolean;
  graphrag_enabled: boolean;
  max_concurrent_tasks: number;
}

export interface UserPipelineConfig {
  input_filter_rules: FilterRule[];
  output_filter_rules: OutputRule[];
  preferences: UserPreferences;
}
