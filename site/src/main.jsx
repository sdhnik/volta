import { render } from 'preact';
import '@fontsource/manrope/500.css';
import '@fontsource/manrope/600.css';
import '@fontsource/manrope/700.css';
import '@fontsource/manrope/800.css';
import './styles.css';
import { App } from './app.jsx';

const root = document.getElementById('app');
root.textContent = ''; // статичний лоадер з index.html; далі той самий малює застосунок
render(<App />, root);

if ('serviceWorker' in navigator && !import.meta.env.DEV) {
  navigator.serviceWorker.register('./sw.js').catch((e) => console.warn('service worker', e));
}
