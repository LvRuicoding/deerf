"use client";

import { PencilIcon, PlusIcon, Trash2Icon } from "lucide-react";
import { useId, useMemo, useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { useI18n } from "@/core/i18n/hooks";
import {
  useDeleteInputRule,
  useDeleteOutputRule,
  useUpdatePreferences,
  useUpsertInputRule,
  useUpsertOutputRule,
  useUserConfig,
  type FilterRule,
  type FilterRuleAction,
  type OutputRule,
  type OutputRuleAction,
  type UserPreferences,
} from "@/core/user-config";

import { SettingsSection } from "./settings-section";

type RuleKind = "input" | "output";

interface RuleDraft {
  kind: RuleKind;
  id: string;
  name: string;
  description: string;
  action: string;
  priority: number;
  enabled: boolean;
}

function makeId() {
  const random = Math.random().toString(36).slice(2, 10);
  return `rule_${Date.now().toString(36)}_${random}`;
}

function emptyDraft(kind: RuleKind): RuleDraft {
  return {
    kind,
    id: makeId(),
    name: "",
    description: "",
    action: kind === "input" ? "reject" : "rewrite",
    priority: 0,
    enabled: true,
  };
}

export function RulesSettingsPage() {
  const { t } = useI18n();
  const { config, isLoading } = useUserConfig();
  const updatePrefs = useUpdatePreferences();
  const upsertInput = useUpsertInputRule();
  const deleteInput = useDeleteInputRule();
  const upsertOutput = useUpsertOutputRule();
  const deleteOutput = useDeleteOutputRule();

  const [editing, setEditing] = useState<RuleDraft | null>(null);

  const inputRules = useMemo(
    () => config?.input_filter_rules ?? [],
    [config?.input_filter_rules],
  );
  const outputRules = useMemo(
    () => config?.output_filter_rules ?? [],
    [config?.output_filter_rules],
  );
  const prefs = config?.preferences;

  const handlePrefChange = async (next: Partial<UserPreferences>) => {
    if (!prefs) return;
    try {
      await updatePrefs.mutateAsync({ ...prefs, ...next });
    } catch (e) {
      toast.error(String(e instanceof Error ? e.message : e));
    }
  };

  const handleSaveRule = async () => {
    if (!editing) return;
    if (!editing.name.trim() || !editing.description.trim()) {
      toast.error(`${t.settings.rules.ruleName} & ${t.settings.rules.ruleDescription}`);
      return;
    }
    try {
      if (editing.kind === "input") {
        await upsertInput.mutateAsync({
          id: editing.id,
          name: editing.name.trim(),
          description: editing.description.trim(),
          action: editing.action as FilterRuleAction,
          priority: editing.priority,
          enabled: editing.enabled,
        });
      } else {
        await upsertOutput.mutateAsync({
          id: editing.id,
          name: editing.name.trim(),
          description: editing.description.trim(),
          action: editing.action as OutputRuleAction,
          priority: editing.priority,
          enabled: editing.enabled,
        });
      }
      setEditing(null);
    } catch (e) {
      toast.error(String(e instanceof Error ? e.message : e));
    }
  };

  const handleDeleteRule = async (kind: RuleKind, ruleId: string) => {
    try {
      if (kind === "input") await deleteInput.mutateAsync(ruleId);
      else await deleteOutput.mutateAsync(ruleId);
    } catch (e) {
      toast.error(String(e instanceof Error ? e.message : e));
    }
  };

  if (isLoading) {
    return <div className="text-muted-foreground text-sm">Loading…</div>;
  }

  return (
    <div className="space-y-8">
      <SettingsSection
        title={t.settings.rules.title}
        description={t.settings.rules.description}
      >
        <div />
      </SettingsSection>

      <SettingsSection title={t.settings.rules.preferences.title}>
        <div className="space-y-5">
          <PrefRow
            label={t.settings.rules.preferences.graphragEnabled}
            hint={t.settings.rules.preferences.graphragEnabledHint}
            checked={!!prefs?.graphrag_enabled}
            onChange={(v) => handlePrefChange({ graphrag_enabled: v })}
          />
          <PrefRow
            label={t.settings.rules.preferences.dagAutoApprove}
            hint={t.settings.rules.preferences.dagAutoApproveHint}
            checked={!!prefs?.dag_auto_approve}
            onChange={(v) => handlePrefChange({ dag_auto_approve: v })}
          />
          <div className="flex items-center justify-between gap-4">
            <div className="space-y-0.5">
              <div className="text-sm font-medium">
                {t.settings.rules.preferences.maxConcurrent}
              </div>
              <div className="text-muted-foreground text-xs">
                {t.settings.rules.preferences.maxConcurrentHint}
              </div>
            </div>
            <Input
              type="number"
              min={1}
              max={10}
              className="w-24"
              value={prefs?.max_concurrent_tasks ?? 3}
              onChange={(e) =>
                handlePrefChange({
                  max_concurrent_tasks: Math.max(
                    1,
                    Math.min(10, Number(e.target.value) || 1),
                  ),
                })
              }
            />
          </div>
          <div className="flex items-center justify-between gap-4">
            <div className="text-sm font-medium">
              {t.settings.rules.preferences.verbosity}
            </div>
            <Select
              value={prefs?.verbosity ?? "normal"}
              onValueChange={(v) =>
                handlePrefChange({
                  verbosity: v as UserPreferences["verbosity"],
                })
              }
            >
              <SelectTrigger className="w-40">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="concise">
                  {t.settings.rules.preferences.verbosityConcise}
                </SelectItem>
                <SelectItem value="normal">
                  {t.settings.rules.preferences.verbosityNormal}
                </SelectItem>
                <SelectItem value="detailed">
                  {t.settings.rules.preferences.verbosityDetailed}
                </SelectItem>
              </SelectContent>
            </Select>
          </div>
        </div>
      </SettingsSection>

      <RuleList
        kind="input"
        rules={inputRules}
        onEdit={(rule) =>
          setEditing({
            kind: "input",
            id: rule.id,
            name: rule.name,
            description: rule.description,
            action: rule.action,
            priority: rule.priority,
            enabled: rule.enabled,
          })
        }
        onDelete={(id) => handleDeleteRule("input", id)}
        onAdd={() => setEditing(emptyDraft("input"))}
      />

      <RuleList
        kind="output"
        rules={outputRules}
        onEdit={(rule) =>
          setEditing({
            kind: "output",
            id: rule.id,
            name: rule.name,
            description: rule.description,
            action: rule.action,
            priority: rule.priority,
            enabled: rule.enabled,
          })
        }
        onDelete={(id) => handleDeleteRule("output", id)}
        onAdd={() => setEditing(emptyDraft("output"))}
      />

      <RuleEditor
        draft={editing}
        onChange={setEditing}
        onSave={handleSaveRule}
        onCancel={() => setEditing(null)}
      />
    </div>
  );
}

function PrefRow({
  label,
  hint,
  checked,
  onChange,
}: {
  label: string;
  hint: string;
  checked: boolean;
  onChange: (v: boolean) => void;
}) {
  const id = useId();
  return (
    <div className="flex items-start justify-between gap-4">
      <div className="space-y-0.5">
        <label htmlFor={id} className="text-sm font-medium">
          {label}
        </label>
        <div className="text-muted-foreground text-xs">{hint}</div>
      </div>
      <Switch id={id} checked={checked} onCheckedChange={onChange} />
    </div>
  );
}

function RuleList({
  kind,
  rules,
  onEdit,
  onDelete,
  onAdd,
}: {
  kind: RuleKind;
  rules: FilterRule[] | OutputRule[];
  onEdit: (rule: FilterRule | OutputRule) => void;
  onDelete: (id: string) => void;
  onAdd: () => void;
}) {
  const { t } = useI18n();
  const headings = kind === "input" ? t.settings.rules.input : t.settings.rules.output;
  return (
    <SettingsSection title={headings.title} description={headings.description}>
      <div className="space-y-3">
        {rules.length === 0 && (
          <div className="text-muted-foreground rounded-md border border-dashed p-4 text-center text-sm">
            {headings.empty}
          </div>
        )}
        {rules.map((rule) => (
          <div
            key={rule.id}
            className="bg-card flex items-start justify-between gap-3 rounded-md border p-3"
          >
            <div className="min-w-0 flex-1 space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium">{rule.name}</span>
                <Badge variant="secondary">{rule.action}</Badge>
                <Badge variant="outline">P{rule.priority}</Badge>
                {!rule.enabled && (
                  <Badge variant="destructive">disabled</Badge>
                )}
              </div>
              <p className="text-muted-foreground text-sm">{rule.description}</p>
            </div>
            <div className="flex gap-1">
              <Button
                variant="ghost"
                size="icon"
                onClick={() => onEdit(rule)}
                aria-label={t.settings.rules.editRule}
              >
                <PencilIcon className="size-4" />
              </Button>
              <Button
                variant="ghost"
                size="icon"
                onClick={() => onDelete(rule.id)}
                aria-label={t.settings.rules.deleteRule}
              >
                <Trash2Icon className="size-4" />
              </Button>
            </div>
          </div>
        ))}
        <Button onClick={onAdd} variant="outline" size="sm">
          <PlusIcon className="size-4" />
          {t.settings.rules.addRule}
        </Button>
      </div>
    </SettingsSection>
  );
}

function RuleEditor({
  draft,
  onChange,
  onSave,
  onCancel,
}: {
  draft: RuleDraft | null;
  onChange: (draft: RuleDraft | null) => void;
  onSave: () => void;
  onCancel: () => void;
}) {
  const { t } = useI18n();
  if (!draft) return null;

  const actions =
    draft.kind === "input"
      ? [
          { v: "reject", label: t.settings.rules.actionReject },
          { v: "rewrite", label: t.settings.rules.actionRewrite },
          { v: "flag", label: t.settings.rules.actionFlag },
        ]
      : [
          { v: "rewrite", label: t.settings.rules.actionRewrite },
          { v: "redact", label: t.settings.rules.actionRedact },
          { v: "flag", label: t.settings.rules.actionFlag },
          { v: "block", label: t.settings.rules.actionBlock },
        ];

  return (
    <Dialog open onOpenChange={(open) => !open && onCancel()}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>
            {draft.kind === "input"
              ? t.settings.rules.input.title
              : t.settings.rules.output.title}
          </DialogTitle>
        </DialogHeader>
        <div className="space-y-4">
          <div>
            <label className="text-sm font-medium">
              {t.settings.rules.ruleName}
            </label>
            <Input
              value={draft.name}
              onChange={(e) => onChange({ ...draft, name: e.target.value })}
            />
          </div>
          <div>
            <label className="text-sm font-medium">
              {t.settings.rules.ruleDescription}
            </label>
            <Textarea
              value={draft.description}
              rows={3}
              onChange={(e) =>
                onChange({ ...draft, description: e.target.value })
              }
            />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="text-sm font-medium">
                {t.settings.rules.ruleAction}
              </label>
              <Select
                value={draft.action}
                onValueChange={(v) => onChange({ ...draft, action: v })}
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {actions.map((a) => (
                    <SelectItem key={a.v} value={a.v}>
                      {a.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <label className="text-sm font-medium">
                {t.settings.rules.rulePriority}
              </label>
              <Input
                type="number"
                value={draft.priority}
                onChange={(e) =>
                  onChange({ ...draft, priority: Number(e.target.value) || 0 })
                }
              />
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Switch
              checked={draft.enabled}
              onCheckedChange={(v) => onChange({ ...draft, enabled: v })}
            />
            <span className="text-sm">{t.settings.rules.ruleEnabled}</span>
          </div>
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={onCancel}>
            {t.settings.rules.cancelEdit}
          </Button>
          <Button onClick={onSave}>{t.settings.rules.saveRule}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
