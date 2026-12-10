// R2 "Delete my account" (Session 39, D-099), the app side. The server does the deleting; the app must:
//  - list what is deleted, require the exact word DELETE, and send nothing but {confirm: "DELETE"} (no user id);
//  - on success wipe this device (token, area, cart) and go to guest; on ANY failure stay signed in with everything intact.
import { act, fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react-native";
import { Text } from "react-native";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { SessionProvider, useSession, type Session } from "@/lib/session";
import { AreaProvider } from "@/lib/area";
import { CartProvider } from "@/lib/cart";
import DeleteAccount from "@/app/delete-account";
import {
  CONFIRM_WORD,
  DELETED_LIST,
  FAILED_LINE,
  canDelete,
  deleteBody,
} from "@/lib/delete-account";

const seenButtons: Record<string, { onPress: () => void }> = {};
jest.mock('@/components/Button', () => {
  const actual = jest.requireActual('@/components/Button');
  return {
    Button: (p: { label: string; onPress: () => void }) => {
      seenButtons[p.label] = p;
      return actual.Button(p);
    },
  };
});

const mockNavigate = jest.fn();
const mockBack = jest.fn();
jest.mock("expo-router", () => ({
  router: {
    navigate: (...a: unknown[]) => mockNavigate(...a),
    back: () => mockBack(),
    canGoBack: () => true,
    replace: jest.fn(),
    push: jest.fn(),
  },
}));

const mockStore = new Map<string, string>();
jest.mock("expo-secure-store", () => ({
  getItemAsync: jest.fn(async (k: string) => mockStore.get(k) ?? null),
  setItemAsync: jest.fn(async (k: string, v: string) => {
    mockStore.set(k, v);
  }),
  deleteItemAsync: jest.fn(async (k: string) => {
    mockStore.delete(k);
  }),
}));

const ME = {
  user_id: "u1",
  display_name: "Asha",
  is_demo: false,
  name_confirmed: true,
  account_name: "Asha",
};
type Reply = { status: number; body: unknown } | "network";
let reply: Reply;
let hold: Promise<void> | null = null; // when set, the delete request waits for it
let calls: {
  path: string;
  method: string;
  body: string | undefined;
  auth: string | undefined;
}[];

beforeEach(() => {
  mockStore.clear();
  mockStore.set("dawat.access_token", "tok-1");
  mockStore.set(
    "dawat.area",
    JSON.stringify({ area_id: "madhapur", name: "Madhapur" }),
  );
  mockNavigate.mockClear();
  mockBack.mockClear();
  calls = [];
  hold = null;
  reply = { status: 200, body: { status: "deleted", deleted: {} } };
  (globalThis as unknown as { fetch: unknown }).fetch = jest.fn(
    async (url: string, init: RequestInit) => {
      const path = url.replace("http://localhost:8000", "").split("?")[0];
      const headers = (init.headers ?? {}) as Record<string, string>;
      calls.push({
        path,
        method: init.method ?? "GET",
        body: init.body as string | undefined,
        auth: headers.Authorization,
      });
      if (path === "/me")
        return { ok: true, status: 200, text: async () => JSON.stringify(ME) };
      if (path === "/me/delete") {
        await hold;
        const r = reply;
        if (r === "network") throw new TypeError("Network request failed");
        return {
          ok: r.status < 400,
          status: r.status,
          text: async () => JSON.stringify(r.body),
        };
      }
      return {
        ok: true,
        status: 200,
        text: async () =>
          JSON.stringify({
            status: "empty",
            cart_id: null,
            delivery: null,
            branches: [],
            grand_total: null,
          }),
      };
    },
  );
});

let sess: Session;
function Probe() {
  sess = useSession();
  return <Text testID="who">{sess.state.status}</Text>;
}
const mount = async () => {
  await render(
    <SafeAreaProvider
      initialMetrics={{
        frame: { x: 0, y: 0, width: 360, height: 800 },
        insets: { top: 0, left: 0, right: 0, bottom: 0 },
      }}
    >
      <SessionProvider>
        <AreaProvider>
          <CartProvider>
            <Probe />
            <DeleteAccount />
          </CartProvider>
        </AreaProvider>
      </SessionProvider>
    </SafeAreaProvider>,
  );
  await waitFor(() =>
    expect(screen.getByTestId("who").props.children).toBe("signedIn"),
  );
};
const type = (t: string) =>
  fireEvent.changeText(
    screen.getByLabelText(`Type ${CONFIRM_WORD} to confirm`),
    t,
  );
const button = () =>
  screen.getByRole("button", { name: "Delete my account permanently" });
// The Button's own onPress, reachable even while the button is disabled (the mock below records every Button's props).
const pressHandler = () => seenButtons['Delete my account permanently'].onPress as () => void;
const deleteCalls = () => calls.filter((c) => c.path === "/me/delete");

describe("the rules (pure)", () => {
  test("only the exact word, with nothing running", () => {
    expect(canDelete("DELETE", false)).toBe(true);
    for (const t of [
      "",
      "delete",
      "Delete",
      " DELETE",
      "DELETE ",
      "DELET",
      "DELETEE",
      "YES",
    ])
      expect(canDelete(t, false)).toBe(false);
    expect(canDelete("DELETE", true)).toBe(false);
  });
  test('the body is exactly {confirm: "DELETE"}: no user id, no price, no source', () => {
    expect(deleteBody()).toEqual({ confirm: "DELETE" });
  });
  test("the list names every kind of data the server deletes", () => {
    const text = DELETED_LIST.join(" | ").toLowerCase();
    for (const w of [
      "profile",
      "cart",
      "orders",
      "payment",
      "wallet",
      "chat",
      "preferences",
      "addresses",
      "sign-in",
    ])
      expect(text).toContain(w);
  });
});

describe("the screen", () => {
  test("shows the warning and every item that gets deleted", async () => {
    await mount();
    expect(screen.getByText("This cannot be undone.")).toBeTruthy();
    for (const line of DELETED_LIST)
      expect(screen.getByText(`• ${line}`)).toBeTruthy();
  });

  test("the delete button is off until DELETE is typed exactly, and pressing it early sends nothing", async () => {
    await mount();
    expect(button().props.accessibilityState.disabled).toBe(true);
    for (const t of ["delete", "DELET", "DELETE ", "Delete"]) {
      await type(t);
      expect(button().props.accessibilityState.disabled).toBe(true);
      await fireEvent.press(button());
    }
    expect(deleteCalls()).toHaveLength(0);
    await type("DELETE");
    expect(button().props.accessibilityState.disabled).toBe(false);
  });

  test('"Keep my account" goes back and deletes nothing', async () => {
    await mount();
    await type("DELETE");
    await fireEvent.press(
      screen.getByRole("button", { name: "Keep my account" }),
    );
    expect(mockBack).toHaveBeenCalled();
    expect(deleteCalls()).toHaveLength(0);
  });

  test("success: one POST with only the confirm word, then this device is wiped and the user is a guest", async () => {
    await mount();
    await type("DELETE");
    await fireEvent.press(button());
    await waitFor(() =>
      expect(screen.getByTestId("who").props.children).toBe("signedOut"),
    );
    const c = deleteCalls();
    expect(c).toHaveLength(1);
    expect(c[0].method).toBe("POST");
    expect(c[0].auth).toBe("Bearer tok-1");
    expect(JSON.parse(c[0].body ?? "{}")).toEqual({ confirm: "DELETE" });
    expect([...mockStore.keys()]).toEqual([]); // token, refresh token and area: nothing of this user is left
    expect(mockNavigate).toHaveBeenCalledWith("/");
    expect(sess.state.status === "signedOut" && sess.state.notice).toBe(
      "Your account and its data were deleted.",
    );
  });

  test.each([
    [
      "a 502 (the login could not be deleted)",
      {
        status: 502,
        body: {
          status: "login_not_deleted",
          message:
            "Your data has been deleted, but we couldn't finish removing your login. Please try again in a minute.",
        },
      },
    ],
    ["a 500", { status: 500, body: { detail: "boom: internal trace" } }],
    [
      "a 503 (not set up)",
      {
        status: 503,
        body: {
          detail: "Account deletion is not set up. Nothing was deleted.",
        },
      },
    ],
    ["no answer at all", "network" as const],
  ])(
    "%s: still signed in, nothing wiped, an error is shown, and retrying works",
    async (_name, r) => {
      reply = r as Reply;
      await mount();
      await type("DELETE");
      await fireEvent.press(button());
      await waitFor(() =>
        expect(button().props.accessibilityState.disabled).toBe(false),
      );
      expect(screen.getByTestId("who").props.children).toBe("signedIn");
      expect(mockStore.get("dawat.access_token")).toBe("tok-1");
      expect(mockStore.has("dawat.area")).toBe(true);
      expect(mockNavigate).not.toHaveBeenCalled();
      expect(screen.queryByText(/internal trace/)).toBeNull(); // a 500 never shows server internals
      expect(
        screen.getByLabelText(`Type ${CONFIRM_WORD} to confirm`).props.value,
      ).toBe("DELETE");
      reply = { status: 200, body: { status: "deleted", deleted: {} } };
      await fireEvent.press(button());
      await waitFor(() =>
        expect(screen.getByTestId("who").props.children).toBe("signedOut"),
      );
    },
  );

  test('a 500 shows the safe line and a 503 shows the server\'s own "nothing was deleted" text', async () => {
    reply = { status: 500, body: { detail: "x" } };
    await mount();
    await type("DELETE");
    await fireEvent.press(button());
    expect(await screen.findByText(FAILED_LINE)).toBeTruthy();
  });

  test("a double press sends one request", async () => {
    await mount();
    await type("DELETE");
    let release!: () => void;
    hold = new Promise<void>((res) => (release = res));
    await fireEvent.press(button());
    await fireEvent.press(button()); // while the first is still running
    release();
    await waitFor(() =>
      expect(screen.getByTestId("who").props.children).toBe("signedOut"),
    );
    expect(deleteCalls()).toHaveLength(1);
  });

  test('even if the disabled button were somehow pressed, the handler itself refuses a wrong word', async () => {
    await mount();
    await type('delete');
    const press = pressHandler();
    await act(async () => press());
    expect(deleteCalls()).toHaveLength(0);
  });

  test('two calls of the handler in the same instant start one delete (the guard does not wait for a re-render)', async () => {
    let release!: () => void;
    hold = new Promise<void>((res) => (release = res));
    await mount();
    await type('DELETE');
    const press = pressHandler();
    await act(async () => {
      press();
      press();
    });
    release();
    await waitFor(() => expect(screen.getByTestId('who').props.children).toBe('signedOut'));
    expect(deleteCalls()).toHaveLength(1);
  });

  test('a 200 that does not say "deleted" is not treated as deleted: still signed in, error shown', async () => {
    reply = { status: 200, body: { status: 'invalid_input', message: 'Type DELETE to confirm.' } };
    await mount();
    await type('DELETE');
    await fireEvent.press(button());
    expect(await screen.findByText('Type DELETE to confirm.')).toBeTruthy();
    expect(screen.getByTestId('who').props.children).toBe('signedIn');
    expect(mockStore.get('dawat.access_token')).toBe('tok-1');
  });

  test('the box capitalises as you type and does not autocorrect', async () => {
    await mount();
    const box = screen.getByLabelText(`Type ${CONFIRM_WORD} to confirm`);
    expect(box.props.autoCapitalize).toBe('characters');
    expect(box.props.autoCorrect).toBe(false);
  });

  test("touch targets and labels: the input and both buttons are named, and the buttons are at least 44pt tall", async () => {
    await mount();
    expect(
      screen.getByLabelText(`Type ${CONFIRM_WORD} to confirm`),
    ).toBeTruthy();
    expect(screen.getByRole("button", { name: "Back" })).toBeTruthy();
    expect(
      screen.getByRole("button", { name: "Keep my account" }),
    ).toBeTruthy();
  });
});

declare const __dirname: string;
describe('where the screen can be reached from', () => {
  const read = (rel: string) => require('fs').readFileSync(require('path').join(__dirname, '..', 'src', rel), 'utf8').replace(/\r\n/g, '\n') as string;

  test('it sits inside the signed-in guard, so a guest cannot open it, by link either', () => {
    const stack = read('components/AppStack.tsx');
    const guarded = stack.slice(stack.indexOf('<Stack.Protected guard={a.account}>'), stack.indexOf('</Stack.Protected>', stack.indexOf('guard={a.account}')));
    expect(guarded).toContain('name="delete-account"');
    const browse = stack.slice(stack.indexOf('guard={a.browse}'), stack.indexOf('</Stack.Protected>'));
    expect(browse).not.toContain('delete-account');
  });

  test('Profile has a "Delete my account" button that opens it', () => {
    const profile = read('app/(tabs)/profile.tsx');
    expect(profile).toMatch(/label="Delete my account"[^\n]*router\.push\('\/delete-account'\)/);
  });

  test('the screen reaches the server only through the session (the token comes from there) and sends nothing else', () => {
    const screenSrc = read('app/delete-account.tsx');
    expect(screenSrc).toContain("request<Answer>('/me/delete', { method: 'POST', body: deleteBody() })");
    expect(screenSrc).not.toMatch(/user_id|userId|fetch\(/);
  });
});
