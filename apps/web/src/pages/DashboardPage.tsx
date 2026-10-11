import { DndContext, KeyboardSensor, PointerSensor, closestCenter, useSensor, useSensors, type DragEndEvent } from "@dnd-kit/core";
import { SortableContext, arrayMove, rectSortingStrategy, sortableKeyboardCoordinates, useSortable } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { GripVertical, Maximize2, MoveVertical, Pencil, Plus, Trash2, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { NEEDS_METRIC, WidgetCard, WIDGET_KINDS, widgetTitle } from "../components/Widget";
import { GoalSelect } from "../components/reports/GoalWidget";
import { Button, Card, Empty, ErrorBox, PageHeader, Segmented, Select, Spinner, Input } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { GROUP_ORDER } from "../lib/catalog";
import { cycleHeight, cycleWidth, heightClass, widthClass } from "../lib/layout";
import { RANGES, type RangeKey } from "../lib/range";
import { FormScore } from "../components/insights/FormScore";
import { WeeklyCard } from "../components/insights/WeeklyCard";
import { CoachTile } from "../components/coach/CoachTile";
import { CheckupCard } from "../components/insights/CheckupCard";
import { TodayTiles } from "../components/insights/TodayTiles";
import { TEMPLATES, templateWidgets, type TemplateId } from "../lib/templates";
import { useCatalogMap, useDashboards, useTypesWithData } from "../lib/queries";
import type { Dashboard, Widget } from "../lib/types";

type Draft = (Widget & { _key: string })[];
const withKeys = (ws: Widget[]): Draft => ws.map((w, i) => ({ ...w, _key: w.id ?? `n${i}-${Math.random().toString(36).slice(2, 7)}` }));
const strip = (d: Draft): Widget[] => d.map(({ _key, id: _id, position: _p, ...w }) => { void _key; void _id; void _p; return w; });

export function DashboardPage() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const qc = useQueryClient();
  const list = useDashboards();
  const [activeId, setActiveId] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<Draft>([]);
  const [name, setName] = useState("");
  const [adding, setAdding] = useState(false);
  const [picking, setPicking] = useState(false);
  const [globalRange, setGlobalRange] = useState<"own" | RangeKey>("own");
  const [compare, setCompare] = useState(false);
  const withData = useTypesWithData();

  const active: Dashboard | undefined = useMemo(
    () => list.data?.find((d) => d.id === activeId) ?? list.data?.[0], [list.data, activeId]);

  useEffect(() => { if (!editing && active) { setDraft(withKeys(active.widgets)); setName(active.name); } }, [active, editing]);

  const save = useMutation({
    mutationFn: () => api<Dashboard>(`/dashboards/${active!.id}`, { method: "PUT", body: { name, widgets: strip(draft) } }),
    onSuccess: () => { setEditing(false); void qc.invalidateQueries({ queryKey: ["dashboards"] }); },
  });
  const create = useMutation({
    mutationFn: (tpl: TemplateId) => api<Dashboard>("/dashboards", {
      body: { name: tpl === "empty" ? t("dashboard.newName") : t(`tpl.${tpl}`), widgets: templateWidgets(tpl, new Set((withData.data ?? []).map((x) => x.type))) } }),
    onSuccess: (d) => { setActiveId(d.id); void qc.invalidateQueries({ queryKey: ["dashboards"] }).then(() => { setEditing(true); }); },
  });
  const remove = useMutation({
    mutationFn: () => api(`/dashboards/${active!.id}`, { method: "DELETE" }),
    onSuccess: () => { setEditing(false); setActiveId(null); void qc.invalidateQueries({ queryKey: ["dashboards"] }); },
  });

  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }), useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }));
  const onDragEnd = (e: DragEndEvent) => {
    if (!e.over || e.active.id === e.over.id) return;
    setDraft((d) => arrayMove(d, d.findIndex((x) => x._key === e.active.id), d.findIndex((x) => x._key === e.over!.id)));
  };

  if (list.isPending) return <Spinner />;
  if (list.isError) return <ErrorBox error={list.error} />;
  if (!active) return null;
  const widgets = editing ? draft : withKeys(active.widgets);

  return (
    <div>
      <PageHeader
        title={<Greeting name={user?.display_name} />}
        actions={editing ? (
          <>
            <Button variant="secondary" onClick={() => setEditing(false)}>{t("common.cancel")}</Button>
            <Button onClick={() => save.mutate()} disabled={save.isPending}>{t("common.done")}</Button>
          </>
        ) : (
          <Button variant="secondary" onClick={() => setEditing(true)}><Pencil className="size-4" aria-hidden />{t("dashboard.edit")}</Button>
        )}
      />
      <div className="mb-4 flex flex-wrap items-center gap-2" role="tablist" aria-label={t("dashboard.list")}>
        {list.data.map((d) => (
          <button key={d.id} role="tab" aria-selected={d.id === active.id} disabled={editing}
            onClick={() => setActiveId(d.id)}
            className={clsx("min-h-10 rounded-full px-4 text-sm font-semibold", d.id === active.id ? "btn-grad" : "panel hover-bg !rounded-full")}>{d.name}</button>
        ))}
        {!editing && <Button variant="ghost" className="min-h-9" onClick={() => setPicking(true)}><Plus className="size-4" aria-hidden />{t("dashboard.new")}</Button>}
      </div>

      {!editing && (
        <div className="mb-4 space-y-4">
          {active.id === list.data[0]?.id && (
            <div className="grid items-stretch gap-3 lg:grid-cols-2">
              <FormScore className="h-full" />
              <div className="flex min-w-0 flex-col gap-3">
                <WeeklyCard />
                <TodayTiles />
                <CoachTile />
              </div>
            </div>
          )}
          {active.id === list.data[0]?.id && <CheckupCard />}
          <div className="flex flex-wrap items-center gap-3">
            <Segmented label={t("cmp.global")} value={globalRange} onChange={setGlobalRange}
              options={[{ value: "own", label: t("cmp.own") }, ...(["7d", "30d", "90d", "1y"] as RangeKey[]).map((r) => ({ value: r, label: t(`range.${r}`) }))]} />
            <label className="flex min-h-9 items-center gap-2 text-sm"><input type="checkbox" checked={compare} onChange={(e) => setCompare(e.target.checked)} className="size-4 accent-[var(--accent)]" />{t("cmp.vsPrev")}</label>
          </div>
        </div>
      )}

      {editing && (
        <Card className="mb-4 flex flex-wrap items-end gap-3">
          <div className="min-w-48 flex-1"><Input label={t("dashboard.name")} value={name} onChange={(e) => setName(e.target.value)} maxLength={120} /></div>
          <Button variant="secondary" onClick={() => setAdding(true)}><Plus className="size-4" aria-hidden />{t("dashboard.addWidget")}</Button>
          {list.data.length > 1 && <Button variant="danger" onClick={() => { if (confirm(t("dashboard.confirmDelete"))) remove.mutate(); }}><Trash2 className="size-4" aria-hidden />{t("dashboard.delete")}</Button>}
          {save.isError && <ErrorBox error={save.error} />}
        </Card>
      )}

      {widgets.length === 0 ? <Empty>{t("dashboard.empty")}</Empty> : (
        <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={onDragEnd}>
          <SortableContext items={widgets.map((w) => w._key)} strategy={rectSortingStrategy}>
            <div className="grid auto-rows-[minmax(10rem,auto)] gap-3 sm:grid-cols-2 xl:grid-cols-4">
              {widgets.map((w) => (
                <SortableWidget key={w._key} id={w._key} editing={editing} widget={w}
                  timeZone={user?.timezone ?? "Europe/Zurich"} rangeOverride={globalRange === "own" ? null : globalRange} compare={compare && !editing}
                  onChange={(nw) => setDraft((d) => d.map((x) => (x._key === w._key ? { ...nw, _key: w._key } : x)))}
                  onRemove={() => setDraft((d) => d.filter((x) => x._key !== w._key))} />
              ))}
            </div>
          </SortableContext>
        </DndContext>
      )}

      {picking && <TemplateDialog onClose={() => setPicking(false)} onPick={(tpl) => { setPicking(false); create.mutate(tpl); }} />}
      {adding && <AddWidgetDialog onClose={() => setAdding(false)} onAdd={(w) => { setDraft((d) => [...d, ...withKeys([w])]); setAdding(false); }} />}
    </div>
  );
}

