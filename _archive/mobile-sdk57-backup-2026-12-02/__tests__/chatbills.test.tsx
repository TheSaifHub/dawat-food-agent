// M8.2: the chat's order card for several restaurants shows each restaurant's lines and its own bill, then the grand
// total. Money rule: every figure is the server's. The app never adds, subtracts or rounds. When the bills don't line up
// with the lines, the card falls back to the plain single-total layout so a line is never hidden.
import { render, screen } from '@testing-library/react-native';
import { CardView } from '@/components/ChatParts';
import { billGroups } from '@/lib/cardbills';
import type { Card, CardBill, CardLine } from '@/lib/chat';

// No @types/node in this project (same pattern as buildconfig.test.ts).
declare const __dirname: string;
const fs = require('fs'); // eslint-disable-line @typescript-eslint/no-require-imports
const path = require('path'); // eslint-disable-line @typescript-eslint/no-require-imports
const read = (p: string): string => fs.readFileSync(path.join(__dirname, '..', p), 'utf8');

type OrderCard = Extract<Card, { kind: 'order' }>;

const BILL = (o: Partial<CardBill> = {}): CardBill => ({
  restaurant: 'Mehfil',
  branch_label: 'Madhapur',
  branch_id: 'b-mehfil',
  items_total: 300,
  delivery_fee: 25,
  taxes: 20,
  free_delivery: false,
  total: 345,
  ...o,
});
const LINE = (name: string, branch_id: string | null | undefined, restaurant: string, line_total: number, is_veg = true): CardLine => ({
  name,
  qty: 1,
  line_total,
  is_veg,
  restaurant,
  ...(branch_id === undefined ? {} : { branch_id }),
});

const MEHFIL = BILL();
const MANDI = BILL({ restaurant: 'Arabian Mandi', branch_label: 'Gachibowli', branch_id: 'b-mandi', items_total: 520, delivery_fee: 0, taxes: 26, free_delivery: true, total: 546 });
const TWO: OrderCard = {
  kind: 'order',
  card_id: 'c2',
  grand_total: 891,
  deliver_to: 'Madhapur',
  lines: [LINE('Chicken Biryani', 'b-mehfil', 'Mehfil', 300, false), LINE('Veg Mandi', 'b-mandi', 'Arabian Mandi', 520)],
  bills: [MEHFIL, MANDI],
};
const withCard = (o: Partial<OrderCard>): OrderCard => ({ ...TWO, ...o });

function show(card: Card, active = true) {
  return render(<CardView card={card} cardText="card text" active={active} onAnswer={() => undefined} />);
}
/** Every string on screen in order, joined: used to check what sits under what. */
function flat(): string {
  const out: string[] = [];
  const walk = (n: unknown) => {
    if (n === null || n === undefined) return;
    if (typeof n === 'string') out.push(n);
    else if (Array.isArray(n)) n.forEach(walk);
    else walk((n as { children?: unknown }).children);
  };
  walk(screen.toJSON());
  return out.join('¦');
}
const at = (s: string, needle: string) => {
  const i = s.indexOf(needle);
  if (i < 0) throw new Error(`"${needle}" is not on screen:\n${s}`);
  return i;
};

