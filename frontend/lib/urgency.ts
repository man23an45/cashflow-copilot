// Red is kept for what needs action now: more than a week late, or nothing left. Everything milder is
// orange. The words ("5 days overdue", "low", "Out of stock") always say it too, never the colour alone.
export const LONG_LATE = 7;
export const lateClass = (days: number) => (days > LONG_LATE ? "low" : days > 0 ? "soon" : "");
export const stockClass = (quantity: string | number) => (Number(String(quantity).replace(/,/g, "")) > 0 ? "soon" : "low");
