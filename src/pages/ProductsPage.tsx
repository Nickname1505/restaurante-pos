import { useContext, useEffect, useRef, useState, type FormEvent } from "react";
import { useAuth } from "../context/AuthContext";
import { UnsavedChangesContext } from "../context/UnsavedChangesContext";
import { ApiError } from "../services/api";
import { productService, type MenuCategory, type Product } from "../services/productService";
import { formatMoney } from "../utils/money";
import "../styles/Orders.css";

type Editor = { original: Product | null; name: string; categoryId: string; price: string; available: boolean };
type CategoryEditor = { original: MenuCategory | null; name: string };
type Removal = { kind: "producto" | "categoría"; id: string; name: string };

const byName = new Intl.Collator("es-MX", { numeric: true, sensitivity: "base" });
const sortProducts = (a: Product, b: Product) => byName.compare(a.category, b.category) || byName.compare(a.name, b.name);
const sortCategories = (a: MenuCategory, b: MenuCategory) => byName.compare(a.name, b.name);
const categoryInUse = "Mueve sus productos a otra categoría o elimínalos antes de borrar esta categoría.";

function openEditor(product: Product | null, defaultCategoryId: string): Editor {
  return {
    original: product,
    name: product?.name ?? "",
    categoryId: product?.category_id ?? defaultCategoryId,
    price: product ? (product.price_cents / 100).toFixed(2) : "",
    available: product?.is_available ?? true,
  };
}

