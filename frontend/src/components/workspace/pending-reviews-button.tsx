"use client";

import { GavelIcon } from "lucide-react";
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
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar";
import { Textarea } from "@/components/ui/textarea";
import { useI18n } from "@/core/i18n/hooks";
import {
  useCancelReview,
  usePendingReviews,
  useSubmitReview,
  type ReviewRequest,
  type ReviewType,
} from "@/core/reviews";

function reviewTypeLabel(
  t: ReturnType<typeof useI18n>["t"],
  type: ReviewType,
): string {
  switch (type) {
    case "input_filter":
      return t.reviews.typeInputFilter;
    case "dag_plan":
      return t.reviews.typeDagPlan;
    case "dag_layer":
      return t.reviews.typeDagLayer;
    case "output_filter":
      return t.reviews.typeOutputFilter;
    case "graphrag_update":
      return t.reviews.typeGraphragUpdate;
  }
}

export function PendingReviewsButton() {
  const { t } = useI18n();
  const { open: isSidebarOpen } = useSidebar();
  const { reviews } = usePendingReviews();
  const submit = useSubmitReview();
  const cancel = useCancelReview();
  const [open, setOpen] = useState(false);
  const [editingReviewId, setEditingReviewId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState("");
  const count = reviews.length;

  const handle = async (
    id: string,
    action: "approve" | "reject" | "skip",
  ) => {
    try {
      await submit.mutateAsync({ id, action });
    } catch (e) {
      toast.error(String(e instanceof Error ? e.message : e));
    }
  };

  const handleCancel = async (id: string) => {
    try {
      await cancel.mutateAsync(id);
    } catch (e) {
      toast.error(String(e instanceof Error ? e.message : e));
    }
  };

  const beginEdit = (review: ReviewRequest) => {
    setEditingReviewId(review.id);
    setEditDraft(JSON.stringify(review.data ?? {}, null, 2));
  };

  const handleModify = async (id: string) => {
    try {
      const modifications = JSON.parse(editDraft) as Record<string, unknown>;
      await submit.mutateAsync({ id, action: "modify", modifications });
      setEditingReviewId(null);
      setEditDraft("");
    } catch (e) {
      toast.error(
        e instanceof SyntaxError
          ? t.reviews.invalidJson
          : String(e instanceof Error ? e.message : e),
      );
    }
  };

  return (
    <>
      <SidebarMenuItem>
        <SidebarMenuButton
          size="lg"
          tooltip={t.reviews.title}
          onClick={() => setOpen(true)}
        >
          <div className="text-muted-foreground flex w-full items-center gap-2 text-left text-sm">
            <div className="relative">
              <GavelIcon className="size-4" />
              {count > 0 && (
                <span className="bg-destructive absolute -top-1 -right-1 size-2 rounded-full" />
              )}
            </div>
            {isSidebarOpen && (
              <>
                <span>{t.reviews.title}</span>
                {count > 0 && (
                  <Badge variant="destructive" className="ml-auto">
                    {count}
                  </Badge>
                )}
              </>
            )}
          </div>
        </SidebarMenuButton>
      </SidebarMenuItem>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle>{t.reviews.title}</DialogTitle>
            <DialogDescription>{t.reviews.description}</DialogDescription>
          </DialogHeader>
          {count === 0 ? (
            <div className="text-muted-foreground py-8 text-center text-sm">
              {t.reviews.empty}
            </div>
          ) : (
            <ScrollArea className="max-h-[60vh]">
              <ul className="divide-y">
                {reviews.map((review) => (
                  <ReviewItem
                    key={review.id}
                    review={review}
                    label={reviewTypeLabel(t, review.review_type)}
                    onApprove={() => handle(review.id, "approve")}
                    onReject={() => handle(review.id, "reject")}
                    onBeginEdit={() => beginEdit(review)}
                    onModify={() => handleModify(review.id)}
                    onCancel={() => handleCancel(review.id)}
                    editing={editingReviewId === review.id}
                    editDraft={editDraft}
                    onEditDraftChange={setEditDraft}
                    t={t}
                  />
                ))}
              </ul>
            </ScrollArea>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}

function ReviewItem({
  review,
  label,
  onApprove,
  onReject,
  onBeginEdit,
  onModify,
  onCancel,
  editing,
  editDraft,
  onEditDraftChange,
  t,
}: {
  review: ReviewRequest;
  label: string;
  onApprove: () => void;
  onReject: () => void;
  onBeginEdit: () => void;
  onModify: () => void;
  onCancel: () => void;
  editing: boolean;
  editDraft: string;
  onEditDraftChange: (value: string) => void;
  t: ReturnType<typeof useI18n>["t"];
}) {
  const data = review.data ?? {};
  const goal = typeof data.goal === "string" ? data.goal : null;
  const nodes = Array.isArray(data.nodes) ? data.nodes : null;

  return (
    <li className="space-y-2 p-3">
      <div className="flex items-center gap-2">
        <Badge variant="secondary">{label}</Badge>
        <span className="text-muted-foreground truncate text-xs">
          {review.thread_id}
        </span>
      </div>
      <p className="text-sm">{review.description}</p>
      {goal && (
        <div className="bg-muted/50 rounded p-2 text-xs">
          <div className="font-medium">Goal</div>
          <div className="text-muted-foreground">{goal}</div>
          {nodes && (
            <div className="text-muted-foreground mt-1">
              {nodes.length} task(s)
            </div>
          )}
        </div>
      )}
      {editing && (
        <Textarea
          value={editDraft}
          onChange={(event) => onEditDraftChange(event.target.value)}
          rows={10}
          className="font-mono text-xs"
        />
      )}
      <div className="flex gap-2 pt-1">
        <Button size="sm" onClick={onApprove}>
          {t.reviews.approve}
        </Button>
        <Button size="sm" variant="outline" onClick={onReject}>
          {t.reviews.reject}
        </Button>
        {review.review_type === "dag_plan" &&
          (editing ? (
            <Button size="sm" variant="secondary" onClick={onModify}>
              {t.reviews.modify}
            </Button>
          ) : (
            <Button size="sm" variant="outline" onClick={onBeginEdit}>
              {t.reviews.editJson}
            </Button>
          ))}
        <Button size="sm" variant="ghost" onClick={onCancel}>
          {t.reviews.cancel}
        </Button>
      </div>
    </li>
  );
}