function SortableWidget({ id, editing, widget, timeZone, onChange, onRemove, rangeOverride, compare }: {
  id: string; editing: boolean; widget: Widget; timeZone: string; onChange: (w: Widget) => void; onRemove: () => void; rangeOverride: RangeKey | null; compare: boolean;
}) {
  const { t } = useTranslation();
  const { name } = useCatalogMap();
  const s = useSortable({ id, disabled: !editing });
  const style = { transform: CSS.Transform.toString(s.transform), transition: s.transition, opacity: s.isDragging ? 0.6 : 1 };
  return (
    <div ref={s.setNodeRef} style={style} className={clsx("relative", widthClass(widget.width), heightClass(widget.height))}>
      <WidgetCard widget={widget} timeZone={timeZone} rangeOverride={rangeOverride} compare={compare} />
      {editing && (
        <div className="absolute inset-x-2 top-2 flex items-center justify-between gap-1 rounded-md bg-[var(--surface)]/90 p-1 shadow backdrop-blur">
          <button className="flex min-h-9 cursor-grab touch-none items-center gap-1 rounded-lg px-2 text-xs" aria-label={t("dashboard.move", { name: widgetTitle(widget, name) })} {...s.attributes} {...s.listeners}>
            <GripVertical className="size-4" aria-hidden />{t("dashboard.dragHint")}
          </button>
          <div className="flex gap-1">
            <button className="min-h-9 rounded-lg px-2" aria-label={t("dashboard.wider")} title={t("dashboard.wider")} onClick={() => onChange(cycleWidth(widget))}><Maximize2 className="size-4" /></button>
            <button className="min-h-9 rounded-lg px-2" aria-label={t("dashboard.taller")} title={t("dashboard.taller")} onClick={() => onChange(cycleHeight(widget))}><MoveVertical className="size-4" /></button>
            <button className="min-h-9 rounded-lg px-2 text-red-600" aria-label={t("dashboard.remove")} title={t("dashboard.remove")} onClick={onRemove}><X className="size-4" /></button>
          </div>
        </div>
      )}
    </div>
  );
}

