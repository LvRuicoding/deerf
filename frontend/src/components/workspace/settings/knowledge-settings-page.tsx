"use client";

import { RefreshCwIcon, Trash2Icon } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  useClearGraph,
  useGraphRAG,
  useRemoveEntity,
  type Entity,
} from "@/core/graphrag";
import { useI18n } from "@/core/i18n/hooks";

import { SettingsSection } from "./settings-section";

export function KnowledgeSettingsPage() {
  const { t } = useI18n();
  const { graph, isLoading, refetch } = useGraphRAG();
  const removeEntity = useRemoveEntity();
  const clearGraph = useClearGraph();
  const [filter, setFilter] = useState("");

  const filteredEntities = useMemo(() => {
    if (!graph) return [];
    const lower = filter.trim().toLowerCase();
    if (!lower) return graph.entities;
    return graph.entities.filter(
      (e) =>
        e.name.toLowerCase().includes(lower) ||
        e.description.toLowerCase().includes(lower) ||
        e.entity_type.toLowerCase().includes(lower),
    );
  }, [graph, filter]);

  const entityMap = useMemo(() => {
    const map = new Map<string, Entity>();
    for (const e of graph?.entities ?? []) map.set(e.id, e);
    return map;
  }, [graph?.entities]);

  const handleRemove = async (id: string) => {
    try {
      await removeEntity.mutateAsync(id);
    } catch (e) {
      toast.error(String(e instanceof Error ? e.message : e));
    }
  };

  const handleClear = async () => {
    if (!confirm(t.settings.knowledge.clearConfirm)) return;
    try {
      await clearGraph.mutateAsync();
    } catch (e) {
      toast.error(String(e instanceof Error ? e.message : e));
    }
  };

  if (isLoading) {
    return <div className="text-muted-foreground text-sm">Loading…</div>;
  }

  const empty = !graph || graph.entities.length === 0;

  return (
    <div className="space-y-8">
      <SettingsSection
        title={t.settings.knowledge.title}
        description={t.settings.knowledge.description}
      >
        <div className="flex items-center gap-2">
          <Badge variant="outline">
            {t.settings.knowledge.versionLabel}: {graph?.version ?? 0}
          </Badge>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => refetch()}
            disabled={isLoading}
          >
            <RefreshCwIcon className="size-4" />
            {t.settings.knowledge.refresh}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={handleClear}
            disabled={empty}
          >
            <Trash2Icon className="size-4" />
            {t.settings.knowledge.clearAll}
          </Button>
        </div>
      </SettingsSection>

      {empty ? (
        <div className="text-muted-foreground rounded-md border border-dashed p-6 text-center text-sm">
          {t.settings.knowledge.empty}
        </div>
      ) : (
        <>
          <SettingsSection
            title={`${t.settings.knowledge.entitiesHeader} (${graph?.entities.length ?? 0})`}
          >
            <Input
              placeholder={t.common.search}
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              className="mb-3"
            />
            <ScrollArea className="h-64 rounded-md border">
              <ul className="divide-y">
                {filteredEntities.map((entity) => (
                  <li
                    key={entity.id}
                    className="flex items-start justify-between gap-3 p-3"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <span className="font-medium">{entity.name}</span>
                        <Badge variant="secondary">{entity.entity_type}</Badge>
                      </div>
                      {entity.description && (
                        <p className="text-muted-foreground text-sm">
                          {entity.description}
                        </p>
                      )}
                    </div>
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => handleRemove(entity.id)}
                      aria-label={t.settings.knowledge.removeEntity}
                    >
                      <Trash2Icon className="size-4" />
                    </Button>
                  </li>
                ))}
              </ul>
            </ScrollArea>
          </SettingsSection>

          <SettingsSection
            title={`${t.settings.knowledge.relationsHeader} (${graph?.relations.length ?? 0})`}
          >
            <ScrollArea className="h-48 rounded-md border">
              <ul className="divide-y text-sm">
                {(graph?.relations ?? []).map((rel) => {
                  const src = entityMap.get(rel.source_id);
                  const tgt = entityMap.get(rel.target_id);
                  return (
                    <li key={rel.id} className="p-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium">{src?.name ?? rel.source_id}</span>
                        <Badge variant="outline">{rel.relation_type}</Badge>
                        <span className="font-medium">{tgt?.name ?? rel.target_id}</span>
                      </div>
                      {rel.description && (
                        <p className="text-muted-foreground mt-1 text-xs">
                          {rel.description}
                        </p>
                      )}
                    </li>
                  );
                })}
              </ul>
            </ScrollArea>
          </SettingsSection>
        </>
      )}
    </div>
  );
}
