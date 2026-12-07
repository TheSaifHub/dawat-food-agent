import { Modal } from 'react-native';
import { ConfirmNameForm } from './ConfirmNameForm';

/**
 * "Confirm your name" as a modal over whatever screen the user was on (C3), so the screen underneath, and the dish they
 * were about to add, are still there when they are done. It cannot be dismissed: Android Back does nothing here, and the
 * form has a "Sign out" link as the way out. The modal goes away by itself when the session says the name is confirmed.
 */
export function NameModal() {
  return (
    <Modal visible animationType="slide" onRequestClose={() => {}} accessibilityViewIsModal statusBarTranslucent navigationBarTranslucent>
      <ConfirmNameForm />
    </Modal>
  );
}