function AddWidgetDialog({ onClose, onAdd }: { onClose: () => void; onAdd: (w: Widget) => void }) {
  const { t } = useTranslation();
  const { map, name } = useCatalogMap();
  const withData = useTypesWithData();
  const [kind, setKind] = useState<Widget["kind"]>("trend");
  const [type, setType] = useState("");
  const [range, setRange] = useState<RangeKey>("30d");
  const [goalId, setGoalId] = useState("");
  const options = useMemo(() => {
    const ids = (withData.data ?? []).map((x) => x.type);
    return ids.map((id) => map.get(id)).filter((x): x is NonNullable<typeof x> => !!x)
      .sort((a, b) => GROUP_ORDER.indexOf(a.group) - GROUP_ORDER.indexOf(b.group) || name(a.id).localeCompare(name(b.id)));
  }, [withData.data, map, name]);
  useEffect(() => { if (!type && options[0]) setType(options[0].id); }, [options, type]);
  const spec = map.get(type);
  const stat = kind === "number" ? (spec?.aggregation === "sum" ? "sum" : "latest") : spec?.aggregation === "sum" ? "sum" : "avg";

  return (
    <div role="dialog" aria-modal="true" aria-label={t("dashboard.addWidget")} className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4">
      <Card className="max-h-[90vh] w-full max-w-md space-y-4 overflow-y-auto rounded-b-none sm:rounded-b-2xl">
        <div className="flex items-center justify-between"><h2 className="text-lg font-semibold">{t("dashboard.addWidget")}</h2>
          <button aria-label={t("common.close")} onClick={onClose} className="min-h-11 px-2"><X className="size-5" /></button></div>
        {withData.isPending ? <Spinner /> : options.length === 0 && NEEDS_METRIC(kind) ? <Empty>{t("dashboard.noTypes")}</Empty> : (
          <>
            <div className="-mx-1 overflow-x-auto px-1"><Segmented label={t("dashboard.kind")} value={kind} onChange={setKind}
              options={WIDGET_KINDS.map((k) => ({ value: k, label: t(`widget.kind.${k}`) }))} /></div>
            {NEEDS_METRIC(kind) && <Select label={t("dashboard.metric")} value={type} onChange={(e) => setType(e.target.value)}>
              {options.map((o) => <option key={o.id} value={o.id}>{name(o.id)}</option>)}
            </Select>}
            {kind === "goal" && <GoalSelect value={goalId} onChange={setGoalId} />}
            {NEEDS_METRIC(kind) && (kind !== "number" || stat !== "latest") ? (
              <Select label={t("dashboard.range")} value={range} onChange={(e) => setRange(e.target.value as RangeKey)}>
                {RANGES.map((r) => <option key={r} value={r}>{t(`range.${r}`)}</option>)}
              </Select>
            ) : null}
            <Button className="w-full" disabled={(NEEDS_METRIC(kind) && !type) || (kind === "goal" && !goalId)} onClick={() => onAdd({ kind, config: NEEDS_METRIC(kind) ? { type, range, stat } : kind === "goal" ? { goal_id: goalId } : {}, width: kind === "number" || kind === "goal" ? 1 : 2, height: 1 })}>{t("dashboard.add")}</Button>
          </>
        )}
      </Card>
    </div>
  );
}

