"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { GripVertical, Loader2, Save } from "lucide-react";
import {
  getStoredUserId,
  listOutreach,
  OutreachItem,
  OutreachStage,
  updateOutreach,
} from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useToast } from "@/components/ui/toast";
import { cn } from "@/lib/utils";

const STAGES: OutreachStage[] = ["Drafted", "Sent", "Replied", "Follow-up"];

export default function TrackerPage() {
  const { toast } = useToast();
  const [items, setItems] = useState<OutreachItem[]>([]);
  const [notesDraft, setNotesDraft] = useState<Record<number, string>>({});
  const [loading, setLoading] = useState(true);
  const [savingId, setSavingId] = useState<number | null>(null);
  const [draggedId, setDraggedId] = useState<number | null>(null);
  const [dragOverStage, setDragOverStage] = useState<OutreachStage | null>(null);

  useEffect(() => {
    const userId = getStoredUserId();
    listOutreach(userId)
      .then((rows) => {
        setItems(rows);
        const map: Record<number, string> = {};
        rows.forEach((r) => {
          map[r.id] = r.notes || "";
        });
        setNotesDraft(map);
      })
      .catch((err) => {
        toast({
          title: "Could not load tracker",
          description: err instanceof Error ? err.message : undefined,
          kind: "error",
        });
      })
      .finally(() => setLoading(false));
  }, [toast]);

  async function moveStage(item: OutreachItem, nextStage: OutreachStage) {
    if (item.stage === nextStage) return;
    const prevItems = items;
    setItems((curr) =>
      curr.map((row) => (row.id === item.id ? { ...row, stage: nextStage } : row))
    );
    setSavingId(item.id);
    try {
      const updated = await updateOutreach(item.id, nextStage, notesDraft[item.id] ?? item.notes);
      setItems((curr) => curr.map((row) => (row.id === item.id ? updated : row)));
      toast({ title: `Moved to ${nextStage}`, kind: "success" });
    } catch (err) {
      setItems(prevItems);
      toast({
        title: "Failed to update stage",
        description: err instanceof Error ? err.message : undefined,
        kind: "error",
      });
    } finally {
      setSavingId(null);
    }
  }

  async function saveNotes(item: OutreachItem) {
    setSavingId(item.id);
    try {
      const updated = await updateOutreach(item.id, item.stage, notesDraft[item.id] ?? "");
      setItems((curr) => curr.map((row) => (row.id === item.id ? updated : row)));
      toast({ title: "Note saved", kind: "success" });
    } catch (err) {
      toast({
        title: "Failed to save note",
        description: err instanceof Error ? err.message : undefined,
        kind: "error",
      });
    } finally {
      setSavingId(null);
    }
  }

  function handleDrop(stage: OutreachStage) {
    setDragOverStage(null);
    if (draggedId === null) return;
    const item = items.find((i) => i.id === draggedId);
    setDraggedId(null);
    if (item) {
      moveStage(item, stage);
    }
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-9 w-48" />
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          {STAGES.map((st) => (
            <Skeleton key={st} className="h-96 rounded-xl" />
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[28px] font-semibold leading-tight tracking-tight">Tracker</h1>
          <p className="mt-1 text-[15px] text-[#6B6B66] dark:text-[#9A9A92]">
            Drag cards across stages or add notes on what happened next.
          </p>
        </div>
        <Link href="/matches">
          <Button variant="outline">Find more founders</Button>
        </Link>
      </div>

      {items.length === 0 ? (
        <Card className="p-12 text-center">
          <p className="text-[15px] font-medium">No outreach cards yet</p>
          <p className="mt-1 text-[13px] text-[#6B6B66] dark:text-[#9A9A92]">
            Draft an email from Matches to start tracking.
          </p>
          <Link href="/matches" className="mt-4 inline-block">
            <Button>Go to Matches</Button>
          </Link>
        </Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          {STAGES.map((stage) => {
            const colItems = items.filter((i) => i.stage === stage);
            const isOver = dragOverStage === stage;
            return (
              <section
                key={stage}
                aria-label={`${stage} column`}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragOverStage(stage);
                }}
                onDragLeave={() => setDragOverStage(null)}
                onDrop={() => handleDrop(stage)}
                className={cn(
                  "flex min-h-[380px] flex-col rounded-xl border bg-[#F4F3EF]/70 p-3 transition-colors dark:bg-[#131311]",
                  isOver
                    ? "border-[#2A6F68] bg-[#2A6F68]/[0.05]"
                    : "border-[#E8E7E3] dark:border-[#242421]"
                )}
              >
                <div className="mb-3 flex items-center justify-between px-1">
                  <span className="text-[13px] font-semibold">{stage}</span>
                  <span className="font-mono text-[12px] text-[#6B6B66] dark:text-[#9A9A92]">
                    {colItems.length}
                  </span>
                </div>

                <div className="flex flex-1 flex-col gap-2.5">
                  {colItems.length === 0 ? (
                    <div className="flex flex-1 items-center justify-center rounded-lg border border-dashed border-[#DFDED9] p-4 text-center text-[13px] text-[#9A9A92] dark:border-[#2A2A27]">
                      Drop here
                    </div>
                  ) : (
                    colItems.map((item) => (
                      <div
                        key={item.id}
                        draggable
                        onDragStart={() => setDraggedId(item.id)}
                        onDragEnd={() => {
                          setDraggedId(null);
                          setDragOverStage(null);
                        }}
                        className={cn(
                          "cursor-grab rounded-xl border border-[#E8E7E3] bg-white p-3.5 transition-colors hover:border-[#D3D2CC] active:cursor-grabbing dark:border-[#272724] dark:bg-[#161614] dark:hover:border-[#363632]",
                          draggedId === item.id && "opacity-50"
                        )}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <Link
                              href={`/founder/${item.founder_id}`}
                              className="block truncate text-[14px] font-medium hover:text-[#2A6F68] dark:hover:text-[#4BA39A]"
                            >
                              {item.founder_name}
                            </Link>
                            <p className="truncate text-[12px] text-[#6B6B66] dark:text-[#9A9A92]">
                              {item.startup_name}
                            </p>
                          </div>
                          <GripVertical className="h-4 w-4 shrink-0 text-[#B8B7B0] dark:text-[#4A4A45]" />
                        </div>

                        <Link
                          href={`/compose/${item.email_id}`}
                          className="mt-2 block truncate text-[13px] text-[#6B6B66] hover:text-[#1A1A18] hover:underline dark:text-[#9A9A92] dark:hover:text-[#F2F2EE]"
                        >
                          {item.subject}
                        </Link>

                        <div className="mt-3 space-y-2 border-t border-[#E8E7E3] pt-2.5 dark:border-[#272724]">
                          <label className="block">
                            <span className="sr-only">Move stage for {item.founder_name}</span>
                            <select
                              value={item.stage}
                              disabled={savingId === item.id}
                              onChange={(e) => moveStage(item, e.target.value as OutreachStage)}
                              className="h-7 w-full rounded-md border border-[#E2E1DC] bg-[#FAFAF8] px-2 text-[12px] text-[#1A1A18] focus:border-[#2A6F68] focus:outline-none dark:border-[#2A2A27] dark:bg-[#111110] dark:text-[#F2F2EE]"
                            >
                              {STAGES.map((st) => (
                                <option key={st} value={st}>
                                  {st}
                                </option>
                              ))}
                            </select>
                          </label>

                          <div className="flex gap-1.5">
                            <Input
                              value={notesDraft[item.id] ?? ""}
                              onChange={(e) =>
                                setNotesDraft({ ...notesDraft, [item.id]: e.target.value })
                              }
                              placeholder="Notes..."
                              aria-label={`Notes for ${item.founder_name}`}
                              className="h-7 px-2 text-[12px]"
                            />
                            <Button
                              size="icon"
                              variant="outline"
                              disabled={savingId === item.id}
                              onClick={() => saveNotes(item)}
                              aria-label={`Save note for ${item.founder_name}`}
                              className="h-7 w-7 shrink-0"
                            >
                              {savingId === item.id ? (
                                <Loader2 className="h-3 w-3 animate-spin" />
                              ) : (
                                <Save className="h-3 w-3" />
                              )}
                            </Button>
                          </div>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}
