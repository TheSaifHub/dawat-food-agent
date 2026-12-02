// Chat bubbles: **bold** and line breaks are shown properly; nothing else from the model's text is ever interpreted.
import { StyleSheet } from 'react-native';
import { render, screen } from '@testing-library/react-native';
import { Bubble } from '@/components/ChatParts';
import { parseLine, parseMarkdown, plainMarkdown } from '@/lib/markdown';

describe('parsing', () => {
  test('**bold** becomes a bold run and the markers are gone', () => {
    expect(parseLine('1. **Best value** from Tiffin center')).toEqual([
      { text: '1. ', bold: false },
      { text: 'Best value', bold: true },
      { text: ' from Tiffin center', bold: false },
    ]);
  });
  test('several bold runs in one line', () => {
    expect(parseLine('**a** and **b**').map((r) => [r.text, r.bold])).toEqual([['a', true], [' and ', false], ['b', true]]);
  });
  test('line breaks and blank lines are kept exactly', () => {
    expect(parseMarkdown('one\n\ntwo\r\nthree').map((l) => l.map((r) => r.text).join(''))).toEqual(['one', '', 'two', 'three']);
  });
  test('an unclosed ** is dropped, never shown as raw asterisks', () => {
    expect(plainMarkdown('**Best value from')).toBe('Best value from');
    expect(plainMarkdown('a ** b')).toBe('a  b');
    expect(plainMarkdown('****')).toBe('');
  });
  test('a single * (a bullet, a footnote) is ordinary text', () => {
    expect(plainMarkdown('* one\n2 * 3')).toBe('* one\n2 * 3');
  });
  test('Telugu and ₹ pass through untouched', () => {
    expect(plainMarkdown('**బిర్యానీ** ₹190')).toBe('బిర్యానీ ₹190');
  });
  test('no HTML, link or image is interpreted: it stays the plain text it is', () => {
    const evil = '<b>x</b> [tap](https://evil.example) ![i](https://evil.example/p.png) <a href="https://evil.example">y</a> javascript:alert(1)';
    expect(plainMarkdown(evil)).toBe(evil);
    for (const line of parseMarkdown(evil)) for (const r of line) expect(Object.keys(r).sort()).toEqual(['bold', 'text']); // runs carry text and bold, nothing tappable
  });
  test('a long line without markers is one plain run (no catastrophic matching)', () => {
    const t = '**'.repeat(5000) + 'x'.repeat(50000);
    const start = Date.now();
    parseMarkdown(t);
    expect(Date.now() - start).toBeLessThan(1000);
  });
});

describe('the bubble', () => {
  const asst = (text: string) => ({ id: 'm1', role: 'assistant' as const, text, status: 'ok' as const, card: null, cardText: null, plans: null, payment: null, steps: [] });
  const user = (text: string) => ({ id: 'm2', role: 'user' as const, text });
  const weightOf = (node: { props: { style?: unknown } }) => (StyleSheet.flatten(node.props.style as never) as { fontFamily?: string }).fontFamily ?? '';

  test('shows bold text bold, with no asterisks on screen', async () => {
    await render(<Bubble m={asst('1. **Best value** from Tiffin center (₹230 total)')} />);
    expect(screen.queryByText(/\*/)).toBeNull();
    const bold = screen.getByText('Best value');
    expect(weightOf(bold)).toMatch(/Bold|ExtraBold|700|800/i);
    expect(screen.getByText(/from Tiffin center/)).toBeTruthy();
  });
  test('keeps line breaks', async () => {
    await render(<Bubble m={asst('first line\nsecond line')} />);
    const kids = screen.getByText(/first line/).props.children as string[];
    expect(kids.join('')).toBe('first line\nsecond line'); // one Text, the break is a real newline
  });
  test('the screen reader label has no markers', async () => {
    await render(<Bubble m={asst('**Variety** from Sampradaya')} />);
    expect(screen.getByLabelText('Dawat AI: Variety from Sampradaya')).toBeTruthy();
  });
  test('the user\'s own message is shown as typed-plus-bold the same way, and stays selectable', async () => {
    await render(<Bubble m={user('I want **spicy** food')} />);
    expect(screen.getByLabelText('You: I want spicy food')).toBeTruthy();
    expect(screen.getByText(/I want/).props.selectable).toBe(true);
  });
  test('a link in the text is plain text: nothing in the bubble is pressable', async () => {
    await render(<Bubble m={asst('see [this](https://evil.example)')} />);
    expect(screen.getByText(/\[this\]\(https:\/\/evil\.example\)/)).toBeTruthy();
    expect(screen.queryByRole('link')).toBeNull();
    expect(screen.queryByRole('button')).toBeNull();
  });
  test('a Telugu reply keeps the Telugu font on its plain runs', async () => {
    await render(<Bubble m={asst('మీ ఆర్డర్ సిద్ధం **బిర్యానీ**')} />);
    expect(weightOf(screen.getByText(/మీ ఆర్డర్ సిద్ధం/))).toMatch(/Telugu/i);
  });
});
