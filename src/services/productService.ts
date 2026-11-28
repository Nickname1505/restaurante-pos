import { apiRequest } from "./api";

export type ProductSettings = { name: string; category_id: string; price_cents: number; is_available: boolean };
export type Product = ProductSettings & { id: string; category: string };
export type MenuCategory = { id: string; name: string };

const path = "/api/menu/products";
const categoriesPath = "/api/menu/categories";

export const productService = {
  list: (token: string, signal: AbortSignal) => apiRequest<Product[]>(path, {
    cache: "no-store", signal: AbortSignal.any([signal, AbortSignal.timeout(12_000)]),
  }, token),
  listCategories: (token: string, signal: AbortSignal) => apiRequest<MenuCategory[]>(categoriesPath, {
    cache: "no-store", signal: AbortSignal.any([signal, AbortSignal.timeout(12_000)]),
  }, token),
  saveCategory: (token: string, name: string, id?: string) => apiRequest<MenuCategory>(id ? `${categoriesPath}/${id}` : categoriesPath, {
    method: id ? "PATCH" : "POST", body: JSON.stringify({ name }), signal: AbortSignal.timeout(12_000),
  }, token),
  removeCategory: (token: string, id: string) => apiRequest<null>(`${categoriesPath}/${id}`, {
    method: "DELETE", signal: AbortSignal.timeout(12_000),
  }, token),
  save: (token: string, product: ProductSettings, id?: string) => apiRequest<Product>(id ? `${path}/${id}` : path, {
    method: id ? "PATCH" : "POST", body: JSON.stringify(product), signal: AbortSignal.timeout(12_000),
  }, token),
  remove: (token: string, id: string) => apiRequest<null>(`${path}/${id}`, {
    method: "DELETE", signal: AbortSignal.timeout(12_000),
  }, token),
};
