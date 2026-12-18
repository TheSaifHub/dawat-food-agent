import { fireEvent, render, screen } from '@testing-library/react-native';
import { ChoiceList } from '@/components/ChatParts';
import { Bubble } from '@/components/ChatParts';
import type { Choices } from '@/lib/chat';

const DISHES: Choices = {
  kind: 'dishes',
  total: 7,
  items: [
    { n: 1, name: 'Chicken Dum Biryani', price: 280, is_veg: false, restaurant: 'Mehfil', branch_label: 'Madhapur' },
    { n: 2, name: 'Veg Biryani', price: 220, is_veg: true, restaurant: 'Mehfil', branch_label: 'Madhapur' },
    { n: 3, name: 'Egg Biryani', price: 240, is_veg: false, restaurant: 'Paradise', branch_label: 'Kondapur' },
  ],
};
const BRANCHES: Choices = {
  kind: 'branches',
  total: 2,
  items: [
    { n: 1, restaurant: 'Mehfil', branch_label: 'Mehfil Madhapur', area: 'Madhapur' },
    { n: 2, restaurant: 'Mehfil', branch_label: 'Mehfil Kukatpally', area: 'Kukatpally' },
  ],
};

describe('numbered list under a reply (v1.1 picks)', () => {
  test('shows the server numbers, names and prices, and how many were left out', async () => {
    await render(<ChoiceList choices={DISHES} active onPick={jest.fn()} />);
    expect(screen.getByText('Veg Biryani')).toBeTruthy();
    expect(screen.getByText('₹220')).toBeTruthy();
    expect(screen.getAllByText('Mehfil · Madhapur').length).toBe(2);
    expect(screen.getByText('Showing 3 of 7. Ask for something more specific to narrow it down.')).toBeTruthy();
    expect(screen.getByText('Tap one, or reply with its number')).toBeTruthy();
  });

  test('tapping a row sends its NUMBER only (never an id or a price)', async () => {
    const onPick = jest.fn();
    await render(<ChoiceList choices={DISHES} active onPick={onPick} />);
    await fireEvent.press(screen.getByRole('button', { name: /^Option 2: Veg Biryani, Mehfil · Madhapur, ₹220$/ }));
    expect(onPick).toHaveBeenCalledTimes(1);
    expect(onPick).toHaveBeenCalledWith(2);
  });

  test('an older list is shown but cannot be tapped', async () => {
    const onPick = jest.fn();
    await render(<ChoiceList choices={DISHES} active={false} onPick={onPick} />);
    expect(screen.getByText('Earlier options')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: /^Option 1:/ }));
    expect(onPick).not.toHaveBeenCalled();
  });

  test('branch lists name the restaurant and the branch, with no price', async () => {
    await render(<ChoiceList choices={BRANCHES} active onPick={jest.fn()} />);
    expect(screen.getByRole('button', { name: 'Option 2: Mehfil, Mehfil Kukatpally' })).toBeTruthy();
    expect(screen.queryByText(/₹/)).toBeNull();
    expect(screen.queryByText(/Showing/)).toBeNull();
  });

  test('buttons are at least 44 points high (accessibility rule)', async () => {
    await render(<ChoiceList choices={BRANCHES} active onPick={jest.fn()} />);
    const style = screen.getByRole('button', { name: /^Option 1:/ }).props.style;
    const flat = Array.isArray(style) ? Object.assign({}, ...style.flat(5).filter(Boolean)) : style;
    expect(flat.minHeight).toBeGreaterThanOrEqual(44);
  });

  test('a reply from an older server (no choices field) still renders as before', async () => {
    const m = { id: 'm1', role: 'assistant' as const, text: 'Hello', status: 'ok' as const, card: null, cardText: null, plans: null, payment: null, steps: [] };
    await render(<Bubble m={m} />);
    expect(screen.getByText('Hello')).toBeTruthy();
  });
});
