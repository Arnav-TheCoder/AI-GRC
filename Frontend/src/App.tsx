import { useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  ShieldCheck, LayoutDashboard, Plus, BrainCircuit, Database, MessageSquare,
  FileText, Settings, Search, Bell, ArrowRight, UploadCloud, CheckCircle2,
  AlertCircle, FileArchive, X, LoaderCircle, Activity
} from 'lucide-react'
import { api, authHeaders } from './api'

type Assessment = {
  id: number; company_name: string; model_name: string; model_type: string;
  intended_use: string; deployment_context: string; status: string;
  created_at: string; uploads: { id: number; upload_kind: string; original_filename: string;
    size_bytes: number; inspection: Record<string, unknown> }[];
  findings?: { id: number; framework: string; function: string; category: string; title: string; status: string; severity: string; evidence: string; rationale: string; source_type: string }[]
}
type FormState = {
  company_name: string; model_name: string; model_type: string;
  intended_use: string; deployment_context: string
}
const initialForm: FormState = {
  company_name: '', model_name: '', model_type: 'Machine Learning',
  intended_use: '', deployment_context: ''
}

export default function App() {
  const [items, setItems] = useState<Assessment[]>([])
  const [user, setUser] = useState<any>(null)
  const [authMode, setAuthMode] = useState<'login'|'register'>('login')
  const [authForm, setAuthForm] = useState({full_name:'',email:'',organization:'',password:'',confirm_password:''})
  const [authBusy, setAuthBusy] = useState(false)
  const [authError, setAuthError] = useState('')
  const [selected, setSelected] = useState<Assessment | null>(null)
  const [page, setPage] = useState<'dashboard'|'new'|'detail'>('dashboard')
  const [form, setForm] = useState(initialForm)
  const [modelFile, setModelFile] = useState<File | null>(null)
  const [datasets, setDatasets] = useState<Record<string, File | null>>({training:null, validation:null, test:null})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [apiOnline, setApiOnline] = useState(false)
  const [agentQuestions, setAgentQuestions] = useState<any[]>([])
  const [agentProgress, setAgentProgress] = useState({answered:0,total:0,open:0,follow_ups:0,evidence_gaps:0,complete:false,progress_percent:0})
  const [risks, setRisks] = useState<any[]>([])
  const [answers, setAnswers] = useState<Record<number,string>>({})
  const [evidenceNotes, setEvidenceNotes] = useState<Record<number,string>>({})
  const API_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'

  async function refresh() {
    try { setItems(await api.listAssessments()); setApiOnline(true) }
    catch { setApiOnline(false) }
  }
  useEffect(() => { if (localStorage.getItem('sentinelx_token')) api.me().then((u:any)=>{setUser(u); refresh()}).catch(()=>{setUser(null)}) }, [])
  async function submitAuth(e: FormEvent) {
    e.preventDefault(); setAuthError(''); if(authMode==='register' && authForm.password!==authForm.confirm_password){setAuthError('Passwords do not match.');return} setAuthBusy(true)
    try { const payload = authMode==='register' ? {full_name:authForm.full_name,email:authForm.email,organization:authForm.organization,password:authForm.password} : {email:authForm.email,password:authForm.password}; const result:any = authMode==='register' ? await api.register(payload) : await api.login(payload); localStorage.setItem('sentinelx_token',result.access_token); localStorage.setItem('sentinelx_user',JSON.stringify(result.user)); setUser(result.user); await refresh() }
    catch(err) { setAuthError(err instanceof Error ? err.message : 'Authentication failed.') } finally { setAuthBusy(false) }
  }
  function logout() { localStorage.removeItem('sentinelx_token'); localStorage.removeItem('sentinelx_user'); setUser(null); setItems([]); setSelected(null); setPage('dashboard') }
  const totalUploads = useMemo(() => items.reduce((n, a) => n + a.uploads.length, 0), [items])

  function update<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm(old => ({...old, [key]: value}))
  }

  async function create() {
    setError(''); setNotice('')
    if (!form.company_name.trim() || !form.model_name.trim() || !form.intended_use.trim()) {
      setError('Please complete company name, model name and intended use.'); return
    }
    if (!modelFile) { setError('Please upload the model ZIP file.'); return }
    if (modelFile.size > 100 * 1024 * 1024) { setError('Model ZIP must be 100 MB or smaller.'); return }
    setBusy(true)
    try {
      const created = await api.createAssessment(form) as Assessment
      await api.uploadModel(created.id, modelFile)
      for (const kind of ['training','validation','test']) {
        const file = datasets[kind]
        if (file) await api.uploadDataset(created.id, kind, file)
      }
      const refreshed = await api.listAssessments() as Assessment[]
      setItems(refreshed)
      const latest = refreshed.find(a => a.id === created.id) || created
      setSelected(latest); setPage('detail'); await loadAgent(created.id)
      setNotice('Assessment created and files uploaded successfully.')
      setForm(initialForm); setModelFile(null)
      setDatasets({training:null, validation:null, test:null})
    } catch (e) { setError(e instanceof Error ? e.message : 'Something went wrong.') }
    finally { setBusy(false) }
  }

  async function runAssessment() {
    if (!selected) return
    setBusy(true); setError(''); setNotice('')
    try {
      const updated = await api.runAssessment(selected.id) as Assessment
      setSelected(updated)
      setNotice('Preliminary assessment completed. Review the findings below.')
      await refresh()
    } catch (e) { setError(e instanceof Error ? e.message : 'Assessment could not be run.') }
    finally { setBusy(false) }
  }

  async function loadAgent(id: number) {
    const response = await fetch(`${API_URL}/api/assessments/${id}/agent/start`, {method:'POST',headers:authHeaders()})
    if (!response.ok) throw new Error('Could not load the questioning agent.')
    const data = await response.json()
    setAgentQuestions(data.questions || [])
    setAgentProgress({
      answered:data.answered||0,total:data.total||0,open:data.open||0,
      follow_ups:data.follow_ups||0,evidence_gaps:data.evidence_gaps||0,
      complete:!!data.complete,progress_percent:data.progress_percent||0
    })
    setAnswers(old => ({...old,...Object.fromEntries((data.questions||[]).map((q:any)=>[q.id,q.answer||'']))}))
    setEvidenceNotes(old => ({...old,...Object.fromEntries((data.questions||[]).map((q:any)=>[q.id,q.evidence_note||'']))}))
    const riskResponse = await fetch(`${API_URL}/api/assessments/${id}/risks`,{headers:authHeaders()})
    if (riskResponse.ok) {
      const riskData = await riskResponse.json()
      setRisks(Array.isArray(riskData)?riskData:[])
    }
  }
  async function saveAnswer(qid:number) {
    if(!selected || !answers[qid]?.trim()) return
    const r=await fetch(`${API_URL}/api/assessments/${selected.id}/agent/questions/${qid}/answer`,{
      method:'POST',
      headers:authHeaders({'Content-Type':'application/json'}),
      body:JSON.stringify({answer:answers[qid],evidence_note:evidenceNotes[qid]||''})
    })
    const result = await r.json().catch(()=>({}))
    if(!r.ok) throw new Error(result.detail || 'Could not save answer')
    await loadAgent(selected.id)
    const count = Number(result.follow_ups_added || 0)
    setNotice(count ? `Response saved. ${count} follow-up question${count===1?'':'s'} added using ${result.question_generation || 'the questioning agent'}.` : `Response saved. No further question was needed (${result.question_generation || 'questioning agent'}).`)
  }
  async function generateRisks() {
    if(!selected) return
    const data=await fetch(`${API_URL}/api/assessments/${selected.id}/risks/generate`,{method:'POST',headers:authHeaders()}).then(r=>r.json())
    setRisks(data); setNotice('Risk register generated.')
  }
  async function exportReport(fmt:'pdf'|'docx') {
    if(!selected) return
    const response=await fetch(`${API_URL}/api/assessments/${selected.id}/report/export/${fmt}`,{headers:authHeaders()})
    if(!response.ok) {setError('Report export failed. Install the updated backend requirements.');return}
    const blob=await response.blob(); const url=URL.createObjectURL(blob); const a=document.createElement('a'); a.href=url; a.download=`ai_grc_assessment_${selected.id}.${fmt}`; a.click(); URL.revokeObjectURL(url)
  }
  async function exportFrameworkReport(framework:'eu_ai_act'|'iso_42001'|'india_guidelines',fmt:'pdf'|'docx') {
    if(!selected) return
    const response=await fetch(`${API_URL}/api/assessments/${selected.id}/frameworks/${framework}/report/export/${fmt}`,{headers:authHeaders()})
    if(!response.ok) {setError('Framework report export failed. Check the backend and try again.');return}
    const blob=await response.blob(); const url=URL.createObjectURL(blob); const a=document.createElement('a'); a.href=url; a.download=`${framework}_assessment_${selected.id}.${fmt}`; a.click(); URL.revokeObjectURL(url)
  }

  async function openAssessment(item: Assessment) {
    try { const latest = await fetch(`${import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'}/api/assessments/${item.id}`,{headers:authHeaders()}).then(r => r.json()); setSelected(latest) }
    catch { setSelected(item) }
    setPage('detail')
    try { await loadAgent(item.id) } catch {}
  }

  if (!user) return <div className="auth-shell"><div className="auth-card"><div className="auth-brand"><div className="brand-mark"><ShieldCheck size={23}/></div><div><b>SentinelX</b><small>AI GOVERNANCE · RISK · COMPLIANCE</small></div></div><div className="auth-intro"><span className="eyebrow">SECURE WORKSPACE</span><h1>{authMode==='login'?'Welcome back':'Create your workspace'}</h1><p>{authMode==='login'?'Sign in to continue to your AI assessment workspace.':'Set up your organization account to start managing AI assessments.'}</p></div>{authError && <div className="error">{authError}</div>}<form className="auth-form" onSubmit={submitAuth}>{authMode==='register' && <><label>Full name<input required minLength={2} value={authForm.full_name} onChange={e=>setAuthForm({...authForm,full_name:e.target.value})} placeholder="Your name"/></label><label>Organization<input required minLength={2} value={authForm.organization} onChange={e=>setAuthForm({...authForm,organization:e.target.value})} placeholder="Organization name"/></label></>}<label>Work email<input required type="email" value={authForm.email} onChange={e=>setAuthForm({...authForm,email:e.target.value})} placeholder="name@company.com"/></label><label>Password<input required type="password" minLength={authMode==='register'?10:1} value={authForm.password} onChange={e=>setAuthForm({...authForm,password:e.target.value})} placeholder={authMode==='register'?'At least 10 characters':'Your password'}/></label>{authMode==='register' && <label>Confirm password<input required type="password" value={authForm.confirm_password} onChange={e=>setAuthForm({...authForm,confirm_password:e.target.value})} placeholder="Re-enter your password"/></label>}<button className="primary auth-submit" disabled={authBusy}>{authBusy?'Please wait...':authMode==='login'?'Sign in':'Create account'} <ArrowRight size={16}/></button></form><div className="auth-switch">{authMode==='login'?"Don't have an account?":'Already have an account?'} <button onClick={()=>{setAuthMode(authMode==='login'?'register':'login');setAuthError('')}}>{authMode==='login'?'Create account':'Sign in'}</button></div><div className="auth-foot">Your assessments are private to your account.</div></div></div>
  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><ShieldCheck size={22}/></div><div><b>SentinelX</b><small>ASSESSMENT WORKSPACE</small></div></div>
      <div className="nav-label">WORKSPACE</div>
      <button className={`nav-item ${page==='dashboard'?'active':''}`} onClick={()=>setPage('dashboard')}><LayoutDashboard size={18}/> Dashboard</button>
      <button className={`nav-item ${page==='new'?'active':''}`} onClick={()=>{setPage('new');setError('')}}><Plus size={18}/> New assessment</button>
      <div className="nav-label spaced">ASSESSMENT</div>
      <button className="nav-item muted" onClick={()=>{setNotice('Model package inspection is available inside each assessment.');setPage('dashboard')}}><BrainCircuit size={18}/> Model analysis</button>
      <button className="nav-item muted" onClick={()=>{setNotice('CSV dataset profiles are shown inside each assessment.');setPage('dashboard')}}><Database size={18}/> Datasets</button>
      <button className="nav-item" onClick={()=>{if(selected){setPage('detail');loadAgent(selected.id).catch(e=>setError(e.message))}else setNotice('Open an assessment to start its questioning agent.')}}><MessageSquare size={18}/> Questioning agent</button>
      <button className="nav-item muted" onClick={()=>{setNotice('Open an assessment to view its consolidated report.');setPage('dashboard')}}><FileText size={18}/> Reports</button>
      <div className="sidebar-bottom"><div className={`connection ${apiOnline?'online':'offline'}`}><span/> API {apiOnline?'connected':'not connected'}</div><div className="user-chip"><div className="avatar">{(user.full_name||'U').slice(0,1).toUpperCase()}</div><div><b>{user.full_name}</b><small>{user.organization}</small></div><Settings size={16}/></div></div>
    </aside>

    <main className="main">
      <header className="topbar"><div className="crumb">Workspace <span>/</span> {page==='new'?'New assessment':page==='detail'?'Assessment details':'Dashboard'}</div><div className="top-actions"><div className="search"><Search size={15}/><span>Search assessments</span><kbd>⌘ K</kbd></div><button className="icon-btn" aria-label="Notifications"><Bell size={18}/></button><div className="avatar small">{(user.full_name||'U').slice(0,1).toUpperCase()}</div><button className="text-button" onClick={logout}>Log out</button></div></header>
      <div className="content">
        {notice && <div className="notice"><CheckCircle2 size={16}/>{notice}<button onClick={()=>setNotice('')}><X size={15}/></button></div>}
        {error && <div className="error"><AlertCircle size={16}/>{error}<button onClick={()=>setError('')}><X size={15}/></button></div>}

        {page==='dashboard' && <section>
          <div className="page-heading"><div><div className="eyebrow">OVERVIEW</div><h1>Assessment dashboard</h1><p>Manage AI model governance and risk assessments.</p></div><button className="primary" onClick={()=>{setPage('new');setError('')}}><Plus size={17}/> New assessment</button></div>
          <div className="stats-grid">
            <div className="stat-card"><div className="stat-top"><span>Total assessments</span><LayoutDashboard size={17}/></div><strong>{items.length.toString().padStart(2,'0')}</strong><small>Created in this workspace</small></div>
            <div className="stat-card"><div className="stat-top"><span>Files received</span><Database size={17}/></div><strong>{totalUploads.toString().padStart(2,'0')}</strong><small>Model and dataset uploads</small></div>
            <div className="stat-card"><div className="stat-top"><span>Framework</span><ShieldCheck size={17}/></div><strong className="framework-stat">NIST AI RMF</strong><small>Assessment framework</small></div>
          </div>
          <div className="section-heading"><div><h2>Recent assessments</h2><p>Your latest model submissions</p></div><span className="count-pill">{items.length} total</span></div>
          <div className="table-card">
            {items.length===0 ? <div className="empty"><div className="empty-icon"><FileText size={25}/></div><h3>No assessments yet</h3><p>Create your first assessment to get started.</p><button className="secondary" onClick={()=>setPage('new')}><Plus size={16}/> Create assessment</button></div> :
            <table><thead><tr><th>MODEL / COMPANY</th><th>MODEL TYPE</th><th>STATUS</th><th>CREATED</th><th></th></tr></thead><tbody>{items.map(item=><tr key={item.id} onClick={()=>openAssessment(item)}><td><b>{item.model_name}</b><small>{item.company_name}</small></td><td>{item.model_type}</td><td><span className="status"><span/>{item.status}</span></td><td>{new Date(item.created_at).toLocaleDateString()}</td><td><ArrowRight size={16}/></td></tr>)}</tbody></table>}
          </div>
        </section>}

        {page==='new' && <section>
          <div className="page-heading"><div><div className="eyebrow">NEW SUBMISSION</div><h1>Create an assessment</h1><p>Provide model details and upload the model package to begin.</p></div><button className="text-button" onClick={()=>setPage('dashboard')}>Cancel</button></div>
          <div className="form-layout">
            <div className="form-main">
              <div className="panel"><div className="panel-title"><div className="step-icon">01</div><div><h2>Company and model information</h2><p>Basic information about the organization and AI system.</p></div></div>
                <div className="form-grid">
                  <label>Company name <input value={form.company_name} onChange={e=>update('company_name',e.target.value)} placeholder="e.g. Acme Technologies"/></label>
                  <label>Model name <input value={form.model_name} onChange={e=>update('model_name',e.target.value)} placeholder="e.g. Customer Risk Predictor"/></label>
                  <label>Model type <select value={form.model_type} onChange={e=>update('model_type',e.target.value)}><option>Machine Learning</option><option>Deep Learning</option><option>Large Language Model</option><option>Computer Vision</option><option>Natural Language Processing</option><option>Other</option></select></label>
                  <label className="full">Intended use <textarea value={form.intended_use} onChange={e=>update('intended_use',e.target.value)} placeholder="Describe what the model does, who uses it and what decisions it supports."/></label>
                  <label className="full">Deployment context <textarea value={form.deployment_context} onChange={e=>update('deployment_context',e.target.value)} placeholder="Where will the model run? Who will be affected by its outputs? (Optional)"/></label>
                </div>
              </div>
              <div className="panel"><div className="panel-title"><div className="step-icon">02</div><div><h2>Upload AI model</h2><p>Upload a ZIP archive containing model files and supporting documentation.</p></div></div>
                <label className="dropzone"><input type="file" accept=".zip,application/zip" onChange={e=>setModelFile(e.target.files?.[0]||null)}/><div className="upload-icon"><UploadCloud size={24}/></div><b>{modelFile ? modelFile.name : 'Choose a model ZIP file'}</b><span>{modelFile ? `${(modelFile.size/1024/1024).toFixed(2)} MB` : 'Drag and drop or browse your files'}</span><small>ZIP only · Maximum 100 MB</small></label>
              </div>
              <div className="panel"><div className="panel-title"><div className="step-icon optional">03</div><div><h2>Datasets <span className="optional-tag">OPTIONAL</span></h2><p>You can provide datasets now or add them later.</p></div></div>
                <div className="dataset-grid">{(['training','validation','test'] as const).map(kind=><label className="dataset-upload" key={kind}><div className="dataset-symbol"><Database size={18}/></div><b>{kind[0].toUpperCase()+kind.slice(1)} dataset</b><span>{datasets[kind]?.name || 'CSV file · Optional'}</span><input type="file" accept=".csv,text/csv" onChange={e=>setDatasets(old=>({...old,[kind]:e.target.files?.[0]||null}))}/><small>{datasets[kind]?'Change file':'Browse CSV'} <ArrowRight size={12}/></small></label>)}</div>
              </div>
              <div className="form-footer"><span>Fields marked optional can be completed later.</span><button className="primary" disabled={busy} onClick={create}>{busy?<><LoaderCircle className="spin" size={17}/> Creating...</>:<>Create assessment <ArrowRight size={17}/></>}</button></div>
            </div>
            <aside className="side-info"><div className="info-card"><ShieldCheck size={22}/><h3>Assessment process</h3><p>Your submission will be prepared for evaluation against the NIST AI Risk Management Framework.</p><div className="mini-step"><span>1</span> Model intake</div><div className="mini-step"><span>2</span> Technical inspection</div><div className="mini-step"><span>3</span> NIST assessment</div><div className="mini-step"><span>4</span> Assessment report</div></div><div className="security-note"><AlertCircle size={17}/><div><b>Upload safety</b><p>Model archives are inspected as ZIP metadata only. Uploaded code is not executed.</p></div></div></aside>
          </div>
        </section>}

        {page==='detail' && selected && <section>
          <div className="page-heading"><div><div className="eyebrow">ASSESSMENT #{selected.id}</div><h1>{selected.model_name}</h1><p>{selected.company_name} · {selected.model_type}</p></div><button className="secondary" onClick={()=>setPage('dashboard')}>Back to dashboard</button></div>
          <div className="detail-grid"><div className="panel"><h2>Model information</h2><div className="detail-row"><span>Company</span><b>{selected.company_name}</b></div><div className="detail-row"><span>Model</span><b>{selected.model_name}</b></div><div className="detail-row"><span>Type</span><b>{selected.model_type}</b></div><div className="detail-row"><span>Intended use</span><b>{selected.intended_use}</b></div><div className="detail-row"><span>Deployment context</span><b>{selected.deployment_context||'Not provided'}</b></div><div className="detail-row"><span>Status</span><b>{selected.status}</b></div></div>
            <div className="panel"><h2>Uploaded files</h2>{selected.uploads?.length ? selected.uploads.map(u=><div className="file-row" key={u.id}><FileArchive size={19}/><div><b>{u.original_filename}</b><small>{u.upload_kind} · {(u.size_bytes/1024).toFixed(1)} KB</small></div><CheckCircle2 className="file-check" size={17}/></div>):<p className="muted-text">No files uploaded.</p>}</div></div>
          {selected.uploads?.filter(u=>u.upload_kind==='model').map(u=><div className="panel inspection" key={u.id}><h2>ZIP inspection results</h2><p>Archive metadata inspection. No uploaded code was executed.</p><div className="inspection-grid">{([['Archive valid','archive_valid'],['Structure checks passed','safe_to_extract'],['File count','file_count'],['Uncompressed size (bytes)','total_uncompressed_bytes']] as const).map(([label,key])=><div className="inspection-stat" key={key}><small>{label}</small><b>{String((u.inspection as any)?.[key] ?? 'Not available')}</b></div>)}</div><h3>Detected model files</h3>{((u.inspection as any)?.model_files||[]).length ? <ul>{(u.inspection as any).model_files.map((f:string)=><li key={f}>{f}</li>)}</ul>:<p className="muted-text">No recognized model file extensions found.</p>}<h3>Configuration files</h3>{((u.inspection as any)?.configuration_files||[]).length ? <ul>{(u.inspection as any).configuration_files.map((f:string)=><li key={f}>{f}</li>)}</ul>:<p className="muted-text">No recognized configuration files found.</p>}{((u.inspection as any)?.warnings||[]).map((w:string)=><div className="warning-line" key={w}><AlertCircle size={15}/>{w}</div>)}</div>)}
          {selected.uploads?.filter(u=>['training','validation','test'].includes(u.upload_kind)).map(u=>{const profile=u.inspection as any;return <div className="panel inspection" key={u.id}><h2>{u.upload_kind[0].toUpperCase()+u.upload_kind.slice(1)} dataset profile</h2><p>{u.original_filename} · Structural CSV analysis only</p><div className="inspection-grid"><div className="inspection-stat"><small>Rows inspected</small><b>{profile?.row_count ?? 'N/A'}{profile?.sampled?' +':''}</b></div><div className="inspection-stat"><small>Columns</small><b>{profile?.column_count ?? 'N/A'}</b></div><div className="inspection-stat"><small>Analysis</small><b>{profile?.analysis_status ?? 'Pending'}</b></div><div className="inspection-stat"><small>Sampled</small><b>{profile?.sampled?'Yes':'No'}</b></div></div>{profile?.columns?.length ? <div className="table-card dataset-table"><table><thead><tr><th>COLUMN</th><th>INFERRED TYPE</th><th>MISSING</th><th>UNIQUE SAMPLE</th></tr></thead><tbody>{profile.columns.map((c:any)=><tr key={c.name}><td><b>{c.name}</b></td><td>{c.inferred_type}</td><td>{c.missing_count} ({c.missing_percent}%)</td><td>{c.unique_values_sample}</td></tr>)}</tbody></table></div>:<p className="muted-text">No column profile available.</p>}{(profile?.warnings||[]).map((w:string)=><div className="warning-line" key={w}><AlertCircle size={15}/>{w}</div>)}</div>})}
          <div className="coming-panel"><Activity size={20}/><div><b>Preliminary NIST AI RMF assessment</b><p>Limited intake checks and evidence mapping. This is not a compliance certification.</p></div><button className="primary" disabled={busy} onClick={runAssessment}>{busy ? 'Running...' : selected.findings?.length ? 'Run again' : 'Run assessment'}</button></div>
          <div className="panel" style={{marginTop:18}}><div className="section-heading"><div><h2><MessageSquare size={18}/> Adaptive questioning agent</h2><p>Groq evaluates each response and can generate multiple contextual follow-ups, including follow-up rounds. If the API is unavailable, the agent uses its rule-based fallback.</p></div><button className="secondary" onClick={()=>loadAgent(selected.id).catch(e=>setError(e.message))}>Refresh interview</button></div>
            <div className="report-stats">
              <div><strong>{agentProgress.answered}/{agentProgress.total}</strong><span>Answered</span></div>
              <div><strong>{agentProgress.open}</strong><span>Remaining</span></div>
              <div><strong>{agentProgress.follow_ups}</strong><span>Follow-ups</span></div>
              <div><strong>{agentProgress.evidence_gaps}</strong><span>Evidence gaps</span></div>
            </div>
            <div className="progress-track" style={{height:7,background:'#e8edf3',borderRadius:8,overflow:'hidden',margin:'12px 0 18px'}}><div style={{height:'100%',width:`${agentProgress.progress_percent}%`,background:'#287b68',transition:'width .2s'}}/></div>
            {agentProgress.complete ? <div className="security-note"><CheckCircle2 size={18}/><div><b>Interview completed</b><p>All primary questions and generated follow-ups have responses. Review evidence gaps before generating the risk register.</p></div></div> : <p className="muted-text">The interview is complete when every primary question and generated follow-up has been answered.</p>}
            {agentQuestions.map((q:any)=><div className="finding-row" key={q.id}>
              <div className="finding-top"><b>{q.domain}{q.kind==='follow_up'?' · Follow-up':''}</b><span className={`finding-status ${q.status==='answered'?'pass':'insufficient_evidence'}`}>{q.status==='answered'?'Answered':'Open'}</span></div>
              <p>{q.question}</p>
              <label style={{display:'block',margin:'10px 0 6px'}}>Your response</label>
              <textarea style={{width:'100%',minHeight:76,padding:12,border:'1px solid #dce2ea',borderRadius:8,font:'inherit'}} value={answers[q.id] ?? q.answer ?? ''} onChange={e=>setAnswers(old=>({...old,[q.id]:e.target.value}))} placeholder="Explain what is in place, who is responsible, and how it works..."/>
              <label style={{display:'block',margin:'10px 0 6px'}}>Supporting evidence or reference (recommended)</label>
              <textarea style={{width:'100%',minHeight:58,padding:12,border:'1px solid #dce2ea',borderRadius:8,font:'inherit'}} value={evidenceNotes[q.id] ?? q.evidence_note ?? ''} onChange={e=>setEvidenceNotes(old=>({...old,[q.id]:e.target.value}))} placeholder="Policy name, report, test result, document location, owner, date..."/>
              {q.evidence_missing && <small className="warning-line"><AlertCircle size={14}/> Response saved without a supporting evidence reference.</small>}
              <div style={{display:'flex',justifyContent:'flex-end',marginTop:8}}><button className="secondary" disabled={!answers[q.id]?.trim()} onClick={()=>saveAnswer(q.id).catch(e=>setError(e.message))}>Save response</button></div>
            </div>)}
            {agentQuestions.length===0 && <p className="muted-text">No questions are available. Refresh the interview to initialize it.</p>}
          </div>
          <div className="panel" style={{marginTop:18}}><div className="section-heading"><div><h2>AI risk register</h2><p>Preliminary risk scenarios. Scores are screening estimates, not verified residual risk.</p></div><button className="primary" onClick={generateRisks}>Generate risk register</button></div>
            {risks.map((r:any)=><div className="finding-row" key={r.id}><div className="finding-top"><b>{r.title}</b><span className="finding-status fail">{r.inherent_score}/25 · {r.domain}</span></div><p>{r.description}</p><p><b>Mitigation:</b> {r.mitigation}</p><small>{r.evidence}</small></div>)}
          </div>
          <div className="panel" style={{marginTop:18}}><h2>Framework assessment scope</h2><div className="detail-row"><span>NIST AI RMF 1.0</span><b>GOVERN · MAP · MEASURE · MANAGE</b></div><div className="detail-row"><span>EU AI Act</span><b>Applicability and obligations review required</b></div><div className="detail-row"><span>ISO/IEC 42001:2023</span><b>AI management system evidence review</b></div><div className="detail-row"><span>India AI Governance Guidelines</span><b>Seven-principle alignment review</b></div><p className="report-disclaimer">Framework views are evidence-mapping aids. They do not constitute legal advice, certification or a conformity assessment.</p><div style={{display:'flex',gap:10,flexWrap:'wrap'}}><button className="secondary" onClick={()=>exportReport('pdf')}>NIST AI RMF PDF</button><button className="secondary" onClick={()=>exportReport('docx')}>NIST AI RMF DOCX</button></div><h3 style={{marginTop:18}}>Separate framework reports</h3><div className="detail-row"><span>EU AI Act</span><div style={{display:'flex',gap:8}}><button className="secondary" onClick={()=>exportFrameworkReport('eu_ai_act','pdf')}>PDF</button><button className="secondary" onClick={()=>exportFrameworkReport('eu_ai_act','docx')}>DOCX</button></div></div><div className="detail-row"><span>ISO/IEC 42001:2023</span><div style={{display:'flex',gap:8}}><button className="secondary" onClick={()=>exportFrameworkReport('iso_42001','pdf')}>PDF</button><button className="secondary" onClick={()=>exportFrameworkReport('iso_42001','docx')}>DOCX</button></div></div><div className="detail-row"><span>India AI Governance Guidelines</span><div style={{display:'flex',gap:8}}><button className="secondary" onClick={()=>exportFrameworkReport('india_guidelines','pdf')}>PDF</button><button className="secondary" onClick={()=>exportFrameworkReport('india_guidelines','docx')}>DOCX</button></div></div></div>
          {selected.findings && selected.findings.length > 0 && <div className="report-area"><div className="panel report-header"><div><div className="eyebrow">ASSESSMENT REPORT · NIST AI RMF 1.0</div><h2>{selected.model_name} - Governance and risk assessment</h2><p>{selected.company_name} · Assessment #{selected.id} · {new Date(selected.created_at).toLocaleString()}</p></div><button className="secondary no-print" onClick={()=>window.print()}><FileText size={15}/> Print / Save PDF</button></div>
            <div className="panel"><div className="section-heading"><div><h2>Executive summary</h2><p>Summary of recorded preliminary findings</p></div><span className="count-pill">{selected.findings.length} findings</span></div><div className="report-stats"><div><strong className="pass-text">{selected.findings.filter(f=>f.status==='pass').length}</strong><span>Pass</span></div><div><strong className="fail-text">{selected.findings.filter(f=>f.status==='fail').length}</strong><span>Fail</span></div><div><strong className="pending-text">{selected.findings.filter(f=>f.status==='insufficient_evidence').length}</strong><span>Insufficient evidence</span></div></div><p className="report-disclaimer">These are preliminary prototype findings based on available intake metadata and declarations. They are not a compliance score, audit opinion or certification.</p></div>
            {(['GOVERN','MAP','MEASURE','MANAGE'] as const).map(fn=>{const group=selected.findings!.filter(f=>f.function===fn);return <div className="panel nist-group" key={fn}><div className="nist-title"><div><h2>{fn}</h2><p>{({GOVERN:'Policies, accountability and oversight',MAP:'Context, intended purpose and affected stakeholders',MEASURE:'Analysis, evaluation and measurement',MANAGE:'Risk response and ongoing management'} as any)[fn]}</p></div><span className="count-pill">{group.length} findings</span></div>{group.length?group.map(f=><div className="finding-row" key={f.id}><div className="finding-top"><b>{f.title}</b><span className={`finding-status ${f.status}`}>{f.status.replaceAll('_',' ')}</span></div><div className="finding-meta">{f.category} · {f.severity} severity · {f.source_type.replaceAll('_',' ')}</div><p><b>Evidence recorded:</b> {f.evidence}</p><p><b>Assessment rationale:</b> {f.rationale}</p></div>):<p className="muted-text">No finding recorded for this function in the current run.</p>}</div>})}
            <div className="panel"><h2>Assessment limitations</h2><ul className="limitations-list"><li>Assessment is limited to technical intake metadata, CSV structural profiling and organization-provided declarations.</li><li>Presence of a model file does not validate model behavior, accuracy, robustness or safety.</li><li>CSV profiling does not establish consent, data provenance, representativeness, label quality or fairness.</li><li>Uploaded code is not executed and malware scanning is not performed.</li><li>Questionnaire answers and supporting evidence have not yet been independently verified.</li></ul><p className="report-disclaimer">Framework mapping is an initial alignment to NIST AI RMF 1.0 functions and assessment areas. It is not a claim of complete coverage of all NIST subcategories.</p></div>
          </div>}
        </section>}
      </div>
    </main>
  </div>
}
