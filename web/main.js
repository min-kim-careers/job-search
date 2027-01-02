import './app.css'
import { mount } from 'svelte'
import App from './App.svelte'

const start = () => mount(App, { target: document.body })

// the public demo (vite build --mode demo) answers its own requests. The real app never includes this
if (import.meta.env.MODE === 'demo') import('./demo/server.js').then(start)
else start()
