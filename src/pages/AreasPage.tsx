import { useContext, useEffect, useRef, useState, type FormEvent } from "react";
import { useAuth } from "../context/AuthContext";
import { UnsavedChangesContext } from "../context/UnsavedChangesContext";
import { ApiError } from "../services/api";
import { diningService } from "../services/diningService";
import type { DiningTable, DiningZone } from "../types/dining";
import "../styles/Areas.css";

type Editor =
  | { kind: "zone"; original: DiningZone | null; name: string }
  | {
      kind: "table";
      original: DiningTable | null;
      name: string;
      zoneId: string;
      capacity: string;
      isActive: boolean;
    };

type Deletion = { kind: "mesa"; item: DiningTable } | { kind: "zona"; item: DiningZone };

const collator = new Intl.Collator("es-MX", { numeric: true, sensitivity: "base" });
const byName = (a: { name: string }, b: { name: string }) => collator.compare(a.name, b.name);

export function AreasPage() {
  const { token } = useAuth();
  const navigationGuard = useContext(UnsavedChangesContext);
  const reportChanges = navigationGuard?.report;
  const [zones, setZones] = useState<DiningZone[]>([]);
  const [selectedZoneId, setSelectedZoneId] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [reload, setReload] = useState(0);
  const [editor, setEditor] = useState<Editor | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [notice, setNotice] = useState("");
  const [deletion, setDeletion] = useState<Deletion | null>(null);
  const deleteDialog = useRef<HTMLDialogElement>(null);
  const pageHeading = useRef<HTMLHeadingElement>(null);
  const tableListHeading = useRef<HTMLHeadingElement>(null);
  const zone = zones.find((item) => item.id === selectedZoneId) ?? zones[0];
  const hasChanges = editor !== null && (editor.kind === "zone"
    ? editor.name.trim() !== (editor.original?.name ?? "")
    : editor.name.trim() !== (editor.original?.name ?? "")
      || editor.zoneId !== (editor.original?.zone_id ?? zone?.id)
      || editor.capacity !== String(editor.original?.capacity ?? "")
      || editor.isActive !== (editor.original?.is_active ?? true));

  useEffect(() => {
    if (!token) return;
    let current = true;
    setIsLoading(true);
    setLoadError("");
    diningService.listZones(token).then(
      (result) => { if (current) setZones(result.sort(byName)); },
      (error: Error) => { if (current) setLoadError(error.message); },
    ).finally(() => { if (current) setIsLoading(false); });
    return () => { current = false; };
  }, [token, reload]);

  useEffect(() => {
    reportChanges?.(hasChanges);
    return () => reportChanges?.(false);
  }, [hasChanges, reportChanges]);

  useEffect(() => {
    if (deletion) deleteDialog.current?.showModal();
  }, [deletion]);

  function openEditor(next: Editor) {
    setSaveError("");
    setNotice("");
    setEditor(next);
  }

  function editTable(original: DiningTable | null) {
    if (!zone) return;
    openEditor({
      kind: "table", original, name: original?.name ?? "",
      zoneId: original?.zone_id ?? zone.id,
      capacity: String(original?.capacity ?? ""),
      isActive: original?.is_active ?? true,
    });
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token || !editor || isSaving) return;
    const name = editor.name.trim();
    if (!name) {
      setSaveError(editor.kind === "zone" ? "Escribe el nombre de la zona." : "Escribe el número o nombre de la mesa.");
      event.currentTarget.querySelector<HTMLInputElement>('input[name="name"]')?.focus();
      return;
    }

    setIsSaving(true);
    setSaveError("");
    try {
      if (editor.kind === "zone") {
        if (editor.original) {
          const renamed = await diningService.renameZone(token, editor.original.id, name);
          setZones((current) => current.map((item) => item.id === renamed.id ? { ...item, name: renamed.name } : item).sort(byName));
          setSelectedZoneId(renamed.id);
          setNotice(`Zona renombrada a «${renamed.name}».`);
        } else {
          const created = await diningService.createZone(token, name);
          setZones((current) => [...current, created].sort(byName));
          setSelectedZoneId(created.id);
          setNotice(`Zona «${created.name}» creada.`);
        }
      } else {
        const { original, zoneId, isActive } = editor;
        const capacity = Number(editor.capacity);
        const table = original
          ? await diningService.updateTable(token, original.id, {
              ...(name !== original.name && { name }),
              ...(zoneId !== original.zone_id && { zone_id: zoneId }),
              ...(capacity !== original.capacity && { capacity }),
              ...(isActive !== original.is_active && { is_active: isActive }),
            })
          : await diningService.createTable(token, { zone_id: zoneId, name, capacity });
        setZones((current) => current.map((item) => {
          const tables = item.tables.filter((existing) => existing.id !== table.id);
          if (item.id === table.zone_id) tables.push(table);
          return { ...item, tables };
        }));
        setSelectedZoneId(table.zone_id);
        setNotice(original ? `Mesa «${table.name}» actualizada.` : `Mesa «${table.name}» creada.`);
      }
      setEditor(null);
    } catch (error) {
      setSaveError(error instanceof Error ? error.message : "No se pudo guardar. Intenta de nuevo.");
    } finally {
      setIsSaving(false);
    }
  }

  function confirmZoneDeletion(zone: DiningZone) {
    setNotice("");
    setSaveError("");
    if (zone.tables.length) {
      setSaveError("Mueve o elimina las mesas de esta zona antes de eliminarla.");
      return;
    }
    setDeletion({ kind: "zona", item: zone });
  }

  async function deleteItem({ kind, item }: Deletion) {
    if (!token || isSaving) return;
    setIsSaving(true);
    setSaveError("");
    setNotice(`Eliminando ${kind} «${item.name}»…`);
    try {
      if (kind === "zona") {
        await diningService.deleteZone(token, item.id);
        setZones((current) => current.filter((existing) => existing.id !== item.id));
        setSelectedZoneId("");
      } else {
        await diningService.deleteTable(token, item.id);
        setZones((current) => current.map((existing) => existing.id === item.zone_id
          ? { ...existing, tables: existing.tables.filter((table) => table.id !== item.id) }
          : existing));
      }
      setNotice(`${kind === "mesa" ? "Mesa" : "Zona"} «${item.name}» eliminada.`);
      if (document.activeElement === document.body) {
        (kind === "mesa" ? tableListHeading.current : pageHeading.current)?.focus();
      }
    } catch (error) {
      setNotice("");
      setSaveError(error instanceof Error ? error.message : `No se pudo eliminar la ${kind}. Intenta de nuevo.`);
      if (kind === "zona" && error instanceof ApiError && error.status === 409) setReload((value) => value + 1);
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <section className="areas-page" aria-labelledby="areas-title">
      <header className="module-heading">
        <h1 id="areas-title" ref={pageHeading} tabIndex={-1}>Zonas y mesas</h1>
        <p>Organiza las zonas del restaurante y configura sus mesas.</p>
      </header>

      {isLoading ? <p role="status">Cargando zonas y mesas…</p> : loadError ? (
        <div className="areas-panel">
          <p className="areas-error" role="alert">{loadError}</p>
          <button type="button" onClick={() => setReload((value) => value + 1)}>Reintentar</button>
        </div>
      ) : (
        <div className="areas-panel">
          <div className="areas-toolbar">
            {zone && (
              <label>
                Zona
                <select value={zone.id} onChange={(event) => {
                  setSelectedZoneId(event.target.value);
                  setNotice("");
                  setSaveError("");
                }} disabled={editor !== null || isSaving}>
                  {zones.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                </select>
              </label>
            )}
            {!editor && <div className="areas-actions">
              {zone && <button type="button" disabled={isSaving} onClick={() => openEditor({ kind: "zone", original: zone, name: zone.name })}>Renombrar zona</button>}
              {zone && <button type="button" disabled={isSaving} className="areas-danger" onClick={() => confirmZoneDeletion(zone)}>Eliminar zona</button>}
              <button type="button" disabled={isSaving} className={!zone ? "areas-primary" : undefined} onClick={() => openEditor({ kind: "zone", original: null, name: "" })}>Nueva zona</button>
              {zone && <button type="button" disabled={isSaving} className="areas-primary" onClick={() => editTable(null)}>Nueva mesa</button>}
            </div>}
          </div>

          <p className="areas-notice" role="status">{notice}</p>
          {!editor && <p className="areas-error" role="alert">{saveError}</p>}
          {editor && (
            <form className="areas-editor" aria-labelledby="areas-editor-heading" onSubmit={(event) => void save(event)}>
              <h2 id="areas-editor-heading">{editor.kind === "zone"
                ? (editor.original ? "Renombrar zona" : "Nueva zona")
                : (editor.original ? "Editar mesa" : "Nueva mesa")}</h2>
              <fieldset disabled={isSaving}>
                <label>
                  {editor.kind === "zone" ? "Nombre de la zona" : "Número o nombre de la mesa"}
                  <input autoFocus name="name" value={editor.name} onChange={(event) => {
                    setEditor({ ...editor, name: event.target.value });
                    if (editor.kind === "zone") setSaveError("");
                  }} required maxLength={80} />
                </label>
                {editor.kind === "table" && <>
                  <label>
                    Zona de la mesa
                    <select name="zone_id" value={editor.zoneId} onChange={(event) => setEditor({ ...editor, zoneId: event.target.value })}>
                      {zones.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                    </select>
                  </label>
                  <label>
                    Capacidad
                    <input name="capacity" type="number" min={1} max={99} step={1} required value={editor.capacity} onChange={(event) => setEditor({ ...editor, capacity: event.target.value })} />
                  </label>
                  {editor.original && <label className="areas-checkbox">
                    <input name="is_active" type="checkbox" checked={editor.isActive} onChange={(event) => setEditor({ ...editor, isActive: event.target.checked })} />
                    Mesa activa
                  </label>}
                </>}
                <p className="areas-error" role="alert">{saveError}</p>
                <div className="areas-actions">
                  <button type="button" onClick={() => {
                    if (navigationGuard?.confirmDiscard() !== false) setEditor(null);
                  }}>Cancelar</button>
                  <button type="submit" className="areas-primary">{isSaving ? "Guardando…" : "Guardar"}</button>
                </div>
              </fieldset>
            </form>
          )}

          {zone ? (
            <section aria-labelledby="area-table-list">
              <h2 id="area-table-list" ref={tableListHeading} tabIndex={-1}>Mesas de {zone.name}</h2>
              {zone.tables.length ? (
                <ul className="areas-list">
                  {[...zone.tables].sort(byName).map((table) => (
                    <li key={table.id} className="areas-row">
                      <div>
                        <strong>{table.name}</strong>
                        <span className="areas-muted">{table.capacity} {table.capacity === 1 ? "persona" : "personas"} · {table.is_active ? "Activa" : "Desactivada"}</span>
                      </div>
                      {!editor && <div className="areas-actions">
                        <button type="button" disabled={isSaving} aria-label={`Editar mesa ${table.name}`} onClick={() => editTable(table)}>Editar</button>
                        <button type="button" disabled={isSaving} className="areas-danger" aria-label={`Eliminar mesa ${table.name}`} onClick={() => setDeletion({ kind: "mesa", item: table })}>Eliminar</button>
                      </div>}
                    </li>
                  ))}
                </ul>
              ) : <p className="areas-muted">Esta zona todavía no tiene mesas.</p>}
            </section>
          ) : <p className="areas-muted">Crea una zona para registrar sus mesas.</p>}
        </div>
      )}

      <dialog
        ref={deleteDialog}
        className="areas-delete-dialog"
        aria-labelledby="areas-delete-title"
        aria-describedby="areas-delete-description"
        onClose={(event) => {
          const dialog = event.currentTarget;
          const confirmed = dialog.returnValue === "delete";
          dialog.returnValue = "";
          setDeletion(null);
          if (confirmed && deletion) void deleteItem(deletion);
        }}
      >
        <h2 id="areas-delete-title">¿Eliminar la {deletion?.kind} «{deletion?.item.name}»?</h2>
        <p id="areas-delete-description">{deletion?.kind === "zona"
          ? "La zona se quitará de la configuración. Se conservará el historial de las mesas eliminadas."
          : `Se quitará de ${zone?.name} y de Salón. Su historial se conservará.`}</p>
        <form method="dialog" className="areas-actions">
          <button type="submit" value="cancel" autoFocus>Cancelar</button>
          <button type="submit" value="delete" className="areas-danger">Eliminar {deletion?.kind}</button>
        </form>
      </dialog>
    </section>
  );
}