export function ProductsPage() {
  const { token } = useAuth();
  const guard = useContext(UnsavedChangesContext);
  const reportChanges = guard?.report;
  const [products, setProducts] = useState<Product[] | null>(null);
  const [categories, setCategories] = useState<MenuCategory[]>([]);
  const [editor, setEditor] = useState<Editor | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [saving, setSaving] = useState(false);
  const [loading, setLoading] = useState(true);
  const [reload, setReload] = useState(0);
  const [pendingRemoval, setPendingRemoval] = useState<Removal | null>(null);
  const [categoryEditor, setCategoryEditor] = useState<CategoryEditor | null>(null);
  const [categoryError, setCategoryError] = useState("");
  const [categoryListError, setCategoryListError] = useState("");
  const [categoryInvalid, setCategoryInvalid] = useState(false);
  const categoryDialog = useRef<HTMLDialogElement>(null);
  const removalDialog = useRef<HTMLDialogElement>(null);
  const catalogHeading = useRef<HTMLHeadingElement>(null);
  const categoriesHeading = useRef<HTMLHeadingElement>(null);
  const categoryDialogOpen = categoryEditor !== null;
  const busy = saving || loading;
  const categoryCounts = new Map<string, number>();
  for (const product of products ?? []) {
    categoryCounts.set(product.category_id, (categoryCounts.get(product.category_id) ?? 0) + 1);
  }
  const defaultCategoryId = categories.length === 1 ? categories[0].id : "";
  const original = editor ? openEditor(editor.original, defaultCategoryId) : null;
  const dirty = editor && original && (editor.name !== original.name || editor.categoryId !== original.categoryId
    || editor.price !== original.price || editor.available !== original.available);

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    setLoading(true);
    Promise.all([productService.list(token, controller.signal), productService.listCategories(token, controller.signal)]).then(
      ([items, groups]) => {
        if (controller.signal.aborted) return;
        setProducts(items.sort(sortProducts));
        setCategories(groups.sort(sortCategories));
        const ids = new Set(groups.map((group) => group.id));
        setEditor((current) => current?.categoryId && !ids.has(current.categoryId)
          ? { ...current, categoryId: "" } : current);
      },
      (cause: Error) => { if (!controller.signal.aborted) setError(cause.message); },
    ).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [token, reload]);

  useEffect(() => {
    reportChanges?.(Boolean(dirty));
    return () => reportChanges?.(false);
  }, [dirty, reportChanges]);

  useEffect(() => {
    if (pendingRemoval) removalDialog.current?.showModal();
  }, [pendingRemoval]);

  useEffect(() => {
    if (categoryDialogOpen) categoryDialog.current?.showModal();
  }, [categoryDialogOpen]);

  function edit(product: Product | null) {
    setError("");
    setCategoryListError("");
    setNotice("");
    setCategoryInvalid(false);
    setEditor(openEditor(product, defaultCategoryId));
  }

  function openCategory(original: MenuCategory | null) {
    setCategoryError("");
    setCategoryListError("");
    setNotice("");
    setCategoryEditor({ original, name: original?.name ?? "" });
  }

  async function saveCategory(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token || !categoryEditor || busy) return;
    const { original } = categoryEditor;
    const name = categoryEditor.name.trim();
    if (!name) {
      setCategoryError("Escribe el nombre de la categoría.");
      event.currentTarget.querySelector("input")?.focus();
      return;
    }
    setSaving(true);
    setCategoryError("");
    try {
      const category = await productService.saveCategory(token, name, original?.id);
      setCategories((current) => [...current.filter((item) => item.id !== category.id), category].sort(sortCategories));
      if (original) {
        setProducts((current) => current?.map((item) => item.category_id === category.id
          ? { ...item, category: category.name } : item).sort(sortProducts) ?? null);
        setNotice(`Categoría renombrada a «${category.name}».`);
      } else {
        setEditor((current) => current && { ...current, categoryId: category.id });
        setCategoryInvalid(false);
        setNotice(`Categoría «${category.name}» creada.`);
      }
      categoryDialog.current?.close();
    } catch (cause) {
      setCategoryError(cause instanceof Error ? cause.message : "No se pudo guardar la categoría.");
      if (cause instanceof ApiError && cause.status === 404) setReload((value) => value + 1);
    } finally {
      setSaving(false);
    }
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token || !editor || busy) return;
    const name = editor.name.trim();
    const price = /^(\d{1,6})(?:[.,](\d{1,2}))?$/.exec(editor.price.trim());
    setError("");
    if (!name || !price) {
      setError(!name ? "Escribe el nombre del producto." : "Ingresa un precio con hasta dos decimales.");
      const field = !name ? "name" : "price";
      event.currentTarget.querySelector<HTMLInputElement>(`[name="${field}"]`)?.focus();
      return;
    }
    setSaving(true);
    try {
      const product = await productService.save(token, {
        name, category_id: editor.categoryId, price_cents: Number(price[1]) * 100 + Number((price[2] ?? "").padEnd(2, "0")),
        is_available: editor.available,
      }, editor.original?.id);
      setProducts((current) => [...(current ?? []).filter((item) => item.id !== product.id), product].sort(sortProducts));
      setEditor(null);
      setNotice(`Producto «${product.name}» guardado.`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo guardar el producto.");
      if (cause instanceof ApiError && cause.status === 404) setReload((value) => value + 1);
    } finally {
      setSaving(false);
    }
  }

  function requestCategoryRemoval(category: MenuCategory) {
    setNotice("");
    setCategoryListError("");
    if (categoryCounts.has(category.id)) {
      setCategoryListError(categoryInUse);
      setReload((value) => value + 1);
      return;
    }
    setPendingRemoval({ kind: "categoría", id: category.id, name: category.name });
  }

  async function remove(target: Removal) {
    if (!token || busy) return;
    const { kind, id, name } = target;
    setSaving(true);
    setError("");
    setCategoryListError("");
    setNotice(`Eliminando «${name}»…`);
    try {
      if (kind === "categoría") {
        await productService.removeCategory(token, id);
        setCategories((items) => items.filter((item) => item.id !== id));
        setNotice(`Categoría «${name}» eliminada.`);
      } else {
        await productService.remove(token, id);
        setProducts((items) => items?.filter((item) => item.id !== id) ?? null);
        setNotice(`Producto «${name}» eliminado.`);
      }
      if (document.activeElement === document.body) {
        (kind === "categoría" ? categoriesHeading.current : catalogHeading.current)?.focus();
      }
    } catch (cause) {
      setNotice("");
      const message = cause instanceof Error ? cause.message : `No se pudo eliminar ${kind === "categoría" ? "la categoría" : "el producto"}.`;
      if (kind === "categoría") {
        setCategoryListError(message);
        if (cause instanceof ApiError && cause.status === 409) setReload((value) => value + 1);
      } else setError(message);
    } finally {
      setSaving(false);
    }
  }

  return <section className="orders-page" aria-labelledby="products-heading">
    <header className="module-heading"><h1 id="products-heading">Categorías y productos</h1></header>
    {products && !editor && <div className="orders-toolbar">
      <button type="button" disabled={busy} onClick={() => openCategory(null)}>Nueva categoría</button>
      <button type="button" className="orders-primary" disabled={busy} onClick={() => edit(null)}>Nuevo producto</button>
    </div>}
    <p role="status" className="orders-message">{notice}</p>
    {!editor && <p role="alert" className="orders-error orders-message">{error}</p>}
    {products === null && (error
      ? <button type="button" onClick={() => { setError(""); setReload((value) => value + 1); }}>Reintentar</button>
      : <p role="status">Cargando catálogo…</p>)}
    {editor && <form className="orders-panel orders-editor" aria-labelledby="product-editor-heading" onSubmit={(event) => void save(event)}>
      <h2 id="product-editor-heading">{editor.original ? "Editar producto" : "Nuevo producto"}</h2>
      <fieldset disabled={busy}>
        <label>Nombre<input autoFocus name="name" value={editor.name} maxLength={80} required
          onChange={(event) => setEditor({ ...editor, name: event.target.value })} /></label>
        <div className="orders-category-field">
          <label>Categoría
            <select name="category_id" value={editor.categoryId} required aria-invalid={categoryInvalid}
              aria-describedby={categoryInvalid ? "product-category-error" : undefined}
              onInvalid={() => setCategoryInvalid(true)} onChange={(event) => {
                setCategoryInvalid(false);
                setEditor({ ...editor, categoryId: event.target.value });
              }}>
              <option value="" disabled>{categories.length ? "Selecciona una categoría" : "Crea una categoría para continuar"}</option>
              {categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}
            </select>
          </label>
          <button type="button" onClick={() => openCategory(null)}>Nueva categoría</button>
        </div>
        {categoryInvalid && <p id="product-category-error" className="orders-error">
          {categories.length ? "Selecciona una categoría." : "Crea una categoría para continuar."}
        </p>}
        <label>Precio (MXN)<input name="price" inputMode="decimal" value={editor.price} maxLength={9} required
          onChange={(event) => setEditor({ ...editor, price: event.target.value })} /></label>
        <label className="orders-checkbox"><input type="checkbox" name="is_available" checked={editor.available}
          onChange={(event) => setEditor({ ...editor, available: event.target.checked })} /> Disponible para pedir</label>
        <p role="alert" className="orders-error orders-message">{error}</p>
        <div className="orders-actions">
          <button type="button" onClick={() => { if (guard?.confirmDiscard() !== false) { setEditor(null); setError(""); } }}>Cancelar</button>
          <button type="submit" className="orders-primary">{saving ? "Guardando…" : "Guardar producto"}</button>
        </div>
      </fieldset>
    </form>}
    {products && !editor && <section className="orders-panel" aria-labelledby="category-list-heading">
      <h2 id="category-list-heading" ref={categoriesHeading} tabIndex={-1}>Categorías</h2>
      <p className="orders-error orders-message" role="alert">{categoryListError}</p>
      {categories.length === 0 ? <p className="orders-muted">Crea una categoría para organizar tus productos.</p> :
        <ul className="orders-rows">
          {categories.map((category) => {
            const count = categoryCounts.get(category.id) ?? 0;
            return <li className="orders-row" key={category.id}>
              <div><strong>{category.name}</strong><p className="orders-muted">{count === 0 ? "Sin productos" : `${count} ${count === 1 ? "producto" : "productos"}`}</p></div>
              <div className="orders-product-actions">
                <button type="button" disabled={busy} aria-label={`Editar categoría ${category.name}`} onClick={() => openCategory(category)}>Editar</button>
                <button type="button" disabled={busy} className="orders-danger" aria-label={`Eliminar categoría ${category.name}`}
                  onClick={() => requestCategoryRemoval(category)}>Eliminar</button>
              </div>
            </li>;
          })}
        </ul>}
    </section>}
    {products && <section className="orders-panel" aria-labelledby="product-list-heading">
      <h2 id="product-list-heading" ref={catalogHeading} tabIndex={-1}>Catálogo</h2>
      {products.length === 0 ? <p className="orders-muted">Agrega un producto para empezar a tomar pedidos.</p> :
        <ul className="orders-rows">
          {products.map((product) => <li className="orders-row" key={product.id}>
            <div><strong>{product.name}</strong><p className="orders-muted">{product.category}</p></div>
            <span className="orders-amount">{formatMoney(product.price_cents)}</span>
            <span className="orders-muted">{product.is_available ? "Disponible" : "Agotado"}</span>
            {!editor && <div className="orders-product-actions">
              <button type="button" disabled={busy} aria-label={`Editar ${product.name}`} onClick={() => edit(product)}>Editar</button>
              <button type="button" disabled={busy} className="orders-danger" aria-label={`Eliminar ${product.name}`}
                onClick={() => setPendingRemoval({ kind: "producto", id: product.id, name: product.name })}>Eliminar</button>
            </div>}
          </li>)}
        </ul>}
    </section>}
    <dialog className="orders-dialog" ref={categoryDialog} aria-labelledby="category-editor-heading"
      onClose={() => setCategoryEditor(null)} onCancel={(event) => { if (saving) event.preventDefault(); }}>
      <form aria-labelledby="category-editor-heading" onSubmit={(event) => void saveCategory(event)} className="orders-category-form">
        <h2 id="category-editor-heading">{categoryEditor?.original ? "Editar categoría" : "Nueva categoría"}</h2>
        <label>Nombre de la categoría<input name="name" autoFocus required maxLength={60} value={categoryEditor?.name ?? ""} disabled={busy}
          onChange={(event) => {
            const name = event.target.value;
            setCategoryEditor((current) => current && { ...current, name });
            setCategoryError("");
          }} /></label>
        <div className="orders-error orders-message" role="alert">{categoryError}</div>
        <div className="orders-actions">
          <button type="button" disabled={saving} onClick={() => categoryDialog.current?.close()}>Cancelar</button>
          <button type="submit" className="orders-primary" disabled={busy}>{saving ? "Guardando…" : "Guardar categoría"}</button>
        </div>
      </form>
    </dialog>
    <dialog className="orders-dialog" ref={removalDialog} aria-labelledby="remove-catalog-title" aria-describedby="remove-catalog-description"
      onClose={(event) => {
        const confirmed = event.currentTarget.returnValue === "delete";
        event.currentTarget.returnValue = "";
        setPendingRemoval(null);
        if (confirmed && pendingRemoval) void remove(pendingRemoval);
      }}>
      <h2 id="remove-catalog-title">¿Eliminar «{pendingRemoval?.name}»?</h2>
      <p id="remove-catalog-description">{pendingRemoval?.kind === "categoría"
        ? "La categoría se quitará del catálogo y del selector de productos."
        : "Se quitará del catálogo. Las comandas enviadas conservarán este producto."}</p>
      <form method="dialog" className="orders-actions">
        <button type="submit" value="cancel" autoFocus>Cancelar</button>
        <button type="submit" value="delete" className="orders-danger">Eliminar {pendingRemoval?.kind}</button>
      </form>
    </dialog>
  </section>;
}
