"use client";

import { NetworkIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar";
import { Textarea } from "@/components/ui/textarea";
import { useExecuteDag, usePlanDag, type DAGResponse, type TaskNodeStatus } from "@/core/dag";
import { useI18n } from "@/core/i18n/hooks";

const STATUS_BADGE_VARIANT: Record<
  TaskNodeStatus,
  "default" | "secondary" | "destructive" | "outline"
> = {
  pending: "outline",
  running: "secondary",
  done: "default",
  failed: "destructive",
  skipped: "outline",
};

function statusLabel(t: ReturnType<typeof useI18n>["t"], status: TaskNodeStatus) {
  switch (status) {
    case "pending":
      return t.dag.statusPending;
    case "running":
      return t.dag.statusRunning;
    case "done":
      return t.dag.statusDone;
    case "failed":
      return t.dag.statusFailed;
    case "skipped":
      return t.dag.statusSkipped;
  }
}

export function DagPlannerButton() {
  const { t } = useI18n();
  const { open: isSidebarOpen } = useSidebar();
  const [open, setOpen] = useState(false);
  const [goal, setGoal] = useState("");
  const [context, setContext] = useState("");
  const [maxConcurrency, setMaxConcurrency] = useState(3);
  const [dag, setDag] = useState<DAGResponse | null>(null);
  const plan = usePlanDag();
  const execute = useExecuteDag();

  const handlePlan = async () => {
    if (!goal.trim()) return;
    try {
      const result = await plan.mutateAsync({ goal: goal.trim(), context });
      setDag(result);
    } catch (e) {
      toast.error(String(e instanceof Error ? e.message : e));
    }
  };

  const handleExecute = async () => {
    if (!dag) return;
    try {
      const result = await execute.mutateAsync({ dag, max_concurrency: maxConcurrency });
      setDag(result);
    } catch (e) {
      toast.error(String(e instanceof Error ? e.message : e));
    }
  };

  return (
    <>
      <SidebarMenuItem>
        <SidebarMenuButton
          size="lg"
          tooltip={t.dag.openPanel}
          onClick={() => setOpen(true)}
        >
          <div className="text-muted-foreground flex w-full items-center gap-2 text-left text-sm">
            <NetworkIcon className="size-4" />
            {isSidebarOpen && <span>{t.dag.openPanel}</span>}
          </div>
        </SidebarMenuButton>
      </SidebarMenuItem>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="flex max-h-[85vh] flex-col sm:max-w-4xl">
          <DialogHeader>
            <DialogTitle>{t.dag.panelTitle}</DialogTitle>
            <DialogDescription>{t.dag.panelDescription}</DialogDescription>
          </DialogHeader>

          <div className="space-y-3">
            <Textarea
              value={goal}
              onChange={(e) => setGoal(e.target.value)}
              placeholder={t.dag.goalPlaceholder}
              rows={2}
            />
            <Textarea
              value={context}
              onChange={(e) => setContext(e.target.value)}
              placeholder={t.dag.contextPlaceholder}
              rows={2}
            />
            <div className="flex items-center gap-3">
              <label className="text-sm">{t.settings.rules.preferences.maxConcurrent}</label>
              <Input
                type="number"
                min={1}
                max={10}
                value={maxConcurrency}
                onChange={(e) =>
                  setMaxConcurrency(
                    Math.max(1, Math.min(10, Number(e.target.value) || 1)),
                  )
                }
                className="w-20"
              />
              <Button
                onClick={handlePlan}
                disabled={!goal.trim() || plan.isPending}
              >
                {plan.isPending ? t.dag.planning : t.dag.planButton}
              </Button>
              <Button
                onClick={handleExecute}
                variant="default"
                disabled={!dag || execute.isPending}
              >
                {execute.isPending ? t.dag.executing : t.dag.executeButton}
              </Button>
            </div>
          </div>

          <ScrollArea className="min-h-0 flex-1 rounded-md border">
            {dag ? (
              <div className="space-y-4 p-4">
                <div className="text-sm font-medium">{dag.goal}</div>
                {dag.layers.map((layer, idx) => (
                  <div key={idx} className="space-y-2">
                    <div className="text-muted-foreground text-xs font-semibold">
                      {t.dag.layerLabel} {idx + 1}
                    </div>
                    <div className="grid gap-2 md:grid-cols-2">
                      {layer.map((nodeId) => {
                        const node = dag.nodes.find((n) => n.id === nodeId);
                        if (!node) return null;
                        return (
                          <div
                            key={node.id}
                            className="bg-card space-y-2 rounded-md border p-3"
                          >
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-mono text-xs">
                                {node.id}
                              </span>
                              <Badge
                                variant={STATUS_BADGE_VARIANT[node.status]}
                              >
                                {statusLabel(t, node.status)}
                              </Badge>
                              <Badge variant="outline">
                                {t.dag.nodeAgentType}: {node.agent_type}
                              </Badge>
                            </div>
                            <p className="text-sm">{node.description}</p>
                            {node.dependencies.length > 0 && (
                              <div className="text-muted-foreground text-xs">
                                {t.dag.nodeDeps}:{" "}
                                {node.dependencies.join(", ")}
                              </div>
                            )}
                            {node.result && (
                              <pre className="bg-muted/40 max-h-32 overflow-auto rounded p-2 text-xs whitespace-pre-wrap">
                                {node.result}
                              </pre>
                            )}
                            {node.error && (
                              <pre className="bg-destructive/10 text-destructive max-h-32 overflow-auto rounded p-2 text-xs whitespace-pre-wrap">
                                {node.error}
                              </pre>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-muted-foreground p-8 text-center text-sm">
                {t.dag.emptyHint}
              </div>
            )}
          </ScrollArea>
        </DialogContent>
      </Dialog>
    </>
  );
}
