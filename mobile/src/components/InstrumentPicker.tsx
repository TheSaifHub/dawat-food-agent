import { Pressable, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { AppText } from './AppText';
import { Chip } from './Chip';
import { Card } from './BillParts';
import { INSTRUMENTS, type Instrument, type Method } from '@/lib/cardPayments';
import { MIN_TARGET, colors } from '@/theme/tokens';

/**
 * Card or UPI, then one of the FIXED test values. There is no text field: a real card number cannot be typed, stored or
 * sent. Shared by the payment screen and the Add money sheet so both offer exactly the same test values.
 */
export function InstrumentPicker({ method, picked, onMethod, onPick }: { method: Method; picked: Instrument; onMethod: (m: Method) => void; onPick: (i: Instrument) => void }) {
  const list = INSTRUMENTS.filter((i) => i.method === method);
  return (
    <>
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <Chip label="Card" selected={method === 'card'} onPress={() => onMethod('card')} />
        <Chip label="UPI" selected={method === 'upi'} onPress={() => onMethod('upi')} />
      </View>
      <Card>
        <AppText weight={700}>Choose a test {method === 'card' ? 'card' : 'UPI id'}</AppText>
        {list.map((i) => (
          <Pressable
            key={i.id}
            accessibilityRole="radio"
            accessibilityState={{ checked: picked.id === i.id }}
            accessibilityLabel={`${i.label}, ${i.hint}`}
            onPress={() => onPick(i)}
            style={{ minHeight: MIN_TARGET, flexDirection: 'row', alignItems: 'center', gap: 10 }}
          >
            <Ionicons name={picked.id === i.id ? 'radio-button-on' : 'radio-button-off'} size={22} color={colors.navy} />
            <View style={{ flex: 1 }}>
              <AppText weight={600}>{i.label}</AppText>
              <AppText variant="caption" color={colors.muted}>
                {i.hint}
              </AppText>
            </View>
          </Pressable>
        ))}
        <AppText variant="caption" color={colors.muted}>
          Only these fixed test values work. No card details are typed, saved or sent.
        </AppText>
      </Card>
    </>
  );
}

/** The first test instrument of a method (what choosing the Card or UPI chip selects). */
export const firstOf = (m: Method): Instrument => INSTRUMENTS.find((i) => i.method === m)!;
