import { useEffect, useState, type FormEvent } from 'react';
import { ArrowRight, X } from 'lucide-react';
import { BeamMascot, type BeamMood } from './Brand';

type Context = { summary: string; why?: string; evidence: string[]; next?: string };
type Message = { from: 'beam' | 'you'; text: string };

export default function BeamAssistant({ context, mood }: { context: Context; mood: BeamMood }) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState('');
  const [messages, setMessages] = useState<Message[]>([]);

  useEffect(() => {
    setMessages([{ from: 'beam', text: context.summary || 'Search or scan a topic and I can explain the evidence BotherHub has loaded.' }]);
  }, [context.summary]);

  const reply = (question: string) => {
    const q = question.toLowerCase();
    if (q.includes('evidence') || q.includes('source') || q.includes('link')) {
      return context.evidence.length ? context.evidence.join('\n') : 'There are no source links loaded on this screen yet.';
    }
    if (q.includes('why') || q.includes('matter') || q.includes('impact')) {
      return context.why || context.summary || 'There is not enough observed context on this screen to explain why it matters.';
    }
    if (q.includes('watch') || q.includes('next') || q.includes('action')) {
      return context.next || 'Run a scan when you want to check your saved contexts again.';
    }
    return context.summary || 'Search or scan a topic and I can explain the evidence BotherHub has loaded.';
  };

  const ask = (question: string) => {
    const text = question.trim();
    if (!text) return;
    setMessages((current) => [...current, { from: 'you', text }, { from: 'beam', text: reply(text) }]);
    setDraft('');
  };

  const submit = (event: FormEvent) => { event.preventDefault(); ask(draft); };

  return <div className="beam-assistant">
    {open && <section className="beam-panel" role="dialog" aria-label="Ask Beam about this page">
      <header className="beam-panel-head"><BeamMascot mood={mood} size={52} /><div><b>Ask Beam</b><small>Explains the context on this screen</small></div><button aria-label="Close Beam" onClick={() => setOpen(false)}><X size={17}/></button></header>
      <div className="beam-messages" aria-live="polite">{messages.map((message, i) => <p className={`beam-message ${message.from}`} key={`${i}-${message.from}`}>{message.text}</p>)}</div>
      <div className="beam-prompts"><button onClick={() => ask('What changed?')}>What changed?</button><button onClick={() => ask('Show evidence')}>Show evidence</button><button onClick={() => ask('What should I watch next?')}>What next?</button></div>
      <form className="beam-input" onSubmit={submit}><input aria-label="Ask Beam" value={draft} onChange={(event) => setDraft(event.target.value)} placeholder="Ask about this page…"/><button aria-label="Send question" disabled={!draft.trim()}><ArrowRight size={16}/></button></form>
      <p className="beam-honesty">Uses the information loaded here. It will not guess beyond the evidence.</p>
    </section>}
    <button className={`beam-launcher${open ? ' is-open' : ''}`} aria-label={open ? 'Close Ask Beam' : 'Ask Beam'} aria-expanded={open} onClick={() => setOpen((value) => !value)}><BeamMascot mood={mood} size={44}/><span>Ask Beam</span></button>
  </div>;
}
