import { router } from 'expo-router';
import { IntroScreen } from '@/components/IntroScreen';

/** The welcome note again, from Profile → About Dawat. */
export default function Intro() {
  return <IntroScreen label="Close" onDone={() => (router.canGoBack() ? router.back() : router.replace('/'))} />;
}