describe('the order card for several restaurants', () => {
  test('each restaurant has its own header, its own lines and its own server bill, then the grand total', async () => {
    await show(TWO);
    const s = flat();
    expect(screen.getByText('Mehfil · Madhapur')).toBeTruthy();
    expect(screen.getByText('Arabian Mandi · Gachibowli')).toBeTruthy();
    expect(screen.getByText('2 restaurants · 2 orders · one payment')).toBeTruthy();
    // order on screen: header, its dish, its bill; then the next restaurant
    expect(at(s, 'Mehfil · Madhapur')).toBeLessThan(at(s, 'Chicken Biryani'));
    expect(at(s, 'Chicken Biryani')).toBeLessThan(at(s, '₹345'));
    expect(at(s, '₹345')).toBeLessThan(at(s, 'Arabian Mandi · Gachibowli'));
    expect(at(s, 'Arabian Mandi · Gachibowli')).toBeLessThan(at(s, 'Veg Mandi'));
    expect(at(s, 'Veg Mandi')).toBeLessThan(at(s, '₹546'));
    expect(at(s, '₹546')).toBeLessThan(at(s, 'Grand total'));
    // each bill's figures exactly as sent
    for (const label of ['Items: ₹300', 'Delivery: ₹25', 'GST: ₹20', 'Restaurant total: ₹345', 'Items: ₹520', 'Delivery (free): ₹0', 'GST: ₹26', 'Restaurant total: ₹546']) {
      expect(screen.getByLabelText(label)).toBeTruthy();
    }
    expect(screen.getByText('Grand total ₹891')).toBeTruthy();
    expect(screen.getByText('Delivering to Madhapur')).toBeTruthy();
    // the restaurant name is not repeated on each dish: the header says it
    expect(screen.queryByText(/\(Mehfil\)/)).toBeNull();
  });

  test('the dish for one restaurant never appears under the other', async () => {
    await show(TWO);
    const s = flat();
    const mehfilBlock = s.slice(at(s, 'Mehfil · Madhapur'), at(s, 'Arabian Mandi · Gachibowli'));
    expect(mehfilBlock).toContain('Chicken Biryani');
    expect(mehfilBlock).not.toContain('Veg Mandi');
    const mandiBlock = s.slice(at(s, 'Arabian Mandi · Gachibowli'), at(s, 'Grand total'));
    expect(mandiBlock).toContain('Veg Mandi');
    expect(mandiBlock).not.toContain('Chicken Biryani');
  });

  test('two branches of the SAME restaurant are told apart by branch id, not by name', async () => {
    const a = BILL({ restaurant: 'Paradise', branch_label: 'Madhapur', branch_id: 'br-a', items_total: 300, delivery_fee: 25, taxes: 20, total: 345 });
    const b = BILL({ restaurant: 'Paradise', branch_label: 'Gachibowli', branch_id: 'br-b', items_total: 520, delivery_fee: 0, taxes: 26, free_delivery: true, total: 546 });
    await show(withCard({
      lines: [LINE('Biryani B', 'br-b', 'Paradise', 520), LINE('Biryani A', 'br-a', 'Paradise', 300)], // server order differs from bill order
      bills: [a, b],
    }));
    const s = flat();
    const first = s.slice(at(s, 'Paradise · Madhapur'), at(s, 'Paradise · Gachibowli'));
    expect(first).toContain('Biryani A');
    expect(first).not.toContain('Biryani B');
    expect(s.slice(at(s, 'Paradise · Gachibowli'), at(s, 'Grand total'))).toContain('Biryani B');
  });

  test('a restaurant with no branch label is shown by name alone', async () => {
    await show(withCard({ bills: [BILL({ branch_label: null }), MANDI] }));
    expect(screen.getByText('Mehfil')).toBeTruthy();
    expect(screen.queryByText(/Mehfil ·/)).toBeNull();
  });

  test('free delivery is labelled per bill, from each bill\'s own flag', async () => {
    await show(withCard({ bills: [BILL({ free_delivery: true, delivery_fee: 0, total: 320 }), BILL({ ...MANDI, free_delivery: false, delivery_fee: 30, total: 576 })] }));
    expect(screen.getByLabelText('Delivery (free): ₹0')).toBeTruthy();
    expect(screen.getByLabelText('Delivery: ₹30')).toBeTruthy();
    expect(screen.queryByLabelText('Delivery: ₹25')).toBeNull();
  });

  test('the app never adds anything up: a grand total that is not the sum of the bills is shown as sent', async () => {
    // The server never sends this (the backend refuses to build such a card), so any other figure on screen would be
    // the app's own arithmetic.
    await show(withCard({ grand_total: 999 }));
    expect(screen.getByText('Grand total ₹999')).toBeTruthy();
    expect(flat()).not.toContain('₹891');
    expect(screen.getByLabelText('Restaurant total: ₹345')).toBeTruthy();
    expect(screen.getByLabelText('Restaurant total: ₹546')).toBeTruthy();
  });

  test('a bill whose own figures do not add up is shown as sent too, not corrected', async () => {
    await show(withCard({ bills: [BILL({ total: 111 }), MANDI] }));
    expect(screen.getByLabelText('Restaurant total: ₹111')).toBeTruthy();
    expect(flat()).not.toContain('₹345');
  });

  test('three restaurants make three groups', async () => {
    const third = BILL({ restaurant: 'Minerva', branch_label: 'Kondapur', branch_id: 'b-min', items_total: 150, delivery_fee: 25, taxes: 8, total: 183 });
    await show(withCard({ grand_total: 1074, bills: [MEHFIL, MANDI, third], lines: [...TWO.lines, LINE('Dosa', 'b-min', 'Minerva', 150)] }));
    expect(screen.getByText('3 restaurants · 3 orders · one payment')).toBeTruthy();
    expect(screen.getByText('Minerva · Kondapur')).toBeTruthy();
    expect(screen.getByLabelText('Restaurant total: ₹183')).toBeTruthy();
  });

  test('Yes and No are there while the card is the latest question, and the bills stay readable after it has passed', async () => {
    await show(TWO, true);
    expect(screen.getByRole('button', { name: /^Yes/ })).toBeTruthy();
    expect(screen.getByRole('button', { name: /^No/ })).toBeTruthy();
  });

  test('a passed card still shows its bills, with no buttons', async () => {
    await show(TWO, false);
    expect(screen.queryByRole('button', { name: /^Yes/ })).toBeNull();
    expect(screen.getByText(/This question has passed/)).toBeTruthy();
    expect(screen.getByText('Mehfil · Madhapur')).toBeTruthy();
    expect(screen.getByText('Grand total ₹891')).toBeTruthy();
  });
});

