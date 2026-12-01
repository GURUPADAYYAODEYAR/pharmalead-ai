import React, { useEffect, useRef, useState } from 'react';
import { Bot, Building2, MessageCircle, RotateCcw, Send, Sparkles } from 'lucide-react';

const prompts = [
  'Which leads should I follow up on first?',
  'Which opportunities are stalled?',
  'Explain the score and recommend a next step.',
];

export default function Chatbot({leads, config, request, openLead}) {
  const [keyInput,setKeyInput]=useState('');
  const [browserConnection,setBrowserConnection]=useState(config);
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState('');
  const [scope, setScope] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const scroller = useRef(null);
  const input = useRef(null);
  const currentLead = leads.find(lead => String(lead.id) === scope);
  const connection = config?.browser ? browserConnection : config;
  const ready = connection?.ready;
  const canSend = Boolean(ready || config?.browser);

  async function changeKey(key) {
    try {
      const updated=await request('/chat/connect',{key});
      setBrowserConnection(updated);
      setKeyInput('');
      reset();
    } catch(error){setError(error.message);}
  }
  const previous = messages.at(-1);
  useEffect(() => {
    if (!config?.browser) return;
    let active = true;
    request('/config').then(result => { if (active) setBrowserConnection(result.chat); }).catch(()=>{});
    return () => { active = false; };
  }, [config?.browser, request]);
  useEffect(() => {
    if (scroller.current && messages.length) scroller.current.scrollTop = scroller.current.scrollHeight;
  }, [messages, busy]);

  async function send(value) {
    const content = value.trim();
    if (busy || !canSend || !content) return;
    const turn = {role:'user', content};
    const pending = [...messages, turn];
    setMessages(pending);
    setQuestion('');
    setError('');
    setBusy(true);
    try {
      const output = await request('/chat', {messages:pending.slice(-9).map(({role,content}) => ({role,content})), lead_id:scope ? Number(scope) : null});
      setMessages([...pending, {role:'assistant', content:output.reply, model:output.model, source:output.source, notice:output.provider_notice}]);
    } catch (error) {
      setMessages(messages);
      setQuestion(content);
      setError(error.message);
    } finally {
      setBusy(false);
      input.current?.focus();
    }
  }

  function reset() {
    setMessages([]);
    setQuestion('');
    setError('');
    input.current?.focus();
  }

  return <>
    <div className="view-title chat-title"><div><h1>Sales chatbot</h1><p>Ask about leads, routing decisions, and follow-up priorities.</p></div><span className={'chat-provider '+(ready?'online':'')}><i/> {ready?'OpenRouter connected':config?.browser?'Workspace answers available':'OpenRouter setup needed'}</span></div>
    <section className="card chat-card" aria-label="Sales chat">
      <header className="chat-toolbar">
        <div><span className="chat-avatar"><Bot size={20}/></span><div><strong>PharmaLead assistant</strong><small>{config?.model || 'OpenRouter'}</small></div></div>
        <div><label><span className="sr-only">Chat context</span><select aria-label="Chat context" value={scope} disabled={busy} onChange={event=>{setScope(event.target.value);reset();}}><option value="">My accessible leads</option>{leads.map(lead=><option value={lead.id} key={lead.id}>{lead.organization} · #{lead.id}</option>)}</select></label><button type="button" className="icon-button" aria-label="Start a new chat" title="Start a new chat" onClick={reset} disabled={busy}><RotateCcw size={18}/></button></div>
      </header>
      {config?.browser&&<div className="chat-key">
        {ready?<button className="button secondary" type="button" disabled={busy} onClick={()=>changeKey('')}>Disconnect OpenRouter</button>
          :<form onSubmit={event=>{event.preventDefault();changeKey(keyInput);}}><label>OpenRouter API key<input type="password" autoComplete="off" value={keyInput} onChange={event=>setKeyInput(event.target.value)} /></label><button className="button secondary" disabled={!keyInput.trim()}>Connect key</button><small>Optional for live AI replies. The key stays in this tab until refresh or sign-out. Questions and relevant demo lead details go to OpenRouter.</small></form>}
      </div>}
      {currentLead && <div className="chat-context"><Building2 size={15}/> Using lead #{currentLead.id} <button className="text-button" onClick={()=>openLead(currentLead.id)}>{currentLead.organization}</button></div>}
      <div className="chat-messages" ref={scroller} role="log" aria-live="polite" aria-label="Chat messages">
        {!messages.length && <div className="chat-empty"><span className="chat-avatar"><Sparkles size={24}/></span><h2>What would you like to know?</h2><p>Review the pipeline, understand a score, or prepare your next follow-up.</p><div className="chat-prompts">{prompts.map(prompt=><button key={prompt} type="button" onClick={()=>send(prompt)} disabled={!canSend}><MessageCircle size={15}/>{prompt}</button>)}</div></div>}
        {messages.map((message,index)=><div className={'chat-turn '+message.role} key={index}>{message.role==='assistant'&&<span className="chat-avatar"><Bot size={17}/></span>}<div><p>{message.content}</p>{message.source==='workspace'?<small>{message.notice?'Workspace answer · live AI unavailable':'Workspace answer'}</small>:message.model&&<small>{message.model}</small>}</div></div>)}
        {busy&&previous?.role==='user'&&<div className="chat-turn assistant"><span className="chat-avatar"><Bot size={17}/></span><div><p>Thinking…</p></div></div>}
      </div>
      <form className="chat-form" onSubmit={event=>{event.preventDefault();send(question);}}>
        {!ready && !config?.browser && <p className="chat-setup" role="status">Add OPENROUTER_API_KEY to the server environment to enable chat.</p>}
        {error && <div className="form-error chat-retry" role="alert"><span>{error}</span>{canSend&&question.trim()&&<button className="button secondary" type="button" onClick={()=>send(question)}>Retry reply</button>}</div>}
        <div className="chat-input"><label className="sr-only" htmlFor="chat-message">Ask a sales question</label><textarea id="chat-message" ref={input} rows={2} maxLength={1600} disabled={!canSend || busy} value={question} onChange={event=>setQuestion(event.target.value)} onKeyDown={event=>{if(event.key==='Enter'&&!event.shiftKey&&!event.nativeEvent.isComposing){event.preventDefault();send(question);}}} placeholder="Ask about a lead or your pipeline…"/><button type="submit" className="button primary" aria-label="Send message" disabled={!canSend||busy||!question.trim()}><Send size={17}/><span>Send</span></button></div>
        <small>Read-only assistance. Review suggestions before using them.</small>
      </form>
    </section>
  </>;
}
