// Food photos, module (d): Profile > About Dawat > Photo credits.
import { Linking } from 'react-native';
import { fireEvent, render, screen, within } from '@testing-library/react-native';
import { PhotoCredits, isAllowedLink } from '@/components/PhotoCredits';
import { PHOTOS } from '@/data/photoData';

const entries = Object.entries(PHOTOS);
let open: jest.SpyInstance;
beforeEach(() => {
  open = jest.spyOn(Linking, 'openURL').mockResolvedValue(true as never);
});
afterEach(() => jest.restoreAllMocks());
const expand = async () => fireEvent.press(screen.getByRole('button', { name: /Show all 84 photo credits/ }));

describe('link safety', () => {
  test('only https links on the three credit sites are opened', () => {
    expect(isAllowedLink('https://commons.wikimedia.org/wiki/File:Idli_%26_Vada.jpg')).toBe(true);
    expect(isAllowedLink('https://www.pexels.com/photo/x-1/')).toBe(true);
    expect(isAllowedLink('https://creativecommons.org/licenses/by-sa/4.0/')).toBe(true);
    for (const bad of ['http://www.pexels.com/photo/x-1/', 'https://evil.example/pexels.com/', 'https://pexels.com.evil.example/x/', 'javascript:alert(1)', 'https://www.pexels.com', '', 'ftp://commons.wikimedia.org/x/'])
      expect(isAllowedLink(bad)).toBe(false);
  });
  test('every link in the data is allowed (photo pages and licences, all 84)', () => {
    for (const [, p] of entries) {
      expect(isAllowedLink(p.pageUrl)).toBe(true);
      expect(isAllowedLink(p.licenceUrl)).toBe(true);
    }
  });
});

describe('the Photo credits section', () => {
  test('has a header and the illustrative / resized / share-alike note, and starts closed', async () => {
    await render(<PhotoCredits />);
    expect(screen.getByRole('header', { name: 'Photo credits' })).toBeTruthy();
    expect(screen.getByText(/illustrative/i)).toBeTruthy();
    expect(screen.getByText(/resized for the app/i)).toBeTruthy();
    expect(screen.getByText(/same licence/i)).toBeTruthy();
    expect(screen.queryByText(PHOTOS[entries[0][0]].credit)).toBeNull();
    expect(screen.getByRole('button', { name: /Show all 84 photo credits/ }).props.accessibilityState.expanded).toBe(false);
  });
  test('one button opens it and closes it again', async () => {
    await render(<PhotoCredits />);
    await expand();
    expect(screen.getByRole('button', { name: 'Hide photo credits' }).props.accessibilityState.expanded).toBe(true);
    await fireEvent.press(screen.getByRole('button', { name: 'Hide photo credits' }));
    expect(screen.queryByText(PHOTOS[entries[0][0]].credit)).toBeNull();
  });
  test('opened, ALL 84 credits are there word for word', async () => {
    await render(<PhotoCredits />);
    await expand();
    for (const [, p] of entries) expect(screen.getAllByText(p.credit).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByRole('link', { name: /Opens the photo page/ })).toHaveLength(84);
    expect(screen.getAllByRole('link', { name: /Opens the licence/ }).length).toBeGreaterThanOrEqual(84);
  });
  test('tapping a credit opens that photo\'s own source page; tapping its licence opens its licence', async () => {
    await render(<PhotoCredits />);
    await expand();
    const [, p] = entries.find(([, x]) => x.source === 'Wikimedia Commons' && x.licence === 'CC BY-SA 4.0')!;
    const credit = screen.getByText(p.credit);
    await fireEvent.press(credit);
    expect(open).toHaveBeenLastCalledWith(p.pageUrl);
    const card = credit.parent!.parent!;
    await fireEvent.press(within(card).getByText(`Licence: ${p.licence}`));
    expect(open).toHaveBeenLastCalledWith('https://creativecommons.org/licenses/by-sa/4.0/');
  });
  test('a Pexels credit opens its Pexels page and the Pexels licence', async () => {
    await render(<PhotoCredits />);
    await expand();
    const [, p] = entries.find(([, x]) => x.source === 'Pexels')!;
    await fireEvent.press(screen.getByText(p.credit));
    expect(open).toHaveBeenLastCalledWith(p.pageUrl);
    expect(p.pageUrl).toContain('pexels.com');
  });
  test('the licence links at the foot open the licences', async () => {
    await render(<PhotoCredits />);
    await expand();
    await fireEvent.press(screen.getByRole('link', { name: /^CC0 1\.0\. Opens the licence/ }));
    expect(open).toHaveBeenLastCalledWith('https://creativecommons.org/publicdomain/zero/1.0/');
  });
  test('a link that cannot be opened does not crash the screen', async () => {
    open.mockRejectedValue(new Error('no browser'));
    await render(<PhotoCredits />);
    await expand();
    const [, p] = entries[0];
    await fireEvent.press(screen.getByText(p.credit));
    expect(screen.getByText(p.credit)).toBeTruthy();
  });
  test('every link is a 44pt target', async () => {
    await render(<PhotoCredits />);
    await expand();
    for (const l of screen.getAllByRole('link')) expect(l.props.style.minHeight).toBeGreaterThanOrEqual(44);
  });
});
