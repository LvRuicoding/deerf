export interface Entity {
  id: string;
  name: string;
  entity_type: string;
  description: string;
  properties?: Record<string, string>;
}

export interface Relation {
  id: string;
  source_id: string;
  target_id: string;
  relation_type: string;
  description: string;
  weight: number;
}

export interface GraphData {
  entities: Entity[];
  relations: Relation[];
  version: number;
}