describe('when the bills do not line up with the lines, the card falls back to the plain layout', () => {
  const plainTotal = 'Total ₹891';
  async function expectPlain(card: OrderCard) {
    await show(card);
    expect(screen.getByText(plainTotal)).toBeTruthy();
    expect(screen.queryByText(/one payment/)).toBeNull();
    expect(screen.queryByLabelText(/^Restaurant total/)).toBeNull();
    // every line is still shown, with its restaurant, so nothing is hidden
    expect(screen.getByText('1 × Chicken Biryani (Mehfil)')).toBeTruthy();
    expect(screen.getByText('1 × Veg Mandi (Arabian Mandi)')).toBeTruthy();
  }
  test('a bill figure is missing', async () => expectPlain(withCard({ bills: [BILL({ taxes: null }), MANDI] })));
  test('a bill figure is not a number', async () => expectPlain(withCard({ bills: [BILL({ total: '345' as unknown as number }), MANDI] })));
  test('a bill figure is NaN', async () => expectPlain(withCard({ bills: [BILL({ items_total: Number.NaN }), MANDI] })));
  test('a bill has no restaurant name', async () => expectPlain(withCard({ bills: [BILL({ restaurant: null }), MANDI] })));
  test('a bill has no branch id', async () => expectPlain(withCard({ bills: [BILL({ branch_id: null }), MANDI] })));
  test('two bills share a branch id', async () => expectPlain(withCard({ bills: [MEHFIL, BILL({ ...MANDI, branch_id: 'b-mehfil' })] })));
  test('a line matches no bill', async () => expectPlain(withCard({ lines: [TWO.lines[0], LINE('Veg Mandi', 'b-other', 'Arabian Mandi', 520)] })));
  test('lines carry no branch id (a card from before this change)', async () => expectPlain(withCard({ lines: [LINE('Chicken Biryani', undefined, 'Mehfil', 300, false), LINE('Veg Mandi', undefined, 'Arabian Mandi', 520)] })));
  test('a line has a null branch id', async () => expectPlain(withCard({ lines: [LINE('Chicken Biryani', null, 'Mehfil', 300, false), LINE('Veg Mandi', 'b-mandi', 'Arabian Mandi', 520)] })));
  test('one extra line matches no bill while every bill still has its own lines (it must not be dropped)', async () => {
    await show(withCard({ lines: [...TWO.lines, LINE('Mystery Curry', 'b-other', 'Elsewhere', 80)] }));
    expect(screen.getByText('1 × Chicken Biryani (Mehfil)')).toBeTruthy();
    expect(screen.getByText('1 × Veg Mandi (Arabian Mandi)')).toBeTruthy();
    expect(screen.getByText('1 × Mystery Curry (Elsewhere)')).toBeTruthy();
    expect(screen.queryByText(/one payment/)).toBeNull();
    expect(screen.getByText(plainTotal)).toBeTruthy();
  });
  test('a single bill whose lines all match is still the plain layout (two or more bills make the grouped one)', async () => {
    await show(withCard({ grand_total: 345, lines: [TWO.lines[0]], bills: [MEHFIL] }));
    expect(screen.getByText('1 × Chicken Biryani (Mehfil)')).toBeTruthy();
    expect(screen.getByText('Total ₹345')).toBeTruthy();
    expect(screen.queryByText(/one payment/)).toBeNull();
    expect(screen.queryByLabelText(/^Restaurant total/)).toBeNull();
  });
  test('a bill has no line', async () => expectPlain(withCard({ lines: [LINE('Chicken Biryani', 'b-mehfil', 'Mehfil', 300, false), LINE('Veg Mandi', 'b-mehfil', 'Arabian Mandi', 520)] })));
  test('only one bill', async () => expectPlain(withCard({ bills: [MEHFIL] })));
  test('no bills at all', async () => expectPlain(withCard({ bills: undefined })));
  test('bills is not a list', async () => expectPlain(withCard({ bills: 'x' as unknown as CardBill[] })));
});

