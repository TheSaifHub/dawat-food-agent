// Per-restaurant bills on the chat's order card (M8.2). Pure: it only groups and checks what the server sent.
// It never adds, subtracts or rounds a rupee amount: every figure shown is one the server computed (docs/MOBILE_RULES.md).
// If anything about the bills looks wrong, it returns null and the card falls back to the plain single-total layout,
// so a line is never hidden and a made-up figure is never shown.
import type { CardBill, CardLine } from './chat';

export type BillGroup = { bill: CardBill; lines: CardLine[] };

const isMoney = (n: unknown): n is number => typeof n === 'number' && Number.isFinite(n);
const isText = (s: unknown): s is string => typeof s === 'string' && s.trim() !== '';

function usable(b: CardBill): boolean {
  return isText(b.restaurant) && isText(b.branch_id) && isMoney(b.items_total) && isMoney(b.delivery_fee) && isMoney(b.taxes) && isMoney(b.total);
}

/**
 * One group per bill, each with the lines that belong to it (matched by branch_id, so two branches of the same
 * restaurant stay apart). Null when there are fewer than two bills, a bill is incomplete, a branch appears twice, a line
 * matches no bill, or a bill has no line.
 */
export function billGroups(bills: CardBill[] | undefined | null, lines: CardLine[]): BillGroup[] | null {
  if (!Array.isArray(bills) || bills.length < 2 || !Array.isArray(lines) || lines.length === 0) return null;
  if (!bills.every(usable)) return null;
  const ids = bills.map((b) => b.branch_id);
  if (new Set(ids).size !== ids.length) return null;
  const groups: BillGroup[] = bills.map((bill) => ({ bill, lines: [] }));
  for (const line of lines) {
    const group = groups.find((g) => isText(line.branch_id) && g.bill.branch_id === line.branch_id);
    if (!group) return null;
    group.lines.push(line);
  }
  return groups.every((g) => g.lines.length > 0) ? groups : null;
}
