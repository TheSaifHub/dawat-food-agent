import { useState } from 'react';
import { ActivityIndicator, Pressable, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { AppText } from './AppText';
import { Button } from './Button';
import { VegMark } from './MenuParts';
import { IllustrativeNote, ZoomableFoodImage } from './FoodImage';
import { foodVisual } from '@/lib/photos';
import { BillRow, rupees } from './BillParts';
import { MIN_TARGET, colors, radii } from '@/theme/tokens';
import { splitCartLink, stepLine, stepOutcome, type Card, type CardLine, type Choices, type PlanOption, type Step } from '@/lib/chat';
import { billGroups, type BillGroup } from '@/lib/cardbills';
import { haptic } from '@/lib/haptics';
import { parseMarkdown, plainMarkdown } from '@/lib/markdown';
import type { ChatMessage } from '@/lib/chat-context';
import { WALLET_LABEL } from '@/lib/wallet';

/** The words a card button sends. Exactly these two, whatever the label says. */
export const YES = 'Yes';
export const NO = 'No';

/**
 * The message text: **bold** and line breaks only (lib/markdown.ts). Never a link, never HTML.
 * The children are a flat list of strings and bold runs (no Fragment): AppText reads plain strings to pick the Telugu font.
 */
function RichText({ text, color }: { text: string; color: string }) {
  const children: (string | React.ReactElement)[] = [];
  parseMarkdown(text).forEach((runs, i) => {
    if (i > 0) children.push('\n');
    runs.forEach((r, j) =>
      children.push(
        r.bold ? (
          <AppText key={`${i}-${j}`} weight={700} color={color} verbatim>
            {r.text}
          </AppText>
        ) : (
          r.text
        ),
      ),
    );
  });
  return (
    <AppText color={color} selectable verbatim>
      {children}
    </AppText>
  );
}

export function Bubble({ m }: { m: Extract<ChatMessage, { role: 'user' | 'assistant' }> }) {
  const mine = m.role === 'user';
  return (
    <View
      accessible
      accessibilityLabel={`${mine ? 'You' : 'Dawat AI'}: ${plainMarkdown(m.text)}`}
      style={{
        alignSelf: mine ? 'flex-end' : 'flex-start',
        maxWidth: '88%',
        backgroundColor: mine ? colors.navy : colors.card,
        borderRadius: radii.md,
        paddingHorizontal: 14,
        paddingVertical: 10,
      }}
    >
      <RichText text={m.text} color={mine ? colors.white : colors.ink} />
    </View>
  );
}

/** Shown once in a chat, under the first reply in a language no native speaker has checked yet. */
export function PreviewNote({ name }: { name: string }) {
  return (
    <AppText variant="caption" color={colors.muted} verbatim>
      {`${name} is a preview: a ${name} speaker has not checked it yet.`}
    </AppText>
  );
}

export function Notice({ text, tone, onCart }: { text: string; tone: 'info' | 'error'; onCart?: () => void }) {
  // A limit notice names the Cart tab: those two words become a link to it (only when the screen gave us somewhere to go).
  const parts = onCart ? splitCartLink(text) : null;
  return (
    <View style={{ alignSelf: 'stretch', backgroundColor: tone === 'error' ? colors.coralTint : colors.butter, borderRadius: radii.sm, padding: 10 }} accessibilityLiveRegion="polite">
      {parts ? (
        <AppText weight={600}>
          {parts.before}
          <Text accessibilityRole="link" accessibilityLabel="Open the Cart tab" onPress={onCart} style={{ color: colors.navy, textDecorationLine: 'underline', fontWeight: '800' }}>
            Cart tab
          </Text>
          {parts.after}
        </AppText>
      ) : (
        <AppText weight={600}>{text}</AppText>
      )}
    </View>
  );
}

function StepRow({ s }: { s: Step }) {
  const o = stepOutcome(s);
  return (
    <View style={{ flexDirection: 'row', gap: 8, alignItems: 'flex-start' }}>
      <Ionicons name={o.good ? 'checkmark-circle' : 'alert-circle'} size={16} color={colors.navy} style={{ marginTop: 2 }} />
      <AppText variant="caption" style={{ flex: 1 }}>
        {stepLine(s)} · {o.text}
      </AppText>
    </View>
  );
}

/** The live "Dawat AI is thinking" panel: one row per tool step, as each one arrives. */
export function ThinkingPanel({ steps, slow }: { steps: Step[]; slow: boolean }) {
  return (
    <View style={{ alignSelf: 'stretch', backgroundColor: colors.sky, borderRadius: radii.md, padding: 12, gap: 8 }} accessibilityLiveRegion="polite">
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
        <ActivityIndicator color={colors.navy} />
        <AppText weight={700}>{slow && steps.length === 0 ? 'Waking up Dawat AI…' : 'Dawat AI is thinking…'}</AppText>
      </View>
      {steps.map((s) => (
        <StepRow key={s.step} s={s} />
      ))}
    </View>
  );
}

/** After the reply the steps fold into one line that opens on tap. */
export function StepsSummary({ steps }: { steps: Step[] }) {
  const [open, setOpen] = useState(false);
  if (steps.length === 0) return null;
  return (
    <View style={{ alignSelf: 'flex-start', gap: 6 }}>
      <Pressable
        accessibilityRole="button"
        accessibilityState={{ expanded: open }}
        accessibilityLabel={`How Dawat AI got this, ${steps.length} ${steps.length === 1 ? 'step' : 'steps'}`}
        onPress={() => setOpen(!open)}
        style={{ minHeight: MIN_TARGET, flexDirection: 'row', alignItems: 'center', gap: 6 }}
      >
        <Ionicons name={open ? 'chevron-down' : 'chevron-forward'} size={16} color={colors.navy} />
        <AppText variant="caption" weight={600} color={colors.navy}>
          How Dawat AI got this · {steps.length} {steps.length === 1 ? 'step' : 'steps'}
        </AppText>
      </Pressable>
      {open ? (
        <View style={{ backgroundColor: colors.card, borderRadius: radii.sm, padding: 10, gap: 6 }}>
          {steps.map((s) => (
            <StepRow key={s.step} s={s} />
          ))}
        </View>
      ) : null}
    </View>
  );
}

function Lines({ lines, showRestaurant = true }: { lines: CardLine[]; showRestaurant?: boolean }) {
  const visuals = lines.map((l) => foodVisual({ name: l.name, isVeg: l.is_veg }));
  const photos = visuals.filter((v) => v.kind === 'photo').length;
  return (
    <View style={{ gap: 6 }}>
      {lines.map((l, i) => (
        <View key={`${l.name}-${i}`} style={{ flexDirection: 'row', gap: 8, alignItems: 'center' }}>
          <ZoomableFoodImage visual={visuals[i]} size={40} alt={l.name} />
          {l.is_veg !== null ? <VegMark isVeg={l.is_veg} withLabel={false} /> : null}
          <AppText style={{ flex: 1 }}>
            {l.qty} × {l.name}
            {showRestaurant && l.restaurant ? ` (${l.restaurant})` : ''}
          </AppText>
          {l.line_total !== null ? <AppText weight={600}>{rupees(l.line_total)}</AppText> : null}
        </View>
      ))}
      {photos > 0 ? <IllustrativeNote plural={photos > 1} /> : null}
    </View>
  );
}

/**
 * An order card for several restaurants: each restaurant's lines and its own bill, then the grand total. Every figure is
 * the server's; nothing is added up here. Falls back to the plain layout (null) when the bills don't line up with the lines.
 */
function BillsBody({ groups }: { groups: BillGroup[] }) {
  return (
    <>
      <AppText variant="caption" color={colors.muted}>
        {groups.length} restaurants · {groups.length} orders · one payment
      </AppText>
      {groups.map(({ bill, lines }) => (
        <View key={bill.branch_id} style={{ gap: 6, borderTopWidth: 1, borderTopColor: colors.surface, paddingTop: 8 }}>
          <AppText weight={800}>{bill.branch_label ? `${bill.restaurant} · ${bill.branch_label}` : bill.restaurant}</AppText>
          <Lines lines={lines} showRestaurant={false} />
          <BillRow label="Items" value={rupees(bill.items_total)} />
          <BillRow label={bill.free_delivery ? 'Delivery (free)' : 'Delivery'} value={rupees(bill.delivery_fee)} />
          <BillRow label="GST" value={rupees(bill.taxes)} />
          <BillRow label="Restaurant total" value={rupees(bill.total)} bold />
        </View>
      ))}
    </>
  );
}

function OrderOrPlanBody({ card }: { card: Extract<Card, { kind: 'order' | 'plan' }> }) {
  const groups = card.kind === 'order' ? billGroups(card.bills, card.lines) : null;
  const detailed = groups !== null;
  return (
    <>
      {groups ? <BillsBody groups={groups} /> : <Lines lines={card.lines} />}
      {card.kind === 'plan' && card.replace ? <AppText weight={700}>This replaces everything now in your cart.</AppText> : null}
      {card.kind === 'plan' && card.nonveg.length > 0 ? (
        <AppText>Includes non-veg: {card.nonveg.join(', ')}{card.saved_diet ? ` (you saved ${card.saved_diet})` : ''}.</AppText>
      ) : null}
      {card.deliver_to ? <AppText>Delivering to {card.deliver_to}</AppText> : null}
      <AppText weight={800}>{detailed ? 'Grand total' : 'Total'} {rupees(card.grand_total)}</AppText>
    </>
  );
}

function cardTitle(c: Card): string {
  switch (c.kind) {
    case 'order':
      return 'Confirm this order?';
    case 'plan':
      return c.label ? `Add “${c.label}” to your cart?` : 'Add this plan to your cart?';
    case 'diet':
      return 'Add this anyway?';
    case 'preference':
      return 'Save this preference?';
    case 'remove':
      return 'Remove from your cart?';
    case 'delivery':
      return 'Change where to deliver?';
  }
}

/**
 * A confirmation card from the backend. Yes and No send those exact words through the chat like any message. They are
 * only usable while this card is the one under the latest reply (`active`).
 */
export function CardView({ card, cardText, active, onAnswer }: { card: Card; cardText: string | null; active: boolean; onAnswer: (word: string) => void }) {
  return (
    <View
      style={{ alignSelf: 'stretch', backgroundColor: colors.butter, borderRadius: radii.md, padding: 14, gap: 10, opacity: active ? 1 : 0.7 }}
      accessibilityLabel={cardText ?? cardTitle(card)}
    >
      <AppText weight={800} variant="title">
        {cardTitle(card)}
      </AppText>
      {card.kind === 'order' || card.kind === 'plan' ? <OrderOrPlanBody card={card} /> : null}
      {card.kind === 'diet' ? (
        <>
          {card.items.map((i, k) => (
            <AppText key={`${i.name}-${k}`}>{i.qty} × {i.name}</AppText>
          ))}
          {card.saved_diet ? <AppText>You saved {card.saved_diet}. Is this for someone else?</AppText> : null}
        </>
      ) : null}
      {card.kind === 'preference' ? <AppText>{card.label}</AppText> : null}
      {card.kind === 'remove'
        ? card.items.map((i, k) => (
            <AppText key={`${i.name}-${k}`}>{i.qty === null ? 'All' : i.qty} × {i.name}</AppText>
          ))
        : null}
      {card.kind === 'delivery' ? <AppText>Deliver to {card.area}</AppText> : null}
      {active ? (
        <View style={{ flexDirection: 'row', gap: 10 }}>
          <Button label="Yes" onPress={() => {
              haptic('yes');
              onAnswer(YES);
            }} style={{ flex: 1 }} accessibilityLabel={`Yes. ${cardTitle(card)}`} />
          <Button label="No" variant="secondary" onPress={() => {
              haptic('no');
              onAnswer(NO);
            }} style={{ flex: 1 }} accessibilityLabel={`No. ${cardTitle(card)}`} />
        </View>
      ) : (
        <AppText variant="caption" color={colors.muted}>
          This question has passed. Ask again if you still want it.
        </AppText>
      )}
    </View>
  );
}

/** Up to three plan options from this turn. Choosing one sends a message naming its label (the contract). */
export function PlanOptions({ plans, active, onPick }: { plans: PlanOption[]; active: boolean; onPick: (label: string) => void }) {
  return (
    <View style={{ alignSelf: 'stretch', gap: 10 }}>
      {plans.map((p) => (
        <View key={p.plan_id} style={{ backgroundColor: colors.card, borderRadius: radii.md, padding: 14, gap: 8, borderWidth: 1.5, borderColor: colors.sky, opacity: active ? 1 : 0.7 }}>
          <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
            <AppText weight={800} variant="title" style={{ flex: 1 }}>
              {p.label}
            </AppText>
            <AppText weight={800}>{rupees(p.grand_total)}</AppText>
          </View>
          {p.restaurants.map((r) => (
            <View key={r.branch_id} style={{ gap: 4 }}>
              <AppText weight={700}>
                {r.restaurant} · {r.branch_label}
              </AppText>
              {r.items.map((i, k) => (
                <View key={`${i.name}-${k}`} style={{ flexDirection: 'row', gap: 8, alignItems: 'center' }}>
                  <ZoomableFoodImage visual={foodVisual({ name: i.name, isVeg: i.is_veg })} size={40} alt={i.name} />
                  <VegMark isVeg={i.is_veg} withLabel={false} />
                  <AppText style={{ flex: 1 }}>
                    {i.qty} × {i.name}
                  </AppText>
                  <AppText weight={600}>{rupees(i.line_total)}</AppText>
                </View>
              ))}
              <AppText variant="caption" color={colors.muted}>
                Delivery {r.free_delivery ? 'free' : rupees(r.delivery_fee)} · GST {rupees(r.taxes)}
              </AppText>
            </View>
          ))}
          {p.restaurants.some((r) => r.items.some((i) => foodVisual({ name: i.name, isVeg: i.is_veg }).kind === 'photo')) ? <IllustrativeNote plural /> : null}
          {p.diet_note ? <AppText variant="caption">{p.diet_note}</AppText> : null}
          {p.budget_left !== null ? (
            <AppText variant="caption" color={colors.muted}>
              {rupees(p.budget_left)} of your budget left
            </AppText>
          ) : null}
          {active ? <Button label={`Choose ${p.label}`} variant="secondary" onPress={() => onPick(p.label)} /> : null}
        </View>
      ))}
    </View>
  );
}

/**
 * A numbered list under a reply (v1.1). The numbers, names and prices are the server's own, from its search results; the server also
 * resolves the number the user sends. Tapping a row sends its number as an ordinary message ("2"). Never an id, never a price.
 */
export function ChoiceList({ choices, active, onPick }: { choices: Choices; active: boolean; onPick: (n: number) => void }) {
  const dishes = choices.kind === 'dishes';
  return (
    <View testID="choice-list" style={{ alignSelf: 'stretch', backgroundColor: colors.card, borderRadius: radii.md, padding: 8, gap: 4, borderWidth: 1.5, borderColor: colors.sky, opacity: active ? 1 : 0.7 }}>
      <AppText variant="caption" color={colors.muted} style={{ paddingHorizontal: 6, paddingTop: 4 }}>
        {active ? 'Tap one, or reply with its number' : 'Earlier options'}
      </AppText>
      {choices.items.map((it) => {
        const title = dishes ? it.name : it.restaurant;
        const where = dishes ? [it.restaurant, it.branch_label].filter(Boolean).join(' · ') : (it.branch_label ?? it.area ?? '');
        const price = dishes && typeof it.price === 'number' ? rupees(it.price) : null;
        const label = `Option ${it.n}: ${title}${where ? `, ${where}` : ''}${price ? `, ${price}` : ''}`;
        return (
          <Pressable
            key={it.n}
            accessibilityRole="button"
            accessibilityLabel={label}
            accessibilityState={{ disabled: !active }}
            disabled={!active}
            onPress={() => onPick(it.n)}
            style={{ minHeight: MIN_TARGET, flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 6, paddingHorizontal: 6, borderRadius: radii.sm }}
          >
            <View style={{ width: 28, height: 28, borderRadius: 14, backgroundColor: colors.navy, alignItems: 'center', justifyContent: 'center' }}>
              <AppText weight={800} color={colors.white} variant="caption">
                {it.n}
              </AppText>
            </View>
            {dishes && typeof it.is_veg === 'boolean' ? <VegMark isVeg={it.is_veg} withLabel={false} /> : null}
            <View style={{ flex: 1 }}>
              <AppText weight={700}>{title}</AppText>
              {where ? (
                <AppText variant="caption" color={colors.muted}>
                  {where}
                </AppText>
              ) : null}
            </View>
            {price ? <AppText weight={600}>{price}</AppText> : null}
          </Pressable>
        );
      })}
      {choices.total > choices.items.length ? (
        <AppText variant="caption" color={colors.muted} style={{ paddingHorizontal: 6, paddingBottom: 4 }}>
          Showing {choices.items.length} of {choices.total}. Ask for something more specific to narrow it down.
        </AppText>
      ) : null}
    </View>
  );
}

/** The reply said the user's yes needs payment. The button only opens the payment screen: the app pays nothing from here. */
export function PaymentNote({ total, onPay, wallet }: { total: number; onPay: () => void; wallet?: { balance: number; covers: boolean; shortfall: number } | null }) {
  return (
    <View style={{ alignSelf: 'stretch', backgroundColor: colors.sage, borderRadius: radii.md, padding: 14, gap: 8 }}>
      <AppText weight={800}>Confirmed: {rupees(total)}</AppText>
      <AppText>Next: pay with a test payment. No real money moves, and nothing is ordered until you pay.</AppText>
      {wallet ? (
        <AppText accessibilityLabel={`${WALLET_LABEL} The test wallet has ${rupees(wallet.balance)}.`}>
          {wallet.covers
            ? `Your test wallet has ${rupees(wallet.balance)}, enough for this order. You choose how to pay on the next screen.`
            : `Your test wallet has ${rupees(wallet.balance)}, which is ${rupees(wallet.shortfall)} short. On the next screen you can add money or pay by card or UPI.`}{' '}
          {WALLET_LABEL}
        </AppText>
      ) : null}
      <Button label={`Pay ${rupees(total)}`} onPress={onPay} />
    </View>
  );
}