describe('the cards that are not multi-restaurant are exactly as before', () => {
  test('a single-restaurant order card: lines with the restaurant, one Total', async () => {
    await show({ kind: 'order', card_id: 'c1', grand_total: 314, deliver_to: 'Madhapur', lines: [LINE('Idli (2 pcs)', 'b1', 'Udupi Vihar', 140)] });
    expect(screen.getByText('1 × Idli (2 pcs) (Udupi Vihar)')).toBeTruthy();
    expect(screen.getByText('Total ₹314')).toBeTruthy();
    expect(screen.queryByText(/Grand total/)).toBeNull();
    expect(screen.queryByText(/one payment/)).toBeNull();
  });

  test('a plan card is unchanged (never grouped, even if it somehow carried bills)', async () => {
    const plan = {
      kind: 'plan', card_id: 'p1', label: 'Best value', grand_total: 471, deliver_to: 'Madhapur', replace: false, nonveg: [], saved_diet: null,
      lines: [LINE('Idli', 'b1', 'Udupi Vihar', 140)], bills: [MEHFIL, MANDI],
    } as unknown as Card;
    await show(plan);
    expect(screen.getByText('1 × Idli (Udupi Vihar)')).toBeTruthy();
    expect(screen.getByText('Total ₹471')).toBeTruthy();
    expect(screen.queryByText(/one payment/)).toBeNull();
  });

  test('a plan card whose lines match the bills\' branch ids is still never grouped', async () => {
    const plan = {
      kind: 'plan', card_id: 'p2', label: 'Variety', grand_total: 891, deliver_to: 'Madhapur', replace: false, nonveg: [], saved_diet: null,
      lines: TWO.lines, bills: TWO.bills,
    } as unknown as Card;
    await show(plan);
    expect(screen.getByText('1 × Chicken Biryani (Mehfil)')).toBeTruthy();
    expect(screen.getByText('Total ₹891')).toBeTruthy();
    expect(screen.queryByText(/one payment|Grand total/)).toBeNull();
    expect(screen.queryByLabelText(/^Restaurant total/)).toBeNull();
  });
});

describe('billGroups, the pure grouping', () => {
  test('groups lines under their bills in bill order', () => {
    const g = billGroups([MEHFIL, MANDI], [TWO.lines[1], TWO.lines[0]])!;
    expect(g.map((x) => x.bill.branch_id)).toEqual(['b-mehfil', 'b-mandi']);
    expect(g.map((x) => x.lines.map((l) => l.name))).toEqual([['Chicken Biryani'], ['Veg Mandi']]);
  });
  test('returns the very same bill objects it was given, untouched (no figure is rebuilt)', () => {
    const g = billGroups([MEHFIL, MANDI], TWO.lines)!;
    expect(g[0].bill).toBe(MEHFIL);
    expect(g[1].bill).toBe(MANDI);
  });
  test('refuses on no lines, on null or undefined input', () => {
    expect(billGroups([MEHFIL, MANDI], [])).toBeNull();
    expect(billGroups(undefined, TWO.lines)).toBeNull();
    expect(billGroups(null, TWO.lines)).toBeNull();
  });
});

describe('source rules: no money arithmetic in the bills code', () => {
  const forbidden = /\.reduce\(|parseInt|parseFloat|Number\(|Math\.|toFixed|\.\.\.[^,)\]]*total|\b(items_total|delivery_fee|taxes|total|grand_total|line_total)\s*[-+*/]\s*[\w(]/;
  const section = (src: string, from: string, to: string) => {
    const a = src.indexOf(from);
    const b = src.indexOf(to, a);
    expect(a).toBeGreaterThan(-1);
    expect(b).toBeGreaterThan(a);
    return src.slice(a, b);
  };
  test('cardbills.ts adds, rounds and parses nothing', () => {
    const src = read('src/lib/cardbills.ts').split('\n').filter((l: string) => !l.trim().startsWith('//') && !l.trim().startsWith('*') && !l.trim().startsWith('/**')).join('\n');
    expect(src).not.toMatch(forbidden);
  });
  test('the bills part of the card adds, rounds and parses nothing', () => {
    const parts = read('src/components/ChatParts.tsx');
    const body = section(parts, 'function BillsBody', 'function cardTitle');
    expect(body).not.toMatch(forbidden);
    expect(body).toContain('rupees(bill.total)');
    expect(body).toContain('rupees(card.grand_total)');
  });
});
