const money = new Intl.NumberFormat("es-MX", { style: "currency", currency: "MXN" });

export const formatMoney = (cents: number) => money.format(cents / 100);