function TemplateDialog({ onClose, onPick }: { onClose: () => void; onPick: (t: TemplateId) => void }) {
  const { t } = useTranslation();
  const tone: Record<TemplateId, string> = { empty: "#8b92a1", fitness: "#3fcf8e", sleep: "#9a8cff", heart: "#ff6b7a" };
  return (
    <div role="dialog" aria-modal="true" aria-label={t("tpl.title")} className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-0 sm:items-center sm:p-4">
      <Card className="max-h-[90vh] w-full max-w-lg space-y-3 overflow-y-auto rounded-b-none sm:rounded-b-lg">
        <div className="flex items-center justify-between"><h2 className="text-lg font-semibold">{t("tpl.title")}</h2>
          <button aria-label={t("common.close")} onClick={onClose} className="min-h-11 px-2"><X className="size-5" /></button></div>
        <p className="muted text-sm">{t("tpl.pick")}</p>
        <ul className="grid gap-2 sm:grid-cols-2">
          {TEMPLATES.map((id) => (
            <li key={id}><button type="button" onClick={() => onPick(id)} className="hover-bg w-full rounded-md border p-3 text-left" style={{ borderColor: "var(--border)", borderTop: `3px solid ${tone[id]}` }}>
              <div className="font-medium">{t(`tpl.${id}`)}</div><div className="muted text-xs">{t(`tpl.${id}Hint`)}</div></button></li>
          ))}
        </ul>
      </Card>
    </div>
  );
}

/** Persönliche Begrüssung nach Tageszeit als Seitentitel; «Dashboard» bleibt für Hilfsmittel erhalten. */
function Greeting({ name }: { name?: string }) {
  const { t } = useTranslation();
  const h = new Date().getHours();
  const key = h < 11 ? "morning" : h < 17 ? "day" : "evening";
  const first = name?.trim().split(/\s+/)[0];
  return <>{t(`dashboard.greeting.${key}`)}{first ? `, ${first}` : ""}.<span className="sr-only"> – {t("nav.dashboard")}</span></>;
}
